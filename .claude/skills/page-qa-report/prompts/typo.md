# Judge spelling candidates

You get `typo_candidates.json`. Each candidate is a word the spell checker (cspell, US English) didn't know, with every sentence it appears in. Words already on the person's allow-list have been removed.

For each candidate, decide one verdict:

- **`typo`**: a misspelling of an ordinary word ("Admisions" → "Admissions", "teh" → "the"). Give the corrected word in `suggestion`. cspell's own guess is in `cspell_fix` and is often right, but check it against the sentence.
- **`name_or_brand`**: not a mistake. This covers:
  - names of people, places, organisations, schools, clinics and buildings (Northfield, Okonkwo, Marylebone)
  - brands, products and services (Squarespace, Zoom, Invisalign)
  - acronyms and initialisms (FAFSA, STEM, MRI, NHS)
  - course codes, room codes and IDs (BIO-101, Rm 2B)
  - field jargon that is spelled correctly (physiotherapy, orthotics, matriculation)
  - non-English words used on purpose
- **`unsure`**: it could be either. For example, a name that looks like a near-miss of a common word ("Jonson" next to "Johnson"), or a word whose meaning the sentence doesn't settle. Say why in `note`. An `unsure` goes to "check these yourself" and is never dismissed silently.

Rules:
- Judge from the sentence, not the word alone. A capitalised word in the middle of a sentence is a clue that it's a name, but not proof. "Admisions" in a heading is still a typo.
- When a real typo might be dismissed as a name, choose `unsure`. Hiding a real typo is the worst mistake this step can make. A false alarm costs the reader a few seconds.
- Don't flag grammar or style, and don't flag words cspell didn't list.

Write one entry per candidate into `judgments.json` under `typos`:

```json
{"typos": [
  {"word": "Admisions", "verdict": "typo", "suggestion": "Admissions", "note": "Misspelling of 'Admissions' in the page title."},
  {"word": "FAFSA", "verdict": "name_or_brand", "note": "US federal student aid form (acronym)."}
]}
```
