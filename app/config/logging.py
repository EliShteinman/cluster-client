from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, NonNegativeInt, PositiveInt

from app.config.base import BaseConfig

FILE_BYTES: int = 10 * 1024 * 1024


def to_upper(value: object) -> object:
    return value.upper() if isinstance(value, str) else value


type LogLevel = Annotated[
    Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"], BeforeValidator(func=to_upper)
]


class LogFormat(StrEnum):
    LINE = "line"
    JSON = "json"


class HandlerSettings(BaseConfig):
    enabled: bool
    level: LogLevel
    format: LogFormat


class FileSettings(HandlerSettings):
    path: Path
    max_bytes: PositiveInt = Field(default=FILE_BYTES)
    backup_count: NonNegativeInt = Field(default=5)


class LoggingSettings(BaseConfig):
    level: LogLevel = Field(default="INFO")
    console: HandlerSettings = Field(
        default=HandlerSettings(enabled=True, level="INFO", format=LogFormat.LINE)
    )
    file: FileSettings = Field(
        default=FileSettings(enabled=False, level="DEBUG", format=LogFormat.JSON, path=Path("logs/app.log"))
    )
    failure_file: FileSettings = Field(
        default=FileSettings(
            enabled=True, level="WARNING", format=LogFormat.JSON, path=Path("logs/failures.log")
        )
    )
