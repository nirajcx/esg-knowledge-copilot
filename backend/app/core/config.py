"""Read only the credentials required by the current process."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, create_engine


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ESG_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    db_host: str = "127.0.0.1"
    db_port: int = 55432
    db_name: str = "esg"
    enable_embeddings: bool = False

    def engine(self, role: str, password: SecretStr):
        url = URL.create(
            "postgresql+psycopg",
            username=role,
            password=password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )
        return create_engine(
            url, pool_pre_ping=True, hide_parameters=True, connect_args={"connect_timeout": 3}
        )


class Settings(DatabaseSettings):
    api_password: SecretStr
    jwt_secret: SecretStr = Field(min_length=32)
    enable_inference: bool = False
    enable_citation_repair: bool = False
    enable_shared: bool = False
    adapter_store_dir: str = ""
    max_loaded_adapters: int = Field(default=4, ge=1, le=16)
    facility_regions: dict[str, str] = Field(default_factory=dict)

    def connect(self):
        return self.engine("esg_api", self.api_password)


class WorkerSettings(DatabaseSettings):
    worker_password: SecretStr

    def connect(self):
        return self.engine("esg_worker", self.worker_password)


class OwnerSettings(DatabaseSettings):
    owner_password: SecretStr

    def connect(self):
        return self.engine("postgres", self.owner_password)
