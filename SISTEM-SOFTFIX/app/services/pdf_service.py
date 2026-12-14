"""Generación offline de PDFs (Comprobantes A4, Tickets 80mm y Cierre de Caja) con ReportLab."""

from __future__ import annotations

import io
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app import config


def _wrap_text(c: canvas.Canvas, text: str, max_width: float, font_name: str, font_size: int) -> list[str]:
    lines: list[str] = []
    for paragraph in (text or "").splitlines():
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for w in words[1:]:
            candidate = f"{current} {w}"
            if c.stringWidth(candidate, font_name, font_size) <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = w
        lines.append(current)
    return lines


def _draw_logo(c: canvas.Canvas, logo_rel: str | None, x: float, y: float, max_w: float, max_h: float) -> bool:
    if not logo_rel:
        return False
    logo_path = (config.BASE_DIR / logo_rel.lstrip("/")).resolve()
    if not logo_path.exists():
        return False
    try:
        c.drawImage(str(logo_path), x, y, width=max_w, height=max_h, preserveAspectRatio=True, mask="auto")
        return True
    except Exception:
        return False


def build_order_pdf_a4(cfg: dict, orden: dict, repuestos: list[dict]) -> bytes:
    """Genera el Comprobante de Recepción / Entrega de SoftFix en formato A4."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    margin = 16 * mm
    y = h - margin

    # Encabezado
    has_logo = _draw_logo(c, cfg.get("ruta_logo"), margin, y - 18 * mm, 24 * mm, 18 * mm)
    text_x = margin + (27 * mm if has_logo else 0)

    c.setFont("Helvetica-Bold", 15)
    c.drawString(text_x, y - 5 * mm, cfg.get("nombre_taller", "SoftFix"))
    c.setFont("Helvetica", 9)
    c.drawString(text_x, y - 10 * mm, f"{cfg.get('direccion', '')} · Tel/WhatsApp: {cfg.get('telefono_whatsapp', '')}")
    c.drawString(text_x, y - 14.5 * mm, f"Correo: {cfg.get('email', '')}" + (f" · RUC: {cfg.get('ruc_nit')}" if cfg.get("ruc_nit") else ""))

    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(w - margin, y - 5 * mm, f"ORDEN {orden['codigo']}")
    c.setFont("Helvetica", 9)
    c.drawRightString(w - margin, y - 10 * mm, f"Ingreso: {orden['fecha_ingreso']}")
    c.drawRightString(w - margin, y - 14.5 * mm, f"Estado: {orden['estado']} ({orden['prioridad']})")

    y -= 22 * mm
    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.line(margin, y, w - margin, y)
    y -= 7 * mm

    # Datos Cliente y Equipo en dos columnas
    col_mid = w / 2 + 2 * mm
    c.setFont("Helvetica-Bold", 10)
    c.drawString(margin, y, "DATOS DEL CLIENTE")
    c.drawString(col_mid, y, "DATOS DEL EQUIPO")
    y -= 5 * mm

    c.setFont("Helvetica", 9)
    c.drawString(margin, y, f"Cliente: {orden['cliente_nombre']}")
    c.drawString(col_mid, y, f"Equipo: {orden['tipo_dispositivo']} · {orden['marca']} {orden['modelo']}")
    y -= 4.5 * mm
    c.drawString(margin, y, f"Teléfono: {orden['cliente_telefono']}")
    c.drawString(col_mid, y, f"Serie / Tag: {orden['numero_serie']}")
    y -= 4.5 * mm
    c.drawString(margin, y, f"Cédula/RUC: {orden.get('cliente_documento') or 'N/D'}")
    c.drawString(col_mid, y, f"Accesorios: {orden.get('accesorios') or 'Ninguno reportado'}")
    y -= 7 * mm

    # Falla, estado físico, diagnóstico y proceso realizado
    tech_sections = [
        ("Falla reportada por el cliente:", orden.get("falla_reportada", "")),
        ("Estado físico estético al recibirlo:", orden.get("estado_fisico", "")),
        ("Diagnóstico / Notas técnicas:", orden.get("diagnostico_tecnico") or "Pendiente de diagnóstico técnico."),
    ]
    if orden.get("proceso_realizado"):
        tech_sections.append(("Proceso realizado:", orden.get("proceso_realizado")))
    for label, val in tech_sections:
        c.setFont("Helvetica-Bold", 9)
        c.drawString(margin, y, label)
        y -= 4.2 * mm
        c.setFont("Helvetica", 9)
        for line in _wrap_text(c, val, w - 2 * margin, "Helvetica", 9):
            c.drawString(margin + 2 * mm, y, line)
            y -= 4 * mm
        y -= 2 * mm

    # Repuestos asignados
    if repuestos:
        c.setFont("Helvetica-Bold", 9)
        c.drawString(margin, y, "Repuestos / Insumos aplicados:")
        y -= 4.5 * mm
        c.setFont("Helvetica", 8.5)
        for rep in repuestos:
            c.drawString(margin + 2 * mm, y, f"• {rep['descripcion']} (x{rep['cantidad']})")
            c.drawRightString(w - margin, y, f"${rep['subtotal']:.2f}")
            y -= 4 * mm
        y -= 2 * mm

    # Resumen Económico
    c.line(margin, y, w - margin, y)
    y -= 5.5 * mm
    subtotal_base = float(orden["mano_obra"]) + float(orden["total_repuestos"])
    rows_econ = [
        ("Mano de Obra:", f"${float(orden['mano_obra']):.2f}"),
        ("Repuestos:", f"${float(orden['total_repuestos']):.2f}"),
        ("Subtotal:", f"${subtotal_base:.2f}"),
        (f"IVA ({float(orden['iva_porcentaje']):.0f}%):" if orden["incluye_iva"] else "IVA (No aplica):", f"${float(orden['iva_monto']):.2f}"),
        ("TOTAL:", f"${float(orden['total']):.2f}"),
        ("Total Abonado / Pagado:", f"${float(orden['total_pagado']):.2f}"),
        ("SALDO PENDIENTE:", f"${float(orden['saldo_pendiente']):.2f}"),
    ]
    for lbl, val in rows_econ:
        is_bold = lbl in ("TOTAL:", "SALDO PENDIENTE:")
        c.setFont("Helvetica-Bold" if is_bold else "Helvetica", 10 if is_bold else 9)
        c.drawString(w - margin - 72 * mm, y, lbl)
        c.drawRightString(w - margin, y, val)
        y -= 4.6 * mm

    y -= 4 * mm
    c.line(margin, y, w - margin, y)
    y -= 5 * mm

    # Cláusulas
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(margin, y, "TÉRMINOS Y CONDICIONES DEL SERVICIO:")
    y -= 4 * mm
    c.setFont("Helvetica", 7.5)
    for line in _wrap_text(c, cfg.get("clausulas_recepcion", ""), w - 2 * margin, "Helvetica", 7.5):
        if y < 30 * mm:
            break
        c.drawString(margin, y, line)
        y -= 3.4 * mm

    # Firmas
    sig_y = 20 * mm
    c.setStrokeColor(colors.HexColor("#475569"))
    c.line(margin + 5 * mm, sig_y, margin + 70 * mm, sig_y)
    c.line(w - margin - 70 * mm, sig_y, w - margin - 5 * mm, sig_y)
    c.setFont("Helvetica", 8)
    c.drawCentredString(margin + 37.5 * mm, sig_y - 4 * mm, f"Firma Cliente: {orden['cliente_nombre']}")
    c.drawCentredString(w - margin - 37.5 * mm, sig_y - 4 * mm, f"Recibido / Taller: {cfg.get('nombre_taller', 'SoftFix')}")

    c.setFont("Helvetica-Oblique", 7.5)
    c.drawCentredString(w / 2, 10 * mm, f"Consultas por WhatsApp: {cfg.get('telefono_whatsapp', '')} · {cfg.get('whatsapp_url', '')}")

    c.showPage()
    c.save()
    return buf.getvalue()


def build_order_pdf_ticket(cfg: dict, orden: dict, repuestos: list[dict]) -> bytes:
    """Genera ticket térmico de 80 mm de ancho."""
    ticket_w = 80 * mm
    base_h = 205 * mm + (len(repuestos) * 5 * mm)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(ticket_w, base_h))
    margin = 4 * mm
    y = base_h - 6 * mm

    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(ticket_w / 2, y, cfg.get("nombre_taller", "SoftFix"))
    y -= 4 * mm
    c.setFont("Helvetica", 7.5)
    c.drawCentredString(ticket_w / 2, y, cfg.get("direccion", ""))
    y -= 3.5 * mm
    c.drawCentredString(ticket_w / 2, y, f"WhatsApp: {cfg.get('telefono_whatsapp', '')}")
    y -= 4.5 * mm
    c.line(margin, y, ticket_w - margin, y)
    y -= 4.5 * mm

    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(ticket_w / 2, y, f"COMPROBANTE {orden['codigo']}")
    y -= 4 * mm
    c.setFont("Helvetica", 7.5)
    c.drawCentredString(ticket_w / 2, y, f"{orden['fecha_ingreso']} · {orden['estado']}")
    y -= 5 * mm

    info_lines = [
        f"Cliente: {orden['cliente_nombre']}",
        f"Tel: {orden['cliente_telefono']}",
        f"Equipo: {orden['tipo_dispositivo']} {orden['marca']} {orden['modelo']}",
        f"Serie: {orden['numero_serie']}",
        f"Falla: {orden['falla_reportada']}",
        f"Estado físico: {orden['estado_fisico']}",
    ]
    if orden.get("proceso_realizado"):
        info_lines.append(f"Proceso realizado: {orden['proceso_realizado']}")
    for item in info_lines:
        for line in _wrap_text(c, item, ticket_w - 2 * margin, "Helvetica", 7.5):
            c.drawString(margin, y, line)
            y -= 3.5 * mm

    if repuestos:
        y -= 1.5 * mm
        c.setFont("Helvetica-Bold", 7.5)
        c.drawString(margin, y, "Repuestos:")
        y -= 3.5 * mm
        c.setFont("Helvetica", 7.5)
        for rep in repuestos:
            c.drawString(margin, y, f"{rep['cantidad']}x {rep['descripcion'][:24]}")
            c.drawRightString(ticket_w - margin, y, f"${rep['subtotal']:.2f}")
            y -= 3.5 * mm

    y -= 2 * mm
    c.line(margin, y, ticket_w - margin, y)
    y -= 4 * mm
    for lbl, val in [
        ("Mano de obra:", f"${float(orden['mano_obra']):.2f}"),
        ("Repuestos:", f"${float(orden['total_repuestos']):.2f}"),
        ("IVA:", f"${float(orden['iva_monto']):.2f}"),
        ("TOTAL:", f"${float(orden['total']):.2f}"),
        ("Abonado:", f"${float(orden['total_pagado']):.2f}"),
        ("SALDO:", f"${float(orden['saldo_pendiente']):.2f}"),
    ]:
        c.setFont("Helvetica-Bold" if lbl in ("TOTAL:", "SALDO:") else "Helvetica", 8)
        c.drawString(margin, y, lbl)
        c.drawRightString(ticket_w - margin, y, val)
        y -= 3.8 * mm

    y -= 3 * mm
    c.line(margin, y, ticket_w - margin, y)
    y -= 4 * mm
    c.setFont("Helvetica", 6.5)
    for line in _wrap_text(
        c,
        "Garantía de 30 días en la reparación efectuada. Equipos no retirados en 45 días quedan fuera de responsabilidad de custodia.",
        ticket_w - 2 * margin,
        "Helvetica",
        6.5,
    ):
        c.drawString(margin, y, line)
        y -= 3 * mm

    y -= 6 * mm
    c.line(margin + 6 * mm, y, ticket_w - margin - 6 * mm, y)
    y -= 3.2 * mm
    c.drawCentredString(ticket_w / 2, y, "Firma del Cliente")

    c.showPage()
    c.save()
    return buf.getvalue()


def build_cash_close_pdf(cfg: dict, sesion: dict, movimientos: list[dict]) -> bytes:
    """Genera el reporte PDF A4 de Cierre de Caja."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    margin = 16 * mm
    y = h - margin

    c.setFont("Helvetica-Bold", 14)
    c.drawString(margin, y, f"{cfg.get('nombre_taller', 'SoftFix')} — Cierre de Caja #{sesion['id']}")
    y -= 5 * mm
    c.setFont("Helvetica", 9)
    c.drawString(margin, y, f"Apertura: {sesion['fecha_apertura']}  |  Cierre: {sesion.get('fecha_cierre') or 'En curso'}")
    y -= 6 * mm
    c.line(margin, y, w - margin, y)
    y -= 7 * mm

    c.setFont("Helvetica-Bold", 10)
    c.drawString(margin, y, "ARQUEO DE EFECTIVO EN CAJA")
    c.drawString(w / 2 + 5 * mm, y, "INGRESOS DIGITALES (BILLETERA)")
    y -= 5 * mm

    c.setFont("Helvetica", 9.5)
    left_rows = [
        ("Base inicial efectivo:", f"${float(sesion['monto_inicial_efectivo']):.2f}"),
        ("(+) Ingresos en efectivo:", f"${float(sesion['total_ingresos_efectivo']):.2f}"),
        ("(-) Egresos/Reembolsos efectivo:", f"${float(sesion['total_egresos_efectivo']):.2f}"),
        ("Saldo esperado efectivo:", f"${float(sesion['saldo_esperado_efectivo']):.2f}"),
        ("Efectivo contado físico:", f"${float(sesion.get('efectivo_contado') or 0):.2f}"),
        ("Diferencia (Cuadre):", f"${float(sesion.get('diferencia_efectivo') or 0):.2f}"),
    ]
    total_dig = float(sesion["total_transferencia"]) + float(sesion["total_qr"]) + float(sesion["total_tarjeta"])
    right_rows = [
        ("Transferencia / Depósito:", f"${float(sesion['total_transferencia']):.2f}"),
        ("QR (Deuna! / Ahorita!):", f"${float(sesion['total_qr']):.2f}"),
        ("Tarjeta:", f"${float(sesion['total_tarjeta']):.2f}"),
        ("TOTAL DIGITAL TURNO:", f"${total_dig:.2f}"),
    ]

    y_start = y
    for lbl, val in left_rows:
        c.drawString(margin, y, lbl)
        c.drawRightString(w / 2 - 6 * mm, y, val)
        y -= 4.8 * mm

    y_r = y_start
    for lbl, val in right_rows:
        c.setFont("Helvetica-Bold" if "TOTAL" in lbl else "Helvetica", 9.5)
        c.drawString(w / 2 + 5 * mm, y_r, lbl)
        c.drawRightString(w - margin, y_r, val)
        y_r -= 4.8 * mm

    y = min(y, y_r) - 6 * mm
    c.line(margin, y, w - margin, y)
    y -= 6 * mm

    c.setFont("Helvetica-Bold", 10)
    c.drawString(margin, y, "DETALLE DE MOVIMIENTOS DEL TURNO")
    y -= 5 * mm
    c.setFont("Helvetica-Bold", 8)
    c.drawString(margin, y, "Hora/Fecha")
    c.drawString(margin + 33 * mm, y, "Tipo")
    c.drawString(margin + 52 * mm, y, "Método")
    c.drawString(margin + 88 * mm, y, "Concepto")
    c.drawRightString(w - margin, y, "Monto")
    y -= 3.5 * mm
    c.line(margin, y, w - margin, y)
    y -= 4 * mm

    c.setFont("Helvetica", 8)
    for mov in movimientos:
        if y < 22 * mm:
            c.showPage()
            y = h - margin
            c.setFont("Helvetica", 8)
        c.drawString(margin, y, str(mov["creado_en"])[:16])
        c.drawString(margin + 33 * mm, y, mov["tipo"].upper())
        c.drawString(margin + 52 * mm, y, mov["metodo_pago"][:18])
        c.drawString(margin + 88 * mm, y, mov["concepto"][:38])
        c.drawRightString(w - margin, y, f"${float(mov['monto']):.2f}")
        y -= 4.2 * mm

    if sesion.get("notas_cierre"):
        y -= 4 * mm
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(margin, y, f"Notas de cierre: {sesion['notas_cierre']}")

    c.showPage()
    c.save()
    return buf.getvalue()
