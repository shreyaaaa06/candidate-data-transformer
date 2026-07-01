# Multi-Source Candidate Data Transformer

Merges candidate data from a **structured source (recruiter CSV)** and an **unstructured source
(GitHub profile URL, via the public GitHub REST API)** into one clean, canonical candidate profile
per person, with per-field provenance and confidence, and a runtime-configurable output projection.

See `Shreya S_sshreyakp@gmail.com_Eightfold.pdf` for the full design writeup (pipeline stages, merge
policy, confidence formula, edge cases, and descoped items).

## Setup

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Run it

**Default full schema** (no config = every canonical field returned):
```bash
python main.py --csv sample_inputs/recruiters.csv \
                --github-urls sample_inputs/github_urls.txt \
                --out output/result_default.json
```

**Custom output config** (subset of fields, renamed, normalized, `on_missing` policy):
```bash
python main.py --csv sample_inputs/recruiters.csv \
                --github-urls sample_inputs/github_urls.txt \
                --config config/custom_config_example.json \
                --out output/result_custom.json
```

Either `--csv` or `--github-urls` alone also works (the pipeline needs at least one source, not both).

## Run the tests

```bash
pytest tests/ -v
```

Tests cover: cross-source merge (CSV + a **mocked** GitHub response, so the test suite doesn't
depend on live network / GitHub's rate limits), a missing/corrupt CSV file, an invalid GitHub URL,
and the `on_missing: "omit"` config policy dropping an incomplete candidate.

## Project layout

```
main.py                     CLI entry point
src/
  models.py                 Canonical record shape + source priority/confidence constants
  extractors/
    base.py                 Shared extractor interface
    csv_extractor.py        Structured source (recruiter CSV)
    github_extractor.py     Unstructured source (GitHub public API)
  normalize.py               Phone (E.164), skill aliasing, date, location normalization
  merge.py                   Cross-source candidate matching + conflict resolution
  confidence.py              Confidence scoring
  project.py                 Runtime output-config projection layer
  validate.py                 Output validation (default schema + custom config)
  pipeline.py                 Orchestrates all of the above
config/
  default_config.json         Explicit full-schema config (same result as passing no --config)
  custom_config_example.json  Subset/rename/normalize example, matching the assignment's example
sample_inputs/
  recruiters.csv               3 rows, deliberately includes missing fields
  github_urls.txt               1 real profile + 1 non-existent profile (edge case demo)
tests/
  test_pipeline.py
```

## Design decisions worth calling out

- **Match key**: normalized email if present in a source; otherwise normalized full name is used
  as a fallback, and the merge confidence is penalized when a cross-source match relied on the
  name fallback (name collisions are less certain than email collisions).
- **Conflict resolution**: a static per-field source-priority table — recruiter CSV wins for
  contact-type fields (email, phone, company, title, since it's human-verified), GitHub wins for
  self-reported / derived fields (headline, location, skills).
- **Config projection is fully decoupled**: the extractor/merge/confidence stages always build the
  *same* internal canonical record regardless of config. Only `src/project.py` reads the config —
  so adding new output shapes never requires touching the core engine.

## Known limitations / descoped (see design doc for full list)

- LinkedIn and resume (PDF/DOCX) parsing are not implemented — the extractor interface
  (`src/extractors/base.py`) is built so they can be added later without touching merge/confidence/
  projection code.
- Skill extraction from GitHub is language-list-based (per-repo `language` field), not NLP-based.
- GitHub's public API is unauthenticated and rate-limited to 60 requests/hour per IP. On a shared
  or already-active IP this can cause `403` responses; the pipeline treats this exactly like any
  other unreachable source — it's skipped with a warning, not a crash. Adding a `GITHUB_TOKEN`
  environment variable and an `Authorization` header in `github_extractor.py` would raise this
  limit to 5,000/hour for real usage.
