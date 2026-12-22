import os
from typing import Optional
from pydantic import ConfigDict
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    PROJECT_NAME: str = "SAMRIDDHI – National Unified Concessional Credit & Welfare Portal API"
    VERSION: str = "2.0.0"
    API_V1_STR: str = "/api/v1"

    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://nsfdc_admin:nsfdc_secure_password@localhost:5432/nsfdc_portal_db",
    )
    SECRET_KEY: str = os.getenv("SECRET_KEY", "nsfdc_secret_key_gov_india_prod_2026")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

    # Dynamic Scheme Sync Configuration
    EXTERNAL_SCHEMES_API_URL: Optional[str] = os.getenv("EXTERNAL_SCHEMES_API_URL", None)
    EXTERNAL_SCHEMES_API_URLS: Optional[str] = os.getenv("EXTERNAL_SCHEMES_API_URLS", None)
    ADMIN_SYNC_KEY: str = os.getenv("ADMIN_SYNC_KEY", "samriddhi_admin_sync_2026")
    SYNC_TIMEOUT_SECONDS: float = float(os.getenv("SYNC_TIMEOUT_SECONDS", "15.0"))
    ENABLE_SCHEME_SCHEDULER: bool = os.getenv("ENABLE_SCHEME_SCHEDULER", "true").lower() == "true"

    model_config = ConfigDict(case_sensitive=True)


settings = Settings()
