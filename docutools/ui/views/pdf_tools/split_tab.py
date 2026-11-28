"""Split PDF tab mixin for PDFManagerView."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from docutools.core.pdf_engine import PDFEngine
from docutools.ui.components.drop_zone import DropZone
from docutools.workers.task_worker import TaskWorker


class SplitTabMixin:
    """Split PDF by page ranges or equal chunk counts."""

    def _build_split_tab(self) -> None:
        outer = QVBoxLayout(self.tab_split)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        card = QFrame()
        card.setProperty("class", "cardFrame")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(14)

        lbl_info = QLabel("✂️ Split a PDF Into Smaller Files")
        lbl_info.setStyleSheet("font-weight: 700; font-size: 16px;")
        card_layout.addWidget(lbl_info)

        lbl_sub = QLabel("Drop any PDF below, then choose which pages you want to pull out into separate files.")
        lbl_sub.setStyleSheet("color: #6e6e73; font-size: 12px;")
        lbl_sub.setWordWrap(True)
        card_layout.addWidget(lbl_sub)

        self.split_drop_zone = DropZone(
            title="Drop PDF here to split",
            subtitle="Or click Browse to choose a PDF file",
            file_filter="PDF Documents (*.pdf)",
            multi_select=False,
        )
        self.split_drop_zone.files_dropped.connect(self._on_split_file_dropped)
        card_layout.addWidget(self.split_drop_zone)

        row_src = QHBoxLayout()
        row_src.addWidget(QLabel("PDF File:"))
        self.txt_split_file = QLineEdit()
        self.txt_split_file.setPlaceholderText("Choose or drop a PDF (uses workspace pages if left empty)...")
        if self._get_first_doc_path():
            self.txt_split_file.setText(self._get_first_doc_path())
        row_src.addWidget(self.txt_split_file, stretch=1)
        btn_split_browse = QPushButton("Browse…")
        btn_split_browse.clicked.connect(self._browse_split_file)
        row_src.addWidget(btn_split_browse)
        card_layout.addLayout(row_src)

        grp_range = QGroupBox("Option 1: Keep Specific Page Numbers")
        lay_range = QVBoxLayout(grp_range)
        lbl_hint = QLabel("Type the page numbers you want, separated by commas (example: 1-3, 5, 8-10):")
        lbl_hint.setStyleSheet("color: #6e6e73; font-size: 12px;")
        self.txt_ranges = QLineEdit("1-2, 3-4")
        lay_range.addWidget(lbl_hint)
        lay_range.addWidget(self.txt_ranges)
        self.btn_split_ranges = QPushButton("✂️ Split by Page Numbers...")
        self.btn_split_ranges.setProperty("class", "primaryButton")
        self.btn_split_ranges.setMinimumHeight(38)
        self.btn_split_ranges.clicked.connect(self._quick_split_ranges)
        lay_range.addWidget(self.btn_split_ranges)
        card_layout.addWidget(grp_range)

        grp_chunk = QGroupBox("Option 2: Split Into Equal Parts")
        lay_chunk = QHBoxLayout(grp_chunk)
        lay_chunk.addWidget(QLabel("Pages per new file:"))
        self.spin_chunk_size = QSpinBox()
        self.spin_chunk_size.setRange(1, 500)
        self.spin_chunk_size.setValue(1)
        lay_chunk.addWidget(self.spin_chunk_size)
        lay_chunk.addStretch()
        self.btn_split_chunks = QPushButton("✂️ Split Equally...")
        self.btn_split_chunks.setProperty("class", "primaryButton")
        self.btn_split_chunks.setMinimumHeight(38)
        self.btn_split_chunks.clicked.connect(self._quick_split_chunks)
        lay_chunk.addWidget(self.btn_split_chunks)
        card_layout.addWidget(grp_chunk)

        layout.addWidget(card)
        layout.addStretch()
        scroll.setWidget(inner)

    def _browse_split_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Select PDF to Split", "", "PDF Files (*.pdf)")
        if file_path:
            self._on_split_file_dropped([file_path])

    def _on_split_file_dropped(self, files: List[str]) -> None:
        if files and Path(files[0]).is_file():
            self.txt_split_file.setText(files[0])
            self.show_input_preview(files[0])

    def _resolve_split_source(self, out_dir: str) -> Optional[str]:
        direct = self.txt_split_file.text().strip() if hasattr(self, "txt_split_file") else ""
        if not self.pages_data and direct and Path(direct).is_file():
            return direct
        if self.pages_data:
            temp_doc = os.path.join(out_dir, "_temp_workspace.pdf")
            PDFEngine.assemble_pdf(self.pages_data, temp_doc)
            return temp_doc
        if direct and Path(direct).is_file():
            return direct
        return None

    def _quick_split_ranges(self) -> None:
        if not self.pages_data and not (hasattr(self, "txt_split_file") and Path(self.txt_split_file.text().strip()).is_file()):
            QMessageBox.warning(self, "No PDF Selected", "Please drop or choose a PDF file first.")
            return

        ranges_str = self.txt_ranges.text().strip()
        if not ranges_str:
            QMessageBox.warning(self, "Missing Pages", "Please type page numbers like '1-3, 5'.")
            return

        out_dir = QFileDialog.getExistingDirectory(self, "Choose Folder for Split PDFs")
        if not out_dir:
            return

        src_doc = self._resolve_split_source(out_dir)
        if not src_doc:
            return

        self.progress_card.start_task("Splitting PDF by Page Numbers...")
        worker = TaskWorker(PDFEngine.split_pdf_by_ranges, src_doc, ranges_str, out_dir)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(
            lambda files: self._on_operation_done(
                "Split Complete",
                f"Saved {len(files)} PDF file(s) to:\n{out_dir}",
                files[0] if files else None,
            )
        )
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Split Failed", err))
        self.thread_pool.start(worker)

    def _quick_split_chunks(self) -> None:
        if not self.pages_data and not (hasattr(self, "txt_split_file") and Path(self.txt_split_file.text().strip()).is_file()):
            QMessageBox.warning(self, "No PDF Selected", "Please drop or choose a PDF file first.")
            return

        out_dir = QFileDialog.getExistingDirectory(self, "Choose Folder for Split PDFs")
        if not out_dir:
            return

        src_doc = self._resolve_split_source(out_dir)
        if not src_doc:
            return

        chunk_size = self.spin_chunk_size.value()
        self.progress_card.start_task("Splitting PDF Equally...")
        worker = TaskWorker(PDFEngine.split_pdf_by_chunks, src_doc, chunk_size, out_dir)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(
            lambda files: self._on_operation_done(
                "Split Complete",
                f"Created {len(files)} PDF file(s) in:\n{out_dir}",
                files[0] if files else None,
            )
        )
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Split Failed", err))
        self.thread_pool.start(worker)
