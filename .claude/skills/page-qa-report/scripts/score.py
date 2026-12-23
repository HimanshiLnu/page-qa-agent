"""Rank what to fix first, with a fixed formula, and say who should fix each item.

Usage: python score.py <run folder or findings.json>

Reads findings.json, typo_candidates.json, alt_candidates.json and Claude's verdicts in
judgments.json (typos[], alt[]). Adds ranked[], top5[], check_by_hand[], not_a_problem{},
not_checked[] and ok_links to judgments.json, keeping everything Claude wrote.

Mismatched links (links.py) are never ranked: they go to check_by_hand[], with a fix owner.

score = severity x place x reach
  place = region weight, x FOLD_BONUS if above the fold in any view
  reach = BOTH_VIEWS_BONUS if seen on desktop and phone (phone-only is not penalised)
"""
import argparse
import re
import sys

import links as link_words
from common import SKILL_DIR, load_json, run_dir, save_json

# --- The formula. Change weights here, nowhere else. ---------------------------------
SEVERITY = {
    "link_broken": 5,
    "alt_missing": 4,
    "alt_weak_link": 4,        # weak alt on an image that is a link's only text
    "typo": 3,
    "axe:color-contrast": 3,
    "axe_other": 3,
    "alt_weak": 2,
    "alt_should_be_empty": 1,
}
REGION = {"main": 1.5, "nav": 1.5, "header": 1.2, "other": 1.0, "footer": 0.6}
FOLD_BONUS = 1.5
BOTH_VIEWS_BONUS = 1.2
TOP_N = 5
# --------------------------------------------------------------------------------------

TYPO_VERDICTS = {"typo", "name_or_brand", "unsure"}
ALT_VERDICTS = {"good", "weak", "should_be_empty", "missing"}
SRC = re.compile(r'src="([^"]+)"')


def place_factor(region, above_fold):
    factor = REGION.get(region or "other", 1.0)
    if above_fold and any(above_fold.values()):
        factor *= FOLD_BONUS
    return factor


def reach_factor(views):
    return BOTH_VIEWS_BONUS if {"desktop", "phone"} <= set(views or []) else 1.0


def tags_for(views):
    views = set(views or [])
    if views == {"phone"}:
        return ["phone only"]
    if views == {"desktop"}:
        return ["desktop only"]
    return []


class Owners:
    def __init__(self, table):
        self.labels = table["labels"]
        self.kinds = table["kinds"]

    def __call__(self, kind, region):
        rule = self.kinds.get(kind) or self.kinds.get("axe_other" if kind.startswith("axe:") else kind)
        owner = rule.get("owner_by_region", {}).get(region, rule["owner"])
        return {"owner": owner, "owner_label": self.labels[owner], "how": rule.get("how", "")}


def make_item(item_id, kind, severity_key, title, fix, region, views, above_fold, refs, owners, **extra):
    severity = SEVERITY[severity_key]
    score = severity * place_factor(region, above_fold) * reach_factor(views)
    item = {
        "id": item_id, "kind": kind, "title": title, "fix": fix,
        "region": region or "other", "views": list(views or []),
        "above_fold": bool(above_fold and any(above_fold.values())),
        "tags": tags_for(views), "severity": severity, "score": round(score, 2), "refs": refs,
    }
    item.update(owners(kind, region or "other"))
    item.update(extra)
    return item


def picture_label(img):
    """What to call an image in a plain sentence: a linked header image is the logo."""
    src = img.get("src") or ""
    if "logo" in src.lower() or (img.get("in_link") and img.get("region") == "header"):
        return "the logo"
    return src.split("?")[0].rsplit("/", 1)[-1] or "an image"


def score_run(findings, typo_cands, alt_cands, judgments, owners):
    items, check_by_hand, not_checked = [], [], []
    not_a_problem = {"names_and_brands": [], "allowlisted": [], "good_alt": []}

    # Links ---------------------------------------------------------------------------
    links = findings.get("links") or []
    for link in links:
        if link.get("status") == "broken":
            items.append(make_item(
                f"link:{link['id']}", "link_broken", "link_broken",
                f'Broken link: "{link.get("text") or link.get("href")}"',
                f'It goes to "{link.get("href")}", which does not exist (error {link.get("code")}). '
                "Point it to the right page, or remove it.",
                link.get("region"), link.get("views"), link.get("above_fold"), [link["id"]], owners,
                href=link.get("href")))
        elif link.get("status") == "couldnt_check":
            check_by_hand.append({
                "kind": "link", "title": f'Link: "{link.get("text")}"', "href": link.get("href"),
                "note": f"The site refused our check (error {link.get('code')}). "
                        "It may work for a person: open it once yourself.",
                "refs": [link["id"]]})
    ok_links = sum(1 for link in links if link.get("status") == "ok")

    # Mismatched links: they work, so they are never ranked. The most visible one comes first.
    if link_words.is_home_page(findings.get("url")):
        note = ("Its address is only the home page, the page it is already on. Click it once: if it jumps "
                "to the right part of the page, it is fine. If it only reloads the page or does nothing, "
                "it needs the right address.")
    else:
        note = ("Its address is only the home page. Click it once: if it takes you to the right part of "
                "the home page, it is fine. If it only opens the top of the home page, it needs the right "
                "address.")
    mismatched = sorted(
        link_words.home_only(findings),
        key=lambda l: -place_factor(l.get("region"), l.get("above_fold")) * reach_factor(l.get("views")))
    for link in mismatched:
        check_by_hand.append({
            "kind": "link_mismatch", "title": f'Link: "{link.get("text")}"', "href": link.get("href"),
            "note": note, "refs": [link["id"]], **owners("link_mismatch", link.get("region") or "other")})
    for text, count in link_words.generic_groups(findings).items():
        not_checked.append(
            f'Whether each of the {count} "{text}" links goes to the page for the heading it sits under. '
            "The check can't see where on the page a link sits, so click each one once.")

    # Alt text ------------------------------------------------------------------------
    verdicts = {v.get("image_id"): v for v in judgments.get("alt") or []}
    axe = findings.get("axe") or []
    axe_alt_by_src = {}
    for a in axe:
        if a.get("rule") == "image-alt":
            m = SRC.search(a.get("html") or "")
            axe_alt_by_src.setdefault(m.group(1) if m else a["id"], a)

    if alt_cands is None:
        not_checked.append("Alt text quality: the image step (images.py) was not run.")
    elif alt_cands.get("skipped"):
        not_checked.append(alt_cands["skipped"])

    for img in (alt_cands or {}).get("images", []):
        v = verdicts.get(img["image_id"], {})
        verdict = "missing" if img.get("decided") == "missing" else v.get("verdict")
        saw_image = bool(v.get("saw_image"))
        suggestion = v.get("suggested_alt")
        if verdict not in ALT_VERDICTS:
            check_by_hand.append({
                "kind": "image", "title": f"Image: {img['src']}",
                "note": f'Alt text "{img.get("alt")}" was not judged. Check that it describes the image.',
                "refs": [img["image_id"]]})
            continue
        if verdict == "good":
            not_a_problem["good_alt"].append({"image_id": img["image_id"], "src": img["src"], "alt": img["alt"],
                                              "decorative": img.get("alt") == "",
                                              "label": picture_label(img)})
            continue
        refs, above_fold = [img["image_id"]], None
        axe_hit = axe_alt_by_src.pop(img["src"], None) if verdict == "missing" else None
        if axe_hit:
            refs.append(axe_hit["id"])
            above_fold = axe_hit.get("above_fold")
        if verdict == "missing":
            kind, sev = "alt_missing", "alt_missing"
            title = f"Image has no alt text: {img['src']}"
            fix = f'Add alt text, for example: "{suggestion}".' if suggestion else "Add alt text that says what the image shows."
        elif verdict == "weak":
            kind, sev = "alt_weak", ("alt_weak_link" if img.get("in_link") else "alt_weak")
            title = f"Alt text doesn't help: {img['src']}"
            fix = f'Now it says "{img.get("alt")}".'
            if img.get("in_link"):
                fix += " The image is the link's only text, so this is all a screen reader says about the link."
            if suggestion:
                fix += f' Try: "{suggestion}".'
        else:
            kind, sev = "alt_should_be_empty", "alt_should_be_empty"
            title = f"Decorative image has alt text: {img['src']}"
            fix = 'It only decorates the page. Clear its alt text (alt="") so screen readers skip it.'
        items.append(make_item(
            f"alt:{img['image_id']}", kind, sev, title, fix, img.get("region"), img.get("views"),
            above_fold, refs, owners, src=img["src"], alt=img.get("alt"),
            saw_image=saw_image, note=v.get("note")))

    # Axe ------------------------------------------------------------------------------
    leftover_alt = {a["id"] for a in axe_alt_by_src.values()}
    for a in axe:
        rule = a.get("rule")
        if rule == "image-alt":
            if a["id"] not in leftover_alt:
                continue  # merged into an alt item above
            m = SRC.search(a.get("html") or "")
            src = m.group(1) if m else a.get("selector")
            items.append(make_item(
                f"axe:{a['id']}", "alt_missing", "alt_missing", f"Image has no alt text: {src}",
                "Add alt text that says what the image shows.",
                a.get("region"), a.get("views"), a.get("above_fold"), [a["id"]], owners,
                src=src, saw_image=False))
            continue
        kind = f"axe:{rule}"
        if rule == "color-contrast":
            title = "Text is hard to read: too little contrast"
            fix = ("Make the text darker or the background lighter. "
                   "Small text needs a contrast of at least 4.5 to 1.")
        else:
            title = f"Accessibility check failed: {rule}"
            fix = f"See the axe rule \"{rule}\" for this element."
        items.append(make_item(
            f"axe:{a['id']}", kind, kind if kind in SEVERITY else "axe_other", title, fix,
            a.get("region"), a.get("views"), a.get("above_fold"), [a["id"]], owners,
            rule=rule, impact=a.get("impact"), html=a.get("html"), selector=a.get("selector")))

    # Typos ---------------------------------------------------------------------------
    if typo_cands is None:
        not_checked.append("Spelling: the spelling step (typos.py) was not run.")
    elif typo_cands.get("skipped"):
        not_checked.append(typo_cands["skipped"])
    else:
        not_a_problem["allowlisted"] = [a["word"] for a in typo_cands.get("allowlisted", [])]
    typo_verdicts = {v.get("word"): v for v in judgments.get("typos") or []}
    for cand in (typo_cands or {}).get("candidates", []):
        v = typo_verdicts.get(cand["word"], {})
        verdict = v.get("verdict")
        first = cand["occurrences"][0]
        if verdict == "name_or_brand":
            not_a_problem["names_and_brands"].append({"word": cand["word"], "note": v.get("note")})
        elif verdict == "typo":
            regions = [o.get("region") or "other" for o in cand["occurrences"]]
            region = max(regions, key=lambda r: REGION.get(r, 1.0))
            fix_word = v.get("suggestion") or cand.get("cspell_fix")
            fix = f'Change it to "{fix_word}". ' if fix_word else ""
            fix += f'It appears in: "{first["context"]}"'
            items.append(make_item(
                f"typo:{cand['word']}", "typo", "typo", f'Typo: "{cand["word"]}"', fix,
                region, ["desktop", "phone"], None, [o["text_id"] for o in cand["occurrences"]],
                owners, word=cand["word"], suggestion=fix_word))
        else:
            check_by_hand.append({
                "kind": "word", "title": f'Word: "{cand["word"]}"',
                "note": (v.get("note") or "Not sure whether this is a typo or a name.")
                        + f' It appears in: "{first["context"]}"',
                "refs": [o["text_id"] for o in cand["occurrences"]]})

    items.sort(key=lambda i: (-i["score"], -i["severity"], i["id"]))
    for rank, item in enumerate(items, 1):
        item["rank"] = rank

    # Counts for the short "Not a problem" lines ------------------------------------------
    images = (alt_cands or {}).get("images", [])
    summary = {
        "spelling": {
            "checked": typo_cands is not None and not typo_cands.get("skipped"),
            "typos": sum(1 for i in items if i["kind"] == "typo"),
            "unsure": sum(1 for c in check_by_hand if c["kind"] == "word"),
            "names_and_brands": len(not_a_problem["names_and_brands"]),
            "allowlisted": len(not_a_problem["allowlisted"]),
        },
        "pictures": {
            "checked": alt_cands is not None and not alt_cands.get("skipped"),
            "on_page": len(findings.get("images") or []),
            "total": len(images),
            "good": len(not_a_problem["good_alt"]),
            "decorative": [g["label"] for g in not_a_problem["good_alt"] if g["decorative"]],
        },
        "links": {
            "total": len(links),
            "ok": ok_links,
            "broken": sum(1 for link in links if link.get("status") == "broken"),
            "couldnt_check": sum(1 for link in links if link.get("status") == "couldnt_check"),
            "mismatched": len(mismatched),
        },
    }
    return {
        "ranked": items,
        "top5": [i["id"] for i in items[:TOP_N]],
        "check_by_hand": check_by_hand,
        "not_a_problem": not_a_problem,
        "not_checked": not_checked,
        "ok_links": ok_links,
        "summary": summary,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run")
    args = ap.parse_args(argv)

    folder = run_dir(args.run)
    judgments = load_json(folder / "judgments.json", default={}) or {}
    bad = [v for v in judgments.get("typos") or [] if v.get("verdict") not in TYPO_VERDICTS]
    bad += [v for v in judgments.get("alt") or [] if v.get("verdict") not in ALT_VERDICTS]
    for v in bad:
        print(f"  warning: unknown verdict {v.get('verdict')!r} in {v}; it goes to 'check by hand'")

    result = score_run(
        load_json(folder / "findings.json"),
        load_json(folder / "typo_candidates.json"),
        load_json(folder / "alt_candidates.json"),
        judgments,
        Owners(load_json(SKILL_DIR / "fix_owner.json")),
    )
    judgments.update(result)
    save_json(folder / "judgments.json", judgments)

    print(f"Wrote {folder / 'judgments.json'}")
    for item in result["ranked"]:
        star = "*" if item["id"] in result["top5"] else " "
        print(f" {star}{item['rank']:>2}. {item['score']:>6}  {item['title']}  [{item['owner']}]")
    for note in result["not_checked"]:
        print(f"  not checked: {note}")


if __name__ == "__main__":
    sys.exit(main())
