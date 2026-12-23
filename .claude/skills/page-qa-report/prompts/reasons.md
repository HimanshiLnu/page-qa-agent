# Write the "why fix this first" sentences

You get the items listed in `judgments.json → top5`, found in `ranked[]` by `id`. For each one, write **one sentence** saying why it matters, for someone who doesn't code. Think of a clinic owner or a college web editor.

Rules:
- Say what goes wrong for a visitor, not what rule failed. Write "People on phones who tap Register land on an error page", not "the link returns a 404".
- Use the facts in the item. A tag of `phone only` means only phone visitors hit it. `above_fold: true` means it's seen without scrolling. `region` tells you where it is on the page.
- Don't repeat the fix (the report shows it already) and don't mention scores, ranks or axe.
- Write no more than about 25 words. No exclamation marks and no "critical".
- Don't invent facts the item doesn't contain, such as visitor numbers or the law.

Write them into `judgments.json` under `reasons`, keyed by item id:

```json
{"reasons": {
  "link:L5": "Visitors on phones who tap Register, the page's main action, land on an error page instead of the sign-up form."
}}
```
