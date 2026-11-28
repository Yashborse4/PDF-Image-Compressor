"""
Headless PDF Engine Facade for DocuTools.
Delegates to focused domain modules in ``docutools.core.pdf`` while preserving a unified API.
"""

from __future__ import annotations

from docutools.core.pdf import (
    add_annotation,
    add_text_watermark,
    assemble_pdf,
    check_online_cert_status,
    compress_pdf,
    ensure_default_signing_cert,
    extract_pages,
    generate_self_signed_certificate,
    get_document_info,
    has_digital_signatures,
    insert_content_on_page,
    is_pdf_encrypted,
    merge_pdfs,
    open_as_pdf_doc,
    protect_pdf,
    redact_and_replace_text,
    remove_password,
    render_page_hires,
    render_page_thumbnail,
    reorder_and_rotate_pages,
    search_text_in_pdf,
    sign_pdf,
    split_pdf_by_chunks,
    split_pdf_by_ranges,
    split_pdf_pages,
    strip_signatures,
    verify_signatures,
)


class PDFEngine:
    """Unified facade over modular PDF rendering, assembly, security, editing, and signing services."""

    _open_as_pdf_doc = staticmethod(open_as_pdf_doc)
    get_document_info = staticmethod(get_document_info)
    render_page_thumbnail = staticmethod(render_page_thumbnail)
    render_page_hires = staticmethod(render_page_hires)

    assemble_pdf = staticmethod(assemble_pdf)
    merge_pdfs = staticmethod(merge_pdfs)
    split_pdf_by_ranges = staticmethod(split_pdf_by_ranges)
    split_pdf_pages = staticmethod(split_pdf_pages)
    split_pdf_by_chunks = staticmethod(split_pdf_by_chunks)
    extract_pages = staticmethod(extract_pages)
    reorder_and_rotate_pages = staticmethod(reorder_and_rotate_pages)
    compress_pdf = staticmethod(compress_pdf)

    protect_pdf = staticmethod(protect_pdf)
    remove_password = staticmethod(remove_password)
    is_pdf_encrypted = staticmethod(is_pdf_encrypted)

    add_annotation = staticmethod(add_annotation)
    add_text_watermark = staticmethod(add_text_watermark)
    search_text_in_pdf = staticmethod(search_text_in_pdf)
    redact_and_replace_text = staticmethod(redact_and_replace_text)
    insert_content_on_page = staticmethod(insert_content_on_page)

    sign_pdf = staticmethod(sign_pdf)
    check_online_cert_status = staticmethod(check_online_cert_status)
    verify_signatures = staticmethod(verify_signatures)
    ensure_default_signing_cert = staticmethod(ensure_default_signing_cert)
    generate_self_signed_certificate = staticmethod(generate_self_signed_certificate)
    has_digital_signatures = staticmethod(has_digital_signatures)
    strip_signatures = staticmethod(strip_signatures)
