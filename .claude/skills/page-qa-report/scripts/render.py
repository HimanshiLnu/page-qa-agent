"""Write report.html: a plain page anyone can open.

Usage: python render.py <run folder or findings.json>

Reads findings.json and judgments.json (after score.py and Claude's reasons) and writes
report.html next to them. One file, inline CSS, no scripts.
"""
import argparse
import re
import string
import sys
from datetime import datetime
from html import escape
from html.parser import HTMLParser
from urllib.parse import quote, urldefrag, urljoin, urlparse

from common import load_json, run_dir
from images import looks_like_file_name

LONG_TEXT_WORDS = 8   # longer than this: match it by its first and last few words
EDGE_WORDS = 4
SHORT_TEXT_WORDS = 2  # this short or shorter: add the words around it, if we know them

# An image's title starts with what is wrong; the rest is a short name, never its address.
ALT_TITLES = {"alt_weak": "Alt text doesn't help", "alt_missing": "Image has no alt text",
              "alt_should_be_empty": "Decorative image has alt text"}
IMG_SRC = re.compile(r'src="([^"]+)"')
IMAGE_ID = re.compile(r"I(\d+)")

REGION_WORDS = {"header": "At the top of the page", "nav": "In the menu", "main": "In the main content",
                "footer": "At the bottom of the page", "other": "On the page"}

CSS = """
body{font-family:system-ui,-apple-system,"Segoe UI",Arial,sans-serif;color:#1d1d1f;background:#fafafa;
 max-width:860px;margin:0 auto;padding:24px 20px 48px;line-height:1.5;word-wrap:break-word;overflow-wrap:anywhere}
.open{margin:2px 0 6px;font-size:.88rem}.open a{color:#1e40af}
h1{font-size:1.6rem;margin:0 0 4px}h2{font-size:1.2rem;margin:36px 0 10px;padding-bottom:4px;border-bottom:2px solid #ddd}
.meta{color:#555;font-size:.92rem}.meta a{color:inherit}
ol.top{padding-left:0;list-style:none;counter-reset:n}
ol.top>li{counter-increment:n;background:#fff;border:1px solid #ddd;border-left:6px solid #b42318;border-radius:6px;
 padding:14px 16px 12px 56px;margin:0 0 12px;position:relative}
ol.top>li::before{content:counter(n);position:absolute;left:16px;top:12px;font-size:1.4rem;font-weight:700;color:#b42318}
.card{background:#fff;border:1px solid #ddd;border-radius:6px;padding:10px 14px;margin:0 0 8px}
.title{font-weight:650;font-size:1.05rem}.why{margin:6px 0}.fix{margin:6px 0;color:#333}
.show{margin:6px 0}.show a{color:#1e40af;font-weight:600}
.chips{margin-top:6px}.chip{display:inline-block;font-size:.8rem;padding:1px 8px;border-radius:10px;margin:2px 6px 2px 0;background:#eee;color:#333}
.chip.owner{background:#e6f4ea;color:#14532d}.chip.dev{background:#fff4e5;color:#7a4100}.chip.phone{background:#e8eefc;color:#1e3a8a}
code{background:#f1f1f1;padding:1px 4px;border-radius:3px;font-size:.88em;word-break:break-all}
ul.plain{padding-left:20px}ul.plain .chips{margin:4px 0 10px}
details{margin:4px 0 0 20px;color:#333}details summary{cursor:pointer;color:#1e40af;font-weight:600}
details p{margin:10px 0 4px}.muted{color:#666}.small{font-size:.88rem}
footer{margin-top:40px;color:#666;font-size:.88rem;border-top:1px solid #ddd;padding-top:12px}
"""


# --- "Show me on the page": a text fragment link (#:~:text=...) --------------------------

class _TextOnly(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def visible_text(html):
    """The words in an element's HTML. Empty when axe cut the HTML short ("…" or "...")."""
    p = _TextOnly()
    p.feed(html or "")
    text = " ".join(" ".join(p.parts).split())
    return "" if "…" in text or "..." in text else text


def _bare(word):
    return word.strip(string.punctuation + "“”‘’")


def _neighbours(target, contexts):
    """The words just before and after `target` in the first longer text that contains it."""
    t = target.split()
    for ctx in contexts:
        words = ctx.split()
        if len(words) <= len(t):
            continue
        for i in range(len(words) - len(t) + 1):
            window = words[i:i + len(t)]
            if [_bare(w).lower() for w in window] != [_bare(w).lower() for w in t]:
                continue
            prefix = _bare(words[i - 1]) if i > 0 and words[i - 1] == _bare(words[i - 1]) else ""
            last = window[-1]
            after = words[i + len(t)] if i + len(t) < len(words) else ""
            suffix = _bare(after) if after and last == _bare(last) else ""
            if prefix or suffix:
                return prefix, suffix
    return "", ""


def _enc(s):
    # A text fragment's own syntax uses "-", "," and "&", so they must be escaped too.
    return quote(s, safe="").replace("-", "%2D")


def fragment_link(url, target, contexts=()):
    """A link that opens `url`, scrolls to `target` and highlights it. None if there's no text."""
    words = (target or "").split()
    if not url or not words:
        return None
    if len(words) > LONG_TEXT_WORDS:
        text = _enc(" ".join(words[:EDGE_WORDS])) + "," + _enc(" ".join(words[-EDGE_WORDS:]))
    else:
        text = _enc(" ".join(words))
        if len(words) <= SHORT_TEXT_WORDS:
            prefix, suffix = _neighbours(" ".join(words), contexts)
            if prefix:
                text = _enc(prefix) + "-," + text
            if suffix:
                text = text + ",-" + _enc(suffix)
    return f"{urldefrag(url)[0]}#:~:text={text}"


def same_region_text(text, region, findings):
    """True when a text block with exactly these words sits in the image's own region."""
    words = " ".join((text or "").split())
    return bool(words) and any(
        " ".join((t.get("text") or "").split()) == words and (t.get("region") or "other") == (region or "other")
        for t in findings.get("text") or [])


def show_link(item, findings):
    """The "Show me on the page" address for one item, or None when it has no text to find.

    Words around a short text come only from text known to hold this very element (a typo's
    own sentence, or an axe element whose HTML contains this one): a guessed neighbour that is
    wrong would make the browser find nothing at all.
    """
    by_id = {}
    for key in ("links", "images", "text", "axe"):
        for f in findings.get(key) or []:
            by_id[f.get("id")] = f
    refs = [by_id[r] for r in item.get("refs") or [] if r in by_id]
    kind, around = item["kind"], []
    if kind == "link_broken":
        target = refs[0].get("text", "") if refs else ""
    elif kind == "typo":
        target = item.get("word", "")
        around = [r.get("text", "") for r in refs]
    elif kind.startswith("alt_"):  # an image has no text of its own: point at the words beside it
        img = next((r for r in refs if r.get("nearby_text")), {})
        target = img.get("nearby_text") or ""
        if not same_region_text(target, img.get("region"), findings):
            return None  # those words sit elsewhere on the page: a jump there would hide the image
    else:
        own = item.get("html") or ""
        target = visible_text(own)
        around = [visible_text(a.get("html")) for a in findings.get("axe") or []
                  if own and a.get("html") != own and own in (a.get("html") or "")]
    return fragment_link(findings.get("url"), target, around)


def _address(src, page_url):
    """The image's full web address, or None when there is none worth opening."""
    if not src:
        return None
    full = urljoin(page_url or "", src)
    return full if urlparse(full).scheme in ("http", "https", "file") else None


def image_ref(refs, findings):
    """(short name, full address) of the image these refs point at, or None if they point at none.

    The name is the alt text when that is a file name (what a screen reader says now, such as
    "image.png"), else "Image 4" from the image's id. The address is never used as the name:
    on sites like Wix it is hundreds of characters long.
    """
    imgs = {i.get("id"): i for i in findings.get("images") or []}
    axe = {a.get("id"): a for a in findings.get("axe") or []}
    for r in refs or []:
        if r in imgs:
            img = imgs[r]
            alt = img.get("alt")
            if looks_like_file_name(alt):
                name = alt.strip()
            else:
                m = IMAGE_ID.fullmatch(r)
                name = f"Image {m.group(1)}" if m else "An image"
            return name, _address(img.get("src"), findings.get("url"))
    for r in refs or []:  # an image only axe saw: no id of ours, so no number
        m = IMG_SRC.search((axe.get(r) or {}).get("html") or "")
        if m:
            return None, _address(m.group(1), findings.get("url"))
    return None


def item_title(item, image):
    if not item["kind"].startswith("alt_") or image is None:
        return item["title"]
    prefix = ALT_TITLES.get(item["kind"]) or item["title"].split(": ", 1)[0]
    return f"{prefix}: {image[0]}" if image[0] else prefix


def open_image_link(image):
    if not image or not image[1]:
        return ""
    return (f'<a href="{escape(image[1], quote=True)}" target="_blank" rel="noopener">'
            "Open the image</a>")


def chips(item):
    out = [f'<span class="chip {"owner" if item["owner"] == "page_owner" else "dev"}">{escape(item["owner_label"])}</span>']
    out.append(f'<span class="chip">{escape(REGION_WORDS.get(item["region"], "On the page"))}</span>')
    for tag in item.get("tags", []):
        cls = " phone" if "phone" in tag else ""
        out.append(f'<span class="chip{cls}">{escape(tag.capitalize())}</span>')
    if item.get("above_fold"):
        out.append('<span class="chip">Seen without scrolling</span>')
    if item["kind"].startswith("alt_") and not item.get("saw_image"):
        out.append('<span class="chip">Judged without seeing the image</span>')
    return '<div class="chips">' + "".join(out) + "</div>"


def item_html(item, reason, tag="li", show=None, image=None):
    cls = ' class="card"' if tag == "div" else ""
    parts = [f"<{tag}{cls}>",
             f'<div class="title">{escape(item_title(item, image))}</div>']
    if item["kind"].startswith("alt_") and open_image_link(image):
        parts.append(f'<p class="open">{open_image_link(image)}</p>')
    if reason:
        parts.append(f'<p class="why">{escape(reason)}</p>')
    parts.append(f'<p class="fix">{escape(item["fix"])}</p>')
    if show:
        near = " (the words beside the image)" if item["kind"].startswith("alt_") else ""
        parts.append(f'<p class="show"><a href="{escape(show, quote=True)}" target="_blank" rel="noopener">'
                     f"Show me on the page</a>{near}</p>")
    elif item["kind"].startswith("alt_"):
        where = REGION_WORDS.get(item["region"], "On the page")
        where = where[0].lower() + where[1:]
        parts.append(f'<p class="show muted">This image has no words of its own to jump to: '
                     f"look for it {escape(where)}.</p>")
    if item.get("html"):
        parts.append(f'<p class="small muted">Element: <code>{escape(item["html"])}</code></p>')
    if item.get("how") and item["owner"] == "developer":  # why it needs someone else
        parts.append(f'<p class="small muted">{escape(item["how"])}</p>')
    parts.append(chips(item))
    parts.append(f"</{tag}>")
    return "".join(parts)


def _n(count, one, many=None):
    return f"{count} {one if count == 1 else (many or one + 's')}"


def _join(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def summary_lines(j):
    """Three short lines: Spelling, Pictures, Links. The long lists go in Show details."""
    s = j.get("summary")
    if not s:  # judgments.json from an older score.py: fall back to the link count only
        return f'<ul class="plain"><li>{j.get("ok_links", 0)} link(s) worked.</li></ul>'
    sp, pics, ln = s["spelling"], s["pictures"], s["links"]
    lines = []

    if not sp["checked"]:
        spelling = "not checked this time (see below)."
    else:
        found = []
        if sp["typos"]:
            found.append(f"{_n(sp['typos'], 'typo')} listed above")
        if sp["unsure"]:
            found.append(f"{_n(sp['unsure'], 'word')} to check yourself")
        spelling = "checked, " + ("; ".join(found) if found else "no typos") + "."
        skipped = []
        if sp["names_and_brands"]:
            skipped.append(f"{_n(sp['names_and_brands'], 'name or brand', 'names and brands')} "
                           "the spell checker didn't know")
        if sp["allowlisted"]:
            skipped.append(f"{_n(sp['allowlisted'], 'word')} on your allow-list")
        if skipped:
            spelling += " Skipped " + " and ".join(skipped) + "."
    lines.append(("Spelling", spelling))

    if not pics["total"] and not pics.get("on_page"):
        pictures = "none on this page."
    elif not pics["checked"]:
        pictures = "not checked this time (see below)."
    elif pics["good"] == pics["total"]:
        pictures = f"{pics['total']} checked, all good."
    elif pics["good"] == 0:
        pictures = f"{pics['total']} checked, all listed above."
    else:
        pictures = f"{pics['total']} checked, {pics['good']} good; the rest are listed above."
    deco = pics.get("decorative") or []
    if pics["checked"] and deco:
        names = _join(deco)
        if len(deco) == 1:
            pictures += f" {names[0].upper() + names[1:]} is decorative, so its empty alt text is right."
        else:
            pictures += f" {names[0].upper() + names[1:]} are decorative, so their empty alt text is right."
    lines.append(("Pictures", pictures))

    if not ln["total"]:
        links = "none on this page."
    elif ln["ok"] == ln["total"]:
        links = f"{ln['total']} checked, all work."
    else:
        links = f"{ln['total']} checked, {ln['ok']} work"
        if ln["broken"]:
            links += f", {ln['broken']} broken (above)"
        if ln["couldnt_check"]:
            links += f", {ln['couldnt_check']} couldn't be checked (above)"
        links += "."
    if ln.get("mismatched"):
        links += f" Check {_n(ln['mismatched'], 'link')} above: the words may not match the address."
    lines.append(("Links", links))

    return '<ul class="plain">' + "".join(
        f"<li><strong>{label}:</strong> {escape(text)}</li>" for label, text in lines) + "</ul>"


def details_html(nap, findings=None):
    findings = findings or {}
    parts = []
    names = nap.get("names_and_brands") or []
    if names:
        parts.append("<p><strong>Words the spell checker didn't know, which aren't typos:</strong> "
                     + ", ".join(escape(n["word"]) for n in names) + ".</p>")
    if nap.get("allowlisted"):
        parts.append("<p><strong>Words on your allow-list:</strong> "
                     + ", ".join(escape(w) for w in nap["allowlisted"]) + ".</p>")
    good = nap.get("good_alt") or []
    if good:
        rows = []
        for g in good:
            alt = "empty (decorative)" if g.get("alt") == "" else f"“{escape(g.get('alt') or '')}”"
            image = image_ref([g.get("image_id")], findings) or (None, _address(g.get("src"), findings.get("url")))
            link = f" ({open_image_link(image)})" if open_image_link(image) else ""
            rows.append(f"<li>{escape(image[0] or 'An image')}{link}: {alt}</li>")
        parts.append("<p><strong>Pictures with good alt text:</strong></p><ul class=\"plain\">"
                     + "".join(rows) + "</ul>")
    return "".join(parts)


def render(findings, j):
    reasons = j.get("reasons") or {}
    by_id = {i["id"]: i for i in j.get("ranked", [])}
    top = [by_id[i] for i in j.get("top5", []) if i in by_id]
    rest = [i for i in j.get("ranked", []) if i["id"] not in set(j.get("top5", []))]
    nap = j.get("not_a_problem") or {}
    views = findings.get("views") or {}
    phone = views.get("phone", {})
    when = findings.get("checked_at", "")
    try:
        when = datetime.fromisoformat(when).strftime("%d %B %Y, %H:%M").lstrip("0")
    except ValueError:
        pass

    h = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
         '<meta name="viewport" content="width=device-width, initial-scale=1">',
         f"<title>Page check: {escape(findings.get('url', ''))}</title><style>{CSS}</style></head><body>",
         "<h1>What to fix on this page</h1>",
         f'<p class="meta">Page: <a href="{escape(findings.get("url", ""), quote=True)}">{escape(findings.get("url", ""))}</a><br>',
         f"Checked {escape(when)} on a computer screen "
         f"({views.get('desktop', {}).get('width', '?')}×{views.get('desktop', {}).get('height', '?')}) "
         f"and a phone ({escape(str(phone.get('device', 'phone')))}).</p>"]

    h.append("<h2>Fix these first</h2>")
    if top:
        h.append('<ol class="top">' + "".join(
            item_html(i, reasons.get(i["id"]), show=show_link(i, findings),
                      image=image_ref(i.get("refs"), findings)) for i in top) + "</ol>")
    else:
        h.append("<p>Nothing to fix. 🎉</p>")

    if rest:
        h.append(f"<h2>Everything else ({len(rest)})</h2>")
        h.append("".join(item_html(i, reasons.get(i["id"]), tag="div", show=show_link(i, findings),
                                   image=image_ref(i.get("refs"), findings))
                         for i in rest))

    if j.get("check_by_hand"):
        h.append("<h2>Check these yourself</h2><p class=\"muted\">We couldn't decide these. They may be fine.</p><ul class=\"plain\">")
        for c in j["check_by_hand"]:
            href = f' <code>{escape(c["href"])}</code>' if c.get("href") else ""
            image = image_ref(c.get("refs"), findings) if c.get("kind") == "image" else None
            if image:  # its stored title holds the full address: use the short name instead
                title = image[0] or "An image"
                href = f" ({open_image_link(image)})" if open_image_link(image) else ""
            else:
                title = c["title"]
            owner = ""
            if c.get("owner_label"):  # who fixes it, if the check shows it is wrong
                cls = "owner" if c.get("owner") == "page_owner" else "dev"
                owner = f'<div class="chips"><span class="chip {cls}">{escape(c["owner_label"])}</span></div>'
            h.append(f"<li><strong>{escape(title)}</strong>{href}: {escape(c['note'])}{owner}</li>")
        h.append("</ul>")

    h.append("<h2>Not a problem</h2>")
    h.append(summary_lines(j))
    details = details_html(nap, findings)
    if details:
        h.append(f"<details><summary>Show details</summary>{details}</details>")

    if j.get("not_checked"):
        h.append("<h2>Not checked this time</h2><ul class=\"plain\">")
        h.extend(f"<li>{escape(n)}</li>" for n in j["not_checked"])
        h.append("</ul>")

    h.append("<footer>Wrong about a word? Add it to your <code>allowlist.txt</code>, one word per line, "
             "and run the report again. The spell checker can't catch real words used by mistake, "
             "such as “form” for “from”.<br>Made by Page QA Agent.</footer></body></html>")
    return "\n".join(h)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run")
    args = ap.parse_args(argv)
    folder = run_dir(args.run)
    j = load_json(folder / "judgments.json")
    if not j or "ranked" not in j:
        raise SystemExit("judgments.json has no ranking yet: run score.py first.")
    out = folder / "report.html"
    out.write_text(render(load_json(folder / "findings.json"), j), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    sys.exit(main())
