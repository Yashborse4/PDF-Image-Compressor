"""PDF text search, redaction, watermarking, annotation, and content insertion services."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import fitz


def add_annotation(
    file_path: str | Path,
    output_path: str | Path,
    annotation_type: str = "watermark",
    text: str = "",
    page_numbers: Optional[List[int]] = None,
    font_size: int = 24,
    opacity: float = 0.5,
    color_rgb: Tuple[float, float, float] = (0.8, 0.2, 0.2),
) -> str:
    """Add annotations, watermarks, headers, footers, or stamp text to PDF pages."""
    src_p = Path(file_path)
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(str(src_p))
    total = len(doc)
    pages_to_apply = page_numbers if page_numbers is not None else list(range(total))

    for p_idx in pages_to_apply:
        if 0 <= p_idx < total:
            page = doc[p_idx]
            rect = page.rect

            if annotation_type == "watermark":
                pt = fitz.Point(rect.width * 0.25, rect.height * 0.55)
                page.insert_text(pt, text, fontsize=font_size, color=color_rgb, fill_opacity=opacity)
            elif annotation_type == "header":
                pt = fitz.Point(rect.width * 0.5 - (len(text) * font_size * 0.25), 36)
                page.insert_text(pt, text, fontsize=font_size, color=color_rgb, fill_opacity=opacity)
            elif annotation_type == "footer":
                pt = fitz.Point(rect.width * 0.5 - (len(text) * font_size * 0.25), rect.height - 30)
                page.insert_text(pt, text, fontsize=font_size, color=color_rgb, fill_opacity=opacity)
            elif annotation_type == "stamp":
                stamp_rect = fitz.Rect(rect.width - 200, 30, rect.width - 30, 80)
                page.draw_rect(stamp_rect, color=color_rgb, width=2)
                pt = fitz.Point(rect.width - 190, 60)
                page.insert_text(pt, text, fontsize=font_size, color=color_rgb, fill_opacity=opacity)

    doc.save(str(out_p), garbage=3, deflate=True)
    doc.close()
    return str(out_p)


def add_text_watermark(
    file_path: str | Path,
    output_path: str | Path,
    watermark_text: str,
    font_size: int = 40,
    opacity: float = 0.3,
    color: Tuple[float, float, float] = (0.7, 0.7, 0.7),
) -> str:
    """Add a diagonal text watermark across every page of a PDF using PyMuPDF."""
    src_p = Path(file_path)
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(str(src_p))
    for page in doc:
        rect = page.rect
        p = fitz.Point(rect.width / 4, rect.height / 2)
        page.insert_text(
            p,
            watermark_text,
            fontsize=font_size,
            color=color,
            fill_opacity=opacity,
        )

    doc.save(str(out_p), garbage=3, deflate=True)
    doc.close()
    return str(out_p)


def search_text_in_pdf(
    file_path: str | Path,
    query: str,
    password: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Search for occurrences of query in the PDF and return page indices and bounding boxes."""
    if not query.strip():
        return []

    doc = fitz.open(str(file_path))
    if doc.is_encrypted and password:
        doc.authenticate(password)

    results = []
    for p_idx, page in enumerate(doc):
        for r in page.search_for(query):
            results.append({
                "page": p_idx,
                "rect": (r.x0, r.y0, r.x1, r.y1),
                "text": query,
            })

    doc.close()
    return results


def redact_and_replace_text(
    file_path: str | Path,
    output_path: str | Path,
    search_term: str,
    replacement_text: Optional[str] = None,
    fill_color: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Dict[str, Any]:
    """True PDF redaction & in-place text replacement."""
    src_p = Path(file_path)
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(str(src_p))
    total_occurrences = 0

    for page in doc:
        rects = page.search_for(search_term)
        for r in rects:
            total_occurrences += 1
            if replacement_text is not None:
                page.add_redact_annot(r, text=replacement_text, fill=(1, 1, 1), text_color=(0, 0, 0))
            else:
                page.add_redact_annot(r, fill=fill_color)
        page.apply_redactions()

    doc.save(str(out_p), garbage=3, deflate=True)
    doc.close()

    return {
        "output_file": str(out_p),
        "occurrences_redacted": total_occurrences,
        "search_term": search_term,
        "replaced_with": replacement_text,
    }


def insert_content_on_page(
    file_path: str | Path,
    output_path: str | Path,
    page_index: int,
    items: List[Dict[str, Any]],
) -> str:
    """Apply text, highlight, shape, or image items to a specific PDF page."""
    src_p = Path(file_path)
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(str(src_p))
    if 0 <= page_index < len(doc):
        page = doc[page_index]

        for item in items:
            itype = item.get("type")
            coords = item.get("rect", (50, 50, 200, 100))
            rect = fitz.Rect(*coords)

            if itype == "text":
                page.insert_textbox(
                    rect,
                    item.get("text", ""),
                    fontsize=item.get("fontsize", 12),
                    color=item.get("color", (0, 0, 0)),
                )
            elif itype == "highlight":
                annot = page.add_highlight_annot(rect)
                annot.set_colors(stroke=item.get("color", (1, 1, 0)))
                annot.update()
            elif itype == "shape":
                page.draw_rect(rect, color=item.get("border_color", (1, 0, 0)), width=item.get("width", 2))
            elif itype == "image":
                img_p = item.get("image_path")
                if img_p and Path(img_p).exists():
                    page.insert_image(rect, filename=str(img_p))

    doc.save(str(out_p), garbage=3, deflate=True)
    doc.close()
    return str(out_p)
