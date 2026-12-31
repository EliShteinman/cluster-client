from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, Security

from app.access import check_access
from app.config.settings import Settings
from app.consts import ACCESS_HEADER, EDGE_PREFIX
from app.errors import RequestFailedError
from app.failures.answers import failed_request_answer
from app.logger.decorators import log_debug, log_info
from app.models import Answer, TargetRequest
from app.routes.read_request import read_body, target_request_from
from app.routes.target_openapi import (
    MANAGER_LOGIN,
    REQUEST_DOCUMENTATION,
    TRACE_RESPONSE_HEADERS,
    failure_responses,
)
from app.rules.response_check import check_response
from app.rules.response_rules import ResponseRules
from app.state import rules_of, settings_of
from app.target_client import send_to_target

target_router: APIRouter = APIRouter()


@log_debug
def require_access(*, request: Request) -> None:
    settings: Settings = settings_of(state=request.app.state)
    check_access(header_value=request.headers.get(ACCESS_HEADER, ""), settings=settings.access)


@target_router.post(
    path="/",
    response_description=(
        "The target's own answer: its status, headers and body, byte for byte. The headers the server "
        f"recomputes and any {EDGE_PREFIX}* header of the target are not returned"
    ),
    responses={200: {"headers": TRACE_RESPONSE_HEADERS}, **failure_responses()},
    openapi_extra=REQUEST_DOCUMENTATION,
    dependencies=[Depends(dependency=require_access), Security(dependency=MANAGER_LOGIN)],
)
@log_info(outputs=("status_code",))
@log_debug
def target_endpoint(*, request: Request, body: Annotated[bytes, Depends(dependency=read_body)]) -> Response:
    settings: Settings = settings_of(state=request.app.state)
    rules: ResponseRules = rules_of(state=request.app.state)
    target_request: TargetRequest = target_request_from(headers=dict(request.headers), body=body)
    target_response: Answer | None = None
    try:
        answer: Answer = send_to_target(request=target_request, settings=settings.forwarding)
        target_response = answer
        check_response(content=answer.content, rules=rules)
    except RequestFailedError as failure:
        answer = failed_request_answer(
            request=target_request, failure=failure, target_response=target_response, rules=rules
        )
    return Response(content=answer.content, status_code=answer.status_code, headers=answer.headers)
