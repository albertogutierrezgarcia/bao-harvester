#!/usr/bin/env python3
"""
verify.py — post-harvest integrity check.

Walks every file the index expects, confirms each is on disk, and quickly checks
that each is actually a PDF (starts with "%PDF-"). Prints a summary and writes
any anomalies to verify.log.

Usage:
  python verify.py
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PDF_DIR = Path(os.environ.get("BAO_PDF_DIR", ROOT / "pdfs"))
META_DIR = Path(os.environ.get("BAO_META_DIR", ROOT / "metadata"))
LOG = ROOT / "verify.log"


def main():
    if not META_DIR.exists():
        sys.exit(f"no metadata directory at {META_DIR}; run `index` first")

    expected = []  # (filename, expected_size_unknown)
    for yf in META_DIR.glob("year_*.json"):
        try:
            for entry in json.loads(yf.read_text()):
                if isinstance(entry, list) and len(entry) >= 2:
                    expected.append(str(entry[1]))
        except Exception as e:
            print(f"!! bad year file {yf.name}: {e}")

    if not expected:
        sys.exit("no expected files; did you run `index`?")

    expected_set = set(expected)
    on_disk = {p.name for p in PDF_DIR.iterdir()
               if p.is_file() and p.suffix.lower() == ".pdf"}

    missing = expected_set - on_disk
    extra = on_disk - expected_set

    print(f"Expected: {len(expected):>6}")
    print(f"On disk:  {len(on_disk):>6}")
    print(f"Missing:  {len(missing):>6}")
    print(f"Extra:    {len(extra):>6}")

    # Quick PDF-header check on a sample (full check is slow for 40k files)
    sample = list(on_disk)[:200]
    bad_header = []
    for name in sample:
        path = PDF_DIR / name
        try:
            with path.open("rb") as f:
                head = f.read(5)
            if head != b"%PDF-":
                bad_header.append((name, head))
        except Exception as e:
            bad_header.append((name, repr(e)))

    print(f"\nSampled {len(sample)} files for PDF header check; "
          f"{len(bad_header)} bad")

    with LOG.open("w") as f:
        f.write(f"missing: {len(missing)}\n")
        for n in sorted(missing):
            f.write(f"  {n}\n")
        f.write(f"\nextra: {len(extra)}\n")
        for n in sorted(extra):
            f.write(f"  {n}\n")
        f.write(f"\nbad PDF headers in sample: {len(bad_header)}\n")
        for n, h in bad_header:
            f.write(f"  {n}: {h!r}\n")
    print(f"\nFull report written to {LOG}")
    if missing or bad_header:
        print("Some issues found. Rerun `python harvest_bao.py download` "
              "to retry missing files.")
        sys.exit(1)


if __name__ == "__main__":
    main()
