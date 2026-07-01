"""
Tests for the pipeline. Run with: pytest tests/ -v

Covers:
- Cross-source merge (CSV + mocked GitHub) producing one unified record
- Missing/malformed CSV source degrading gracefully (no crash)
- Dead/invalid GitHub source degrading gracefully (no crash)
- Custom config on_missing="omit" dropping an incomplete candidate
"""

import json
import os
import sys
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.pipeline import run_pipeline
from src.extractors.github_extractor import GitHubExtractor


FIXTURE_DIR = os.path.join(os.path.dirname(__file__), "fixtures")
os.makedirs(FIXTURE_DIR, exist_ok=True)


def _write_csv(path, content):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def _mock_github_response(username="octocat", name="The Octocat", bio="GitHub mascot",
                           location="San Francisco, CA", languages=None):
    """Builds a fake requests.Response-like object for /users/{username}."""
    profile_resp = MagicMock()
    profile_resp.status_code = 200
    profile_resp.json.return_value = {
        "login": username,
        "name": name,
        "bio": bio,
        "location": location,
        "html_url": f"https://github.com/{username}",
        "blog": "",
        "company": None,
    }

    repos_resp = MagicMock()
    repos_resp.status_code = 200
    languages = languages or ["Python", "JS"]
    repos_resp.json.return_value = [{"language": lang} for lang in languages]

    return profile_resp, repos_resp


def test_cross_source_merge_with_mocked_github():
    """CSV row + mocked GitHub profile for the same person should merge into ONE record."""
    csv_path = os.path.join(FIXTURE_DIR, "one_candidate.csv")
    _write_csv(csv_path, "name,email,phone,current_company,title\nThe Octocat,octocat@github.com,+1 415 555 0101,GitHub Inc,Mascot\n")

    profile_resp, repos_resp = _mock_github_response(name="The Octocat")

    with patch("src.extractors.github_extractor.requests.get", side_effect=[profile_resp, repos_resp]):
        result = run_pipeline(
            csv_path=csv_path,
            github_urls=["https://github.com/octocat"],
        )

    assert result["sources_used"]["github_profiles_read"] == 1
    assert len(result["candidates"]) == 1  # merged into one, not two separate records

    record = result["candidates"][0]
    assert record["full_name"] == "The Octocat"
    assert "octocat@github.com" in record["emails"]           # from CSV
    assert record["headline"] == "GitHub mascot"               # from GitHub
    assert record["location"]["city"] == "San Francisco"       # from GitHub, parsed
    skill_names = [s["name"] for s in record["skills"]]
    assert "python" in skill_names and "javascript" in skill_names  # from GitHub, alias-normalized
    # provenance should reference both sources
    sources = {p["source"] for p in record["provenance"]}
    assert any("one_candidate.csv" in s for s in sources)
    assert any("github:octocat" in s for s in sources)


def test_missing_csv_file_does_not_crash():
    result = run_pipeline(csv_path="sample_inputs/does_not_exist.csv", github_urls=[])
    assert result["candidates"] == []
    assert any("no usable rows" in w for w in result["warnings"])


def test_invalid_github_url_is_skipped_not_fatal():
    csv_path = os.path.join(FIXTURE_DIR, "solo_candidate.csv")
    _write_csv(csv_path, "name,email,phone,current_company,title\nSolo Person,solo@example.com,,,\n")

    result = run_pipeline(
        csv_path=csv_path,
        github_urls=["https://github.com/"],  # malformed -- no username
    )
    assert len(result["candidates"]) == 1  # CSV candidate still produced
    assert any("skipped" in w.lower() for w in result["warnings"])


def test_on_missing_omit_drops_incomplete_candidate():
    csv_path = os.path.join(FIXTURE_DIR, "no_email_candidate.csv")
    _write_csv(csv_path, "name,email,phone,current_company,title\nNo Email Person,,,,\n")

    config = {
        "fields": [
            {"path": "full_name", "from": "full_name", "type": "string"},
            {"path": "primary_email", "from": "emails[0]", "type": "string", "required": True},
        ],
        "on_missing": "omit",
    }
    result = run_pipeline(csv_path=csv_path, github_urls=[], config=config)
    assert result["candidates"] == []
    assert any("SKIPPED from output" in w for w in result["warnings"])


def test_github_username_parsing():
    ext = GitHubExtractor()
    assert ext._username_from_url("https://github.com/octocat") == "octocat"
    assert ext._username_from_url("https://github.com/octocat/") == "octocat"
    assert ext._username_from_url("not-a-url") is None
