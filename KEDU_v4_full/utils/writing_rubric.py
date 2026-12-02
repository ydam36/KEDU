import json
from pathlib import Path
from collections import Counter
from pydantic import BaseModel, Field
from typing import Literal

RUBRIC = json.loads((Path(__file__).resolve().parents[1]/'data/evaluation/02_tribble.json').read_text(encoding='utf-8'))
MAXIMA = {x['id']:x['max_score'] for x in RUBRIC['criteria']}
class Criterion(BaseModel):
    criterion: Literal['vocabulary','grammar','content','organization','mechanics']
    score: int = Field(ge=0,le=30)
    rationale: str
    quotes: list[str]
    missing: list[str]
class Error(BaseModel):
    code: str
    quote: str
    explanation: str
    correction: str
class Judgment(BaseModel):
    criteria: list[Criterion]
    errors: list[Error]
    feedback: str
    review_required: bool
class WritingTask(BaseModel):
    stimulus: str
    instruction: str
    response_format: str
    target_ids: list[str]
class TaskCheck(BaseModel):
    passed: bool
    issues: list[str]
class Narrative(BaseModel):
    strengths: list[str]
    improvements: list[str]
    next_steps: list[str]

def validate_judgment(j, answer, codes):
    if j.review_required: raise ValueError('Model requested review')
    if len(j.criteria)!=5 or {c.criterion for c in j.criteria}!=set(MAXIMA): raise ValueError('Five distinct criteria required')
    for c in j.criteria:
        if c.score>MAXIMA[c.criterion] or not c.rationale.strip() or not (c.quotes or c.missing): raise ValueError('Invalid criterion evidence or score')
        for q in c.quotes:
            if not q.strip() or q not in answer:
                raise ValueError(
                    f"Invalid quote: criterion={c.criterion}, quote={q!r}"
                )
    seen=set()
    for e in j.errors:
        key=(e.code,e.quote,e.explanation)
        if e.code not in codes:
            raise ValueError(f"Unknown error code: {e.code!r}")
        if not e.quote.strip() or e.quote not in answer:
            raise ValueError(f"Invalid error quote: {e.quote!r}")
        if key in seen:
            raise ValueError(f"Duplicate error: {key!r}")
        if not e.explanation.strip():
            raise ValueError("Empty error explanation")
        if not e.correction.strip():
            raise ValueError("Empty correction")
        seen.add(key)
    if not j.feedback.strip(): raise ValueError('Missing feedback')
    return j.model_dump()

def metrics(criteria):
    raw={c['criterion']:c['score'] for c in criteria}
    if len(criteria)!=5 or set(raw)!=set(MAXIMA) or any(type(v)!=int or not 0<=v<=MAXIMA[k] for k,v in raw.items()): raise ValueError('Invalid scores')
    def row(v,m): return {'earned':v,'max':m,'normalized':round(100*v/m,2)}
    detail={k:row(raw[k],m) for k,m in MAXIMA.items()}
    domains={k:detail[k] for k in ('vocabulary','grammar')}
    domains['writing']=row(sum(raw[k] for k in ('content','organization','mechanics')),50)
    return {'criteria':detail,'domains':domains,'total':row(sum(raw.values()),100)}
