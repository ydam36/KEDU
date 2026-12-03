"""Build a clearly labelled synthetic demonstration and import unchanged textbook references."""
from pathlib import Path
from copy import deepcopy
import json

ROOT=Path(__file__).resolve().parent.parent


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf-8")


def main():
    if (ROOT/"data/reference/import_report.json").exists():
        raise SystemExit("Current textbook metadata already imported; do not overwrite it with legacy demo seeds.")
    catalog=json.loads((ROOT/"legacy/02_database_catalog.json").read_text())
    books={x["book_id"]:x for x in catalog["books"]}
    chunks=json.loads((ROOT/"legacy/11_db_chunks.json").read_text())["chunks"]
    selected=json.loads((ROOT/"legacy/03_demo_retrieved_context.json").read_text())["chunks"]
    sources=[]
    for chunk in chunks+selected:
        if any(x["id"]==chunk["chunk_id"] for x in sources):continue
        book=books.get(chunk["book_id"],{})
        pages=chunk.get("printed_pages",[])
        pdf=chunk.get("pdf_pages",[])
        verified=chunk.get("content_kind")=="curated_paraphrase" and bool(pages)
        locator=chunk["unit_id"]+(" · 인쇄 "+", ".join(map(str,pages))+"쪽" if pages else " · 쪽수 확인 필요")
        if pdf:locator+=" · PDF "+", ".join(map(str,pdf))+"쪽"
        excerpt=chunk.get("content_summary","")
        for entry in chunk.get("entries",[]):
            excerpt+="\n"+str(entry.get("vocab",entry.get("form","")))+": "+str(entry.get("meaning_en",""))+" / "+str(entry.get("example",""))
        sources.append({"id":chunk["chunk_id"],"kind":"textbook","title":book.get("title",chunk["book_id"]),"url":None,
                        "locator":locator,"content_verified":verified,"teacher_reviewed":bool(chunk.get("teacher_approved")),
                        "verification_note":chunk.get("verification_method","")+". 첨부 JSON의 확인 상태를 보존했으며 이번 작업에서 PDF 원문을 다시 검증한 것은 아닙니다.",
                        "excerpt":excerpt,"book_id":chunk["book_id"],"unit_id":chunk["unit_id"],"targets":chunk.get("targets",[]),
                        "printed_pages":pages,"pdf_pages":pdf,"source_pdf_url":None})
    save(ROOT/"data/reference/textbooks.json",sources)
    goals=[]
    for key,word in [("regular","규칙적"),("postpone","미루다"),("plan","세우다"),("scheduled","예정"),("timetable","짜다")]:
        goals.append({"id":"vocab."+key,"domain":"vocabulary","label":word,"description":word+"를 문맥에 맞게 사용하기. 활용형도 허용하며 단어 존재만으로 판정하지 않는다."})
    goals += [
        {"id":"grammar.particle","domain":"grammar","label":"조사 사용","description":"문맥에 맞는 조사를 사용하여 장소와 행동의 관계를 표현하기."},
        {"id":"grammar.spelling","domain":"grammar","label":"표기와 띄어쓰기","description":"맞춤법과 띄어쓰기를 확인하기."},
        {"id":"writing.reason","domain":"writing","label":"계획을 세운 이유","description":"계획을 세운 이유를 설명하기."},
        {"id":"writing.method","domain":"writing","label":"실천 방법","description":"계획을 실천할 구체적인 방법을 설명하기."},
        {"id":"writing.schedule","domain":"writing","label":"앞으로의 일정","description":"앞으로의 일정이나 예정된 일을 설명하기."},
    ]
    task={"id":"PLAN_MIN5_V2","version":"2","title":"앞으로의 생활 습관과 학습 계획","genre":"personal_plan",
          "instruction":"앞으로의 생활 습관이나 학습 계획을 5문장 이상으로 쓰세요. 계획을 세운 이유, 실천 방법, 앞으로의 일정이나 예정된 일을 포함하세요. ‘규칙적’, ‘미루다’, ‘세우다’, ‘예정’, ‘짜다’를 모두 문맥에 맞게 사용하세요. 쉬운 문장으로 차례대로 쓰고 조사, 어미, 띄어쓰기도 확인하세요. 같은 내용을 반복하여 문장 수만 늘리지 않아도 됩니다.",
          "targets":["규칙적","미루다","세우다","예정","짜다"],"goals":goals,"min_sentences":5,"max_sentences":None,
          "length_policy":"guidance","length_declared_in_instruction":True,"source_ids":["DB3A_U03_VOC"],"rubric_id":None}
    save(ROOT/"data/tasks/01_plan.json",task)
    arg={"id":"ARG_COOP_V1","version":"1","title":"경쟁과 협력에 대한 나의 생각","genre":"argumentative",
         "instruction":"경쟁과 협력 중 무엇이 더 중요하다고 생각하는지 5문장 이상으로 쓰세요. 자신의 입장, 그 이유, 구체적인 예를 포함하고 생각이 어떻게 연결되는지 설명하세요. 어휘와 문법, 띄어쓰기도 확인하세요.",
         "targets":[],"goals":[
             {"id":"argument.claim","domain":"writing","label":"분명한 입장","description":"경쟁과 협력에 대한 자신의 입장을 제시한다."},
             {"id":"argument.reason","domain":"writing","label":"이유와 예시","description":"입장을 뒷받침하는 이유와 구체적인 예시를 제시한다."},
             {"id":"argument.link","domain":"writing","label":"내용의 연결","description":"입장과 이유, 예시의 관계를 읽는 사람이 이해할 수 있게 연결한다."},
             {"id":"argument.vocabulary","domain":"vocabulary","label":"문맥에 맞는 어휘","description":"주제와 문맥에 맞는 어휘를 사용한다."},
             {"id":"argument.grammar","domain":"grammar","label":"문법과 표기","description":"문장의 의미를 전달하는 문법·표기를 사용한다."}],
         "min_sentences":5,"max_sentences":None,"length_policy":"guidance","length_declared_in_instruction":True,
         "source_ids":[],"rubric_id":"KEDU_ARGUMENT_DRAFT_V1"}
    save(ROOT/"data/tasks/02_argument.json",arg)
    free={"id":"FREE_V1","version":"1","title":"자유 쓰기 코칭","genre":"free",
          "instruction":"도움을 받고 싶은 한국어 글을 자유롭게 쓰세요. 어휘, 문법·표기, 문장 사이의 연결을 살펴봅니다. 별도의 과제 주제나 분량 조건이 없으므로 과제 충족 여부나 글의 길이는 채점하지 않습니다.",
          "targets":[],"goals":[{"id":"free.vocabulary","domain":"vocabulary","label":"어휘 사용","description":"의도와 문맥에 맞는 어휘 사용을 살펴본다."},{"id":"free.grammar","domain":"grammar","label":"문법과 표기","description":"문법 및 표기 오류를 살펴본다. 의도가 불명확하면 확인 필요로 남긴다."},{"id":"free.connection","domain":"writing","label":"문장 연결","description":"주어진 글에서 문장의 연결을 살펴본다. 한 문장 등 근거가 부족하면 확인 필요로 남긴다."}],
          "min_sentences":None,"max_sentences":None,"length_policy":"unspecified","length_declared_in_instruction":False,"source_ids":[],"rubric_id":None}
    save(ROOT/"data/tasks/03_free.json",free)
    rubric={"id":"KEDU_ARGUMENT_DRAFT_V1","title":"K-EDU 논증문 코칭용 초안 루브릭","status":"project_adaptation_pending_teacher_validation",
            "source_rubric":"L2K-ARG의 내용·구성·언어 범주를 참고하여 이 과제에 맞게 별도 작성. 원래 30점 루브릭과 동일하지 않음.",
            "criteria":[]}
    for key,label,anchors in [
        ("content","내용과 과제 수행",["주제 관련 내용을 판단하기 어렵다.","입장만 제시하고 이유나 예시가 충분하지 않다.","입장과 이유가 있으나 예시나 설명이 충분하지 않다.","입장·이유·구체적 예시가 과제에 맞게 제시된다."]),
        ("organization","구성과 연결",["글의 흐름을 판단하기 어렵다.","문장 간 관계가 자주 불분명하다.","핵심 흐름은 있으나 일부 연결이 약하다.","입장과 이유, 예시가 일관되게 연결된다."]),
        ("language","언어 사용",["언어 오류로 주요 의미를 이해하기 어렵다.","오류가 의미 전달을 여러 곳에서 방해한다.","일부 오류가 있지만 핵심 의미를 이해할 수 있다.","관찰된 글에서 어휘·문법·표기가 문맥에 적절하다."])]:
        rubric["criteria"].append({"id":key,"label":label,"allowed_scores":[0,1,2,3],"anchors":dict(enumerate(anchors))})
    save(ROOT/"data/rubrics/argument_draft.json",rubric)
    # Original corpus scales stay separate. No inference from line counts to sentence counts.
    save(ROOT/"data/rubrics/l2k_original_metadata.json",{"id":"L2K_ARG_ORIGINAL","status":"source_rubric_preserved_not_used_for_new_tasks","source_file":"data/raw/l2k_rubric","dimensions":["content and task fulfillment","structure and essay development","language use"],"max_per_dimension":10,"max_total":30,"criteria":[],"note":"원래 내용 분량 기준은 5줄 이상/3~4줄/2줄 이하. 화면의 줄바꿈과 한국어 문장 수로 자동 변환하지 않는다. 공개 CSV의 소수 점수와 총점을 그대로 보존한다."})
    text="저는 한국 드라마를 좋아해서 한국어를 배우기 시작했어요. 하지만 피곤하면 공부를 자주 미뤘어요. 그래서 앞으로 규칙적인 생활을 하려고 새로운 계획을 세웠어요.\n\n매일 저녁에 한국어 단어를 열 개씩 외울거예요. 월요일과 수요일에는 도서관에 한국어 책을 읽을 거예요. 토요일에는 한국 친구를 만나서 한국어로 이야기할 예정이예요. 친구와 같이 공부 시간표도 짰어요.\n\n다음 달에는 한국어 시험을 볼 거예요. 시험을 잘 보고 싶어서 숙제를 미루지 않을 거예요. 공부가 어려워도 매일 조금씩 연습하고 싶어요."
    revision=text.replace("외울거예요","외울 거예요").replace("도서관에 한국어 책","도서관에서 한국어 책").replace("예정이예요","예정이에요")
    checks=[]
    evidence=["규칙적인 생활","공부를 자주 미뤘어요.","새로운 계획을 세웠어요.","한국어로 이야기할 예정이예요.","공부 시간표도 짰어요.","도서관에 한국어 책을 읽을 거예요.","외울거예요","시험을 잘 보고 싶어서","한국어 단어를 열 개씩","다음 달에는 한국어 시험을 볼 거예요."]
    feedback=["생활 습관을 일정하게 유지하려는 뜻으로 사용했어요.","공부를 나중으로 늦췄다는 뜻을 전달했어요.","앞으로 할 일을 계획했다는 뜻을 전달했어요.","앞으로 하려는 일을 나타냈어요. ‘예정이예요’의 표기는 문법·표기에서 확인해요.","공부 시간을 정했다는 뜻으로 사용했어요.","책을 읽는 장소를 나타내는 조사를 확인해 보세요.","띄어쓰기와 ‘예정이에요’의 표기를 확인해 보세요.","시험을 잘 보고 싶다는 이유를 설명했어요.","단어를 열 개씩 외우는 구체적인 방법이 있어요.","다음 달 시험 일정을 설명했어요."]
    for i,g in enumerate(goals):checks.append({"goal_id":g["id"],"result":"X" if i in [5,6] else "O","evidence":[evidence[i]],"feedback":feedback[i],"source_ids":[]})
    issues=[]
    for key,code,original,hint,example,explanation in [
        ("place","PARTICLE","도서관에 한국어 책을 읽을 거예요.","책을 읽는 장소에는 어떤 조사를 사용할까요?","도서관에서 한국어 책을 읽을 거예요.","‘에서’는 행동이 일어나는 장소를 나타내요. ‘도서관에 가다’처럼 이동 목적지에는 ‘에’를 쓸 수 있어요."),
        ("space","SPACING","외울거예요","‘거’는 앞말과 띄어 써요.","외울 거예요","‘거’는 의존 명사이므로 앞의 ‘외울’과 띄어 써요."),
        ("copula","SPELLING","예정이예요","받침이 있는 ‘예정’ 뒤에는 ‘이에요’를 붙여요.","예정이에요","‘예정’에 ‘이에요’를 붙여 ‘예정이에요’로 써요.")]:
        issues.append({"id":"demo."+key,"domain":"grammar","error_code":code,"original":original,"hint":hint,"example":example,"explanation":explanation,"kind":"error","source_ids":["demo.language-notes"]})
    concepts=[]
    for term,meaning,mine,forms,example in [
        ("규칙적","일정한 방식이나 간격을 유지하는 것","규칙적인 생활",["규칙적인 생활","규칙적으로 공부해요"],"매일 규칙적으로 운동해요."),
        ("미루다","해야 할 일을 나중으로 늦추다","공부를 자주 미뤘어요.",["미루다 → 미뤘어요","미루지 않을 거예요"],"숙제를 내일로 미루지 않을 거예요."),
        ("세우다","앞으로 할 일의 계획을 만들다","새로운 계획을 세웠어요.",["계획을 세우다 → 계획을 세웠어요"],"다음 주 공부 계획을 세웠어요."),
        ("예정","앞으로 하기로 정한 일","한국어로 이야기할 예정이예요.",["공부할 예정이에요","만날 예정이에요"],"주말에는 친구를 만날 예정이에요."),
        ("짜다","일정이나 순서를 정해 계획을 만들다","공부 시간표도 짰어요.",["시간표를 짜다 → 시간표를 짰어요"],"친구와 여행 일정을 짰어요.")]:
        concepts.append({"term":term,"meaning":meaning,"my_expression":mine,"usage":"생활 습관과 학습 계획을 설명할 때 사용해요.","forms":forms,"examples":[{"sentence":example,"explanation":"이 화면을 위한 새 예문입니다."}],"cautions":[],"source_ids":["DB3A_U03_VOC","demo.language-notes"]})
    demo_sources=[next(x for x in sources if x["id"]=="DB3A_U03_VOC"),{"id":"demo.language-notes","kind":"demo","title":"K-EDU 시연용 설명과 예문","url":None,"locator":None,"content_verified":False,"teacher_reviewed":False,"verification_note":"가상의 학습자 글과 수작업으로 구성한 피드백입니다. 실제 모델 실행이나 교사 채점 결과가 아닙니다.","excerpt":""}]
    from kedu_coaching.models import Provenance
    demo_sources=[{k:v for k,v in s.items() if k in Provenance.model_fields} for s in demo_sources]
    analysis={"summary_lines":["목표 어휘 5개를 모두 문맥에 맞게 사용했어요.","계획의 이유·실천 방법·일정을 구체적으로 설명했어요.","조사와 표기에서 세 곳을 확인하고 다시 써 보세요."],"checks":checks,"corrections":issues,"concepts":concepts,"strengths":["과거의 경험을 앞으로의 계획과 연결했어요."],"next_actions":["수정 힌트를 읽고 조사와 표기 세 곳을 고쳐 보세요."],"rubric_scores":[]}
    improved=deepcopy(analysis)
    improved["summary_lines"]=["목표 어휘 5개를 유지하며 글을 다시 썼어요.","조사와 표기의 수정 대상 세 곳을 고쳤어요.","다음에는 새로운 내용의 글에서도 표현을 활용해 보세요."]
    for c in improved["checks"]:
        c["result"]="O";c["evidence"]=[q.replace("외울거예요","외울 거예요").replace("도서관에 한국어 책","도서관에서 한국어 책").replace("예정이예요","예정이에요") for q in c["evidence"]]
        if c["goal_id"].startswith("grammar"):c["feedback"]="앞서 확인한 조사·표기 표현을 수정했어요."
        if c["goal_id"]=="vocab.scheduled":c["feedback"]="앞으로 하려는 일을 나타내는 표현을 알맞게 썼어요."
    improved["corrections"]=[]
    for c in improved["concepts"]:c["my_expression"]=c["my_expression"].replace("예정이예요","예정이에요")
    improved["next_actions"]=["새로운 주제로 다시 써 보며 같은 표현을 활용하세요."]
    save(ROOT/"data/demo/plan_demo.json",{"task_id":task["id"],"is_synthetic":True,"sources":demo_sources,"initial":{"text":text,"analysis":analysis},"revision":{"text":revision,"analysis":improved}})
    print("Created 3 tasks, labelled demo, rubric and",len(sources),"textbook reference records")


if __name__=="__main__":main()
