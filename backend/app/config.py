"""Конфигурация сервиса. Значения читаются из переменных окружения / .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- runtime -----------------------------------------------------------
    app_name: str = "ИИ-ассистент цифрового кампуса"
    app_env: str = "dev"
    # По умолчанию локальная SQLite, чтобы стенд поднимался без Postgres.
    # В docker-compose используется DATABASE_URL=postgresql+psycopg://...
    database_url: str = f"sqlite:///{(REPO_ROOT / 'campus.db').as_posix()}"
    media_dir: Path = REPO_ROOT / "media"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- публичное поведение ----------------------------------------------
    public_timezone: str = "Europe/Moscow"
    demo_data_enabled: bool = False
    # Если у события нет времени окончания, проверка конфликтов считает его
    # длительность по этой оценке. В API и интерфейсе оценка помечается явно.
    event_default_duration_minutes: int = 120
    # Справочники вуза (группы, расписание, объединения) при старте.
    # В тестах выключается, чтобы не ходить в сеть.
    bootstrap_reference_data: bool = True
    rate_limit_per_minute: int = 120
    admin_rate_limit_per_minute: int = 20

    # --- сессии редакторов ------------------------------------------------
    session_cookie_name: str = "ca_session"
    session_ttl_hours: int = 12
    cookie_secure: bool = False  # включается на HTTPS-стенде

    # --- ИИ ---------------------------------------------------------------
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 45.0
    llm_max_attempts: int = 2
    llm_max_image_bytes: int = 8 * 1024 * 1024
    # Отдельный текстовый провайдер подбора: пустой ключ использует общий LLM_*.
    planner_llm_api_key: str = ""
    planner_llm_base_url: str = "https://api.deepseek.com/v1"
    planner_llm_model: str = "deepseek-flash"

    # --- импорт источников ------------------------------------------------
    # Пустой список = разрешены только публичные http(s)-адреса без приватных IP.
    import_allowed_hosts: str = ""
    import_timeout_seconds: float = 10.0
    import_max_bytes: int = 2 * 1024 * 1024

    # --- автоматическая афиша Москвы --------------------------------------
    agenda_auto_sync: bool = True
    agenda_sync_interval_minutes: int = 60
    vk_token: str = ""  # optional official API integration; never served to clients

    # --- расписание МосПолитеха -------------------------------------------
    dmami_base_url: str = "https://rasp.dmami.ru"
    dmami_timeout_seconds: float = 12.0
    schedule_provider: str = "dmami"  # dmami | fixture
    schedule_auto_sync: bool = True  # догружать расписание выбранной группы по запросу
    schedule_fresh_hours: int = 24

    # --- начальный редактор (только для dev/первого запуска) --------------
    seed_admin_login: str = "editor"
    seed_admin_password: str = "campus-editor-2026"
    seed_admin_role: str = "admin"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_import_hosts(self) -> list[str]:
        return [h.strip().lower() for h in self.import_allowed_hosts.split(",") if h.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
