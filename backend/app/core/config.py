from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _project_root() -> Path:
    return Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_project_root() / ".env"),
        extra="ignore",
    )

    # Legacy direct OpenAI (optional fallback)
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # key = subscription keys; entra = App Registration / Bearer token
    azure_auth_mode: str = "key"
    azure_tenant_id: str = ""
    azure_client_id: str = ""
    azure_client_secret: str = ""

    azure_di_endpoint: str = ""
    azure_di_key: str = ""
    azure_di_model: str = "prebuilt-layout"

    azure_vision_endpoint: str = ""
    azure_vision_key: str = ""
    azure_vision_model_version: str = "2023-10-01"
    azure_vision_compare_mode: str = "auto"
    visual_similarity_threshold: float = 0.85

    # Azure OpenAI (Entra ID) — deployment name, not model SKU name
    azure_openai_endpoint: str = ""
    azure_openai_deployment: str = ""
    azure_openai_api_version: str = "2024-08-01-preview"

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    templates_path: str = "./data/templates"
    inbox_path: str = "./data/inbox"
    exports_path: str = "./data/exports"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
