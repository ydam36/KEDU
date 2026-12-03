
from typing import Literal

from pydantic import BaseModel, Field


# ==========================================
# 1. 추가 예문
# ==========================================

class ConceptExample(BaseModel):

    sentence: str

    translation_en: str = Field(default="", max_length=1000)

    explanation: str

    example_type: Literal[
        "source_example",
        "generated_example"
    ]

    source_chunk_ids: list[str] = Field(
        min_length=1
    )


# ==========================================
# 2. 개념 설명
# ==========================================

class ConceptExplanation(BaseModel):

    concept_id: str

    concept_name: str

    definition: str

    gloss_en: str = Field(default="", max_length=160)

    meaning_en: str = Field(default="", max_length=600)

    usage: str

    formation_rules: list[str]

    examples: list[ConceptExample] = Field(
        min_length=1
    )

    cautions: list[str]


# ==========================================
# 3. 학습자 오류 교정
# ==========================================

class ErrorCorrection(BaseModel):

    attempt_id: str

    item_id: str

    target_ids: list[str] = Field(
        min_length=1
    )

    learner_answer: str

    correct_answer: str

    error_codes: list[str]

    observed_error: str

    explanation: str

    correction_tip: str


# ==========================================
# 4. 개인화 복습 결과
# ==========================================

class ConceptReviewOutput(BaseModel):

    status: Literal[
        "draft",
        "needs_more_evidence"
    ]

    objective_id: str

    title: str

    learning_summary: str

    concept_explanations: list[ConceptExplanation]

    error_corrections: list[ErrorCorrection]

    key_takeaways: list[str]

    personalized_advice: str

    missing_evidence: list[str]
