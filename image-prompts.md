# JAGAVE — Image Asset Map

All frontend images are referenced in `static/data.json` under clean semantic `images/*.webp` paths (plus `images/og.jpg` for Open Graph/Twitter cards).

`server.py` serves `/images/{filename}` from `static/images/` if pre-built files exist there, or automatically optimizes and caches WebP/JPEG variants from the source assets in `jagave_images/`.

## Current Image Location Map

| Semantic URL (`static/data.json`) | Usage | Source File (`jagave_images/`) | Max Width |
|---|---|---|---|
| `images/hero-coffee-morning.webp` | Hero product frame | `Gemini_Generated_Image_9bwqc39bwqc39bwq.png` | 1200 px |
| `images/ingredient-arabica.webp` | Formula Card 01 — Freeze-Dried Arabica Coffee | `Gemini_Generated_Image_unv0fvunv0fvunv0.png` | 800 px |
| `images/ingredient-vegan-peptides.webp` | Formula Card 02 — Vegan Collagen Peptides | `Gemini_Generated_Image_ggfct5ggfct5ggfc.png` | 800 px |
| `images/ingredient-glutathione.webp` | Formula Card 03 — Liposomal Glutathione | `Gemini_Generated_Image_qq9qmvqq9qmvqq9q.png` | 800 px |
| `images/ingredient-vitamin-c.webp` | Formula Card 04 — Vitamin C | `Gemini_Generated_Image_ml64y4ml64y4ml64.png` | 800 px |
| `images/ingredient-rice-ceramosides.webp` | Formula Card 05 — Rice Ceramosides | `Gemini_Generated_Image_gbccakgbccakgbcc.png` | 800 px |
| `images/ingredient-hyaluronate.webp` | Formula Card 06 — Sodium Hyaluronate | `ChatGPT Image Aug 2, 2026, 08_12_54 AM.png` | 800 px |
| `images/ingredient-astaxanthin.webp` | Formula Card 07 — Astaxanthin | `Gemini_Generated_Image_fv328bfv328bfv32.png` | 800 px |
| `images/preview-coffee-base.webp` | Preview Card 01 — Arabica Morning | `Gemini_Generated_Image_unv0fvunv0fvunv0.png` | 900 px |
| `images/preview-formula.webp` | Preview Card 02 — Daily Radiance | `ChatGPT Image Aug 2, 2026, 08_14_18 AM.png` | 900 px |
| `images/preview-ritual.webp` | Preview Card 03 — One Sachet | `Gemini_Generated_Image_9bwqc39bwqc39bwq.png` | 900 px |
| `images/og.jpg` | Open Graph / Twitter social card (1200×630) | Composited from hero image + brand palette | 1200×630 |

## Replacing Images

To replace any image with a custom studio photograph, place the new file directly at `static/images/<semantic-filename>` — `server.py` checks `static/images/` first before falling back to `jagave_images/`.
