"""Rutas de Órdenes de Servicio, Dashboard, Galería, Comprobantes y PDF."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse, Response

from app.database import get_db, round_money
from app.security import get_optional_user
from app.services.image_service import delete_relative_file, save_order_image
from app.services.orden_service import (
    generate_order_code,
    get_or_open_cash_session,
    recalculate_order_totals,
)
from app.services.pdf_service import build_order_pdf_a4, build_order_pdf_ticket
from app.web import get_app_config, redirect_to_login, render_page

router = APIRouter(tags=["ordenes"])

ESTADOS_ORDEN = [
    "Recibido",
    "En Diagnóstico",
    "Esperando Repuesto",
    "En Reparación",
    "Listo para Entrega",
    "Entregado",
    "Sin Reparación",
]

TIPOS_DISPOSITIVO = [
    "Laptop",
    "CPU/Torre",
    "Pantalla/Monitor",
    "Impresora",
    "Todo-en-Uno",
    "Otro",
]

METODOS_PAGO = [
    "Efectivo",
    "Transferencia/Depósito",
    "QR (Deuna/Ahorita)",
    "Tarjeta",
]


def _query_orders(q: str = "", estado: str = "") -> list[dict]:
    sql = """
        SELECT
            o.*,
            c.nombre_completo AS cliente_nombre,
            c.telefono AS cliente_telefono,
            u.nombre AS tecnico_nombre,
            (SELECT oi.ruta_miniatura FROM orden_imagenes oi WHERE oi.orden_id = o.id ORDER BY oi.id ASC LIMIT 1) AS miniatura
        FROM ordenes_servicio o
        JOIN clientes c ON c.id = o.cliente_id
        LEFT JOIN usuarios u ON u.id = o.tecnico_id
        WHERE 1 = 1
    """
    params: list = []
    if q.strip():
        like = f"%{q.strip()}%"
        sql += """
            AND (
                o.codigo LIKE ?
                OR c.nombre_completo LIKE ?
                OR c.telefono LIKE ?
                OR o.numero_serie LIKE ?
                OR o.estado LIKE ?
                OR o.marca LIKE ?
                OR o.modelo LIKE ?
            )
        """
        params.extend([like, like, like, like, like, like, like])
    if estado.strip():
        sql += " AND o.estado = ?"
        params.append(estado.strip())

    sql += " ORDER BY CASE WHEN o.prioridad = 'Urgente' AND o.estado NOT IN ('Entregado','Sin Reparación') THEN 0 ELSE 1 END, o.id DESC LIMIT 200"
    with get_db() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


@router.get("/panel")
async def dashboard(request: Request, q: str = "", estado: str = ""):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    ordenes = _query_orders(q=q, estado=estado)
    with get_db() as conn:
        stats = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN estado NOT IN ('Entregado', 'Sin Reparación') THEN 1 ELSE 0 END) AS activas,
                SUM(CASE WHEN estado = 'Listo para Entrega' THEN 1 ELSE 0 END) AS listas,
                SUM(CASE WHEN prioridad = 'Urgente' AND estado NOT IN ('Entregado', 'Sin Reparación') THEN 1 ELSE 0 END) AS urgentes
            FROM ordenes_servicio
            """
        ).fetchone()
        stock_bajo = conn.execute(
            "SELECT COUNT(*) AS c FROM repuestos WHERE activo = 1 AND stock_actual <= stock_minimo"
        ).fetchone()["c"]

    return render_page(
        request,
        "dashboard.html",
        {
            "ordenes": ordenes,
            "q": q,
            "estado_filtro": estado,
            "estados": ESTADOS_ORDEN,
            "stats": dict(stats) if stats else {},
            "stock_bajo": stock_bajo,
        },
        active_nav="dashboard",
    )


@router.get("/api/ordenes/buscar")
async def api_buscar_ordenes(request: Request, q: str = "", estado: str = ""):
    if not get_optional_user(request):
        return JSONResponse({"error": "No autorizado"}, status_code=401)
    return {"ordenes": _query_orders(q=q, estado=estado)}


@router.get("/api/clientes/buscar")
async def api_buscar_clientes(request: Request, q: str = ""):
    if not get_optional_user(request):
        return JSONResponse({"error": "No autorizado"}, status_code=401)
    if len(q.strip()) < 2:
        return {"clientes": []}
    like = f"%{q.strip()}%"
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, nombre_completo, telefono, documento, email
            FROM clientes
            WHERE nombre_completo LIKE ? OR telefono LIKE ? OR documento LIKE ?
            ORDER BY id DESC LIMIT 8
            """,
            (like, like, like),
        ).fetchall()
        return {"clientes": [dict(r) for r in rows]}


@router.get("/ordenes/nueva")
async def nueva_orden_page(request: Request, error: str = ""):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    with get_db() as conn:
        tecnicos = conn.execute(
            "SELECT id, nombre, rol FROM usuarios WHERE activo = 1 ORDER BY id ASC"
        ).fetchall()
    return render_page(
        request,
        "nueva_orden.html",
        {
            "error": error,
            "tecnicos": [dict(t) for t in tecnicos],
            "tipos": TIPOS_DISPOSITIVO,
            "estados": ESTADOS_ORDEN,
            "metodos": METODOS_PAGO,
        },
        active_nav="new_order",
    )


@router.post("/ordenes/nueva")
async def crear_orden(
    request: Request,
    cliente_id: str = Form(""),
    cliente_nombre: str = Form(...),
    cliente_telefono: str = Form(...),
    cliente_documento: str = Form(""),
    cliente_email: str = Form(""),
    tipo_dispositivo: str = Form(...),
    marca: str = Form(...),
    modelo: str = Form(...),
    numero_serie: str = Form(""),
    sin_serie: str = Form("0"),
    accesorios: str = Form(""),
    falla_reportada: str = Form(...),
    estado_fisico: str = Form(...),
    pin_contrasena: str = Form(""),
    tecnico_id: str = Form(""),
    prioridad: str = Form("Normal"),
    estado: str = Form("Recibido"),
    mano_obra: float = Form(0.0),
    incluye_iva: str = Form("1"),
    abono_inicial: float = Form(0.0),
    metodo_abono: str = Form("Efectivo"),
    diagnostico_tecnico: str = Form(""),
    proceso_realizado: str = Form(""),
    fotos: list[UploadFile] = File(default=[]),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    is_sin_serie = sin_serie in ("1", "on", "true")
    serie_final = "Ilegible/Sin serie" if is_sin_serie else numero_serie.strip()

    # Validación de campos obligatorios (*)
    valid_photos: list[bytes] = []
    for f in fotos:
        if f and f.filename:
            data = await f.read()
            if data:
                valid_photos.append(data)

    if (
        not cliente_nombre.strip()
        or not cliente_telefono.strip()
        or tipo_dispositivo not in TIPOS_DISPOSITIVO
        or not marca.strip()
        or not modelo.strip()
        or not serie_final
        or not falla_reportada.strip()
        or not estado_fisico.strip()
        or estado not in ESTADOS_ORDEN
        or not valid_photos
    ):
        msg = "Completa todos los campos obligatorios (*) y adjunta al menos una fotografía del equipo."
        return RedirectResponse(url=f"/ordenes/nueva?error={msg.replace(' ', '+')}", status_code=303)

    if prioridad not in ("Normal", "Urgente"):
        prioridad = "Normal"
    if metodo_abono not in METODOS_PAGO:
        metodo_abono = "Efectivo"

    mano_obra_val = max(0.0, round_money(mano_obra))
    abono_val = max(0.0, round_money(abono_inicial))
    aplica_iva_val = 1 if incluye_iva in ("1", "on", "true") else 0
    tec_id = int(tecnico_id) if tecnico_id.strip().isdigit() else user["id"]

    cfg = get_app_config()
    iva_pct = round_money(cfg.get("iva_porcentaje", 15.0))

    with get_db() as conn:
        cid = int(cliente_id) if cliente_id.strip().isdigit() else None
        if cid:
            exists = conn.execute("SELECT id FROM clientes WHERE id = ?", (cid,)).fetchone()
            if not exists:
                cid = None
        if not cid:
            cur_c = conn.execute(
                """
                INSERT INTO clientes (nombre_completo, telefono, documento, email)
                VALUES (?, ?, ?, ?)
                """,
                (
                    cliente_nombre.strip(),
                    cliente_telefono.strip(),
                    cliente_documento.strip(),
                    cliente_email.strip(),
                ),
            )
            cid = int(cur_c.lastrowid)

        temp_code = "ORD-TMP"
        cur_o = conn.execute(
            """
            INSERT INTO ordenes_servicio (
                codigo, cliente_id, tecnico_id, tipo_dispositivo, marca, modelo,
                numero_serie, sin_serie, accesorios, falla_reportada, estado_fisico,
                pin_contrasena, prioridad, estado, mano_obra, incluye_iva, iva_porcentaje,
                abono_inicial, diagnostico_tecnico, proceso_realizado
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                temp_code,
                cid,
                tec_id,
                tipo_dispositivo,
                marca.strip(),
                modelo.strip(),
                serie_final,
                1 if is_sin_serie else 0,
                accesorios.strip(),
                falla_reportada.strip(),
                estado_fisico.strip(),
                pin_contrasena.strip(),
                prioridad,
                estado,
                mano_obra_val,
                aplica_iva_val,
                iva_pct,
                abono_val,
                diagnostico_tecnico.strip(),
                proceso_realizado.strip(),
            ),
        )
        orden_id = int(cur_o.lastrowid)
        codigo = generate_order_code(conn, orden_id)
        conn.execute("UPDATE ordenes_servicio SET codigo = ? WHERE id = ?", (codigo, orden_id))

        for raw_img in valid_photos:
            rel_full, rel_thumb = save_order_image(orden_id, raw_img)
            conn.execute(
                """
                INSERT INTO orden_imagenes (orden_id, etapa, ruta_relativa, ruta_miniatura, descripcion)
                VALUES (?, 'recepcion', ?, ?, 'Evidencia de recepción')
                """,
                (orden_id, rel_full, rel_thumb),
            )

        if abono_val > 0:
            sesion_id = get_or_open_cash_session(conn, user["id"])
            conn.execute(
                """
                INSERT INTO movimientos_caja (
                    sesion_id, orden_id, tipo, concepto, metodo_pago, monto, usuario_id
                ) VALUES (?, ?, 'ingreso', ?, ?, ?, ?)
                """,
                (
                    sesion_id,
                    orden_id,
                    f"Abono inicial {codigo} ({cliente_nombre.strip()})",
                    metodo_abono,
                    abono_val,
                    user["id"],
                ),
            )

        recalculate_order_totals(conn, orden_id)
        conn.execute(
            """
            INSERT INTO orden_historial (orden_id, usuario_id, accion, estado_anterior, estado_nuevo, detalle)
            VALUES (?, ?, 'Creación de orden', NULL, ?, ?)
            """,
            (orden_id, user["id"], estado, f"Orden {codigo} ingresada con {len(valid_photos)} foto(s)."),
        )

    return RedirectResponse(url=f"/ordenes/{orden_id}?recien_creada=1", status_code=303)


def _load_order_bundle(orden_id: int) -> dict | None:
    with get_db() as conn:
        orden = conn.execute(
            """
            SELECT o.*,
                   c.nombre_completo AS cliente_nombre,
                   c.telefono AS cliente_telefono,
                   c.documento AS cliente_documento,
                   c.email AS cliente_email,
                   u.nombre AS tecnico_nombre
            FROM ordenes_servicio o
            JOIN clientes c ON c.id = o.cliente_id
            LEFT JOIN usuarios u ON u.id = o.tecnico_id
            WHERE o.id = ?
            """,
            (orden_id,),
        ).fetchone()
        if not orden:
            return None

        imagenes = conn.execute(
            "SELECT * FROM orden_imagenes WHERE orden_id = ? ORDER BY id ASC",
            (orden_id,),
        ).fetchall()
        repuestos_usados = conn.execute(
            """
            SELECT orp.*, r.sku, pl.nombre_tienda AS proveedor_nombre
            FROM orden_repuestos orp
            LEFT JOIN repuestos r ON r.id = orp.repuesto_id
            LEFT JOIN proveedores_loja pl ON pl.id = orp.proveedor_id
            WHERE orp.orden_id = ?
            ORDER BY orp.id ASC
            """,
            (orden_id,),
        ).fetchall()
        pagos = conn.execute(
            "SELECT * FROM movimientos_caja WHERE orden_id = ? ORDER BY id DESC",
            (orden_id,),
        ).fetchall()
        historial = conn.execute(
            """
            SELECT h.*, u.nombre AS usuario_nombre
            FROM orden_historial h
            LEFT JOIN usuarios u ON u.id = h.usuario_id
            WHERE h.orden_id = ?
            ORDER BY h.id DESC
            """,
            (orden_id,),
        ).fetchall()
        catalogo_repuestos = conn.execute(
            "SELECT id, sku, nombre, categoria, stock_actual, precio_costo, precio_venta FROM repuestos WHERE activo = 1 ORDER BY nombre ASC"
        ).fetchall()
        proveedores_loja = conn.execute(
            "SELECT id, nombre_tienda FROM proveedores_loja ORDER BY nombre_tienda ASC"
        ).fetchall()
        tecnicos = conn.execute(
            "SELECT id, nombre FROM usuarios WHERE activo = 1 ORDER BY id ASC"
        ).fetchall()

    return {
        "orden": dict(orden),
        "imagenes": [dict(i) for i in imagenes],
        "repuestos_usados": [dict(r) for r in repuestos_usados],
        "pagos": [dict(p) for p in pagos],
        "historial": [dict(h) for h in historial],
        "catalogo_repuestos": [dict(c) for c in catalogo_repuestos],
        "proveedores_loja": [dict(p) for p in proveedores_loja],
        "tecnicos": [dict(t) for t in tecnicos],
    }


@router.get("/ordenes/{orden_id}")
async def ver_orden(
    request: Request,
    orden_id: int,
    recien_creada: int = 0,
    ok: str = "",
    error: str = "",
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    bundle = _load_order_bundle(orden_id)
    if not bundle:
        return RedirectResponse(url="/panel", status_code=303)

    bundle.update(
        {
            "recien_creada": recien_creada == 1,
            "ok": ok,
            "error": error,
            "estados": ESTADOS_ORDEN,
            "tipos": TIPOS_DISPOSITIVO,
            "metodos": METODOS_PAGO,
        }
    )
    return render_page(request, "orden_detalle.html", bundle, active_nav="dashboard")


@router.post("/ordenes/{orden_id}/editar")
async def editar_orden(
    request: Request,
    orden_id: int,
    cliente_nombre: str = Form(...),
    cliente_telefono: str = Form(...),
    cliente_documento: str = Form(""),
    cliente_email: str = Form(""),
    tipo_dispositivo: str = Form(...),
    marca: str = Form(...),
    modelo: str = Form(...),
    numero_serie: str = Form(...),
    accesorios: str = Form(""),
    falla_reportada: str = Form(...),
    estado_fisico: str = Form(...),
    pin_contrasena: str = Form(""),
    tecnico_id: str = Form(""),
    prioridad: str = Form("Normal"),
    estado: str = Form(...),
    mano_obra: float = Form(0.0),
    incluye_iva: str = Form("0"),
    diagnostico_tecnico: str = Form(""),
    proceso_realizado: str = Form(""),
    notas_internas: str = Form(""),
    eliminar_fotos: list[str] = Form(default=[]),
    reembolsar_abono: str = Form("0"),
    metodo_reembolso: str = Form("Efectivo"),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    if estado not in ESTADOS_ORDEN or tipo_dispositivo not in TIPOS_DISPOSITIVO:
        return RedirectResponse(url=f"/ordenes/{orden_id}?error=Datos+inv%C3%A1lidos.", status_code=303)

    mano_obra_val = max(0.0, round_money(mano_obra))
    aplica_iva_val = 1 if incluye_iva in ("1", "on", "true") else 0
    tec_id = int(tecnico_id) if tecnico_id.strip().isdigit() else None
    photo_ids_to_delete = [int(pid) for pid in eliminar_fotos if str(pid).strip().isdigit()]

    with get_db() as conn:
        prev = conn.execute("SELECT * FROM ordenes_servicio WHERE id = ?", (orden_id,)).fetchone()
        if not prev:
            return RedirectResponse(url="/panel", status_code=303)

        conn.execute(
            """
            UPDATE clientes SET nombre_completo = ?, telefono = ?, documento = ?, email = ?
            WHERE id = ?
            """,
            (
                cliente_nombre.strip(),
                cliente_telefono.strip(),
                cliente_documento.strip(),
                cliente_email.strip(),
                prev["cliente_id"],
            ),
        )

        fecha_entrega = prev["fecha_entrega"]
        if estado == "Entregado" and not fecha_entrega:
            conn.execute(
                "UPDATE ordenes_servicio SET fecha_entrega = datetime('now', 'localtime') WHERE id = ?",
                (orden_id,),
            )

        conn.execute(
            """
            UPDATE ordenes_servicio SET
                tecnico_id = ?, tipo_dispositivo = ?, marca = ?, modelo = ?,
                numero_serie = ?, accesorios = ?, falla_reportada = ?, estado_fisico = ?,
                pin_contrasena = ?, prioridad = ?, estado = ?, mano_obra = ?,
                incluye_iva = ?, diagnostico_tecnico = ?, proceso_realizado = ?, notas_internas = ?,
                actualizado_en = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (
                tec_id,
                tipo_dispositivo,
                marca.strip(),
                modelo.strip(),
                numero_serie.strip(),
                accesorios.strip(),
                falla_reportada.strip(),
                estado_fisico.strip(),
                pin_contrasena.strip(),
                prioridad if prioridad in ("Normal", "Urgente") else "Normal",
                estado,
                mano_obra_val,
                aplica_iva_val,
                diagnostico_tecnico.strip(),
                proceso_realizado.strip(),
                notas_internas.strip(),
                orden_id,
            ),
        )

        deleted_photos = 0
        for img_id in photo_ids_to_delete:
            img_row = conn.execute(
                "SELECT id, ruta_relativa, ruta_miniatura FROM orden_imagenes WHERE id = ? AND orden_id = ?",
                (img_id, orden_id),
            ).fetchone()
            if img_row:
                delete_relative_file(img_row["ruta_relativa"])
                delete_relative_file(img_row["ruta_miniatura"])
                conn.execute("DELETE FROM orden_imagenes WHERE id = ?", (img_id,))
                deleted_photos += 1

        # Reembolso automático si pasa a Sin Reparación y se solicita devolver el abono
        if estado == "Sin Reparación" and reembolsar_abono in ("1", "on", "true") and float(prev["total_pagado"]) > 0:
            sesion_id = get_or_open_cash_session(conn, user["id"])
            metodo_r = metodo_reembolso if metodo_reembolso in METODOS_PAGO else "Efectivo"
            conn.execute(
                """
                INSERT INTO movimientos_caja (
                    sesion_id, orden_id, tipo, concepto, metodo_pago, monto, usuario_id
                ) VALUES (?, ?, 'reembolso', ?, ?, ?, ?)
                """,
                (
                    sesion_id,
                    orden_id,
                    f"Reembolso por Sin Reparación {prev['codigo']}",
                    metodo_r,
                    round_money(prev["total_pagado"]),
                    user["id"],
                ),
            )

        recalculate_order_totals(conn, orden_id)
        detalle_upd = f"Mano de obra: ${mano_obra_val:.2f}. Diagnóstico y proceso actualizados."
        if deleted_photos > 0:
            detalle_upd += f" Se eliminaron {deleted_photos} fotografía(s)."
        conn.execute(
            """
            INSERT INTO orden_historial (orden_id, usuario_id, accion, estado_anterior, estado_nuevo, detalle)
            VALUES (?, ?, 'Actualización de orden', ?, ?, ?)
            """,
            (
                orden_id,
                user["id"],
                prev["estado"],
                estado,
                detalle_upd,
            ),
        )

    return RedirectResponse(url=f"/ordenes/{orden_id}?ok=Orden+actualizada+correctamente.", status_code=303)


@router.post("/ordenes/{orden_id}/fotos")
async def subir_fotos_orden(
    request: Request,
    orden_id: int,
    etapa: str = Form("diagnostico"),
    descripcion: str = Form(""),
    fotos: list[UploadFile] = File(default=[]),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    if etapa not in ("recepcion", "diagnostico", "reparado"):
        etapa = "diagnostico"

    count = 0
    with get_db() as conn:
        if not conn.execute("SELECT 1 FROM ordenes_servicio WHERE id = ?", (orden_id,)).fetchone():
            return RedirectResponse(url="/panel", status_code=303)
        for f in fotos:
            if f and f.filename:
                raw = await f.read()
                if not raw:
                    continue
                rel_full, rel_thumb = save_order_image(orden_id, raw)
                conn.execute(
                    """
                    INSERT INTO orden_imagenes (orden_id, etapa, ruta_relativa, ruta_miniatura, descripcion)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (orden_id, etapa, rel_full, rel_thumb, descripcion.strip() or f"Foto ({etapa})"),
                )
                count += 1
        if count > 0:
            conn.execute(
                """
                INSERT INTO orden_historial (orden_id, usuario_id, accion, detalle)
                VALUES (?, ?, 'Evidencia fotográfica', ?)
                """,
                (orden_id, user["id"], f"Se agregaron {count} foto(s) en etapa {etapa}."),
            )

    return RedirectResponse(url=f"/ordenes/{orden_id}?ok=Se+subieron+{count}+fotograf%C3%ADa(s).", status_code=303)


@router.post("/ordenes/{orden_id}/fotos/{imagen_id}/eliminar")
async def eliminar_foto_orden(request: Request, orden_id: int, imagen_id: int):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    with get_db() as conn:
        img_row = conn.execute(
            "SELECT * FROM orden_imagenes WHERE id = ? AND orden_id = ?",
            (imagen_id, orden_id),
        ).fetchone()
        if not img_row:
            return RedirectResponse(url=f"/ordenes/{orden_id}?error=Fotograf%C3%ADa+no+encontrada.", status_code=303)

        delete_relative_file(img_row["ruta_relativa"])
        delete_relative_file(img_row["ruta_miniatura"])
        conn.execute("DELETE FROM orden_imagenes WHERE id = ?", (imagen_id,))
        conn.execute(
            """
            INSERT INTO orden_historial (orden_id, usuario_id, accion, detalle)
            VALUES (?, ?, 'Eliminación de fotografía', ?)
            """,
            (orden_id, user["id"], f"Se eliminó fotografía ({img_row['etapa']})."),
        )

    return RedirectResponse(url=f"/ordenes/{orden_id}?ok=Fotograf%C3%ADa+eliminada+correctamente.", status_code=303)


@router.post("/ordenes/{orden_id}/cobrar")
async def cobrar_orden(
    request: Request,
    orden_id: int,
    monto: float = Form(...),
    metodo_pago: str = Form("Efectivo"),
    concepto: str = Form("Pago / Abono de orden"),
    marcar_entregado: str = Form("0"),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    monto_val = round_money(monto)
    if monto_val <= 0:
        return RedirectResponse(url=f"/ordenes/{orden_id}?error=El+monto+debe+ser+mayor+a+0.", status_code=303)
    if metodo_pago not in METODOS_PAGO:
        metodo_pago = "Efectivo"

    with get_db() as conn:
        orden = conn.execute("SELECT codigo, estado FROM ordenes_servicio WHERE id = ?", (orden_id,)).fetchone()
        if not orden:
            return RedirectResponse(url="/panel", status_code=303)

        sesion_id = get_or_open_cash_session(conn, user["id"])
        conn.execute(
            """
            INSERT INTO movimientos_caja (
                sesion_id, orden_id, tipo, concepto, metodo_pago, monto, usuario_id
            ) VALUES (?, ?, 'ingreso', ?, ?, ?, ?)
            """,
            (
                sesion_id,
                orden_id,
                f"{concepto.strip()} {orden['codigo']}",
                metodo_pago,
                monto_val,
                user["id"],
            ),
        )
        if marcar_entregado in ("1", "on", "true"):
            conn.execute(
                "UPDATE ordenes_servicio SET estado = 'Entregado', fecha_entrega = datetime('now', 'localtime') WHERE id = ?",
                (orden_id,),
            )
        recalculate_order_totals(conn, orden_id)
        conn.execute(
            """
            INSERT INTO orden_historial (orden_id, usuario_id, accion, estado_anterior, estado_nuevo, detalle)
            VALUES (?, ?, 'Registro de pago', ?, ?, ?)
            """,
            (
                orden_id,
                user["id"],
                orden["estado"],
                "Entregado" if marcar_entregado in ("1", "on", "true") else orden["estado"],
                f"Cobro de ${monto_val:.2f} por {metodo_pago}.",
            ),
        )

    return RedirectResponse(url=f"/ordenes/{orden_id}?ok=Pago+registrado+en+caja.", status_code=303)


@router.post("/ordenes/{orden_id}/repuestos/agregar")
async def agregar_repuesto_orden(
    request: Request,
    orden_id: int,
    repuesto_id: str = Form(""),
    proveedor_id: str = Form(""),
    descripcion_manual: str = Form(""),
    cantidad: int = Form(1),
    precio_costo_manual: float = Form(0.0),
    precio_venta_manual: float = Form(0.0),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    if cantidad < 1:
        return RedirectResponse(url=f"/ordenes/{orden_id}?error=Cantidad+inv%C3%A1lida.", status_code=303)

    with get_db() as conn:
        orden = conn.execute("SELECT id, codigo FROM ordenes_servicio WHERE id = ?", (orden_id,)).fetchone()
        if not orden:
            return RedirectResponse(url="/panel", status_code=303)

        rid = int(repuesto_id) if repuesto_id.strip().isdigit() else None
        pid = int(proveedor_id) if proveedor_id.strip().isdigit() else None

        if rid:
            rep = conn.execute("SELECT * FROM repuestos WHERE id = ? AND activo = 1", (rid,)).fetchone()
            if not rep:
                return RedirectResponse(url=f"/ordenes/{orden_id}?error=Repuesto+no+encontrado.", status_code=303)
            if int(rep["stock_actual"]) < cantidad:
                return RedirectResponse(
                    url=f"/ordenes/{orden_id}?error=Stock+insuficiente+para+{rep['nombre']}+(disponible:+{rep['stock_actual']}).",
                    status_code=303,
                )
            desc = rep["nombre"]
            costo_u = round_money(rep["precio_costo"])
            venta_u = round_money(rep["precio_venta"])
            subtotal = round_money(venta_u * cantidad)

            conn.execute(
                "UPDATE repuestos SET stock_actual = stock_actual - ? WHERE id = ?",
                (cantidad, rid),
            )
            conn.execute(
                """
                INSERT INTO movimientos_inventario (
                    repuesto_id, tipo, cantidad, costo_unitario, orden_id, motivo, usuario_id
                ) VALUES (?, 'uso_orden', ?, ?, ?, ?, ?)
                """,
                (rid, cantidad, costo_u, orden_id, f"Asignado a {orden['codigo']}", user["id"]),
            )
        else:
            if not descripcion_manual.strip():
                return RedirectResponse(
                    url=f"/ordenes/{orden_id}?error=Selecciona+un+repuesto+del+inventario+o+escribe+la+descripci%C3%B3n+externa.",
                    status_code=303,
                )
            desc = descripcion_manual.strip()
            costo_u = max(0.0, round_money(precio_costo_manual))
            venta_u = max(0.0, round_money(precio_venta_manual))
            subtotal = round_money(venta_u * cantidad)

        conn.execute(
            """
            INSERT INTO orden_repuestos (
                orden_id, repuesto_id, proveedor_id, descripcion, cantidad,
                precio_costo_unitario, precio_venta_unitario, subtotal, devuelto
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (orden_id, rid, pid, desc, cantidad, costo_u, venta_u, subtotal),
        )
        recalculate_order_totals(conn, orden_id)
        conn.execute(
            """
            INSERT INTO orden_historial (orden_id, usuario_id, accion, detalle)
            VALUES (?, ?, 'Repuesto asignado', ?)
            """,
            (orden_id, user["id"], f"{cantidad}x {desc} (${subtotal:.2f})"),
        )

    return RedirectResponse(url=f"/ordenes/{orden_id}?ok=Repuesto+agregado+a+la+orden.", status_code=303)


@router.post("/ordenes/{orden_id}/repuestos/{item_id}/devolver")
async def devolver_repuesto_orden(request: Request, orden_id: int, item_id: int):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    with get_db() as conn:
        item = conn.execute(
            "SELECT * FROM orden_repuestos WHERE id = ? AND orden_id = ? AND devuelto = 0",
            (item_id, orden_id),
        ).fetchone()
        if not item:
            return RedirectResponse(url=f"/ordenes/{orden_id}?error=Ítem+ya+devuelto+o+no+encontrado.", status_code=303)

        conn.execute("UPDATE orden_repuestos SET devuelto = 1 WHERE id = ?", (item_id,))
        if item["repuesto_id"]:
            conn.execute(
                "UPDATE repuestos SET stock_actual = stock_actual + ? WHERE id = ?",
                (item["cantidad"], item["repuesto_id"]),
            )
            conn.execute(
                """
                INSERT INTO movimientos_inventario (
                    repuesto_id, tipo, cantidad, costo_unitario, orden_id, motivo, usuario_id
                ) VALUES (?, 'devolucion_orden', ?, ?, ?, 'Devuelto desde orden', ?)
                """,
                (item["repuesto_id"], item["cantidad"], item["precio_costo_unitario"], orden_id, user["id"]),
            )
        recalculate_order_totals(conn, orden_id)
        conn.execute(
            """
            INSERT INTO orden_historial (orden_id, usuario_id, accion, detalle)
            VALUES (?, ?, 'Devolución de repuesto', ?)
            """,
            (orden_id, user["id"], f"Retirado {item['cantidad']}x {item['descripcion']}"),
        )

    return RedirectResponse(url=f"/ordenes/{orden_id}?ok=Repuesto+retirado+y+reintegrado.", status_code=303)


@router.get("/ordenes/{orden_id}/imprimir")
async def imprimir_orden(request: Request, orden_id: int, formato: str = "a4"):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    bundle = _load_order_bundle(orden_id)
    if not bundle:
        return RedirectResponse(url="/panel", status_code=303)
    repuestos_activos = [r for r in bundle["repuestos_usados"] if not r["devuelto"]]
    tpl = "print/orden_ticket.html" if formato == "ticket" else "print/orden_a4.html"
    return render_page(
        request,
        tpl,
        {"orden": bundle["orden"], "repuestos": repuestos_activos},
    )


@router.get("/ordenes/{orden_id}/pdf")
async def descargar_pdf_orden(request: Request, orden_id: int, formato: str = "a4"):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    bundle = _load_order_bundle(orden_id)
    if not bundle:
        return RedirectResponse(url="/panel", status_code=303)
    cfg = get_app_config()
    repuestos_activos = [r for r in bundle["repuestos_usados"] if not r["devuelto"]]
    if formato == "ticket":
        pdf_bytes = build_order_pdf_ticket(cfg, bundle["orden"], repuestos_activos)
        fname = f"{bundle['orden']['codigo']}_ticket_80mm.pdf"
    else:
        pdf_bytes = build_order_pdf_a4(cfg, bundle["orden"], repuestos_activos)
        fname = f"{bundle['orden']['codigo']}_comprobante.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
