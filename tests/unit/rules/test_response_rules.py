import json
from pathlib import Path

import pytest
from pydantic import JsonValue

from app.errors import RuntimeFileError
from app.rules.response_rules import ErrorBodyLimits, load_schema, read_error_limits

SCHEMA_PATH: Path = Path("schema.json")


def schema_with(*, changed: dict[str, JsonValue]) -> dict[str, JsonValue]:
    properties: dict[str, JsonValue] = {
        "field": {"maxLength": 42},
        "reason": {"maxItems": 5, "items": {"maxLength": 60}},
        **changed,
    }
    return {"definitions": {"relay_error": {"properties": properties}}}


@pytest.mark.parametrize(
    "content",
    [None, "not json", "[1, 2]", json.dumps({"type": "no-such-type"})],
    ids=["missing file", "not json", "not an object", "invalid schema"],
)
def test_unusable_schema_file_is_reported(tmp_path: Path, content: str | None) -> None:
    path: Path = tmp_path / "schema.json"
    if content is not None:
        path.write_text(data=content, encoding="utf-8")

    with pytest.raises(RuntimeFileError, match=r"schema\.json"):
        load_schema(path=path)


def test_the_limits_are_read_from_the_error_body_of_the_schema() -> None:
    assert read_error_limits(schema=schema_with(changed={}), path=SCHEMA_PATH) == ErrorBodyLimits(
        field_length=42, part_length=60, max_parts=5
    )


@pytest.mark.parametrize(
    "changed",
    [
        {"field": {}},
        {"reason": {"items": {"maxLength": 60}}},
        {"reason": {"maxItems": 5}},
        {"reason": {"maxItems": 0, "items": {"maxLength": 60}}},
    ],
    ids=["no field limit", "no item count", "no part length", "no parts"],
)
def test_an_error_body_without_usable_limits_stops_the_start(changed: dict[str, JsonValue]) -> None:
    with pytest.raises(RuntimeFileError, match="error body"):
        read_error_limits(schema=schema_with(changed=changed), path=SCHEMA_PATH)
