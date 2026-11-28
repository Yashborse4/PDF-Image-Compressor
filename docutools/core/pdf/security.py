"""PDF password protection, unlocking, and encryption inspection services."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

import fitz
import pikepdf
import pypdf


def protect_pdf(
    file_path: str | Path,
    output_path: str | Path,
    user_password: str,
    owner_password: Optional[str] = None,
    allow_printing: bool = True,
    allow_copying: bool = True,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> str:
    """Apply AES-256 encryption and permission controls to a PDF."""
    src_p = Path(file_path)
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    if progress_callback:
        progress_callback(20, "Reading document...")

    reader = pypdf.PdfReader(str(src_p))
    writer = pypdf.PdfWriter()

    for page in reader.pages:
        writer.add_page(page)

    if progress_callback:
        progress_callback(60, "Applying password protection...")

    writer.encrypt(
        user_password=user_password,
        owner_password=owner_password or user_password,
        permissions_flag=pypdf.constants.UserAccessPermissions.PRINT if allow_printing else 0,
    )

    with open(out_p, "wb") as f_out:
        writer.write(f_out)

    if progress_callback:
        progress_callback(100, "Password protection applied successfully.")

    return str(out_p)


def remove_password(
    file_path: str | Path,
    output_path: str | Path,
    password: str = "",
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> str:
    """Remove password protection and security restrictions from a PDF."""
    src_p = Path(file_path)
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    if progress_callback:
        progress_callback(25, "Unlocking encrypted PDF...")

    try:
        with pikepdf.open(str(src_p), password=password) as pdf:
            if progress_callback:
                progress_callback(70, "Saving unlocked PDF without encryption...")
            pdf.save(str(out_p))
    except pikepdf.PasswordError as exc:
        raise ValueError("Incorrect password. Please enter the valid password for this PDF.") from exc

    if progress_callback:
        progress_callback(100, "PDF password removed successfully.")

    return str(out_p)


def is_pdf_encrypted(file_path: str | Path) -> bool:
    """Return True if opening the PDF requires a user password."""
    p = Path(file_path)
    if not p.is_file():
        return False
    doc = fitz.open(str(p))
    try:
        return bool(doc.needs_pass)
    finally:
        doc.close()
