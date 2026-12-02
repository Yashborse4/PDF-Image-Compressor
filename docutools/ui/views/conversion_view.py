"""
Conversion Center View for DocuTools.
Unified file format converter between PDF, DOCX, and image formats.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from docutools.core.conversion_engine import ConversionEngine
from docutools.core.database import Database
from docutools.core.validator import format_file_size, get_file_type
from docutools.ui.components.drop_zone import DropZone
from docutools.ui.components.pdf_preview_widget import PDFPreviewWidget
from docutools.ui.components.progress_card import ProgressCard
from docutools.workers.batch_worker import BatchWorker
from docutools.workers.task_worker import TaskWorker


class ConversionView(QWidget):
    """Universal Conversion Center."""

    CONVERSION_MODES = [
        ("PDF to Images", "pdf", ["PNG", "JPEG", "WEBP"]),
        ("Images to PDF", "image", ["PDF (Combined)", "PDF (Separate)"]),
        ("DOCX to PDF", "docx", ["PDF"]),
        ("PDF to Text", "pdf", ["TXT"]),
        ("Image Format Converter", "image", ["PNG", "JPEG", "WEBP", "BMP", "TIFF"]),
        ("Video Format Converter", "video", ["WEBM", "MP4", "MKV", "AVI", "MOV", "GIF", "MP3", "WAV"]),
    ]

    def __init__(self, db: Database, thread_pool: QThreadPool, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.db = db
        self.thread_pool = thread_pool
        self.queue_files: List[str] = []

        self._init_ui()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 14, 20, 16)
        main_layout.setSpacing(10)

        # Header Title (hidden automatically when embedded in DocuToolsMainWindow)
        self.header_widget = QWidget()
        header_row = QHBoxLayout(self.header_widget)
        header_row.setContentsMargins(0, 0, 0, 0)
        title_box = QVBoxLayout()
        lbl_heading = QLabel("Convert Files")
        lbl_heading.setProperty("class", "heading")
        lbl_sub = QLabel("Convert PDFs, Word files, images, or videos (WebM, MP4, MKV, AVI, MOV, GIF, MP3, WAV).")
        lbl_sub.setProperty("class", "subheading")
        title_box.addWidget(lbl_heading)
        title_box.addWidget(lbl_sub)
        header_row.addLayout(title_box)
        header_row.addStretch()
        main_layout.addWidget(self.header_widget)

        # Progress Card
        self.progress_card = ProgressCard()
        main_layout.addWidget(self.progress_card)

        # Mode Selection Bar
        mode_frame = QFrame()
        mode_frame.setProperty("class", "cardFrame")
        mode_layout = QHBoxLayout(mode_frame)
        mode_layout.setContentsMargins(10, 8, 10, 8)
        mode_layout.addWidget(QLabel("Convert:"))

        self.combo_mode = QComboBox()
        for mode_title, _, _ in self.CONVERSION_MODES:
            self.combo_mode.addItem(mode_title)
        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        mode_layout.addWidget(self.combo_mode)

        mode_layout.addWidget(QLabel("Format:"))
        self.combo_target_fmt = QComboBox()
        self.combo_target_fmt.currentIndexChanged.connect(lambda _idx: self._refresh_queue_table())
        mode_layout.addWidget(self.combo_target_fmt)

        mode_layout.addStretch()
        main_layout.addWidget(mode_frame)

        # Drop Zone (compact strip to keep queue spacious)
        self.drop_zone = DropZone(
            title="Drop files here to convert",
            subtitle="PDF, Word (.docx), images, or video (.webm, .mp4, .mkv, .avi, .mov)",
            file_filter="All Supported Files (*.pdf *.docx *.png *.jpg *.jpeg *.webp *.bmp *.tiff *.mp4 *.webm *.mkv *.avi *.mov *.flv *.wmv *.m4v)",
            multi_select=True,
            compact=True,
        )
        self.drop_zone.files_dropped.connect(self._add_files_to_queue)
        main_layout.addWidget(self.drop_zone)

        # Conversion Queue Table + Instant Output Viewer
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.table_queue = QTableWidget(0, 6)
        self.table_queue.setHorizontalHeaderLabels(["File Name", "Type", "File Size", "Target", "Status", ""])
        self.table_queue.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table_queue.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.table_queue.setColumnWidth(5, 44)
        self.table_queue.verticalHeader().setVisible(False)
        self.table_queue.verticalHeader().setDefaultSectionSize(38)
        self.table_queue.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_queue.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table_queue.setShowGrid(False)
        self.splitter.addWidget(self.table_queue)

        self.preview_widget = PDFPreviewWidget()
        self.preview_widget.close_requested.connect(self.preview_widget.hide)
        self.preview_widget.hide()
        self.splitter.addWidget(self.preview_widget)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        main_layout.addWidget(self.splitter, stretch=1)

        # Bottom Bar: Output directory + Convert Button
        bottom_frame = QFrame()
        bottom_frame.setProperty("class", "cardFrame")
        bot_layout = QHBoxLayout(bottom_frame)
        bot_layout.setContentsMargins(8, 8, 8, 8)

        bot_layout.addWidget(QLabel("Output Folder:"))
        self.txt_output_dir = QLineEdit(str(Path.home() / "Documents" / "DocuTools" / "Conversions"))
        bot_layout.addWidget(self.txt_output_dir, stretch=1)

        btn_browse_out = QPushButton("Browse...")
        btn_browse_out.clicked.connect(self._choose_output_dir)
        bot_layout.addWidget(btn_browse_out)

        btn_clear = QPushButton("Clear Queue")
        btn_clear.clicked.connect(self._clear_queue)
        bot_layout.addWidget(btn_clear)

        self.btn_convert_all = QPushButton("🔄 Convert All Files Now")
        self.btn_convert_all.setProperty("class", "primaryButton")
        self.btn_convert_all.setMinimumHeight(38)
        self.btn_convert_all.clicked.connect(self._execute_conversion)
        bot_layout.addWidget(self.btn_convert_all)

        main_layout.addWidget(bottom_frame)

        self._on_mode_changed(0)

    def set_embedded_mode(self, embedded: bool = True) -> None:
        """Hide duplicate page title when hosted inside DocuToolsMainWindow."""
        self.header_widget.setVisible(not embedded)

    def switch_to_mode(self, mode_key: str) -> None:
        """Select a preset conversion mode by key."""
        mode_map = {
            "pdf2img": 0,
            "img2pdf": 1,
            "docx2pdf": 2,
            "pdf2txt": 3,
            "img_fmt": 4,
            "video": 5,
            "video_fmt": 5,
        }
        idx = mode_map.get(mode_key.lower())
        if idx is not None:
            self.combo_mode.setCurrentIndex(idx)

    def _on_mode_changed(self, index: int) -> None:
        _, _, targets = self.CONVERSION_MODES[index]
        self.combo_target_fmt.clear()
        self.combo_target_fmt.addItems(targets)

    def _choose_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Output Directory", self.txt_output_dir.text())
        if folder:
            self.txt_output_dir.setText(folder)

    def _add_files_to_queue(self, files: List[str]) -> None:
        was_empty = len(self.queue_files) == 0
        added: List[Path] = []
        for f in files:
            p = Path(f)
            if p.is_file() and str(p) not in self.queue_files:
                self.queue_files.append(str(p))
                added.append(p)
        if was_empty and added:
            types = {get_file_type(p) for p in added}
            current_src_type = self.CONVERSION_MODES[self.combo_mode.currentIndex()][1]
            if len(types) == 1:
                detected = next(iter(types))
                if detected != current_src_type and detected in {"pdf", "image", "docx", "video"}:
                    for idx, (_, src_type, _) in enumerate(self.CONVERSION_MODES):
                        if src_type == detected:
                            self.combo_mode.setCurrentIndex(idx)
                            break
        self._refresh_queue_table()

    def _refresh_queue_table(self) -> None:
        self.table_queue.setRowCount(len(self.queue_files))
        target_fmt = self.combo_target_fmt.currentText()

        for row, f_str in enumerate(self.queue_files):
            p = Path(f_str)
            item_name = QTableWidgetItem(p.name)
            item_type = QTableWidgetItem(get_file_type(p).upper())
            item_size = QTableWidgetItem(format_file_size(p.stat().st_size) if p.exists() else "0 B")
            item_target = QTableWidgetItem(target_fmt)
            item_status = QTableWidgetItem("Ready")

            self.table_queue.setItem(row, 0, item_name)
            self.table_queue.setItem(row, 1, item_type)
            self.table_queue.setItem(row, 2, item_size)
            self.table_queue.setItem(row, 3, item_target)
            self.table_queue.setItem(row, 4, item_status)

            btn_remove = QPushButton("✕")
            btn_remove.setToolTip("Remove from queue")
            btn_remove.setFixedSize(28, 28)
            btn_remove.setStyleSheet(
                "QPushButton { background: transparent; color: #9ca3af; border: none; font-weight: bold; font-size: 14px; border-radius: 4px; }"
                "QPushButton:hover { background-color: rgba(239, 68, 68, 0.2); color: #ef4444; }"
            )
            btn_remove.clicked.connect(lambda _=False, r=row: self._remove_queue_item(r))
            self.table_queue.setCellWidget(row, 5, btn_remove)

    def _remove_queue_item(self, row: int) -> None:
        if 0 <= row < len(self.queue_files):
            self.queue_files.pop(row)
            self._refresh_queue_table()

    def _clear_queue(self) -> None:
        self.queue_files.clear()
        self._refresh_queue_table()

    def _execute_conversion(self) -> None:
        if not self.queue_files:
            QMessageBox.warning(self, "Queue Empty", "Please add files to the conversion queue first.")
            return

        mode_idx = self.combo_mode.currentIndex()
        target_fmt = self.combo_target_fmt.currentText()
        default_dir = self.txt_output_dir.text().strip() or str(Path.home() / "Documents")

        # Case 2: Images to PDF (combined into 1 single file) - always ask for export file location
        if mode_idx == 1 and "Combined" in target_fmt:
            out_pdf_str, _ = QFileDialog.getSaveFileName(
                self, "Select Export Location", str(Path(default_dir) / "converted_combined.pdf"), "PDF Files (*.pdf)"
            )
            if not out_pdf_str:
                return
            out_pdf = Path(out_pdf_str)
            out_pdf.parent.mkdir(parents=True, exist_ok=True)
            self.txt_output_dir.setText(str(out_pdf.parent))

            self.btn_convert_all.setEnabled(False)
            self.progress_card.start_task(f"Converting {len(self.queue_files)} items...")
            worker = TaskWorker(ConversionEngine.images_to_pdf, list(self.queue_files), out_pdf)
            worker.signals.progress.connect(self.progress_card.update_progress)
            worker.signals.finished.connect(lambda res: self._on_single_conversion_done("Images to PDF", res))
            worker.signals.error.connect(lambda err, tb: self._on_worker_error("Conversion Failed", err))
            self.thread_pool.start(worker)
            return

        # Always ask for export directory for batch conversions
        chosen_dir = QFileDialog.getExistingDirectory(self, "Select Export Location", default_dir)
        if not chosen_dir:
            return
        self.txt_output_dir.setText(chosen_dir)
        out_dir = Path(chosen_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        self.btn_convert_all.setEnabled(False)
        self.progress_card.start_task(f"Converting {len(self.queue_files)} items...")

        # Sequential batch conversion
        def process_item_fn(file_path: str, progress_cb):
            p = Path(file_path)
            if mode_idx == 0:  # PDF to Images (full resolution)
                return ConversionEngine.pdf_to_images(p, out_dir, image_format=target_fmt, dpi=300)
            elif mode_idx == 1:  # Images to PDF (separate)
                out_p = out_dir / f"{p.stem}.pdf"
                return ConversionEngine.images_to_pdf([p], out_p)
            elif mode_idx == 2:  # DOCX to PDF
                out_p = out_dir / f"{p.stem}.pdf"
                return ConversionEngine.docx_to_pdf(p, out_p)
            elif mode_idx == 3:  # PDF to Text
                out_p = out_dir / f"{p.stem}.txt"
                return ConversionEngine.pdf_to_text(p, out_p)
            elif mode_idx == 4:  # Image Format Converter
                return ConversionEngine.convert_image_format(p, target_fmt, out_dir)
            elif mode_idx == 5:  # Video Format Converter
                return ConversionEngine.convert_video_format(p, target_fmt, out_dir, progress_cb)
            return None

        batch_worker = BatchWorker(list(self.queue_files), process_item_fn)
        batch_worker.signals.item_started.connect(
            lambda idx, name: self.progress_card.update_progress(
                int((idx / max(len(self.queue_files), 1)) * 100),
                f"Converting {Path(name).name}...",
            )
        )
        batch_worker.signals.item_progress.connect(
            lambda idx, pct, msg: self.progress_card.update_progress(pct, msg)
        )
        batch_worker.signals.item_finished.connect(self._on_batch_item_finished)
        batch_worker.signals.item_error.connect(self._on_batch_item_error)
        batch_worker.signals.all_finished.connect(self._on_batch_all_finished)
        self.thread_pool.start(batch_worker)

    def _on_batch_item_finished(self, row: int, result: Any) -> None:
        if row < self.table_queue.rowCount():
            item_status = QTableWidgetItem("Converted")
            item_status.setForeground(Qt.GlobalColor.green)
            self.table_queue.setItem(row, 4, item_status)

    def _on_batch_item_error(self, row: int, error_msg: str, _tb: str) -> None:
        if row < self.table_queue.rowCount():
            item_status = QTableWidgetItem("Failed")
            item_status.setToolTip(error_msg)
            item_status.setForeground(Qt.GlobalColor.red)
            self.table_queue.setItem(row, 4, item_status)

    def _on_single_conversion_done(self, op_name: str, out_file: str) -> None:
        self.btn_convert_all.setEnabled(True)
        self.progress_card.complete_task(f"Generated {Path(out_file).name}")
        self.db.log_operation("Conversion Center", op_name, output_file=out_file, status="success")
        self.db.add_recent_file(out_file, get_file_type(out_file))
        self._clear_queue()
        if str(out_file).lower().endswith(".pdf") and Path(out_file).is_file():
            self.preview_widget.load_pdf(out_file, is_output=True)
            self.preview_widget.show()
        QMessageBox.information(self, "Conversion Complete", f"Successfully converted and saved to:\n{out_file}")

    def _on_batch_all_finished(self, all_results: List[Any]) -> None:
        self.btn_convert_all.setEnabled(True)
        errors = [r for r in all_results if isinstance(r, dict) and r.get("status") == "failed"]
        succeeded = len(all_results) - len(errors)

        if errors and succeeded == 0:
            first_err = errors[0].get("error", "Unknown error")
            self.progress_card.fail_task(f"Conversion failed: {first_err}")
            self.db.log_operation("Conversion Center", "Batch Conversion", status="error", error_message=first_err)
            QMessageBox.critical(self, "Conversion Failed", f"All {len(errors)} file(s) failed to convert:\n{first_err}")
            return

        self.progress_card.complete_task(f"Converted {succeeded}/{len(all_results)} files!")
        self.db.log_operation("Conversion Center", "Batch Conversion", status="success")
        if not errors:
            self._clear_queue()
        preview_shown = False
        for res in all_results:
            if isinstance(res, dict) and res.get("status") == "failed":
                continue
            paths = res if isinstance(res, list) else ([res] if isinstance(res, str) else [])
            for cand in paths:
                if cand and Path(cand).is_file():
                    self.db.add_recent_file(cand, get_file_type(cand))
                    if not preview_shown and self.preview_widget.load_file(cand, is_output=True):
                        self.preview_widget.show()
                        preview_shown = True
        if errors:
            QMessageBox.warning(
                self, "Conversion Partially Complete",
                f"Converted {succeeded} file(s), but {len(errors)} failed.\nFirst error: {errors[0].get('error', '')}"
            )
        else:
            QMessageBox.information(
                self, "Conversion Complete",
                f"Successfully converted all {len(all_results)} files to:\n{self.txt_output_dir.text()}"
            )

    def _on_worker_error(self, title: str, error_msg: str) -> None:
        self.btn_convert_all.setEnabled(True)
        self.progress_card.fail_task(error_msg)
        self.db.log_operation("Conversion Center", title, status="error", error_message=error_msg)
        QMessageBox.critical(self, title, f"An error occurred:\n{error_msg}")
