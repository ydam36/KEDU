
from typing import Literal, Any

from pydantic import BaseModel, Field


# 문항별 채점 정규화 정책
class Normalization(BaseModel):

    spacing: Literal["ignore", "strict"]
    speech_level: str


# 구어 및 문어 정보
class Register(BaseModel):

    modality: Literal["spoken", "written"]
    speech_level: str


# 오답 선택지의 진단 목적
class DistractorRationale(BaseModel):

    option: str
    diagnoses_error_code: str


# 개별 문항
class AssessmentItem(BaseModel):

    item_id: str

    domain: Literal[
        "vocabulary",
        "grammar",
        "writing"
    ]

    type_codes: list[str] = Field(min_length=1)

    target_ids: list[str] = Field(min_length=1)

    source_chunk_ids: list[str] = Field(min_length=1)

    stimulus: str | dict[str, Any]

    instruction: str

    response_format: str

    answer_key_or_rubric: dict[str, Any]

    review_status: Literal["pending_review"]

    options: list[str] | None

    distractor_rationale: list[DistractorRationale]

    answer_rationale: str

    scoring_mode: Literal[
        "exact",
        "lemma",
        "accept_list",
        "rubric"
    ]

    accepted_answers: list[str]

    normalization: Normalization

    assessed_dimensions: list[
        Literal["meaning", "form", "register", "task"]
    ]

    register_info: Register = Field(alias="register")

    known_errors: dict[str, Any]

    vocabulary_scope_check: dict[str, Any]

    estimated_difficulty: Literal["pending_review"]


# LLM 전체 출력
class GenerationOutput(BaseModel):

    status: Literal[
        "draft",
        "needs_more_evidence"
    ]

    items: list[AssessmentItem]

    missing_evidence: list[str]
