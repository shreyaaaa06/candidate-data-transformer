"""
Merge stage.

Groups raw per-source field dicts into one CanonicalRecord per candidate,
using the match key + field-winner policy from the design doc:

  - Match key: normalized email if present, else normalized full_name (fallback).
  - Field winner: static per-field source priority table below.
  - List fields (emails, phones, skills, links.other) are unioned, not overwritten.
"""

from src.models import CanonicalRecord, RawFieldValue
from src.confidence import field_confidence, overall_confidence
from src.normalize import (
    normalize_email, normalize_phone, normalize_skills_list, normalize_location,
)

# Per-field winner priority: first source in the list that has the field wins.
FIELD_PRIORITY = {
    "full_name": ["csv", "github"],
    "company": ["csv", "github"],
    "title": ["csv"],
    "headline": ["github"],
    "location_raw": ["github"],
}


def merge_records(csv_field_rows: list, github_field_rows: list) -> list:
    """
    Incremental grouping with two indexes (email, normalized name) so that
    e.g. a CSV row (has email) and a GitHub row for the same person (no
    email, only name) still land in the same group. Matching via the name
    index (rather than email) marks the group as having used the fallback
    match key, per the design doc's confidence policy.
    """
    groups = []          # list of {"fields": [...], "fallback_used": bool}
    email_index = {}     # normalized email -> group index
    name_index = {}      # normalized name -> group index

    for fields in csv_field_rows + github_field_rows:
        if not fields:
            continue  # a source that failed to extract anything -> skip, don't crash

        email = normalize_email(fields["email"].value) if "email" in fields else None
        name = fields["full_name"].value.strip().lower() if "full_name" in fields else None

        group_idx = None
        matched_via_name = False

        if email and email in email_index:
            group_idx = email_index[email]
        elif name and name in name_index:
            group_idx = name_index[name]
            matched_via_name = True

        if group_idx is None:
            groups.append({"fields": [], "fallback_used": False})
            group_idx = len(groups) - 1

        groups[group_idx]["fields"].append(fields)
        if matched_via_name:
            groups[group_idx]["fallback_used"] = True

        if email:
            email_index[email] = group_idx
        if name:
            name_index[name] = group_idx

    records = []
    for i, group in enumerate(groups):
        records.append(_build_record(f"cand_{i+1:04d}", group["fields"], group["fallback_used"]))
    return records


def _pick_winner(field_name: str, group: list) -> tuple:
    """Returns (winning RawFieldValue or None, agreement bool)."""
    candidates = {f[field_name].source_type: f[field_name] for f in group if field_name in f}
    if not candidates:
        return None, False

    agreement = False
    if len(candidates) > 1:
        values = {str(v.value).strip().lower() for v in candidates.values()}
        agreement = len(values) == 1

    priority_order = FIELD_PRIORITY.get(field_name, list(candidates.keys()))
    for source_type in priority_order:
        if source_type in candidates:
            return candidates[source_type], agreement
    # fallback: any source that has it
    any_value = next(iter(candidates.values()))
    return any_value, agreement


def _build_record(candidate_id: str, group: list, used_fallback_match: bool) -> CanonicalRecord:
    record = CanonicalRecord(candidate_id=candidate_id)
    provenance = []
    field_confidences = []

    def note(field_name, winner: RawFieldValue, agreement: bool):
        conf = field_confidence(winner.source_type, agreement, used_fallback_match)
        provenance.append({"field": field_name, "source": winner.source_id, "method": winner.method})
        field_confidences.append(conf)
        return conf

    # --- scalar fields with a defined winner ---
    winner, agree = _pick_winner("full_name", group)
    if winner:
        record.full_name = str(winner.value).strip()
        note("full_name", winner, agree)

    winner, agree = _pick_winner("title", group)
    title_val = str(winner.value).strip() if winner else None
    if winner:
        note("title", winner, agree)

    winner, agree = _pick_winner("company", group)
    company_val = str(winner.value).strip() if winner else None
    if winner:
        note("company", winner, agree)

    winner, agree = _pick_winner("headline", group)
    if winner:
        record.headline = str(winner.value).strip()
        note("headline", winner, agree)

    winner, agree = _pick_winner("location_raw", group)
    if winner:
        record.location = normalize_location(str(winner.value))
        note("location", winner, agree)

    # --- union / list fields ---
    emails = []
    for f in group:
        if "email" in f:
            norm = normalize_email(f["email"].value)
            if norm and norm not in emails:
                emails.append(norm)
                note("emails", f["email"], False)
    record.emails = emails

    phones = []
    for f in group:
        if "phone" in f:
            norm = normalize_phone(f["phone"].value)
            if norm and norm not in phones:
                phones.append(norm)
                note("phones", f["phone"], False)
    record.phones = phones

    raw_skills = []
    for f in group:
        if "skills_raw" in f:
            raw_skills.extend(f["skills_raw"].value)
            note("skills", f["skills_raw"], False)
    if raw_skills:
        normalized = normalize_skills_list(raw_skills)
        conf = field_confidence("github", agreement=False, used_fallback_match=used_fallback_match)
        record.skills = [{"name": s, "confidence": conf, "sources": ["github"]} for s in normalized]

    # links
    for f in group:
        if "github_link" in f:
            record.links["github"] = f["github_link"].value
            note("links.github", f["github_link"], False)
        if "blog_link" in f:
            record.links["portfolio"] = f["blog_link"].value
            note("links.portfolio", f["blog_link"], False)

    # experience: build one entry if we have at least company or title
    if company_val or title_val:
        record.experience = [{
            "company": company_val,
            "title": title_val,
            "start": None,
            "end": None,
            "summary": None,
        }]

    record.provenance = provenance
    record.overall_confidence = overall_confidence(field_confidences)
    return record
