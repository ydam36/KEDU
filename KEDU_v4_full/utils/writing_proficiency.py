import json
from pathlib import Path
from pydantic import BaseModel, Field
from typing import Literal

CONFIG=json.loads((Path(__file__).resolve().parents[1]/'data/evaluation/03_writing_proficiency.json').read_text(encoding='utf-8'))
class TopicChoice(BaseModel):
    topic: str
class GradeEstimate(BaseModel):
    grade: int | None = Field(default=None,ge=1,le=6)
    rationale: str
    quotes: list[str]
    limitations: list[str]
class AnalyticScore(BaseModel):
    criterion: Literal['content','structure','language']
    score: int = Field(ge=0,le=40)
    rationale: str
    quotes: list[str]
class AnalyticJudgment(BaseModel):
    criteria: list[AnalyticScore]

def topics_for(level):
    band=CONFIG['textbook_band_mapping'].get(level)
    return CONFIG['topics'].get(band,[])+CONFIG['topics']['common']

def grade_result(grade, scores):
    if type(grade)!=int or not 1<=grade<=6: raise ValueError('Invalid grade')
    if set(scores)!=set(CONFIG['criteria']): raise ValueError('Invalid criteria')
    scales={}
    for k,v in scores.items():
        c=CONFIG['criteria'][k]
        if type(v)!=int or not 0<=v<=c['max']: raise ValueError('Invalid score')
        scales[k]=sum(v>=b for b in c['lower_bounds'])
    total=sum(scores.values())
    delta=1 if total>90 else -1 if total<50 else 0
    cumulative=(grade-1)*100+total
    return dict(provisional_grade=grade,final_grade=max(1,min(6,grade+delta)),scores=scores,scales=scales,total=total,cumulative_score=cumulative,converted_score=(cumulative*100+300)//600)

def check_quotes(quotes,answer):
    if any(not q.strip() or q not in answer for q in quotes): raise ValueError('Invalid proficiency quote')

def assess(ask,llm,item,answer):
    base=dict(source=CONFIG['source'],status='not_assessable',notice='단일 과제 기반 AI 추정이며 공인 TOPIK/SKA 급수가 아님. 교사 검토 필요.')
    if not answer.strip(): return dict(base,reason='응답 없음')
    data=dict(task=item,answer=answer,descriptors=CONFIG['descriptors'])
    try:
        g=ask(llm,GradeEstimate,'표 29–30 기준으로 실제 글의 잠정 급수를 1–6급 중 추정한다. 교재 수준이나 주제만으로 급수를 정하지 않는다. 과제가 능력을 드러내기에 부족하거나 응답이 너무 짧으면 grade=null. 실제 응답의 연속 부분 문자열을 인용하고 관찰 불가능한 능력을 명시한다.',data)
        check_quotes(g.quotes,answer)
        if g.grade is None: return dict(base,reason=g.rationale,limitations=g.limitations)
        if not g.quotes or not g.rationale.strip(): raise ValueError('Missing grade evidence')
        j=ask(llm,AnalyticJudgment,'잠정 급수 내 수행을 표 32–34의 세 구인과 5단계 기술문으로 분석 채점한다. 구인별 정수 점수와 실제 응답의 정확한 부분 문자열 인용 및 근거를 반환한다. 관찰 불가능한 능력을 임의로 가정하지 않는다. TOPIK 참고 구인은 별도 배점하지 않는다.',dict(data,grade=g.grade,criteria=CONFIG['criteria'],topik_reference=CONFIG['topik_reference']))
        if len(j.criteria)!=3: raise ValueError('Three criteria required')
        for c in j.criteria:
            check_quotes(c.quotes,answer)
            if not c.rationale.strip(): raise ValueError('Missing rationale')
        result=grade_result(g.grade,{c.criterion:c.score for c in j.criteria})
        return {**base,**result,'grade_evidence':g.model_dump(),'criteria':[c.model_dump() for c in j.criteria],'score_basis':'잠정 급수 내 점수로 누적·환산 (등급 조정 후 재채점하지 않음)','status':'pending_teacher_review'}
    except Exception as exc:
        return dict(base,status='review_required',reason='숙달도 평가 검증 또는 호출 실패: '+type(exc).__name__)
