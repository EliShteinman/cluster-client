import logging
from contextvars import ContextVar, Token

from starlette.types import ASGIApp, Receive, Scope, Send

from app.consts import QUIET_PATHS

quiet_request: ContextVar[bool] = ContextVar("quiet_request", default=False)


class QuietPathsMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app: ASGIApp = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        is_quiet: bool = scope["type"] == "http" and scope["path"] in QUIET_PATHS
        token: Token[bool] = quiet_request.set(is_quiet)
        try:
            await self.app(scope, receive, send)
        finally:
            quiet_request.reset(token)


class QuietRequestFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno >= logging.WARNING or not quiet_request.get()
