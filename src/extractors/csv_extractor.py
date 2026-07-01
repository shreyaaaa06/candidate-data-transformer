"""
Recruiter CSV extractor -- the "structured" source.

Expected columns (per problem statement): name, email, phone,
current_company, title. We're deliberately lenient about column casing
and extra/missing columns, since real recruiter exports are messy.
"""

import csv
import os
from typing import Optional
from src.extractors.base import BaseExtractor
from src.models import RawFieldValue


class CSVExtractor(BaseExtractor):
    source_type = "csv"

    def extract_all(self, path: str) -> list:
        """
        A CSV can contain many candidates (many rows). Returns a list of
        per-row field dicts. Returns [] (not an error) if the file is
        missing, empty, or unreadable -- callers just get nothing to merge.
        """
        if not path or not os.path.isfile(path):
            return []

        rows_out = []
        try:
            with open(path, newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                if not reader.fieldnames:
                    return []
                # normalize header names: lowercase + strip whitespace
                normalized_fields = {name: name.strip().lower() for name in reader.fieldnames}

                for i, raw_row in enumerate(reader):
                    row = {normalized_fields[k]: (v.strip() if isinstance(v, str) else v)
                           for k, v in raw_row.items() if k in normalized_fields}
                    source_id = f"{os.path.basename(path)}:row{i+2}"  # +2 = header + 1-index
                    rows_out.append(self._row_to_fields(row, source_id))
        except Exception:
            # Malformed CSV (bad encoding, corrupt structure, etc) -> degrade
            # gracefully rather than crashing the whole run.
            return []

        return rows_out

    def extract(self, source: str) -> Optional[dict]:
        """Single-row convenience wrapper, required by BaseExtractor."""
        rows = self.extract_all(source)
        return rows[0] if rows else None

    def _row_to_fields(self, row: dict, source_id: str) -> dict:
        fields = {}

        def add(field_name, raw_key, method="direct"):
            val = row.get(raw_key)
            if val not in (None, ""):
                fields[field_name] = RawFieldValue(
                    value=val, source_type=self.source_type,
                    source_id=source_id, method=method,
                )

        add("full_name", "name")
        add("email", "email")
        add("phone", "phone")
        add("company", "current_company")
        add("title", "title")

        return fields
