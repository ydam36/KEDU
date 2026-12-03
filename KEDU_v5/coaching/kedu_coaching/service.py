from __future__ import annotations
from collections import Counter
from pathlib import Path
import json
import re
import uuid
import hashlib
from .models import Analysis, Check, Task, Provenance
from .provider import ModelProvider, ProviderError, SYSTEM
from .storage import now


def sentence_count(text: str):
    # Delimiter count is a display aid, not a validated Korean sentence-boundary model.
    chunks = [x.strip() for x in re.split(r"[.!?。！？]+(?:\s*|$)", text) if re.search(r"[가-힣A-Za-z0-9]", x)]
    return len(chunks)


def validate_analysis(data: dict, task: Task, text: str, sources: list[dict], rubric: dict | None):
    result = Analysis.model_validate(data)
    allowed_goals = {g.id for g in task.goals}
    source_ids = {s["id"] for s in sources}
    ids = [c.goal_id for c in result.checks]
    if len(set(ids)) != len(ids) or set(ids) - allowed_goals:
        raise ValueError("과제에 없는 평가목표 또는 중복 평가목표가 있습니다.")
    for goal in task.goals:
        if goal.id not in ids:
            result.checks.append(Check(goal_id=goal.id,result="확인 필요",feedback="이 목표의 판단 근거를 확인해야 합니다."))
    if len({x.id for x in result.corrections}) != len(result.corrections):
        raise ValueError("중복된 수정 항목 ID")
    for item in [*result.checks,*result.corrections,*result.concepts]:
        if set(item.source_ids) - source_ids:
            raise ValueError("실제로 제공되지 않은 출처 ID가 있습니다.")
    for check in result.checks:
        check.evidence=[q for q in check.evidence if q.strip()]
        if any(quote and quote not in text for quote in check.evidence):
            raise ValueError("평가 근거가 원문과 일치하지 않습니다.")
        if check.result == "O" and not check.evidence:
            check.result = "확인 필요"
            check.feedback = "충족 판단을 뒷받침하는 원문 근거를 확인해야 합니다. " + check.feedback
    for issue in result.corrections:
        if issue.original not in text:
            raise ValueError("수정 대상 표현이 원문에 없습니다.")
    for concept in result.concepts:
        if concept.my_expression and concept.my_expression not in text:
            raise ValueError("어휘 복습의 인용이 원문과 일치하지 않습니다.")
    if result.rubric_scores and not rubric:
        raise ValueError("이 과제에는 수치 루브릭이 없습니다.")
    criterion = {c["id"]: c for c in (rubric or {}).get("criteria", [])}
    if len({x.criterion_id for x in result.rubric_scores}) != len(result.rubric_scores):
        raise ValueError("중복된 루브릭 항목")
    for row in result.rubric_scores:
        if row.criterion_id not in criterion:
            raise ValueError("알 수 없는 루브릭 항목")
        c = criterion[row.criterion_id]
        if row.score is not None and row.score not in c["allowed_scores"]:
            raise ValueError("루브릭의 허용 범위를 벗어난 점수")
        if any(q not in text for q in row.evidence):
            raise ValueError("루브릭 평가 근거가 원문과 일치하지 않습니다.")
        if row.score is not None and not row.evidence:
            row.score = None
    result.summary_lines = [re.sub(r"\s+", " ", line).strip()[:100] for line in result.summary_lines[:3]]
    return result


def compare_reports(initial: dict, current: dict):
    before = {c["goal_id"]:c for c in initial["analysis"]["checks"]}
    changes = []
    for check in current["analysis"]["checks"]:
        old = before.get(check["goal_id"])
        if old and old["result"] != check["result"]:
            changes.append({"goal_id":check["goal_id"],"before":old["result"],"after":check["result"],
                            "improved": old["result"] == "X" and check["result"] == "O"})
    return {"baseline_attempt_id":initial["attempt_id"],"baseline_text":initial["original_text"],"changes":changes,
            "note":"같은 과제의 피드백 후 재작성 결과입니다. 독립적인 한국어 능력 향상이나 급수 상승을 뜻하지 않습니다."}


class CoachingService:
    def __init__(self, settings, store, corpus, provider=None):
        self.settings, self.store, self.corpus = settings, store, corpus
        self.provider = provider or ModelProvider(settings)

    def tasks(self):
        return [Task.model_validate(json.loads(p.read_text(encoding="utf-8"))) for p in sorted((self.settings.data_dir/"tasks").glob("*.json"))]

    def task(self, task_id):
        found = next((t for t in self.tasks() if t.id == task_id), None)
        if not found: raise KeyError(task_id)
        return found

    def rubric(self, task):
        if not task.rubric_id: return None
        # IDs come only from registered task files, never from an arbitrary HTTP path.
        for path in (self.settings.data_dir/"rubrics").glob("*.json"):
            record = json.loads(path.read_text(encoding="utf-8"))
            if record.get("id") == task.rubric_id: return record
        raise ValueError("등록된 루브릭을 찾을 수 없습니다.")

    def prepare(self, task, text, origin_record_id=None, origin_participant_id=None):
        records = self.corpus.retrieve(text, task.genre, origin_record_id, origin_participant_id)
        texts = self.corpus.textbook_context(text, task.source_ids)
        sources = [Provenance(**{k:v for k,v in item.items() if k in Provenance.model_fields}).model_dump() for item in texts]
        for record in records:
            sources.append(Provenance(id=record["id"],kind="corpus_correction" if record["dataset"]=="kolla" else "corpus_scoring",
                title="KoLLA 문장 교정 사례" if record["dataset"]=="kolla" else "L2K-ARG 학습자 논증문",
                url=record["source_url"],locator=record["source_locator"],content_verified=True,
                verification_note="검색된 참고 사례이며 현재 글의 정답이나 평가 결과가 아닙니다.",
                excerpt=record["source_text"][:500]).model_dump())
        rubric = self.rubric(task)
        payload = {"task":task.model_dump(),"learner_original":text,"rubric":rubric,
                   "textbook_context":texts,"learner_corpus_cases":records,"supplied_sources":sources}
        return payload, sources, rubric

    def checklist(self, task, text):
        return Analysis(summary_lines=["글을 저장했습니다. 원문은 그대로 보존됩니다.","어휘·문법·쓰기 판단은 검토 대기 상태입니다.","과제 조건을 확인한 뒤 다시 쓰거나 AI 분석을 선택하세요."],
            checks=[Check(goal_id=g.id,result="확인 필요",evidence=[],feedback="문맥과 수행 내용을 확인해야 합니다. 자동으로 정오를 판정하지 않았습니다.") for g in task.goals],
            next_actions=["제시된 필수 내용을 포함했는지 확인해 보세요."])

    def demo(self, task, text):
        fixture=json.loads((self.settings.data_dir/"demo"/"plan_demo.json").read_text(encoding="utf-8"))
        if task.id != fixture["task_id"]:
            raise ValueError("시연 모드는 제공된 생활 계획 과제에만 사용할 수 있습니다.")
        normalize=lambda s: re.sub(r"\s+","",s)
        for key in ("initial","revision"):
            if normalize(text)==normalize(fixture[key]["text"]):
                return fixture[key]["analysis"], fixture["sources"]
        raise ValueError("이 글은 고정 시연 예시와 다릅니다. 자유 입력은 AI 분석 또는 검토 대기로 제출하세요.")

    async def assess(self, task, text, mode, session_id, parent=None, origin_record_id=None, origin_participant_id=None, persist=True):
        payload, sources, rubric = self.prepare(task,text,origin_record_id,origin_participant_id)
        intent_notes=[]
        if parent:
            intent_notes=[entry for prior in self.store.attempts(session_id) for entry in self.store.activity_bundle(prior["attempt_id"])["clarifications"]]
            payload["learner_intent_notes"]=intent_notes
        audit={"mode":mode,"api_called":False,"teacher_review_status":"pending","prompt_version":"coaching-0.4-conference",
               "system_sha256":hashlib.sha256(SYSTEM.encode()).hexdigest(),
               "pipeline_engine":self.settings.engine,"retrieval_method":"character_bigram_overlap",
               "retrieved_source_ids":[s["id"] for s in sources],"official_level_validation":False,
               "origin_record_id":origin_record_id,"origin_participant_id":origin_participant_id}
        if mode=="demo":
            raw,sources=self.demo(task,text)
            analysis=validate_analysis(raw,task,text,sources,rubric)
            audit["retrieved_source_ids"]=[]
            audit["retrieval_used_for_analysis"]=False
            audit["label"]="가상 학습자 고정 시연 · 모델 미호출"
        elif mode=="checklist":
            analysis=self.checklist(task,text)
            sources=[]
            audit["retrieved_source_ids"]=[]
            audit["retrieval_used_for_analysis"]=False
            audit["label"]="검토 대기 · 모델 미호출"
        else:
            audit["label"]="AI 평가 초안 · 교사 검토 전"
            audit["retrieval_used_for_analysis"]=True
            repair=None
            for attempt in range(2):
                try:
                    raw,meta=await self.provider.analyze(payload,repair)
                    analysis=validate_analysis(raw,task,text,sources,rubric)
                    audit.update(meta);audit["api_called"]=True;audit["validation_attempts"]=attempt+1
                    break
                except ValueError as exc:
                    repair=str(exc)
            else:
                raise ProviderError("분석 결과의 근거 또는 형식을 확인하지 못했습니다. 잘못된 평가를 저장하지 않았습니다.")
        record={"schema_version":"2.0.0","attempt_id":str(uuid.uuid4()),"session_id":session_id,
                "parent_attempt_id":parent["attempt_id"] if parent else None,"created_at":now(),
                "phase":"revision" if parent else "initial","task":task.model_dump(),"original_text":text,
                "analysis":analysis.model_dump(),"sources":sources,"rubric":rubric,"audit":audit,
                "length":{"estimated_sentences":sentence_count(text),"minimum":task.min_sentences,"maximum":task.max_sentences,
                          "policy":task.length_policy,"is_estimate":True,"auto_penalty":False},"comparison":None}
        if parent:
            initial=self.store.attempts(session_id)[0]
            record["comparison"]=compare_reports(initial,record)
            bundle=self.store.activity_bundle(parent["attempt_id"])
            record["audit"]["support_before_rewrite"]={"events":bundle["events"],"clarifications":bundle["clarifications"],"practice_records":[{"id":x["id"],"term":x["payload"]["term"],"text":x["payload"]["text"]} for x in bundle["practices"]],"interpretation":"버튼 열람·자가 확인 기록이며 이해 또는 독립 수행의 증거가 아닙니다."}
            if any(x.get("resolution",{}).get("status")!="resolved" for x in intent_notes):
                record["comparison"]["note"]+=" 이전 글에 미해결 의미 확인 요청이 있습니다. 판정 변화는 교사가 확인해야 합니다."
                for change in record["comparison"]["changes"]:
                    change["improved"]=False
                    change["needs_teacher_check"]=True
        if persist:self.store.add_attempt(record)
        return record

    async def practice(self, parent, term, text):
        from .models import Goal
        concept=next((c for c in parent["analysis"]["concepts"] if c["term"]==term),None)
        if not concept:raise ValueError("이번 결과의 어휘 복습 단어를 선택하세요.")
        task=Task(id="PRACTICE-"+str(uuid.uuid4()),title=term+" 새 문장 연습",genre="free",learner_level=parent["task"].get("learner_level"),
            instruction=f"‘{term}’를 다음 뜻으로 사용해 새로운 문장을 써 보세요: {concept['meaning']}. 이 연습은 선택 사항이며 원래 과제 평가에 포함하지 않습니다.",
            targets=[term],goals=[Goal(id="practice.usage",domain="vocabulary",label="새 문장에서 어휘 사용",description="제시한 뜻으로 어휘를 문맥에 맞게 사용한다. 적절한 활용형을 허용하고 단어 포함 여부만으로 판단하지 않는다.")],
            source_ids=[s for s in concept.get("source_ids",[]) if any(x["id"]==s for x in self.corpus.textbooks)])
        mode="ai" if parent["audit"]["mode"]=="ai" else "checklist"
        record=await self.assess(task,text,mode,parent["session_id"],persist=False)
        normalize=lambda s:re.sub(r"\s+","",s)
        examples=[x["sentence"] for x in concept.get("examples",[])]
        record["practice_context"]={"parent_attempt_id":parent["attempt_id"],"term":term,"original_assessment_unchanged":True,
            "matches_shown_example":any(normalize(text)==normalize(x) for x in examples),
            "events_before_submit":self.store.activity_bundle(parent["attempt_id"])["events"],
            "note":"선택 연습 기록입니다. 기록에 없는 외부 도움의 여부나 독립적인 능력 향상을 확인한 것은 아닙니다."}
        return record
