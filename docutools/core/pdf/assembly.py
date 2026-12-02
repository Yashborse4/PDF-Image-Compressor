"""PDF assembly, merging, splitting, extraction, rotation, and compression services."""

from __future__ import annotations

import io
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import fitz
import pikepdf
import pypdf
from PIL import Image

from docutools.core.pdf.rendering import open_as_pdf_doc
from docutools.core.pdf.security import protect_pdf
from docutools.core.pdf.signing_service import sign_pdf


def assemble_pdf(
    pages_spec: Sequence[Dict[str, Any]],
    output_path: str | Path,
    compress: bool = False,
    compress_profile: str = "medium",
    user_password: Optional[str] = None,
    owner_password: Optional[str] = None,
    allow_printing: bool = True,
    allow_copying: bool = True,
    watermark_text: Optional[str] = None,
    watermark_opacity: float = 0.3,
    watermark_size: int = 40,
    sign_certificate_path: Optional[str | Path] = None,
    sign_password: Optional[str] = None,
    sign_reason: Optional[str] = None,
    sign_location: Optional[str] = None,
    sign_visible: bool = False,
    sign_page_index: int = 0,
    sign_rect: Optional[Tuple[float, float, float, float]] = None,
    sign_image_path: Optional[str | Path] = None,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """Assemble a new PDF from pages and images, applying order, rotations, watermark, shrink, sign, and lock."""
    if not pages_spec:
        raise ValueError("No pages specified to assemble.")

    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    total_pages = len(pages_spec)

    out_doc = fitz.open()
    open_docs: Dict[str, fitz.Document] = {}

    try:
        for idx, spec in enumerate(pages_spec):
            if progress_callback:
                pct = int(((idx + 1) / max(total_pages, 1)) * 40)
                progress_callback(pct, f"Assembling page {idx + 1} of {total_pages}...")

            src_str = str(spec["source_file"])
            if src_str not in open_docs:
                open_docs[src_str] = open_as_pdf_doc(src_str)

            src_doc = open_docs[src_str]
            orig_idx = int(spec["orig_index"])
            rotation = int(spec.get("rotation", 0)) % 360

            out_doc.insert_pdf(src_doc, from_page=orig_idx, to_page=orig_idx)
            inserted_page = out_doc[-1]

            if rotation != 0:
                inserted_page.set_rotation((inserted_page.rotation + rotation) % 360)

            if watermark_text and watermark_text.strip():
                rect = inserted_page.rect
                pt = fitz.Point(rect.width * 0.2, rect.height * 0.5)
                inserted_page.insert_text(
                    pt,
                    watermark_text.strip(),
                    fontsize=watermark_size,
                    color=(0.6, 0.6, 0.6),
                    fill_opacity=watermark_opacity,
                )
    finally:
        for d in open_docs.values():
            d.close()

    temp_files: List[str] = []
    try:
        if not compress and not user_password and not owner_password and not sign_certificate_path:
            if progress_callback:
                progress_callback(90, "Writing final PDF...")
            out_doc.save(
                str(out_p),
                garbage=3,
                deflate=True,
                deflate_images=False,
                deflate_fonts=False,
                clean=False,
                preserve_metadata=True,
            )
            out_doc.close()
        else:
            tf_stage1 = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
            tf_stage1.close()
            temp_files.append(tf_stage1.name)

            if progress_callback:
                progress_callback(50, "Saving base assembled PDF...")
            out_doc.save(
                tf_stage1.name,
                garbage=3,
                deflate=True,
                deflate_images=False,
                deflate_fonts=False,
                clean=False,
                preserve_metadata=True,
            )
            out_doc.close()
            current_file = tf_stage1.name

            if compress:
                if progress_callback:
                    progress_callback(65, "Shrinking PDF streams and images...")
                tf_stage2 = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
                tf_stage2.close()
                temp_files.append(tf_stage2.name)
                compress_pdf(current_file, tf_stage2.name, quality_level=compress_profile)
                current_file = tf_stage2.name

            if sign_certificate_path:
                if user_password or owner_password:
                    raise ValueError(
                        "Cannot apply digital signature and AES-256 password encryption simultaneously. "
                        "Digital signatures authenticate document integrity and require unencrypted content."
                    )
                if progress_callback:
                    progress_callback(80, "Applying digital signature...")
                tf_signed = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
                tf_signed.close()
                temp_files.append(tf_signed.name)
                sign_pdf(
                    file_path=current_file,
                    output_path=tf_signed.name,
                    certificate_path=sign_certificate_path,
                    password=sign_password,
                    reason=sign_reason,
                    location=sign_location,
                    visible=sign_visible,
                    page_index=sign_page_index,
                    rect=sign_rect,
                    image_path=sign_image_path,
                )
                current_file = tf_signed.name

            if user_password or owner_password:
                if progress_callback:
                    progress_callback(85, "Applying password protection...")
                protect_pdf(
                    file_path=current_file,
                    output_path=out_p,
                    user_password=user_password or "",
                    owner_password=owner_password or user_password or "",
                    allow_printing=allow_printing,
                    allow_copying=allow_copying,
                )
            else:
                if progress_callback:
                    progress_callback(90, "Writing final PDF...")
                shutil.move(current_file, str(out_p))
    finally:
        for tf in temp_files:
            if os.path.exists(tf):
                try:
                    os.remove(tf)
                except Exception:
                    pass

    if progress_callback:
        progress_callback(100, "Assembly complete!")

    final_size = out_p.stat().st_size if out_p.exists() else 0
    return {
        "output_file": str(out_p),
        "pages_count": total_pages,
        "file_size": final_size,
        "compressed": compress,
        "protected": bool(user_password),
        "watermarked": bool(watermark_text),
        "signed": bool(sign_certificate_path),
    }


def merge_pdfs(
    source_files: Sequence[str | Path],
    output_path: str | Path,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> str:
    """Merge multiple PDF files into one output PDF."""
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    writer = pypdf.PdfWriter()
    total_files = len(source_files)

    for idx, src in enumerate(source_files):
        if progress_callback:
            pct = int((idx / max(total_files, 1)) * 90)
            progress_callback(pct, f"Merging file {idx+1}/{total_files}: {Path(src).name}")

        reader = pypdf.PdfReader(str(src))
        for page in reader.pages:
            writer.add_page(page)

    if progress_callback:
        progress_callback(95, "Writing output merged PDF...")

    with open(out_p, "wb") as f_out:
        writer.write(f_out)

    if progress_callback:
        progress_callback(100, "Merge complete!")

    return str(out_p)


def split_pdf_by_ranges(
    file_path: str | Path,
    page_ranges_str: str,
    output_dir: str | Path,
    base_name: Optional[str] = None,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> List[str]:
    """Split a PDF by 1-based page ranges (e.g., '1-3, 5, 8-10')."""
    src_p = Path(file_path)
    out_d = Path(output_dir)
    out_d.mkdir(parents=True, exist_ok=True)
    name_prefix = base_name or src_p.stem

    reader = pypdf.PdfReader(str(src_p))
    total_pages = len(reader.pages)

    parts = [p.strip() for p in page_ranges_str.split(",") if p.strip()]
    output_files: List[str] = []

    for idx, part in enumerate(parts):
        if progress_callback:
            pct = int((idx / max(len(parts), 1)) * 90)
            progress_callback(pct, f"Processing range: {part}")

        pages_to_extract: List[int] = []
        if "-" in part:
            tokens = part.split("-")
            start_p = int(tokens[0].strip())
            end_p = int(tokens[1].strip())
            pages_to_extract = list(range(max(1, start_p), min(total_pages, end_p) + 1))
        else:
            p_num = int(part)
            if 1 <= p_num <= total_pages:
                pages_to_extract = [p_num]

        if not pages_to_extract:
            continue

        writer = pypdf.PdfWriter()
        for p_num in pages_to_extract:
            writer.add_page(reader.pages[p_num - 1])

        out_file = out_d / f"{name_prefix}_range_{part.replace(' ', '')}.pdf"
        with open(out_file, "wb") as f_out:
            writer.write(f_out)
        output_files.append(str(out_file))

    if progress_callback:
        progress_callback(100, f"Split into {len(output_files)} files!")

    return output_files


def split_pdf_pages(
    file_path: str | Path,
    output_dir: str | Path,
    base_name: Optional[str] = None,
    chunk_size: int = 1,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> List[str]:
    """Split a PDF into chunks of chunk_size pages."""
    src_p = Path(file_path)
    out_d = Path(output_dir)
    out_d.mkdir(parents=True, exist_ok=True)
    name_prefix = base_name or src_p.stem

    reader = pypdf.PdfReader(str(src_p))
    total_pages = len(reader.pages)
    output_files: List[str] = []

    total_chunks = (total_pages + chunk_size - 1) // chunk_size
    for chunk_idx in range(total_chunks):
        start_p = chunk_idx * chunk_size
        end_p = min(start_p + chunk_size, total_pages)

        if progress_callback:
            pct = int((chunk_idx / max(total_chunks, 1)) * 90)
            progress_callback(pct, f"Saving pages {start_p + 1} to {end_p}...")

        writer = pypdf.PdfWriter()
        for p_i in range(start_p, end_p):
            writer.add_page(reader.pages[p_i])

        if chunk_size == 1:
            out_file = out_d / f"{name_prefix}_page_{start_p + 1:03d}.pdf"
        else:
            out_file = out_d / f"{name_prefix}_part_{chunk_idx + 1:02d}_p{start_p + 1}-{end_p}.pdf"

        with open(out_file, "wb") as f_out:
            writer.write(f_out)
        output_files.append(str(out_file))

    if progress_callback:
        progress_callback(100, f"Finished splitting {total_pages} pages into {len(output_files)} files.")

    return output_files


def split_pdf_by_chunks(
    file_path: str | Path,
    chunk_size: int,
    output_dir: str | Path,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> List[str]:
    """Convenience wrapper matching (file_path, chunk_size, output_dir) call order."""
    return split_pdf_pages(
        file_path=file_path,
        output_dir=output_dir,
        chunk_size=chunk_size,
        progress_callback=progress_callback,
    )


def extract_pages(
    file_path: str | Path,
    page_indices: Sequence[int],
    output_path: str | Path,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> str:
    """Extract a specific set of 0-based page indices to a new PDF."""
    src_p = Path(file_path)
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    reader = pypdf.PdfReader(str(src_p))
    writer = pypdf.PdfWriter()

    total = len(page_indices)
    for i, idx in enumerate(page_indices):
        if 0 <= idx < len(reader.pages):
            writer.add_page(reader.pages[idx])
        if progress_callback:
            pct = int(((i + 1) / max(total, 1)) * 90)
            progress_callback(pct, f"Extracting page {idx + 1} ({i+1}/{total})...")

    with open(out_p, "wb") as f_out:
        writer.write(f_out)

    if progress_callback:
        progress_callback(100, f"Saved extracted pages to {out_p.name}")

    return str(out_p)


def reorder_and_rotate_pages(
    file_path: str | Path,
    page_order: Sequence[int],
    rotations: Optional[Dict[int, int]] = None,
    output_path: Optional[str | Path] = None,
) -> str:
    """Reorder pages according to page_order (0-indexed) and apply optional rotations."""
    src_p = Path(file_path)
    out_p = Path(output_path) if output_path else src_p

    reader = pypdf.PdfReader(str(src_p))
    writer = pypdf.PdfWriter()

    for new_idx, orig_idx in enumerate(page_order):
        if 0 <= orig_idx < len(reader.pages):
            page = reader.pages[orig_idx]
            if rotations and new_idx in rotations:
                page.rotate(rotations[new_idx])
            writer.add_page(page)

    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)

    with open(out_p, "wb") as f_out:
        f_out.write(buf.getvalue())

    return str(out_p)


def compress_pdf(
    file_path: str | Path,
    output_path: str | Path,
    quality_level: str = "medium",
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """Compress PDF using stream deflation and embedded image downsampling."""
    src_p = Path(file_path)
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    orig_size = src_p.stat().st_size

    if progress_callback:
        progress_callback(15, "Opening PDF for compression...")

    quality_map = {"low": 50, "medium": 75, "high": 85}
    target_img_quality = quality_map.get(quality_level.lower(), 75)

    temp_intermediate = io.BytesIO()
    doc = fitz.open(str(src_p))
    try:
        total_pages = len(doc)
        seen_xrefs: set[int] = set()

        for p_idx in range(total_pages):
            if progress_callback:
                pct = 20 + int((p_idx / max(total_pages, 1)) * 40)
                progress_callback(pct, f"Optimizing images on page {p_idx+1}/{total_pages}...")

            page = doc[p_idx]
            for img_info in page.get_images():
                xref = img_info[0]
                if xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)
                try:
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image["image"]
                    image_ext = base_image["ext"]

                    if len(image_bytes) > 30 * 1024 and image_ext in ("jpeg", "jpg", "png"):
                        with Image.open(io.BytesIO(image_bytes)) as pil_img:
                            if pil_img.mode in ("RGBA", "P"):
                                pil_img = pil_img.convert("RGB")

                            max_dim = 1600 if quality_level == "low" else 2200
                            if max(pil_img.size) > max_dim:
                                pil_img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

                            compressed_img_buf = io.BytesIO()
                            pil_img.save(compressed_img_buf, format="JPEG", quality=target_img_quality, optimize=True)
                            new_bytes = compressed_img_buf.getvalue()

                            if len(new_bytes) < len(image_bytes):
                                page.replace_image(xref, stream=new_bytes)
                except Exception:
                    continue

        doc.save(temp_intermediate, garbage=4, deflate=True, clean=True)
    finally:
        doc.close()
    temp_intermediate.seek(0)

    if progress_callback:
        progress_callback(75, "Applying structural stream compression...")

    with pikepdf.open(temp_intermediate) as pike_doc:
        pike_doc.save(
            str(out_p),
            compress_streams=True,
            recompress_flate=True,
            object_stream_mode=pikepdf.ObjectStreamMode.generate,
            linearize=False,
        )

    if progress_callback:
        progress_callback(100, "Compression finished!")

    final_size = out_p.stat().st_size
    savings_bytes = max(0, orig_size - final_size)
    savings_pct = (savings_bytes / orig_size * 100.0) if orig_size > 0 else 0.0

    return {
        "file_path": str(out_p),
        "original_size": orig_size,
        "compressed_size": final_size,
        "savings_bytes": savings_bytes,
        "savings_percent": savings_pct,
    }
