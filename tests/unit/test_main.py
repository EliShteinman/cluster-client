import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from pydantic import SecretStr

from app.config.settings import AccessSettings, NoEnvFileSettings, Settings, ValidationSettings
from app.errors import RuntimeFileError
from app.main import create_app

SETTINGS_WITHOUT_A_SCHEMA: Settings = NoEnvFileSettings(
    access=AccessSettings(username="manager", password=SecretStr(secret_value="password")),
    validation=ValidationSettings(schema_path=Path("missing.json")),
)


def test_a_failed_startup_still_stops_the_telemetry() -> None:
    with pytest.raises(RuntimeFileError):
        asyncio.run(start(app=create_app(settings=SETTINGS_WITHOUT_A_SCHEMA)))
    assert not RequestsInstrumentor().is_instrumented_by_opentelemetry


async def start(*, app: FastAPI) -> None:
    async with app.router.lifespan_context(app):
        pass
