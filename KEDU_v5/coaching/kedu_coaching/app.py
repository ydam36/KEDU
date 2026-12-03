from __future__ import annotations
import hmac
import json
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from html import escape
from fastapi.staticfiles import StaticFiles
from .config import ROOT, Settings
from .corpus import Corpus
from .models import AssessRequest, RewriteRequest, ReviewRequest, Task, InteractionRequest, ClarificationRequest, PracticeRequest
from .provider import ProviderError
from .service import CoachingService
from .storage import Store


def create_app(settings=None, provider=None):
    settings = settings or Settings.from_env()
    store = Store(settings.database)
    corpus = Corpus(settings.data_dir)
    service = CoachingService(settings, store, corpus, provider)
    app = FastAPI(title="K-EDU Writing Coaching",version="0.4.0",docs_url=None,redoc_url=None)
    app.state.service, app.state.store = service, store

    def owned(attempt_id, authorization):
        try: report=store.get_attempt(attempt_id)
        except KeyError: raise HTTPException(404,"기록을 찾을 수 없습니다.")
        if not store.authorize(report["session_id"],authorization or ""):
            raise HTTPException(403,"이 글의 접근 권한이 없습니다.")
        return report

    def teacher(authorization):
        if not settings.teacher_token:
            raise HTTPException(503,"교사 접근 키가 설정되지 않았습니다.")
        if not hmac.compare_digest(authorization or "",settings.teacher_token):
            raise HTTPException(403,"교사 접근 키를 확인하세요.")

    def ai_access(mode, token):
        if mode != "ai": return
        if settings.trusted_host_auth: return
        if not settings.app_token:
            raise HTTPException(503,"AI 분석을 사용하려면 서버의 수업 참여 코드를 먼저 설정하세요.")
        if not token or not hmac.compare_digest(token,settings.app_token):
            raise HTTPException(403,"수업 참여 코드를 확인하세요.")

    async def run(**kwargs):
        try:
            if settings.engine == "langgraph":
                from .graph import assess_with_graph
                return await assess_with_graph(service,kwargs)
            return await service.assess(**kwargs)
        except ProviderError as exc: raise HTTPException(503,str(exc))
        except ValueError as exc: raise HTTPException(422,str(exc))

    @app.get("/api/health")
    def health(): return {"status":"ok","version":"0.4.0"}

    @app.get("/api/config")
    def config():
        return {"textbook_url":settings.textbook_url,"requires_app_code":not settings.trusted_host_auth,"ai_enabled":bool(settings.enable_ai and settings.llm_key and settings.llm_model and (settings.app_token or settings.trusted_host_auth)),
                "teacher_enabled":bool(settings.teacher_token),"tasks":[x.model_dump() for x in service.tasks()],"corpora":corpus.stats()}

    @app.get("/api/demo")
    def demo():
        return json.loads((settings.data_dir/"demo"/"plan_demo.json").read_text(encoding="utf-8"))

    @app.post("/api/assess")
    async def assess(request: AssessRequest, x_kedu_app_token: str|None=Header(default=None)):
        ai_access(request.mode,x_kedu_app_token)
        try: task=service.task(request.task_id)
        except KeyError: raise HTTPException(404,"등록된 과제를 찾을 수 없습니다.")
        sid,token=store.create_session(task.model_dump())
        report=await run(task=task,text=request.text,mode=request.mode,session_id=sid,
                         origin_record_id=request.origin_record_id,origin_participant_id=request.origin_participant_id)
        return {"report":report,"owner_token":token,"teacher_reviews":[]}

    @app.get("/api/attempts/{attempt_id}")
    def attempt(attempt_id: str,authorization: str|None=Header(default=None,alias="X-KEDU-Owner-Token")):
        report=owned(attempt_id,authorization)
        return {"report":report,"teacher_reviews":store.reviews(attempt_id),"activity":store.activity_bundle(attempt_id)}

    @app.get("/api/attempts/{attempt_id}/history")
    def history(attempt_id: str,authorization: str|None=Header(default=None,alias="X-KEDU-Owner-Token")):
        report=owned(attempt_id,authorization)
        attempts=store.attempts(report["session_id"])
        return {"attempts":attempts,"activity_history":[{"attempt_id":r["attempt_id"],"activity":store.activity_bundle(r["attempt_id"]),"teacher_reviews":store.reviews(r["attempt_id"])} for r in attempts]}

    def record_activity(identifier, attempt_id, kind, payload):
        try:return store.add_activity(str(identifier),attempt_id,kind,payload)
        except ValueError as exc:raise HTTPException(409,str(exc))

    @app.post("/api/attempts/{attempt_id}/events")
    def event(attempt_id: str,request: InteractionRequest,authorization: str|None=Header(default=None,alias="X-KEDU-Owner-Token")):
        report=owned(attempt_id,authorization)
        allowed={"correction":{x["id"] for x in report["analysis"]["corrections"]},"goal":{x["id"] for x in report["task"]["goals"]},"concept":{x["term"] for x in report["analysis"]["concepts"]},"report":{attempt_id}}
        kinds={"hint_acknowledged":{"correction"},"example_opened":{"correction"},"source_focused":{"correction","goal"},"concept_opened":{"concept"},"english_toggled":{"report"}}
        if request.target_kind not in kinds[request.kind] or request.target_id not in allowed[request.target_kind]:
            raise HTTPException(422,"이 결과에 없는 학습 활동 대상입니다.")
        if (request.kind=="english_toggled") != (request.enabled is not None):raise HTTPException(422,"영어 도움말 설정값을 확인하세요.")
        item=record_activity(request.event_id,attempt_id,"interaction",request.model_dump(mode="json",exclude={"event_id"}))
        return {"activity":item}

    @app.post("/api/attempts/{attempt_id}/clarifications")
    def clarification(attempt_id: str,request: ClarificationRequest,authorization: str|None=Header(default=None,alias="X-KEDU-Owner-Token")):
        report=owned(attempt_id,authorization)
        correction=next((x for x in report["analysis"]["corrections"] if x["id"]==request.correction_id),None)
        if not correction:raise HTTPException(422,"수정 제안을 찾을 수 없습니다.")
        item=record_activity(request.request_id,attempt_id,"clarification",{**request.model_dump(mode="json",exclude={"request_id"}),"original_expression":correction["original"]})
        return {"activity":item,"bundle":store.activity_bundle(attempt_id)}

    @app.post("/api/attempts/{attempt_id}/practice")
    async def practice(attempt_id: str,request: PracticeRequest,authorization: str|None=Header(default=None,alias="X-KEDU-Owner-Token"),x_kedu_app_token: str|None=Header(default=None)):
        report=owned(attempt_id,authorization)
        ai_access("ai" if report["audit"]["mode"]=="ai" else "checklist",x_kedu_app_token)
        cached=store.activity(str(request.submission_id))
        if cached:
            if cached["attempt_id"]!=attempt_id or cached["kind"]!="practice" or cached["payload"]["term"]!=request.term or cached["payload"]["text"]!=request.text:
                raise HTTPException(409,"연습 기록 ID가 일치하지 않습니다.")
            return {"activity":cached,"bundle":store.activity_bundle(attempt_id)}
        try:result=await service.practice(report,request.term,request.text)
        except ValueError as exc:raise HTTPException(422,str(exc))
        except ProviderError as exc:raise HTTPException(503,str(exc))
        item=record_activity(request.submission_id,attempt_id,"practice",{"term":request.term,"text":request.text,"report":result})
        return {"activity":item,"bundle":store.activity_bundle(attempt_id)}

    @app.post("/api/rewrite")
    async def rewrite(request: RewriteRequest,authorization: str|None=Header(default=None,alias="X-KEDU-Owner-Token"),x_kedu_app_token: str|None=Header(default=None)):
        parent=owned(request.parent_attempt_id,authorization)
        mode=parent["audit"]["mode"]
        ai_access(mode,x_kedu_app_token)
        task=Task.model_validate(store.task(parent["session_id"]))  # Frozen task; no new constraints during revision.
        report=await run(task=task,text=request.text,mode=mode,session_id=parent["session_id"],parent=parent,
                         origin_record_id=parent["audit"].get("origin_record_id"),origin_participant_id=parent["audit"].get("origin_participant_id"))
        return {"report":report,"teacher_reviews":[]}

    @app.get("/api/teacher/queue")
    def teacher_queue(authorization: str|None=Header(default=None,alias="X-KEDU-Teacher-Token")):
        teacher(authorization)
        items=store.queue()
        for item in items:
            bundle=store.activity_bundle(item["attempt_id"])
            item["pending_clarifications"]=sum(x.get("resolution",{}).get("status")!="resolved" for x in bundle["clarifications"])
            item["practice_count"]=len(bundle["practices"])
        return {"items":items}

    @app.get("/api/teacher/attempts/{attempt_id}")
    def teacher_attempt(attempt_id: str,authorization: str|None=Header(default=None,alias="X-KEDU-Teacher-Token")):
        teacher(authorization)
        try: report=store.get_attempt(attempt_id)
        except KeyError: raise HTTPException(404,"기록을 찾을 수 없습니다.")
        return {"report":report,"teacher_reviews":store.reviews(attempt_id),"activity":store.activity_bundle(attempt_id)}

    @app.post("/api/teacher/attempts/{attempt_id}/reviews")
    def review(attempt_id: str,request: ReviewRequest,authorization: str|None=Header(default=None,alias="X-KEDU-Teacher-Token")):
        teacher(authorization)
        try: report=store.get_attempt(attempt_id)
        except KeyError: raise HTTPException(404,"기록을 찾을 수 없습니다.")
        goals={g["id"] for g in report["task"]["goals"]}
        corrections={x["id"] for x in report["analysis"]["corrections"]}
        reviewed_goals=[x.goal_id for x in request.goal_reviews]
        reviewed_issues=[x.correction_id for x in request.correction_reviews]
        bundle=store.activity_bundle(attempt_id)
        clarification_ids={x["id"] for x in bundle["clarifications"]}
        practice_ids={x["id"] for x in bundle["practices"]}
        for supplied,allowed_ids in [([x.request_id for x in request.clarification_reviews],clarification_ids),([x.practice_id for x in request.practice_reviews],practice_ids)]:
            if set(supplied)-allowed_ids or len(set(supplied))!=len(supplied):raise HTTPException(422,"학습 활동 검토 대상이 일치하지 않거나 중복됩니다.")
        resolutions={x["id"]:x.get("resolution",{}).get("status") for x in bundle["clarifications"]}
        resolutions.update({x.request_id:x.status for x in request.clarification_reviews})
        if request.decision=="approved" and any(status!="resolved" for status in resolutions.values()):
            raise HTTPException(422,"의미 확인 요청에 응답하고 해결한 뒤 전체 검토를 완료하세요.")
        if set(reviewed_goals)-goals or set(reviewed_issues)-corrections or len(set(reviewed_goals))!=len(reviewed_goals) or len(set(reviewed_issues))!=len(reviewed_issues):
            raise HTTPException(422,"검토 항목의 ID가 일치하지 않거나 중복됩니다.")
        if request.decision=="approved" and (set(reviewed_goals)!=goals or set(reviewed_issues)!=corrections):
            raise HTTPException(422,"검토 완료 처리 전에 모든 목표와 수정 제안을 확인하세요.")
        if any(x.decision=="revise" and not x.replacement for x in request.correction_reviews):
            raise HTTPException(422,"수정한 교정 예시를 입력하세요.")
        allowed={c["id"]:c for c in (report.get("rubric") or {}).get("criteria",[])}
        if len({r.criterion_id for r in request.rubric_scores})!=len(request.rubric_scores):
            raise HTTPException(422,"루브릭 검토 항목이 중복됩니다.")
        for row in request.rubric_scores:
            if row.criterion_id not in allowed or (row.score is not None and row.score not in allowed[row.criterion_id]["allowed_scores"]):
                raise HTTPException(422,"루브릭 점수 범위를 확인하세요.")
            if any(q not in report["original_text"] for q in row.evidence):
                raise HTTPException(422,"평가 근거가 원문에 없습니다.")
        rid=store.add_review(attempt_id,request.model_dump())
        return {"review_id":rid,"status":"saved","original_preserved":True}

    @app.get("/api/sources/{source_id}")
    def source(source_id: str):
        # Only textbook catalogue records, never learner submissions or a public corpus dump.
        found=next((x for x in corpus.textbooks if x["id"]==source_id),None)
        if not found: raise HTTPException(404,"출처를 찾을 수 없습니다.")
        return found

    @app.get("/sources/{source_id}",response_class=HTMLResponse,include_in_schema=False)
    def readable_source(source_id: str):
        record=source(source_id)
        e=lambda value:escape(str(value))
        return '<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>교재 DB 근거</title><style>body{max-width:760px;margin:48px auto;padding:24px;color:#172e50;background:white;font:18px/1.8 system-ui}pre{white-space:pre-wrap}a{color:#234e79}</style><h1>'+e(record['title'])+'</h1><p>'+e(record['locator'])+'</p><p>'+e(record['verification_note'])+'</p><pre>'+e(record['excerpt'])+'</pre><p>자료 파일: '+e(record.get('source_file','기존 참조 DB'))+'</p></html>'

    @app.get("/",include_in_schema=False)
    def page(): return FileResponse(ROOT/"web"/"index.html")

    @app.get("/teacher",include_in_schema=False)
    def teacher_page(): return FileResponse(ROOT/"web"/"teacher.html")

    app.mount("/assets",StaticFiles(directory=ROOT/"web"),name="assets")
    return app
