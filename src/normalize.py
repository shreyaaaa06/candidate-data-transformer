"""
Field-level normalization.

Each function takes one raw value and returns a normalized value, or None
if the input can't be meaningfully normalized (never raises/crashes).
"""

import phonenumbers

# Small canonical skill alias map. Real-world version would be much larger /
# loaded from a config file, but this demonstrates the approach cleanly.
SKILL_ALIASES = {
    "js": "javascript",
    "javascript": "javascript",
    "ts": "typescript",
    "typescript": "typescript",
    "py": "python",
    "python": "python",
    "golang": "go",
    "go": "go",
    "c++": "c++",
    "cpp": "c++",
    "c#": "c#",
    "csharp": "c#",
    "html": "html",
    "css": "css",
    "reactjs": "react",
    "react": "react",
    "node": "node.js",
    "nodejs": "node.js",
    "node.js": "node.js",
}

DEFAULT_REGION = "IN"  # fallback region for phone parsing when no country code given


def normalize_phone(raw: str, default_region: str = DEFAULT_REGION) -> str | None:
    if not raw:
        return None
    try:
        parsed = phonenumbers.parse(raw, default_region)
        if not phonenumbers.is_valid_number(parsed):
            return None
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except phonenumbers.NumberParseException:
        return None


def normalize_email(raw: str) -> str | None:
    if not raw:
        return None
    return raw.strip().lower()


def normalize_skill(raw: str) -> str:
    key = raw.strip().lower()
    return SKILL_ALIASES.get(key, key)  # unknown skills pass through lowercased, not dropped


def normalize_skills_list(raw_list: list) -> list:
    seen = []
    for item in raw_list:
        norm = normalize_skill(item)
        if norm not in seen:
            seen.append(norm)
    return seen


def normalize_location(raw: str) -> dict:
    """
    Naive but predictable split of a free-text location string into
    {city, region, country}. GitHub profile locations are inconsistent
    free text (e.g. "San Francisco, CA", "Bengaluru, India", "Remote"),
    so we do a best-effort comma split rather than guessing with a
    geocoding service (out of scope).
    """
    result = {"city": None, "region": None, "country": None}
    if not raw:
        return result
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if len(parts) == 1:
        result["city"] = parts[0]
    elif len(parts) == 2:
        result["city"], result["region"] = parts
    elif len(parts) >= 3:
        result["city"], result["region"], result["country"] = parts[0], parts[1], parts[-1]
    return result


def normalize_date_to_year_month(raw: str) -> str | None:
    """Best-effort conversion of common date strings to YYYY-MM."""
    if not raw:
        return None
    raw = raw.strip()
    # Already YYYY-MM
    if len(raw) == 7 and raw[4] == "-":
        return raw
    # YYYY-MM-DD -> trim to YYYY-MM
    if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
        return raw[:7]
    # Just a year
    if raw.isdigit() and len(raw) == 4:
        return f"{raw}-01"
    return None  # unrecognized format -> null, never guessed
