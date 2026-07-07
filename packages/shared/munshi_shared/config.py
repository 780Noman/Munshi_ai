"""Central settings. Brand name lives here and ONLY here (PLAN §3)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    brand_name: str = "Munshi AI"

    # Meta WhatsApp Cloud API
    meta_app_secret: str = "test-secret"
    meta_verify_token: str = "test-verify"
    meta_graph_version: str = "v21.0"  # [VERIFY V1]
    meta_access_token: str = "test-token"
    wa_api_base: str = "https://graph.facebook.com"

    # Storage
    database_url: str = "postgresql://postgres:postgres@localhost:5432/munshi"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    redis_url: str = "redis://localhost:6379/0"

    # LLM
    llm_default_model: str = "gpt-4o-mini"
    llm_escalation_model: str = "gpt-4o"
    llm_monthly_token_budget_per_business: int = 2_000_000

    # Behaviour
    hold_ttl_minutes: int = 10
    takeover_pause_minutes: int = 30
    digest_hour_local: int = 20
    reminder_ladder_hours: str = "48,3"
    auto_release_unconfirmed_hours: int = 2
    echo_mode: bool = False

    # Payments
    payments_default_provider: str = "manual"
    feature_jazzcash: bool = False
    feature_easypaisa: bool = False
    jazzcash_merchant_id: str = ""
    jazzcash_password: str = ""
    jazzcash_integrity_salt: str = ""
    jazzcash_base_url: str = "https://sandbox.jazzcash.com.pk"
    easypaisa_store_id: str = ""
    easypaisa_account_num: str = ""
    easypaisa_base_url: str = "https://easypay.easypaisa.com.pk"

    # Ops
    sentry_dsn: str = ""
    log_level: str = "INFO"
    api_port: int = 8000
    dashboard_url: str = "http://localhost:3000"

    @property
    def ladder_hours(self) -> list[int]:
        return [int(h) for h in self.reminder_ladder_hours.split(",") if h.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
