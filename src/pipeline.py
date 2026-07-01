"""
Pipeline orchestrator.

Wires together the 7 stages from the design doc:
detect_source -> extract_raw -> normalize_fields -> merge_records ->
assign_confidence -> project_to_output_config -> validate_output

(normalize + confidence are applied inline during merge, since both
extractors already normalize/tag as they go -- see merge.py / normalize.py)
"""

from src.extractors.csv_extractor import CSVExtractor
from src.extractors.github_extractor import GitHubExtractor
from src.merge import merge_records
from src.project import project_record, MissingRequiredFieldError
from src.validate import validate_canonical, validate_projected


def run_pipeline(csv_path: str = None, github_urls: list = None, config: dict = None) -> dict:
    """
    Runs the full pipeline and returns a report dict:
    {
        "candidates": [...],        # final output records (projected, if config given)
        "warnings": [...],          # non-fatal issues (skipped sources, validation notes)
        "sources_used": {...},      # what actually got read
    }
    """
    warnings = []
    github_urls = github_urls or []

    # --- 1 & 2: detect_source + extract_raw ---
    csv_extractor = CSVExtractor()
    csv_rows = csv_extractor.extract_all(csv_path) if csv_path else []
    if csv_path and not csv_rows:
        warnings.append(f"CSV source '{csv_path}' produced no usable rows (missing, empty, or malformed).")

    github_extractor = GitHubExtractor()
    github_rows = []
    for url in github_urls:
        fields = github_extractor.extract(url)
        if fields:
            github_rows.append(fields)
        else:
            warnings.append(f"GitHub source '{url}' was skipped (invalid, private, 404, or rate-limited).")

    # --- 3, 4, 5: normalize_fields + merge_records + assign_confidence ---
    # (normalization happens inside the extractors/merge stage as fields are built)
    canonical_records = merge_records(csv_rows, github_rows)

    # --- 6 & 7: project_to_output_config + validate_output ---
    output_candidates = []
    for record in canonical_records:
        record_dict = record.to_dict()

        canon_errors = validate_canonical(record_dict)
        for e in canon_errors:
            warnings.append(f"[{record.candidate_id}] {e}")

        if config:
            try:
                projected = project_record(record_dict, config)
            except MissingRequiredFieldError as e:
                warnings.append(f"[{record.candidate_id}] SKIPPED from output (on_missing=error): {e}")
                continue

            proj_errors = validate_projected(projected, config)
            if proj_errors:
                for e in proj_errors:
                    warnings.append(f"[{record.candidate_id}] {e}")
                if any("Missing required field" in e for e in proj_errors):
                    warnings.append(f"[{record.candidate_id}] SKIPPED from output: failed required-field validation")
                    continue

            output_candidates.append(projected)
        else:
            output_candidates.append(record_dict)

    return {
        "candidates": output_candidates,
        "warnings": warnings,
        "sources_used": {
            "csv_rows_read": len(csv_rows),
            "github_profiles_read": len(github_rows),
            "github_urls_attempted": len(github_urls),
        },
    }
