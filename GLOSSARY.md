# Page QA Agent

Checks one web page, as a computer and a phone see it, before it goes live, and says what to fix first. Detection reports facts; judgment decides what they mean.

## Checking a page

**Run**:
One check of one page at one moment, with everything it produced kept together.
_Avoid_: scan, audit, job

**View**:
The page as one kind of device sees it: **desktop** or **phone**. Every finding records which views it appears in.
_Avoid_: viewport, device, mode

**Finding**:
A fact detection observed on the page: a link and its result, an accessibility rule failure, an image, or a piece of text. A finding carries no opinion about how bad it is.
_Avoid_: issue, problem, error

**Region**:
The part of the page a finding sits in: header, nav, main, footer or other.
_Avoid_: section, area, zone

**Above the fold**:
Visible in a view without scrolling.

## Links

**Broken link**:
A link whose target does not exist (not found, gone, or the address does not resolve).

**Couldn't-check link**:
A link the target refused or did not answer in time, so it may work for a person. Never reported as broken.
_Avoid_: blocked link, failed link

**Mismatched link**:
A link that works, but whose words don't match where it goes, such as "Contact" with only the home page as its address. Listed to check by hand, never reported as a problem, because a finding doesn't say what a click does.
_Avoid_: wrong link, dead link

## Between the two skills

**Contract**:
The agreed shape of the findings file that detection writes and judgment reads. It changes only when both sides agree.
_Avoid_: schema, interface, format

**Detection**:
The half of the agent that observes the page and records findings, without judging them.

**Judgment**:
The half of the agent that decides what findings mean: real typo or name, useful alt or not, and what to fix first.
_Avoid_: analysis, scoring

## The report

**Fix owner**:
Who the report says should fix an item: the **page owner** (whoever edits the page's content) or a **developer** (whoever can change the site's theme or code).
_Avoid_: assignee, web team

## The demo

**Planted problem**:
A problem put into the demo page on purpose, so the agent's answer can be checked against a known truth.
_Avoid_: bug, seeded error

**Real page**:
A page not built for testing, with no planted problems, so nobody knows its truth in advance.
_Avoid_: live page, production page
