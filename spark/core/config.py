from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    spark_db_url: str = "sqlite:///./data/the_spark.db"
    workspace_root: str = "./data/workspaces"

    github_token: str | None = None
    github_org: str = "Trancendos"

    gitlab_token: str | None = None
    gitlab_base_url: str = "https://gitlab.com"
    gitlab_group: str | None = None

    bitbucket_workspace: str | None = None
    bitbucket_username: str | None = None
    bitbucket_app_password: str | None = None

    impfy_base_url: str = "http://127.0.0.1:8080/v1"
    impfy_model: str = "Impfy"
    impfy_timeout: int = 120
    impfy_gguf_path: str = "./models/impfy.gguf"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
