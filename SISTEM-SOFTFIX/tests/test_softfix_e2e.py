"""Pruebas integrales end-to-end de SoftFix cubriendo las 5 fases."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import config
from app.database import get_db, init_db
from app.main import app
from app.services.backup_service import perform_backup


def _make_png_bytes(color: tuple[int, int, int] = (37, 99, 235)) -> bytes:
    img = Image.new("RGB", (320, 240), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "softfix_test.db"
    backups_dir = tmp_path / "backups"
    uploads_dir = tmp_path / "uploads"
    uploads_cfg = uploads_dir / "config"
    uploads_ord = uploads_dir / "ordenes"
    uploads_inv = uploads_dir / "inventario"
    for d in (backups_dir, uploads_cfg, uploads_ord, uploads_inv):
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr(config, "BACKUPS_DIR", backups_dir)
    monkeypatch.setattr(config, "UPLOADS_DIR", uploads_dir)
    monkeypatch.setattr(config, "UPLOADS_CONFIG_DIR", uploads_cfg)
    monkeypatch.setattr(config, "UPLOADS_ORDENES_DIR", uploads_ord)
    monkeypatch.setattr(config, "UPLOADS_INVENTARIO_DIR", uploads_inv)
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)

    init_db(db_file)
    with TestClient(app) as tc:
        yield tc


def test_full_5_phases_workflow(client: TestClient):
    # --- FASE 1: Health, Página pública en /, Seguridad, Config y Respaldos ---
    assert client.get("/health").status_code == 200
    public_home = client.get("/")
    assert public_home.status_code == 200
    assert "Consulta el Estado de tu Reparación" in public_home.text
    assert client.get("/panel", follow_redirects=False).status_code == 303

    bad_login = client.post("/login", data={"username": "admin", "password": "wrong"})
    assert bad_login.status_code == 401

    ok_login = client.post(
        "/login",
        data={"username": "admin", "password": "softfix2026"},
        follow_redirects=False,
    )
    assert ok_login.status_code == 303

    # Verificar foreign_keys activado y datos iniciales SoftFix
    with get_db() as conn:
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk == 1
        cfg = conn.execute("SELECT * FROM configuracion WHERE id = 1").fetchone()
        assert cfg["nombre_taller"] == "SoftFix"
        assert cfg["iva_porcentaje"] == 15.0
        assert cfg["moneda_codigo"] == "USD"

    # Subir logo y guardar configuración
    logo_resp = client.post(
        "/configuracion/logo",
        files={"logo": ("logo.png", _make_png_bytes((16, 185, 129)), "image/png")},
        follow_redirects=False,
    )
    assert logo_resp.status_code == 303

    cfg_save = client.post(
        "/configuracion/guardar",
        data={
            "nombre_taller": "SoftFix",
            "direccion": "El Rosal, Loja, Ecuador",
            "telefono_whatsapp": "0969795598",
            "whatsapp_url": "https://wa.me/593969795598?text=Hola,%20quisiera%20consultar%20por%20una%20reparaci%C3%B3n",
            "email": "jeremyfeijoo30@gmail.com",
            "ruc_nit": "1100000001001",
            "iva_porcentaje": "15.00",
            "aplicar_iva_por_defecto": "1",
            "tema": "oscuro",
            "tamano_letra": "grande",
            "idioma": "es",
            "frecuencia_respaldo": "quincenal",
            "ruta_respaldo_externa": "",
            "clausulas_recepcion": "Cláusulas de prueba SoftFix.",
            "acerca_de": "Taller SoftFix Loja.",
            "google_client_id": "",
        },
        follow_redirects=False,
    )
    assert cfg_save.status_code == 303
    backup_info = perform_backup(tipo="manual")
    assert Path(config.BASE_DIR / backup_info["ruta"]).exists()

    # --- FASE 2: Órdenes, validación sin foto, creación con foto + abono, búsqueda, PDFs ---
    no_photo_resp = client.post(
        "/ordenes/nueva",
        data={
            "cliente_nombre": "María Loja",
            "cliente_telefono": "0991112222",
            "tipo_dispositivo": "Laptop",
            "marca": "Dell",
            "modelo": "Inspiron 15",
            "numero_serie": "",
            "sin_serie": "1",
            "falla_reportada": "No enciende",
            "estado_fisico": "Rayón leve en tapa",
            "estado": "Recibido",
        },
        follow_redirects=False,
    )
    assert no_photo_resp.status_code == 303
    assert "error=" in no_photo_resp.headers["location"]

    create_order = client.post(
        "/ordenes/nueva",
        data={
            "cliente_nombre": "Carlos Mendoza",
            "cliente_telefono": "0987654321",
            "cliente_documento": "1104567890",
            "cliente_email": "carlos@example.com",
            "tipo_dispositivo": "Laptop",
            "marca": "HP",
            "modelo": "Pavilion 15",
            "numero_serie": "",
            "sin_serie": "1",
            "accesorios": "Cargador original",
            "falla_reportada": "Pantalla parpadea",
            "estado_fisico": "Buen estado general, leve desgaste",
            "pin_contrasena": "4321",
            "prioridad": "Urgente",
            "estado": "Recibido",
            "mano_obra": "20.00",
            "incluye_iva": "1",
            "abono_inicial": "15.00",
            "metodo_abono": "Efectivo",
            "diagnostico_tecnico": "Flex de pantalla flojo",
            "proceso_realizado": "Limpieza de conector y ajuste de flex",
        },
        files=[("fotos", ("laptop.png", _make_png_bytes(), "image/png"))],
        follow_redirects=False,
    )
    assert create_order.status_code == 303
    assert create_order.headers["location"].startswith("/ordenes/1?recien_creada=1")

    panel_page = client.get("/panel")
    assert panel_page.status_code == 200
    assert 'data-href="/ordenes/1"' in panel_page.text
    assert "Inventario / Guía de repuestos" in panel_page.text
    assert "Portal Cliente" not in panel_page.text

    detail_page = client.get("/ordenes/1?recien_creada=1")
    assert detail_page.status_code == 200
    assert "ORD-0001" in detail_page.text
    assert "Ilegible/Sin serie" in detail_page.text
    assert "Proceso realizado" in detail_page.text
    assert "Limpieza de conector y ajuste de flex" in detail_page.text

    # Búsqueda instantánea
    search_resp = client.get("/api/ordenes/buscar?q=ORD-0001")
    assert search_resp.status_code == 200
    items = search_resp.json()["ordenes"]
    assert len(items) == 1
    assert items[0]["total"] == 23.0  # 20.00 + 15% IVA
    assert items[0]["saldo_pendiente"] == 8.0

    # PDFs e impresiones
    pdf_a4 = client.get("/ordenes/1/pdf?formato=a4")
    assert pdf_a4.status_code == 200 and pdf_a4.content.startswith(b"%PDF-")
    pdf_ticket = client.get("/ordenes/1/pdf?formato=ticket")
    assert pdf_ticket.status_code == 200 and pdf_ticket.content.startswith(b"%PDF-")
    assert client.get("/ordenes/1/imprimir?formato=a4").status_code == 200
    assert client.get("/ordenes/1/imprimir?formato=ticket").status_code == 200

    # --- FASE 3: Inventario, asignación a orden, devolución, venta directa y guía Loja ---
    client.post(
        "/inventario/repuestos/crear",
        data={
            "sku": "SSD-240",
            "nombre": "SSD Kingston 240GB",
            "categoria": "Discos SSD/RAM",
            "compatibilidad": "Laptop / PC SATA",
            "stock_actual": "5",
            "stock_minimo": "2",
            "precio_costo": "25.00",
            "precio_venta": "40.00",
        },
        follow_redirects=False,
    )
    client.post(
        "/inventario/repuestos/1/movimiento",
        data={"tipo": "entrada", "cantidad": "2", "costo_unitario": "24.00", "motivo": "Compra"},
        follow_redirects=False,
    )

    # Asignar 1 SSD a ORD-0001 => stock 7->6, subtotal 60, IVA 9, total 69, saldo 54
    client.post(
        "/ordenes/1/repuestos/agregar",
        data={"repuesto_id": "1", "cantidad": "1"},
        follow_redirects=False,
    )
    with get_db() as conn:
        rep = conn.execute("SELECT stock_actual FROM repuestos WHERE id = 1").fetchone()
        ord_row = conn.execute("SELECT total_repuestos, total, saldo_pendiente FROM ordenes_servicio WHERE id = 1").fetchone()
        assert rep["stock_actual"] == 6
        assert ord_row["total_repuestos"] == 40.0
        assert ord_row["total"] == 69.0
        assert ord_row["saldo_pendiente"] == 54.0

    # Retirar repuesto => stock vuelve 6->7, total vuelve a 23.00
    client.post("/ordenes/1/repuestos/1/devolver", follow_redirects=False)
    with get_db() as conn:
        rep = conn.execute("SELECT stock_actual FROM repuestos WHERE id = 1").fetchone()
        ord_row = conn.execute("SELECT total_repuestos, total, saldo_pendiente FROM ordenes_servicio WHERE id = 1").fetchone()
        assert rep["stock_actual"] == 7
        assert ord_row["total_repuestos"] == 0.0
        assert ord_row["total"] == 23.0
        assert ord_row["saldo_pendiente"] == 8.0

    # Venta directa de 1 SSD por QR (Deuna/Ahorita): 40 + 15% IVA = 46.00
    client.post(
        "/inventario/venta-directa",
        data={"repuesto_id": "1", "cantidad": "1", "metodo_pago": "QR (Deuna/Ahorita)", "incluye_iva": "1"},
        follow_redirects=False,
    )
    with get_db() as conn:
        assert conn.execute("SELECT stock_actual FROM repuestos WHERE id = 1").fetchone()["stock_actual"] == 6

    # Proveedor Loja
    client.post(
        "/inventario/proveedores-loja/crear",
        data={"nombre_tienda": "CompuLoja Centro", "direccion": "Calle Bolívar, Loja"},
        follow_redirects=False,
    )
    inv_html = client.get("/inventario").text
    assert "Inventario / Guía de repuestos" in inv_html
    assert "Triple C" in inv_html
    assert "CompuLoja Centro" in inv_html

    # --- FASE 4: Cobro saldo, egreso, billetera digital y cierre bloqueado ---
    client.post(
        "/ordenes/1/cobrar",
        data={"monto": "8.00", "metodo_pago": "Transferencia/Depósito", "concepto": "Saldo final", "marcar_entregado": "1"},
        follow_redirects=False,
    )
    client.post(
        "/caja/movimiento",
        data={"tipo": "egreso", "metodo_pago": "Efectivo", "monto": "5.00", "concepto": "Compra alcohol isopropílico"},
        follow_redirects=False,
    )

    caja_page = client.get("/caja")
    assert caja_page.status_code == 200
    assert "$10.00" in caja_page.text  # Esperado efectivo: 15 - 5 = 10.00
    assert "$54.00" in caja_page.text  # Digital: 46.00 QR + 8.00 Transf = 54.00

    close_resp = client.post(
        "/caja/cerrar",
        data={"efectivo_contado": "10.00", "notas_cierre": "Todo cuadrado"},
        follow_redirects=False,
    )
    assert close_resp.status_code == 303

    with get_db() as conn:
        sesion = conn.execute("SELECT * FROM caja_sesiones WHERE id = 1").fetchone()
        assert sesion["estado"] == "cerrada"
        assert sesion["saldo_esperado_efectivo"] == 10.0
        assert sesion["diferencia_efectivo"] == 0.0
        assert sesion["total_qr"] == 46.0
        assert sesion["total_transferencia"] == 8.0

    pdf_cierre = client.get("/caja/cierre/1/pdf")
    assert pdf_cierre.status_code == 200 and pdf_cierre.content.startswith(b"%PDF-")

    # --- FASE 5: Página web pública de clientes en / y /visita ---
    client.get("/logout")
    public_ok = client.get("/?codigo=ORD-0001&telefono=4321")
    assert public_ok.status_code == 200
    assert "ORD-0001" in public_ok.text
    assert "Entregado" in public_ok.text
    assert "Limpieza de conector y ajuste de flex" in public_ok.text
    assert "https://wa.me/593969795598" in public_ok.text

    visita_ok = client.get("/visita?codigo=ORD-0001&telefono=4321")
    assert visita_ok.status_code == 200
    assert "ORD-0001" in visita_ok.text

    visita_bad_tel = client.get("/?codigo=ORD-0001&telefono=0000")
    assert "no coinciden" in visita_bad_tel.text


def test_refund_external_part_and_cash_discrepancy(client: TestClient):
    client.post("/login", data={"username": "admin", "password": "softfix2026"})

    # Abrir caja con $50.00 base
    client.post("/caja/abrir", data={"monto_inicial": "50.00"}, follow_redirects=False)

    # Crear orden con abono de $20.00 y mano de obra $30.00
    client.post(
        "/ordenes/nueva",
        data={
            "cliente_nombre": "Lucía Torres",
            "cliente_telefono": "0998887777",
            "tipo_dispositivo": "Impresora",
            "marca": "Epson",
            "modelo": "L3250",
            "numero_serie": "EP-998877",
            "falla_reportada": "No imprime color negro",
            "estado_fisico": "Carcasa limpia, tanques al 50%",
            "estado": "En Diagnóstico",
            "mano_obra": "30.00",
            "incluye_iva": "0",
            "abono_inicial": "20.00",
            "metodo_abono": "Efectivo",
        },
        files=[("fotos", ("imp.png", _make_png_bytes((220, 38, 38)), "image/png"))],
        follow_redirects=False,
    )

    # Agregar 2 fotos adicionales y luego eliminar una desde edición y otra desde galería
    client.post(
        "/ordenes/1/fotos",
        data={"etapa": "reparado", "descripcion": "Test de impresión"},
        files=[
            ("fotos", ("imp2.png", _make_png_bytes((34, 197, 94)), "image/png")),
            ("fotos", ("imp3.png", _make_png_bytes((14, 165, 233)), "image/png")),
        ],
        follow_redirects=False,
    )
    with get_db() as conn:
        imgs = conn.execute("SELECT id, ruta_relativa, ruta_miniatura FROM orden_imagenes WHERE orden_id = 1 ORDER BY id ASC").fetchall()
        assert len(imgs) == 3
        img2_id = imgs[1]["id"]
        img2_path = config.BASE_DIR / imgs[1]["ruta_relativa"]
        img3_id = imgs[2]["id"]
        img3_path = config.BASE_DIR / imgs[2]["ruta_relativa"]
        assert img2_path.exists() and img3_path.exists()

    # Eliminar img3 directamente desde galería
    del_photo_resp = client.post(f"/ordenes/1/fotos/{img3_id}/eliminar", follow_redirects=False)
    assert del_photo_resp.status_code == 303
    assert not img3_path.exists()
    client.post(
        "/ordenes/1/repuestos/agregar",
        data={
            "repuesto_id": "",
            "proveedor_id": "1",
            "descripcion_manual": "Cabezal Epson L3250",
            "cantidad": "1",
            "precio_costo_manual": "45.00",
            "precio_venta_manual": "65.00",
        },
        follow_redirects=False,
    )
    with get_db() as conn:
        o = conn.execute("SELECT total, total_repuestos FROM ordenes_servicio WHERE id = 1").fetchone()
        assert o["total_repuestos"] == 65.0
        assert o["total"] == 95.0

    # Cambiar estado a Sin Reparación devolviendo el abono de $20.00, actualizar proceso realizado y eliminar img2 al editar
    client.post(
        "/ordenes/1/editar",
        data={
            "cliente_nombre": "Lucía Torres",
            "cliente_telefono": "0998887777",
            "tipo_dispositivo": "Impresora",
            "marca": "Epson",
            "modelo": "L3250",
            "numero_serie": "EP-998877",
            "falla_reportada": "No imprime color negro",
            "estado_fisico": "Carcasa limpia, tanques al 50%",
            "prioridad": "Normal",
            "estado": "Sin Reparación",
            "mano_obra": "0.00",
            "incluye_iva": "0",
            "diagnostico_tecnico": "Cabezal quemado, cliente no aprueba reemplazo.",
            "proceso_realizado": "Desarmado de cabezal y prueba de inyectores",
            "eliminar_fotos": [str(img2_id)],
            "reembolsar_abono": "1",
            "metodo_reembolso": "Efectivo",
        },
        follow_redirects=False,
    )
    assert not img2_path.exists()
    with get_db() as conn:
        o = conn.execute("SELECT total_pagado, saldo_pendiente, estado, proceso_realizado FROM ordenes_servicio WHERE id = 1").fetchone()
        assert o["estado"] == "Sin Reparación"
        assert o["total_pagado"] == 0.0
        assert o["saldo_pendiente"] == 65.0  # si no se retiró el repuesto bajo pedido; probemos retirarlo también
        assert o["proceso_realizado"] == "Desarmado de cabezal y prueba de inyectores"
        remaining_imgs = conn.execute("SELECT COUNT(*) AS c FROM orden_imagenes WHERE orden_id = 1").fetchone()["c"]
        assert remaining_imgs == 1

    # Cerrar caja con $48.00 contados (esperado 50 + 20 - 20 = 50.00 => faltante -2.00)
    client.post("/caja/cerrar", data={"efectivo_contado": "48.00", "notas_cierre": "Faltante $2"}, follow_redirects=False)
    with get_db() as conn:
        s = conn.execute("SELECT saldo_esperado_efectivo, diferencia_efectivo, estado FROM caja_sesiones WHERE id = 1").fetchone()
        assert s["estado"] == "cerrada"
        assert s["saldo_esperado_efectivo"] == 50.0
        assert s["diferencia_efectivo"] == -2.0

