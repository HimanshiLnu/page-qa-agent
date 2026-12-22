"""page-qa-detect, dry-run slice (tickets 01 and 02).

Renders one page as desktop and phone, saves full-page screenshots, runs the
6 v1 axe rules on both views, checks the visible links (ticket 03), collects the
visible text blocks (ticket 06) and images with one crop each (ticket 07), and writes
findings.json in the agreed contract shape (research/2026-12-03-feedback-round-2.md
section 2).

Usage:  python .claude/skills/page-qa-detect/scripts/detect.py <url>
        (or python detect.py <url>, the shim at the project root)
Output: runs/dry-run/ (desktop.png, phone.png, img/<id>.png, findings.json), replaced each run.
"""

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urldefrag, urlsplit

from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[4]
OUT_DIR = PROJECT_ROOT / "runs" / "dry-run"
# Each run is built here first and only replaces OUT_DIR once it succeeds,
# so a failed run never wipes the last good one.
WORK_DIR = OUT_DIR.with_name("dry-run.partial")
RULES = ["image-alt", "color-contrast", "link-name", "button-name", "label", "html-has-lang"]
DESKTOP = {"width": 1366, "height": 768}
PHONE_DEVICE = "iPhone 13"

# PROVISIONAL (ticket 05): region is the nearest header/nav/main/footer, else
# "other"; above the fold means the element's top edge is above the view's height.
PLACE_JS = """(selector) => {
  const el = document.querySelector(selector);
  if (!el) return {region: "other", above_fold: false};
  const landmark = el.closest("header, nav, main, footer");
  const top = el.getBoundingClientRect().top + window.scrollY;
  return {region: landmark ? landmark.localName : "other", above_fold: top < window.innerHeight};
}"""


# Ticket 03: every <a href>, with what is needed to decide whether it is checked.
# Region and above the fold use the same PROVISIONAL rule as PLACE_JS (ticket 05).
LINKS_JS = """() => Array.from(document.querySelectorAll("a[href]")).map((a) => {
  const rect = a.getBoundingClientRect();
  const visible = rect.width > 0 && rect.height > 0 &&
    a.checkVisibility({visibilityProperty: true, opacityProperty: false});
  const img = a.querySelector("img[alt]");
  const text = a.innerText.trim() || (a.getAttribute("aria-label") || "").trim() ||
    (img ? img.getAttribute("alt").trim() : "");
  const landmark = a.closest("header, nav, main, footer");
  return {
    href: a.getAttribute("href"),
    url: a.href,
    text: text.replace(/\\s+/g, " "),
    visible: visible,
    region: landmark ? landmark.localName : "other",
    above_fold: rect.top + window.scrollY < window.innerHeight,
  };
})"""

# Shortest CSS selector that matches only this element: tag plus classes, then the
# same inside its landmark, then a :nth-child step under the parent's own selector.
SELECTOR_JS = """
function shortSelector(el) {
  if (el.id) return "#" + CSS.escape(el.id);
  const unique = (s) => { try { return document.querySelectorAll(s).length === 1; } catch (e) { return false; } };
  const tag = el.localName;
  const own = tag + Array.from(el.classList).map((c) => "." + CSS.escape(c)).join("");
  if (unique(own)) return own;
  const landmark = el.closest("header, nav, main, footer");
  if (landmark && landmark !== el && unique(landmark.localName + " " + own)) return landmark.localName + " " + own;
  const parent = el.parentElement;
  if (!parent || parent === document.documentElement) return own;
  const step = own + ":nth-child(" + (Array.from(parent.children).indexOf(el) + 1) + ")";
  const parentOwn = parent.localName + Array.from(parent.classList).map((c) => "." + CSS.escape(c)).join("");
  if (unique(parentOwn + " " + step)) return parentOwn + " " + step;
  return shortSelector(parent) + " > " + step;
}
function shown(el) {
  const rect = el.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0 &&
    el.checkVisibility({visibilityProperty: true, opacityProperty: false});
}
function regionOf(el) {
  const landmark = el.closest("header, nav, main, footer");
  return landmark ? landmark.localName : "other";
}
function clean(s) { return (s || "").replace(/\\s+/g, " ").trim(); }
// True when all of el's text (already cleaned, non-empty) comes from links inside it.
function onlyLinkText(el, text) {
  return clean(Array.from(el.querySelectorAll("a")).map((a) => a.innerText).join(" ")) === text;
}
"""

# PROVISIONAL (ticket 06): visible headings, paragraphs, list items, table cells and
# captions. A block whose text is all link text is skipped (it is already in links),
# and so is a block that holds another text block (its children are taken instead).
TEXT_TAGS = "h1, h2, h3, h4, h5, h6, p, li, td, th, dt, dd, figcaption, blockquote, caption"
TEXT_JS = "() => {" + SELECTOR_JS + """
  const tags = "%s";
  return Array.from(document.querySelectorAll(tags)).filter((el) => {
    if (!shown(el) || el.querySelector(tags)) return false;
    const text = clean(el.innerText);
    return !!text && !onlyLinkText(el, text);
  }).map((el) => ({text: clean(el.innerText), region: regionOf(el), selector: shortSelector(el)}));
}""" % TEXT_TAGS

# PROVISIONAL (ticket 07): every visible <img>. nearby_text is the first ancestor
# (up to 3 levels) with 1-200 characters of text, else the next heading or paragraph.
# The walk up stops early, going straight to the heading or paragraph, at a header,
# nav or menu (menu text says nothing about the image) or at an ancestor whose text is
# only link text (that text is already in links).
NAV_LIKE = ("header, nav, menu, [role=banner], [role=navigation], [role=menu], [role=menubar]")
IMAGES_JS = "() => {" + SELECTOR_JS + """
  const navLike = "%s";
  const nearby = (img) => {
    let el = img.parentElement;
    for (let i = 0; i < 3 && el && el !== document.body; i++, el = el.parentElement) {
      if (el.matches(navLike)) break;
      const t = clean(el.innerText);
      if (!t) continue;
      if (el.closest("a[href]") || onlyLinkText(el, t)) break;
      if (t.length <= 200) return t;
    }
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT);
    walker.currentNode = img;
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      if (n.matches("h1, h2, h3, h4, h5, h6, p") && shown(n) && clean(n.innerText))
        return clean(n.innerText).slice(0, 200);
    }
    return null;
  };
  return Array.from(document.querySelectorAll("img")).filter(shown).map((img) => {
    return {
      src: img.getAttribute("src"),
      alt: img.getAttribute("alt"),
      in_link: !!img.closest("a[href]"),
      nearby_text: nearby(img),
      region: regionOf(img),
      selector: shortSelector(img),
    };
  });
}""" % NAV_LIKE

LINK_TIMEOUT_MS = 10_000
BROKEN_CODES = {404, 410}
NO_DNS = ("ERR_NAME_NOT_RESOLVED", "ENOTFOUND", "EAI_AGAIN")


def collect_links(page):
    """Visible http(s) links on this view, skipping same-page # jumps (ticket 03)."""
    page_url = urldefrag(page.url).url
    found = []
    for link in page.evaluate(LINKS_JS):
        if not link["visible"] or urlsplit(link["url"]).scheme not in ("http", "https"):
            continue
        target, fragment = urldefrag(link["url"])
        if fragment and target == page_url:
            continue
        link["url"] = target
        found.append(link)
    return found


def check_link(request, url):
    """One GET, redirects followed. Broken only for 404, 410 or no DNS (ticket 03)."""
    try:
        response = request.get(url, timeout=LINK_TIMEOUT_MS, max_redirects=10)
    except PlaywrightError as e:
        status = "broken" if any(s in str(e) for s in NO_DNS) else "couldnt_check"
        return status, None
    code = response.status
    response.dispose()
    if 200 <= code < 300:
        return "ok", code
    return ("broken" if code in BROKEN_CODES else "couldnt_check"), code


def merge_links(per_view, request):
    """PROVISIONAL (ticket 04): one finding per address + link text, listing every view it is visible in."""
    merged = {}
    for view, found in per_view.items():
        for link in found:
            key = (link["url"], link["text"])
            if key not in merged:
                merged[key] = {
                    "id": f"L{len(merged) + 1}",
                    "href": link["href"],
                    "text": link["text"],
                    "url": link["url"],
                    "views": [],
                    "region": link["region"],
                    "above_fold": {},
                }
            if view not in merged[key]["views"]:
                merged[key]["views"].append(view)
                merged[key]["above_fold"][view] = link["above_fold"]

    results = {}
    links = []
    for item in merged.values():
        url = item.pop("url")
        if url not in results:
            results[url] = check_link(request, url)
        status, code = results[url]
        links.append({
            "id": item["id"], "href": item["href"], "text": item["text"],
            "status": status, "code": code, "views": item["views"],
            "region": item["region"], "above_fold": item["above_fold"],
        })
    return links


IMAGE_LOAD_JS = """(el) => el.complete ? true : new Promise((done) => {
  el.addEventListener("load", done, {once: true});
  el.addEventListener("error", done, {once: true});
  setTimeout(done, 5000);
})"""


def collect_images(page, view, images):
    """PROVISIONAL (ticket 07): one entry per src + alt across views. The crop comes from
    the first view the image is visible in (desktop, then phone), so phone-only images
    are cropped on phone. Scrolling it into view first lets lazy images load."""
    for found in page.evaluate(IMAGES_JS):
        key = (found["src"], found["alt"])
        if key in images:
            if view not in images[key]["views"]:
                images[key]["views"].append(view)
            continue
        image_id = f"I{len(images) + 1}"
        entry = {
            "id": image_id, "src": found["src"], "alt": found["alt"], "crop": None,
            "in_link": found["in_link"], "nearby_text": found["nearby_text"],
            "views": [view], "region": found["region"], "selector": found["selector"],
        }
        images[key] = entry
        crop = Path("img") / f"{image_id}.png"
        try:
            element = page.locator(found["selector"]).first
            element.scroll_into_view_if_needed(timeout=5000)
            element.evaluate(IMAGE_LOAD_JS)
            (WORK_DIR / "img").mkdir(exist_ok=True)
            element.screenshot(path=str(WORK_DIR / crop), timeout=10_000)
            entry["crop"] = crop.as_posix()
        except PlaywrightError as e:
            print(f"  could not crop {image_id} ({found['src']}): {str(e).strip().splitlines()[0]}",
                  file=sys.stderr)


def merge_text(per_view):
    """PROVISIONAL (ticket 06): one entry per selector + text, in page order, desktop first."""
    merged = {}
    for found in per_view.values():
        for item in found:
            key = (item["selector"], item["text"])
            if key not in merged:
                merged[key] = {"id": f"T{len(merged) + 1}", **item}
    return [{"id": t["id"], "text": t["text"], "region": t["region"], "selector": t["selector"]}
            for t in merged.values()]


def selector_of(node):
    """axe gives a list of selectors (one per frame); v1 checks the main frame only."""
    target = node["target"]
    return " ".join(t if isinstance(t, str) else " ".join(t) for t in target)


def check_view(context, url, view, axe, images):
    """Render one view, save its screenshot, add its images (with crops) to images,
    and return its links, text and axe findings."""
    page = context.new_page()
    page.goto(url, wait_until="load")
    page.screenshot(path=str(WORK_DIR / f"{view}.png"), full_page=True)
    links = collect_links(page)
    text = page.evaluate(TEXT_JS)

    response = axe.run(page, options={"runOnly": {"type": "rule", "values": RULES}}).response
    found = []
    for violation in response["violations"]:
        for node in violation["nodes"]:
            selector = selector_of(node)
            place = page.evaluate(PLACE_JS, selector)
            found.append({
                "rule": violation["id"],
                "impact": node.get("impact") or violation.get("impact"),
                "selector": selector,
                "html": node["html"],
                "region": place["region"],
                "above_fold": place["above_fold"],
            })
    # Last, because cropping scrolls the page and axe and the fold need it unscrolled.
    collect_images(page, view, images)
    page.close()
    return links, text, found


def merge(per_view):
    """PROVISIONAL (ticket 04): one finding per rule + selector, listing every view it was seen in."""
    merged = {}
    for view, found in per_view.items():
        for f in found:
            key = (f["rule"], f["selector"])
            if key not in merged:
                merged[key] = {
                    "id": f"A{len(merged) + 1}",
                    "rule": f["rule"],
                    "impact": f["impact"],
                    "selector": f["selector"],
                    "html": f["html"],
                    "views": [],
                    "region": f["region"],
                    "above_fold": {},
                }
            if view not in merged[key]["views"]:
                merged[key]["views"].append(view)
                merged[key]["above_fold"][view] = f["above_fold"]
    return list(merged.values())


def main():
    parser = argparse.ArgumentParser(description="Check one page on desktop and phone.")
    parser.add_argument("url", help="the page address, e.g. http://localhost:8000/demo/northfield/")
    url = parser.parse_args().url

    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR)
    WORK_DIR.mkdir(parents=True)

    checked_at = datetime.now().isoformat(timespec="seconds")
    axe = Axe()
    per_view = {}
    links_per_view = {}
    text_per_view = {}
    images = {}
    with sync_playwright() as p:
        phone = p.devices[PHONE_DEVICE]
        views = {
            "desktop": dict(DESKTOP),
            "phone": {"device": PHONE_DEVICE, **phone["viewport"]},
        }
        browser = p.chromium.launch()
        try:
            for view, options in (("desktop", {"viewport": DESKTOP}), ("phone", phone)):
                context = browser.new_context(**options)
                links_per_view[view], text_per_view[view], per_view[view] = check_view(
                    context, url, view, axe, images)
                context.close()
        except PlaywrightError as e:
            first_line = str(e).strip().splitlines()[0]
            print(f"Could not check {url}: {first_line}", file=sys.stderr)
            print(f"The last good run in {OUT_DIR} was left as it was.", file=sys.stderr)
            shutil.rmtree(WORK_DIR, ignore_errors=True)
            return 1
        finally:
            browser.close()

        request = p.request.new_context()
        try:
            links = merge_links(links_per_view, request)
        finally:
            request.dispose()

    findings = {
        "url": url,
        "checked_at": checked_at,
        "views": views,
        "links": links,
        "axe": merge(per_view),
        "images": list(images.values()),
        "text": merge_text(text_per_view),
    }
    (WORK_DIR / "findings.json").write_text(
        json.dumps(findings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    WORK_DIR.rename(OUT_DIR)

    print(f"Wrote {OUT_DIR}")
    for link in links:
        code = link["code"] if link["code"] is not None else "no reply"
        print(f"  {link['id']} {link['status']} ({code}) {link['href']} on {', '.join(link['views'])}")
    if not findings["axe"]:
        print("  axe: no problems found")
    for f in findings["axe"]:
        print(f"  {f['id']} {f['rule']} ({f['impact']}) {f['selector']} on {', '.join(f['views'])}")
    for img in findings["images"]:
        print(f"  {img['id']} {img['src']} alt={img['alt']!r} crop={img['crop']} on {', '.join(img['views'])}")
    print(f"  text: {len(findings['text'])} blocks")
    print("Note: region, above the fold, matching across views, which text is taken and image crops"
          " are temporary guesses (tickets 04-07).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
