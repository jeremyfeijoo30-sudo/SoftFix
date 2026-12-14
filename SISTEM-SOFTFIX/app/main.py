"""Punto de entrada FastAPI de SoftFix."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import config
from app.database import init_db
from app.routers import auth, caja, configuracion, inventario, ordenes, visita
from app.services.backup_service import check_auto_backup


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    check_auto_backup()
    yield


app = FastAPI(
    title="SoftFix — Gestión de Taller Técnico, Inventario y Caja",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")
app.mount("/uploads", StaticFiles(directory=str(config.UPLOADS_DIR)), name="uploads")

app.include_router(auth.router)
app.include_router(ordenes.router)
app.include_router(inventario.router)
app.include_router(caja.router)
app.include_router(configuracion.router)
app.include_router(visita.router)


@app.get("/health")
async def health():
    return {"status": "ok", "app": "SoftFix"}
