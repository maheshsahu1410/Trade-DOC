from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


# backend/app/core/config.py → backend/  (inside Docker this is /app)
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    app_public_url: str = "http://localhost:3000"

    # MongoDB Atlas (mongodb+srv://...) or a local mongod.
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "tradedoc"
    upload_dir: Path = DATA / "uploads"
    ocr_dir: Path = DATA / "ocr"

    # Auth
    jwt_secret: str = "change-me-in-production-use-long-random-string"
    jwt_access_minutes: int = 15
    jwt_refresh_days: int = 7
    password_reset_hours: int = 1
    email_verify_hours: int = 24
    pack_share_ttl_days: int = 14

    # Optional SMTP (Resend / Gmail / Mailtrap). Dev logs links if unset.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "TradeDoc <noreply@tradedoc.local>"
    smtp_use_tls: bool = True

    # Groq — primary key + comma-separated fallbacks (same provider, other accounts)
    groq_api_key: str | None = None
    groq_api_keys_fallback: str | None = None  # e.g. "gsk_xxx,gsk_yyy"
    gemini_api_key: str | None = None

    groq_classify_model: str = "openai/gpt-oss-20b"
    groq_extract_model: str = "openai/gpt-oss-20b"
    groq_vision_model: str = "qwen/qwen3.8-27b"
    gemini_vision_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_models: list[str] = ["gemini-3.8-flash", "gemini-3.5-flash"]
    ocr_primary_engine: str = "gemini"  # "gemini" (recommended), "groq", or "local"

    ocr_confidence_threshold: float = 0.75
    max_vision_pages_per_pack: int = 32
    max_pages_per_pack: int = 200  # hard stop; huge packs must be split into trades
    max_upload_mb: int = 50

    def groq_api_keys(self) -> list[str]:
        keys: list[str] = []
        if self.groq_api_key and self.groq_api_key.strip():
            keys.append(self.groq_api_key.strip())
        if self.groq_api_keys_fallback:
            for part in self.groq_api_keys_fallback.split(","):
                k = part.strip()
                if k and k not in keys:
                    keys.append(k)
        return keys

    # Chain — blockchain attestation is the completion step for this product
    chain_rpc_url: str | None = None
    attestation_contract_address: str | None = None
    attester_private_key: str | None = None
    require_onchain_attestation: bool = True
    sepolia_explorer_tx_base: str = "https://sepolia.etherscan.io/tx/"

    llm_max_retries: int = 3
    llm_backoff_base_seconds: float = 1.0

    # Seed defaults
    seed_admin_email: str = "admin@example.com"
    seed_admin_password: str = "Admin123!"
    seed_org_name: str = "TradeDoc Demo"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.upload_dir.mkdir(parents=True, exist_ok=True)
    s.ocr_dir.mkdir(parents=True, exist_ok=True)
    return s


settings = get_settings()
