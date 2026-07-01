"""
Base extractor interface.

Every source type (CSV, GitHub, and later LinkedIn/resume/etc.) implements
this same interface. The pipeline only ever talks to `extract()` -- it
never needs to know the specifics of any one source. This is what makes
the extractor layer "pluggable": adding a new source later means writing
one new class here, nothing else in the pipeline changes.
"""

from abc import ABC, abstractmethod
from typing import Optional
from src.models import RawFieldValue


class BaseExtractor(ABC):
    source_type: str = "base"

    @abstractmethod
    def extract(self, source: str) -> Optional[dict]:
        """
        Extract raw fields from a single source (a file path or a URL).

        Must return a dict of {field_name: RawFieldValue}, or None if the
        source could not be read at all (missing file, dead URL, etc).
        Extractors must NEVER raise on malformed/missing data -- they
        catch their own errors and return partial results (or None),
        so one bad source never crashes the whole pipeline run.
        """
        raise NotImplementedError
