# DocuCompare

Folder-based PDF comparison against baseline templates using **Azure Document Intelligence (ADI)**. No database — everything lives under `data/`.

## What it does

Compare an incoming PDF to a **baseline** template PDF. All document understanding runs through Azure ADI (`prebuilt-layout`).

### Comparison layers (in order)

| Layer | Description |
|-------|-------------|
| **Structural** | Page count mismatch |
| **Field** | Label/value pairs from header tables and text blocks; rules control ignore/required/pattern |
| **Table** | Line-item rows matched by description column; cell-level row diffs |
| **Visual** | ADI `figures` — missing, added, moved, caption change; **image content** via Azure Vision crop similarity |
| **Text** | Residual paragraph blocks only (boilerplate not covered above) |
| **Layout** | Position/size deviation between matched residual blocks |

### Field rules (`rules.json`)

- **Ignore dynamic** — mask value changes for labels like Invoice Number, Customer, dates
- **Required** — incoming document must have a non-empty value
- **Pattern** — incoming value must match a Python regex (e.g. `^POL-[\w-]+$`)
- **Zone rules** — ignore all text changes inside a bbox (JSON only)

### Other features

- Template management (baseline upload, rules, AI rule suggestions)
- Manual compare upload + inbox folder batch processing
- Export results to `data/exports/{export_id}/`
- Optional OpenAI summary and AI rule suggestions
- PDF preview in the UI (browser native viewer via served PDF files; **results page** uses PDF.js with bbox highlight overlays)

## Not included (removed with ADI-only migration)

- PyMuPDF / local PDF parsing
- Pixel/perceptual **full-page** comparison (watermarks as faint backgrounds may be missed)
- PNG thumbnails and evidence overlays with bbox highlights (figure bboxes stored; **results page** draws diff bboxes via PDF.js)
- opencv, Pillow, numpy, imagehash

## Folder layout

```
data/
  templates/{slug}/
    baseline.pdf       # required
    adi_cache.json     # cached ADI parse of baseline (auto-generated, schema v3)
    rules.json         # field / zone rules
    meta.json          # display name
  inbox/{slug}/        # year/month subfolders — drop PDFs, process from Templates → Inbox tab
    {year}/{01..12}/   # e.g. data/inbox/luxe/2026/06/
      *.pdf
      processed.log    # audit trail (no .processed rename)
  exports/{export_id}/
    result.json
    incoming.pdf
    adi_incoming.json  # ADI parse of incoming PDF
```

## Configuration

Copy `.env.example` to `.env`:

```env
# Entra ID (App Registration) — recommended
AZURE_AUTH_MODE=entra
AZURE_TENANT_ID=your-tenant-id
AZURE_CLIENT_ID=your-app-client-id
AZURE_CLIENT_SECRET=your-client-secret

AZURE_DI_ENDPOINT=https://your-resource.cognitiveservices.azure.com/
AZURE_DI_MODEL=prebuilt-layout

# Optional Vision (same Entra credentials; Cognitive Services User on Vision resource)
AZURE_VISION_ENDPOINT=https://your-vision.cognitiveservices.azure.com/

# Optional Azure OpenAI (Cognitive Services OpenAI User on OpenAI resource)
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=gpt-4.1-mini
AZURE_OPENAI_API_VERSION=2024-08-01-preview

OPENAI_API_KEY=          # optional legacy fallback only
```

Legacy key auth: set `AZURE_AUTH_MODE=key` and provide `AZURE_DI_KEY` / `AZURE_VISION_KEY`.

**Azure DI is required.** Service principal needs **Cognitive Services User** on each resource. Comparisons fail with HTTP 503 if not configured.

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/templates` | List templates |
| POST | `/api/templates?slug=` | Upload baseline PDF |
| PUT | `/api/templates/{slug}/baseline` | Replace baseline (refreshes ADI cache) |
| GET | `/api/templates/{slug}/baseline/pdf` | Download baseline PDF |
| GET | `/api/templates/{slug}/baseline/pages` | Page count |
| GET/POST/DELETE | `/api/templates/{slug}/rules` | Manage rules |
| POST | `/api/templates/{slug}/rules/suggest` | AI rule suggestions (requires Azure OpenAI) |
| POST | `/api/compare?slug=` | Upload and compare (ADI on incoming) |
| POST | `/api/inbox/process?year=&month=` | Process pending inbox PDFs for a month |
| GET | `/api/templates/{slug}/inbox?year=&month=` | List files + processed.log for a month |
| GET | `/api/exports` | List results |
| GET | `/api/exports/{id}` | Comparison result |
| GET | `/api/exports/{id}/pdf` | Download incoming PDF |

Docs: http://localhost:8000/docs

## Packages

**Backend:** fastapi, uvicorn, pydantic, azure-ai-documentintelligence, azure-identity, azure-core, openai (optional)

**Frontend:** react, vite, tailwindcss

## Run locally

```powershell
# Backend
pip install -r backend/requirements.txt
python -m uvicorn app.main:app --reload --port 8000 --app-dir backend

# Frontend
cd frontend && npm install && npm run dev
```

Open http://localhost:5173

## Typical workflow

1. Create a template with a baseline PDF (ADI analyzes and caches `adi_cache.json`)
2. Add field rules manually or via **AI Suggest**
3. Compare an incoming PDF (ADI analyzes incoming; baseline uses cache)
4. Review differences: critical / warning / ignored / validation
5. Optional: drop files in `data/inbox/{slug}/{year}/{month}/` and use **Templates → Inbox** to process

## Cost note

Each **new incoming PDF** triggers one ADI call. Baseline is cached after upload/replace. Cache is refreshed automatically when the parser schema version changes.

---

## How comparison works (code flow)

```mermaid
flowchart TB
  subgraph API
    R["POST /api/compare?slug="]
  end

  subgraph Runner["compare_runner.run_comparison()"]
    LB[load_baseline]
    LR[load_rules + comparison config]
    RB["load_or_parse_baseline() — cache or ADI"]
    IP["parse_document() — ADI on incoming"]
    CD[compare_documents]
    AI[generate_comparison_summary]
    EX[save export + adi_incoming.json]
  end

  subgraph Parse["adi_parser.convert_adi_result()"]
    P[paragraph blocks]
    T[structured tables]
    D[dedupe overlapping blocks]
    PV["schema_version: 4 + figure crops"]
  end

  subgraph Engine["comparison/engine.compare_documents()"]
    S[structural: page count]
    F[field layer]
    TB[table layer]
    TX[residual text + layout]
    DD[dedupe_differences]
  end

  R --> Runner
  LB --> RB
  RB --> Parse
  IP --> Parse
  RB --> CD
  IP --> CD
  LR --> CD
  CD --> S --> F --> TB --> TX --> DD
  DD --> AI --> EX
```

### Step 1 — Parse (`adi_parser.py`)

1. **`analyze_pdf_document()`** calls Azure ADI `prebuilt-layout` with `output=figures` and returns the analyze result plus `operation_id` for figure crop download.
2. **`convert_adi_result()`** builds:
   - **`pages[].blocks`** — paragraph text outside table cells
   - **`tables[]`** — structured rows with `cells`, `bbox`, `page_number`
   - **`figures[]`** — images/charts/logos with `id`, `bbox`, optional `caption`, and **`crop_path`** (relative PNG path after download)
   - **`dedupe_blocks()`** — removes overlapping paragraph blocks
3. **`save_figure_crops()`** downloads ADI figure PNGs via `get_analyze_result_figure()`:
   - Baseline: `data/templates/{slug}/figures/{figure_id}.png`
   - Incoming: `data/exports/{export_id}/figures/{figure_id}.png`
4. Baseline parse is saved to **`adi_cache.json`** (schema version **4**). Stale caches (older schema or missing crop files) re-parse on next compare.

### Step 2 — Orchestrate (`compare_runner.py`)

```python
ref_parsed = await load_or_parse_baseline(slug, ref_bytes)
inc_parsed = await parse_document(incoming_bytes, figures_dir=export_path / "figures")
result = compare_documents(ref_parsed, inc_parsed, rules, config)
```

### Step 3 — Compare (`comparison/engine.py`)

| Order | Module | What it does |
|-------|--------|--------------|
| 1 | `engine` | Page count check |
| 2 | `fields.compare_fields_layer()` | For each field (rules + discovered labels): extract value from **key-value tables** and text blocks; apply ignore/required/pattern |
| 3 | `tables.compare_tables_layer()` | Line-item tables only |
| 4 | `figures.compare_figures_layer()` | ADI figures: missing / added / moved / caption; **content changed** when Vision similarity &lt; threshold |
| 5 | `engine._compare_residual_blocks()` | Remaining paragraph blocks |
| 6 | `rules.engine.dedupe_differences()` | Collapse duplicate diffs |

### Step 4 — Field extraction (`rules/engine.py`)

- **`_scan_field_in_tables()`** — 2-column ADI tables (`Invoice Number | INV-…`)
- **`_scan_field_in_document()`** — text blocks with `Label: value` or gap-separated labels
- **`compare_block_text()`** — masking for residual blocks when rules apply

### Step 5 — Export

Writes `data/exports/{export_id}/result.json`, `incoming.pdf`, `adi_incoming.json`, and `figures/*.png` for incoming document figures.

### Figure content comparison (Phase 2)

When `AZURE_VISION_ENDPOINT` is set (and auth is configured), matched figure pairs compare saved PNG crops using Azure Vision. Default mode **`auto`**: tries **`retrieval:vectorizeImage`** embeddings (requires a [supported region](https://learn.microsoft.com/en-us/azure/ai-services/computer-vision/overview-image-analysis?tabs=4-0#region-availability) such as East US), then falls back to **Image Analysis** `tags,objects` overlap if embeddings are unavailable (e.g. East US 2). Configure with `AZURE_VISION_COMPARE_MODE` (`auto` | `embeddings` | `analyze`) and `AZURE_VISION_MODEL_VERSION` (default `2023-10-01`). If similarity falls below `VISUAL_SIMILARITY_THRESHOLD` (default `0.85`), a critical visual diff is raised: *Image content changed*.

Requires Phase 1 figure crops on both baseline (`data/templates/{slug}/figures/`) and incoming export.

### Example result (luxe template)

With rules for Invoice Number, Policy Number, Invoice Date, Customer (required):

| Diff | Severity |
|------|----------|
| Customer empty | critical (required) |
| Invoice / Policy number changed | ignored (dynamic) |
| TOTAL DUE $1,050 → $2,050 | critical |
| Premium line items changed | critical (table) |

Previously this produced **15 noisy block-level diffs**; now **6 focused diffs** (4 critical, 2 ignored).
