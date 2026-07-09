from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import discovery, preview, runs, templates


app = FastAPI(title="MAV Studio API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(templates.router, prefix="/api/templates", tags=["templates"])
app.include_router(discovery.router, prefix="/api/discover", tags=["discovery"])
app.include_router(runs.router, prefix="/api/runs", tags=["runs"])
app.include_router(preview.router, prefix="/api", tags=["preview"])


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
