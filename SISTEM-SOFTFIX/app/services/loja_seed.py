"""Datos iniciales de SoftFix (cláusulas legales, Acerca de y directorio referencial de Loja, Ecuador)."""

DEFAULT_WHATSAPP_URL = (
    "https://wa.me/593969795598?text=Hola,%20quisiera%20consultar%20por%20una%20reparaci%C3%B3n"
)

DEFAULT_CLAUSULAS_RECEPCION = (
    "1. Diagnóstico y Presupuesto: Todo equipo ingresado pasa por una revisión técnica inicial. "
    "En caso de requerir repuestos o trabajos adicionales al valor estimado, nos comunicaremos "
    "previamente con el cliente por teléfono o WhatsApp para su aprobación.\n"
    "2. Respaldo de Información: SoftFix cuida la integridad de sus equipos, pero no se responsabiliza "
    "por la pérdida de datos, software o configuraciones previas al ingreso. Recomendamos mantener "
    "copias de seguridad de su información importante.\n"
    "3. Garantía del Servicio: Las reparaciones realizadas cuentan con 30 días de garantía sobre "
    "la mano de obra y el fallo específico atendido. La garantía no cubre daños por golpes, humedad, "
    "variaciones de voltaje ni manipulación por terceros.\n"
    "4. Retiro de Equipos: Una vez notificado que el equipo está listo para entrega o sin reparación, "
    "el cliente dispone de hasta 45 días calendario para retirarlo presentando este comprobante. "
    "Pasado ese plazo, SoftFix no se responsabiliza por deterioro o almacenamiento prolongado."
)

DEFAULT_ACERCA_DE = (
    "SoftFix es un taller técnico especializado ubicado en El Rosal, Loja, Ecuador, dedicado al "
    "diagnóstico, mantenimiento preventivo y reparación de laptops, computadoras de escritorio (CPU), "
    "monitores, impresoras y periféricos.\n\n"
    "Trabajamos con transparencia desde la recepción de cada equipo, documentando su estado físico "
    "mediante registro fotográfico, control preciso de repuestos e historial técnico completo para "
    "brindar confianza y respaldo a nuestros clientes."
)

SEED_PROVEEDORES_LOJA = [
    {
        "nombre_tienda": "Triple C Tecnología y Servicio Técnico",
        "direccion": "Ciudad de Loja, Ecuador (zona centro)",
        "telefono": "07-2572626 / 07-2585084",
        "whatsapp": "0999858784",
        "especialidad": "Repuestos de laptops, PC de escritorio, impresoras y microsoldadura",
        "horario": "Lun-Vie 08:30 - 18:30 / Sáb 09:00 - 13:00",
        "notas": "Referencia local en Loja para pantallas, partes de impresora y soporte técnico.",
    },
    {
        "nombre_tienda": "iTC Tecnología (iTC Store Loja)",
        "direccion": "Ciudad de Loja, Ecuador",
        "telefono": "",
        "whatsapp": "",
        "especialidad": "Laptops, PC, All-in-One, SSD, RAM, cargadores y periféricos",
        "horario": "Lun-Sáb horario comercial",
        "notas": "Venta de componentes nuevos, almacenamiento, memorias y accesorios.",
    },
    {
        "nombre_tienda": "Computron (Sucursal Loja)",
        "direccion": "Ciudad de Loja, Ecuador",
        "telefono": "",
        "whatsapp": "",
        "especialidad": "Equipos nuevos, impresoras, tintas originales y periféricos",
        "horario": "Lun-Sáb horario comercial",
        "notas": "Cadena nacional con stock local de impresoras, tintas y accesorios.",
    },
    {
        "nombre_tienda": "Compuahorro Ecuador (Envíos a Loja)",
        "direccion": "Importador nacional con envíos a Loja (24-48h)",
        "telefono": "",
        "whatsapp": "",
        "especialidad": "Repuestos específicos para laptop: pantallas, teclados, baterías, flex, bisagras",
        "horario": "Atención online / envíos por Servientrega o Cooperativa Loja",
        "notas": "Útil cuando el repuesto por número de parte no se encuentra en stock físico en Loja.",
    },
    {
        "nombre_tienda": "Reparándolo Ecuador / Partes PC (Envíos a Loja)",
        "direccion": "Importadores nacionales con despacho a Loja",
        "telefono": "",
        "whatsapp": "",
        "especialidad": "Pantallas LED/IPS, baterías OEM/genéricas, cargadores originales, ventiladores",
        "horario": "Atención online",
        "notas": "Verificar siempre part number y pines del conector antes de ordenar.",
    },
]

SEED_PRECIOS_LOJA = [
    {
        "categoria": "Discos SSD/RAM",
        "nombre_repuesto": "SSD 240 GB / 256 GB (SATA 2.5\" o M.2)",
        "especificacion": "Kingston / Crucial / WD Green (Referencia Ecuador)",
        "precio_min_usd": 25.00,
        "precio_max_usd": 40.00,
        "proveedor_nombre": "iTC Tecnología (iTC Store Loja)",
        "fuente_nota": "Rango referencial sin instalación; varía según marca y si incluye IVA.",
    },
    {
        "categoria": "Discos SSD/RAM",
        "nombre_repuesto": "SSD 480 GB / 500 GB (SATA o NVMe M.2)",
        "especificacion": "NVMe Gen3/Gen4 o SATA",
        "precio_min_usd": 45.00,
        "precio_max_usd": 70.00,
        "proveedor_nombre": "iTC Tecnología (iTC Store Loja)",
        "fuente_nota": "Rango referencial en mercado ecuatoriano.",
    },
    {
        "categoria": "Discos SSD/RAM",
        "nombre_repuesto": "SSD 1 TB (NVMe M.2 / SATA)",
        "especificacion": "Kingston NV2/NV3, Crucial P3, WD",
        "precio_min_usd": 75.00,
        "precio_max_usd": 130.00,
        "proveedor_nombre": "iTC Tecnología (iTC Store Loja)",
        "fuente_nota": "Rango referencial en Ecuador.",
    },
    {
        "categoria": "Discos SSD/RAM",
        "nombre_repuesto": "Memoria RAM 8 GB DDR4 Laptop/PC",
        "especificacion": "SO-DIMM / UDIMM 2666-3200 MHz",
        "precio_min_usd": 25.00,
        "precio_max_usd": 40.00,
        "proveedor_nombre": "iTC Tecnología (iTC Store Loja)",
        "fuente_nota": "Rango referencial en Ecuador.",
    },
    {
        "categoria": "Discos SSD/RAM",
        "nombre_repuesto": "Memoria RAM 16 GB DDR4 / 8 GB DDR5",
        "especificacion": "SO-DIMM laptop moderna",
        "precio_min_usd": 35.00,
        "precio_max_usd": 70.00,
        "proveedor_nombre": "iTC Tecnología (iTC Store Loja)",
        "fuente_nota": "8 GB DDR5 ($35-$50), 16 GB DDR4 ($45-$70).",
    },
    {
        "categoria": "Pantallas",
        "nombre_repuesto": "Pantalla Laptop 14.0\" o 15.6\" Estándar",
        "especificacion": "HD o FHD Slim 30/40 pines (sin instalación)",
        "precio_min_usd": 70.00,
        "precio_max_usd": 120.00,
        "proveedor_nombre": "Triple C Tecnología y Servicio Técnico",
        "fuente_nota": "Confirmar pines, resolución y orejas de sujeción; mano de obra aparte ($15-$30).",
    },
    {
        "categoria": "Pantallas",
        "nombre_repuesto": "Pantalla Laptop Gamer 144Hz o Táctil",
        "especificacion": "IPS FHD 144Hz / Touch / 2 en 1",
        "precio_min_usd": 130.00,
        "precio_max_usd": 250.00,
        "proveedor_nombre": "Compuahorro Ecuador (Envíos a Loja)",
        "fuente_nota": "Bajo pedido por número de parte exacto.",
    },
    {
        "categoria": "Baterías",
        "nombre_repuesto": "Batería Laptop Compatible/Genérica",
        "especificacion": "HP, Lenovo, Dell, Asus, Acer estándar",
        "precio_min_usd": 35.00,
        "precio_max_usd": 65.00,
        "proveedor_nombre": "Reparándolo Ecuador / Partes PC (Envíos a Loja)",
        "fuente_nota": "Verificar modelo exacto y voltaje.",
    },
    {
        "categoria": "Baterías",
        "nombre_repuesto": "Batería Laptop Original / Alta Gama",
        "especificacion": "OEM original o MacBook",
        "precio_min_usd": 70.00,
        "precio_max_usd": 140.00,
        "proveedor_nombre": "Compuahorro Ecuador (Envíos a Loja)",
        "fuente_nota": "Importación bajo pedido según modelo.",
    },
    {
        "categoria": "Teclados",
        "nombre_repuesto": "Teclado Interno para Laptop (Español)",
        "especificacion": "Estándar sin retroiluminación / retroiluminado",
        "precio_min_usd": 22.00,
        "precio_max_usd": 55.00,
        "proveedor_nombre": "Compuahorro Ecuador (Envíos a Loja)",
        "fuente_nota": "Teclados remachados requieren mayor mano de obra.",
    },
    {
        "categoria": "Conectores",
        "nombre_repuesto": "Cargador para Laptop (Original / Genérico)",
        "especificacion": "45W / 65W / 90W (HP, Dell, Lenovo, Asus)",
        "precio_min_usd": 18.00,
        "precio_max_usd": 45.00,
        "proveedor_nombre": "iTC Tecnología (iTC Store Loja)",
        "fuente_nota": "Genérico $18-$25; Original $32-$45.",
    },
    {
        "categoria": "Tintas/Tóner",
        "nombre_repuesto": "Botellas de Tinta Sistema Continuo (Epson/Canon)",
        "especificacion": "Original 504 / 544 / GI-190 / genérica",
        "precio_min_usd": 6.00,
        "precio_max_usd": 14.00,
        "proveedor_nombre": "Computron (Sucursal Loja)",
        "fuente_nota": "Precio unitario por color; original ~$10-$14.",
    },
    {
        "categoria": "Insumos",
        "nombre_repuesto": "Pasta Térmica Alto Rendimiento (Arctic MX-4 / similar)",
        "especificacion": "Jeringa 4g",
        "precio_min_usd": 7.00,
        "precio_max_usd": 14.00,
        "proveedor_nombre": "iTC Tecnología (iTC Store Loja)",
        "fuente_nota": "Insumo esencial para mantenimiento preventivo.",
    },
]
