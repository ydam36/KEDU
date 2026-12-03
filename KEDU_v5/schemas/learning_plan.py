
from typing import Literal

from pydantic import BaseModel, Field


# ==========================================
# 1. 교사가 지정한 학습 범위
# ==========================================

class LearningScope(BaseModel):

    level: Literal["1", "2", "3A", "3B"]

    units: list[int] = Field(
        min_length=1,
        description="학습할 교재 단원"
    )

    concept_types: list[
        Literal[
            "vocab",
            "expressions",
            "grammar",
            "sentence"
        ]
    ] = Field(
        min_length=1,
        description="학습할 개념 유형"
    )

    learning_goal: str = Field(
        description="교사가 지정한 학습 목표"
    )


# ==========================================
# 2. 개별 학습 목표
# ==========================================

class LearningObjective(BaseModel):

    objective_id: str

    title: str

    description: str

    target_concept_ids: list[str] = Field(
        min_length=1,
        description="Concept DB의 실제 Chunk ID"
    )

    domain: Literal[
        "vocabulary",
        "grammar",
        "writing"
    ]

    suggested_task_types: list[str] = Field(
        min_length=1,
        description="Evaluation Config의 문제 유형 코드"
    )

    success_criteria: str


# ==========================================
# 3. 전체 학습 계획
# ==========================================

class LearningPlan(BaseModel):

    title: str

    overall_goal: str

    objectives: list[LearningObjective] = Field(
        min_length=1
    )

    summative_assessment_goal: str
