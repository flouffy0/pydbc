"""Minimal JSON Schema validation helper for repository schema tests."""

from __future__ import annotations

from typing import Any


def _resolve(schema: dict[str, Any], root: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if not isinstance(ref, str):
        return schema
    if not ref.startswith("#/"):
        msg = f"unsupported schema ref {ref!r}"
        raise ValueError(msg)
    target: Any = root
    for part in ref[2:].split("/"):
        target = target[part]
    if not isinstance(target, dict):
        msg = f"schema ref {ref!r} does not resolve to an object"
        raise TypeError(msg)
    return target


def _matches_type(value: object, expected: str) -> bool:  # noqa: PLR0911 - one branch per JSON type
    if expected == "null":
        return value is None
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    msg = f"unsupported schema type {expected!r}"
    raise ValueError(msg)


def schema_errors(  # noqa: C901, PLR0912 - explicit JSON Schema keyword dispatch
    instance: object, schema: dict[str, Any], *, root: dict[str, Any] | None = None, path: str = "$"
) -> list[str]:
    """Return human-readable validation errors for one JSON Schema subset."""
    actual_root = schema if root is None else root
    resolved = _resolve(schema, actual_root)
    errors: list[str] = []
    expected = resolved.get("type")
    if isinstance(expected, str):
        expected_types = [expected]
    elif isinstance(expected, list):
        expected_types = [item for item in expected if isinstance(item, str)]
    else:
        expected_types = []
    if expected_types and not any(_matches_type(instance, item) for item in expected_types):
        return [f"{path}: expected type {expected_types!r}, got {type(instance).__name__}"]
    if "const" in resolved and instance != resolved["const"]:
        errors.append(f"{path}: expected const {resolved['const']!r}, got {instance!r}")
    enum = resolved.get("enum")
    if isinstance(enum, list) and instance not in enum:
        errors.append(f"{path}: {instance!r} is not one of {enum!r}")
    minimum = resolved.get("minimum")
    if isinstance(minimum, (int, float)) and isinstance(instance, (int, float)) and instance < minimum:
        errors.append(f"{path}: {instance!r} is below minimum {minimum!r}")
    if isinstance(instance, dict):
        properties = resolved.get("properties", {})
        if isinstance(properties, dict):
            required = resolved.get("required", [])
            if isinstance(required, list):
                errors.extend(
                    f"{path}: missing required property {key!r}"
                    for key in required
                    if isinstance(key, str) and key not in instance
                )
            for key, value in instance.items():
                if key in properties and isinstance(properties[key], dict):
                    errors.extend(schema_errors(value, properties[key], root=actual_root, path=f"{path}.{key}"))
                elif resolved.get("additionalProperties") is False:
                    errors.append(f"{path}: unexpected property {key!r}")
    if isinstance(instance, list) and isinstance(resolved.get("items"), dict):
        for index, item in enumerate(instance):
            errors.extend(schema_errors(item, resolved["items"], root=actual_root, path=f"{path}[{index}]"))
    return errors
