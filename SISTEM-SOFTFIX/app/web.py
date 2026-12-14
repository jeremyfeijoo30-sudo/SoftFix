"""Utilidades compartidas de plantillas HTML, tema, idioma y contexto global."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app import config
from app.database import get_db
from app.security import get_optional_user

templates = Jinja2Templates(directory=str(config.TEMPLATES_DIR))

TRANSLATIONS = {
    "es": {
        "dashboard": "Órdenes / Panel",
        "new_order": "Nueva Orden",
        "inventory": "Inventario / Guía de repuestos",
        "cashbox": "Caja y Cierre",
        "settings": "Configuración",
        "visit_page": "Portal Cliente",
        "logout": "Cerrar sesión",
        "welcome": "Bienvenido",
        "search_placeholder": "Buscar por orden, cliente, teléfono, serie o estado...",
        "save": "Guardar cambios",
    },
    "en": {
        "dashboard": "Orders / Dashboard",
        "new_order": "New Order",
        "inventory": "Inventory / Parts Guide",
        "cashbox": "Cashbox & Close",
        "settings": "Settings",
        "visit_page": "Client Portal",
        "logout": "Sign out",
        "welcome": "Welcome",
        "search_placeholder": "Search by order, client, phone, serial or status...",
        "save": "Save changes",
    },
}


def get_app_config() -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM configuracion WHERE id = 1").fetchone()
        return dict(row) if row else {}


def render_page(
    request: Request,
    template_name: str,
    context: dict[str, Any] | None = None,
    active_nav: str = "",
    status_code: int = 200,
):
    cfg = get_app_config()
    lang = cfg.get("idioma", "es")
    user = get_optional_user(request)
    ctx = {
        "request": request,
        "cfg": cfg,
        "user": user,
        "active_nav": active_nav,
        "t": TRANSLATIONS.get(lang, TRANSLATIONS["es"]),
    }
    if context:
        ctx.update(context)
    return templates.TemplateResponse(request, template_name, ctx, status_code=status_code)


def redirect_to_login() -> RedirectResponse:
    return RedirectResponse(url="/login", status_code=303)
