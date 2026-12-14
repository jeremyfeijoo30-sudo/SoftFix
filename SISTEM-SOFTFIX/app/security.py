"""Utilidades de autenticación local, sesiones firmadas y flujo Google OAuth 2.0."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, Request, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app import config
from app.database import get_db


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(config.SECRET_KEY, salt="softfix-auth")


def hash_password(password: str) -> str:
    """Genera un hash seguro scrypt con sal aleatoria."""
    salt = secrets.token_hex(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
    )
    return f"scrypt${salt}${derived.hex()}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verifica una contraseña contra su hash scrypt."""
    if not stored_hash or not stored_hash.startswith("scrypt$"):
        return False
    try:
        _, salt, expected_hex = stored_hash.split("$", 2)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt.encode("utf-8"),
            n=16384,
            r=8,
            p=1,
        )
        return hmac.compare_digest(derived.hex(), expected_hex)
    except Exception:
        return False


def create_session_token(user_id: int, username: str, rol: str) -> str:
    return _serializer().dumps({"uid": user_id, "usr": username, "rol": rol})


def decode_session_token(token: str) -> dict[str, Any] | None:
    try:
        data = _serializer().loads(token, max_age=config.SESSION_MAX_AGE_SECONDS)
        if isinstance(data, dict) and "uid" in data:
            return data
        return None
    except (BadSignature, SignatureExpired):
        return None


def get_optional_user(request: Request) -> dict[str, Any] | None:
    """Obtiene el usuario autenticado desde la cookie de sesión si es válida."""
    token = request.cookies.get(config.SESSION_COOKIE_NAME)
    if not token:
        return None
    payload = decode_session_token(token)
    if not payload:
        return None
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, nombre, username, email, rol, activo FROM usuarios WHERE id = ? AND activo = 1",
            (payload["uid"],),
        ).fetchone()
        return dict(row) if row else None


def require_user(request: Request) -> dict[str, Any]:
    """Exige usuario autenticado; lanza 401 si no hay sesión."""
    user = get_optional_user(request)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sesión requerida")
    return user


def get_google_client_id() -> str:
    if config.GOOGLE_CLIENT_ID:
        return config.GOOGLE_CLIENT_ID
    with get_db() as conn:
        row = conn.execute("SELECT google_client_id FROM configuracion WHERE id = 1").fetchone()
        return (row["google_client_id"] or "").strip() if row else ""


def build_google_auth_url(state: str) -> str | None:
    """Construye la URL de autorización de Google OAuth 2.0 si está configurado."""
    client_id = get_google_client_id()
    if not client_id:
        return None
    params = {
        "client_id": client_id,
        "redirect_uri": config.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"


async def exchange_google_code(code: str) -> dict[str, Any]:
    """Intercambia el código OAuth por el perfil de usuario Google (requiere internet)."""
    client_id = get_google_client_id()
    client_secret = config.GOOGLE_CLIENT_SECRET
    if not client_id or not client_secret:
        raise RuntimeError("Falta configurar GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET en .env")

    async with httpx.AsyncClient(timeout=10.0) as client:
        token_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": config.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        token_resp.raise_for_status()
        tokens = token_resp.json()
        access_token = tokens.get("access_token")
        if not access_token:
            raise RuntimeError("Google no devolvió access_token")

        userinfo_resp = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        userinfo_resp.raise_for_status()
        return userinfo_resp.json()
