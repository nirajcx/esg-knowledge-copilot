"""Read only the credentials required by the current process."""

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, create_engine


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ESG_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    db_host: str = Field(default="127.0.0.1", min_length=1, max_length=255)
    db_port: int = Field(default=55432, ge=1, le=65535)
    db_name: str = Field(default="esg", min_length=1, max_length=63)
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=50)
    db_pool_timeout: int = Field(default=10, ge=1, le=60)
    db_pool_recycle: int = Field(default=1800, ge=60, le=7200)
    db_statement_timeout_ms: int = Field(default=10_000, ge=500, le=120_000)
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
            url,
            pool_pre_ping=True,
            pool_size=self.db_pool_size,
            max_overflow=self.db_max_overflow,
            pool_timeout=self.db_pool_timeout,
            pool_recycle=self.db_pool_recycle,
            hide_parameters=True,
            connect_args={
                "connect_timeout": 3,
                "options": f"-c statement_timeout={self.db_statement_timeout_ms}",
            },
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

    @field_validator("jwt_secret")
    @classmethod
    def _reject_blank_jwt_secret(cls, value: SecretStr) -> SecretStr:
        if len("".join(value.get_secret_value().split())) < 32:
            raise ValueError("jwt_secret must contain at least 32 non-whitespace characters")
        return value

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
