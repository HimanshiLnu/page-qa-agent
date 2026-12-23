"""Prepare each image's alt text for Claude to judge.

Usage: python images.py <run folder or findings.json>

Writes alt_candidates.json next to findings.json. Missing alt (alt is null) is decided
here as "missing" and needs no judgment. Alt text that looks like a file name gets a
hint. Everything else is left for Claude (prompts/alt.md).
"""
import argparse
import re
import sys

from common import load_json, run_dir, save_json

FILE_NAME = re.compile(r"(\.(png|jpe?g|gif|svg|webp|avif)\b)|(_v\d+\b)|(^(img|dsc|image)[-_]?\d+)|(^[\w-]+_[\w_-]+$)", re.I)


def looks_like_file_name(alt):
    return bool(alt) and bool(FILE_NAME.search(alt.strip()))


def prepare(findings, folder):
    out = []
    for img in findings.get("images") or []:
        alt = img.get("alt")
        crop = img.get("crop")
        entry = {
            "image_id": img["id"], "src": img.get("src"), "alt": alt,
            "in_link": bool(img.get("in_link")), "nearby_text": img.get("nearby_text"),
            "region": img.get("region", "other"), "views": img.get("views", []),
            "crop_path": str(folder / crop) if crop and (folder / crop).is_file() else None,
            "decided": None, "hint": None,
        }
        if alt is None:
            entry["decided"] = "missing"
        elif looks_like_file_name(alt):
            entry["hint"] = "The alt text looks like a file name, so it probably says nothing useful."
        out.append(entry)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run")
    args = ap.parse_args(argv)

    folder = run_dir(args.run)
    findings = load_json(folder / "findings.json")
    images = prepare(findings, folder)
    data = {
        "skipped": None if images else "Detection gave no images, so alt text quality was not judged. "
                                        "Images with no alt at all still show up through the accessibility check.",
        "images": images,
    }
    save_json(folder / "alt_candidates.json", data)
    print(f"Wrote {folder / 'alt_candidates.json'}")
    if data["skipped"]:
        print(f"  skipped: {data['skipped']}")
    for e in images:
        state = f"decided: {e['decided']}" if e["decided"] else "for Claude to judge"
        crop = "with crop" if e["crop_path"] else "no crop"
        print(f"  - {e['image_id']} {e['src']} ({state}, {crop})")


if __name__ == "__main__":
    sys.exit(main())
