# Judge each image's alt text

You get `alt_candidates.json`. Each image has `src`, `alt`, `in_link` (whether the image sits inside a link), `nearby_text`, `region` and `crop_path`.

- Entries with `"decided": "missing"` have no alt attribute at all. Keep `missing`, and only write a `suggested_alt`.
- If `crop_path` is set, **open the image with Read and look at it** before judging, and set `"saw_image": true`. If it's null, judge from the file name, alt and nearby text, and set `"saw_image": false`.
- A `hint` says the alt looks like a file name. Weigh it, but it doesn't settle the verdict.

Verdicts:

- **`good`**: the alt says what a reader needs from the image here. For an image inside a link, it says where the link goes ("Northfield College home"), not what the picture looks like.
- **`weak`**: alt is present but doesn't help. For example, a file name (`logo_final_v2.png`), "image", "photo", the same text as the caption next to it, or a description that misses the point (on a linked logo, "green shield" instead of the site name).
- **`should_be_empty`**: the image is decoration and adds no information (dividers, background shapes, flourishes, spacer images), but it has alt text. It should be `alt=""` so screen readers skip it. Long descriptive alt on a divider is the classic case.
- **`missing`**: there is no alt attribute (already decided for you).

Rules:
- Good alt is short, usually under about 125 characters, and doesn't start with "image of" or "picture of".
- An image that is a link's only content must never be `should_be_empty`, because the link would then have no name.
- `alt=""` on an image that does carry information (a chart, a photo that matters to the text, a logo that is the home link) is `weak`.
- Write `suggested_alt` in plain words the page owner can paste in. Use `""` for `should_be_empty`, and `null` for `good`.

Write one entry per image into `judgments.json` under `alt`:

```json
{"alt": [
  {"image_id": "I1", "verdict": "weak", "suggested_alt": "Northfield College home", "saw_image": false,
   "note": "Alt is the file name, and the image is the home link's only text."}
]}
```
