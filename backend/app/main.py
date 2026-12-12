"""Flowforge BFF — hello shell (no Temporal client yet; see story A2)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Flowforge BFF",
    version="0.1.0",
    description="Platform BFF shell. Temporal Cloud wiring lands in A2.",
)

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


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness for local start scripts — no Temporal dependency."""
    return {"status": "ok", "service": "flowforge-bff"}


@app.get("/api/hello")
def hello() -> dict[str, str]:
    """Runnable stub used by the SPA shell."""
    return {
        "message": "Hello from Flowforge BFF",
        "temporal": "not-connected",
    }
