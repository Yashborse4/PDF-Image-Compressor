"""Modular headless PDF domain services for DocuTools."""

from docutools.core.pdf.assembly import (
    assemble_pdf,
    compress_pdf,
    extract_pages,
    merge_pdfs,
    reorder_and_rotate_pages,
    split_pdf_by_chunks,
    split_pdf_by_ranges,
    split_pdf_pages,
)
from docutools.core.pdf.editing import (
    add_annotation,
    add_text_watermark,
    insert_content_on_page,
    redact_and_replace_text,
    search_text_in_pdf,
)
from docutools.core.pdf.rendering import (
    get_document_info,
    open_as_pdf_doc,
    render_page_hires,
    render_page_thumbnail,
)
from docutools.core.pdf.security import is_pdf_encrypted, protect_pdf, remove_password
from docutools.core.pdf.signing_service import (
    check_online_cert_status,
    ensure_default_signing_cert,
    generate_self_signed_certificate,
    has_digital_signatures,
    sign_pdf,
    strip_signatures,
    verify_signatures,
)

__all__ = [
    "open_as_pdf_doc",
    "get_document_info",
    "render_page_thumbnail",
    "render_page_hires",
    "assemble_pdf",
    "merge_pdfs",
    "split_pdf_by_ranges",
    "split_pdf_pages",
    "split_pdf_by_chunks",
    "extract_pages",
    "reorder_and_rotate_pages",
    "compress_pdf",
    "protect_pdf",
    "remove_password",
    "is_pdf_encrypted",
    "add_annotation",
    "add_text_watermark",
    "search_text_in_pdf",
    "redact_and_replace_text",
    "insert_content_on_page",
    "sign_pdf",
    "check_online_cert_status",
    "verify_signatures",
    "ensure_default_signing_cert",
    "generate_self_signed_certificate",
    "has_digital_signatures",
    "strip_signatures",
]
