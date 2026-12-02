"""Tests for Adobe-style easy digital signing (Type, Draw, Upload, and 1-click verification)."""

import os
from pathlib import Path

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QThreadPool
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from app.ui.pdf_editor_view import AdvancedPdfEditorView
from docutools.core.database import Database
from docutools.core.pdf_engine import PDFEngine
from docutools.ui.components.signature_pad import (
    EasySignDialog,
    SignatureBuilderWidget,
    render_drawn_signature_png,
    render_typed_signature_png,
)
from docutools.ui.views.pdf_manager_view import PDFManagerView


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _make_pdf(path: Path, pages: int = 2) -> Path:
    doc = fitz.open()
    for i in range(pages):
        p = doc.new_page(width=595, height=842)
        p.insert_text(fitz.Point(60, 100), f"Agreement Page {i + 1}", fontsize=16)
    doc.save(str(path))
    doc.close()
    return path


def test_custom_common_name_auto_signing_cert(tmp_path):
    cert_p, pwd = PDFEngine.ensure_default_signing_cert(common_name="Yash Borse")
    assert Path(cert_p).is_file()

    src = _make_pdf(tmp_path / "contract.pdf", pages=1)
    out = tmp_path / "contract_verified.pdf"
    stamp = render_typed_signature_png("Yash Borse", tmp_path / "stamp.png")
    assert stamp.is_file()

    res = PDFEngine.sign_pdf(
        src,
        out,
        cert_p,
        pwd,
        visible=True,
        page_index=0,
        rect=(360.0, 740.0, 560.0, 810.0),
        image_path=stamp,
    )
    assert out.is_file()
    assert res["signer_name"] == "Yash Borse"

    verifs = PDFEngine.verify_signatures(out)
    assert len(verifs) == 1
    assert verifs[0]["signer_name"] == "Yash Borse"
    assert verifs[0]["is_valid"] is True


def test_signature_builder_type_and_draw_modes(qapp, tmp_path):
    db = Database(tmp_path / "sig.db")
    builder = SignatureBuilderWidget(db=db)

    # Type mode
    builder.txt_typed_name.setText("Jane Smith")
    assert builder.signer_display_name() == "Jane Smith"
    png_out = builder.export_signature_png(tmp_path / "typed.png")
    assert png_out is not None and png_out.is_file()
    loaded = QImage(str(png_out))
    assert not loaded.isNull()
    assert loaded.width() > 100

    # Draw mode
    builder._switch_mode(1)
    builder.canvas._strokes.append((builder.canvas._ink_color, [QPointF(20, 60), QPointF(120, 30), QPointF(220, 70)]))
    assert builder.canvas.has_strokes() is True
    drawn_out = builder.export_signature_png(tmp_path / "drawn.png")
    assert drawn_out is not None and drawn_out.is_file()

    builder.close()


def test_easy_sign_dialog_defaults_without_cert_setup(qapp, tmp_path):
    db = Database(tmp_path / "easy.db")
    dlg = EasySignDialog(visible_signature=True, db=db)
    dlg.builder.txt_typed_name.setText("Alex Mercer")
    dlg._on_accept()
    assert dlg.result_spec is not None
    assert dlg.result_spec["signer_name"] == "Alex Mercer"
    assert dlg.result_spec["cert_path"].is_file()
    assert dlg.result_spec["image_path"] is not None
    assert Path(dlg.result_spec["image_path"]).is_file()
    dlg.close()


def test_signing_tab_and_pdf_editor_view_integration(qapp, tmp_path):
    db = Database(tmp_path / "mgr.db")
    pool = QThreadPool()
    view = PDFManagerView(db, pool)
    pdf = _make_pdf(tmp_path / "sample.pdf", pages=3)

    assert hasattr(view, "sig_builder")
    assert hasattr(view, "verify_drop_zone")
    view.combo_sign_page_mode.setCurrentIndex(1)  # Last page
    view.combo_sign_corner.setCurrentText("Bottom-Left")
    page_idx, rect = view._resolve_stamp_placement(str(pdf))
    assert page_idx == 2
    assert rect[0] < 100  # Left side
    view.close()

    editor = AdvancedPdfEditorView()
    editor.load_pdf(str(pdf))
    assert editor.doc is not None
    editor.close_document()
    editor.close()
