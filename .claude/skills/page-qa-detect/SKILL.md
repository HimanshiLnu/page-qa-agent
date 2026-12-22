---
name: page-qa-detect
description: Check one web page and write findings.json for page-qa-report. It renders the page on desktop (1366×768) and an iPhone 13, checks the visible links, runs the 6 v1 axe rules, and collects the visible text and a crop of each image. Use before page-qa-report, or when asked to check a page's links, accessibility, text or images.
---

# page-qa-detect

Renders one page and writes the facts about it to `findings.json`, the contract with `page-qa-report`. The script does all the work. You (Claude) only run it and pass on what it prints. Don't edit `findings.json` by hand.

`<skill>` means this folder (`.claude/skills/page-qa-detect`). Run the commands from the project root.

## 0 · Once per machine

This needs Python 3.11 or later (`axe-playwright-python` requires it).

```
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## 1 · Run

```
python <skill>/scripts/detect.py <url>
```

`python detect.py <url>` at the project root does the same thing. For the Northfield demo, start `python demo/serve.py` first and use `http://localhost:8000/demo/northfield/`.

If it exits with 1, the page could not be loaded. It prints why, and the last good run is left as it was. Tell the person and stop.

## 2 · Output

Everything goes in `runs/dry-run/` at the project root, replaced on each run that succeeds:

- `findings.json`: `url`, `checked_at`, `views`, `links`, `axe`, `images`, `text`
- `desktop.png`, `phone.png`: full-page screenshots
- `img/<id>.png`: one crop per image, named by its id in `images`

A link is `broken` only for 404, 410 or no DNS. Anything else that fails, such as a 403 from a site that blocks bots, is `couldnt_check`. Region, above the fold, matching across views, which text is taken and the image crops are still temporary guesses (tickets 04-07).

Each run replaces `runs/dry-run`, so to keep one, copy it to another folder under `runs/`.

## 3 · Hand-off

Tell the person where the run is and sum up what the script printed in a few lines: broken links, axe findings, images and the number of text blocks. If they want the report, go on with the `page-qa-report` skill, with `runs/dry-run` as its `<run>`.
