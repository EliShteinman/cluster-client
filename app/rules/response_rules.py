from functools import cached_property
from pathlib import Path
from typing import ClassVar

from jsonschema.exceptions import SchemaError
from jsonschema.protocols import Validator
from jsonschema.validators import validator_for
from pydantic import AliasPath, ConfigDict, Field, JsonValue, TypeAdapter, ValidationError

from app.config.settings import ValidationSettings
from app.errors import RuntimeFileError
from app.logger.decorators import log_debug, log_info
from app.models import FrozenModel
from app.rules.field_paths import FieldPath, load_field_paths

type JsonObject = dict[str, JsonValue]

JSON_OBJECT: TypeAdapter[JsonObject] = TypeAdapter(type=dict[str, JsonValue])
NOT_CHECKING: frozenset[str] = frozenset({"$schema", "title", "definitions"})
ERROR_BODY: tuple[str, ...] = ("definitions", "relay_error", "properties")


class ErrorBodyLimits(FrozenModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(validate_by_name=True, validate_by_alias=True)

    field_length: int = Field(validation_alias=AliasPath(*ERROR_BODY, "field", "maxLength"), ge=1)
    part_length: int = Field(validation_alias=AliasPath(*ERROR_BODY, "reason", "items", "maxLength"), ge=1)
    max_parts: int = Field(validation_alias=AliasPath(*ERROR_BODY, "reason", "maxItems"), ge=1)


class ResponseRules(FrozenModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(arbitrary_types_allowed=True)

    schema_validator: Validator
    redacted_fields: tuple[FieldPath, ...]
    error_limits: ErrorBodyLimits

    @cached_property
    def allowed_answers(self) -> tuple[Validator, ...]:
        match self.schema_validator.schema:
            case {"anyOf": [*answers], **others} if NOT_CHECKING.issuperset(others):
                return tuple(
                    validator_with(validator=self.schema_validator, schema=answer) for answer in answers
                )
            case _:
                return (self.schema_validator,)


def validator_with(*, validator: Validator, schema: JsonObject) -> Validator:
    return validator.evolve(schema=schema)  # pyright: ignore[reportUnknownMemberType]


@log_debug
def load_rules(*, settings: ValidationSettings) -> ResponseRules:
    schema: JsonObject = load_schema(path=settings.schema_path)
    return ResponseRules(
        schema_validator=validator_for(schema=schema)(schema=schema),
        redacted_fields=load_field_paths(path=settings.redacted_fields_path),
        error_limits=read_error_limits(schema=schema, path=settings.schema_path),
    )


@log_info(inputs=("path",))
@log_debug
def load_schema(*, path: Path) -> JsonObject:
    try:
        schema: JsonObject = JSON_OBJECT.validate_json(path.read_bytes())
        validator_for(schema=schema).check_schema(schema=schema)
    except (OSError, ValidationError) as error:
        raise RuntimeFileError(path=path, reason=str(object=error)) from error
    except SchemaError as error:
        raise RuntimeFileError(path=path, reason=error.message) from error
    return schema


@log_info(outputs=("field_length", "part_length", "max_parts"))
@log_debug
def read_error_limits(*, schema: JsonObject, path: Path) -> ErrorBodyLimits:
    try:
        return ErrorBodyLimits.model_validate(obj=schema)
    except ValidationError as error:
        reason: str = f"no limits for this service's own error body: {error.errors(include_input=False)}"
        raise RuntimeFileError(path=path, reason=reason) from error
