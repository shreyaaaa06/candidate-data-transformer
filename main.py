#!/usr/bin/env python3
"""
Multi-Source Candidate Data Transformer -- CLI entry point.

Usage:
    python main.py --csv sample_inputs/recruiters.csv \\
                    --github-urls sample_inputs/github_urls.txt \\
                    --config config/default_config.json \\
                    --out output/result.json

    # Run with the default (unconfigured) full schema:
    python main.py --csv sample_inputs/recruiters.csv \\
                    --github-urls sample_inputs/github_urls.txt \\
                    --out output/result_default.json
"""

import argparse
import json
import sys

from src.pipeline import run_pipeline


def load_github_urls(path: str) -> list:
    if not path:
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
    except FileNotFoundError:
        return []


def load_config(path: str) -> dict | None:
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"WARNING: could not load config '{path}' ({e}); running with default full schema.", file=sys.stderr)
        return None


def main():
    parser = argparse.ArgumentParser(description="Multi-Source Candidate Data Transformer")
    parser.add_argument("--csv", help="Path to recruiter CSV export")
    parser.add_argument("--github-urls", help="Path to a text file of GitHub profile URLs (one per line)")
    parser.add_argument("--config", help="Path to a runtime output config JSON (omit for default full schema)")
    parser.add_argument("--out", default="output/result.json", help="Path to write output JSON")
    args = parser.parse_args()

    if not args.csv and not args.github_urls:
        parser.error("Provide at least one source: --csv and/or --github-urls")

    github_urls = load_github_urls(args.github_urls)
    config = load_config(args.config)

    result = run_pipeline(csv_path=args.csv, github_urls=github_urls, config=config)

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result["candidates"], f, indent=2)

    print(f"Wrote {len(result['candidates'])} candidate(s) to {args.out}")
    print(f"Sources used: {result['sources_used']}")
    if result["warnings"]:
        print(f"\n{len(result['warnings'])} warning(s):")
        for w in result["warnings"]:
            print(f"  - {w}")


if __name__ == "__main__":
    main()
