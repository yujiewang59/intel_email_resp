from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "intel-email-resp"
    app_version: str = "0.1.0"

    chroma_persist_dir: str = Field(default="./chroma_data")
    chroma_collection_name: str = Field(default="jp_email_knowledge")

    embedding_model_name: str = Field(default="cl-nagoya/ruri-v3-70m")

    # 外部LLM配置先留空，后续可直接通过环境变量接入。
    llm_api_base: str = Field(default=model_config.get("LLM_API_BASE", ""))
    llm_api_key: str = Field(default=model_config.get("LLM_API_KEY", ""))
    llm_model_name: str = Field(default=model_config.get("LLM_MODEL_NAME", ""))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
