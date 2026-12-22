# Setup: install Page QA Agent in your own project

For the agent doing the install. `README.md` explains what Page QA Agent is. This file has the steps to copy its two skills into another project, check that they work, and change them to suit.

Names used below:

- `<source>` is a clone of this repo: `git clone https://github.com/HimanshiLnu/page-qa-agent`
- `<project>` is the person's own project folder: the one the skills go into
- Run every command from `<project>` unless a step says otherwise. Use forward slashes; they work in Git Bash and PowerShell. Where `python` isn't Python 3.11+, use `python3` or `py -3.11`.

## 1 · Check the requirements

```
python --version     # 3.11 or later
node --version       # 22.18 or later
npm --version
```

If any is missing or too old, stop and tell the person. The skills run in Claude Code (or another agent that reads `SKILL.md` skill folders). Tested so far on Windows 11 only, with Python 3.13 and Node 24.

## 2 · Copy the two skill folders

```
mkdir -p .claude/skills
cp -r <source>/.claude/skills/page-qa-detect .claude/skills/
cp -r <source>/.claude/skills/page-qa-report .claude/skills/
```

If `page-qa-report/node_modules/` came along, delete it. Step 3 installs it fresh.

Keep them at `<project>/<folder>/skills/<name>/`. The detector finds the project root by going four levels up from `page-qa-detect/scripts/detect.py`, and writes its runs there. For a harness that reads another folder, such as `.agents/skills/`, copy them there instead: it's the same depth, so this still works. Don't install them as personal skills in your home folder (`~/.claude/skills/`), or runs land in the wrong place. If you have to, see "Where runs are written" below.

Optional extras:
- **The shortcut:** `cp <source>/detect.py .` makes `python detect.py <url>` work in `<project>`.
- **Keep runs out of git:** add `runs/` to `<project>/.gitignore`. Runs hold screenshots and the text of the pages checked.

## 3 · Install what the skills need

```
python -m pip install -r <source>/requirements.txt
python -m playwright install chromium
npm ci --prefix .claude/skills/page-qa-report
```

The first command installs Playwright and axe-playwright-python at pinned versions. Use a virtual environment if the person wants them kept apart. `page-qa-detect/SKILL.md` says `pip install -r requirements.txt`. That file is in `<source>`, not `<project>`, and this step has already done it. The third command installs cspell 10.7.0 into the report skill's own folder.

## 4 · Check the install

This runs both skills, from `<project>`, on the demo page in `<source>`. The page has known answers. Nothing here needs Claude's judgment: the report step uses the canned judgments that ship with the skill's tests.

1. Start the demo server from `<source>` and leave it running (in the background, or in a second terminal):

   ```
   cd <source> && python demo/serve.py
   ```

2. Run the detector:

   ```
   python .claude/skills/page-qa-detect/scripts/detect.py http://localhost:8000/demo/northfield/
   ```

   Expect exit 0 and `Wrote <project>/runs/dry-run`. You should see 5 links, with `L4 couldnt_check (403)` and `L5 broken (404) register on phone`, then `A1 color-contrast` and `A2 image-alt`, three images I1–I3, and `text: 8 blocks`.

3. Prepare the report:

   ```
   python .claude/skills/page-qa-report/scripts/typos.py runs/dry-run --allowlist <source>/fixtures/northfield/allowlist.txt
   python .claude/skills/page-qa-report/scripts/images.py runs/dry-run
   ```

   Expect `2 word(s) for Claude to judge, 1 on the allow-list` (Admisions and FAFSA). If it says cspell is missing, step 3's `npm ci` didn't work. `images.py` should list I1, I2 and I3, all `with crop`.

4. Rank and render, using the canned judgments:

   ```
   cp .claude/skills/page-qa-report/tests/data/northfield-judgments.json runs/dry-run/judgments.json
   python .claude/skills/page-qa-report/scripts/score.py runs/dry-run
   python .claude/skills/page-qa-report/scripts/render.py runs/dry-run
   ```

   Expect the ranking to start `1. … Broken link: "Register" [developer]`, and `Wrote runs/dry-run/report.html`.

5. Stop the demo server, and delete `runs/dry-run`: it was a test.

6. Optional: run the report skill's unit tests in `<source>`. They need `<source>/fixtures/`, so they don't run from `<project>`:

   ```
   cd <source> && python -m unittest discover -s .claude/skills/page-qa-report/tests -t .claude/skills/page-qa-report
   ```

   Expect `OK`.

If every step matched, tell the person it's installed. Then they can ask, in Claude Code in `<project>`: "Run page-qa-detect on <url>, then page-qa-report on runs/dry-run".

## 5 · Tailor it

Every setting below lives in one of three files. Change only what the person asks for, then run step 4 again. If you changed the rules or the views, expect different numbers from the ones given there.

### The allow-list

These are words that are spelled right but that cspell doesn't know: names, brands, acronyms and course codes.

- It's a plain text file with one word per line. `#` starts a comment, and case doesn't matter.
- `typos.py` reads `./allowlist.txt` by default, from the folder you run it in. Pass `--allowlist <file>` to use another one. A missing file counts as empty.
- Make one per site, for example `allowlists/<site>.txt`, and tell the person which file to name when they ask for a report.
- An allow-listed word is never shown to Claude as a candidate, so don't put real misspellings in it to quiet them.

### The six axe rules

In `.claude/skills/page-qa-detect/scripts/detect.py`:

```python
RULES = ["image-alt", "color-contrast", "link-name", "button-name", "label", "html-has-lang"]
```

- Use axe-core rule ids (axe-core 4.14.1 is bundled), for example `heading-order` or `document-title`.
- A rule the report doesn't know still shows up, as "Accessibility check failed: <rule>". It has severity 3, and the developer is named as the one to fix it. To give it a plain explanation and a fixer, add `"axe:<rule>": {"owner": "developer" or "page_owner", "how": "<one plain sentence>"}` under `kinds` in `.claude/skills/page-qa-report/fix_owner.json`. To change how high it ranks, add `"axe:<rule>": <1-5>` to `SEVERITY` at the top of `.claude/skills/page-qa-report/scripts/score.py`.
- Removing `image-alt` still finds missing alt text: `images.py` decides it from the image list. Removing `color-contrast` means low-contrast text isn't checked at all.
- If you change the number of rules, change "the 6 v1 axe rules" in `page-qa-detect/SKILL.md` too.

### The desktop and phone sizes

In `detect.py`:

```python
DESKTOP = {"width": 1366, "height": 768}
PHONE_DEVICE = "iPhone 13"
```

- `DESKTOP` is any viewport size.
- `PHONE_DEVICE` must be a device name Playwright knows. That sets the screen size, the touch input and the user agent. To list the names: `python -c "from playwright.sync_api import sync_playwright as s; p = s().start(); print(sorted(p.devices)); p.stop()"`
- Keep the two views named `desktop` and `phone`, because the report's ranking and tags ("phone only") use those names. The report's header reads the sizes from `findings.json`, so it updates by itself.
- "Above the fold" uses each view's height. A bigger screen means more of the page counts as seen without scrolling.
- Update the sizes in the `page-qa-detect/SKILL.md` description too, so the skill describes itself correctly.

### Where runs are written

In `detect.py`:

```python
PROJECT_ROOT = Path(__file__).resolve().parents[4]
OUT_DIR = PROJECT_ROOT / "runs" / "dry-run"
```

- Each run is built first in a folder next to `OUT_DIR` (`dry-run.partial`). It replaces `OUT_DIR` only when the run succeeds, so a failed run leaves the last good one alone.
- Each successful run replaces `OUT_DIR`. To keep a run, copy it to another folder. `page-qa-report` takes any run folder, so point it at the copy.
- For a personal install in `~/.claude/skills/`, set `PROJECT_ROOT = Path.cwd()`. Runs then go under whatever folder the agent runs it from.
- If you move runs out of `runs/`, update the `.gitignore` line from step 2, and the "Output" section of `page-qa-detect/SKILL.md`.
