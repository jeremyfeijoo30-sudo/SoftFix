"""Rutas de Configuración, Personalización, Respaldos y Acerca de SoftFix."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from app import config
from app.database import get_db, round_money
from app.security import get_optional_user, hash_password
from app.services.backup_service import perform_backup
from app.services.image_service import delete_relative_file, save_logo_image
from app.web import redirect_to_login, render_page

router = APIRouter(tags=["configuracion"])


@router.get("/configuracion")
async def configuracion_page(request: Request, ok: str = "", error: str = ""):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    with get_db() as conn:
        backups = conn.execute(
            "SELECT * FROM respaldos_log ORDER BY id DESC LIMIT 15"
        ).fetchall()
        usuarios = conn.execute(
            "SELECT id, nombre, username, email, rol, activo, creado_en FROM usuarios ORDER BY id ASC"
        ).fetchall()

    return render_page(
        request,
        "configuracion.html",
        {
            "ok": ok,
            "error": error,
            "backups": [dict(b) for b in backups],
            "usuarios": [dict(u) for u in usuarios],
            "google_secret_set": bool(config.GOOGLE_CLIENT_SECRET),
        },
        active_nav="settings",
    )


@router.post("/configuracion/guardar")
async def configuracion_guardar(
    request: Request,
    nombre_taller: str = Form(...),
    direccion: str = Form(...),
    telefono_whatsapp: str = Form(...),
    whatsapp_url: str = Form(...),
    email: str = Form(...),
    ruc_nit: str = Form(""),
    iva_porcentaje: float = Form(15.0),
    aplicar_iva_por_defecto: str = Form("0"),
    tema: str = Form("claro"),
    tamano_letra: str = Form("normal"),
    idioma: str = Form("es"),
    frecuencia_respaldo: str = Form("diario"),
    ruta_respaldo_externa: str = Form(""),
    clausulas_recepcion: str = Form(...),
    acerca_de: str = Form(...),
    google_client_id: str = Form(""),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    if tema not in ("claro", "oscuro"):
        tema = "claro"
    if tamano_letra not in ("pequeno", "normal", "grande"):
        tamano_letra = "normal"
    if idioma not in ("es", "en"):
        idioma = "es"
    if frecuencia_respaldo not in ("diario", "semanal", "quincenal", "mensual"):
        frecuencia_respaldo = "diario"

    iva_val = max(0.0, min(50.0, round_money(iva_porcentaje)))
    aplica_iva = 1 if aplicar_iva_por_defecto in ("1", "on", "true") else 0

    with get_db() as conn:
        conn.execute(
            """
            UPDATE configuracion SET
                nombre_taller = ?,
                direccion = ?,
                telefono_whatsapp = ?,
                whatsapp_url = ?,
                email = ?,
                ruc_nit = ?,
                iva_porcentaje = ?,
                aplicar_iva_por_defecto = ?,
                tema = ?,
                tamano_letra = ?,
                idioma = ?,
                frecuencia_respaldo = ?,
                ruta_respaldo_externa = ?,
                clausulas_recepcion = ?,
                acerca_de = ?,
                google_client_id = ?
            WHERE id = 1
            """,
            (
                nombre_taller.strip(),
                direccion.strip(),
                telefono_whatsapp.strip(),
                whatsapp_url.strip(),
                email.strip(),
                ruc_nit.strip(),
                iva_val,
                aplica_iva,
                tema,
                tamano_letra,
                idioma,
                frecuencia_respaldo,
                ruta_respaldo_externa.strip(),
                clausulas_recepcion.strip(),
                acerca_de.strip(),
                google_client_id.strip(),
            ),
        )
    return RedirectResponse(url="/configuracion?ok=Configuraci%C3%B3n+guardada+correctamente.", status_code=303)


@router.post("/configuracion/preferencias-rapidas")
async def preferencias_rapidas(request: Request):
    """Permite alternar tema o tamaño de letra al instante desde cualquier vista."""
    user = get_optional_user(request)
    if not user:
        return JSONResponse({"ok": False}, status_code=401)
    data = await request.json()
    tema = data.get("tema")
    tamano = data.get("tamano_letra")
    idioma = data.get("idioma")
    with get_db() as conn:
        if tema in ("claro", "oscuro"):
            conn.execute("UPDATE configuracion SET tema = ? WHERE id = 1", (tema,))
        if tamano in ("pequeno", "normal", "grande"):
            conn.execute("UPDATE configuracion SET tamano_letra = ? WHERE id = 1", (tamano,))
        if idioma in ("es", "en"):
            conn.execute("UPDATE configuracion SET idioma = ? WHERE id = 1", (idioma,))
    return {"ok": True}


@router.post("/configuracion/logo")
async def subir_logo(request: Request, logo: UploadFile = File(...)):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    raw = await logo.read()
    if not raw:
        return RedirectResponse(url="/configuracion?error=Archivo+de+logo+vac%C3%ADo.", status_code=303)
    try:
        rel_path = save_logo_image(raw)
    except Exception:
        return RedirectResponse(url="/configuracion?error=Formato+de+imagen+no+v%C3%A1lido.", status_code=303)

    with get_db() as conn:
        old = conn.execute("SELECT ruta_logo FROM configuracion WHERE id = 1").fetchone()
        if old and old["ruta_logo"]:
            delete_relative_file(old["ruta_logo"])
        conn.execute("UPDATE configuracion SET ruta_logo = ? WHERE id = 1", (rel_path,))

    return RedirectResponse(url="/configuracion?ok=Logo+actualizado+correctamente.", status_code=303)


@router.post("/configuracion/respaldo-manual")
async def respaldo_manual(request: Request):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    info = perform_backup(tipo="manual")
    return RedirectResponse(
        url=f"/configuracion?ok=Respaldo+creado:+{info['ruta']}",
        status_code=303,
    )


@router.get("/configuracion/descargar-respaldo")
async def descargar_respaldo(request: Request, archivo: str):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    name = Path(archivo).name
    target = (config.BACKUPS_DIR / name).resolve()
    if not target.exists() or target.parent != config.BACKUPS_DIR.resolve():
        return RedirectResponse(url="/configuracion?error=Respaldo+no+encontrado.", status_code=303)
    return FileResponse(path=str(target), filename=name, media_type="application/octet-stream")


@router.post("/configuracion/usuarios")
async def crear_usuario(
    request: Request,
    nombre: str = Form(...),
    username: str = Form(...),
    email: str = Form(""),
    password: str = Form(...),
    rol: str = Form("tecnico"),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    if user["rol"] != "admin":
        return RedirectResponse(url="/configuracion?error=Solo+administradores+pueden+crear+usuarios.", status_code=303)
    if rol not in ("admin", "tecnico", "recepcion"):
        rol = "tecnico"
    if len(password.strip()) < 6:
        return RedirectResponse(url="/configuracion?error=La+contrase%C3%B1a+debe+tener+m%C3%ADnimo+6+caracteres.", status_code=303)

    try:
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO usuarios (nombre, username, email, password_hash, rol, activo)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (
                    nombre.strip(),
                    username.strip().lower(),
                    email.strip().lower() or None,
                    hash_password(password.strip()),
                    rol,
                ),
            )
    except Exception:
        return RedirectResponse(url="/configuracion?error=El+usuario+o+correo+ya+existe.", status_code=303)
    return RedirectResponse(url="/configuracion?ok=Usuario+agregado+correctamente.", status_code=303)
