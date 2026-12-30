import json
import logging
import traceback

from fastapi import Request, Response
from starlette.exceptions import HTTPException

from app.consts import CHALLENGE_HEADER, LOGIN_CHALLENGE, FailureCode
from app.errors import AccessDeniedError
from app.failures.answers import logged_answer
from app.logger.decorators import log_debug
from app.models import Answer, FailureDetails
from app.state import rules_of


@log_debug
def reason_text(*, detail: object) -> str:
    return detail if isinstance(detail, str) else json.dumps(obj=detail, ensure_ascii=False, default=str)


@log_debug
def refused_request_response(request: Request, error: HTTPException) -> Response:
    answer: Answer = own_failure_answer(
        request=request,
        code=FailureCode.INVALID_REQUEST,
        reason=reason_text(detail=error.detail),
        level=logging.WARNING,
    )
    return Response(
        content=answer.content,
        status_code=error.status_code,
        headers={**(error.headers or {}), **answer.headers},
    )


@log_debug
def access_denied_response(request: Request, error: AccessDeniedError) -> Response:
    answer: Answer = own_failure_answer(
        request=request, code=FailureCode.UNAUTHORIZED, reason=str(object=error), level=logging.WARNING
    )
    return Response(
        content=answer.content,
        status_code=answer.status_code,
        headers={**answer.headers, CHALLENGE_HEADER: LOGIN_CHALLENGE},
    )


@log_debug
def internal_error_response(request: Request, error: Exception) -> Response:
    answer: Answer = own_failure_answer(
        request=request,
        code=FailureCode.INTERNAL_ERROR,
        reason="".join(traceback.format_exception(error)),
        level=logging.ERROR,
    )
    return Response(content=answer.content, status_code=answer.status_code, headers=answer.headers)


@log_debug
def own_failure_answer(*, request: Request, code: FailureCode, reason: str, level: int) -> Answer:
    return logged_answer(
        code=code,
        details=FailureDetails(error=code, reason=reason),
        message=f"{code}: {reason}",
        level=level,
        limits=rules_of(state=request.app.state).error_limits,
    )
