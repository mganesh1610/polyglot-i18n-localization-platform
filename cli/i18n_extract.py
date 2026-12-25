#!/usr/bin/env python3
"""Static extraction CLI for detecting i18n keys, missing keys, and hardcoded JSX/TSX UI strings."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys

SCAN_EXTENSIONS = {".tsx", ".ts", ".jsx", ".js"}

T_CALL_RE = re.compile(r"""\bt\(\s*["']([a-zA-Z0-9_.-]+)["']""")
FORMAT_MSG_RE = re.compile(r"""formatMessage\(\s*\{\s*id:\s*["']([a-zA-Z0-9_.-]+)["']""")
JSX_TEXT_RE = re.compile(r""">([^<>{}\n]+)<""")
UI_ATTR_RE = re.compile(r"""\b(placeholder|aria-label|title|alt)\s*=\s*["']([^"'{}\n]+)["']""")
HAS_LETTERS_RE = re.compile(r"""[A-Za-z]{2,}""")


@dataclass(frozen=True)
class HardcodedFinding:
    file: str
    line: int
    kind: str
    text: str
    suggested_key: str


@dataclass(frozen=True)
class ExtractionReport:
    scanned_files: int
    extracted_keys: list[str]
    missing_keys: list[str]
    hardcoded_findings: list[HardcodedFinding]


def _suggest_key(file_path: Path, text: str) -> str:
    stem = re.sub(r"[^a-z0-9]+", "_", file_path.stem.lower()).strip("_")
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:36]
    return f"ui.{stem}.{slug}"


def scan_directory(
    scan_dir: str | Path,
    registered_keys: set[str] | None = None,
) -> ExtractionReport:
    root = Path(scan_dir)
    files = sorted(
        p for p in root.rglob("*")
        if p.is_file() and p.suffix in SCAN_EXTENSIONS and "node_modules" not in p.parts
    )

    found_keys: set[str] = set()
    hardcoded: list[HardcodedFinding] = []

    for fpath in files:
        lines = fpath.read_text(encoding="utf-8").splitlines()
        for lineno, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("/*") or stripped.startswith("*"):
                continue

            for m in T_CALL_RE.finditer(line):
                found_keys.add(m.group(1))
            for m in FORMAT_MSG_RE.finditer(line):
                found_keys.add(m.group(1))

            if fpath.suffix in {".tsx", ".jsx"}:
                for m in JSX_TEXT_RE.finditer(line):
                    candidate = m.group(1).strip()
                    if candidate and HAS_LETTERS_RE.search(candidate) and not candidate.startswith("=>"):
                        hardcoded.append(
                            HardcodedFinding(
                                file=str(fpath),
                                line=lineno,
                                kind="jsx_text",
                                text=candidate,
                                suggested_key=_suggest_key(fpath, candidate),
                            )
                        )
                for m in UI_ATTR_RE.finditer(line):
                    attr_name, attr_val = m.group(1), m.group(2).strip()
                    if attr_val and HAS_LETTERS_RE.search(attr_val):
                        hardcoded.append(
                            HardcodedFinding(
                                file=str(fpath),
                                line=lineno,
                                kind=f"attr:{attr_name}",
                                text=attr_val,
                                suggested_key=_suggest_key(fpath, attr_val),
                            )
                        )

    extracted = sorted(found_keys)
    missing = sorted(k for k in extracted if registered_keys is not None and k not in registered_keys)
    return ExtractionReport(
        scanned_files=len(files),
        extracted_keys=extracted,
        missing_keys=missing,
        hardcoded_findings=hardcoded,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan React/TSX/JS files for i18n keys and hardcoded UI copy.")
    parser.add_argument("--scan-dir", required=True, help="Directory to scan")
    parser.add_argument("--catalog", help="Optional JSON file containing registered i18n keys (list or dict)")
    parser.add_argument("--json-out", help="Optional path to write JSON extraction report")
    parser.add_argument("--fail-on-issues", action="store_true", help="Exit non-zero if missing keys or hardcoded strings are found")
    args = parser.parse_args(argv)

    registered: set[str] | None = None
    if args.catalog:
        raw = json.loads(Path(args.catalog).read_text(encoding="utf-8"))
        registered = set(raw.keys() if isinstance(raw, dict) else raw)

    report = scan_directory(args.scan_dir, registered_keys=registered)
    payload = {
        "scanned_files": report.scanned_files,
        "extracted_keys": report.extracted_keys,
        "missing_keys": report.missing_keys,
        "hardcoded_findings": [asdict(f) for f in report.hardcoded_findings],
    }

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    else:
        print(json.dumps(payload, indent=2))

    if args.fail_on_issues and (report.missing_keys or report.hardcoded_findings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
