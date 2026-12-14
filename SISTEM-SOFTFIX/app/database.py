"""Capa de base de datos SQLite para SoftFix (transaccional, modo WAL y claves foráneas activadas)."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Iterator

from app import config
from app.services.loja_seed import (
    DEFAULT_ACERCA_DE,
    DEFAULT_CLAUSULAS_RECEPCION,
    DEFAULT_WHATSAPP_URL,
    SEED_PRECIOS_LOJA,
    SEED_PROVEEDORES_LOJA,
)


def round_money(value: float | int | str | Decimal | None) -> float:
    """Redondea montos monetarios a máximo 2 decimales (USD)."""
    if value is None or value == "":
        return 0.0
    dec = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(dec)


def create_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Crea una conexión SQLite configurada con claves foráneas y WAL."""
    target = db_path or config.DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), detect_types=sqlite3.PARSE_DECLTYPES, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def get_db(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager transaccional que hace commit o rollback automáticamente."""
    conn = create_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS configuracion (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    nombre_taller TEXT NOT NULL DEFAULT 'SoftFix',
    direccion TEXT NOT NULL DEFAULT 'El Rosal, Loja, Ecuador',
    telefono_whatsapp TEXT NOT NULL DEFAULT '0969795598',
    whatsapp_url TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT 'jeremyfeijoo30@gmail.com',
    ruc_nit TEXT DEFAULT '',
    ruta_logo TEXT DEFAULT '',
    moneda_codigo TEXT NOT NULL DEFAULT 'USD',
    moneda_simbolo TEXT NOT NULL DEFAULT '$',
    iva_porcentaje REAL NOT NULL DEFAULT 15.00,
    aplicar_iva_por_defecto INTEGER NOT NULL DEFAULT 1,
    tema TEXT NOT NULL DEFAULT 'claro' CHECK (tema IN ('claro', 'oscuro')),
    tamano_letra TEXT NOT NULL DEFAULT 'normal' CHECK (tamano_letra IN ('pequeno', 'normal', 'grande')),
    idioma TEXT NOT NULL DEFAULT 'es' CHECK (idioma IN ('es', 'en')),
    frecuencia_respaldo TEXT NOT NULL DEFAULT 'diario' CHECK (frecuencia_respaldo IN ('diario', 'semanal', 'quincenal', 'mensual')),
    ruta_respaldo_externa TEXT DEFAULT '',
    ultimo_respaldo_en TEXT,
    clausulas_recepcion TEXT NOT NULL,
    acerca_de TEXT NOT NULL,
    google_client_id TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    username TEXT NOT NULL UNIQUE,
    email TEXT UNIQUE,
    password_hash TEXT,
    google_sub TEXT UNIQUE,
    rol TEXT NOT NULL DEFAULT 'admin' CHECK (rol IN ('admin', 'tecnico', 'recepcion')),
    activo INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS respaldos_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ruta_archivo TEXT NOT NULL,
    tamano_bytes INTEGER NOT NULL DEFAULT 0,
    tipo TEXT NOT NULL CHECK (tipo IN ('automatico', 'manual')),
    estado TEXT NOT NULL DEFAULT 'exitoso',
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS clientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre_completo TEXT NOT NULL,
    telefono TEXT NOT NULL,
    documento TEXT DEFAULT '',
    email TEXT DEFAULT '',
    notas TEXT DEFAULT '',
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_clientes_telefono ON clientes(telefono);
CREATE INDEX IF NOT EXISTS idx_clientes_nombre ON clientes(nombre_completo);

CREATE TABLE IF NOT EXISTS ordenes_servicio (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE RESTRICT,
    tecnico_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    tipo_dispositivo TEXT NOT NULL CHECK (tipo_dispositivo IN ('Laptop', 'CPU/Torre', 'Pantalla/Monitor', 'Impresora', 'Todo-en-Uno', 'Otro')),
    marca TEXT NOT NULL,
    modelo TEXT NOT NULL,
    numero_serie TEXT NOT NULL,
    sin_serie INTEGER NOT NULL DEFAULT 0,
    accesorios TEXT DEFAULT '',
    falla_reportada TEXT NOT NULL,
    estado_fisico TEXT NOT NULL,
    pin_contrasena TEXT DEFAULT '',
    prioridad TEXT NOT NULL DEFAULT 'Normal' CHECK (prioridad IN ('Normal', 'Urgente')),
    estado TEXT NOT NULL DEFAULT 'Recibido' CHECK (estado IN ('Recibido', 'En Diagnóstico', 'Esperando Repuesto', 'En Reparación', 'Listo para Entrega', 'Entregado', 'Sin Reparación')),
    mano_obra REAL NOT NULL DEFAULT 0.00,
    total_repuestos REAL NOT NULL DEFAULT 0.00,
    incluye_iva INTEGER NOT NULL DEFAULT 1,
    iva_porcentaje REAL NOT NULL DEFAULT 15.00,
    iva_monto REAL NOT NULL DEFAULT 0.00,
    total REAL NOT NULL DEFAULT 0.00,
    abono_inicial REAL NOT NULL DEFAULT 0.00,
    total_pagado REAL NOT NULL DEFAULT 0.00,
    saldo_pendiente REAL NOT NULL DEFAULT 0.00,
    diagnostico_tecnico TEXT DEFAULT '',
    proceso_realizado TEXT DEFAULT '',
    notas_internas TEXT DEFAULT '',
    fecha_ingreso TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    fecha_entrega TEXT,
    actualizado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_ordenes_codigo ON ordenes_servicio(codigo);
CREATE INDEX IF NOT EXISTS idx_ordenes_estado ON ordenes_servicio(estado);
CREATE INDEX IF NOT EXISTS idx_ordenes_cliente ON ordenes_servicio(cliente_id);
CREATE INDEX IF NOT EXISTS idx_ordenes_serie ON ordenes_servicio(numero_serie);

CREATE TABLE IF NOT EXISTS orden_imagenes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    orden_id INTEGER NOT NULL REFERENCES ordenes_servicio(id) ON DELETE CASCADE,
    etapa TEXT NOT NULL DEFAULT 'recepcion' CHECK (etapa IN ('recepcion', 'diagnostico', 'reparado')),
    ruta_relativa TEXT NOT NULL,
    ruta_miniatura TEXT NOT NULL,
    descripcion TEXT DEFAULT '',
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS orden_historial (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    orden_id INTEGER NOT NULL REFERENCES ordenes_servicio(id) ON DELETE CASCADE,
    usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    accion TEXT NOT NULL,
    estado_anterior TEXT,
    estado_nuevo TEXT,
    detalle TEXT DEFAULT '',
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS repuestos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    categoria TEXT NOT NULL CHECK (categoria IN ('Pantallas', 'Baterías', 'Discos SSD/RAM', 'Tintas/Tóner', 'Teclados', 'Conectores', 'Insumos', 'Otros')),
    compatibilidad TEXT DEFAULT '',
    stock_actual INTEGER NOT NULL DEFAULT 0 CHECK (stock_actual >= 0),
    stock_minimo INTEGER NOT NULL DEFAULT 1 CHECK (stock_minimo >= 0),
    precio_costo REAL NOT NULL DEFAULT 0.00,
    precio_venta REAL NOT NULL DEFAULT 0.00,
    ruta_imagen TEXT DEFAULT '',
    activo INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS proveedores_loja (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre_tienda TEXT NOT NULL,
    direccion TEXT DEFAULT '',
    telefono TEXT DEFAULT '',
    whatsapp TEXT DEFAULT '',
    especialidad TEXT DEFAULT '',
    horario TEXT DEFAULT '',
    notas TEXT DEFAULT '',
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS precios_referenciales_loja (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    categoria TEXT NOT NULL,
    nombre_repuesto TEXT NOT NULL,
    especificacion TEXT DEFAULT '',
    precio_min_usd REAL NOT NULL,
    precio_max_usd REAL NOT NULL,
    proveedor_id INTEGER REFERENCES proveedores_loja(id) ON DELETE SET NULL,
    fuente_nota TEXT DEFAULT '',
    actualizado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS orden_repuestos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    orden_id INTEGER NOT NULL REFERENCES ordenes_servicio(id) ON DELETE CASCADE,
    repuesto_id INTEGER REFERENCES repuestos(id) ON DELETE RESTRICT,
    proveedor_id INTEGER REFERENCES proveedores_loja(id) ON DELETE SET NULL,
    descripcion TEXT NOT NULL,
    cantidad INTEGER NOT NULL DEFAULT 1 CHECK (cantidad > 0),
    precio_costo_unitario REAL NOT NULL DEFAULT 0.00,
    precio_venta_unitario REAL NOT NULL DEFAULT 0.00,
    subtotal REAL NOT NULL DEFAULT 0.00,
    devuelto INTEGER NOT NULL DEFAULT 0,
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS movimientos_inventario (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repuesto_id INTEGER NOT NULL REFERENCES repuestos(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL CHECK (tipo IN ('entrada', 'salida_manual', 'uso_orden', 'devolucion_orden', 'venta_directa', 'ajuste')),
    cantidad INTEGER NOT NULL,
    costo_unitario REAL NOT NULL DEFAULT 0.00,
    orden_id INTEGER REFERENCES ordenes_servicio(id) ON DELETE SET NULL,
    motivo TEXT DEFAULT '',
    usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS ventas_directas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    cliente_id INTEGER REFERENCES clientes(id) ON DELETE SET NULL,
    subtotal REAL NOT NULL DEFAULT 0.00,
    iva_monto REAL NOT NULL DEFAULT 0.00,
    total REAL NOT NULL DEFAULT 0.00,
    metodo_pago TEXT NOT NULL CHECK (metodo_pago IN ('Efectivo', 'Transferencia/Depósito', 'QR (Deuna/Ahorita)', 'Tarjeta')),
    usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS venta_directa_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    venta_id INTEGER NOT NULL REFERENCES ventas_directas(id) ON DELETE CASCADE,
    repuesto_id INTEGER NOT NULL REFERENCES repuestos(id) ON DELETE RESTRICT,
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    precio_unitario REAL NOT NULL,
    subtotal REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS caja_sesiones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_apertura_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    usuario_cierre_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    fecha_apertura TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    fecha_cierre TEXT,
    monto_inicial_efectivo REAL NOT NULL DEFAULT 0.00,
    total_ingresos_efectivo REAL NOT NULL DEFAULT 0.00,
    total_egresos_efectivo REAL NOT NULL DEFAULT 0.00,
    total_transferencia REAL NOT NULL DEFAULT 0.00,
    total_qr REAL NOT NULL DEFAULT 0.00,
    total_tarjeta REAL NOT NULL DEFAULT 0.00,
    saldo_esperado_efectivo REAL NOT NULL DEFAULT 0.00,
    efectivo_contado REAL,
    diferencia_efectivo REAL,
    estado TEXT NOT NULL DEFAULT 'abierta' CHECK (estado IN ('abierta', 'cerrada')),
    notas_cierre TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS movimientos_caja (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sesion_id INTEGER NOT NULL REFERENCES caja_sesiones(id) ON DELETE RESTRICT,
    orden_id INTEGER REFERENCES ordenes_servicio(id) ON DELETE SET NULL,
    venta_id INTEGER REFERENCES ventas_directas(id) ON DELETE SET NULL,
    tipo TEXT NOT NULL CHECK (tipo IN ('ingreso', 'egreso', 'reembolso')),
    concepto TEXT NOT NULL,
    metodo_pago TEXT NOT NULL CHECK (metodo_pago IN ('Efectivo', 'Transferencia/Depósito', 'QR (Deuna/Ahorita)', 'Tarjeta')),
    monto REAL NOT NULL CHECK (monto > 0),
    comprobante TEXT DEFAULT '',
    usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_mov_caja_sesion ON movimientos_caja(sesion_id);
"""


def init_db(db_path: Path | None = None) -> None:
    """Inicializa tablas, configuración SoftFix, usuario administrador y guía de Loja."""
    from app.security import hash_password

    with get_db(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

        ord_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(ordenes_servicio)").fetchall()
        }
        if "proceso_realizado" not in ord_cols:
            conn.execute("ALTER TABLE ordenes_servicio ADD COLUMN proceso_realizado TEXT DEFAULT ''")

        cfg_exists = conn.execute("SELECT 1 FROM configuracion WHERE id = 1").fetchone()
        if not cfg_exists:
            conn.execute(
                """
                INSERT INTO configuracion (
                    id, nombre_taller, direccion, telefono_whatsapp, whatsapp_url,
                    email, moneda_codigo, moneda_simbolo, iva_porcentaje,
                    aplicar_iva_por_defecto, tema, tamano_letra, idioma,
                    frecuencia_respaldo, clausulas_recepcion, acerca_de, google_client_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    1,
                    "SoftFix",
                    "El Rosal, Loja, Ecuador",
                    "0969795598",
                    DEFAULT_WHATSAPP_URL,
                    "jeremyfeijoo30@gmail.com",
                    "USD",
                    "$",
                    15.00,
                    1,
                    "claro",
                    "normal",
                    "es",
                    "diario",
                    DEFAULT_CLAUSULAS_RECEPCION,
                    DEFAULT_ACERCA_DE,
                    config.GOOGLE_CLIENT_ID,
                ),
            )

        user_exists = conn.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone()
        if not user_exists:
            conn.execute(
                """
                INSERT INTO usuarios (nombre, username, email, password_hash, rol, activo)
                VALUES (?, ?, ?, ?, 'admin', 1)
                """,
                (
                    "Administrador SoftFix",
                    "admin",
                    "jeremyfeijoo30@gmail.com",
                    hash_password("softfix2026"),
                ),
            )

        prov_exists = conn.execute("SELECT 1 FROM proveedores_loja LIMIT 1").fetchone()
        if not prov_exists:
            prov_map: dict[str, int] = {}
            for prov in SEED_PROVEEDORES_LOJA:
                cur = conn.execute(
                    """
                    INSERT INTO proveedores_loja (
                        nombre_tienda, direccion, telefono, whatsapp, especialidad, horario, notas
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        prov["nombre_tienda"],
                        prov["direccion"],
                        prov["telefono"],
                        prov["whatsapp"],
                        prov["especialidad"],
                        prov["horario"],
                        prov["notas"],
                    ),
                )
                prov_map[prov["nombre_tienda"]] = int(cur.lastrowid)

            for item in SEED_PRECIOS_LOJA:
                prov_id = prov_map.get(item["proveedor_nombre"])
                conn.execute(
                    """
                    INSERT INTO precios_referenciales_loja (
                        categoria, nombre_repuesto, especificacion,
                        precio_min_usd, precio_max_usd, proveedor_id, fuente_nota
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["categoria"],
                        item["nombre_repuesto"],
                        item["especificacion"],
                        item["precio_min_usd"],
                        item["precio_max_usd"],
                        prov_id,
                        item["fuente_nota"],
                    ),
                )
