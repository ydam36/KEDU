
from typing import Literal

from pydantic import BaseModel

from schemas.evaluation import DimensionResults


# ==========================================
# 1. 개별 문항 진단 결과
# ==========================================

class ItemDiagnosis(BaseModel):

    attempt_id: str

    item_id: str

    status: Literal[
        "correct",
        "incorrect",
        "unanswered",
        "review_required"
    ]

    evidence_quotes: list[str]

    observed_error: str | None

    suggested_feedback: str

    dimension_results: DimensionResults

    error_codes: list[
        Literal[
            "LEXICAL_DISTINCTION",
            "MEANING_FUNCTION",
            "MORPHOLOGY",
            "ORTHOGRAPHY",
            "REGISTER",
            "TASK_OMISSION"
        ]
    ]

    review_status: Literal[
        "pending_teacher_review"
    ]


# ==========================================
# 2. 전체 과제 진단 결과
# ==========================================

class DiagnosisOutput(BaseModel):

    status: Literal[
        "provisional",
        "needs_more_evidence"
    ]

    judgments: list[ItemDiagnosis]
