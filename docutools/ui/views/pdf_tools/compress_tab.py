"""Shrink PDF Size tab mixin for PDFManagerView."""

from __future__ import annotations

from pathlib import Path
from typing import List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from docutools.core.pdf_engine import PDFEngine
from docutools.core.validator import format_file_size
from docutools.ui.components.drop_zone import DropZone
from docutools.workers.task_worker import TaskWorker


class CompressTabMixin:
    """Dedicated Shrink PDF tab with drag-and-drop and plain-English presets."""

    def _build_compress_tab(self) -> None:
        outer = QVBoxLayout(self.tab_compress)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        card = QFrame()
        card.setProperty("class", "cardFrame")
        card.setMaximumWidth(860)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(12)

        h_box = QHBoxLayout()
        icon_lbl = QLabel("📉")
        icon_lbl.setStyleSheet("font-size: 24px;")
        h_box.addWidget(icon_lbl)
        h_text = QVBoxLayout()
        t_lbl = QLabel("Shrink PDF File Size")
        t_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #007aff;")
        s_lbl = QLabel("Make large PDFs smaller for email, WhatsApp, or online upload limits — while keeping text crisp.")
        s_lbl.setStyleSheet("color: #6e6e73; font-size: 12px;")
        s_lbl.setWordWrap(True)
        h_text.addWidget(t_lbl)
        h_text.addWidget(s_lbl)
        h_box.addLayout(h_text, stretch=1)
        card_layout.addLayout(h_box)

        self.compress_drop_zone = DropZone(
            title="Drop a PDF here to make it smaller",
            subtitle="Or click Browse Files to pick a PDF",
            file_filter="PDF Documents (*.pdf)",
            multi_select=False,
            compact=True,
        )
        self.compress_drop_zone.files_dropped.connect(self._on_compress_file_dropped)
        card_layout.addWidget(self.compress_drop_zone)

        grp_source = QGroupBox("PDF File")
        lay_source = QHBoxLayout(grp_source)
        self.txt_compress_file = QLineEdit()
        self.txt_compress_file.setPlaceholderText("Choose or drop a PDF to shrink...")
        if self._get_first_doc_path():
            self.txt_compress_file.setText(self._get_first_doc_path())
        lay_source.addWidget(self.txt_compress_file, stretch=1)
        btn_browse_comp = QPushButton("Browse…")
        btn_browse_comp.clicked.connect(self._browse_compress_file)
        lay_source.addWidget(btn_browse_comp)
        card_layout.addWidget(grp_source)

        grp_level = QGroupBox("How Much Should We Shrink It?")
        lay_level = QVBoxLayout(grp_level)
        self.combo_compress_level = QComboBox()
        self.combo_compress_level.addItems([
            "Balanced (Recommended — Good mix of smaller size and clear pictures)",
            "Smallest Size (Best for strict email or website size limits)",
            "Light Shrink (Keep highest possible photo quality)",
        ])
        self.combo_compress_level.setCurrentIndex(0)
        lay_level.addWidget(self.combo_compress_level)
        card_layout.addWidget(grp_level)

        grp_out = QGroupBox("Save File As (Optional)")
        lay_out = QHBoxLayout(grp_out)
        self.txt_compress_out = QLineEdit()
        self.txt_compress_out.setPlaceholderText("Leave empty to choose save location when you click Shrink...")
        lay_out.addWidget(self.txt_compress_out, stretch=1)
        btn_browse_out = QPushButton("Choose…")
        btn_browse_out.clicked.connect(self._browse_compress_out)
        lay_out.addWidget(btn_browse_out)
        card_layout.addWidget(grp_out)

        btn_run_compress = QPushButton("📉 Shrink & Save PDF...")
        btn_run_compress.setProperty("class", "primaryButton")
        btn_run_compress.setMinimumHeight(44)
        btn_run_compress.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_run_compress.setStyleSheet("font-size: 14px; font-weight: 700;")
        btn_run_compress.clicked.connect(self._execute_compress_tab)
        card_layout.addWidget(btn_run_compress)

        layout.addWidget(card)
        layout.addStretch()
        scroll.setWidget(inner)

    def _on_compress_file_dropped(self, files: List[str]) -> None:
        if files and Path(files[0]).is_file():
            self.txt_compress_file.setText(files[0])
            self.show_input_preview(files[0])

    def _browse_compress_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Select PDF to Shrink", "", "PDF Files (*.pdf)")
        if file_path:
            self.txt_compress_file.setText(file_path)
            self.show_input_preview(file_path)

    def _browse_compress_out(self) -> None:
        initial = self.txt_compress_out.text() or ""
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Compressed PDF As", initial, "PDF Files (*.pdf)")
        if file_path:
            self.txt_compress_out.setText(file_path)

    def _execute_compress_tab(self) -> None:
        src = self.txt_compress_file.text().strip()
        if not src or not Path(src).is_file():
            QMessageBox.warning(self, "Invalid File", "Please select a valid PDF file to compress.")
            return

        out = self.txt_compress_out.text().strip()
        if not out:
            src_p = Path(src)
            default_out = str(src_p.parent / f"{src_p.stem}_compressed.pdf")
            out, _ = QFileDialog.getSaveFileName(self, "Save Compressed PDF As", default_out, "PDF Files (*.pdf)")
            if not out:
                return
            self.txt_compress_out.setText(out)

        idx = self.combo_compress_level.currentIndex()
        level_map = {0: "medium", 1: "high", 2: "low"}
        profile = level_map.get(idx, "medium")

        self.progress_card.start_task(f"Shrinking {Path(src).name}...")

        def _worker_task(progress_callback=None):
            return PDFEngine.compress_pdf(
                file_path=src,
                output_path=out,
                quality_level=profile,
                progress_callback=progress_callback,
            )

        def _on_success(res):
            self.progress_card.complete_task("PDF shrunk cleanly!")
            orig_sz = format_file_size(res.get("original_size", 0))
            comp_sz = format_file_size(res.get("compressed_size", 0))
            pct = res.get("savings_percent", 0.0)
            msg = f"PDF saved and shrunk!\n\nBefore: {orig_sz}\nAfter: {comp_sz}\nSaved: {pct:.1f}%\n\nSaved to: {out}"
            self.db.log_operation(
                module="PDF Tools",
                action="Shrink PDF",
                input_summary=Path(src).name,
                output_file=out,
                initial_size=res.get("original_size"),
                final_size=res.get("compressed_size"),
                status="success",
            )
            self.db.add_recent_file(out, file_type="pdf")
            self._on_operation_done("PDF Shrunk", msg, out)

        def _on_error(err):
            self.progress_card.fail_task(str(err))
            QMessageBox.critical(self, "Could Not Shrink PDF", f"Could not shrink PDF:\n{err}")

        worker = TaskWorker(_worker_task)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(_on_success)
        worker.signals.error.connect(lambda err, tb: _on_error(err))
        self.thread_pool.start(worker)
