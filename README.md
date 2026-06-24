# DocuCompare

Folder-based PDF comparison against baseline templates. No database — everything lives under `data/`.

## What it does

- Compare an incoming PDF to a **baseline** template PDF
- Ignore dynamic fields via **field rules** in `rules.json` — values are masked only until the next detected label (colon or double-space). Optional **zone rules** with `bbox` for hard layouts.

### rules.json examples

**Field rule** — ignore only that label's value:

```json
{ "rule_type": "field", "field": "Invoice Number", "priority": 10 }
```

**Field rule with bbox** — apply only when text block overlaps the region:

```json
{
  "rule_type": "field",
  "field": "Customer",
  "page": 1,
  "bbox": [80, 300, 250, 330],
  "priority": 10
}
```

**Zone rule** — ignore any text change inside the bbox (edit in JSON; UI shows zone rules):

```json
{
  "rule_type": "zone",
  "field": "Customer",
  "page": 1,
  "bbox": [80, 300, 250, 330],
  "priority": 10
}
```
- Strict **global compare defaults** (max sensitivity): case-sensitive text, tight layout/visual thresholds
- **Hybrid pipeline (digital PDFs):** Azure Document Intelligence for **field/text** compare + PyMuPDF for **visual** compare + local cross-check conflicts → `needs_review`
- Visual checks: header band, **watermark/background band** (middle of page), full page, embedded images
- Optional OpenAI summary when `OPENAI_API_KEY` is set
- Save results to `data/exports/{export_id}/`

## Folder layout

```
data/
  templates/{slug}/
    baseline.pdf      # required
    rules.json        # optional — field rules for dynamic text
    meta.json         # optional — display name only (auto-created by UI)
    baseline_adi.json # cached Azure layout analysis (auto-created)
  inbox/{slug}/       # drop PDFs here, then call POST /api/inbox/process
  exports/{export_id}/
    result.json
    incoming.pdf
    evidence_page_1.png
```

See `rules.json` examples above. Comparison settings are **global** (in code defaults), not per-template files.

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/templates` | List templates |
| POST | `/api/templates?slug=` | Upload baseline PDF (creates folder) |
| PUT | `/api/templates/{slug}/baseline` | Replace baseline PDF |
| PATCH | `/api/templates/{slug}` | Update display name |
| GET | `/api/templates/{slug}/baseline/thumbnail/{page}` | Baseline page preview |
| POST | `/api/templates/{slug}/baseline/adi/refresh` | Re-analyze baseline with Azure DI |
| GET | `/api/templates/{slug}/rules` | List rules |
| POST | `/api/templates/{slug}/rules` | Add rule (writes rules.json) |
| DELETE | `/api/templates/{slug}/rules/{index}` | Remove rule |
| POST | `/api/compare?slug=` | Upload PDF and compare |
| POST | `/api/inbox/process?slug=` | Process pending PDFs in `data/inbox/{slug}/` |
| POST | `/api/inbox/process` | Process inbox for all templates |
| GET | `/api/exports` | List saved comparisons |
| GET | `/api/exports/{id}` | Get comparison result |

Docs: http://localhost:8000/docs

## Core components

| Layer | Role |
|-------|------|
| **FastAPI** | REST API |
| **Azure Document Intelligence** | Field/key-value and layout extraction (primary text compare) |
| **PyMuPDF** | Local text cross-check, PDF rendering, evidence overlays, visual diff |
| **Comparison engine** | Hybrid merge, visual, structural diffs |
| **Rules engine** | Dynamic field exclusion from `rules.json` |
| **OpenAI** | Optional plain-language summary |
| **React + Vite** | Compare UI and results viewer |

## Azure setup (required for compare)

1. Create an [Azure Document Intelligence](https://portal.azure.com) resource.
2. Copy **Endpoint** and **Key** into `.env`:

```env
AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://YOUR-RESOURCE.cognitiveservices.azure.com/
AZURE_DOCUMENT_INTELLIGENCE_KEY=your-key
AZURE_DI_MODEL=prebuilt-layout
```

3. On template create/replace baseline, `baseline_adi.json` is cached automatically.
4. Each compare runs Azure on the **incoming** PDF; baseline uses cache when present.

**Digital PDFs only** for now — PDFs without a text layer are rejected (scans/OCR later).

### Hybrid compare flow

```
baseline.pdf + incoming.pdf
  → Azure DI: field diffs (primary text)
  → PyMuPDF: local text cross-check
  → conflicts → needs_review
  → PyMuPDF: visual diff (logo, watermark, graphics)
  → result.json
```

## Packages

**Backend:** fastapi, uvicorn, pydantic, azure-ai-documentintelligence, PyMuPDF, Pillow, opencv-python-headless, imagehash, numpy, openai

**Frontend:** react, react-router-dom, vite, tailwindcss, lucide-react

## Run locally

### 1. Setup

```bash
cp .env.example .env
# Required: Azure Document Intelligence endpoint + key
# Optional: OPENAI_API_KEY

mkdir -p data/templates/my_form
# Or use the Templates page in the UI to upload baseline.pdf
```

### 2. Backend

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Windows
python -m pip install -r requirements.txt
cd ..
python -m uvicorn app.main:app --reload --port 8000 --app-dir backend
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

UI: http://localhost:5173

### Inbox processing (on demand)

```bash
# Drop PDF into data/inbox/my_form/, then:
curl -X POST "http://localhost:8000/api/inbox/process?slug=my_form"
```

Processed files are renamed to `.pdf.processed`.

## Docker

```bash
cp .env.example .env
docker compose up --build
```

- UI: http://localhost:3000
- API: http://localhost:8000/docs
