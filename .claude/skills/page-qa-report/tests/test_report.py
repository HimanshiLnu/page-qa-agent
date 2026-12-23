"""Tests for page-qa-report on the Northfield fixtures. Standard library only; no cspell, no Claude."""
import copy
import json
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ROOT = SKILL.parent.parent.parent
sys.path.insert(0, str(SKILL / "scripts"))

import images  # noqa: E402
import links  # noqa: E402
import render  # noqa: E402
import score  # noqa: E402
import typos  # noqa: E402
from common import load_allowlist  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
SAMPLE = ROOT / "fixtures" / "northfield" / "findings.json"
DETECTED = ROOT / "fixtures" / "northfield" / "detect-output" / "findings.json"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def owners():
    return score.Owners(load(SKILL / "fix_owner.json"))


def typo_cands(findings):
    texts = [t for t in findings["text"] if t["text"].strip()]
    cspell = (DATA / "northfield-cspell.txt").read_text(encoding="utf-8").splitlines()
    return typos.build_candidates(texts, cspell, load_allowlist(ROOT / "fixtures" / "northfield" / "allowlist.txt"))


def run_sample():
    f = load(SAMPLE)
    alt = {"skipped": None, "images": images.prepare(f, SAMPLE.parent)}
    return f, score.score_run(f, typo_cands(f), alt, load(DATA / "northfield-judgments.json"), owners())


class Typos(unittest.TestCase):
    def test_allowlist_and_grouping(self):
        c = typo_cands(load(SAMPLE))
        self.assertEqual([x["word"] for x in c["candidates"]], ["Admisions", "FAFSA"])
        self.assertEqual(c["candidates"][0]["occurrences"][0]["text_id"], "T1")
        self.assertEqual(c["candidates"][0]["cspell_fix"], "Admissions")
        self.assertEqual(c["allowlisted"], [{"word": "Northfield", "text_ids": ["T2", "T5"]}])

    def test_allowlist_file_comments_and_missing(self):
        self.assertEqual(load_allowlist(ROOT / "fixtures" / "northfield" / "allowlist.txt"), {"northfield"})
        self.assertEqual(load_allowlist(ROOT / "no-such-allowlist.txt"), set())


class Images(unittest.TestCase):
    def test_missing_decided_and_file_name_hint(self):
        imgs = {i["image_id"]: i for i in images.prepare(load(SAMPLE), SAMPLE.parent)}
        self.assertEqual(imgs["I2"]["decided"], "missing")
        self.assertIsNotNone(imgs["I1"]["hint"])
        self.assertIsNone(imgs["I3"]["hint"])
        self.assertIsNone(imgs["I1"]["crop_path"])  # crops don't exist in the fixture


class Score(unittest.TestCase):
    def test_demo_order(self):
        _, r = run_sample()
        self.assertEqual(r["top5"], ["link:L1", "alt:I2", "alt:I1", "typo:Admisions", "axe:A2"])
        self.assertEqual(r["ranked"][-1]["id"], "alt:I3")

    def test_owners(self):
        _, r = run_sample()
        own = {i["id"]: i["owner"] for i in r["ranked"]}
        self.assertEqual(own["link:L1"], "developer")       # phone menu
        self.assertEqual(own["axe:A2"], "developer")        # contrast
        for k in ("alt:I1", "alt:I2", "alt:I3", "typo:Admisions"):
            self.assertEqual(own[k], "page_owner")

    def test_axe_image_alt_merged_with_missing_image(self):
        _, r = run_sample()
        ids = [i["id"] for i in r["ranked"]]
        self.assertNotIn("axe:A1", ids)
        hero = next(i for i in r["ranked"] if i["id"] == "alt:I2")
        self.assertEqual(hero["refs"], ["I2", "A1"])
        self.assertTrue(hero["above_fold"])

    def test_couldnt_check_never_ranked(self):
        _, r = run_sample()
        self.assertFalse(any(i["id"] == "link:L5" for i in r["ranked"]))
        self.assertEqual(r["check_by_hand"][0]["refs"], ["L5"])
        self.assertEqual(r["ok_links"], 3)

    def test_not_a_problem(self):
        _, r = run_sample()
        self.assertEqual([n["word"] for n in r["not_a_problem"]["names_and_brands"]], ["FAFSA"])
        self.assertEqual(r["not_a_problem"]["allowlisted"], ["Northfield"])

    def test_phone_only_tag(self):
        _, r = run_sample()
        self.assertEqual(r["ranked"][0]["tags"], ["phone only"])

    def test_unjudged_and_unsure_go_to_check_by_hand(self):
        f = load(SAMPLE)
        j = copy.deepcopy(load(DATA / "northfield-judgments.json"))
        j["typos"] = [{"word": "Admisions", "verdict": "unsure"}]
        j["alt"] = []
        r = score.score_run(f, typo_cands(f), {"skipped": None, "images": images.prepare(f, SAMPLE.parent)}, j, owners())
        titles = " ".join(c["title"] for c in r["check_by_hand"])
        self.assertIn("Admisions", titles)
        self.assertIn("FAFSA", titles)
        self.assertIn("logo_final_v2.png", titles)
        self.assertIn("alt:I2", [i["id"] for i in r["ranked"]])  # null alt needs no verdict

    def test_detector_output_with_no_text_or_images(self):
        f = load(DETECTED)
        tc = {"skipped": "no text", "candidates": [], "allowlisted": []}
        ac = {"skipped": "no images", "images": []}
        r = score.score_run(f, tc, ac, {}, owners())
        self.assertEqual(r["top5"][:2], ["link:L5", "axe:A2"])  # broken Register, then hero via axe
        hero = next(i for i in r["ranked"] if i["id"] == "axe:A2")
        self.assertEqual(hero["kind"], "alt_missing")
        self.assertEqual(hero["owner"], "page_owner")
        self.assertEqual(r["not_checked"], ["no images", "no text"])


CLINIC = "https://www.example-clinic.com/"
NO_TEXT = {"skipped": None, "candidates": [], "allowlisted": []}
NO_IMAGES = {"skipped": None, "images": []}


def a_link(n, text, href, region="main", views=("desktop", "phone"), fold=False, status="ok"):
    return {"id": f"L{n}", "href": href, "text": text, "status": status, "code": 200 if status == "ok" else 403,
            "views": list(views), "region": region, "above_fold": {v: fold for v in views}}


def a_page(page_links, url=CLINIC, headings=()):
    text = [{"id": f"T{n}", "text": h, "region": "main", "selector": f"h2:nth-child({n})"}
            for n, h in enumerate(headings, 1)]
    return {"url": url, "checked_at": "", "views": {}, "links": page_links, "axe": [], "images": [], "text": text}


def score_page(f):
    return score.score_run(f, NO_TEXT, NO_IMAGES, {}, owners())


class MismatchedLinks(unittest.TestCase):
    """Links that work, but whose words don't match where they go (links.py)."""

    def test_words_name_something_but_the_address_is_only_the_home_page(self):
        r = score_page(a_page([
            a_link(1, "Contact", "https://www.example-clinic.com", region="nav", views=("desktop",), fold=True),
            a_link(2, "FAQ", "https://www.example-clinic.com/faq", region="nav", views=("desktop",), fold=True),
            a_link(3, "Request Appointment", "https://www.example-clinic.com", fold=True)]))
        hand = r["check_by_hand"]
        self.assertEqual([c["refs"] for c in hand], [["L3"], ["L1"]])  # the most visible one first
        for c in hand:
            self.assertEqual(c["kind"], "link_mismatch")
            self.assertEqual(c["owner"], "developer")
            self.assertEqual(c["owner_label"], "Needs a developer or whoever updates your site")
            self.assertIn("Its address is only the home page, the page it is already on.", c["note"])
            self.assertIn("Click it once", c["note"])  # we can't see what a click does
        self.assertEqual(hand[0]["title"], 'Link: "Request Appointment"')
        self.assertEqual(r["ranked"], [])  # the links work, so they are never ranked as problems
        self.assertEqual(r["ok_links"], 3)
        self.assertEqual(r["summary"]["links"]["mismatched"], 2)

    def test_every_way_to_write_the_home_page(self):
        for href in ("https://www.example-clinic.com", "https://www.example-clinic.com/", "/", "./",
                     "http://EXAMPLE-CLINIC.com", "/index.html", "index.html", ""):  # "": a link left empty
            self.assertTrue(links.goes_only_home(href, CLINIC), repr(href))
        self.assertTrue(links.goes_only_home("/", CLINIC + "services/cupping"))
        for href in ("/faq", "/#contact", "/?page=2", "https://booking.example.com/", "https://other.com",
                     "mailto:hello@example-clinic.com", "tel:5550100", None):
            self.assertFalse(links.goes_only_home(href, CLINIC), repr(href))

    def test_words_that_do_fit_the_home_page(self):
        for text in ("Home", "Back to home", "Back to top", "", None, "logo_final_v2.png", "PNG 1.png",
                     "Clinic logo", "Example Clinic", "example-clinic.com"):
            self.assertTrue(links.says_home(text, CLINIC), text)
        for text in ("Contact", "Request Appointment", "About Us", "Services", "Read More", "Homework help"):
            self.assertFalse(links.says_home(text, CLINIC), text)
        r = score_page(a_page([a_link(1, "Home", "/", region="nav"), a_link(2, "PNG 1.png", CLINIC, region="header"),
                               a_link(3, "Example Clinic", "/", region="footer")]))
        self.assertEqual(r["check_by_hand"], [])
        self.assertEqual(r["summary"]["links"]["mismatched"], 0)

    def test_from_another_page_of_the_site(self):
        r = score_page(a_page([a_link(1, "Contact", "/"), a_link(2, "Book now", "/#booking"),
                               a_link(3, "FAQ", "/faq")], url=CLINIC + "faq"))
        self.assertEqual([c["refs"] for c in r["check_by_hand"]], [["L1"]])
        self.assertIn("Its address is only the home page. Click it once: if it takes you to the right part "
                      "of the home page", r["check_by_hand"][0]["note"])

    def test_a_link_that_does_not_work_is_not_listed_twice(self):
        r = score_page(a_page([a_link(1, "Contact", "/", status="couldnt_check"),
                               a_link(2, "Book", "/", status="broken")]))
        self.assertEqual([c["kind"] for c in r["check_by_hand"]], ["link"])
        self.assertEqual([i["id"] for i in r["ranked"]], ["link:L2"])
        self.assertEqual(r["summary"]["links"]["mismatched"], 0)

    def test_read_more_under_the_wrong_heading_is_not_guessed_from_link_order(self):
        # A clinic's page, 2026-12-15: on screen each "Read More" sits under its own heading,
        # but in the page's code the two after "Manual Therapy" come in the opposite order to
        # their headings. A link finding has no place on the page, so nothing may be flagged.
        f = a_page([a_link(1, "Read More", CLINIC + "manual-therapy"),
                    a_link(2, "Read More", CLINIC + "exercise-prescription"),
                    a_link(3, "Read More", CLINIC + "iastm")],
                   headings=("Manual Therapy", "IASTM", "Exercise Prescription"))
        r = score_page(f)
        self.assertEqual(r["ranked"], [])
        self.assertEqual(r["check_by_hand"], [])
        self.assertEqual(r["not_checked"], [
            'Whether each of the 3 "Read More" links goes to the page for the heading it sits under. '
            "The check can't see where on the page a link sits, so click each one once."])

    def test_one_read_more_link_needs_no_note(self):
        self.assertEqual(links.generic_groups(a_page([a_link(1, "Learn more »", "/about"),
                                                      a_link(2, "Our prices", "/prices")])), {})
        self.assertEqual(links.generic_groups(a_page([a_link(1, "Learn more »", "/about"),
                                                      a_link(2, "LEARN MORE", "/prices")])), {"Learn more »": 2})

    def test_northfield_has_no_mismatched_links(self):
        # Its logo links to the page itself, and its words are the image's file name.
        _, r = run_sample()
        detected = score.score_run(load(DETECTED), NO_TEXT, NO_IMAGES, {}, owners())
        for result in (r, detected):
            self.assertEqual(result["summary"]["links"]["mismatched"], 0)
            self.assertEqual([c["kind"] for c in result["check_by_hand"] if c["kind"].startswith("link")], ["link"])
            self.assertFalse(any("heading it sits under" in n for n in result["not_checked"]))

    def test_report_shows_the_label_and_the_count(self):
        f = a_page([a_link(1, "Request <b>Appointment</b>", CLINIC, fold=True),
                    a_link(2, "Our partner", "https://partner.example.org/", status="couldnt_check"),
                    a_link(3, "Read More", "/cupping"), a_link(4, "Read More", "/iastm")])
        html = render.render(f, score_page(f))
        hand = html[html.index("Check these yourself"):html.index("Not a problem")]
        self.assertIn("<strong>Link: &quot;Request &lt;b&gt;Appointment&lt;/b&gt;&quot;</strong>", hand)
        self.assertNotIn("<b>Appointment", html)
        # Only the mismatched link says who fixes it: the link we couldn't check may be fine as it is.
        self.assertEqual(hand.count('<span class="chip dev">Needs a developer or whoever updates your site</span>'), 1)
        self.assertLess(hand.index("Our partner"), hand.index('class="chip dev"'))
        self.assertIn("<strong>Links:</strong> 4 checked, 3 work, 1 couldn&#x27;t be checked (above). "
                      "Check 1 link above: the words may not match the address.", html)
        self.assertIn("Whether each of the 2 &quot;Read More&quot; links goes to the page for the heading", html)


class Render(unittest.TestCase):
    def test_sections_and_escaping(self):
        f, r = run_sample()
        f = copy.deepcopy(f)
        r["reasons"] = {"link:L1": "Phone visitors <script>alert(1)</script> hit an error."}
        html = render.render(f, r)
        for s in ("Fix these first", "Everything else", "Check these yourself", "Not a problem",
                  "Needs a developer or whoever updates your site", "You can fix this", "Phone only"):
            self.assertIn(s, html)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertLess(html.index("Broken link"), html.index("Image has no alt text"))

    def test_show_me_links(self):
        f, r = run_sample()
        links = {i["id"]: render.show_link(i, f) for i in r["ranked"]}
        base = f["url"].split("#")[0] + "#:~:text="
        self.assertEqual(links["link:L1"], base + "Register")
        self.assertEqual(links["typo:Admisions"], base + "Spring-,Admisions,-Open")
        self.assertEqual(links["alt:I2"], base + "Spring%20Admisions%20Open%20House")
        self.assertIsNone(links["axe:A2"])  # axe cut the HTML short ("…"): no text to find
        # The logo (header) has the main heading as nearby text: a jump there would hide it.
        self.assertIsNone(links["alt:I1"])
        html = render.render(f, r)
        self.assertIn("Show me on the page", html)
        self.assertIn('target="_blank"', html)
        self.assertIn("no words of its own to jump to: look for it at the top of the page.", html)

    def test_show_me_image_needs_nearby_text_in_its_own_region(self):
        f = {"url": "http://x/", "text": [{"id": "T1", "text": "Our team", "region": "main"}],
             "images": [{"id": "I1", "nearby_text": "Our team", "region": "main"},
                        {"id": "I2", "nearby_text": "Our team", "region": "footer"},
                        {"id": "I3", "nearby_text": "Not a text block", "region": "main"}]}
        item = lambda ref: {"kind": "alt_weak", "refs": [ref]}  # noqa: E731
        self.assertEqual(render.show_link(item("I1"), f), "http://x/#:~:text=Our%20team")
        self.assertIsNone(render.show_link(item("I2"), f))
        self.assertIsNone(render.show_link(item("I3"), f))

    def test_show_me_short_text_gets_its_neighbours(self):
        f = {"url": "http://localhost:8002/index.html#top", "axe": [
            {"id": "A1", "html": "<h4>Common <em>neck</em> conditions</h4>"},
            {"id": "A2", "html": "<em>neck</em>"}]}
        outer = {"kind": "axe:color-contrast", "refs": ["A1"], "html": f["axe"][0]["html"]}
        inner = {"kind": "axe:color-contrast", "refs": ["A2"], "html": f["axe"][1]["html"]}
        base = "http://localhost:8002/index.html#:~:text="
        self.assertEqual(render.show_link(outer, f), base + "Common%20neck%20conditions")
        self.assertEqual(render.show_link(inner, f), base + "Common-,neck,-conditions")

    def test_show_me_escapes_fragment_syntax_and_long_text(self):
        self.assertEqual(render.fragment_link("http://x/", "Rock-climbing & more"),
                         "http://x/#:~:text=Rock%2Dclimbing%20%26%20more")
        long = "one two three four five six seven eight nine ten"
        self.assertEqual(render.fragment_link("http://x/", long),
                         "http://x/#:~:text=one%20two%20three%20four,seven%20eight%20nine%20ten")
        self.assertIsNone(render.fragment_link("http://x/", "   "))

    def test_not_a_problem_is_three_short_lines(self):
        f, r = run_sample()
        html = render.render(f, r)
        section = html[html.index("Not a problem"):]
        self.assertIn("<strong>Spelling:</strong> checked, 1 typo listed above.", section)
        self.assertIn("<strong>Pictures:</strong>", section)
        self.assertIn("<strong>Links:</strong>", section)
        self.assertIn("<details><summary>Show details</summary>", section)
        self.assertNotIn("<details open", section)

    def test_all_good_pictures_and_decorative_logo(self):
        s = {"spelling": {"checked": True, "typos": 0, "unsure": 0, "names_and_brands": 8, "allowlisted": 0},
             "pictures": {"checked": True, "total": 10, "good": 10, "on_page": 10, "decorative": ["the logo"]},
             "links": {"total": 24, "ok": 24, "broken": 0, "couldnt_check": 0}}
        html = render.summary_lines({"summary": s})
        self.assertIn("checked, no typos. Skipped 8 names and brands the spell checker didn&#x27;t know.", html)
        self.assertIn("10 checked, all good. The logo is decorative, so its empty alt text is right.", html)
        self.assertIn("24 checked, all work.", html)

    def test_image_titles_are_short_with_an_open_link(self):
        wix = ("https://static.wixstatic.com/media/a6636d_ed26d81be1ed4e87a3c8ea822c1d45b5~mv2.png/v1/fill/"
               "w_241,h_184,al_c,lg_1,q_85,enc_avif,quality_auto/a6636d_ed26d81be1ed4e87a3c8ea822c1d45b5~mv2.png")
        f = {"url": "https://example.com/", "views": {}, "links": [], "axe": [], "text": [],
             "images": [
                 {"id": "I4", "src": wix, "alt": "image.png", "region": "main", "views": ["desktop"]},
                 {"id": "I7", "src": wix + "?b", "alt": None, "region": "main", "views": ["desktop"]},
                 {"id": "I9", "src": wix + "?c", "alt": "A wavy blue line", "region": "main", "views": ["desktop"]},
                 {"id": "I12", "src": "pics/team.jpg", "alt": "photo", "region": "main", "views": ["desktop"]},
                 {"id": "I15", "src": wix + "?d", "alt": "Therapist at her desk", "region": "main",
                  "views": ["phone"]}]}
        j = {"alt": [{"image_id": "I4", "verdict": "weak", "suggested_alt": "Cupping on a patient's back"},
                     {"image_id": "I7", "verdict": "missing"},
                     {"image_id": "I15", "verdict": "good"},
                     {"image_id": "I9", "verdict": "should_be_empty", "suggested_alt": ""}]}  # I12 unjudged
        alt = {"skipped": None, "images": images.prepare(f, SAMPLE.parent)}
        r = score.score_run(f, {"skipped": None, "candidates": [], "allowlisted": []}, alt, j, owners())
        html = render.render(f, r)
        titles = [t.split("</div>")[0] for t in html.split('<div class="title">')[1:]]
        self.assertIn("Alt text doesn&#x27;t help: image.png", titles)        # the file name it says now
        self.assertIn("Image has no alt text: Image 7", titles)               # no alt: its number
        self.assertIn("Decorative image has alt text: Image 9", titles)       # alt is not a file name
        self.assertFalse(any("wixstatic" in t for t in titles))
        self.assertIn("<strong>Image 12</strong> (<a href=\"https://example.com/pics/team.jpg\"", html)  # check by hand
        for src in (wix, wix + "?b", wix + "?c"):
            self.assertIn(f'<p class="open"><a href="{src}" target="_blank" rel="noopener">Open the image</a></p>',
                          html)
        # Pictures with good alt text: the same short name and link, never the address as text.
        self.assertIn(f'<li>Image 15 (<a href="{wix}?d" target="_blank" rel="noopener">Open the image</a>): '
                      "“Therapist at her desk”</li>", html)
        self.assertNotIn("<code>https://static.wixstatic.com", html)
        self.assertIn("overflow-wrap:anywhere", html)                         # long words wrap

    def test_not_checked_section(self):
        f = load(DETECTED)
        r = score.score_run(f, {"skipped": "Spelling was not checked."}, {"skipped": "Alt not judged."}, {}, owners())
        html = render.render(f, r)
        self.assertIn("Not checked this time", html)
        self.assertIn("Spelling was not checked.", html)


if __name__ == "__main__":
    unittest.main()
