
import json
from pathlib import Path
from copy import deepcopy

from jsonschema import Draft202012Validator


# ==========================================
# 1. 기본 설정
# ==========================================

ROOT_DIR = Path(__file__).resolve().parents[1]

EVALUATION_DIR = ROOT_DIR / "data/evaluation"

PROMPT_PATH = EVALUATION_DIR / "01_prompt_template.json"

REPORT_SCHEMA_PATH = EVALUATION_DIR / "05_report.schema.json"

NARRATIVE_SCHEMA_PATH = EVALUATION_DIR / "10_report_narrative.schema.json"


# ==========================================
# 2. Evaluation Configuration Loader
# ==========================================

class EvaluationConfig:

    def __init__(self):

        # 평가 설정 파일 로딩
        self.config = self.load_json(PROMPT_PATH)

        # 리포트 Schema 로딩
        self.report_schema = self.load_json(
            REPORT_SCHEMA_PATH
        )

        self.narrative_schema = self.load_json(
            NARRATIVE_SCHEMA_PATH
        )

        # 설정 파일 검증
        self.validate_config()

        print("Evaluation Configuration initialized")
        print("Version:", self.config["version"])
        print("Status:", self.config["status"])


    # ==========================================
    # 3. JSON 파일 로딩
    # ==========================================

    @staticmethod
    def load_json(path):

        if not path.exists():
            raise FileNotFoundError(path)

        with open(path, encoding="utf-8") as f:
            return json.load(f)


    # ==========================================
    # 4. Configuration 검증
    # ==========================================

    def validate_config(self):

        required_keys = [
            "version",
            "status",
            "scope",
            "runtime_rules",
            "input_contract",
            "level_profile_template",
            "task_types",
            "writing_rubric_demo",
            "score_policy",
            "error_taxonomy",
            "prompt_templates",
            "report_display"
        ]

        for key in required_keys:

            if key not in self.config:
                raise KeyError(f"Missing config key: {key}")

        for stage in ["generation", "evaluation", "reporting"]:

            if stage not in self.config["prompt_templates"]:
                raise KeyError(f"Missing prompt: {stage}")

        # JSON Schema 자체의 유효성 검증
        Draft202012Validator.check_schema(
            self.report_schema
        )

        Draft202012Validator.check_schema(
            self.narrative_schema
        )


    # ==========================================
    # 5. 공통 실행 규칙
    # ==========================================

    def get_runtime_rules(self):

        return deepcopy(self.config["runtime_rules"])


    # ==========================================
    # 6. 학습 수준 설정
    # ==========================================

    def get_level_profile(self):

        return deepcopy(
            self.config["level_profile_template"]
        )


    # ==========================================
    # 7. 문제 유형 조회
    # ==========================================

    def get_task_types(self, domain=None):

        task_types = self.config["task_types"]["categories"]

        if domain is not None:

            task_types = [
                task for task in task_types
                if task["domain"] == domain
            ]

        return deepcopy(task_types)


    def get_task_type(self, code):

        for task in self.get_task_types():

            if task["code"] == code:
                return task

        raise KeyError(f"Unknown task type: {code}")


    # ==========================================
    # 8. 채점 기준 및 루브릭
    # ==========================================

    def get_score_policy(self):

        return deepcopy(self.config["score_policy"])


    def get_writing_rubric(self):

        return deepcopy(
            self.config["writing_rubric_demo"]
        )


    # ==========================================
    # 9. 오류 분류 기준
    # ==========================================

    def get_error_taxonomy(self):

        return deepcopy(self.config["error_taxonomy"])


    # ==========================================
    # 10. Agent 프롬프트 조회
    # ==========================================

    def get_prompt(self, stage):

        prompts = self.config["prompt_templates"]

        if stage not in prompts:
            raise KeyError(f"Unknown prompt stage: {stage}")

        return deepcopy(prompts[stage])


    def get_input_contract(self, stage):

        return deepcopy(
            self.config["input_contract"][stage]
        )


    # ==========================================
    # 11. 리포트 출력 설정
    # ==========================================

    def get_report_display(self):

        return deepcopy(self.config["report_display"])


    # ==========================================
    # 12. 생성된 리포트 검증
    # ==========================================

    def validate_report(self, report):

        validator = Draft202012Validator(
            self.report_schema
        )

        validator.validate(report)

        return True


    def validate_narrative(self, narrative):

        validator = Draft202012Validator(
            self.narrative_schema
        )

        validator.validate(narrative)

        return True
