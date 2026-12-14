"""Configuración central de SoftFix (compatible con ejecución local offline y futuro despliegue online)."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(env_path: Path) -> None:
    """Carga variables de un archivo .env simple sin requerir dependencias externas."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
BACKUPS_DIR = BASE_DIR / "backups"
UPLOADS_DIR = BASE_DIR / "uploads"
UPLOADS_CONFIG_DIR = UPLOADS_DIR / "config"
UPLOADS_ORDENES_DIR = UPLOADS_DIR / "ordenes"
UPLOADS_INVENTARIO_DIR = UPLOADS_DIR / "inventario"

TEMPLATES_DIR = BASE_DIR / "app" / "templates"
STATIC_DIR = BASE_DIR / "app" / "static"

for directory in (
    DATA_DIR,
    BACKUPS_DIR,
    UPLOADS_CONFIG_DIR,
    UPLOADS_ORDENES_DIR,
    UPLOADS_INVENTARIO_DIR,
):
    directory.mkdir(parents=True, exist_ok=True)


def _get_or_create_secret_key() -> str:
    env_key = os.getenv("SOFTFIX_SECRET_KEY", "").strip()
    if env_key:
        return env_key
    secret_file = DATA_DIR / ".secret_key"
    if secret_file.exists():
        return secret_file.read_text(encoding="utf-8").strip()
    generated = secrets.token_urlsafe(48)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


SOFTFIX_ENV = os.getenv("SOFTFIX_ENV", "local")
SOFTFIX_HOST = os.getenv("SOFTFIX_HOST", "127.0.0.1")
SOFTFIX_PORT = int(os.getenv("SOFTFIX_PORT", "8050"))
SECRET_KEY = _get_or_create_secret_key()

_db_rel = os.getenv("SOFTFIX_DB_PATH", "data/softfix.db")
DB_PATH = Path(_db_rel) if Path(_db_rel).is_absolute() else BASE_DIR / _db_rel
DATABASE_URL = os.getenv("DATABASE_URL", "")

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv(
    "GOOGLE_REDIRECT_URI", f"http://{SOFTFIX_HOST}:{SOFTFIX_PORT}/auth/google/callback"
)

SESSION_COOKIE_NAME = "softfix_session"
SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 7  # 7 días
