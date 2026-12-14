"""Rutas de Caja Diaria, Billetera Digital (Uber-style), Arqueo y Cierre Bloqueado."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse, Response

from app.database import get_db, round_money
from app.security import get_optional_user
from app.services.pdf_service import build_cash_close_pdf
from app.web import get_app_config, redirect_to_login, render_page

router = APIRouter(tags=["caja"])

METODOS_PAGO = [
    "Efectivo",
    "Transferencia/Depósito",
    "QR (Deuna/Ahorita)",
    "Tarjeta",
]


def _compute_session_summary(conn: sqlite3.Connection, sesion: dict) -> dict:
    """Calcula totales en tiempo real de efectivo y métodos digitales para una sesión."""
    rows = conn.execute(
        """
        SELECT tipo, metodo_pago, COALESCE(SUM(monto), 0) AS total
        FROM movimientos_caja
        WHERE sesion_id = ?
        GROUP BY tipo, metodo_pago
        """,
        (sesion["id"],),
    ).fetchall()

    ing_ef = 0.0
    egr_ef = 0.0
    net_transf = 0.0
    net_qr = 0.0
    net_tarj = 0.0

    for r in rows:
        amt = round_money(r["total"])
        tipo = r["tipo"]
        met = r["metodo_pago"]
        if met == "Efectivo":
            if tipo == "ingreso":
                ing_ef = round_money(ing_ef + amt)
            else:
                egr_ef = round_money(egr_ef + amt)
        elif met == "Transferencia/Depósito":
            net_transf = round_money(net_transf + (amt if tipo == "ingreso" else -amt))
        elif met == "QR (Deuna/Ahorita)":
            net_qr = round_money(net_qr + (amt if tipo == "ingreso" else -amt))
        elif met == "Tarjeta":
            net_tarj = round_money(net_tarj + (amt if tipo == "ingreso" else -amt))

    base = round_money(sesion["monto_inicial_efectivo"])
    esperado = round_money(base + ing_ef - egr_ef)
    total_digital = round_money(net_transf + net_qr + net_tarj)
    total_general = round_money(ing_ef + total_digital)

    return {
        "monto_inicial_efectivo": base,
        "total_ingresos_efectivo": ing_ef,
        "total_egresos_efectivo": egr_ef,
        "saldo_esperado_efectivo": esperado,
        "total_transferencia": net_transf,
        "total_qr": net_qr,
        "total_tarjeta": net_tarj,
        "total_digital": total_digital,
        "total_general_ingresos": total_general,
    }


@router.get("/caja")
async def caja_page(request: Request, ok: str = "", error: str = ""):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    with get_db() as conn:
        abierta_row = conn.execute(
            "SELECT * FROM caja_sesiones WHERE estado = 'abierta' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        abierta = dict(abierta_row) if abierta_row else None
        resumen = _compute_session_summary(conn, abierta) if abierta else None
        movimientos = []
        if abierta:
            movimientos = [
                dict(m)
                for m in conn.execute(
                    """
                    SELECT mc.*, u.nombre AS usuario_nombre
                    FROM movimientos_caja mc
                    LEFT JOIN usuarios u ON u.id = mc.usuario_id
                    WHERE mc.sesion_id = ?
                    ORDER BY mc.id DESC
                    """,
                    (abierta["id"],),
                ).fetchall()
            ]
        cierres = [
            dict(c)
            for c in conn.execute(
                """
                SELECT cs.*, u.nombre AS cierre_usuario
                FROM caja_sesiones cs
                LEFT JOIN usuarios u ON u.id = cs.usuario_cierre_id
                WHERE cs.estado = 'cerrada'
                ORDER BY cs.id DESC LIMIT 20
                """
            ).fetchall()
        ]

    return render_page(
        request,
        "caja.html",
        {
            "abierta": abierta,
            "resumen": resumen,
            "movimientos": movimientos,
            "cierres": cierres,
            "metodos": METODOS_PAGO,
            "ok": ok,
            "error": error,
        },
        active_nav="cashbox",
    )


@router.post("/caja/abrir")
async def abrir_caja(request: Request, monto_inicial: float = Form(0.0)):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    base = max(0.0, round_money(monto_inicial))
    with get_db() as conn:
        exists = conn.execute("SELECT id FROM caja_sesiones WHERE estado = 'abierta' LIMIT 1").fetchone()
        if exists:
            return RedirectResponse(url="/caja?error=Ya+existe+una+caja+abierta.", status_code=303)
        conn.execute(
            """
            INSERT INTO caja_sesiones (usuario_apertura_id, monto_inicial_efectivo, saldo_esperado_efectivo, estado)
            VALUES (?, ?, ?, 'abierta')
            """,
            (user["id"], base, base),
        )
    return RedirectResponse(url="/caja?ok=Caja+abierta+correctamente.", status_code=303)


@router.post("/caja/movimiento")
async def registrar_movimiento_caja(
    request: Request,
    tipo: str = Form(...),
    metodo_pago: str = Form("Efectivo"),
    monto: float = Form(...),
    concepto: str = Form(...),
    comprobante: str = Form(""),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    if tipo not in ("ingreso", "egreso") or metodo_pago not in METODOS_PAGO:
        return RedirectResponse(url="/caja?error=Tipo+o+m%C3%A9todo+inv%C3%A1lido.", status_code=303)
    monto_val = round_money(monto)
    if monto_val <= 0 or not concepto.strip():
        return RedirectResponse(url="/caja?error=Ingresa+un+monto+mayor+a+0+y+descripci%C3%B3n.", status_code=303)

    with get_db() as conn:
        sesion = conn.execute(
            "SELECT id FROM caja_sesiones WHERE estado = 'abierta' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not sesion:
            return RedirectResponse(url="/caja?error=Primero+debes+abrir+la+caja+del+d%C3%ADa.", status_code=303)

        conn.execute(
            """
            INSERT INTO movimientos_caja (
                sesion_id, tipo, concepto, metodo_pago, monto, comprobante, usuario_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (sesion["id"], tipo, concepto.strip(), metodo_pago, monto_val, comprobante.strip(), user["id"]),
        )
    return RedirectResponse(url="/caja?ok=Movimiento+registrado+en+caja.", status_code=303)


@router.post("/caja/cerrar")
async def cerrar_caja(
    request: Request,
    efectivo_contado: float = Form(...),
    notas_cierre: str = Form(""),
):
    user = get_optional_user(request)
    if not user:
        return redirect_to_login()

    contado = max(0.0, round_money(efectivo_contado))
    with get_db() as conn:
        sesion_row = conn.execute(
            "SELECT * FROM caja_sesiones WHERE estado = 'abierta' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not sesion_row:
            return RedirectResponse(url="/caja?error=No+hay+una+sesi%C3%B3n+de+caja+abierta.", status_code=303)

        sesion = dict(sesion_row)
        res = _compute_session_summary(conn, sesion)
        diferencia = round_money(contado - res["saldo_esperado_efectivo"])

        conn.execute(
            """
            UPDATE caja_sesiones SET
                usuario_cierre_id = ?,
                fecha_cierre = datetime('now', 'localtime'),
                total_ingresos_efectivo = ?,
                total_egresos_efectivo = ?,
                total_transferencia = ?,
                total_qr = ?,
                total_tarjeta = ?,
                saldo_esperado_efectivo = ?,
                efectivo_contado = ?,
                diferencia_efectivo = ?,
                estado = 'cerrada',
                notas_cierre = ?
            WHERE id = ? AND estado = 'abierta'
            """,
            (
                user["id"],
                res["total_ingresos_efectivo"],
                res["total_egresos_efectivo"],
                res["total_transferencia"],
                res["total_qr"],
                res["total_tarjeta"],
                res["saldo_esperado_efectivo"],
                contado,
                diferencia,
                notas_cierre.strip(),
                sesion["id"],
            ),
        )
        sid = sesion["id"]

    return RedirectResponse(url=f"/caja?ok=Cierre+de+caja+%23{sid}+guardado+y+bloqueado.", status_code=303)


def _load_closed_or_open_session(sesion_id: int) -> tuple[dict, list[dict]] | None:
    with get_db() as conn:
        srow = conn.execute("SELECT * FROM caja_sesiones WHERE id = ?", (sesion_id,)).fetchone()
        if not srow:
            return None
        sesion = dict(srow)
        if sesion["estado"] == "abierta":
            sesion.update(_compute_session_summary(conn, sesion))
        movs = [
            dict(m)
            for m in conn.execute(
                "SELECT * FROM movimientos_caja WHERE sesion_id = ? ORDER BY id ASC",
                (sesion_id,),
            ).fetchall()
        ]
        return sesion, movs


@router.get("/caja/cierre/{sesion_id}/imprimir")
async def imprimir_cierre(request: Request, sesion_id: int):
    if not get_optional_user(request):
        return redirect_to_login()
    data = _load_closed_or_open_session(sesion_id)
    if not data:
        return RedirectResponse(url="/caja", status_code=303)
    sesion, movs = data
    return render_page(request, "print/cierre_caja.html", {"sesion": sesion, "movimientos": movs})


@router.get("/caja/cierre/{sesion_id}/pdf")
async def pdf_cierre(request: Request, sesion_id: int):
    if not get_optional_user(request):
        return redirect_to_login()
    data = _load_closed_or_open_session(sesion_id)
    if not data:
        return RedirectResponse(url="/caja", status_code=303)
    sesion, movs = data
    cfg = get_app_config()
    pdf_bytes = build_cash_close_pdf(cfg, sesion, movs)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="cierre_caja_{sesion_id}.pdf"'},
    )
