"""Rutas de Control de Inventario, Venta Directa y Guía de Repuestos en Loja."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse

from app.database import get_db, round_money
from app.security import get_optional_user
from app.services.image_service import save_inventory_image
from app.services.orden_service import get_or_open_cash_session
from app.web import get_app_config, redirect_to_login, render_page

router = APIRouter(tags=["inventario"])

CATEGORIAS_REPUESTO = [
    "Pantallas",
    "Baterías",
    "Discos SSD/RAM",
    "Tintas/Tóner",
    "Teclados",
    "Conectores",
    "Insumos",
    "Otros",
]

METODOS_PAGO = [
    "Efectivo",
    "Transferencia/Depósito",
    "QR (Deuna/Ahorita)",
    "Tarjeta",
]


@router.get("/inventario")
async def inventario_page(
    request: Request,
    q: str = "",
    categoria: str = "",
    solo_bajo: int = 0,
    ok: str = "",
    error: str = "",
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    sql = "SELECT * FROM repuestos WHERE activo = 1"
    params: list = []
    if q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (sku LIKE ? OR nombre LIKE ? OR compatibilidad LIKE ?)"
        params.extend([like, like, like])
    if categoria.strip():
        sql += " AND categoria = ?"
        params.append(categoria.strip())
    if solo_bajo:
        sql += " AND stock_actual <= stock_minimo"
    sql += " ORDER BY (stock_actual <= stock_minimo) DESC, nombre ASC"

    with get_db() as conn:
        repuestos = [dict(r) for r in conn.execute(sql, params).fetchall()]
        movimientos = [
            dict(m)
            for m in conn.execute(
                """
                SELECT mi.*, r.sku, r.nombre AS repuesto_nombre, u.nombre AS usuario_nombre
                FROM movimientos_inventario mi
                JOIN repuestos r ON r.id = mi.repuesto_id
                LEFT JOIN usuarios u ON u.id = mi.usuario_id
                ORDER BY mi.id DESC LIMIT 25
                """
            ).fetchall()
        ]
        proveedores = [
            dict(p)
            for p in conn.execute("SELECT * FROM proveedores_loja ORDER BY id ASC").fetchall()
        ]
        precios_loja = [
            dict(pr)
            for pr in conn.execute(
                """
                SELECT pr.*, pl.nombre_tienda
                FROM precios_referenciales_loja pr
                LEFT JOIN proveedores_loja pl ON pl.id = pr.proveedor_id
                ORDER BY pr.categoria ASC, pr.nombre_repuesto ASC
                """
            ).fetchall()
        ]
        stock_bajo_count = conn.execute(
            "SELECT COUNT(*) AS c FROM repuestos WHERE activo = 1 AND stock_actual <= stock_minimo"
        ).fetchone()["c"]

    return render_page(
        request,
        "inventario.html",
        {
            "repuestos": repuestos,
            "movimientos": movimientos,
            "proveedores": proveedores,
            "precios_loja": precios_loja,
            "categorias": CATEGORIAS_REPUESTO,
            "metodos": METODOS_PAGO,
            "q": q,
            "categoria_filtro": categoria,
            "solo_bajo": solo_bajo,
            "stock_bajo_count": stock_bajo_count,
            "ok": ok,
            "error": error,
        },
        active_nav="inventory",
    )


@router.post("/inventario/repuestos/crear")
async def crear_repuesto(
    request: Request,
    sku: str = Form(...),
    nombre: str = Form(...),
    categoria: str = Form(...),
    compatibilidad: str = Form(""),
    stock_actual: int = Form(0),
    stock_minimo: int = Form(1),
    precio_costo: float = Form(0.0),
    precio_venta: float = Form(0.0),
    foto: UploadFile | None = File(default=None),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    if not sku.strip() or not nombre.strip() or categoria not in CATEGORIAS_REPUESTO:
        return RedirectResponse(url="/inventario?error=Campos+obligatorios+incompletos.", status_code=303)
    if stock_actual < 0 or stock_minimo < 0:
        return RedirectResponse(url="/inventario?error=El+stock+no+puede+ser+negativo.", status_code=303)

    costo = max(0.0, round_money(precio_costo))
    venta = max(0.0, round_money(precio_venta))
    raw_img = await foto.read() if (foto and foto.filename) else b""

    try:
        with get_db() as conn:
            cur = conn.execute(
                """
                INSERT INTO repuestos (
                    sku, nombre, categoria, compatibilidad, stock_actual,
                    stock_minimo, precio_costo, precio_venta
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sku.strip().upper(),
                    nombre.strip(),
                    categoria,
                    compatibilidad.strip(),
                    stock_actual,
                    stock_minimo,
                    costo,
                    venta,
                ),
            )
            part_id = int(cur.lastrowid)
            if raw_img:
                rel = save_inventory_image(part_id, raw_img)
                conn.execute("UPDATE repuestos SET ruta_imagen = ? WHERE id = ?", (rel, part_id))
            if stock_actual > 0:
                conn.execute(
                    """
                    INSERT INTO movimientos_inventario (
                        repuesto_id, tipo, cantidad, costo_unitario, motivo, usuario_id
                    ) VALUES (?, 'entrada', ?, ?, 'Stock inicial de catálogo', ?)
                    """,
                    (part_id, stock_actual, costo, user["id"]),
                )
    except Exception:
        return RedirectResponse(url="/inventario?error=El+SKU+ya+existe+en+el+cat%C3%A1logo.", status_code=303)

    return RedirectResponse(url="/inventario?ok=Repuesto+registrado+correctamente.", status_code=303)


@router.post("/inventario/repuestos/{part_id}/movimiento")
async def movimiento_inventario(
    request: Request,
    part_id: int,
    tipo: str = Form(...),
    cantidad: int = Form(...),
    costo_unitario: float = Form(0.0),
    motivo: str = Form(""),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    if tipo not in ("entrada", "salida_manual") or cantidad < 1:
        return RedirectResponse(url="/inventario?error=Datos+de+movimiento+inv%C3%A1lidos.", status_code=303)

    costo = max(0.0, round_money(costo_unitario))
    with get_db() as conn:
        rep = conn.execute("SELECT * FROM repuestos WHERE id = ? AND activo = 1", (part_id,)).fetchone()
        if not rep:
            return RedirectResponse(url="/inventario?error=Repuesto+no+encontrado.", status_code=303)
        if tipo == "salida_manual" and int(rep["stock_actual"]) < cantidad:
            return RedirectResponse(url="/inventario?error=Stock+insuficiente+para+la+salida.", status_code=303)

        delta = cantidad if tipo == "entrada" else -cantidad
        conn.execute(
            "UPDATE repuestos SET stock_actual = stock_actual + ? WHERE id = ?",
            (delta, part_id),
        )
        if tipo == "entrada" and costo > 0:
            conn.execute("UPDATE repuestos SET precio_costo = ? WHERE id = ?", (costo, part_id))

        conn.execute(
            """
            INSERT INTO movimientos_inventario (
                repuesto_id, tipo, cantidad, costo_unitario, motivo, usuario_id
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                part_id,
                tipo,
                cantidad,
                costo or rep["precio_costo"],
                motivo.strip() or ("Compra a proveedor" if tipo == "entrada" else "Salida manual"),
                user["id"],
            ),
        )

    return RedirectResponse(url="/inventario?ok=Movimiento+de+inventario+registrado.", status_code=303)


@router.post("/inventario/venta-directa")
async def venta_directa(
    request: Request,
    repuesto_id: int = Form(...),
    cantidad: int = Form(1),
    metodo_pago: str = Form("Efectivo"),
    incluye_iva: str = Form("1"),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()
    if cantidad < 1:
        return RedirectResponse(url="/inventario?error=Cantidad+inv%C3%A1lida.", status_code=303)
    if metodo_pago not in METODOS_PAGO:
        metodo_pago = "Efectivo"

    cfg = get_app_config()
    iva_pct = round_money(cfg.get("iva_porcentaje", 15.0))
    aplica_iva = incluye_iva in ("1", "on", "true")

    with get_db() as conn:
        rep = conn.execute("SELECT * FROM repuestos WHERE id = ? AND activo = 1", (repuesto_id,)).fetchone()
        if not rep:
            return RedirectResponse(url="/inventario?error=Repuesto+no+encontrado.", status_code=303)
        if int(rep["stock_actual"]) < cantidad:
            return RedirectResponse(url="/inventario?error=Stock+insuficiente+para+venta+directa.", status_code=303)

        p_unit = round_money(rep["precio_venta"])
        subtotal = round_money(p_unit * cantidad)
        iva_monto = round_money(subtotal * (iva_pct / 100.0)) if aplica_iva else 0.0
        total = round_money(subtotal + iva_monto)

        cur_v = conn.execute(
            """
            INSERT INTO ventas_directas (codigo, subtotal, iva_monto, total, metodo_pago, usuario_id)
            VALUES ('VNT-TMP', ?, ?, ?, ?, ?)
            """,
            (subtotal, iva_monto, total, metodo_pago, user["id"]),
        )
        venta_id = int(cur_v.lastrowid)
        codigo = f"VNT-{venta_id:04d}"
        conn.execute("UPDATE ventas_directas SET codigo = ? WHERE id = ?", (codigo, venta_id))
        conn.execute(
            """
            INSERT INTO venta_directa_items (venta_id, repuesto_id, cantidad, precio_unitario, subtotal)
            VALUES (?, ?, ?, ?, ?)
            """,
            (venta_id, repuesto_id, cantidad, p_unit, subtotal),
        )
        conn.execute("UPDATE repuestos SET stock_actual = stock_actual - ? WHERE id = ?", (cantidad, repuesto_id))
        conn.execute(
            """
            INSERT INTO movimientos_inventario (
                repuesto_id, tipo, cantidad, costo_unitario, motivo, usuario_id
            ) VALUES (?, 'venta_directa', ?, ?, ?, ?)
            """,
            (repuesto_id, cantidad, rep["precio_costo"], f"Venta directa {codigo}", user["id"]),
        )
        if total > 0:
            sesion_id = get_or_open_cash_session(conn, user["id"])
            conn.execute(
                """
                INSERT INTO movimientos_caja (
                    sesion_id, venta_id, tipo, concepto, metodo_pago, monto, usuario_id
                ) VALUES (?, ?, 'ingreso', ?, ?, ?, ?)
                """,
                (sesion_id, venta_id, f"Venta directa {codigo}: {cantidad}x {rep['nombre']}", metodo_pago, total, user["id"]),
            )

    return RedirectResponse(
        url=f"/inventario?ok=Venta+{codigo}+registrada+por+${total:.2f}+({metodo_pago}).",
        status_code=303,
    )


@router.post("/inventario/proveedores-loja/crear")
async def crear_proveedor_loja(
    request: Request,
    nombre_tienda: str = Form(...),
    direccion: str = Form(""),
    telefono: str = Form(""),
    whatsapp: str = Form(""),
    especialidad: str = Form(""),
    horario: str = Form(""),
    notas: str = Form(""),
):
    if not get_optional_user(request):
        return redirect_to_login()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO proveedores_loja (nombre_tienda, direccion, telefono, whatsapp, especialidad, horario, notas)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                nombre_tienda.strip(),
                direccion.strip(),
                telefono.strip(),
                whatsapp.strip(),
                especialidad.strip(),
                horario.strip(),
                notas.strip(),
            ),
        )
    return RedirectResponse(url="/inventario?ok=Proveedor+de+Loja+agregado.#guia-loja", status_code=303)


@router.post("/inventario/precios-loja/crear")
async def crear_precio_loja(
    request: Request,
    categoria: str = Form(...),
    nombre_repuesto: str = Form(...),
    especificacion: str = Form(""),
    precio_min_usd: float = Form(...),
    precio_max_usd: float = Form(...),
    proveedor_id: str = Form(""),
    fuente_nota: str = Form(""),
):
    if not get_optional_user(request):
        return redirect_to_login()
    pid = int(proveedor_id) if proveedor_id.strip().isdigit() else None
    pmin = max(0.0, round_money(precio_min_usd))
    pmax = max(pmin, round_money(precio_max_usd))
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO precios_referenciales_loja (
                categoria, nombre_repuesto, especificacion,
                precio_min_usd, precio_max_usd, proveedor_id, fuente_nota
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                categoria,
                nombre_repuesto.strip(),
                especificacion.strip(),
                pmin,
                pmax,
                pid,
                fuente_nota.strip(),
            ),
        )
    return RedirectResponse(url="/inventario?ok=Precio+referencial+agregado.#guia-loja", status_code=303)
