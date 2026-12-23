"""Find spelling candidates in the page text, for Claude to judge.

Usage: python typos.py <run folder or findings.json> [--allowlist allowlist.txt]

Reads findings.json -> text[], runs the skill's pinned cspell on it, drops words on
the allow-list, and writes typo_candidates.json next to findings.json. It judges
nothing: names and brand words are sorted out by Claude afterwards (prompts/typo.md).
"""
import argparse
import re
import subprocess
import sys

from common import SKILL_DIR, load_allowlist, load_json, run_dir, save_json

LINE = re.compile(r"^stdin:(\d+):(\d+) - Unknown word \((.+?)\)(?: fix: \((.+?)\))?")


def cspell_command():
    pkg = load_json(SKILL_DIR / "node_modules" / "cspell" / "package.json")
    if not pkg:
        raise SystemExit(
            "cspell is not installed for this skill. Run once:\n"
            f'  npm ci --prefix "{SKILL_DIR}"\n(needs Node 22.18 or later)'
        )
    bin_path = SKILL_DIR / "node_modules" / "cspell" / pkg["bin"]["cspell"]
    return ["node", str(bin_path), "lint", "--no-progress", "--no-summary", "--no-color",
            "--no-must-find-files", "-c", str(SKILL_DIR / "cspell.json"), "stdin"]


def run_cspell(lines):
    """Spell-check one text item per line; return cspell's report lines."""
    proc = subprocess.run(cspell_command(), input="\n".join(lines) + "\n",
                          capture_output=True, text=True, encoding="utf-8")
    if proc.returncode not in (0, 1):
        raise SystemExit(f"cspell failed:\n{proc.stderr or proc.stdout}")
    return proc.stdout.splitlines()


def build_candidates(text_items, cspell_lines, allowlist):
    """Group unknown words by spelling and map them back to the text items."""
    candidates, allowlisted = {}, {}
    for raw in cspell_lines:
        m = LINE.match(raw.strip())
        if not m:
            continue
        line_no, word, fix = int(m.group(1)), m.group(3), m.group(4)
        if not 1 <= line_no <= len(text_items):
            continue
        item = text_items[line_no - 1]
        bucket = allowlisted if word.lower() in allowlist else candidates
        entry = bucket.setdefault(word, {"word": word, "cspell_fix": fix, "occurrences": []})
        if all(o["text_id"] != item["id"] for o in entry["occurrences"]):
            entry["occurrences"].append({
                "text_id": item["id"], "context": item["text"],
                "region": item.get("region", "other"), "selector": item.get("selector"),
            })
    return {
        "skipped": None,
        "candidates": list(candidates.values()),
        "allowlisted": [{"word": e["word"], "text_ids": [o["text_id"] for o in e["occurrences"]]}
                        for e in allowlisted.values()],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run")
    ap.add_argument("--allowlist", default="allowlist.txt",
                    help="your own list of words that are not typos (default: ./allowlist.txt)")
    args = ap.parse_args(argv)

    folder = run_dir(args.run)
    findings = load_json(folder / "findings.json")
    text_items = [t for t in findings.get("text") or [] if (t.get("text") or "").strip()]
    out = folder / "typo_candidates.json"

    if not text_items:
        save_json(out, {"skipped": "Detection gave no page text, so spelling was not checked.",
                        "candidates": [], "allowlisted": []})
    else:
        lines = [" ".join(t["text"].split()) for t in text_items]
        result = build_candidates(text_items, run_cspell(lines), load_allowlist(args.allowlist))
        save_json(out, result)

    data = load_json(out)
    print(f"Wrote {out}")
    if data["skipped"]:
        print(f"  skipped: {data['skipped']}")
    else:
        print(f"  {len(data['candidates'])} word(s) for Claude to judge, "
              f"{len(data['allowlisted'])} on the allow-list")
        for c in data["candidates"]:
            print(f"  - {c['word']}")


if __name__ == "__main__":
    sys.exit(main())
