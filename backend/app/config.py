from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


ZOHO_REGION_DOMAINS = {
    "com": ("https://www.zohoapis.com/books/v3", "https://accounts.zoho.com"),
    "ae": ("https://www.zohoapis.ae/books/v3", "https://accounts.zoho.ae"),
    "eu": ("https://www.zohoapis.eu/books/v3", "https://accounts.zoho.eu"),
    "in": ("https://www.zohoapis.in/books/v3", "https://accounts.zoho.in"),
    "au": ("https://www.zohoapis.com.au/books/v3", "https://accounts.zoho.com.au"),
    "jp": ("https://www.zohoapis.jp/books/v3", "https://accounts.zoho.jp"),
    "uk": ("https://www.zohoapis.uk/books/v3", "https://accounts.zoho.uk"),
    "ca": ("https://www.zohoapis.ca/books/v3", "https://accounts.zoho.ca"),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    database_url: str = "sqlite:///./integration.db"
    cors_origins: str = "http://localhost:5173"

    admin_username: str = "reviewer"
    admin_password: str = "change-me-before-deploy"

    hubspot_access_token: str = ""
    hubspot_webhook_secret: str = ""

    zoho_region: str = "ae"
    zoho_org_id: str = ""
    zoho_client_id: str = ""
    zoho_client_secret: str = ""
    zoho_refresh_token: str = ""
    zoho_webhook_secret: str = ""

    sync_interval_seconds: int = 300
    zoho_min_request_interval_ms: int = 650

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def zoho_books_base_url(self) -> str:
        region = self.zoho_region.lower().strip()
        if region not in ZOHO_REGION_DOMAINS:
            raise ValueError(f"Unsupported ZOHO_REGION: {self.zoho_region}")
        return ZOHO_REGION_DOMAINS[region][0]

    @property
    def zoho_crm_base_url(self) -> str:
        region = self.zoho_region.lower().strip()
        if region not in ZOHO_REGION_DOMAINS:
            raise ValueError(f"Unsupported ZOHO_REGION: {self.zoho_region}")
        return ZOHO_REGION_DOMAINS[region][0].replace("/books/v3", "/crm/v6")

    @property
    def zoho_accounts_base_url(self) -> str:
        region = self.zoho_region.lower().strip()
        if region not in ZOHO_REGION_DOMAINS:
            raise ValueError(f"Unsupported ZOHO_REGION: {self.zoho_region}")
        return ZOHO_REGION_DOMAINS[region][1]


@lru_cache
def get_settings() -> Settings:
    return Settings()