from pathlib import Path

import pytest
from pydantic import JsonValue

from app.errors import RuntimeFileError
from app.failures.own_answers_check import check_own_answers
from tests.support.rules import RULES, rules_of

SCHEMA_PATH: Path = Path("schema.json")


def test_the_firewall_schema_holds_every_own_answer() -> None:
    check_own_answers(rules=RULES, schema_path=SCHEMA_PATH)


@pytest.mark.parametrize(
    "blocked",
    [
        {"error": {"maxLength": 5}},
        {"rule": {"maxLength": 5}},
        {"field": {"maxLength": 2}},
        {"reason": {"type": "string"}},
        {"reason": {"items": {"maxLength": 10}}},
        {"reason": {"maxItems": 1}},
    ],
    ids=["error", "rule", "field", "reason not a list", "reason part", "reason parts"],
)
def test_a_schema_that_blocks_an_own_answer_stops_the_start(blocked: dict[str, JsonValue]) -> None:
    with pytest.raises(RuntimeFileError):
        check_own_answers(rules=rules_of(schema={"properties": blocked}), schema_path=SCHEMA_PATH)
