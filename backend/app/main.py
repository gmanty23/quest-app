"""FastAPI entry point. Routes are added milestone by milestone."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .routes_board import router as board_router
from .routes_core import router as core_router
from .routes_dev import router as dev_router
from .routes_flows import router as flows_router

app = FastAPI(title="Quest Companion API", version="0.1.0")

_s = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _s.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    s = get_settings()
    return {"ok": True, "city": s.city, "llm_mock": s.llm_mock, "geo_mock": s.geo_mock}


app.include_router(core_router)
app.include_router(board_router)
app.include_router(flows_router)
app.include_router(dev_router)
