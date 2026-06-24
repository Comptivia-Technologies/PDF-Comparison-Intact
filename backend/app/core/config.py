from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    templates_path: str = "./data/templates"
    inbox_path: str = "./data/inbox"
    exports_path: str = "./data/exports"

    azure_document_intelligence_endpoint: str = ""
    azure_document_intelligence_key: str = ""
    azure_di_model: str = "prebuilt-layout"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
