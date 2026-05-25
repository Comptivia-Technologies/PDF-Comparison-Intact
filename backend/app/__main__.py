"""Run API: from backend/, use `py -3 -m app` (or .\\dev.ps1)."""

from __future__ import annotations

import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
