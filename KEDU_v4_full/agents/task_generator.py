
import json

from copy import deepcopy
from uuid import uuid4
from datetime import datetime, timezone

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

from config.settings import (
    get_llm,
    LOG_DIR
)

from utils.evaluation_config import EvaluationConfig

from utils.context_builder import (
    convert_concept_chunk,
    build_level_profile
)

from utils.task_validation import TaskValidator

from schemas.task import GenerationOutput

from state import KEDUState


class TaskGeneratorAgent:

    # ==========================================
    # 0. 초기화
    # ==========================================

    def __init__(self, evaluation_config=None):

        self.llm = get_llm()

        self.config = (
            evaluation_config or EvaluationConfig()
        )

        self.validator = TaskValidator(
            evaluation_config=self.config,
            llm=self.llm
        )

        # 최초 생성 이후 최대 수정 횟수
        self.max_revisions = 3


    # ==========================================
    # 1. 과제 생성 모드 확인
    # ==========================================

    def get_generation_mode(self, state):

        if state["assessment_mode"] == "summative":
            return "summative"

        if state["retry_count"] > 0:
            return "retry"

        return "initial"


    # ==========================================
    # 2. 학습 목표 선택
    # ==========================================

    def select_objectives(self, state):

        if state["assessment_mode"] == "summative":

            return state["learning_objectives"]

        return [
            state["current_objective"]
        ]


    # ==========================================
    # 3. 학습 목표에 해당하는 개념 추출
    # ==========================================

    def select_concepts(self, state):

        objectives = self.select_objectives(state)

        target_ids = {
            concept_id
            for objective in objectives
            for concept_id in objective["target_concept_ids"]
        }

        concepts = [
            chunk
            for chunk in state["retrieved_context"]
            if chunk["id"] in target_ids
        ]

        found_ids = {
            chunk["id"]
            for chunk in concepts
        }

        if not concepts or found_ids != target_ids:

            raise ValueError(
                f"Missing target concepts: "
                f"{target_ids - found_ids}"
            )

        return concepts


    # ==========================================
    # 4. 출제 유형 선택
    # ==========================================

    def select_blueprints(self, state):

        objectives = self.select_objectives(state)

        codes = list(dict.fromkeys(
            code
            for objective in objectives
            for code in objective["suggested_task_types"]
        ))

        # 이미지 기반 V1 문항은 현재 제외
        codes = [
            code for code in codes
            if code != "V1"
        ]

        if not codes:

            raise ValueError(
                "No supported task types available"
            )

        return [
            self.config.get_task_type(code)
            for code in codes
        ]


    # ==========================================
    # 5. 이전 과제 이력 조회
    # ==========================================

    def get_previous_attempts(self, state):

        if state["assessment_mode"] == "summative":
            return []

        objective_id = (
            state["current_objective"]["objective_id"]
        )

        return [
            attempt
            for attempt in state["learning_history"]
            if attempt.get("objective_id") == objective_id
        ]


    # ==========================================
    # 6. LLM 입력 구성
    # ==========================================

    def build_input(self, state):

        mode = self.get_generation_mode(state)

        objectives = self.select_objectives(state)

        concepts = self.select_concepts(state)

        blueprints = self.select_blueprints(state)

        # 종합평가 문항 수
        if mode == "summative":

            item_count = max(
                10,
                len(objectives),
                len(concepts)
            )

        # 초기 과제 및 재과제 문항 수
        else:

            item_count = max(
                5,
                len(concepts)
            )

        generation_request = {

            "mode": mode,

            "item_count": item_count,

            "objectives": objectives,

            "previous_attempts": (
                self.get_previous_attempts(state)
            ),

            "requirements": [

                "모든 목표 개념을 최소 한 번 평가한다.",

                "제공된 문제 유형만 사용한다.",

                "문제 유형별 출제 기준을 준수한다.",

                "이전 문항을 그대로 반복하지 않는다.",

                "재과제는 이전 오답과 오류를 참고한다.",

                "정답과 채점 기준을 명시한다.",

                "검토되지 않은 문항은 초안으로 유지한다.",

                "지정된 문항 수를 정확히 생성한다.",

                # 선택형 문항
                "선택형 문항의 accepted_answers는 "
                "options에 포함된 정답 문자열과 "
                "정확히 일치해야 한다.",

                "선택지 번호나 알파벳만 "
                "정답으로 기록하지 않는다.",

                "단일 정답 선택형 문항에는 "
                "하나의 정답만 기록한다.",

                "선택지 사이에 복수 정답이 "
                "존재하지 않도록 한다.",

                "정답 위치에 의존하는 선택지나 "
                "정답 설명을 작성하지 않는다.",

                # 서답형 문항
                "선택지가 없는 서답형 문항은 "
                "options를 null로 설정한다.",

                "서답형 문항의 accepted_answers에는 "
                "실제 허용 가능한 정답을 기록한다.",

                # 빈칸 문항
                "빈칸 문항은 정답을 실제 빈칸에 "
                "삽입했을 때 완전하고 자연스러운 "
                "문장이 되어야 한다.",

                "빈칸 앞에 기본형이나 어간을 "
                "중복하여 제시하지 않는다.",

                "기본형은 필요한 경우 별도의 "
                "괄호 안에 제시한다.",

                # 평가 차원
                "문법 의미와 기능을 선택하는 문항은 "
                "meaning을 평가한다.",

                "목표 문법이 이미 제시되고 활용형만 "
                "작성하는 문항은 form을 평가한다.",

                "실제 평가하는 차원만 "
                "assessed_dimensions에 기록한다.",

                # 채점 기준
                "answer_key_or_rubric과 accepted_answers의 "
                "정답 정보가 서로 모순되지 않아야 한다.",

                "known_errors의 오류 분류와 "
                "평가 차원이 일치해야 한다.",

                # 문항 품질
                "문항의 stimulus와 instruction에 "
                "정답이나 채점 기준을 노출하지 않는다.",

                "문법적으로 정확하고 자연스러운 "
                "한국어 문장을 사용한다.",

                "정답을 결정하는 데 필요한 "
                "문맥 정보를 충분히 제공한다.",

                # 선수 학습 범위
                "선수 학습 어휘 정보가 부족하면 "
                "확인 불가 상태를 명시한다.",

                "확인되지 않은 어휘를 실제 학습 범위 "
                "밖이라고 단정하지 않는다."
            ]
        }

        return {

            "retrieved_context": [
                convert_concept_chunk(chunk)
                for chunk in concepts
            ],

            "level_profile": build_level_profile(
                state,
                state["retrieved_context"],
                self.config
            ),

            "selected_blueprints": blueprints,

            "generation_request": generation_request
        }


    # ==========================================
    # 7. LLM 문항 생성
    # ==========================================

    def generate(self, inputs):

        prompt = self.config.get_prompt(
            "generation"
        )

        structured_llm = (
            self.llm.with_structured_output(
                GenerationOutput,
                method="function_calling",
                strict=False
            )
        )

        system_content = {

            "system": prompt["system"],

            "runtime_rules": (
                self.config.get_runtime_rules()
            ),

            "output_contract": (
                prompt["output_contract"]
            ),

            "error_taxonomy": (
                self.config.get_error_taxonomy()
            )
        }

        messages = [

            SystemMessage(
                content=json.dumps(
                    system_content,
                    ensure_ascii=False
                )
            ),

            HumanMessage(
                content=json.dumps(
                    {
                        "instruction": prompt["user"],
                        "inputs": inputs
                    },
                    ensure_ascii=False
                )
            )
        ]

        print("\nGenerating assessment items...")

        output = structured_llm.invoke(messages)

        print("Assessment generation completed")

        return output


    # ==========================================
    # 8. JSON 로그 저장
    # ==========================================

    def save_json_log(self, prefix, data):

        LOG_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        log_id = str(uuid4())

        log_path = (
            LOG_DIR / f"{prefix}_{log_id}.json"
        )

        # 학습자 응답 및 정답 로그 접근 권한 제한
        with log_path.open(
            "x",
            encoding="utf-8"
        ) as f:

            log_path.chmod(0o600)

            json.dump(
                data,
                f,
                ensure_ascii=False,
                indent=2
            )

        print("Log saved:", log_path)

        return log_path


    # ==========================================
    # 9. 문항 생성 로그 저장
    # ==========================================

    def save_generation_log(
        self,
        inputs,
        output,
        stage="initial"
    ):

        return self.save_json_log(

            "task_generation",

            {

                "timestamp": datetime.now(
                    timezone.utc
                ).isoformat(),

                "stage": stage,

                "inputs": inputs,

                "output": output.model_dump(
                    by_alias=True
                )
            }
        )


    # ==========================================
    # 10. 검증 실패 문항 출력
    # ==========================================

    def print_invalid_item(
        self,
        item,
        reason
    ):

        print("\n===== INVALID ITEM =====")

        print("Reason:", reason)

        print("Item ID:", item.item_id)

        print("Task Types:", item.type_codes)

        print("Options:", item.options)

        print(
            "Accepted Answers:",
            item.accepted_answers
        )

        print(
            "Scoring Mode:",
            item.scoring_mode
        )

        print(json.dumps(
            item.model_dump(by_alias=True),
            ensure_ascii=False,
            indent=2
        ))

        print("========================")


    # ==========================================
    # 11. Python 구조 검증
    # ==========================================

    def validate_task(self, output, inputs):

        print("\nValidating assessment structure...")

        # 생성 상태 확인
        if output.status != "draft":

            raise ValueError(
                f"Missing evidence: "
                f"{output.missing_evidence}"
            )

        # 문항 수 확인
        expected_count = (
            inputs["generation_request"]["item_count"]
        )

        if len(output.items) != expected_count:

            raise ValueError(
                f"Invalid item count: "
                f"expected={expected_count}, "
                f"actual={len(output.items)}"
            )

        # 실제 검색된 Chunk ID
        valid_ids = {
            chunk["chunk_id"]
            for chunk in inputs["retrieved_context"]
        }

        # 허용된 문제 유형
        task_domains = {
            task["code"]: task["domain"]
            for task in inputs["selected_blueprints"]
        }

        item_ids = set()

        covered_targets = set()

        for item in output.items:

            # ----------------------------------
            # 11-1. 문항 ID 중복 검증
            # ----------------------------------

            if item.item_id in item_ids:

                raise ValueError(
                    f"Duplicate item ID: {item.item_id}"
                )

            item_ids.add(item.item_id)

            # ----------------------------------
            # 11-2. 학습 목표 ID 검증
            # ----------------------------------

            if not set(item.target_ids).issubset(
                valid_ids
            ):

                self.print_invalid_item(
                    item,
                    "Invalid target ID"
                )

                raise ValueError(
                    "Invalid target ID"
                )

            # ----------------------------------
            # 11-3. 출처 Chunk ID 검증
            # ----------------------------------

            if not set(
                item.source_chunk_ids
            ).issubset(valid_ids):

                self.print_invalid_item(
                    item,
                    "Invalid source chunk ID"
                )

                raise ValueError(
                    "Invalid source chunk ID"
                )

            covered_targets.update(
                item.target_ids
            )

            # ----------------------------------
            # 11-4. 문제 유형 검증
            # ----------------------------------

            for code in item.type_codes:

                if code not in task_domains:

                    self.print_invalid_item(
                        item,
                        f"Invalid task type: {code}"
                    )

                    raise ValueError(
                        f"Invalid task type: {code}"
                    )

                if task_domains[code] != item.domain:

                    self.print_invalid_item(
                        item,
                        "Task domain mismatch"
                    )

                    raise ValueError(
                        f"Task domain mismatch: {code}"
                    )

            # ----------------------------------
            # 11-5. 선택지 검증
            # ----------------------------------

            if item.options is not None:

                if len(item.options) < 2:

                    self.print_invalid_item(
                        item,
                        "Insufficient options"
                    )

                    raise ValueError(
                        "Insufficient options"
                    )

                if len(item.options) != len(
                    set(item.options)
                ):

                    self.print_invalid_item(
                        item,
                        "Duplicate options"
                    )

                    raise ValueError(
                        "Duplicate options"
                    )

            # ----------------------------------
            # 11-6. 정답 검증
            # ----------------------------------

            if item.scoring_mode != "rubric":

                if not item.accepted_answers:

                    self.print_invalid_item(
                        item,
                        "Missing accepted answers"
                    )

                    raise ValueError(
                        "Missing accepted answers"
                    )

                if item.options is not None:

                    if not set(
                        item.accepted_answers
                    ).issubset(set(item.options)):

                        self.print_invalid_item(
                            item,
                            "Accepted answer not in options"
                        )

                        raise ValueError(
                            f"Accepted answer not in options: "
                            f"{item.item_id}"
                        )

            # ----------------------------------
            # 11-7. 단일 정답 G1 문항 검증
            # ----------------------------------

            if "G1" in item.type_codes:

                if item.options is None:

                    raise ValueError(
                        "G1 item requires options"
                    )

                if len(item.accepted_answers) != 1:

                    raise ValueError(
                        "G1 item requires one correct answer"
                    )

            # ----------------------------------
            # 11-8. G3 문항 검증
            # ----------------------------------

            if "G3" in item.type_codes:

                if item.options is not None:

                    raise ValueError(
                        "G3 item must not have options"
                    )

                if set(item.assessed_dimensions) != {
                    "form"
                }:

                    raise ValueError(
                        "G3 item must assess form only"
                    )

            print(
                f"Item {item.item_id}: PASS"
            )

        # --------------------------------------
        # 11-9. 전체 학습 목표 포함 여부
        # --------------------------------------

        if covered_targets != valid_ids:

            missing_targets = (
                valid_ids - covered_targets
            )

            raise ValueError(
                f"Incomplete target coverage: "
                f"{missing_targets}"
            )

        print("\nStructure Validation: PASS")

        return True


    # ==========================================
    # 12. Validation & Revision Loop
    # ==========================================

    def validate_and_revise(
        self,
        output,
        inputs
    ):

        validation_history = []

        generation_logs = []

        for revision_count in range(
            self.max_revisions + 1
        ):

            round_number = revision_count + 1

            print(
                f"\n===== Validation Round "
                f"{round_number} ====="
            )

            # ----------------------------------
            # 12-1. Python 구조 검증
            # ----------------------------------

            try:

                self.validate_task(
                    output,
                    inputs
                )

            except ValueError as error:

                record = {

                    "round": round_number,

                    "stage": "structure",

                    "status": "failed",

                    "error": str(error)
                }

                validation_history.append(record)

                self.save_json_log(
                    "task_validation",
                    record
                )

                # 근거 부족은 재생성으로 해결하지 않음
                if output.status == "needs_more_evidence":

                    raise RuntimeError(
                        f"Insufficient source evidence: "
                        f"{output.missing_evidence}"
                    ) from error

                # 최대 수정 횟수 초과
                if revision_count >= self.max_revisions:

                    raise RuntimeError(
                        "Maximum revision attempts exceeded"
                    ) from error

                print(
                    "Structure validation failed:",
                    error
                )

                print("Regenerating assessment...")

                # 기존 입력 보존
                regeneration_inputs = deepcopy(inputs)

                regeneration_inputs[
                    "generation_request"
                ]["previous_generation_error"] = str(error)

                regeneration_inputs[
                    "generation_request"
                ]["previous_invalid_output"] = (
                    output.model_dump(by_alias=True)
                )

                # 구조 오류는 전체 재생성
                output = self.generate(
                    regeneration_inputs
                )

                log_path = self.save_generation_log(
                    regeneration_inputs,
                    output,
                    stage="regeneration"
                )

                generation_logs.append(
                    str(log_path)
                )

                continue

            # 구조 검증 통과 기록
            validation_history.append({

                "round": round_number,

                "stage": "structure",

                "status": "passed"
            })

            # ----------------------------------
            # 12-2. LLM 언어 및 문항 검증
            # ----------------------------------

            print(
                "\nRunning language and item validation..."
            )

            validation = self.validator.validate(
                output,
                inputs
            )

            failed_items = (
                self.validator.get_failed_items(
                    validation
                )
            )

            warnings = (
                self.validator.get_warnings(
                    validation
                )
            )

            record = {

                "round": round_number,

                "stage": "language_and_item",

                "status": (
                    "failed"
                    if failed_items
                    else "passed"
                ),

                "failed_item_count": len(failed_items),

                "warning_count": len(warnings),

                "result": validation.model_dump()
            }

            validation_history.append(record)

            self.save_json_log(
                "task_validation",
                record
            )

            print(
                "Failed items:",
                len(failed_items)
            )

            print(
                "Warnings:",
                len(warnings)
            )

            # ----------------------------------
            # 12-3. 모든 검증 통과
            # ----------------------------------

            if not failed_items:

                print(
                    "Language and Item Validation: PASS"
                )

                return (

                    output,

                    validation_history,

                    warnings,

                    revision_count,

                    generation_logs
                )

            # ----------------------------------
            # 12-4. 최대 수정 횟수 확인
            # ----------------------------------

            if revision_count >= self.max_revisions:

                raise RuntimeError(
                    "Item validation failed after "
                    "maximum revision attempts"
                )

            # ----------------------------------
            # 12-5. 실패 문항만 수정
            # ----------------------------------

            print("\n===== Revising Items =====")

            for item in failed_items:

                print(json.dumps(
                    item,
                    ensure_ascii=False,
                    indent=2
                ))

            output = self.validator.revise(
                output,
                inputs,
                failed_items
            )

            log_path = self.save_generation_log(
                inputs,
                output,
                stage="revision"
            )

            generation_logs.append(
                str(log_path)
            )

            print("Revision completed")

        raise RuntimeError(
            "Validation loop ended unexpectedly"
        )


    # ==========================================
    # 13. 학습자용 문항 분리
    # ==========================================

    def get_learner_view(self, task):

        return {

            "task_id": task["task_id"],

            "mode": task["mode"],

            "items": [

                {
                    "item_id": item["item_id"],

                    "stimulus": item["stimulus"],

                    "instruction": item["instruction"],

                    "response_format": item["response_format"],

                    "options": item["options"]
                }

                for item in task["items"]
            ]
        }


    # ==========================================
    # 14. Agent 실행
    # ==========================================

    def run(self, state: KEDUState):
        from agents.writing_pipeline import generate_task
        return generate_task(self, state)
