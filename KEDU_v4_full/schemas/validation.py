
from typing import Literal

from pydantic import BaseModel, Field


# 개별 문항에서 발견된 오류
class ValidationIssue(BaseModel):

    category: Literal[
        "grammar",
        "naturalness",
        "context",
        "answer_correctness",
        "answer_uniqueness",
        "task_type",
        "target_alignment",
        "assessed_dimensions",
        "answer_leakage",
        "scoring_consistency",
        "vocabulary_scope"
    ]

    severity: Literal[
        "error",
        "warning"
    ]

    description: str

    revision_instruction: str


# 개별 문항 검증 결과
class ItemValidationResult(BaseModel):

    item_id: str

    issues: list[ValidationIssue]


# 전체 과제 검증 결과
class TaskValidationResult(BaseModel):

    items: list[ItemValidationResult]


# 수정된 문항 출력
from schemas.task import AssessmentItem


class RevisionOutput(BaseModel):

    revised_items: list[AssessmentItem] = Field(
        min_length=1
    )
