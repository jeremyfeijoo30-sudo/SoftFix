"""Página pública de visita para clientes de SoftFix y consulta segura de estado de orden."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.database import get_db
from app.web import render_page

router = APIRouter(tags=["visita"])


@router.get("/")
@router.get("/visita")
async def visita_page(request: Request, codigo: str = "", telefono: str = ""):
    orden_consulta = None
    consulta_error = ""

    if codigo.strip():
        cod = codigo.strip().upper()
        tel = telefono.strip()
        with get_db() as conn:
            row = conn.execute(
                """
                SELECT o.codigo, o.tipo_dispositivo, o.marca, o.modelo, o.estado,
                       o.prioridad, o.fecha_ingreso, o.fecha_entrega,
                       o.total, o.total_pagado, o.saldo_pendiente,
                       o.diagnostico_tecnico, o.proceso_realizado, c.telefono
                FROM ordenes_servicio o
                JOIN clientes c ON c.id = o.cliente_id
                WHERE UPPER(o.codigo) = ?
                """,
                (cod,),
            ).fetchone()

        if not row:
            consulta_error = f"No encontramos ninguna orden con el código {cod}."
        elif tel and not row["telefono"].endswith(tel[-4:]):
            consulta_error = "Los últimos dígitos del teléfono no coinciden con el registro de la orden."
        else:
            orden_consulta = dict(row)

    return render_page(
        request,
        "visita.html",
        {
            "codigo_buscado": codigo,
            "telefono_buscado": telefono,
            "orden_consulta": orden_consulta,
            "consulta_error": consulta_error,
        },
    )
