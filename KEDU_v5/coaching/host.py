"""Attach to the authenticated KEDU FastAPI host; leave its workflow intact."""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import uuid
from fastapi import HTTPException
from pydantic import BaseModel, Field
from .kedu_coaching.app import create_app
from .kedu_coaching.config import Settings
from .kedu_coaching.models import Analysis, Check, Correction, Goal, Task, Concept, Example, Provenance
from .kedu_coaching.provider import SYSTEM, ProviderError
from .kedu_coaching.storage import now


class HostProvider:
    async def analyze(self, payload, repair=None):
        # Reuse the site's installed LangChain adapter, model and server-side key.
        from config.settings import get_llm, OPENAI_MODEL
        from langchain_core.messages import SystemMessage, HumanMessage
        prompt=SYSTEM + ("\n검증 오류를 수정하세요: "+repair[:1500] if repair else "")
        try:
            parsed=await get_llm().with_structured_output(Analysis,method="function_calling",strict=False).ainvoke(
                [SystemMessage(content=prompt),HumanMessage(content=json.dumps(payload,ensure_ascii=False))])
        except Exception as exc:
            raise ProviderError("AI 분석을 완료하지 못했습니다. 기존 모델 연결 설정과 서버 로그를 확인하세요.") from exc
        if not isinstance(parsed,Analysis):
            raise ValueError("모델의 분석 객체를 확인할 수 없습니다.")
        return parsed.model_dump(), {"provider_model":OPENAI_MODEL,"adapter":"host_langchain"}


def legacy_baseline(service, state):
    """Copy a past result without re-grading it or inventing a length constraint."""
    oldtask=deepcopy(state.get("current_task",{}))
    evaluation=deepcopy(state.get("evaluation_result",{}))
    items=oldtask.get("items",[])
    results=evaluation.get("item_results",[])
    if len(items)!=1 or len(results)!=1:
        raise ValueError("한 편의 쓰기 과제와 기존 평가가 있어야 재작성할 수 있습니다.")
    item,result=items[0],results[0]
    original=result.get("learner_answer")
    if not isinstance(original,str) or not original.strip():
        raise ValueError("저장된 학습자 원문이 없습니다.")
    labels={"vocabulary":"어휘","grammar":"문법","mechanics":"표기","content":"내용","organization":"구성"}
    goals=[]
    rubric=item.get("answer_key_or_rubric") or {}
    for c in rubric.get("criteria",[]):
        key=c.get("id")
        if key not in labels: continue
        goals.append(Goal(id="legacy."+key,domain="vocabulary" if key=="vocabulary" else "grammar" if key in ("grammar","mechanics") else "writing",
            label=labels[key],description="기존 과제에 적용된 기준: "+" / ".join(c.get("descriptors",[]))+". 과제에 명시되지 않은 형식·분량·고급 표현을 새로 요구하지 않는다."))
    if not goals:
        raise ValueError("기존 평가 기준을 확인할 수 없어 새 기준으로 임의 평가하지 않았습니다.")
    source_ids=[s for s in item.get("source_chunk_ids",[]) if any(x["id"]==s for x in service.corpus.textbooks)]
    targets=[x["targets"][0] for x in service.corpus.textbooks if x["id"] in item.get("target_ids",[]) and x.get("concept_type")=="vocab"]
    task=Task(id="legacy-"+oldtask["task_id"],title="기존 교재 과제 다시 쓰기",genre="textbook",learner_level=state.get("level"),
        instruction="\n\n".join(item.get(k,"") for k in ("stimulus","instruction","response_format") if item.get(k)),
        targets=targets,goals=goals,source_ids=source_ids,length_policy="original_task_text")
    criteria={c["criterion"]:c for c in (result.get("rubric") or {}).get("criteria",[])}
    analysis=Analysis(summary_lines=["이전에 제출한 글과 평가를 그대로 보존했어요.","기존 수치 점수는 O/X로 임의 환산하지 않았어요.","힌트를 참고해 같은 과제로 다시 써 보세요."],checks=[
        Check(goal_id=g.id,result="확인 필요",evidence=criteria.get(g.id.split(".")[-1],{}).get("quotes",[]),
              feedback=criteria.get(g.id.split(".")[-1],{}).get("rationale","") or "기존 수치 평가만으로 목표 충족 여부를 단정할 수 없습니다.") for g in goals])
    for i,e in enumerate((result.get("rubric") or {}).get("errors",[])):
        if e.get("quote") and e["quote"] in original and e.get("correction"):
            analysis.corrections.append(Correction(id="legacy.error."+str(i),domain="vocabulary" if str(e.get("code","")).startswith("V") else "grammar",
                error_code=e.get("code","REVIEW"),original=e["quote"],hint="문맥과 문장 안에서 이 표현을 다시 살펴보세요.",example=e["correction"],explanation=e.get("explanation","")))
    explanation=deepcopy(state.get("concept_explanation") or {})
    by_id={s["id"]:s for s in service.corpus.textbooks}
    for c in explanation.get("concept_explanations",[]):
        source=by_id.get(c.get("concept_id"))
        if source and source.get("concept_type")=="grammar":continue
        if not c.get("concept_name") or not c.get("definition"):continue
        analysis.concepts.append(Concept(term=c["concept_name"],meaning=c["definition"],gloss_en=c.get("gloss_en",""),meaning_en=c.get("meaning_en",""),usage=c.get("usage",""),
            forms=c.get("formation_rules",[])[:8],examples=[Example(sentence=e["sentence"],explanation=e.get("explanation",""),translation_en=e.get("translation_en","")) for e in c.get("examples",[])[:5]],
            cautions=c.get("cautions",[])[:5],source_ids=[source["id"]] if source else []))
    used={s for c in analysis.concepts for s in c.source_ids}
    sources=[Provenance(**{k:v for k,v in by_id[s].items() if k in Provenance.model_fields}).model_dump() for s in sorted(used)]
    sid,token=service.store.create_session(task.model_dump())
    record={"schema_version":"2.0.0","attempt_id":str(uuid.uuid4()),"session_id":sid,"parent_attempt_id":None,"created_at":now(),"phase":"initial",
        "task":task.model_dump(),"original_text":original,"analysis":analysis.model_dump(),"sources":sources,"rubric":None,
        "audit":{"mode":"ai" if service.settings.enable_ai else "checklist","api_called":False,"label":"기존 교재 평가 보존본 · 수치 점수 환산 없음","teacher_review_status":"pending","origin_session_id":state.get("session_id")},
        "length":{"estimated_sentences":None,"minimum":None,"maximum":None,"policy":"original_task_text","auto_penalty":False},"comparison":None,
        "legacy_original":{"task":oldtask,"evaluation":evaluation,"concept_explanation":explanation,"learner_response":deepcopy(state.get("learner_response",{}))}}
    service.store.add_attempt(record)
    return record,token


def install_coaching(app, root: Path, snapshot, lock):
    from config.settings import OPENAI_API_KEY, OPENAI_MODEL, RUNTIME_DIR
    settings=replace(Settings.from_env(),data_dir=root/"coaching/data",database=Path(RUNTIME_DIR)/"coaching/coaching.sqlite3",
                     textbook_url="/",llm_key=OPENAI_API_KEY or "",llm_model=OPENAI_MODEL,
                     trusted_host_auth=True,enable_ai=bool(OPENAI_API_KEY) and os.getenv("KEDU_ENABLE_AI","1")=="1")
    coaching=create_app(settings,HostProvider())
    app.mount("/coaching",coaching)
    app.state.coaching=coaching

    class ResumeWriting(BaseModel):
        text: str|None=Field(default=None,min_length=1,max_length=12000)

    @app.post("/api/sessions/{sid}/coaching")
    async def continue_writing(sid: str, body: ResumeWriting):
        # The parent Basic authentication and origin middleware protect this route.
        with lock:
            values=deepcopy(snapshot(sid).values)
        service=coaching.state.service
        try:
            baseline,token=legacy_baseline(service,values)
            if body.text is None:return {"report":baseline,"owner_token":token}
            report=await service.assess(task=Task.model_validate(baseline["task"]),text=body.text,
                mode=baseline["audit"]["mode"],session_id=baseline["session_id"],parent=baseline)
        except (ValueError,ProviderError) as exc:
            raise HTTPException(422,str(exc)) from exc
        return {"report":report,"owner_token":token}
