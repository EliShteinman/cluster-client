from pathlib import Path

from jsonschema.protocols import Validator
from jsonschema.validators import validator_for
from pydantic import JsonValue

from app.config.settings import ValidationSettings
from app.rules.redacted_fields import FieldNames
from app.rules.response_rules import ResponseRules, load_rules

FILES: Path = Path(__file__).parents[2] / "helm" / "files"
SAMPLES: Path = Path(__file__).parent / "cluster_samples"
DRAFT_04: str = "http://json-schema.org/draft-04/schema#"
RULES: ResponseRules = load_rules(
    settings=ValidationSettings(
        schema_path=FILES / "response-schema.json", redacted_fields_path=FILES / "redacted-fields.json"
    )
)


def rules_of(*, schema: dict[str, JsonValue], redacted_fields: FieldNames = frozenset()) -> ResponseRules:
    declared: dict[str, JsonValue] = {"$schema": DRAFT_04, **schema}
    validator: Validator = validator_for(schema=declared)(schema=declared)
    return ResponseRules(
        schema_validator=validator, redacted_fields=redacted_fields, error_limits=RULES.error_limits
    )
