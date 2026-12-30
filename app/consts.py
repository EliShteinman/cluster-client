from enum import StrEnum

TEXT_ENCODING: str = "utf-8"
DISTRIBUTION_NAME: str = "cluster-client"
HTTP_NAME_PATTERN: str = r"^[A-Za-z0-9!#$%&'*+.^_`|~-]+$"

EDGE_PREFIX: str = "x-edge-"
METHOD_HEADER: str = "x-edge-method"
URL_HEADER: str = "x-edge-url"
ERROR_HEADER: str = "x-edge-error"
TARGET_STATUS_HEADER: str = "x-edge-target-status"

TARGET_PREFIX: str = "x-target-"
DOCUMENTED_TARGET_HEADERS: tuple[str, ...] = ("authorization", "content-type")
REFUSED_TARGET_HEADERS: frozenset[str] = frozenset(
    {
        "connection",
        "content-length",
        "host",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "proxy-connection",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
    }
)
RECOMPUTED_RESPONSE_HEADERS: frozenset[str] = frozenset(
    {"content-length", "content-encoding", "transfer-encoding", "connection"}
)

ACCESS_HEADER: str = "authorization"
ACCESS_SCHEME: str = "Basic"
CHALLENGE_HEADER: str = "www-authenticate"
LOGIN_CHALLENGE: str = f'{ACCESS_SCHEME} realm="{DISTRIBUTION_NAME}"'

TRACE_HEADER: str = "traceparent"
TRACE_RESPONSE_HEADER: str = "traceresponse"
EXPOSED_HEADERS_HEADER: str = "access-control-expose-headers"

NOT_JSON_RULE: str = "not_json"
TOO_DEEP_RULE: str = "too_deep"

FAILURE_LOGGER: str = "cluster_client.failures"
LIVE_PATH: str = "/health/live"
READY_PATH: str = "/health/ready"
QUIET_PATHS: frozenset[str] = frozenset({LIVE_PATH, READY_PATH})

OTLP_TRACES_PATH: str = "/v1/traces"


class FailureCode(StrEnum):
    INVALID_REQUEST = "invalid_request"
    UNAUTHORIZED = "unauthorized"
    RESPONSE_REJECTED = "response_rejected"
    CONNECTION_FAILED = "connection_failed"
    TIMEOUT = "timeout"
    INTERNAL_ERROR = "internal_error"


STATUS_OF_FAILURE: dict[FailureCode, int] = {
    FailureCode.INVALID_REQUEST: 400,
    FailureCode.UNAUTHORIZED: 401,
    FailureCode.RESPONSE_REJECTED: 502,
    FailureCode.CONNECTION_FAILED: 502,
    FailureCode.TIMEOUT: 504,
    FailureCode.INTERNAL_ERROR: 500,
}
