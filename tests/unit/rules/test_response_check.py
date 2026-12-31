import pytest
from pydantic import JsonValue

from app.errors import ResponseRejectedError
from app.rules.redacted_fields import FieldNames
from app.rules.response_check import check_body, check_response
from app.rules.response_rules import ResponseRules
from tests.support.rules import RULES, rules_of

DATABASE_RULES: ResponseRules = rules_of(schema={"properties": {"uid": {"type": "integer"}}})
NESTED_LISTS_RULES: ResponseRules = rules_of(schema={"type": "array", "items": {"$ref": "#"}})
TOO_DEEP_TO_READ: bytes = b"[" * 100_000 + b"]" * 100_000
TOO_DEEP_TO_VALIDATE: bytes = b"[" * 400 + b"]" * 400


def refused(*, content: bytes, rules: ResponseRules = DATABASE_RULES) -> ResponseRejectedError:
    with pytest.raises(ResponseRejectedError) as raised:
        check_response(content=content, rules=rules)
    return raised.value


def test_an_empty_answer_is_not_checked() -> None:
    check_response(content=b"", rules=DATABASE_RULES)


@pytest.mark.parametrize("content", [b"<html>", b"\xff", b'{"a":"\xff"}'])
def test_an_answer_that_is_not_json_is_rejected_at_the_root(content: bytes) -> None:
    assert refused(content=content).field == "$"


@pytest.mark.parametrize("content", [b"<html>", b'{"uid": NaN}', b'{"uid": Infinity}', b'{"uid": -Infinity}'])
def test_only_standard_json_is_accepted(content: bytes) -> None:
    assert refused(content=content).rule == "not_json"


def test_a_schema_violation_names_the_failing_field() -> None:
    assert refused(content=b'{"uid": "one"}').field == "$.uid"


@pytest.mark.parametrize("content", [TOO_DEEP_TO_READ, TOO_DEEP_TO_VALIDATE], ids=["read", "validate"])
def test_an_answer_nested_too_deeply_is_rejected(content: bytes) -> None:
    assert refused(content=content, rules=NESTED_LISTS_RULES).rule == "too_deep"


REDACTED_FIELD: str = "authentication_admin_pass"
REDACT_FIELD: FieldNames = frozenset({REDACTED_FIELD})
REDACTED_REASON: str = "the failing value is a redacted field"
FIELD_SCHEMA: dict[str, JsonValue] = {
    "type": "object",
    "properties": {REDACTED_FIELD: {"type": "string", "maxLength": 3}, "acl_uid": {"type": "integer"}},
    "maxProperties": 2,
}


TIED_FAILURES_SCHEMA: dict[str, JsonValue] = {"maxProperties": 2, "required": ["uid"]}
NESTED_ANY_OF_SCHEMA: dict[str, JsonValue] = {
    "anyOf": [
        {
            "properties": {
                "config": {
                    "maxProperties": 2,
                    "additionalProperties": False,
                    "patternProperties": {"^[a-z_]+$": {}},
                }
            }
        }
    ],
}


def rejection(
    *,
    body: JsonValue,
    schema: dict[str, JsonValue] = FIELD_SCHEMA,
    redacted_fields: FieldNames = REDACT_FIELD,
) -> ResponseRejectedError:
    with pytest.raises(ResponseRejectedError) as raised:
        check_body(body=body, rules=rules_of(schema=schema, redacted_fields=redacted_fields))
    return raised.value


def test_failing_password_is_named_as_the_field() -> None:
    assert rejection(body={REDACTED_FIELD: "TOPSECRET"}).field == f"$.{REDACTED_FIELD}"


def test_failing_password_keeps_its_rule() -> None:
    assert rejection(body={REDACTED_FIELD: "TOPSECRET"}).rule == "maxLength"


def test_failing_password_is_explained_without_its_value() -> None:
    assert rejection(body={REDACTED_FIELD: "TOPSECRET"}).reason == REDACTED_REASON


def test_field_is_the_failure_that_blocked_the_answer() -> None:
    assert rejection(body={REDACTED_FIELD: 5, "acl_uid": "one"}).field == f"$.{REDACTED_FIELD}"


def test_reason_of_a_failing_password_ignores_other_failures() -> None:
    assert rejection(body={REDACTED_FIELD: 5, "acl_uid": "one"}).reason == REDACTED_REASON


def test_rule_is_the_failure_that_blocked_the_answer() -> None:
    body: JsonValue = {REDACTED_FIELD: "x", "name": "db", "port": 1}

    assert rejection(body=body, schema=TIED_FAILURES_SCHEMA).rule == "maxProperties"


def test_any_of_failure_is_explained_from_the_redacted_copy() -> None:
    body: JsonValue = {"config": {"name": "db", REDACTED_FIELD: "x", "bad key": 1}}

    redacted_fields: FieldNames = frozenset({REDACTED_FIELD})

    assert (
        "bad key" in rejection(body=body, schema=NESTED_ANY_OF_SCHEMA, redacted_fields=redacted_fields).reason
    )


def test_reason_is_built_without_the_redacted_fields() -> None:
    body: JsonValue = {REDACTED_FIELD: "abc", "uid": 1, "name": "db", "port": 1}

    assert "abc" not in rejection(body=body).reason


def test_unknown_secret_stays_in_the_reason() -> None:
    body: JsonValue = {"uid": 1, "name": "db", "new_pass": "TOPSECRET"}

    assert "TOPSECRET" in rejection(body=body).reason


DATABASE: dict[str, JsonValue] = {"uid": 1, "name": "db", "port": 12000, "memory_size": 1048576}
PEER: dict[str, JsonValue] = {"uid": 1, "uri": "redis://admin:TOPSECRET@peer:12000"}


def real_rejection(*, body: JsonValue) -> ResponseRejectedError:
    with pytest.raises(ResponseRejectedError) as raised:
        check_body(body=body, rules=RULES)
    return raised.value


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({**DATABASE, "name": 5}, "$.name"),
        ([DATABASE, {**DATABASE, "port": "a"}], "$[1].port"),
        ({**DATABASE, "unknown": 1}, "$"),
        ({"crdbs": [{"guid": "a", "name": "db", "unknown": 1}]}, "$.crdbs[0]"),
        ({"uid": 1, "name": "a" * 70_000, "management": "none"}, "$.name"),
        ({"error_code": "busy", "description": 5}, "$.description"),
    ],
    ids=["database", "database list", "unknown field", "unknown field inside", "long value", "error"],
)
def test_a_rejection_names_the_field_of_the_closest_answer(body: JsonValue, field: str) -> None:
    assert real_rejection(body=body).field == field


def test_one_unknown_metric_in_every_database_is_named() -> None:
    metrics: JsonValue = {
        "stime": "2026-01-01T00:00:00Z",
        "etime": "2026-01-01T00:00:01Z",
        "used_memory": 1.5,
    }
    body: JsonValue = {str(object=uid): {**metrics, "new_metric": 1.5} for uid in range(1, 201)}
    assert "'new_metric' was unexpected" in real_rejection(body=body).reason


def test_a_list_that_is_too_long_is_named() -> None:
    databases: list[JsonValue] = [DATABASE] * 301
    assert real_rejection(body=databases).rule == "maxItems"


def test_a_rejection_does_not_show_the_other_fields() -> None:
    assert "TOPSECRET" not in real_rejection(body={**DATABASE, "crdt_sources": [PEER], "name": 5}).reason


def test_a_keyword_beside_the_any_of_is_checked_too() -> None:
    schema: dict[str, JsonValue] = {"anyOf": [{"type": "object"}], "maxProperties": 1}
    assert rejection(body={"a": 1, "b": 2}, schema=schema).rule == "maxProperties"
