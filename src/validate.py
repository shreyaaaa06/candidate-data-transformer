"""
Validation stage.

Runs after projection. Checks the final output against the requested
schema (required fields present, basic type shape) before it's returned.
Never raises for a normal missing-optional-field case -- that's already
handled by the on_missing policy in project.py. This stage catches
structural problems: wrong type, required field absent despite policy,
etc, and reports them rather than silently shipping bad data.
"""


def _get_nested(d: dict, path: str):
    current = d
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def _type_matches(value, expected_type: str) -> bool:
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "string[]":
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    if expected_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return True  # unknown/unspecified type hint -> don't block


def validate_projected(output: dict, config: dict) -> list:
    """Returns a list of human-readable validation error strings (empty = valid)."""
    errors = []
    for field_spec in config.get("fields", []):
        path = field_spec["path"]
        required = field_spec.get("required", False)
        expected_type = field_spec.get("type")

        value = _get_nested(output, path)

        if required and value is None:
            errors.append(f"Missing required field: '{path}'")
            continue

        if value is not None and expected_type and not _type_matches(value, expected_type):
            errors.append(f"Field '{path}' expected type '{expected_type}', got {type(value).__name__}")

    return errors


def validate_canonical(record: dict) -> list:
    """Light sanity check on the default (non-projected) canonical schema."""
    errors = []
    required_top_level = ["candidate_id", "full_name", "emails", "phones", "provenance"]
    for key in required_top_level:
        if key not in record:
            errors.append(f"Canonical record missing key: '{key}'")
    if not isinstance(record.get("emails", []), list):
        errors.append("'emails' must be a list")
    if not isinstance(record.get("phones", []), list):
        errors.append("'phones' must be a list")
    return errors
