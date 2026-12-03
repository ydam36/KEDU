from __future__ import annotations

from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

Result = Literal["O", "X", "확인 필요"]
Domain = Literal["vocabulary", "grammar", "writing"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Goal(StrictModel):
    id: str
    domain: Domain
    label: str
    description: str


class Task(StrictModel):
    id: str
    version: str = "1"
    title: str
    instruction: str
    genre: Literal["personal_plan", "argumentative", "free", "textbook"]
    learner_level: str | None = None
    targets: list[str] = Field(default_factory=list)
    goals: list[Goal] = Field(default_factory=list)
    min_sentences: int | None = Field(default=None, ge=1, le=100)
    max_sentences: int | None = Field(default=None, ge=1, le=100)
    length_policy: Literal["guidance", "criterion", "unspecified", "original_task_text"] = "unspecified"
    length_declared_in_instruction: bool = False
    source_ids: list[str] = Field(default_factory=list)
    rubric_id: str | None = None

    @model_validator(mode="after")
    def consistent(self):
        if len({x.id for x in self.goals}) != len(self.goals):
            raise ValueError("goal IDs must be unique")
        if self.min_sentences and self.max_sentences and self.min_sentences > self.max_sentences:
            raise ValueError("invalid sentence bounds")
        if (self.min_sentences or self.max_sentences) and not self.length_declared_in_instruction:
            raise ValueError("length conditions must already appear in the task instruction")
        return self


class Provenance(StrictModel):
    id: str
    kind: Literal["textbook", "corpus_correction", "corpus_scoring", "ai", "demo", "teacher", "legacy"]
    title: str
    url: str | None = None
    locator: str | None = None
    content_verified: bool = False
    teacher_reviewed: bool = False
    verification_note: str = ""
    excerpt: str = ""


class Check(StrictModel):
    goal_id: str
    result: Result
    evidence: list[str] = Field(default_factory=list, max_length=8)
    feedback: str = Field(max_length=1200)
    source_ids: list[str] = Field(default_factory=list)


class Correction(StrictModel):
    id: str
    domain: Literal["vocabulary", "grammar"]
    error_code: str
    original: str = Field(min_length=1, max_length=1500)
    hint: str = Field(min_length=1, max_length=1200)
    example: str = Field(min_length=1, max_length=1500)
    explanation: str = Field(max_length=2000)
    kind: Literal["error", "style", "uncertain"] = "error"
    source_ids: list[str] = Field(default_factory=list)


class Example(StrictModel):
    sentence: str
    explanation: str = ""
    translation_en: str = Field(default="", max_length=1000)


class Concept(StrictModel):
    term: str
    meaning: str
    gloss_en: str = Field(default="", max_length=160)
    meaning_en: str = Field(default="", max_length=600)
    my_expression: str = ""
    usage: str = ""
    forms: list[str] = Field(default_factory=list, max_length=8)
    examples: list[Example] = Field(default_factory=list, max_length=5)
    cautions: list[str] = Field(default_factory=list, max_length=5)
    source_ids: list[str] = Field(default_factory=list)


class RubricScore(StrictModel):
    criterion_id: str
    score: float | None = None
    reason: str
    evidence: list[str] = Field(default_factory=list, max_length=5)


class Analysis(StrictModel):
    summary_lines: list[str] = Field(min_length=1, max_length=3)
    checks: list[Check] = Field(default_factory=list, max_length=50)
    corrections: list[Correction] = Field(default_factory=list, max_length=30)
    concepts: list[Concept] = Field(default_factory=list, max_length=20)
    strengths: list[str] = Field(default_factory=list, max_length=6)
    next_actions: list[str] = Field(default_factory=list, max_length=6)
    rubric_scores: list[RubricScore] = Field(default_factory=list, max_length=20)


class AssessRequest(StrictModel):
    task_id: str
    text: str = Field(min_length=1, max_length=12000)
    mode: Literal["demo", "ai", "checklist"] = "checklist"
    # Source identity is optional for ordinary learners; evaluation callers must supply it.
    origin_record_id: str | None = None
    origin_participant_id: str | None = None


class RewriteRequest(StrictModel):
    text: str = Field(min_length=1, max_length=12000)
    parent_attempt_id: str


class GoalReview(StrictModel):
    goal_id: str
    result: Result
    note: str = ""


class CorrectionReview(StrictModel):
    correction_id: str
    decision: Literal["accept", "reject", "revise"]
    replacement: str | None = None
    note: str = ""


class InteractionRequest(StrictModel):
    event_id: UUID
    kind: Literal["hint_acknowledged", "example_opened", "source_focused", "concept_opened", "english_toggled"]
    target_kind: Literal["correction", "goal", "concept", "report"]
    target_id: str = Field(min_length=1, max_length=200)
    enabled: bool | None = None


class ClarificationRequest(StrictModel):
    request_id: UUID
    correction_id: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=1500)


class PracticeRequest(StrictModel):
    submission_id: UUID
    term: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=1500)


class ClarificationReview(StrictModel):
    request_id: str
    status: Literal["resolved", "needs_more_info"]
    response: str = Field(min_length=1, max_length=2000)


class PracticeReview(StrictModel):
    practice_id: str
    result: Result
    feedback: str = Field(min_length=1, max_length=2000)


class ReviewRequest(StrictModel):
    reviewer: str = Field(min_length=1, max_length=100)
    decision: Literal["approved", "changes_requested"]
    note: str = Field(default="", max_length=5000)
    goal_reviews: list[GoalReview] = Field(default_factory=list)
    correction_reviews: list[CorrectionReview] = Field(default_factory=list)
    rubric_scores: list[RubricScore] = Field(default_factory=list)
    clarification_reviews: list[ClarificationReview] = Field(default_factory=list)
    practice_reviews: list[PracticeReview] = Field(default_factory=list)
