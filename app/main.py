import re
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from functools import partial
from importlib.metadata import version

from fastapi import FastAPI
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from starlette.exceptions import HTTPException

from app.config.settings import Settings
from app.consts import DISTRIBUTION_NAME, QUIET_PATHS
from app.errors import AccessDeniedError
from app.failures.exception_handlers import (
    access_denied_response,
    internal_error_response,
    refused_request_response,
)
from app.failures.own_answers_check import check_own_answers
from app.logger.decorators import log_debug
from app.logger.quiet import QuietPathsMiddleware
from app.logger.setup import configure_logging, reset_logging
from app.routes.health_routes import health_router
from app.routes.target_routes import target_router
from app.rules.response_rules import ResponseRules, load_rules
from app.telemetry import build_tracer_provider, start_telemetry, stop_telemetry


@log_debug
def create_app(*, settings: Settings) -> FastAPI:
    tracer_provider: TracerProvider = build_tracer_provider(settings=settings.telemetry)
    app: FastAPI = FastAPI(
        title=DISTRIBUTION_NAME,
        version=version(distribution_name=DISTRIBUTION_NAME),
        lifespan=partial(lifespan, settings=settings, tracer_provider=tracer_provider),
    )
    app.state.settings = settings
    FastAPIInstrumentor.instrument_app(
        app=app, tracer_provider=tracer_provider, excluded_urls=excluded_urls(paths=QUIET_PATHS)
    )
    app.add_middleware(middleware_class=QuietPathsMiddleware)
    add_exception_handlers(app=app)
    app.include_router(router=health_router)
    app.include_router(router=target_router)
    return app


@log_debug
def add_exception_handlers(*, app: FastAPI) -> None:
    app.exception_handler(exc_class_or_status_code=HTTPException)(refused_request_response)
    app.exception_handler(exc_class_or_status_code=AccessDeniedError)(access_denied_response)
    app.exception_handler(exc_class_or_status_code=Exception)(internal_error_response)


@log_debug
def excluded_urls(*, paths: frozenset[str]) -> str:
    return ",".join(f"^[a-z]+://[^/]+{re.escape(pattern=path)}$" for path in sorted(paths))


@asynccontextmanager
async def lifespan(
    app: FastAPI, *, settings: Settings, tracer_provider: TracerProvider
) -> AsyncGenerator[None]:
    configure_logging(settings=settings.log)
    start_telemetry(provider=tracer_provider)
    try:
        rules: ResponseRules = load_rules(settings=settings.validation)
        check_own_answers(rules=rules, schema_path=settings.validation.schema_path)
        app.state.rules = rules
        yield
    finally:
        stop_telemetry(provider=tracer_provider)
    reset_logging()
