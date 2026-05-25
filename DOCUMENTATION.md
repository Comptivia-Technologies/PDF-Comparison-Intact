# PDF Comparison — Project Documentation

This document describes the **PDF Comparison** project: what it does, how it is built, and how to run and integrate with it.

---

## Overview

PDF Comparison is a **backend API** that compares two PDF files and returns structured differences. It is designed for workflows such as reviewing revised contracts, invoices, or forms where you need to see:

- Text that was **added**, **removed**, or **modified**
- **Style-only** changes (font, size, color, bold/italic flags) when the text stays the same
- **Numeric value** changes (amounts, totals) with a dedicated label
- **Word-level** breakdowns inside each change
- **Embedded image** comparison page by page (visual similarity, resize detection, added/removed images)
- **Logo detection** heuristics on extracted images (brand marks without assuming fixed position)

The service extracts text using **PyMuPDF** (with font metadata per text run), optionally **filters out dynamic or noisy content** via ignore rules, then runs a **diff engine** page by page. In parallel, it extracts embedded images from both PDFs, aligns them by `(page, index)`, and returns perceptual-hash similarity scores plus human-readable analysis.

A **Next.js frontend** lives in `frontend/` (upload UI, text diff tables, image/logo results). It calls the API via `/api` proxy in dev to avoid CORS; the backend also allows common local origins and regexes for direct calls.

---

## Features

| Feature | Description |
|--------|-------------|
| Page-by-page diff | Aligns both PDFs by page number (up to the longer document). |
| Span-level comparison | Compares styled text runs (not only plain text), enabling style change detection. |
| Human-readable labels | Each change includes `change_label` (e.g. "Word changed", "Value changed", "Style changed"). |
| Word-level detail | `word_changes` lists token-level old/new pairs for modified, added, or removed text. |
| Ignore rules | Skip words, whole `Label: value` lines, or custom regex patterns before diffing. |
| Legacy rule format | Single `dynamic_values` field with `word:`, `field:`, or `regex:` prefixes still supported. |
| Image extraction | Embedded images per page via PyMuPDF (`get_images`, `extract_image`), normalized to PNG. |
| Visual image diff | Perceptual hash (`imagehash.phash`) similarity score and change categories per image pair. |
| Logo heuristics | Detects likely logos/icons using size, transparency, position, color flatness, and aspect ratio. |
| Image alignment | Matches images by page number and extraction index (same model as ordered placement on the page). |
| Health check | `GET /health` for liveness probes. |

---

## Technology Stack

| Layer | Technology |
|-------|------------|
| API framework | [FastAPI](https://fastapi.tiangolo.com/) |
| ASGI server | [Uvicorn](https://www.uvicorn.org/) |
| PDF parsing | [PyMuPDF](https://pymupdf.readthedocs.io/) (`fitz`) |
| Validation / settings | [Pydantic](https://docs.pydantic.dev/) v2, `pydantic-settings` |
| Diff algorithm | Python `difflib.SequenceMatcher` |
| Image comparison | [imagehash](https://github.com/JohannesBuchner/imagehash) (perceptual hash), [Pillow](https://python-pillow.org/) (decode/convert) |
| Tests (declared) | `pytest`, `httpx` (no test files in repo yet) |

**Python:** Use a recent 3.10+ interpreter (the code uses `list[str]`, `str \| None`, etc.).

---

## Project Structure

```
PDF-Comparison/
├── DOCUMENTATION.md          # This file
├── .gitignore
└── backend/
    ├── requirements.txt      # Python dependencies
    ├── config/
    │   └── rules.json        # Example ignore patterns (see Configuration)
    └── app/
        ├── main.py           # FastAPI app factory, CORS, /health
        ├── api/
        │   ├── compare.py    # POST /compare endpoint
        │   └── models.py     # Pydantic response models
        ├── core/
        │   └── settings.py   # Environment settings, RulesConfig
        └── services/
            ├── pdf_extractor.py   # PyMuPDF text + span extraction
            ├── image_extractor.py # Embedded image extraction per page
            ├── logo_detector.py   # Heuristic logo/brand mark detection
            ├── image_comparator.py# Perceptual hash comparison + only-in helpers
            ├── dynamic_filter.py  # Regex-based text cleaning
            ├── diff_engine.py     # Line and span diff logic
            └── word_level.py      # Word-token diff for API output
```

---

## Architecture

High-level flow when a client calls `POST /compare`:

```mermaid
flowchart LR
    A[Upload file1 + file2] --> B[Validate PDFs]
    B --> C[Build ignore patterns from form]
    C --> D[PdfExtractor: spans per page]
    C --> I[extract_images both PDFs]
    D --> E[DynamicContentFilter per span]
    E --> F[DiffEngine.diff_spans per page]
    F --> G[Label + word-level enrichment]
    I --> J[Align by page + index]
    J --> K[Logo detect + compare_images]
    G --> H[JSON CompareResponseOut]
    K --> H
```

### 1. Upload and validation

- Both files must have a `.pdf` extension.
- `Content-Type` must be `application/pdf` (or empty/unspecified in some clients).
- Files are written to a **temporary directory** and deleted after the request completes.

### 2. PDF extraction (`PdfExtractor`)

- Opens each PDF with PyMuPDF.
- For comparison, uses **`get_text("dict")`** to walk blocks → lines → **spans**.
- Each span becomes a `TextSpan`: `text`, `font`, `size`, `flags`, `color`, and approximate **`line`** number on the page.
- Invalid or corrupt PDFs raise `ValueError` → HTTP **400** with message `"Invalid or unreadable PDF"`.

A simpler `extract_page_text()` (plain `get_text("text")`) exists but the compare endpoint uses **span extraction** only.

### 3. Dynamic filtering (`DynamicContentFilter`)

- User-supplied patterns are compiled as case-insensitive, multiline regexes.
- Each span’s text is cleaned **before** diffing; spans that become empty are dropped.
- Whitespace is normalized to reduce noise from extraction differences.

### 4. Diffing (`DiffEngine`)

- **`diff_spans`**: Aligns old and new span sequences by span **text** using `SequenceMatcher`.
  - **Equal** text + different style → `style_changed`
  - **Replace** segments → paired `modified` / leftover `removed` / `added`
- **`diff_pages`** (line-based) and **`_refine_modified`** (splitting merged `Label: value` lines) support richer line diffs; the live API path is span-based.

Style equality treats font, flags, and color as exact matches; font **size** may differ by up to `0.01` points.

### 5. Response enrichment (`compare.py` + `word_level.py`)

- **`change_label`**: Derived from change type and content (e.g. numeric-only edits → `"Value changed"`).
- **`line`**: Prefers the new PDF line number when available.
- **`word_changes`**: Up to **80** word pairs per change via `word_change_pairs()`; empty for `style_changed`.

### 6. Image extraction and comparison

Runs **inside the same temporary directory** as span extraction (PDF paths must still exist on disk).

**Extraction (`image_extractor.py`):**

- For each page: `page.get_images(full=True)` → `doc.extract_image(xref)` for raw bytes.
- Converts to **PNG** via Pillow for consistent downstream handling.
- Each `ImageData` record includes `page`, `index`, `width`, `height`, `image_bytes`, `bbox` on the page, and page dimensions (for logo heuristics).
- Failed extractions are **skipped** with a logged warning; the request continues.

**Alignment:**

- Images are matched between baseline and revised PDF by **`(page_number, index)`** — the order returned by `get_images` on that page.
- If the baseline has more images on a page than the revised file, extra indices are **`only_in_base`** (removed).
- If the revised file has more, extra indices are **`only_in_new`** (added).

**Logo detection (`logo_detector.py`):**

- Heuristic scoring (no ML model): small/medium size, transparency, top/corner placement, flat color palette, reasonable aspect ratio.
- **`is_logo`**: `True` when **2 or more** heuristics match.
- **`logo_confidence`**: fraction of heuristics matched (0.0–1.0).

**Visual comparison (`image_comparator.py`):**

- Computes **perceptual hash** (`phash`) for each pair; `similarity_score = 1 - (hash_distance / 64)`.
- **`has_changes`**: `True` when `similarity_score < 0.95` or dimension change exceeds 10%.
- **`analysis`**: Human-readable summary (e.g. "Minor visual changes", "Image replaced").
- **`change_categories`**: e.g. `resized`, `replaced`, `visual_change`, `removed`, `added`, `analysis_failed`.
- Corrupt or unhashable images: `similarity_score = 0.0`, `analysis = "Could not analyze image"`.

**Fault isolation:**

- The entire image block is wrapped in **try/except**. If image comparison fails for any reason, the API still returns the **text diff** with empty `images` / `image_summary`.

---

## API Reference

Base URL when running locally: `http://127.0.0.1:8000` (default Uvicorn host/port).

Interactive docs: **`/docs`** (Swagger UI), **`/redoc`** (ReDoc).

### `GET /health`

**Response:**

```json
{ "status": "ok" }
```

### `POST /compare`

**Content-Type:** `multipart/form-data`

| Field | Required | Description |
|-------|----------|-------------|
| `file1` | Yes | Baseline PDF |
| `file2` | Yes | Revised / new PDF |
| `ignore_words` | No | One word or phrase per line; matched anywhere (literal, escaped regex) |
| `ignore_fields` | No | One field label per line; ignores full lines matching `Label: value` |
| `ignore_regex` | No | One regex per line; invalid patterns return **400** |
| `dynamic_values` | No | **Legacy:** one rule per line (`word:`, `field:`, `regex:`, or auto) |

**Rule precedence:** If any of `ignore_words`, `ignore_fields`, or `ignore_regex` is non-empty, those three are used. Otherwise, if `dynamic_values` has lines, legacy parsing applies. If nothing is provided, **no filtering** is applied (full comparison).

**Success response (`200`):**

```json
{
  "summary": {
    "total_pages": 3,
    "pages_with_changes": 1
  },
  "differences": [
    {
      "page": 2,
      "changes": [
        {
          "type": "modified",
          "old": "$100.00",
          "new": "$150.00",
          "old_font": "Helvetica",
          "new_font": "Helvetica",
          "old_size": 12.0,
          "new_size": 12.0,
          "old_flags": 0,
          "new_flags": 0,
          "old_color": 0,
          "new_color": 0,
          "change_label": "Value changed",
          "line": 14,
          "word_changes": [
            { "old": "$100.00", "new": "$150.00" }
          ]
        }
      ]
    }
  ],
  "images": [
    {
      "page": 1,
      "image_index": 0,
      "is_logo": true,
      "logo_confidence": 0.6,
      "has_changes": false,
      "similarity_score": 0.98,
      "analysis": "No visible differences",
      "status": "compared",
      "change_categories": [],
      "base_width": 120,
      "base_height": 40,
      "new_width": 120,
      "new_height": 40
    }
  ],
  "image_summary": {
    "total_images_base": 3,
    "total_images_new": 3,
    "images_changed": 1,
    "logos_detected": 1
  }
}
```

**Top-level response fields:**

| Field | Description |
|-------|-------------|
| `summary` | Page counts for text diff (`total_pages`, `pages_with_changes`). |
| `differences` | Text/style changes per page (unchanged schema). |
| `images` | One entry per aligned image slot across all pages (including added/removed-only rows). |
| `image_summary` | Aggregate counts: `total_images_base`, `total_images_new`, `images_changed`, `logos_detected`. |

**Error responses:**

| Status | Cause |
|--------|--------|
| 400 | Non-PDF upload, invalid regex, unreadable PDF |
| 500 | Failed to read uploaded file bytes |

---

## Change Types and Labels

### `type` (machine-readable)

| `type` | Meaning |
|--------|---------|
| `added` | Text present only in `file2` |
| `removed` | Text present only in `file1` |
| `modified` | Text changed between versions |
| `style_changed` | Same text (case-sensitive string match on span text), different font/size/flags/color |

### `change_label` (human-readable)

| Label | When |
|-------|------|
| Text added | `type === "added"` |
| Text removed | `type === "removed"` |
| Style changed | `type === "style_changed"`, or modified with same letters different casing only |
| Value changed | Modified text where both sides parse as numbers and differ |
| Word changed | Other `modified` text |
| *(title case)* | Fallback from `type` for unknown cases |

**Numeric detection** strips currency symbols (`$`, `€`, `£`), commas, and spaces, then compares floats with tolerance `1e-9`.

### `word_changes`

- **Added / removed:** One pair per whitespace-separated token.
- **Modified:** `SequenceMatcher` on word lists (replace/delete/insert).
- **Style changed:** Always `[]`.
- Capped at **80** pairs per change.

### Font metadata

- **`old_font` / `new_font`**: PDF subset names are common (e.g. `ABCDEF+Helvetica`).
- **`old_flags` / `new_flags`**: PyMuPDF span flags (bold, italic, superscript, etc.).
- **`old_color` / `new_color`**: Packed sRGB integer from PyMuPDF.

---

## Image Comparison

### What `similarity_score` means (important)

**`similarity_score` is not “how similar the two logos/brands are.”** It does not know company names, trademarks, or semantics. It only measures how close two **embedded raster images** look on a coarse **perceptual hash** (`phash` from the `imagehash` library).

How it is computed:

1. Each image is reduced to a small **8×8** brightness pattern.
2. That pattern is encoded as **64 bits**.
3. The code counts how many bits differ (Hamming distance, 0–64).
4. **`similarity_score = 1 - (distance / 64)`** (see `backend/app/services/image_comparator.py`).

| Score | Rough meaning (technical) | Typical `analysis` label |
|-------|---------------------------|---------------------------|
| ≥ 0.95 | Nearly the same artwork (minor compression/resize) | No visible differences |
| 0.7 – 0.95 | Noticeable but still somewhat alike at coarse scale | Minor visual changes |
| 0.3 – 0.7 | Quite different fingerprint; **still not “% same brand”** | Significant visual changes |
| < 0.3 | Very different or effectively a new image | Image replaced |

**Why two completely different logos can show ~40–60% “similarity”**

Different logos (e.g. Company A vs Company B) are often small, simple, high-contrast graphics in a similar place on the page. At 8×8 resolution, unrelated logos can still share some structure (blocks of light/dark, similar aspect region), so the hash distance lands in the **middle** of the 0–64 range—not near 0%. That is expected behavior for `phash`, not a bug.

**How to read results in the UI**

| Field | Meaning |
|-------|---------|
| **LIKELY LOGO (60%)** | Heuristic: “this image *looks like* a logo” (size, position, transparency, etc.). **Not** “60% chance it is the same logo.” `logo_confidence` is the fraction of heuristics that matched (e.g. 3/5 → 60%). |
| **embedded** | Image was extracted as an embedded asset from the PDF (not a full-page render). |
| **Significant visual changes** | Score &lt; 0.7 and/or large dimension change—the tool **is** reporting a change. |
| **106×79 → 171×41** | Pixel dimensions in baseline vs revised PDF. |
| **Similarity 50%** | Coarse visual fingerprint overlap—not “half the same logo.” Trust **`analysis`**, **`has_changes`**, and dimensions for “different logo” cases. |

**Logo detection vs image similarity**

- **`is_logo` / `logo_confidence`**: “Does this slot look like a logo-shaped image?” (heuristics only).
- **`similarity_score`**: “How alike are the two *pixels* at low resolution?” (perceptual hash only).

Comparing two reports from different companies: expect **`is_logo: true`** on both sides, **`has_changes: true`**, **different dimensions**, and a **medium** similarity score—not 0%.

### `status` (per image row)

| `status` | Meaning |
|----------|---------|
| `compared` | Baseline and revised both had an image at this `(page, image_index)`; hashes were compared. |
| `only_in_base` | Image present in `file1` only (removed in revised PDF). |
| `only_in_new` | Image present in `file2` only (added in revised PDF). |

### Similarity and analysis

| `similarity_score` | Typical `analysis` |
|--------------------|-------------------|
| ≥ 0.95 | No visible differences |
| 0.7 – 0.95 | Minor visual changes |
| 0.3 – 0.7 | Significant visual changes |
| < 0.3 | Image replaced |

Dimension changes greater than **10%** on width or height add the **`resized`** category and append `"; dimensions differ"` to `analysis` when applicable.

### Logo fields

- **`is_logo`**: Heuristic boolean (see Architecture §6).
- **`logo_confidence`**: 0.0–1.0; not a probability — fraction of heuristics that fired.

### Ignore rules and images

Ignore rules (`ignore_words`, `ignore_fields`, `ignore_regex`, `dynamic_values`) apply **only to text spans**. Image comparison always runs on all successfully extracted embedded images.

---

## Ignore Rules

### Preferred: three form fields

1. **`ignore_words`** — e.g. `John Doe` removes that literal anywhere in span text.
2. **`ignore_fields`** — e.g. `Invoice Number` removes lines like `Invoice Number: INV-123`.
3. **`ignore_regex`** — e.g. `\b\d{2}/\d{2}/\d{4}\b` for dates.

### Legacy: `dynamic_values`

One rule per line:

```
word: Acme Corp
field: Customer Name
regex: \bID:\s*\w+\b
```

Without a prefix, **auto** mode escapes the value as a literal **and** adds a `Label: value` line pattern if the value looks like a label.

### `config/rules.json`

Example patterns for names, dates, addresses, and IDs. The `Settings.load_rules()` helper can read this file, but **`POST /compare` does not load `rules.json` automatically** — ignore rules must be sent in the request (or wired in by a future change). Default compare behavior uses **no** file-based rules unless you extend the API.

---

## Configuration and Environment

Environment variables use prefix **`PDFCMP_`** (case-insensitive).

| Variable | Default | Description |
|----------|---------|-------------|
| `PDFCMP_CORS_ALLOW_ORIGINS` | `http://localhost:3000`, `3001`, `127.0.0.1`, … | JSON list of allowed CORS origins |
| (regex) | localhost / 127.0.0.1 / 192.168.x.x any port | Default `cors_allow_origin_regex` for local dev |

The **Next.js frontend** defaults to calling the API via **`/api`** (proxy to `127.0.0.1:8000`) so the browser avoids CORS. Set `NEXT_PUBLIC_API_BASE_URL` only if you call the backend directly (e.g. `http://127.0.0.1:8000`).
| `PDFCMP_RULES_PATH` | `backend/config/rules.json` | Path for `load_rules()` (optional integration) |

Example (PowerShell):

```powershell
$env:PDFCMP_CORS_ALLOW_ORIGINS = '["http://localhost:5173","http://localhost:3000"]'
```

---

## Running Locally

### Prerequisites

- Python 3.10+
- pip

### Install and start

From the repository root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py -3 -m app
```

**Short commands** (from `backend/` after install):

| Command | Notes |
|---------|--------|
| `py -3 -m app` | Shortest; reload on `http://127.0.0.1:8000` |
| `.\dev.ps1` | Same (PowerShell) |
| `dev.bat` | Same (Command Prompt) |

Long form (equivalent): `py -3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`

On Linux/macOS, use `source .venv/bin/activate` instead of the PowerShell activation script.

Open **http://127.0.0.1:8000/docs** to try `POST /compare` with two PDFs.

### Example: curl (text + images)

```bash
curl -X POST "http://127.0.0.1:8000/compare" \
  -F "file1=@baseline.pdf" \
  -F "file2=@revised.pdf" \
  -F "ignore_fields=Invoice Number
Customer Name" \
  | python -m json.tool | grep -A5 '"images"'
```

Inspect only image results:

```bash
curl -s -X POST "http://127.0.0.1:8000/compare" \
  -F "file1=@baseline.pdf" \
  -F "file2=@revised.pdf" \
  | python -m json.tool
```

### Example: Python (httpx)

```python
import httpx

with httpx.Client() as client:
    files = {
        "file1": ("baseline.pdf", open("baseline.pdf", "rb"), "application/pdf"),
        "file2": ("revised.pdf", open("revised.pdf", "rb"), "application/pdf"),
    }
    data = {"ignore_words": "Draft\nCONFIDENTIAL"}
    r = client.post("http://127.0.0.1:8000/compare", files=files, data=data)
    print(r.json())
```

---

## Design Decisions and Limitations

1. **Text diff is extraction-based** — Text comparison uses PyMuPDF spans, not rendered pixels. Scanned PDFs without a text layer will produce little or no useful **text** output unless OCR is added elsewhere.

2. **Image diff is embedded assets only** — Only **embedded** images extracted via PyMuPDF are compared. Content drawn as vectors or full-page raster backgrounds may not appear as separate image objects. Scanned pages may compare as one large image per page if embedded that way.

3. **Index alignment, not visual matching** — Images are paired by `(page, index)` order from `get_images`, not by position or visual similarity search. Reordering images on the same page can look like many changes.

4. **Perceptual hash limits** — `phash` is tuned for near-duplicate detection (compression, slight resize), not brand identity. Unrelated logos often score **0.3–0.7** even when humans see them as totally different; only scores **&lt; 0.3** are labeled **"Image replaced"**. Do not treat `similarity_score` as “% same logo.”

5. **Logo detection is heuristic** — False positives (e.g. small header photos) and false negatives (large logos) are possible; there is no trained classifier.

6. **Span alignment** — Text diffs follow PyMuPDF reading order. Layout reflows (same words, different span boundaries) may appear as more changes than a human would expect.

7. **Page count mismatch** — Pages are compared by index (`1..max(pages1, pages2)`). Extra pages in one file are diffed against empty content on the other side.

8. **No persistence** — Uploads are ephemeral; there is no database or job queue.

9. **No authentication** — The API is open; deploy behind a gateway or add auth for production.

10. **Tests** — `pytest` and `httpx` are listed in `requirements.txt` but no test suite is committed yet.

11. **Frontend** — Expected to be a separate app (e.g. React on port 3000) consuming this API.

---

## Extending the Project

Common extension points:

| Area | File | Idea |
|------|------|------|
| New endpoints | `app/api/` | Export PDF report, batch compare, async jobs |
| Extraction | `pdf_extractor.py` | OCR hook, table extraction |
| Image matching | `compare.py` / `image_comparator.py` | Match by bbox overlap or visual feature, not index only |
| Logo detection | `logo_detector.py` | Optional small classifier or template library |
| Diff logic | `diff_engine.py` | Fuzzy matching, semantic similarity |
| Default rules | `compare.py` | Merge `settings.load_rules()` with request overrides |
| Auth / rate limits | `main.py` | Middleware, API keys |

---

## Quick Reference: Core Modules

| Module | Responsibility |
|--------|----------------|
| `main.py` | App creation, CORS, health route, router registration |
| `api/compare.py` | Multipart handler, pattern building, text + image orchestration |
| `api/models.py` | Response schemas (`ImageChangeResult`, `CompareResponseOut`, etc.) |
| `core/settings.py` | CORS and rules path configuration |
| `services/pdf_extractor.py` | PyMuPDF → `TextSpan` / `PageSpans` |
| `services/image_extractor.py` | PyMuPDF → `ImageData` per page |
| `services/logo_detector.py` | `is_logo`, `logo_confidence` heuristics |
| `services/image_comparator.py` | `compare_images`, `image_only_in_base`, `image_only_in_new` |
| `services/dynamic_filter.py` | Apply ignore regexes to span text |
| `services/diff_engine.py` | Span and line diff, style detection |
| `services/word_level.py` | Token-level `word_changes` list |

---

## Summary

PDF Comparison is a **FastAPI microservice** that diffs two PDFs at **styled text span** granularity and compares **embedded images** with perceptual hashing, with optional **ignore rules** (text only), **rich change metadata**, **word-level** text detail, and **logo heuristics** for UIs or automation. Run it with Uvicorn from `backend/`, call `POST /compare` with two PDFs and optional filter fields, and integrate via the JSON schema documented above and in `/docs`.

For questions or changes:

- **Request flow / orchestration:** `backend/app/api/compare.py`
- **Text comparison:** `backend/app/services/diff_engine.py`
- **Image pipeline:** `backend/app/services/image_extractor.py`, `image_comparator.py`, `logo_detector.py`
