"""Creates the single FastAPI app and mounts each product's API router."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.lifespan import lifespan
from oscilon.api.routes import router as oscilon_router

app = FastAPI(title="Edunautics AI", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(oscilon_router)
