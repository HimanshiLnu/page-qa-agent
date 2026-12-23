"""Shared helpers for the page-qa-report scripts. Standard library only."""
import json
import sys
from pathlib import Path

# Page text can be in any language. A Windows console defaults to a code page
# that can't show most of it, so printing would crash: print UTF-8 instead.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

SKILL_DIR = Path(__file__).resolve().parent.parent


def run_dir(arg):
    """Accept a run folder or a path to its findings.json; return the folder."""
    p = Path(arg)
    if p.is_file():
        p = p.parent
    if not (p / "findings.json").is_file():
        raise SystemExit(f"No findings.json in {p}")
    return p


def load_json(path, default=None):
    path = Path(path)
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_allowlist(path):
    """One word per line; '#' starts a comment. A missing file is an empty list."""
    words = set()
    if path and Path(path).is_file():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            word = line.split("#", 1)[0].strip()
            if word:
                words.add(word.lower())
    return words
