"""Strict JSON Schema handling for agent tool arguments."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError


def strict_tool_schema(parameters: dict[str, Any] | None) -> dict[str, Any]:
    """Return a validated schema that rejects undeclared object properties."""
    schema = deepcopy(parameters or {})
    if not isinstance(schema, dict):
        raise TypeError("Tool parameters schema must be a JSON Schema object.")
    if "type" not in schema:
        schema["type"] = "object"
    if schema["type"] != "object":
        raise ValueError("Tool parameters schema must have type 'object'.")

    def close_objects(node: Any) -> None:
        if isinstance(node, dict):
            node_type = node.get("type")
            object_type = node_type == "object" or (
                isinstance(node_type, list) and "object" in node_type
            )
            if object_type or "properties" in node:
                if node_type is not None and not object_type:
                    raise ValueError(
                        "A tool parameter object schema must have type 'object'."
                    )
                if node_type is None:
                    node["type"] = "object"
                node["additionalProperties"] = False
            for keyword in (
                "properties",
                "patternProperties",
                "$defs",
                "definitions",
                "items",
                "prefixItems",
                "allOf",
                "anyOf",
                "oneOf",
                "not",
                "if",
                "then",
                "else",
                "propertyNames",
                "contains",
                "dependentSchemas",
            ):
                if keyword in node:
                    value = node[keyword]
                    if keyword in {
                        "properties",
                        "patternProperties",
                        "$defs",
                        "definitions",
                        "dependentSchemas",
                    } and isinstance(value, dict):
                        for child in value.values():
                            close_objects(child)
                    else:
                        close_objects(value)
        elif isinstance(node, list):
            for value in node:
                close_objects(value)

    close_objects(schema)
    Draft202012Validator.check_schema(schema)
    return schema


def validate_tool_arguments(
    validator: Draft202012Validator,
    tool_name: str,
    arguments: dict[str, Any],
) -> str | None:
    """Return a safe validation error, or ``None`` for valid arguments."""
    errors = sorted(
        validator.iter_errors(arguments),
        key=lambda error: (list(map(str, error.absolute_path)), error.validator or ""),
    )
    if not errors:
        return None

    error: ValidationError = errors[0]
    path = "$"
    for part in error.absolute_path:
        path += f"[{part}]" if isinstance(part, int) else f".{part}"
    return (
        f"Invalid arguments for tool '{tool_name}': {path} failed "
        f"'{error.validator or 'schema'}' validation."
    )


__all__ = ["strict_tool_schema", "validate_tool_arguments"]
