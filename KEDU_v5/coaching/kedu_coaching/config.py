from dataclasses import dataclass
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    database: Path
    textbook_url: str
    teacher_token: str
    llm_base_url: str
    llm_key: str
    llm_model: str
    llm_format: str
    app_token: str
    engine: str
    enable_ai: bool
    trusted_host_auth: bool = False

    @classmethod
    def from_env(cls):
        return cls(
            data_dir=Path(os.getenv("KEDU_DATA_DIR", str(ROOT / "data"))),
            database=Path(os.getenv("KEDU_DB_PATH", str(ROOT / "runtime/coaching.sqlite3"))),
            textbook_url=os.getenv("KEDU_TEXTBOOK_URL", "https://kedu-production-fd0c7de5.up.railway.app/"),
            teacher_token=os.getenv("KEDU_TEACHER_TOKEN", ""),
            llm_base_url=os.getenv("KEDU_LLM_BASE_URL", "https://api.openai.com/v1"),
            llm_key=os.getenv("KEDU_LLM_API_KEY", ""),
            llm_model=os.getenv("KEDU_LLM_MODEL", ""),
            llm_format=os.getenv("KEDU_LLM_FORMAT", "json_schema"),
            app_token=os.getenv("KEDU_APP_TOKEN", ""),
            engine=os.getenv("KEDU_ENGINE", "linear"),
            enable_ai=os.getenv("KEDU_ENABLE_AI", "0") == "1",
        )
