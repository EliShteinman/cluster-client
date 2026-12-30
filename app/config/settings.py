from pathlib import Path
from typing import ClassVar, Self

from pydantic import Field, PositiveFloat, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config.base import BaseConfig
from app.config.logging import LoggingSettings
from app.http_url import BaseUrlText


class ServerSettings(BaseConfig):
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8000, ge=1, le=65535)


class AccessSettings(BaseConfig):
    username: str = Field(pattern=r"^[^:]+$")
    password: SecretStr = Field(min_length=1)


class ValidationSettings(BaseConfig):
    schema_path: Path = Field(default=Path("helm/files/response-schema.json"))
    redacted_fields_path: Path = Field(default=Path("helm/files/redacted-fields.json"))


class ForwardingSettings(BaseConfig):
    connect_timeout_seconds: PositiveFloat = Field(default=5.0)
    timeout_seconds: PositiveFloat = Field(default=28.0)

    @model_validator(mode="after")
    def connect_within_the_total(self) -> Self:
        if self.connect_timeout_seconds >= self.timeout_seconds:
            raise ValueError("connect_timeout_seconds must be shorter than timeout_seconds")
        return self


class TelemetrySettings(BaseConfig):
    export_enabled: bool = Field(default=False)
    otlp_endpoint: BaseUrlText = Field(default="http://localhost:4318")


class Settings(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_file=".env",
        env_prefix="CLUSTER_CLIENT_",
        env_nested_delimiter="__",
        nested_model_default_partial_update=True,
        extra="ignore",
        frozen=True,
    )

    server: ServerSettings = Field(default=ServerSettings())
    access: AccessSettings
    validation: ValidationSettings = Field(default=ValidationSettings())
    forwarding: ForwardingSettings = Field(default=ForwardingSettings())
    log: LoggingSettings = Field(default=LoggingSettings())
    telemetry: TelemetrySettings = Field(default=TelemetrySettings())


class NoEnvFileSettings(Settings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(env_file=None)
