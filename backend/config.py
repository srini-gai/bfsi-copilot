"""Single source of truth for all configuration."""
from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    anthropic_api_key: str
    openai_api_key: str = ""
    voyage_api_key: str = ""

    neo4j_uri: str = ""
    neo4j_username: str = "neo4j"
    neo4j_password: str = ""

    database_url: str = "sqlite:///./bfsi_local.db"

    bfsi_auto_approve: bool = True
    kg_index_dir: str = "./.kg_index"
    port: int = 8000

    n8n_webhook_url: str = "http://localhost:5678/webhook/fraud-alert"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"


settings = Settings()
