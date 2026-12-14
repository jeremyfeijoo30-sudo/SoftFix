"""Servicio de optimización y almacenamiento local de imágenes (Software Verde)."""

from __future__ import annotations

import io
import uuid
from pathlib import Path

from PIL import Image, ImageOps

from app import config

MAX_FULL_PX = 1280
MAX_THUMB_PX = 240
MAX_LOGO_PX = 512


def _open_oriented_image(raw_bytes: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(raw_bytes))
    img = ImageOps.exif_transpose(img)
    return img


def save_order_image(order_id: int, raw_bytes: bytes) -> tuple[str, str]:
    """Guarda imagen optimizada (WebP) y miniatura para una orden; retorna rutas relativas."""
    img = _open_oriented_image(raw_bytes)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    elif img.mode == "RGBA":
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[3])
        img = bg

    target_dir = config.UPLOADS_ORDENES_DIR / str(order_id)
    target_dir.mkdir(parents=True, exist_ok=True)

    uid = uuid.uuid4().hex[:10]
    full_name = f"img_{uid}.webp"
    thumb_name = f"thumb_{uid}.webp"

    full_img = img.copy()
    full_img.thumbnail((MAX_FULL_PX, MAX_FULL_PX), Image.Resampling.LANCZOS)
    full_img.save(target_dir / full_name, format="WEBP", quality=80, method=4)

    thumb_img = img.copy()
    thumb_img.thumbnail((MAX_THUMB_PX, MAX_THUMB_PX), Image.Resampling.LANCZOS)
    thumb_img.save(target_dir / thumb_name, format="WEBP", quality=75, method=4)

    return (
        f"uploads/ordenes/{order_id}/{full_name}",
        f"uploads/ordenes/{order_id}/{thumb_name}",
    )


def save_inventory_image(part_id: int, raw_bytes: bytes) -> str:
    """Guarda foto referencial optimizada (WebP) de un repuesto; retorna ruta relativa."""
    img = _open_oriented_image(raw_bytes)
    if img.mode != "RGB":
        img = img.convert("RGB")
    target_dir = config.UPLOADS_INVENTARIO_DIR / str(part_id)
    target_dir.mkdir(parents=True, exist_ok=True)

    file_name = f"part_{uuid.uuid4().hex[:10]}.webp"
    img.thumbnail((MAX_FULL_PX, MAX_FULL_PX), Image.Resampling.LANCZOS)
    img.save(target_dir / file_name, format="WEBP", quality=80, method=4)
    return f"uploads/inventario/{part_id}/{file_name}"


def save_logo_image(raw_bytes: bytes) -> str:
    """Guarda el logotipo del taller optimizado preservando transparencia; retorna ruta relativa."""
    img = _open_oriented_image(raw_bytes)
    if img.mode not in ("RGBA", "RGB"):
        img = img.convert("RGBA")
    img.thumbnail((MAX_LOGO_PX, MAX_LOGO_PX), Image.Resampling.LANCZOS)

    config.UPLOADS_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    file_name = f"logo_{uuid.uuid4().hex[:8]}.webp"
    img.save(config.UPLOADS_CONFIG_DIR / file_name, format="WEBP", quality=85, lossless=False)
    return f"uploads/config/{file_name}"


def delete_relative_file(rel_path: str | None) -> None:
    """Elimina de forma segura un archivo dentro de uploads/."""
    if not rel_path:
        return
    clean = rel_path.lstrip("/").replace("\\", "/")
    if not clean.startswith("uploads/"):
        return
    full_path = (config.BASE_DIR / clean).resolve()
    try:
        full_path.relative_to(config.UPLOADS_DIR.resolve())
    except ValueError:
        return
    if full_path.exists() and full_path.is_file():
        full_path.unlink()
