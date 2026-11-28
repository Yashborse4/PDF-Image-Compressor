"""PDF and image document inspection & rendering services."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Dict, Optional

import fitz
from PIL import Image, ImageOps

from docutools.core.validator import SUPPORTED_IMAGE_EXTENSIONS


def open_as_pdf_doc(file_path: str | Path, password: Optional[str] = None) -> fitz.Document:
    """Open a PDF directly, or wrap an image file into a single-page A4-width PDF."""
    p = Path(file_path)
    if p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS:
        with Image.open(str(p)) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, (255, 255, 255))
                rgba = im.convert("RGBA")
                bg.paste(rgba, mask=rgba.split()[-1])
                im = bg
            elif im.mode != "RGB":
                im = im.convert("RGB")
            img_w, img_h = max(im.width, 1), max(im.height, 1)
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            png_bytes = buf.getvalue()

        page_w = 595.0
        page_h = round(page_w * (img_h / img_w), 2)
        doc = fitz.open()
        page = doc.new_page(width=page_w, height=page_h)
        page.insert_image(fitz.Rect(0, 0, page_w, page_h), stream=png_bytes)
        return doc

    doc = fitz.open(str(p))
    if doc.is_encrypted and password:
        doc.authenticate(password)
    return doc


def get_document_info(file_path: str | Path, password: Optional[str] = None) -> Dict[str, Any]:
    """Inspect and return PDF or image metadata, page count, and encryption status."""
    p = Path(file_path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")

    doc = open_as_pdf_doc(p, password=password)
    try:
        if doc.is_encrypted and not password:
            return {
                "file_path": str(p),
                "file_name": p.name,
                "file_size": p.stat().st_size,
                "is_encrypted": True,
                "page_count": 0,
                "metadata": {},
                "pages_info": [],
            }

        page_count = len(doc)
        pages_info = []
        for i in range(page_count):
            page = doc[i]
            rect = page.rect
            pages_info.append({
                "page_number": i + 1,
                "width": rect.width,
                "height": rect.height,
                "rotation": page.rotation,
            })

        return {
            "file_path": str(p),
            "file_name": p.name,
            "file_size": p.stat().st_size,
            "is_encrypted": doc.is_encrypted,
            "page_count": page_count,
            "metadata": doc.metadata,
            "pages_info": pages_info,
        }
    finally:
        doc.close()


def render_page_thumbnail(
    file_path: str | Path,
    page_index: int,
    target_width: int = 180,
    password: Optional[str] = None,
) -> bytes:
    """Render a single PDF page or image thumbnail as PNG bytes."""
    doc = open_as_pdf_doc(file_path, password=password)
    try:
        if page_index < 0 or page_index >= len(doc):
            raise IndexError(f"Page index {page_index} out of bounds (0..{len(doc)-1})")
        page = doc[page_index]
        scale = target_width / max(page.rect.width, 1.0)
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()


def render_page_hires(
    file_path: str | Path,
    page_index: int,
    zoom: float = 1.5,
    rotation: int = 0,
    password: Optional[str] = None,
) -> bytes:
    """Render high-resolution page image as PNG bytes for canvas editing and inspection."""
    doc = open_as_pdf_doc(file_path, password=password)
    try:
        if page_index < 0 or page_index >= len(doc):
            raise IndexError("Page index out of bounds")
        page = doc[page_index]
        matrix = fitz.Matrix(zoom, zoom)
        if rotation % 360 != 0:
            matrix = matrix.prerotate(rotation % 360)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()
