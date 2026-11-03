from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    data_dir: Path = PROJECT_DIR / "data"
    credentials_dir: Path = PROJECT_DIR / "credentials"
    section_aliases_file: Path = BACKEND_DIR / "config" / "section_aliases.yaml"

    embedding_model: str = "BAAI/bge-base-en-v1.5"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    model_device: str = "cpu"
    similarity_threshold: float = 0.70
    max_upload_mb: int = 10

    llm_provider: str = "openrouter"
    # Reasoning models spend part of this budget thinking before they answer.
    llm_max_tokens: int = 2048
    openrouter_api_key: str = ""
    openrouter_models: list[str] = [
        "openai/gpt-oss-120b:free",
        "qwen/qwen3-next-80b-a3b-instruct:free",
        "google/gemma-4-31b-it:free",
        "nvidia/nemotron-3-super-120b-a12b:free",
        "openai/gpt-oss-20b:free",
    ]
    groq_api_key: str = ""
    groq_models: list[str] = [
        "qwen/qwen3.6-27b",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3-32b",
    ]
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_deployment: str = ""
    azure_openai_api_version: str = "2024-10-21"

    # Lets the Settings page save API keys into backend/.env. Local development only:
    # set ALLOW_UI_KEY_ENTRY=false when deployed (keys then come from Azure Key Vault).
    allow_ui_key_entry: bool = True

    google_redirect_uri: str = "http://localhost:8000/"
    frontend_url: str = "http://localhost:5173"
    timezone: str = "Asia/Kolkata"
    cors_origins: list[str] = ["http://localhost:5173"]

    @property
    def db_path(self) -> Path:
        return self.data_dir / "rms.sqlite3"

    @property
    def checkpoint_db_path(self) -> Path:
        return self.data_dir / "workflow_checkpoints.sqlite3"

    @property
    def qdrant_path(self) -> Path:
        return self.data_dir / "qdrant"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def google_client_secrets_file(self) -> Path:
        return self.credentials_dir / "google_oauth_client.json"

    @property
    def google_token_file(self) -> Path:
        return self.credentials_dir / "google_token.json"


ENV_FILE = BACKEND_DIR / ".env"


def update_env_file(values: dict[str, str]) -> None:
    """Set KEY=value lines in backend/.env, keeping every other line as it is."""
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    remaining = dict(values)
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in remaining:
            lines[i] = f"{key}={remaining.pop(key)}"
    lines += [f"{key}={value}" for key, value in remaining.items()]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ENV_FILE.chmod(0o600)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    for folder in (settings.data_dir, settings.credentials_dir, settings.upload_dir / "jd", settings.upload_dir / "resumes"):
        folder.mkdir(parents=True, exist_ok=True)
    return settings
