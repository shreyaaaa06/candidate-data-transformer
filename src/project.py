"""
Projection layer.

Takes a fully-merged canonical record (a plain dict) and a runtime config,
and reshapes it into whatever the config asks for. This is the ONLY place
that knows about custom output configs -- extraction, normalization, and
merge logic upstream never change based on what a config requests.

Config shape (see assignment example):
{
  "fields": [
    {"path": "full_name", "from": "full_name", "type": "string", "required": true},
    {"path": "primary_email", "from": "emails[0]", "type": "string", "required": true},
    {"path": "phone", "from": "phones[0]", "type": "string", "normalize": "E164"},
    {"path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical"}
  ],
  "include_confidence": true,
  "on_missing": "null"   # "null" | "omit" | "error"
}
"""

import re
from src.normalize import normalize_phone, normalize_skill, normalize_skills_list


class MissingRequiredFieldError(Exception):
    pass


def _get_value(record: dict, path: str):
    """Resolve a canonical-record path like 'emails[0]' or 'skills[].name'."""
    if "[]." in path:
        base, sub = path.split("[].", 1)
        lst = record.get(base)
        if not isinstance(lst, list):
            return None
        return [item.get(sub) for item in lst if isinstance(item, dict) and item.get(sub) is not None]

    if path.endswith("[]"):
        return record.get(path[:-2])

    m = re.match(r"^([a-zA-Z_]+)\[(\d+)\]$", path)
    if m:
        base, idx = m.group(1), int(m.group(2))
        lst = record.get(base)
        if isinstance(lst, list) and len(lst) > idx:
            return lst[idx]
        return None

    if "." in path:
        current = record
        for part in path.split("."):
            if isinstance(current, dict):
                current = current.get(part)
            else:
                return None
        return current

    return record.get(path)


def _set_nested(output: dict, path: str, value):
    parts = path.split(".")
    current = output
    for p in parts[:-1]:
        current = current.setdefault(p, {})
    current[parts[-1]] = value


def _apply_normalize(value, normalize: str):
    if value is None:
        return None
    if normalize == "E164":
        return normalize_phone(value) if isinstance(value, str) else value
    if normalize == "canonical":
        if isinstance(value, list):
            return normalize_skills_list(value)
        return normalize_skill(value)
    return value  # unknown normalize hint -> leave value as-is rather than error


def project_record(canonical_dict: dict, config: dict) -> dict:
    output = {}
    on_missing = config.get("on_missing", "null")

    for field_spec in config.get("fields", []):
        out_path = field_spec["path"]
        from_path = field_spec.get("from", out_path)
        normalize = field_spec.get("normalize")
        required = field_spec.get("required", False)

        value = _get_value(canonical_dict, from_path)
        if normalize:
            value = _apply_normalize(value, normalize)

        is_missing = value is None or value == [] or value == ""
        if is_missing:
            if on_missing == "omit":
                continue  # drop this key from output entirely
            elif on_missing == "error":
                raise MissingRequiredFieldError(
                    f"Field '{out_path}' (from '{from_path}') is missing and on_missing policy is 'error'"
                )
            else:
                value = None  # "null" policy (default)

        _set_nested(output, out_path, value)

    if config.get("include_confidence", False):
        output["overall_confidence"] = canonical_dict.get("overall_confidence")
        output["provenance"] = canonical_dict.get("provenance")

    return output
