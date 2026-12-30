from fastapi.openapi.models import HTTPBase
from fastapi.openapi.models import SecurityBase as SecurityModel
from fastapi.security.base import SecurityBase

from app.consts import (
    CHALLENGE_HEADER,
    DOCUMENTED_TARGET_HEADERS,
    ERROR_HEADER,
    EXPOSED_HEADERS_HEADER,
    LOGIN_CHALLENGE,
    METHOD_HEADER,
    REFUSED_TARGET_HEADERS,
    STATUS_OF_FAILURE,
    TARGET_PREFIX,
    TARGET_STATUS_HEADER,
    TRACE_HEADER,
    TRACE_RESPONSE_HEADER,
    URL_HEADER,
    FailureCode,
)
from app.logger.decorators import log_debug
from app.models import FailureBody, TargetRequest

type OpenApiObject = dict[str, object]


class ManagerLoginDocumentation(SecurityBase):
    def __init__(self) -> None:
        self.scheme_name: str = "manager"
        self.model: SecurityModel = HTTPBase(
            scheme="basic", description="The manager's username and password, checked on every call"
        )

    def __call__(self) -> None:
        return None


MANAGER_LOGIN: ManagerLoginDocumentation = ManagerLoginDocumentation()
TRACE_RESPONSE_HEADERS: OpenApiObject = {
    TRACE_RESPONSE_HEADER: {
        "description": "The trace of this call (the manager's, if sent); its log lines carry its id",
        "schema": {"type": "string"},
    },
    EXPOSED_HEADERS_HEADER: {
        "description": f"Always {TRACE_RESPONSE_HEADER}, set by OpenTelemetry with it",
        "schema": {"type": "string"},
    },
}
HEADERS_OF_STATUS: dict[int, OpenApiObject] = {
    STATUS_OF_FAILURE[FailureCode.RESPONSE_REJECTED]: {
        TARGET_STATUS_HEADER: {
            "description": f"The target's status, on {FailureCode.RESPONSE_REJECTED} only",
            "schema": {"type": "integer"},
        }
    },
    STATUS_OF_FAILURE[FailureCode.UNAUTHORIZED]: {
        CHALLENGE_HEADER: {
            "description": f"On {FailureCode.UNAUTHORIZED}: the login the client asks for",
            "schema": {"type": "string", "example": LOGIN_CHALLENGE},
        }
    },
}


@log_debug
def failure_responses() -> dict[int | str, OpenApiObject]:
    responses: dict[int | str, OpenApiObject] = {}
    for status in sorted(set(STATUS_OF_FAILURE.values())):
        responses[status] = documented_failure(status=status)
    return responses


@log_debug
def documented_failure(*, status: int) -> OpenApiObject:
    codes: list[str] = [code.value for code in FailureCode if STATUS_OF_FAILURE[code] == status]
    return {
        "model": FailureBody,
        "description": ", ".join(codes),
        "headers": {
            ERROR_HEADER: {
                "description": "On every answer the cluster client writes itself; never on a target answer",
                "schema": {"type": "string", "enum": codes},
            },
            **HEADERS_OF_STATUS.get(status, {}),
            **TRACE_RESPONSE_HEADERS,
        },
    }


@log_debug
def documented_header(*, name: str, **details: object) -> OpenApiObject:
    return {"name": name, "in": "header", "required": False, "schema": {"type": "string"}, **details}


REQUEST_FIELDS: OpenApiObject = TargetRequest.model_json_schema(by_alias=False)["properties"]
REQUEST_DOCUMENTATION: OpenApiObject = {
    "description": (
        f"Every header that starts with {TARGET_PREFIX} is sent to the target without the prefix "
        f"({TARGET_PREFIX}authorization becomes authorization); no other header reaches the target. "
        f"{METHOD_HEADER} and {URL_HEADER} are read, never sent. "
        f"Refused with {FailureCode.INVALID_REQUEST}: {TARGET_PREFIX} alone (no name), "
        f"{', '.join(TARGET_PREFIX + name for name in sorted(REFUSED_TARGET_HEADERS))}."
    ),
    "parameters": [
        documented_header(name=METHOD_HEADER, required=True, schema=REQUEST_FIELDS["method"]),
        documented_header(name=URL_HEADER, required=True, schema=REQUEST_FIELDS["url"]),
        *(
            documented_header(
                name=TARGET_PREFIX + name,
                description=f"Sent to the target as {name}; left out, the target gets no {name}",
            )
            for name in DOCUMENTED_TARGET_HEADERS
        ),
        documented_header(
            name=TRACE_HEADER,
            description="The manager's trace; the call to the target and every log line continue it",
        ),
    ],
    "requestBody": {
        "required": False,
        "description": "Sent to the target as is",
        "content": {"*/*": {"schema": {}}},
    },
}
