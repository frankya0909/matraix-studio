"""平台配置 —— 全部来自环境变量，带合理默认值。"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]  # backend/matraix_studio -> repo root


@lru_cache(maxsize=1)
def get_settings() -> "Settings":
    return Settings()


class Settings:
    """运行时设置。进程内缓存一份（settings.get_settings()）。"""

    def __init__(self) -> None:
        self.data_dir = Path(os.environ.get("MATRAIX_DATA_DIR", _REPO_ROOT / "data")).resolve()
        self.host = os.environ.get("MATRAIX_HOST", "0.0.0.0")
        self.port = int(os.environ.get("MATRAIX_PORT", "8765"))

        # ---- LLM（OpenAI 兼容接口）----
        self.llm_provider = os.environ.get("MATRAIX_LLM_PROVIDER", "openai").lower()
        self.openai_api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        self.openai_base_url = os.environ.get("OPENAI_BASE_URL", "").strip() or None
        self.llm_model = os.environ.get("LLM_MODEL", "gpt-4o-mini").strip()
        self.judge_model = os.environ.get("JUDGE_MODEL", "").strip() or self.llm_model
        self.llm_temperature = float(os.environ.get("LLM_TEMPERATURE", "0.7"))
        self.judge_temperature = float(os.environ.get("JUDGE_TEMPERATURE", "0.0"))

        # ---- LangSmith ----
        self.langsmith_api_key = os.environ.get("LANGSMITH_API_KEY", "").strip()
        self.langsmith_project = os.environ.get("LANGSMITH_PROJECT", "matraix-studio").strip()
        self.langsmith_endpoint = os.environ.get("LANGSMITH_ENDPOINT", "").strip() or None
        self.langsmith_seed_dataset = (
            os.environ.get("MATRAIX_LANGSMITH_SEED_DATASET", "1").lower() in {"1", "true", "yes"}
        )

        # ---- 数据源 ----
        self.persona_1m_db = os.environ.get("PERSONA_1M_DB", "").strip() or None  # duckdb 文件
        self.db_path = self.data_dir / "matraix_studio.db"

        self.max_concurrent_trials = int(os.environ.get("MATRAIX_MAX_CONCURRENT_TRIALS", "4"))
        self.max_run_history = int(os.environ.get("MATRAIX_MAX_RUN_HISTORY", "100"))

    # ---- 派生属性 ----
    @property
    def persona_pool_dir(self) -> Path:
        return self.data_dir / "persona" / "datasets" / "matraix-persona-dev-sample"

    @property
    def schema_path(self) -> Path:
        return self.data_dir / "persona" / "schema" / "dimensions.json"

    @property
    def tasks_dir(self) -> Path:
        return self.data_dir / "tasks"

    @property
    def langsmith_enabled(self) -> bool:
        return bool(self.langsmith_api_key)

    @property
    def llm_ready(self) -> bool:
        """真实模型可用（openai provider 且已配置 key）。"""
        return self.llm_provider == "openai" and bool(self.openai_api_key)

    def effective_provider(self) -> str:
        """实际使用的提供商：未配置 key 时自动降级为 mock（smoke 模式）。"""
        if self.llm_ready:
            return "openai"
        return "mock"
