"""PDF digital signing, verification, stripping, and certificate provisioning services."""

from __future__ import annotations

import os
import socket
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import fitz


def sign_pdf(
    file_path: str | Path,
    output_path: str | Path,
    certificate_path: str | Path,
    password: Optional[str] = None,
    reason: Optional[str] = None,
    location: Optional[str] = None,
    visible: bool = False,
    page_index: int = 0,
    rect: Optional[Tuple[float, float, float, float]] = None,
    image_path: Optional[str | Path] = None,
    field_name: Optional[str] = None,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """Digitally sign a PDF using an X.509 certificate and private key (.p12 / .pfx)."""
    src_p = Path(file_path)
    if not src_p.is_file():
        raise FileNotFoundError(f"Source PDF file not found: {src_p}")

    cert_p = Path(certificate_path)
    if not cert_p.is_file():
        raise FileNotFoundError(f"Certificate file not found: {cert_p}")

    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    if progress_callback:
        progress_callback(20, "Loading cryptographic certificate...")

    from pdfcore import signing

    signer = signing.load_pkcs12_signer(cert_p, password)
    raw_bytes = src_p.read_bytes()

    if not field_name:
        try:
            probe = fitz.open(stream=raw_bytes, filetype="pdf")
            names = signing.signature_field_names(probe)
            probe.close()
            field_name = signing.next_field_name(names)
        except Exception:
            field_name = "Signature1"

    sig_rect = None
    if visible:
        if rect is not None:
            sig_rect = rect
        else:
            try:
                probe = fitz.open(stream=raw_bytes, filetype="pdf")
                idx = max(0, min(page_index, len(probe) - 1))
                page = probe[idx]
                pw, ph = page.rect.width, page.rect.height
                probe.close()
                box_w, box_h = min(180.0, pw * 0.45), min(60.0, ph * 0.15)
                sig_rect = (pw - box_w - 20.0, ph - box_h - 20.0, pw - 20.0, ph - 20.0)
            except Exception:
                sig_rect = (350.0, 700.0, 550.0, 760.0)

    if progress_callback:
        progress_callback(50, "Generating digital signature...")

    res = signing.sign_pdf_bytes(
        raw_bytes,
        signer,
        field_name=field_name,
        reason=reason,
        location=location,
        page_index=page_index,
        rect=sig_rect,
        image_path=image_path,
    )

    if progress_callback:
        progress_callback(85, "Writing signed document...")

    out_p.write_bytes(res.pdf_bytes)

    if progress_callback:
        progress_callback(100, "Signing complete!")

    return {
        "output_file": str(out_p),
        "field_name": res.field_name,
        "signer_name": res.signer_name,
        "self_signed": res.self_signed,
        "file_size": out_p.stat().st_size,
        "visible": visible,
        "page_index": page_index if visible else None,
    }


def check_online_cert_status(timeout: float = 1.0) -> Dict[str, Any]:
    """Check network availability for online certificate verification."""
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=timeout):
            return {
                "online": True,
                "status_text": "Online — Automatic certificate checks active",
            }
    except OSError:
        return {
            "online": False,
            "status_text": "Offline — Local public-key verification active",
        }


def verify_signatures(
    file_path: str | Path,
    password: Optional[str] = None,
    trust_roots=None,
) -> List[Dict[str, Any]]:
    """Verify all digital signatures in a PDF and detect tampering."""
    p = Path(file_path)
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {p}")

    raw_bytes = p.read_bytes()
    from pdfcore import signing

    verifications = signing.verify_pdf_signatures(
        raw_bytes, trust_roots=trust_roots, password=password
    )

    return [
        {
            "field_name": v.field_name,
            "signer_name": v.signer_name,
            "intact": v.intact,
            "valid": v.valid,
            "trusted": v.trusted,
            "tampered": v.tampered,
            "problem": v.problem,
            "is_valid": bool(v.valid and v.intact and not v.tampered),
        }
        for v in verifications
    ]


def ensure_default_signing_cert(common_name: Optional[str] = None) -> tuple[str, str]:
    """Return (cert_path, password) for an auto-managed local X.509 signing certificate."""
    base_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "DocuTools"
    auto_pwd = "docutools-local-auto-cert"

    clean_name = (common_name or "").strip()
    if not clean_name or clean_name == "DocuTools Verified Signer":
        base_dir.mkdir(parents=True, exist_ok=True)
        cert_path = base_dir / "docutools_auto_signer.p12"
        target_cn = "DocuTools Verified Signer"
    else:
        slug = "".join(c if c.isalnum() else "_" for c in clean_name.lower()).strip("_") or "signer"
        certs_dir = base_dir / "certs"
        certs_dir.mkdir(parents=True, exist_ok=True)
        cert_path = certs_dir / f"auto_{slug[:48]}.p12"
        target_cn = clean_name

    if not cert_path.is_file():
        generate_self_signed_certificate(
            out_path=cert_path,
            common_name=target_cn,
            password=auto_pwd,
            valid_days=3650,
            key_size=2048,
        )
    return str(cert_path), auto_pwd


def generate_self_signed_certificate(
    out_path: str | Path,
    common_name: str,
    password: str,
    valid_days: int = 1095,
    key_size: int = 2048,
) -> str:
    """Generate a self-signed RSA X.509 certificate packed into a PKCS#12 bundle."""
    from pdfcore import signing

    dest = signing.generate_self_signed_p12(
        out_path=out_path,
        common_name=common_name,
        password=password,
        valid_days=valid_days,
        key_size=key_size,
    )
    return str(dest)


def has_digital_signatures(file_path: str | Path) -> bool:
    """Return True if the PDF has any digital signatures applied."""
    p = Path(file_path)
    if not p.is_file():
        return False
    from pdfcore import signing

    try:
        doc = fitz.open(str(p))
        try:
            return signing.has_signatures(doc)
        finally:
            doc.close()
    except Exception:
        return False


def strip_signatures(file_path: str | Path, output_path: str | Path) -> int:
    """Remove all digital signatures and signature fields from the PDF."""
    p = Path(file_path)
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {p}")

    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    from pdfcore import signing

    doc = fitz.open(str(p))
    try:
        count = signing.strip_signatures(doc)
        doc.save(str(out_p), garbage=3, deflate=True)
        return count
    finally:
        doc.close()
