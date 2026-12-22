# Page QA Agent

Page QA Agent checks one web page and tells you what to fix first. It looks at the page on a desktop screen and on a phone (an iPhone 13). It checks every visible link, runs six accessibility rules, looks for spelling mistakes and judges each image's alt text. The result is `report.html`: a top 5 list of fixes, each with who should fix it (the page owner or a developer), plus anything that couldn't be checked.

It works as two Claude Code skills in `.claude/skills/`:

| Skill | What it does | Who does the work |
|---|---|---|
| `page-qa-detect` | Renders the page, checks the links, runs axe, and collects the text and a crop of each image. It writes `findings.json`. | A Python script, with no judgment involved |
| `page-qa-report` | Reads `findings.json`, judges spelling and alt text, ranks the top 5, and writes `report.html` | Scripts for the facts and the ranking formula; Claude for the three judgments |

## Requirements

- **Python 3.11 or later** (`axe-playwright-python` requires it)
- **Node 22.18 or later**, with npm, for the pinned spell checker (cspell)
- **Claude Code**, to run the report skill

So far it has been tested only on Windows 11.

## Install

From the project folder:

```
python -m pip install -r requirements.txt
python -m playwright install chromium
npm ci --prefix .claude/skills/page-qa-report
```

To keep these packages out of your main Python, make a virtual environment first (`python -m venv .venv`, then activate it).

Check that it installed. Both commands should finish without errors, and the second should end in `OK`:

```
python -c "import playwright, axe_playwright_python; print('detect: ok')"
python -m unittest discover -s .claude/skills/page-qa-report/tests -t .claude/skills/page-qa-report
```

## Run the demo

`demo/northfield/` is a made-up college page with problems planted on purpose, so you know what the agent should find. `demo/README.md` lists them.

1. Start the demo server and leave it running:

   ```
   python demo/serve.py
   ```

   It serves the page at http://localhost:8000/demo/northfield/. Port 8001 stands in for a partner site that blocks automated checks, so every request to it gets a 403.

2. In a second terminal, check the page:

   ```
   python detect.py http://localhost:8000/demo/northfield/
   ```

   This writes `runs/dry-run/`. It should find 5 links (one broken, phone only, and one blocked with 403), 2 axe problems (`color-contrast` and `image-alt`), 3 images and 8 blocks of text.

3. In Claude Code, in this folder, ask:

   > Run page-qa-report on runs/dry-run with the allow-list fixtures/northfield/allowlist.txt

4. Open `runs/dry-run/report.html`. The broken phone Register link should be at the top.

## Run it on any page

```
python detect.py <url>
```

Then, in Claude Code:

> Run page-qa-report on runs/dry-run with the allow-list allowlist.txt

`allowlist.txt` holds words that are spelled correctly but that a spell checker won't know, such as names, brands and acronyms, one per line. It's your own file. A missing file counts as empty. See `fixtures/northfield/allowlist.txt` for an example.

Things to know:

- **One page at a time.** The detector doesn't follow links to other pages.
- **Each run replaces `runs/dry-run`.** To keep a run, copy it to another folder under `runs/` and point the report at that folder. `runs/` is git-ignored, so reports of private pages stay out of the repo.
- **A failed run changes nothing.** If the page can't be loaded, `detect.py` exits with 1 and says why, and the last good run is left as it was.
- **`couldnt_check` doesn't mean broken.** A link counts as broken only for a 404, a 410 or an address that doesn't exist. A site that blocks bots (for example with a 403) is listed under "Not checked".

You can also ask Claude Code to "run page-qa-detect on <url>", and it will run the same script. `python detect.py` is a shortcut for `python .claude/skills/page-qa-detect/scripts/detect.py`.

## How the two skills meet: `findings.json`

`findings.json` is the contract between the skills. `page-qa-detect` writes it, and `page-qa-report` reads it without changing it. It has these top-level keys:

| Key | What it holds |
|---|---|
| `url`, `checked_at` | The page that was checked, and when |
| `views` | The desktop (1366×768) and phone (iPhone 13) viewport sizes |
| `links` | One entry per link: `id` (L1…), `href`, `text`, `status` (`ok`, `broken`, `couldnt_check`), `code`, `views`, `region`, `above_fold` |
| `axe` | One entry per failure of the six rules (`image-alt`, `color-contrast`, `link-name`, `button-name`, `label`, `html-has-lang`): `id` (A1…), `rule`, `impact`, `selector`, `html`, `views`, `region`, `above_fold` |
| `images` | One entry per image: `id` (I1…), `src`, `alt`, `crop` (a path under `img/`), `in_link`, `nearby_text`, `views`, `region`, `selector` |
| `text` | The visible text blocks: `id` (T1…), `text`, `region`, `selector` |

Next to it, the detector saves `desktop.png` and `phone.png` (full-page screenshots) and `img/<id>.png` (one crop per image). The report skill adds its own files to the same folder: `typo_candidates.json`, `alt_candidates.json`, `judgments.json` and `report.html`.

The ids tie the two together. Each ranked item in `judgments.json` lists the findings it came from in `refs`. For example, the missing hero alt is `["I2", "A2"]`: the image, and the axe `image-alt` failure on it. A hand-written `findings.json` for the demo is in `fixtures/northfield/`. It shows the shape without running the detector.

## More

- `.claude/skills/page-qa-detect/SKILL.md` and `.claude/skills/page-qa-report/SKILL.md`: the steps each skill follows
- `demo/README.md`: the planted problems and what the agent should say about each
- `GLOSSARY.md`: the terms used here
