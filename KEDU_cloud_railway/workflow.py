
from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from langgraph.checkpoint.memory import InMemorySaver

from agents.supervisor import SupervisorAgent
from agents.task_generator import TaskGeneratorAgent
from agents.evaluator import EvaluatorAgent
from agents.concept_agent import ConceptAgent
from agents.meta_evaluator import MetaEvaluatorAgent

from schemas.evaluation import LearnerResponse

from state import KEDUState


# ==========================================
# 0. 공통 함수
# ==========================================

def now():

    return datetime.now(timezone.utc).isoformat()


def make_log(actor, action, **kwargs):

    return {
        "agent": actor,
        "action": action,
        "timestamp": now(),
        **kwargs
    }


def wait_for_input(payload, validator):

    error = None

    while True:

        request = deepcopy(payload)

        if error is not None:

            request["validation_error"] = error

        response = interrupt(request)

        try:

            return validator(response)

        except (ValueError, TypeError, KeyError) as exc:

            error = str(exc)


def validate_decision(response, allowed):

    if not isinstance(response, dict):

        raise ValueError("Dictionary input required")

    decision = response.get("decision")

    if decision not in allowed:

        raise ValueError(
            f"Allowed decisions: {allowed}"
        )

    reason = response.get("reason", "")

    if not isinstance(reason, str):

        raise ValueError("Reason must be a string")

    return {
        "decision": decision,
        "reason": reason
    }


# ==========================================
# 1. Workflow 생성
# ==========================================

def build_workflow(
    checkpointer=None,
    supervisor=None,
    task_generator=None,
    evaluator=None,
    concept_agent=None,
    meta_evaluator=None
):

    supervisor = supervisor or SupervisorAgent()

    task_generator = (
        task_generator or TaskGeneratorAgent()
    )

    evaluator = evaluator or EvaluatorAgent()

    concept_agent = concept_agent or ConceptAgent()

    meta_evaluator = (
        meta_evaluator or MetaEvaluatorAgent()
    )


    # ======================================
    # 2. Supervisor Node
    # ======================================

    def supervisor_node(state):

        print("\n===== Supervisor Node =====")

        # 최초 학습 계획 생성
        if not state.get("learning_plan"):

            return supervisor.initialize_plan(state)

        # 현재 목표 복습 완료 후 다음 목표 결정
        if state.get("review_completed"):

            return supervisor.advance_learning(state)

        raise ValueError(
            "Invalid Supervisor execution state"
        )


    # ======================================
    # 3. Task Generator Node
    # ======================================

    def task_generator_node(state):

        print("\n===== Task Generator Node =====")

        return task_generator.run(state)


    # ======================================
    # 4. Teacher Task Review
    # ======================================

    def task_review_node(state):

        task = state["current_task"]

        if task.get("validation_status") != "passed":

            raise ValueError(
                "Task validation has not passed"
            )

        payload = {
            "type": "task_review",
            "actor": "teacher",
            "message": "생성된 과제를 검토해 주세요.",
            "task": task,
            "allowed_decisions": [
                "approve",
                "regenerate",
                "abort"
            ]
        }

        response = wait_for_input(
            payload,
            lambda value: validate_decision(
                value,
                ["approve", "regenerate", "abort"]
            )
        )

        decision = response["decision"]

        log = make_log(
            "teacher",
            "task_review",
            task_id=task["task_id"],
            decision=decision,
            reason=response["reason"]
        )

        if decision == "abort":

            return {
                "next_action": "aborted",
                "session_completed": False,
                "execution_logs": [log]
            }

        if decision == "regenerate":

            return {
                "current_task": {},
                "learner_response": {},
                "next_action": "task_generator",
                "execution_logs": [log]
            }

        approved_task = deepcopy(task)

        approved_task["review_status"] = "approved"

        approved_task["teacher_review"] = {
            "decision": "approve",
            "reason": response["reason"],
            "reviewed_at": now()
        }

        updates = {
            "current_task": approved_task,
            "next_action": "learner",
            "execution_logs": [log]
        }

        # 종합평가 과제와 현재 과제의 일관성 유지
        if state["assessment_mode"] == "summative":

            updates["summative_task"] = approved_task

        return updates


    # ======================================
    # 5. Learner Response
    # ======================================

    def learner_node(state):

        task = state["current_task"]

        if task.get("review_status") != "approved":

            raise ValueError(
                "Teacher approval required"
            )

        learner_view = (
            task_generator.get_learner_view(task)
        )

        def validate_answers(response):

            if not isinstance(response, dict):

                raise ValueError(
                    "Dictionary response required"
                )

            answers = response.get("answers")

            if not isinstance(answers, dict):

                raise ValueError(
                    "answers must be a dictionary"
                )

            expected_ids = {
                item["item_id"]
                for item in task["items"]
            }

            unknown_ids = set(answers) - expected_ids

            if unknown_ids:

                raise ValueError(
                    f"Unknown item IDs: {unknown_ids}"
                )

            responses = []

            for item in task["items"]:

                item_id = item["item_id"]

                if item_id not in answers:

                    responses.append({
                        "item_id": item_id,
                        "answer": None,
                        "response_status": "not_attempted"
                    })

                    continue

                answer = answers[item_id]

                if answer is not None and not isinstance(
                    answer, str
                ):

                    raise ValueError(
                        f"{item_id}: answer must be a string"
                    )

                if answer is None or not answer.strip():

                    responses.append({
                        "item_id": item_id,
                        "answer": None,
                        "response_status": "unanswered"
                    })

                else:

                    responses.append({
                        "item_id": item_id,
                        "answer": answer,
                        "response_status": "answered"
                    })

            return responses

        responses = wait_for_input(
            {
                "type": "learner_response",
                "actor": "learner",
                "message": "과제에 응답해 주세요.",
                "task": learner_view
            },
            validate_answers
        )

        learner_response = LearnerResponse.model_validate({
            "task_id": task["task_id"],
            "attempt_id": str(uuid4()),
            "responses": responses,
            "support_condition": "independent"
        }).model_dump()

        updates = {
            "learner_response": learner_response,
            "next_action": "evaluator",
            "execution_logs": [
                make_log(
                    "learner",
                    "submit_response",
                    task_id=task["task_id"],
                    attempt_id=learner_response["attempt_id"]
                )
            ]
        }

        if state["assessment_mode"] == "summative":

            updates["summative_response"] = (
                learner_response
            )

        return updates


    # ======================================
    # 6. Evaluator Node
    # ======================================

    def evaluator_node(state):

        print("\n===== Evaluator Node =====")

        return evaluator.run(state)


    # ======================================
    # 7. Teacher Evaluation Review
    # ======================================

    def evaluation_review_node(state):

        # V1에서는 미판정 결과를 임의 확정하지 않음
        response = wait_for_input(
            {
                "type": "evaluation_review",
                "actor": "teacher",
                "message": (
                    "미판정 문항 또는 진단 실패가 있습니다. "
                    "현재 버전에서는 수동 채점 확정 기능이 "
                    "아직 구현되지 않았습니다."
                ),
                "evaluation": state["evaluation_result"],
                "task": state["current_task"],
                "allowed_decisions": ["stop_for_review"]
            },
            lambda value: validate_decision(
                value,
                ["stop_for_review"]
            )
        )

        return {
            "next_action": "manual_review_pending",
            "session_completed": False,
            "execution_logs": [
                make_log(
                    "teacher",
                    "evaluation_review_pending",
                    reason=response["reason"]
                )
            ]
        }


    # ======================================
    # 8. Concept Agent Node
    # ======================================

    def concept_agent_node(state):

        print("\n===== Concept Agent Node =====")

        return concept_agent.run(state)


    # ======================================
    # 9. Concept Review Required
    # ======================================

    def concept_review_required_node(state):

        response = wait_for_input(
            {
                "type": "concept_review_required",
                "actor": "teacher",
                "message": (
                    "개념 복습 자료의 생성 또는 검증에 "
                    "실패했습니다."
                ),
                "explanation": state["concept_explanation"],
                "allowed_decisions": [
                    "regenerate",
                    "abort"
                ]
            },
            lambda value: validate_decision(
                value,
                ["regenerate", "abort"]
            )
        )

        action = (
            "concept_agent"
            if response["decision"] == "regenerate"
            else "aborted"
        )

        return {
            "next_action": action,
            "execution_logs": [
                make_log(
                    "teacher",
                    "concept_review",
                    decision=response["decision"],
                    reason=response["reason"]
                )
            ]
        }


    # ======================================
    # 10. Learner Concept Review
    # ======================================

    def learner_review_node(state):

        learner_view = concept_agent.get_learner_view(
            state["concept_explanation"]
        )

        def validate_confirmation(response):

            if not isinstance(response, dict):

                raise ValueError(
                    "Dictionary confirmation required"
                )

            if response.get("confirmed") is not True:

                raise ValueError(
                    "복습을 완료한 후 확인해 주세요."
                )

            return True

        wait_for_input(
            {
                "type": "learner_review",
                "actor": "learner",
                "message": "개념 복습 자료를 확인해 주세요.",
                "review": learner_view
            },
            validate_confirmation
        )

        return concept_agent.complete_review(
            state,
            learner_confirmed=True
        )


    # ======================================
    # 11. Meta-Evaluator Node
    # ======================================

    def meta_evaluator_node(state):

        print("\n===== Meta-Evaluator Node =====")

        return meta_evaluator.run(state)


    # ======================================
    # 12. Teacher Report Review
    # ======================================

    def report_review_node(state):

        report = state["final_report"]

        can_approve = (
            report.get("status") == "pending_teacher_review"
            and report.get("narrative") is not None
        )

        allowed = ["regenerate", "abort"]

        if can_approve:

            allowed.insert(0, "approve")

        response = wait_for_input(
            {
                "type": "report_review",
                "actor": "teacher",
                "message": "최종 평가 보고서를 검토해 주세요.",
                "report": report,
                "allowed_decisions": allowed
            },
            lambda value: validate_decision(
                value,
                allowed
            )
        )

        decision = response["decision"]

        log = make_log(
            "teacher",
            "report_review",
            report_id=report["report_id"],
            decision=decision,
            reason=response["reason"]
        )

        if decision == "regenerate":

            return {
                "next_action": "meta_evaluator",
                "session_completed": False,
                "execution_logs": [log]
            }

        if decision == "abort":

            return {
                "next_action": "aborted",
                "session_completed": False,
                "execution_logs": [log]
            }

        approved_report = deepcopy(report)

        approved_report["status"] = "approved"

        approved_report["teacher_review"] = {
            "decision": "approve",
            "reason": response["reason"],
            "reviewed_at": now()
        }

        return {
            "final_report": approved_report,
            "session_completed": False,
            "next_action": "report_storage",
            "execution_logs": [log]
        }


    # ======================================
    # 13. 조건부 Routing
    # ======================================

    def report_storage_node(state):
        from utils.report_pdf import save_approved_report
        from config.settings import REPORT_DIR
        report = save_approved_report(state["final_report"], REPORT_DIR)
        print("Final PDF:", report["output_paths"]["pdf"])
        return {"final_report": report, "session_completed": True, "next_action": "end", "execution_logs": [make_log("system", "store_report", **report["output_paths"])]}

    def route(state):

        return state["next_action"]


    # ======================================
    # 14. LangGraph Node 등록
    # ======================================

    graph = StateGraph(KEDUState)

    nodes = {
        "supervisor": supervisor_node,
        "task_generator": task_generator_node,
        "task_review": task_review_node,
        "learner": learner_node,
        "evaluator": evaluator_node,
        "evaluation_review": evaluation_review_node,
        "concept_agent": concept_agent_node,
        "concept_review_required":
            concept_review_required_node,
        "learner_review": learner_review_node,
        "meta_evaluator": meta_evaluator_node,
        "report_review": report_review_node,
        "report_storage": report_storage_node
    }

    for name, node in nodes.items():

        graph.add_node(name, node)


    # ======================================
    # 15. Edge 연결
    # ======================================

    graph.add_edge(START, "supervisor")

    graph.add_conditional_edges(
        "supervisor",
        route,
        {
            "task_generator": "task_generator"
        }
    )

    graph.add_conditional_edges(
        "task_generator",
        route,
        {
            "task_review": "task_review"
        }
    )

    graph.add_conditional_edges(
        "task_review",
        route,
        {
            "learner": "learner",
            "task_generator": "task_generator",
            "aborted": END
        }
    )

    graph.add_edge(
        "learner",
        "evaluator"
    )

    graph.add_conditional_edges(
        "evaluator",
        route,
        {
            "task_generator": "task_generator",
            "concept_agent": "concept_agent",
            "evaluation_review": "evaluation_review",
            "meta_evaluator": "meta_evaluator"
        }
    )

    graph.add_edge(
        "evaluation_review",
        END
    )

    graph.add_conditional_edges(
        "concept_agent",
        route,
        {
            "learner_review": "learner_review",
            "concept_review_required":
                "concept_review_required"
        }
    )

    graph.add_conditional_edges(
        "concept_review_required",
        route,
        {
            "concept_agent": "concept_agent",
            "aborted": END
        }
    )

    graph.add_edge(
        "learner_review",
        "supervisor"
    )

    graph.add_edge(
        "meta_evaluator",
        "report_review"
    )

    graph.add_conditional_edges(
        "report_review",
        route,
        {
            "meta_evaluator": "meta_evaluator",
            "aborted": END,
            "report_storage": "report_storage"
        }
    )
    graph.add_edge("report_storage", END)


    # ======================================
    # 16. Checkpointer 및 Compile
    # ======================================

    if checkpointer is None:

        checkpointer = InMemorySaver()

    workflow = graph.compile(
        checkpointer=checkpointer
    )

    return workflow

