import json
from pathlib import Path

import pytest
from pydantic import JsonValue

from app.errors import RuntimeFileError
from app.rules.redacted_fields import load_field_names, without_fields


def write(*, tmp_path: Path, content: str) -> Path:
    path: Path = tmp_path / "names.json"
    path.write_text(data=content, encoding="utf-8")
    return path


def test_names_are_read_from_the_file(tmp_path: Path) -> None:
    assert load_field_names(path=write(tmp_path=tmp_path, content='["password"]')) == {"password"}


@pytest.mark.parametrize(
    "content",
    ["not json", json.dumps(obj={"a": 1}), json.dumps(obj=["$.password"])],
    ids=["not json", "not a list", "a path"],
)
def test_unusable_file_is_reported(tmp_path: Path, content: str) -> None:
    with pytest.raises(RuntimeFileError, match=r"names\.json"):
        load_field_names(path=write(tmp_path=tmp_path, content=content))


def test_a_named_field_is_removed_at_every_depth() -> None:
    body: JsonValue = [{"uid": 1, "password": "x", "sites": {"a": {"password": "y", "port": 1}}}]
    assert without_fields(body=body, names=frozenset({"password"})) == [
        {"uid": 1, "sites": {"a": {"port": 1}}}
    ]
