
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI


# ==========================================
# 1. 프로젝트 경로
# ==========================================

ROOT_DIR = Path(__file__).resolve().parents[1]

# 환경변수 로딩
load_dotenv(ROOT_DIR / ".env")


# ==========================================
# 2. LLM 설정
# ==========================================

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

OPENAI_MODEL = os.getenv(
    "OPENAI_MODEL",
    "gpt-6-luna"
)

REASONING_EFFORT = os.getenv(
    "OPENAI_REASONING_EFFORT",
    "medium"
)


# ==========================================
# 3. Embedding 설정
# ==========================================

EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "BAAI/bge-m3"
)

EMBEDDING_DEVICE = os.getenv(
    "EMBEDDING_DEVICE",
    "cuda:0"
)


# ==========================================
# 4. Retrieval 설정
# ==========================================

CHROMA_DB_PATH = ROOT_DIR / "chroma_db"

CONCEPT_COLLECTION = "concept_db"

RETRIEVAL_TOP_K = int(
    os.getenv("RETRIEVAL_TOP_K", "5")
)


# ==========================================
# 5. Evaluation 설정
# ==========================================

EVALUATION_DIR = ROOT_DIR / "data/evaluation"

TASK_PASS_SCORE = float(
    os.getenv("TASK_PASS_SCORE", "70")
)

if not 0 <= TASK_PASS_SCORE <= 100:
    raise ValueError("Invalid task pass score")


# ==========================================
# 6. Output 및 Log 경로
# ==========================================

RUNTIME_DIR = Path(os.getenv("KEDU_RUNTIME_DIR", str(ROOT_DIR)))
OUTPUT_DIR = RUNTIME_DIR / "outputs"

LOG_DIR = RUNTIME_DIR / "logs"

LEARNING_PLAN_DIR = OUTPUT_DIR / "learning_plans"

LEARNING_HISTORY_DIR = OUTPUT_DIR / "learning_history"

ASSESSMENT_RESULT_DIR = OUTPUT_DIR / "assessment_results"

REPORT_DIR = OUTPUT_DIR / "reports"


# ==========================================
# 7. LLM 생성 함수
# ==========================================

def get_llm(model=None, reasoning_effort=None):

    if not OPENAI_API_KEY:
        raise ValueError("OPENAI_API_KEY is missing")

    return ChatOpenAI(
        model=model or OPENAI_MODEL,
        api_key=OPENAI_API_KEY,
        reasoning_effort=(
            reasoning_effort or REASONING_EFFORT
        ),
        timeout=180,
        max_retries=2
    )
