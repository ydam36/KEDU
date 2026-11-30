
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict


# ==========================================
# 1. 학습자 개별 문항 응답
# ==========================================

class ItemResponse(BaseModel):

    item_id: str

    answer: str | None = None

    response_status: Literal[
        "answered",
        "unanswered",
        "not_attempted"
    ]


# ==========================================
# 2. 학습자 전체 과제 응답
# ==========================================

class LearnerResponse(BaseModel):

    task_id: str

    attempt_id: str

    responses: list[ItemResponse]

    support_condition: Literal[
        "independent",
        "hinted",
        "revision"
    ] = "independent"


# ==========================================
# 3. 평가 차원별 결과
# ==========================================

class DimensionResults(BaseModel):

    model_config = ConfigDict(
        populate_by_name=True
    )

    meaning: bool | None = None

    form: bool | None = None

    # BaseModel 속성과의 이름 충돌 방지
    register_result: bool | None = Field(
        default=None,
        alias="register"
    )

    task: bool | None = None


# ==========================================
# 4. 개별 문항 채점 결과
# ==========================================

class ItemScore(BaseModel):

    attempt_id: str

    item_id: str

    domain: Literal[
        "vocabulary",
        "grammar",
        "writing"
    ]

    type_codes: list[str]

    target_ids: list[str]

    source_chunk_ids: list[str]

    learner_answer: str | None

    response_status: Literal[
        "answered",
        "unanswered",
        "not_attempted"
    ]

    scoring_mode: Literal[
        "exact",
        "lemma",
        "accept_list",
        "rubric"
    ]

    status: Literal[
        "correct",
        "scored",
        "incorrect",
        "unanswered",
        "review_required"
    ]

    earned_score: float | None = Field(
        ge=0
    )

    max_score: float | None = Field(
        default=1,
        gt=0
    )

    scoring_method: Literal[
        "rule_based",
        "llm_rubric",
        "pending_review"
    ]

    dimension_results: DimensionResults = Field(
        default_factory=DimensionResults
    )

    error_codes: list[str] = Field(
        default_factory=list
    )

    observed_error: str | None = None

    suggested_feedback: str = ""

    normalization_applied: str | None = None

    rubric: dict | None = None
    metrics: dict | None = None

    review_reason: str | None = None

    review_status: Literal[
        "pending_teacher_review"
    ] = "pending_teacher_review"


# ==========================================
# 5. 과제 전체 점수
# ==========================================

class TaskScore(BaseModel):

    task_id: str

    attempt_id: str

    total_items: int

    correct_count: int

    incorrect_count: int

    unanswered_count: int

    not_attempted_count: int

    pending_count: int

    earned_score: float | None

    max_score: float | None

    task_score: float | None

    passed: bool | None

    status: Literal[
        "completed",
        "review_required"
    ]

    item_results: list[ItemScore]
    metrics: dict | None = None
