"""Rutas de autenticación local y Google OAuth 2.0."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from app import config
from app.database import get_db
from app.security import (
    build_google_auth_url,
    create_session_token,
    exchange_google_code,
    get_optional_user,
    hash_password,
    verify_password,
)
from app.web import render_page

router = APIRouter(tags=["auth"])


def _set_auth_cookie(response: RedirectResponse, user: dict) -> RedirectResponse:
    token = create_session_token(user["id"], user["username"], user["rol"])
    response.set_cookie(
        key=config.SESSION_COOKIE_NAME,
        value=token,
        max_age=config.SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
    )
    return response


@router.get("/login")
async def login_page(request: Request, error: str = "", info: str = ""):
    if get_optional_user(request):
        return RedirectResponse(url="/panel", status_code=303)
    google_ready = bool(build_google_auth_url("preview") and config.GOOGLE_CLIENT_SECRET)
    return render_page(
        request,
        "login.html",
        {
            "error": error,
            "info": info,
            "google_ready": google_ready,
        },
    )


@router.post("/login")
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    uname = username.strip()
    with get_db() as conn:
        user = conn.execute(
            "SELECT * FROM usuarios WHERE (username = ? OR email = ?) AND activo = 1",
            (uname, uname),
        ).fetchone()

    if not user or not verify_password(password, user["password_hash"]):
        return render_page(
            request,
            "login.html",
            {
                "error": "Usuario o contraseña incorrectos.",
                "google_ready": bool(build_google_auth_url("preview") and config.GOOGLE_CLIENT_SECRET),
            },
            status_code=401,
        )

    resp = RedirectResponse(url="/panel", status_code=303)
    return _set_auth_cookie(resp, dict(user))


@router.get("/logout")
async def logout():
    resp = RedirectResponse(url="/login", status_code=303)
    resp.delete_cookie(config.SESSION_COOKIE_NAME)
    return resp


@router.get("/auth/google/login")
async def google_login():
    state = secrets.token_urlsafe(16)
    auth_url = build_google_auth_url(state)
    if not auth_url or not config.GOOGLE_CLIENT_SECRET:
        return RedirectResponse(
            url="/login?error=Google+OAuth+no+est%C3%A1+configurado+a%C3%BAn+o+est%C3%A1s+en+modo+offline.",
            status_code=303,
        )
    resp = RedirectResponse(url=auth_url, status_code=302)
    resp.set_cookie("softfix_oauth_state", state, max_age=300, httponly=True, samesite="lax")
    return resp


@router.get("/auth/google/callback")
async def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    if error or not code:
        return RedirectResponse(url="/login?error=Inicio+con+Google+cancelado.", status_code=303)
    expected_state = request.cookies.get("softfix_oauth_state", "")
    if not expected_state or expected_state != state:
        return RedirectResponse(url="/login?error=Estado+OAuth+inv%C3%A1lido.", status_code=303)

    try:
        profile = await exchange_google_code(code)
    except Exception:
        return RedirectResponse(
            url="/login?error=No+se+pudo+conectar+con+Google+(verifica+tu+conexi%C3%B3n+a+internet).",
            status_code=303,
        )

    sub = profile.get("id", "")
    email = (profile.get("email") or "").lower().strip()
    name = profile.get("name") or email.split("@")[0]

    with get_db() as conn:
        user = conn.execute(
            "SELECT * FROM usuarios WHERE (google_sub = ? OR email = ?) AND activo = 1",
            (sub, email),
        ).fetchone()
        if not user:
            return RedirectResponse(
                url="/login?error=Tu+cuenta+Google+no+est%C3%A1+autorizada+en+SoftFix.",
                status_code=303,
            )
        if not user["google_sub"] and sub:
            conn.execute(
                "UPDATE usuarios SET google_sub = ?, nombre = COALESCE(NULLIF(nombre,''), ?) WHERE id = ?",
                (sub, name, user["id"]),
            )
        user_dict = dict(user)

    resp = RedirectResponse(url="/panel", status_code=303)
    resp.delete_cookie("softfix_oauth_state")
    return _set_auth_cookie(resp, user_dict)


@router.post("/auth/change-password")
async def change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
):
    user = get_optional_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if len(new_password.strip()) < 6:
        return RedirectResponse(
            url="/configuracion?error=La+nueva+contrase%C3%B1a+debe+tener+al+menos+6+caracteres.",
            status_code=303,
        )
    with get_db() as conn:
        row = conn.execute("SELECT password_hash FROM usuarios WHERE id = ?", (user["id"],)).fetchone()
        if not row or not verify_password(current_password, row["password_hash"]):
            return RedirectResponse(
                url="/configuracion?error=La+contrase%C3%B1a+actual+no+coincide.",
                status_code=303,
            )
        conn.execute(
            "UPDATE usuarios SET password_hash = ? WHERE id = ?",
            (hash_password(new_password.strip()), user["id"]),
        )
    return RedirectResponse(url="/configuracion?ok=Contrase%C3%B1a+actualizada+correctamente.", status_code=303)
