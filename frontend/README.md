# PDF Comparison — Frontend

Web UI for the PDF Comparison API. Shows **text differences** and **image/logo comparison** in one view.

## Prerequisites

Backend running at `http://127.0.0.1:8000` (from `../backend`: `py -3 -m app` or `.\dev.ps1`).

## Run

```powershell
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000), upload baseline + revised PDFs, and click **Compare**.

Optional: set API URL in `.env.local`:

```
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```
