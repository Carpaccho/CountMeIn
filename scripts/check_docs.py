"""Audit local documentation links, report completeness, and tracked secrets."""

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "REPORT.md"
LINK = re.compile(r"!?\[[^]]+\]\(([^)]+)\)")
SECRET = re.compile(
    r"(?i)(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----|"
    r"postgresql(?:\+\w+)?://[^\s/@:]+:(?!password@)[^\s/@]+@)"
)


def local_links():
    failures = []
    for document in [ROOT / "README.md", ROOT / "REPORT.md", ROOT / "DEVOPS_PLAN.md"]:
        text = document.read_text(encoding="utf-8-sig")
        for target in LINK.findall(text):
            target = target.split("#", 1)[0].strip("<>")
            if not target or urlsplit(target).scheme in {"http", "https"}:
                continue
            path = document.parent / target
            if not path.exists():
                failures.append(f"{document.relative_to(ROOT)} -> {target}")
    return failures


def report_rows():
    lines = REPORT.read_text(encoding="utf-8-sig").splitlines()
    return [line for line in lines if re.match(r"^\|\s*(?:[1-9]|10)\s*\|", line)]


def tracked_secrets():
    names = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    hits = []
    for name in names:
        path = ROOT / name
        if path.suffix.lower() in {".png", ".docx", ".jtl"}:
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            continue
        for match in SECRET.finditer(text):
            hits.append(f"{name}:{match.group(0)[:40]}")
    return hits


def main():
    failures = local_links()
    rows = report_rows()
    if len(rows) != 10:
        failures.append(f"REPORT.md has {len(rows)} criterion rows, expected 10")
    failures.extend(f"tracked secret: {hit}" for hit in tracked_secrets())
    if failures:
        print("Documentation audit failed:")
        print("\n".join(failures))
        return 1
    print("Documentation audit passed: 10 report rows, local links present, no tracked secret patterns")
    return 0


if __name__ == "__main__":
    sys.exit(main())
