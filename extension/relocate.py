"""Rewrite the absolute paths recorded in the review keys and maps to where this package now lives.

    python3 relocate.py <package-dir>

The packets recorded each answer's run directory as an absolute path on the authors' machine; the
analysis checks that every label belongs to the answer it is applied to, so the paths must point here.
Only JSON and CSV files under review*/ and human-check/private/ are rewritten; nothing else changes.
"""
import sys
from pathlib import Path

ORIGINAL = "/Users/thanhhai/itec/outputs/iasc-extension-20261219"
here = Path(sys.argv[1]).resolve()
changed = 0
for folder in [*here.glob("review*"), here / "human-check" / "private"]:
    for path in folder.rglob("*"):
        if path.suffix in (".json", ".csv") and path.is_file():
            text = path.read_text(encoding="utf-8-sig" if path.suffix == ".csv" else "utf-8")
            if ORIGINAL in text and str(here) != ORIGINAL:
                path.write_text(text.replace(ORIGINAL, str(here)), encoding="utf-8")
                changed += 1
print(f"relocated {changed} files to {here}")
