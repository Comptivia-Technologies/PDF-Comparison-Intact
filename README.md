# DocuCompare — AI-Powered PDF Comparison Platform

Enterprise-grade PDF comparison against reference templates with intelligent dynamic field exclusion, multi-layer diff analysis, and OpenAI-powered summaries.

## Features

- Compare incoming PDFs against reference (template) PDFs
- Configurable dynamic field rules (label, regex, bbox, AI-promoted)
- Multi-layer comparison: text, layout, visual, structural
- OpenAI for comparison summaries and dynamic field suggestions
- Auto-created inbox folders per document type for folder watch
- OCR support for scanned PDFs (Tesseract)
- Folder watch + UI upload ingestion
- Visual evidence overlays and detailed reports
- MongoDB + GridFS for all persistence

## Quick Start (Docker)

```bash
cp .env.example .env
# Add OPENAI_API_KEY to .env

docker compose up --build -d

# UI:  http://localhost:3000
# API: http://localhost:8000/docs
```

## Local Development

Run the frontend, backend, and folder watcher on your machine (without Docker for those services). MongoDB is still easiest via Docker.

### Prerequisites

- Python 3.11+
- Node.js 18+
- Docker (for MongoDB, or a local MongoDB on port 27017)
- Optional: Tesseract OCR if you compare scanned PDFs

### One-time setup

From the **repository root**:

```bash
cp .env.example .env
```

Edit `.env` for local use:

- `OPENAI_API_KEY` — your OpenAI key
- `MONGODB_URL=mongodb://localhost:27017`
- `WATCH_INBOX_PATH=./data/inbox`
- `TEMPLATES_PATH=./data/templates`
- `EXPORTS_PATH=./data/exports`

```bash
# Python virtualenv (repo root or backend — pick one location)
cd backend
python -m venv .venv
pip install -r requirements.txt
cd ..

cd frontend
npm install
cd ..
```

Start MongoDB:

```bash
docker compose up mongodb -d
```

### Run locally (3 terminals)

Use the **repository root** as the working directory so `.env` paths resolve correctly.

**Terminal 1 — Backend API**

```bash
# Windows (PowerShell)
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --app-dir backend
```

```bash
# macOS / Linux
cd backend && source .venv/bin/activate && cd ..
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --app-dir backend
```

- API: http://localhost:8000/docs
- Health: http://localhost:8000/health

**Terminal 2 — Frontend**

```bash
cd frontend
npm run dev
```

- UI: http://localhost:5173 (Vite dev server; proxies `/api` to the backend)

**Terminal 3 — Folder watcher**

Requires the backend to be running (watcher calls the API).

```bash
# Windows (PowerShell) — from repo root, venv activated
python backend/watcher/main.py
```

```bash
# macOS / Linux
python backend/watcher/main.py
```

Drop a PDF into `data/inbox/{document-type-slug}/` → automatic comparison → file renamed to `.pdf.processed`.

## Usage Workflow

1. **Document Types** — Create a type (inbox folder `data/inbox/{slug}/` is auto-created)
2. **Upload Template** — Upload the reference PDF
3. **Configure Rules** — Add dynamic field rules
4. **Compare** — Upload via UI or drop PDF in the type's inbox folder
5. **Review Results** — View diffs, evidence, AI summary
6. **AI Suggestions** — Approve AI-proposed rules

## Folder Watch

When you create a document type with slug `insurance_claim_form`, the system creates:

```
data/inbox/insurance_claim_form/
```

With Docker, the watcher runs automatically via `docker compose`. For local dev, start it in a third terminal (see **Run locally** above).

Drop a PDF into the slug folder → automatic comparison → file renamed to `.pdf.processed`.

## Environment Variables

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | OpenAI API key |
| `OPENAI_MODEL` | Model (default: gpt-4o-mini) |
| `MONGODB_URL` | MongoDB connection string |
| `WATCH_INBOX_PATH` | Inbox root (default: `./data/inbox`) |

## Architecture

See [docs/ARCHITECTURE_PLAN.md](docs/ARCHITECTURE_PLAN.md).
