#!/usr/bin/env python3
"""Check an answer against source files. Standard library only, no network."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
VENDOR = SCRIPT_DIR / "vendor"
sys.path.insert(0, str(VENDOR if VENDOR.is_dir() else SCRIPT_DIR.parents[2] / "src"))

from ragops.mcp_app.checks import check_files  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answer", required=True)
    parser.add_argument("--source", action="append", required=True)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args()
    try:
        output, code = check_files(args.answer, args.source, as_json=args.format == "json")
    except (OSError, ValueError) as exc:
        raise SystemExit(f"check-answer error: {exc}") from exc
    print(output)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
