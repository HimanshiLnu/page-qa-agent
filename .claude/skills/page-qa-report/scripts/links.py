"""Mismatched links: links that work, but whose words don't match where they go.

Used by score.py. Reads only the links already in findings.json (text, href, status).

A link finding does not say where on the page the link sits, or what a click does. So:

- A link whose words name something ("Contact", "Request Appointment") but whose address is
  only the site's home page is listed to check by hand, never as a problem. Site builders
  such as Wix give these links the home page as their address and scroll to the right part
  with a script, so the link may well work for a person who clicks it.
- Whether a "Read More" link goes to the page for the heading it sits under is not decided
  here. The order of the links is not evidence: on one clinic's page the "Read More"
  links for two cards sit under the right headings on screen, but come in the opposite
  order in the page's code.
"""
import re
from urllib.parse import urljoin, urlsplit

from images import looks_like_file_name

# --- The words. Change them here, nowhere else. ---------------------------------------
# A link with one of these words may go to the home page: that is what it says.
HOME_WORDS = {"home", "homepage", "logo", "top"}  # "top" as in "Back to top"
# Words that say nothing about where a link goes. Compared in lower case, without punctuation.
GENERIC_WORDS = {
    "read more", "learn more", "more", "more info", "more information", "more details",
    "details", "view details", "see more", "view more", "find out more", "discover more",
    "continue", "continue reading", "click here", "here",
}
BRAND_PREFIX = 6  # a link is the site's own name when both start with the same letters, up to this many
# ----------------------------------------------------------------------------------------

HOME_PATH = re.compile(r"/?(index\.\w+)?")
NOT_WORD = re.compile(r"[\W_]+")


def _words(text):
    return NOT_WORD.sub(" ", (text or "").lower()).strip()


def _site(url):
    """The site an address belongs to: its host and port, without "www."."""
    return urlsplit(url).netloc.lower().removeprefix("www.")


def goes_only_home(href, page_url):
    """True when the address is the home page of the page's own site, and nothing more."""
    if href is None:
        return False
    target = urlsplit(urljoin(page_url or "", href))  # an empty href is the page itself
    if target.scheme not in ("http", "https") or target.query or target.fragment:
        return False  # "/#contact" or "/?page=2" says which part or which page
    return _site(target.geturl()) == _site(page_url or "") and bool(HOME_PATH.fullmatch(target.path))


def is_home_page(page_url):
    page = urlsplit(page_url or "")
    return bool(HOME_PATH.fullmatch(page.path)) and not page.query


def says_home(text, page_url):
    """True when a link's words fit the home page: "Home", a logo, or the site's own name."""
    words = _words(text)
    if not words or looks_like_file_name(text) or HOME_WORDS & set(words.split()):
        return True  # no words promise nothing; a file name is an image's alt, such as a logo
    name = _site(page_url).split(":")[0].split(".")[0]  # "example" from "www.example.com"
    return len(name) >= 3 and words.replace(" ", "").startswith(name[:BRAND_PREFIX])


def home_only(findings):
    """The working links whose words name something else, but whose address is only the home page."""
    url = findings.get("url") or ""
    return [link for link in findings.get("links") or []
            if link.get("status") == "ok" and goes_only_home(link.get("href"), url)
            and not says_home(link.get("text"), url)]


def generic_groups(findings):
    """{"Read More": 9}: words that say nothing, used by links to two or more different pages."""
    groups = {}
    for link in findings.get("links") or []:
        if link.get("status") == "ok" and _words(link.get("text")) in GENERIC_WORDS:
            text, pages = groups.setdefault(_words(link["text"]), (link["text"], set()))
            pages.add(urljoin(findings.get("url") or "", link.get("href") or ""))
    return {text: len(pages) for text, pages in groups.values() if len(pages) > 1}
