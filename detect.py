"""Shortcut for the page-qa-detect skill: python detect.py <url>.

The detector lives in .claude/skills/page-qa-detect/scripts/detect.py; this loads it and runs it.
"""

import importlib.util
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / ".claude" / "skills" / "page-qa-detect" / "scripts" / "detect.py"
spec = importlib.util.spec_from_file_location("page_qa_detect", SCRIPT)
detect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(detect)

if __name__ == "__main__":
    sys.exit(detect.main())
