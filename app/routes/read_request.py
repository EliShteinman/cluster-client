from fastapi import HTTPException, Request
from pydantic import ValidationError

from app.consts import (
    METHOD_HEADER,
    REFUSED_TARGET_HEADERS,
    STATUS_OF_FAILURE,
    TARGET_PREFIX,
    URL_HEADER,
    FailureCode,
)
from app.logger.decorators import log_debug
from app.models import TargetRequest


async def read_body(*, request: Request) -> bytes:
    return await request.body()


@log_debug
def target_request_from(*, headers: dict[str, str], body: bytes) -> TargetRequest:
    own_headers: dict[str, str] = {
        name: headers[name] for name in (METHOD_HEADER, URL_HEADER) if name in headers
    }
    target_headers: dict[str, str] = headers_for_target(headers=headers)
    try:
        request: TargetRequest = TargetRequest.model_validate(
            obj={**own_headers, "headers": target_headers, "body": body}
        )
    except ValidationError as error:
        raise invalid_request(detail=error.errors(include_url=False, include_input=False)) from error
    refuse_unsendable_headers(names=set(target_headers))
    return request


@log_debug
def headers_for_target(*, headers: dict[str, str]) -> dict[str, str]:
    return {
        name.removeprefix(TARGET_PREFIX): value
        for name, value in headers.items()
        if name.startswith(TARGET_PREFIX)
    }


@log_debug
def refuse_unsendable_headers(*, names: set[str]) -> None:
    refused: list[str] = sorted(TARGET_PREFIX + name for name in names & {"", *REFUSED_TARGET_HEADERS})
    if refused:
        names_text: str = ", ".join(refused)
        raise invalid_request(
            detail=f"{names_text}: nameless, hop-by-hop and framing headers are never sent to the target"
        )


@log_debug
def invalid_request(*, detail: object) -> HTTPException:
    return HTTPException(status_code=STATUS_OF_FAILURE[FailureCode.INVALID_REQUEST], detail=detail)
