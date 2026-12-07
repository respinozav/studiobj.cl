import base64
import io
import os
from typing import Optional
from PIL import Image, ImageOps

MAX_IMAGE_BYTES = 400 * 1024  # 400 KB
MAX_INPUT_BYTES = 10 * 1024 * 1024  # 10 MB
JPEG_SIGNATURE = b"\xff\xd8\xff"
QUALITY_STEPS = (85, 76, 68, 58, 48, 38)
DEFAULT_WATERMARK_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets",
    "logo-watermark.png",
)


def strip_data_uri_prefix(raw_value: str) -> str:
    """Extrae el payload Base64 puro si viene con prefijo data:image/...;base64,."""
    value = raw_value.strip()
    if value.startswith("data:") and ";base64," in value:
        return value.split(";base64,", 1)[1]
    return value


def decode_and_validate_jpeg_base64(raw_value: str, max_bytes: Optional[int] = None) -> bytes:
    """Decodifica Base64 (puro o Data URI) y valida firma real JPEG (0xFF 0xD8 0xFF)."""
    b64_payload = strip_data_uri_prefix(raw_value)
    try:
        raw_bytes = base64.b64decode(b64_payload, validate=True)
    except Exception as exc:
        raise ValueError("El contenido Base64 de la imagen no es válido.") from exc

    if not raw_bytes.startswith(JPEG_SIGNATURE):
        raise ValueError("El archivo no es un JPEG válido (firma binaria incorrecta; solo se permite JPG/JPEG real).")

    if max_bytes is not None and len(raw_bytes) > max_bytes:
        max_kb = max_bytes // 1024
        actual_kb = round(len(raw_bytes) / 1024, 1)
        raise ValueError(f"La imagen excede el límite máximo permitido de {max_kb} KB (actual: {actual_kb} KB).")

    return raw_bytes


def _apply_corner_watermark(
    img: Image.Image,
    watermark_path: str,
    opacity: float = 0.72,
) -> Image.Image:
    """Superpone el logo como sello de agua en la esquina inferior derecha."""
    if not watermark_path or not os.path.isfile(watermark_path):
        return img

    with Image.open(watermark_path) as wm_raw:
        wm = wm_raw.convert("RGBA")
        short_side = min(img.width, img.height)
        target_size = max(44, min(150, int(short_side * 0.14)))
        wm.thumbnail((target_size, target_size), Image.Resampling.LANCZOS)

        # Ajustar opacidad respetando el canal alfa original del logo
        alpha_channel = wm.getchannel("A").point(lambda a: int(a * opacity))
        wm.putalpha(alpha_channel)

        margin = max(12, int(short_side * 0.03))
        pos_x = max(0, img.width - wm.width - margin)
        pos_y = max(0, img.height - wm.height - margin)

        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        overlay.paste(wm, (pos_x, pos_y), wm)

        composited = Image.alpha_composite(img.convert("RGBA"), overlay)
        return composited.convert("RGB")


def _encode_jpeg(img: Image.Image, quality: int) -> bytes:
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def compress_jpeg_to_max_bytes(
    raw_bytes: bytes,
    max_bytes: int = MAX_IMAGE_BYTES,
    watermark_path: Optional[str] = DEFAULT_WATERMARK_PATH,
    apply_watermark: bool = True,
) -> bytes:
    """Optimiza un JPEG real a <= max_bytes (400 KB) aplicando sello de agua inferior derecho."""
    if not raw_bytes.startswith(JPEG_SIGNATURE):
        raise ValueError("El archivo no es un JPEG válido (firma binaria incorrecta).")

    with Image.open(io.BytesIO(raw_bytes)) as opened:
        img = ImageOps.exif_transpose(opened)
        if img.mode != "RGB":
            img = img.convert("RGB")

    if apply_watermark and watermark_path:
        img = _apply_corner_watermark(img, watermark_path)

    working = img
    while True:
        for quality in QUALITY_STEPS:
            data = _encode_jpeg(working, quality)
            if len(data) <= max_bytes:
                return data

        # Si incluso en quality 38 supera el límite, reducir dimensiones al 80% y reintentar
        next_w = int(working.width * 0.8)
        next_h = int(working.height * 0.8)
        if next_w < 100 or next_h < 100:
            # Retornar el mejor esfuerzo si la imagen ya es muy pequeña
            return _encode_jpeg(working, QUALITY_STEPS[-1])

        working = working.resize((next_w, next_h), Image.Resampling.LANCZOS)
