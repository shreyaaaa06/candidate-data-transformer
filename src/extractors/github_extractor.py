"""
GitHub profile URL extractor -- the "unstructured" source.

Takes a GitHub profile URL (e.g. https://github.com/octocat), hits the
public REST API (no auth required for public data), and derives:
  - full_name, headline (bio), location, links
  - skills (from repo languages)

This is our "unstructured" source in the sense that we're deriving
structured fields from an external profile rather than a fixed-schema
export -- the API itself returns JSON, but the *mapping* to our canonical
fields is bespoke, same as parsing a resume or LinkedIn page would be.
"""

import re
import requests
from typing import Optional
from src.extractors.base import BaseExtractor
from src.models import RawFieldValue

API_BASE = "https://api.github.com"
TIMEOUT_SECONDS = 8


class GitHubExtractor(BaseExtractor):
    source_type = "github"

    def _username_from_url(self, url: str) -> Optional[str]:
        match = re.search(r"github\.com/([A-Za-z0-9-]+)/?", url)
        return match.group(1) if match else None

    def extract(self, source: str) -> Optional[dict]:
        username = self._username_from_url(source)
        if not username:
            return None  # not a valid github profile URL -> skip source, don't crash

        try:
            profile_resp = requests.get(f"{API_BASE}/users/{username}", timeout=TIMEOUT_SECONDS)
        except requests.RequestException:
            return None  # network error -> skip source gracefully

        if profile_resp.status_code == 404:
            return None  # user doesn't exist
        if profile_resp.status_code == 403:
            return None  # rate-limited -> skip source rather than crash
        if profile_resp.status_code != 200:
            return None

        profile = profile_resp.json()
        source_id = f"github:{username}"
        fields = {}

        def add(field_name, val, method="direct"):
            if val not in (None, ""):
                fields[field_name] = RawFieldValue(
                    value=val, source_type=self.source_type,
                    source_id=source_id, method=method,
                )

        add("full_name", profile.get("name"))
        add("headline", profile.get("bio"))
        add("location_raw", profile.get("location"))
        add("github_link", profile.get("html_url"))
        add("blog_link", profile.get("blog"))
        add("company", profile.get("company"))

        # Derive skills from repo languages -- a couple of API calls, so we
        # fail soft: if this part errors out, we still keep the profile fields above.
        skills = self._derive_skills_from_repos(username)
        if skills:
            fields["skills_raw"] = RawFieldValue(
                value=skills, source_type=self.source_type,
                source_id=source_id, method="derived_from_repos",
            )

        return fields

    def _derive_skills_from_repos(self, username: str, max_repos: int = 10) -> list:
        try:
            resp = requests.get(
                f"{API_BASE}/users/{username}/repos",
                params={"sort": "updated", "per_page": max_repos},
                timeout=TIMEOUT_SECONDS,
            )
        except requests.RequestException:
            return []

        if resp.status_code != 200:
            return []

        try:
            repos = resp.json()
        except ValueError:
            return []

        languages = []
        for repo in repos:
            lang = repo.get("language")
            if lang and lang not in languages:
                languages.append(lang)
        return languages
