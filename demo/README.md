# Demo pages

`northfield/` is a fictional college page with problems planted on purpose, so Page QA Agent has known answers to find. Don't fix them.

**Run it** from the project folder: `python demo/serve.py`, then open http://localhost:8000/demo/northfield/. Port 8001 stands in for a partner site that blocks automated requests: it answers everything with 403.

| Planted problem | Where | What the agent should say |
|---|---|---|
| The phone menu's **Register** link goes to a page that doesn't exist (404). The desktop Register button works. | `nav.phone-menu`, shown only at 768 px wide or less | Broken, phone only, main action of the page: fix first |
| The headline says **"Admisions"** | `h1` | Real typo |
| **Northfield**, **STEM**, **FAFSA** | intro and aid paragraphs | Not typos: names and acronyms |
| The **hero image has no alt** attribute | `.hero img` | Missing alt (axe `image-alt`) |
| The **logo's alt is a file name** (`logo_final_v2.png`), and it is the home link's only text | `header a img` | Alt present but useless |
| A **decorative divider has long alt** text | `img.divider` | Should be empty (`alt=""`) |
| **Grey footer text** on white, about 2.3:1 | `footer p.fine` | Low contrast (axe `color-contrast`); needs a developer or whoever updates the site |
| The **partner link** returns 403 | footer, `http://localhost:8001/` | Couldn't check: blocked, not broken |

The hand-written `findings.json` for this page is `fixtures/northfield/findings.json`. Checked on 2026-12-07 with Playwright (desktop 1366×768 and "iPhone 13") and axe-core: the only axe failures among the six v1 rules are `color-contrast` and `image-alt`, and the page doesn't scroll sideways on either view.
