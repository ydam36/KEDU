
import re
import unicodedata

from config.settings import TASK_PASS_SCORE

from schemas.evaluation import (
    LearnerResponse,
    ItemScore,
    TaskScore,
    DimensionResults
)


# 평가 차원과 내부 Pydantic 필드 연결
DIMENSION_FIELD_MAP = {
    "meaning": "meaning",
    "form": "form",
    "register": "register_result",
    "task": "task"
}


# Evaluation Configuration의 오류 유형
VALID_ERROR_CODES = {
    "LEXICAL_DISTINCTION",
    "MEANING_FUNCTION",
    "MORPHOLOGY",
    "ORTHOGRAPHY",
    "REGISTER",
    "TASK_OMISSION"
}


class RuleBasedScorer:

    # ==========================================
    # 0. 초기화
    # ==========================================

    def __init__(self, pass_score=TASK_PASS_SCORE):

        if not 0 <= pass_score <= 100:

            raise ValueError(
                "Invalid pass score"
            )

        self.pass_score = pass_score


    # ==========================================
    # 1. 학습자 응답 검증
    # ==========================================

    def validate_responses(
        self,
        task,
        learner_response
    ):

        if task["task_id"] != learner_response.task_id:

            raise ValueError(
                "Task ID mismatch"
            )

        item_ids = [
            item["item_id"]
            for item in task["items"]
        ]

        if not item_ids:

            raise ValueError(
                "Empty task"
            )

        if len(item_ids) != len(set(item_ids)):

            raise ValueError(
                "Duplicate task item IDs"
            )

        response_ids = [
            response.item_id
            for response in learner_response.responses
        ]

        if len(response_ids) != len(set(response_ids)):

            raise ValueError(
                "Duplicate response IDs"
            )

        unknown_ids = (
            set(response_ids) - set(item_ids)
        )

        if unknown_ids:

            raise ValueError(
                f"Unknown response IDs: {unknown_ids}"
            )

        for response in learner_response.responses:

            has_answer = bool(
                response.answer
                and response.answer.strip()
            )

            if (
                response.response_status == "answered"
                and not has_answer
            ):

                raise ValueError(
                    f"Empty answered response: "
                    f"{response.item_id}"
                )

            if (
                response.response_status != "answered"
                and has_answer
            ):

                raise ValueError(
                    f"Inconsistent response status: "
                    f"{response.item_id}"
                )

        return True


    # ==========================================
    # 2. 응답 정규화
    # ==========================================

    @staticmethod
    def normalize_answer(
        answer,
        normalization
    ):

        # 한글 Unicode 표현 통일
        normalized = unicodedata.normalize(
            "NFC",
            answer
        )

        # 앞뒤 공백 제거
        normalized = normalized.strip()

        applied = []

        if normalized != answer:

            applied.append(
                "unicode_or_outer_whitespace"
            )

        # 띄어쓰기 차이를 허용하는 경우
        if normalization.get("spacing") == "ignore":

            without_spaces = re.sub(
                r"\s+",
                "",
                normalized
            )

            if without_spaces != normalized:

                applied.append(
                    "spacing_ignored"
                )

            normalized = without_spaces

        return normalized, applied


    # ==========================================
    # 3. 평가 차원별 결과 생성
    # ==========================================

    @staticmethod
    def build_dimension_results(
        item,
        status,
        known_error=None
    ):

        dimensions = DimensionResults()

        assessed = item.get(
            "assessed_dimensions",
            []
        )

        # --------------------------------------
        # 3-1. 정답
        # --------------------------------------

        if status == "correct":

            for dimension in assessed:

                field = DIMENSION_FIELD_MAP.get(
                    dimension
                )

                if field is not None:

                    setattr(
                        dimensions,
                        field,
                        True
                    )

        # --------------------------------------
        # 3-2. 오답
        # --------------------------------------

        elif status == "incorrect":

            # 등록된 오류의 평가 차원 정보
            if isinstance(known_error, dict):

                known_dimensions = known_error.get(
                    "dimension_results",
                    {}
                )

                if isinstance(known_dimensions, dict):

                    for dimension in assessed:

                        field = DIMENSION_FIELD_MAP.get(
                            dimension
                        )

                        value = known_dimensions.get(
                            dimension
                        )

                        if (
                            field is not None
                            and isinstance(value, bool)
                        ):

                            setattr(
                                dimensions,
                                field,
                                value
                            )

            # 단일 평가 차원 문항의 오답
            if len(assessed) == 1:

                field = DIMENSION_FIELD_MAP.get(
                    assessed[0]
                )

                if field is not None:

                    setattr(
                        dimensions,
                        field,
                        False
                    )

        return dimensions


    # ==========================================
    # 4. 등록된 오류 정보 추출
    # ==========================================

    @staticmethod
    def extract_known_error(known_error):

        if not isinstance(known_error, dict):

            return {
                "error_codes": [],
                "observed_error": None,
                "suggested_feedback": ""
            }

        # 복수 오류 코드
        raw_codes = known_error.get(
            "error_codes",
            []
        )

        if isinstance(raw_codes, str):

            raw_codes = [raw_codes]

        if not isinstance(raw_codes, list):

            raw_codes = []

        # 단일 오류 코드 형식도 지원
        single_code = known_error.get(
            "error_code"
        )

        if isinstance(single_code, str):

            raw_codes = [
                *raw_codes,
                single_code
            ]

        # 유효한 오류 코드만 저장
        error_codes = list(dict.fromkeys(
            code
            for code in raw_codes
            if (
                isinstance(code, str)
                and code in VALID_ERROR_CODES
            )
        ))

        observed_error = known_error.get(
            "observed_error"
        )

        if not isinstance(observed_error, str):

            observed_error = None

        feedback = known_error.get(
            "suggested_feedback",
            ""
        )

        if not isinstance(feedback, str):

            feedback = ""

        return {

            "error_codes": error_codes,

            "observed_error": observed_error,

            "suggested_feedback": feedback
        }


    # ==========================================
    # 5. 개별 문항 채점
    # ==========================================

    def score_item(
        self,
        item,
        response,
        attempt_id
    ):

        answer = (
            response.answer
            if response is not None
            else None
        )

        response_status = (
            response.response_status
            if response is not None
            else "not_attempted"
        )

        scoring_mode = item["scoring_mode"]

        result = {

            "attempt_id": attempt_id,

            "item_id": item["item_id"],

            "domain": item["domain"],

            "type_codes": item["type_codes"],

            "target_ids": item["target_ids"],

            "source_chunk_ids": item["source_chunk_ids"],

            "learner_answer": answer,

            "response_status": response_status,

            "scoring_mode": scoring_mode,

            "status": "review_required",

            "earned_score": None,

            "max_score": 1,

            "scoring_method": "pending_review",

            "dimension_results": DimensionResults()
        }

        # --------------------------------------
        # 5-1. 쓰기 루브릭 문항
        # --------------------------------------

        if scoring_mode == "rubric":

            # 검증된 루브릭이 연결되기 전까지
            # 임의의 배점이나 점수를 부여하지 않음

            result.update({

                "max_score": None,

                "review_reason": (
                    "Validated task-specific rubric required"
                )
            })

            return ItemScore(**result)

        # --------------------------------------
        # 5-2. 미응답 및 미응시
        # --------------------------------------

        if response_status != "answered":

            result.update({

                "status": "unanswered",

                "earned_score": 0,

                "scoring_method": "rule_based"
            })

            return ItemScore(**result)

        # --------------------------------------
        # 5-3. 정답 및 응답 정규화
        # --------------------------------------

        normalization = item.get(
            "normalization",
            {}
        )

        accepted_answers = item.get(
            "accepted_answers",
            []
        )

        if not accepted_answers:

            raise ValueError(
                f"Missing answer key: "
                f"{item['item_id']}"
            )

        normalized_answer, applied = (
            self.normalize_answer(
                answer,
                normalization
            )
        )

        normalized_keys = {

            self.normalize_answer(
                accepted,
                normalization
            )[0]

            for accepted in accepted_answers
        }

        result["normalization_applied"] = (
            ", ".join(applied)
            if applied
            else None
        )

        # --------------------------------------
        # 5-4. 선택형 문항 유효성 확인
        # --------------------------------------

        options = item.get("options")

        if options is not None:

            normalized_options = [

                self.normalize_answer(
                    option,
                    normalization
                )[0]

                for option in options
            ]

            # 정규화 이후 중복 선택지 확인
            if len(normalized_options) != len(
                set(normalized_options)
            ):

                result["review_reason"] = (
                    "Ambiguous normalized options"
                )

                return ItemScore(**result)

            # 정답이 선택지에 포함되는지 확인
            if not normalized_keys.issubset(
                set(normalized_options)
            ):

                result["review_reason"] = (
                    "Answer key not found in options"
                )

                return ItemScore(**result)

            # 응답이 실제 선택지에 해당하는지 확인
            if normalized_answer not in normalized_options:

                result["review_reason"] = (
                    "Response does not match any option"
                )

                return ItemScore(**result)

        # --------------------------------------
        # 5-5. 정답 일치 확인
        # --------------------------------------

        if normalized_answer in normalized_keys:

            result.update({

                "status": "correct",

                "earned_score": 1,

                "scoring_method": "rule_based",

                "dimension_results": (
                    self.build_dimension_results(
                        item,
                        "correct"
                    )
                )
            })

            return ItemScore(**result)

        # --------------------------------------
        # 5-6. 사전에 정의된 오답 검색
        # --------------------------------------

        known_errors = item.get(
            "known_errors",
            {}
        )

        matched_error = None

        if isinstance(known_errors, dict):

            for error_answer, error_info in known_errors.items():

                normalized_error, _ = (
                    self.normalize_answer(
                        error_answer,
                        normalization
                    )
                )

                if normalized_answer == normalized_error:

                    matched_error = error_info

                    break

        # --------------------------------------
        # 5-7. 확인 가능한 오답 처리
        # --------------------------------------

        confirmed_incorrect = (

            options is not None

            or matched_error is not None
        )

        if confirmed_incorrect:

            error_info = self.extract_known_error(
                matched_error
            )

            result.update({

                "status": "incorrect",

                "earned_score": 0,

                "scoring_method": "rule_based",

                "dimension_results": (
                    self.build_dimension_results(
                        item,
                        "incorrect",
                        matched_error
                    )
                ),

                "error_codes": (
                    error_info["error_codes"]
                ),

                "observed_error": (
                    error_info["observed_error"]
                ),

                "suggested_feedback": (
                    error_info["suggested_feedback"]
                )
            })

            return ItemScore(**result)

        # --------------------------------------
        # 5-8. 판단이 불확실한 답안
        # --------------------------------------

        if scoring_mode == "lemma":

            reason = (
                "Lemma equivalence requires verification"
            )

        elif scoring_mode == "exact":

            reason = (
                "Unlisted answer requires review"
            )

        else:

            reason = (
                "Answer outside accepted answer list"
            )

        result["review_reason"] = reason

        return ItemScore(**result)


    # ==========================================
    # 6. 전체 과제 점수 계산
    # ==========================================

    def aggregate_scores(
        self,
        task,
        attempt_id,
        item_results
    ):

        expected_ids = [
            item["item_id"]
            for item in task["items"]
        ]

        result_ids = [
            result.item_id
            for result in item_results
        ]

        # --------------------------------------
        # 6-1. 채점 결과 검증
        # --------------------------------------

        if (
            len(expected_ids) != len(result_ids)
            or len(result_ids) != len(set(result_ids))
            or set(expected_ids) != set(result_ids)
        ):

            raise ValueError(
                "Incomplete or duplicate item scores"
            )

        if any(
            result.attempt_id != attempt_id
            for result in item_results
        ):

            raise ValueError(
                "Attempt ID mismatch"
            )

        # 개별 문항 점수 범위 확인
        for result in item_results:

            if (
                result.earned_score is not None
                and result.max_score is not None
            ):

                if not (
                    0 <= result.earned_score
                    <= result.max_score
                ):

                    raise ValueError(
                        f"Invalid score: "
                        f"{result.item_id}"
                    )

        # --------------------------------------
        # 6-2. 응답 상태별 집계
        # --------------------------------------

        correct_count = sum(
            result.status == "correct"
            for result in item_results
        )

        incorrect_count = sum(
            result.status == "incorrect"
            for result in item_results
        )

        unanswered_count = sum(
            result.response_status == "unanswered"
            for result in item_results
        )

        not_attempted_count = sum(
            result.response_status == "not_attempted"
            for result in item_results
        )

        pending_count = sum(
            result.status == "review_required"
            or result.earned_score is None
            or result.max_score is None
            for result in item_results
        )

        # --------------------------------------
        # 6-3. 전체 배점 계산
        # --------------------------------------

        if any(
            result.max_score is None
            for result in item_results
        ):

            max_score = None

        else:

            max_score = sum(
                result.max_score
                for result in item_results
            )

        # --------------------------------------
        # 6-4. 미판정 문항 존재
        # --------------------------------------

        if pending_count > 0:

            earned_score = None

            task_score = None

            passed = None

            status = "review_required"

        # --------------------------------------
        # 6-5. 전체 과제 점수 확정
        # --------------------------------------

        else:

            if max_score is None or max_score <= 0:

                raise ValueError(
                    "Invalid maximum score"
                )

            earned_score = sum(
                result.earned_score
                for result in item_results
            )

            # 100점 기준 과제 점수
            raw_score = (
                earned_score / max_score * 100
            )

            # 형성평가에만 70점 기준 적용
            passed = (

                raw_score >= self.pass_score

                if task.get("assessment_mode") == "formative"

                else None
            )

            # State에서도 원점수 기준을 유지
            task_score = raw_score

            status = "completed"

        # --------------------------------------
        # 6-6. 최종 결과 반환
        # --------------------------------------

        return TaskScore(

            task_id=task["task_id"],

            attempt_id=attempt_id,

            total_items=len(item_results),

            correct_count=correct_count,

            incorrect_count=incorrect_count,

            unanswered_count=unanswered_count,

            not_attempted_count=not_attempted_count,

            pending_count=pending_count,

            earned_score=earned_score,

            max_score=max_score,

            task_score=task_score,

            passed=passed,

            status=status,

            item_results=item_results
        )


    # ==========================================
    # 7. 전체 과제 채점 실행
    # ==========================================

    def score_task(
        self,
        task,
        learner_response
    ):

        # 응답 데이터 구조 검증
        learner_response = (
            LearnerResponse.model_validate(
                learner_response
            )
        )

        # 응답 ID 및 상태 검증
        self.validate_responses(
            task,
            learner_response
        )

        # 문항별 응답 매핑
        response_map = {

            response.item_id: response

            for response in learner_response.responses
        }

        item_results = []

        # 개별 문항 채점
        for item in task["items"]:

            response = response_map.get(
                item["item_id"]
            )

            result = self.score_item(

                item=item,

                response=response,

                attempt_id=learner_response.attempt_id
            )

            item_results.append(result)

        # 전체 점수 계산
        return self.aggregate_scores(

            task=task,

            attempt_id=learner_response.attempt_id,

            item_results=item_results
        )
