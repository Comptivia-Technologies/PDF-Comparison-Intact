# Architecture Plan (Summary)

## Stack

- **Backend**: FastAPI, MongoDB + GridFS, PyMuPDF, OpenAI
- **Frontend**: React, TypeScript, Tailwind CSS
- **Ingestion**: UI upload + folder watch with auto-created inbox per document type

## AI (OpenAI only)

- Comparison report summaries
- Dynamic field rule suggestions (with keyword heuristic fallback)

## Inbox Auto-Create

On document type creation and app startup, folders are created at:

```
{WATCH_INBOX_PATH}/{slug}/
```

Shown in the Document Types UI as the folder watch path.

## Comparison Layers

- Text, layout, visual (logo/images), structural — all deterministic except AI post-processing
