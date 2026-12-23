---
name: page-qa-report
description: Turn a page-qa-detect findings.json into report.html, a plain report of what to fix first on a web page. It checks spelling (filtering out names and brand words), judges each image's alt text, ranks the top 5 fixes and says who should fix each one (the page owner or a developer). Use after page-qa-detect, or when asked for the page QA report from a findings.json.
---

# page-qa-report

Reads `findings.json` (the contract with `page-qa-detect`) and writes `report.html` next to it. The scripts handle facts and the formula. You (Claude) handle only the three judgments, using the prompts in `prompts/`. Don't change `findings.json`.

`<skill>` means this folder (`.claude/skills/page-qa-report`). `<run>` is the folder holding `findings.json`, or the path to the file itself. Run the commands from the project root.

## 0 · Once per machine

If `<skill>/node_modules/cspell` is missing, run `npm ci --prefix <skill>`. This needs Node 22.18 or later. Python 3.11+ with only the standard library is enough for the scripts.

## 1 · Prepare

```
python <skill>/scripts/typos.py <run> --allowlist allowlist.txt
python <skill>/scripts/images.py <run>
```

The allow-list is the person's own file. A missing file counts as empty. For the Northfield demo, use `fixtures/northfield/allowlist.txt`. These scripts write `typo_candidates.json` and `alt_candidates.json`. If either says `skipped`, there is nothing to judge for that check. Move on, and the report will list it under "Not checked".

## 2 · Judge spelling

Read `<skill>/prompts/typo.md` and follow it for every candidate in `typo_candidates.json`. Write `typos[]` into `<run>/judgments.json`, creating the file if needed and keeping any other keys.

## 3 · Judge alt text

Read `<skill>/prompts/alt.md` and follow it for every image in `alt_candidates.json`. Open each `crop_path` that exists with Read. Write `alt[]` into `judgments.json`.

## 4 · Rank

```
python <skill>/scripts/score.py <run>
```

This adds `ranked`, `top5`, `check_by_hand`, `not_a_problem`, `not_checked` and `ok_links` to `judgments.json`, and prints the ranking. The formula and weights live at the top of `score.py`. Who fixes each item comes from `<skill>/fix_owner.json`. Don't reorder by hand.

It also looks for mismatched links: links that work, but whose words don't match where they go. Today that means a link such as "Contact" or "Request Appointment" whose address is only the site's home page. These go to `check_by_hand` with a fix owner and are never ranked, because `findings.json` doesn't say what a click does: on Wix such a link scrolls to the right part of the page. For the same reason, whether a "Read More" link goes to the page for the heading it sits under is listed under "Not checked", not guessed. The rules and word lists are in `scripts/links.py`.

## 5 · Reasons

Read `<skill>/prompts/reasons.md`, then write `reasons{}` into `judgments.json` for each id in `top5`.

## 6 · Render

```
python <skill>/scripts/render.py <run>
```

Tell the person where `report.html` is, the top 5 in one line each, and anything under "Not checked".

## Tests

`python -m unittest discover -s <skill>/tests -t <skill>`. These use the Northfield fixtures, canned judgments, and no cspell.
