from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # key = subscription keys (Ocp-Apim-Subscription-Key); entra = App Registration / Bearer token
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
    # auto = vectorizeImage with analyze tags/objects fallback; embeddings | analyze
    azure_vision_compare_mode: str = "auto"
    visual_similarity_threshold: float = 0.85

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
