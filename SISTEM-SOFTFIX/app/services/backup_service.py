"""Servicio de respaldos transaccionales SQLite (diario, semanal, 15 o 30 días)."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from app import config
from app.database import create_connection, get_db

FRECUENCIA_DIAS = {
    "diario": 1,
    "semanal": 7,
    "quincenal": 15,
    "mensual": 30,
}

MAX_LOCAL_BACKUPS = 30


def perform_backup(tipo: str = "manual", db_path: Path | None = None) -> dict:
    """Ejecuta un respaldo seguro usando la API nativa sqlite3.backup()."""
    source_db = db_path or config.DB_PATH
    config.BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_file = config.BACKUPS_DIR / f"softfix_backup_{stamp}.db"

    src_conn = create_connection(source_db)
    dst_conn = sqlite3.connect(str(dest_file))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    size_bytes = dest_file.stat().st_size if dest_file.exists() else 0
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rel_or_abs = f"backups/{dest_file.name}"

    with get_db(source_db) as conn:
        cfg = conn.execute("SELECT ruta_respaldo_externa FROM configuracion WHERE id = 1").fetchone()
        ext_dir = (cfg["ruta_respaldo_externa"] or "").strip() if cfg else ""
        if ext_dir:
            ext_path = Path(ext_dir)
            if ext_path.exists() and ext_path.is_dir():
                try:
                    shutil.copy2(dest_file, ext_path / dest_file.name)
                except OSError:
                    pass

        conn.execute(
            "INSERT INTO respaldos_log (ruta_archivo, tamano_bytes, tipo, estado) VALUES (?, ?, ?, 'exitoso')",
            (rel_or_abs, size_bytes, tipo),
        )
        conn.execute(
            "UPDATE configuracion SET ultimo_respaldo_en = ? WHERE id = 1",
            (now_str,),
        )

    _prune_old_backups()
    return {
        "ruta": rel_or_abs,
        "tamano_bytes": size_bytes,
        "tipo": tipo,
        "fecha": now_str,
    }


def _prune_old_backups() -> None:
    files = sorted(config.BACKUPS_DIR.glob("softfix_backup_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old_file in files[MAX_LOCAL_BACKUPS:]:
        try:
            old_file.unlink()
        except OSError:
            pass


def check_auto_backup(db_path: Path | None = None) -> dict | None:
    """Verifica si corresponde ejecutar respaldo automático según la frecuencia configurada."""
    with get_db(db_path) as conn:
        row = conn.execute(
            "SELECT frecuencia_respaldo, ultimo_respaldo_en FROM configuracion WHERE id = 1"
        ).fetchone()
        if not row:
            return None
        freq = row["frecuencia_respaldo"] or "diario"
        days = FRECUENCIA_DIAS.get(freq, 1)
        last_str = row["ultimo_respaldo_en"]

    if not last_str:
        return perform_backup(tipo="automatico", db_path=db_path)

    try:
        last_dt = datetime.strptime(last_str, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return perform_backup(tipo="automatico", db_path=db_path)

    if datetime.now() - last_dt >= timedelta(days=days):
        return perform_backup(tipo="automatico", db_path=db_path)
    return None
