"""Minimal FastAPI app skeleton."""

from fastapi import FastAPI

app = FastAPI(title="Media Wrapped")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}