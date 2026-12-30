from typing import cast

from app.routes.target_openapi import REQUEST_DOCUMENTATION, failure_responses


def test_failure_codes_sharing_a_status_are_documented_together() -> None:
    assert failure_responses()[502]["description"] == "response_rejected, connection_failed"


def test_every_request_header_is_documented_with_whether_it_is_required() -> None:
    headers: list[dict[str, object]] = cast(
        typ=list[dict[str, object]], val=REQUEST_DOCUMENTATION["parameters"]
    )

    assert [(header["name"], header["required"]) for header in headers] == [
        ("x-edge-method", True),
        ("x-edge-url", True),
        ("x-target-authorization", False),
        ("x-target-content-type", False),
        ("traceparent", False),
    ]


def test_the_login_challenge_is_documented_on_unauthorized() -> None:
    unauthorized: dict[str, object] = failure_responses()[401]
    headers: dict[str, object] = cast(typ=dict[str, object], val=unauthorized["headers"])

    assert "www-authenticate" in headers


def test_every_documented_failure_carries_the_trace_response_header() -> None:
    assert all(
        "traceresponse" in cast(typ=dict[str, object], val=failure["headers"])
        for failure in failure_responses().values()
    )


def test_every_documented_failure_carries_the_exposed_headers_header() -> None:
    assert all(
        "access-control-expose-headers" in cast(typ=dict[str, object], val=failure["headers"])
        for failure in failure_responses().values()
    )


def test_every_request_header_carries_its_whole_schema() -> None:
    assert "$ref" not in str(REQUEST_DOCUMENTATION["parameters"])
