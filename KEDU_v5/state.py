
import operator
from uuid import uuid4
from typing import TypedDict, Annotated, Literal, Any


# ==========================================
# 1. KEDU Shared State
# ==========================================

class KEDUState(TypedDict, total=False):

    # --------------------------------------
    # Session Information
    # --------------------------------------

    session_id: str
    learner_id: str

    # --------------------------------------
    # Teacher Instruction
    # --------------------------------------

    teacher_instruction: str

    # --------------------------------------
    # Learning Scope
    # --------------------------------------

    level: str
    units: list[int]
    learning_scope: dict[str, Any]

    # --------------------------------------
    # Learning Plan
    # --------------------------------------

    learning_plan: dict[str, Any]
    learning_objectives: list[dict[str, Any]]

    current_objective_index: int
    current_objective: dict[str, Any]

    completed_objectives: Annotated[
        list[str], operator.add
    ]

    # --------------------------------------
    # Retrieved Knowledge
    # --------------------------------------

    retrieved_context: list[dict[str, Any]]

    # --------------------------------------
    # Assessment Mode
    # --------------------------------------

    assessment_mode: Literal[
        "formative",
        "summative"
    ]

    # --------------------------------------
    # Current Task
    # --------------------------------------

    current_task: dict[str, Any]
    learner_response: dict[str, Any]

    # --------------------------------------
    # Evaluation
    # --------------------------------------

    evaluation_result: dict[str, Any]

    task_score: float | None

    evaluation_status: Literal[
        "pending",
        "completed",
        "review_required"
    ]

    # --------------------------------------
    # Retry Management
    # --------------------------------------

    retry_count: int

    # --------------------------------------
    # Learning History
    # --------------------------------------

    learning_history: Annotated[
        list[dict[str, Any]], operator.add
    ]

    # --------------------------------------
    # Concept Review
    # --------------------------------------

    concept_explanation: dict[str, Any]
    review_completed: bool

    review_history: Annotated[
        list[dict[str, Any]], operator.add
    ]

    # --------------------------------------
    # Summative Assessment
    # --------------------------------------

    summative_task: dict[str, Any]
    summative_response: dict[str, Any]
    summative_result: dict[str, Any]

    # --------------------------------------
    # Final Report
    # --------------------------------------

    final_report: dict[str, Any]

    # --------------------------------------
    # Workflow Control
    # --------------------------------------

    next_action: str
    session_completed: bool

    # --------------------------------------
    # Execution Logs
    # --------------------------------------

    execution_logs: Annotated[
        list[dict[str, Any]], operator.add
    ]


# ==========================================
# 2. Initial State
# ==========================================

def create_initial_state(
    teacher_instruction: str,
    learner_id: str = "learner_001"
) -> KEDUState:

    return {

        "session_id": str(uuid4()),
        "learner_id": learner_id,

        "teacher_instruction": teacher_instruction,

        "level": "",
        "units": [],
        "learning_scope": {},

        "learning_plan": {},
        "learning_objectives": [],

        "current_objective_index": 0,
        "current_objective": {},
        "completed_objectives": [],

        "retrieved_context": [],

        "assessment_mode": "formative",

        "current_task": {},
        "learner_response": {},

        "evaluation_result": {},
        "task_score": None,
        "evaluation_status": "pending",

        "retry_count": 0,

        "learning_history": [],

        "concept_explanation": {},
        "review_completed": False,
        "review_history": [],

        "summative_task": {},
        "summative_response": {},
        "summative_result": {},

        "final_report": {},

        "next_action": "supervisor",
        "session_completed": False,

        "execution_logs": []
    }
