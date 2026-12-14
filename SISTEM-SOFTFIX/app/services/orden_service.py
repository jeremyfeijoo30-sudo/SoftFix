"""Lógica de negocio transaccional para Órdenes de Servicio y su integración con Caja e Inventario."""

from __future__ import annotations

import sqlite3
from app.database import round_money


def get_or_open_cash_session(conn: sqlite3.Connection, user_id: int | None) -> int:
    """Obtiene la sesión de caja abierta o abre una automática con base $0.00 para no bloquear cobros."""
    row = conn.execute(
        "SELECT id FROM caja_sesiones WHERE estado = 'abierta' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"])
    cur = conn.execute(
        """
        INSERT INTO caja_sesiones (usuario_apertura_id, monto_inicial_efectivo, estado, notas_cierre)
        VALUES (?, 0.00, 'abierta', 'Apertura automática al registrar movimiento')
        """,
        (user_id,),
    )
    return int(cur.lastrowid)


def recalculate_order_totals(conn: sqlite3.Connection, orden_id: int) -> dict:
    """Recalcula repuestos, IVA, total y saldo pendiente de una orden en base a sus registros."""
    orden = conn.execute("SELECT * FROM ordenes_servicio WHERE id = ?", (orden_id,)).fetchone()
    if not orden:
        raise ValueError("Orden no encontrada")

    parts_row = conn.execute(
        "SELECT COALESCE(SUM(subtotal), 0) AS total_rep FROM orden_repuestos WHERE orden_id = ? AND devuelto = 0",
        (orden_id,),
    ).fetchone()
    total_repuestos = round_money(parts_row["total_rep"])
    mano_obra = round_money(orden["mano_obra"])
    subtotal_base = round_money(mano_obra + total_repuestos)

    incluye_iva = int(orden["incluye_iva"])
    iva_pct = round_money(orden["iva_porcentaje"])
    iva_monto = round_money(subtotal_base * (iva_pct / 100.0)) if incluye_iva else 0.0
    total = round_money(subtotal_base + iva_monto)

    pagos_row = conn.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN tipo = 'ingreso' THEN monto ELSE 0 END), 0) AS ingresos,
            COALESCE(SUM(CASE WHEN tipo = 'reembolso' THEN monto ELSE 0 END), 0) AS reembolsos
        FROM movimientos_caja
        WHERE orden_id = ?
        """,
        (orden_id,),
    ).fetchone()
    total_pagado = round_money(float(pagos_row["ingresos"]) - float(pagos_row["reembolsos"]))
    if total_pagado < 0:
        total_pagado = 0.0
    saldo_pendiente = round_money(max(0.0, total - total_pagado))

    conn.execute(
        """
        UPDATE ordenes_servicio
        SET total_repuestos = ?, iva_monto = ?, total = ?,
            total_pagado = ?, saldo_pendiente = ?,
            actualizado_en = datetime('now', 'localtime')
        WHERE id = ?
        """,
        (total_repuestos, iva_monto, total, total_pagado, saldo_pendiente, orden_id),
    )

    return {
        "mano_obra": mano_obra,
        "total_repuestos": total_repuestos,
        "iva_monto": iva_monto,
        "total": total,
        "total_pagado": total_pagado,
        "saldo_pendiente": saldo_pendiente,
    }


def generate_order_code(conn: sqlite3.Connection, orden_id: int) -> str:
    return f"ORD-{orden_id:04d}"
