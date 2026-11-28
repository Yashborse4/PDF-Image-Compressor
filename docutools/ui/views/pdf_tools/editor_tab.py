"""Redact & Stamp tab mixin for PDFManagerView."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from docutools.core.pdf_engine import PDFEngine
from docutools.workers.task_worker import TaskWorker


class EditorTabMixin:
    """In-place redaction, text insertion, and image/stamp placement tab."""

    def _build_editor_tab(self) -> None:
        layout = QVBoxLayout(self.tab_editor)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        top_bar = QFrame()
        top_bar.setProperty("class", "cardFrame")
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(8, 6, 8, 6)
        tb_lay.setSpacing(8)

        btn_prev = QPushButton("◀ Prev Page")
        btn_prev.clicked.connect(self._editor_prev_page)
        tb_lay.addWidget(btn_prev)

        self.lbl_ed_page = QLabel("No document loaded")
        self.lbl_ed_page.setStyleSheet("font-weight: 600; color: #60a5fa;")
        tb_lay.addWidget(self.lbl_ed_page)

        btn_next = QPushButton("Next Page ▶")
        btn_next.clicked.connect(self._editor_next_page)
        tb_lay.addWidget(btn_next)

        tb_lay.addStretch()

        btn_zoom_out = QPushButton("−")
        btn_zoom_out.setFixedSize(28, 28)
        btn_zoom_out.clicked.connect(self._editor_zoom_out)
        tb_lay.addWidget(btn_zoom_out)

        self.lbl_zoom_val = QLabel("120%")
        self.lbl_zoom_val.setStyleSheet("font-weight: 600; color: #93c5fd;")
        tb_lay.addWidget(self.lbl_zoom_val)

        btn_zoom_in = QPushButton("+")
        btn_zoom_in.setFixedSize(28, 28)
        btn_zoom_in.clicked.connect(self._editor_zoom_in)
        tb_lay.addWidget(btn_zoom_in)

        layout.addWidget(top_bar)

        tools_tab = QTabWidget()

        tab_redact = QWidget()
        r_lay = QHBoxLayout(tab_redact)
        r_lay.setContentsMargins(8, 6, 8, 6)
        r_lay.addWidget(QLabel("Find Text:"))
        self.txt_ed_search = QLineEdit()
        self.txt_ed_search.setPlaceholderText("Word or phrase to redact")
        r_lay.addWidget(self.txt_ed_search)

        r_lay.addWidget(QLabel("Replace With:"))
        self.txt_ed_replace = QLineEdit()
        self.txt_ed_replace.setPlaceholderText("Leave empty to black-out redact")
        r_lay.addWidget(self.txt_ed_replace)

        btn_exec_redact = QPushButton("⬛ Apply Redact / Replace...")
        btn_exec_redact.setProperty("class", "primaryButton")
        btn_exec_redact.clicked.connect(self._execute_redact_replace)
        r_lay.addWidget(btn_exec_redact)
        tools_tab.addTab(tab_redact, "⬛ Redact & Replace Text")

        tab_text = QWidget()
        t_lay = QHBoxLayout(tab_text)
        t_lay.setContentsMargins(8, 6, 8, 6)
        t_lay.addWidget(QLabel("Text:"))
        self.txt_ed_insert = QLineEdit("Sample Text")
        t_lay.addWidget(self.txt_ed_insert)

        t_lay.addWidget(QLabel("X:"))
        self.spin_ed_x = QSpinBox()
        self.spin_ed_x.setRange(0, 3000)
        self.spin_ed_x.setValue(80)
        t_lay.addWidget(self.spin_ed_x)

        t_lay.addWidget(QLabel("Y:"))
        self.spin_ed_y = QSpinBox()
        self.spin_ed_y.setRange(0, 3000)
        self.spin_ed_y.setValue(120)
        t_lay.addWidget(self.spin_ed_y)

        t_lay.addWidget(QLabel("Size:"))
        self.spin_ed_fsize = QSpinBox()
        self.spin_ed_fsize.setRange(8, 72)
        self.spin_ed_fsize.setValue(14)
        t_lay.addWidget(self.spin_ed_fsize)

        btn_exec_insert = QPushButton("🔤 Insert Text...")
        btn_exec_insert.setProperty("class", "primaryButton")
        btn_exec_insert.clicked.connect(self._execute_insert_text)
        t_lay.addWidget(btn_exec_insert)
        tools_tab.addTab(tab_text, "🔤 Insert Text Box")

        tab_img = QWidget()
        im_lay = QHBoxLayout(tab_img)
        im_lay.setContentsMargins(8, 6, 8, 6)
        self.btn_choose_stamp = QPushButton("Choose Image / Stamp...")
        self.btn_choose_stamp.clicked.connect(self._choose_stamp_image)
        im_lay.addWidget(self.btn_choose_stamp)

        self.lbl_stamp_path = QLabel("No image selected")
        self.lbl_stamp_path.setStyleSheet("color: #9ca3af; font-size: 11px;")
        im_lay.addWidget(self.lbl_stamp_path)

        im_lay.addWidget(QLabel("W:"))
        self.spin_stamp_w = QSpinBox()
        self.spin_stamp_w.setRange(20, 1000)
        self.spin_stamp_w.setValue(160)
        im_lay.addWidget(self.spin_stamp_w)

        im_lay.addWidget(QLabel("H:"))
        self.spin_stamp_h = QSpinBox()
        self.spin_stamp_h.setRange(20, 1000)
        self.spin_stamp_h.setValue(80)
        im_lay.addWidget(self.spin_stamp_h)

        btn_exec_stamp = QPushButton("🖼 Place Stamp...")
        btn_exec_stamp.setProperty("class", "primaryButton")
        btn_exec_stamp.clicked.connect(self._execute_insert_image)
        im_lay.addWidget(btn_exec_stamp)
        tools_tab.addTab(tab_img, "🖼 Place Image / Stamp")

        layout.addWidget(tools_tab)

        lbl_ed_hint = QLabel("Tip: Click anywhere on the page image below to choose where your text or stamp will appear.")
        lbl_ed_hint.setStyleSheet("color: #6e6e73; font-size: 11.5px; padding-left: 2px;")
        layout.addWidget(lbl_ed_hint)

        self.editor_scroll = QScrollArea()
        self.editor_scroll.setObjectName("previewScroll")
        self.editor_scroll.setWidgetResizable(True)
        self.editor_canvas_container = QWidget()
        c_vlay = QVBoxLayout(self.editor_canvas_container)
        c_vlay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.editor_canvas_lbl = QLabel("Add a PDF file to redact words, insert text, or place a stamp.")
        self.editor_canvas_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.editor_canvas_lbl.setStyleSheet("background-color: #ffffff; color: #48484a; border: 1px solid #cbd5e1; border-radius: 6px; padding: 20px;")
        self.editor_canvas_lbl.mousePressEvent = self._on_canvas_clicked
        c_vlay.addWidget(self.editor_canvas_lbl)

        self.editor_scroll.setWidget(self.editor_canvas_container)
        layout.addWidget(self.editor_scroll, stretch=1)

    def _choose_stamp_image(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Select Image or Signature Stamp", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if p:
            self.lbl_stamp_path.setText(Path(p).name)
            self.lbl_stamp_path.setToolTip(p)

    def _on_canvas_clicked(self, event) -> None:
        pos = event.pos()
        zoom = max(self.editor_zoom, 0.1)
        self.spin_ed_x.setValue(int(pos.x() / zoom))
        self.spin_ed_y.setValue(int(pos.y() / zoom))

    def _editor_prev_page(self) -> None:
        if self.editor_current_page > 0:
            self.editor_current_page -= 1
            self._refresh_editor_canvas()

    def _editor_next_page(self) -> None:
        if self.editor_current_page < self.editor_total_pages - 1:
            self.editor_current_page += 1
            self._refresh_editor_canvas()

    def _editor_zoom_in(self) -> None:
        self.editor_zoom = min(3.0, round(self.editor_zoom + 0.2, 1))
        self.lbl_zoom_val.setText(f"{int(self.editor_zoom * 100)}%")
        self._refresh_editor_canvas()

    def _editor_zoom_out(self) -> None:
        self.editor_zoom = max(0.5, round(self.editor_zoom - 0.2, 1))
        self.lbl_zoom_val.setText(f"{int(self.editor_zoom * 100)}%")
        self._refresh_editor_canvas()

    def _refresh_editor_canvas(self) -> None:
        if not self.pages_data or self.editor_total_pages == 0:
            self.editor_canvas_lbl.setText("Add PDF documents to view and edit pages.")
            self.lbl_ed_page.setText("No document loaded")
            return

        self.editor_current_page = max(0, min(self.editor_current_page, len(self.pages_data) - 1))
        page_meta = self.pages_data[self.editor_current_page]
        self.lbl_ed_page.setText(f"Page {self.editor_current_page + 1} of {len(self.pages_data)} ({page_meta.get('doc_name', '')})")

        try:
            png_bytes = PDFEngine.render_page_hires(
                page_meta["source_file"],
                page_meta["orig_index"],
                zoom=self.editor_zoom,
                rotation=page_meta.get("rotation", 0),
            )
            px = QPixmap()
            px.loadFromData(png_bytes)
            self.editor_canvas_lbl.setPixmap(px)
        except Exception as e:
            self.editor_canvas_lbl.setText(f"Error rendering page: {e}")

    def _execute_redact_replace(self) -> None:
        if not self.pages_data:
            QMessageBox.warning(self, "No Document", "Please add a PDF document first.")
            return

        search_term = self.txt_ed_search.text().strip()
        if not search_term:
            QMessageBox.warning(self, "Search Term Required", "Please enter a word or phrase to find.")
            return

        replace_text = self.txt_ed_replace.text().strip() or None
        out_path, _ = QFileDialog.getSaveFileName(self, "Save Redacted/Modified PDF", "edited_document.pdf", "PDF Files (*.pdf)")
        if not out_path:
            return

        page_meta = self.pages_data[self.editor_current_page]
        self.progress_card.start_task("Applying In-Place Redactions / Replacements...")
        worker = TaskWorker(
            PDFEngine.redact_and_replace_text,
            file_path=page_meta["source_file"],
            output_path=out_path,
            search_term=search_term,
            replacement_text=replace_text,
        )
        worker.signals.finished.connect(lambda res: self._on_operation_done(
            "Redaction Complete",
            f"Successfully redacted/replaced {res['occurrences_redacted']} occurrences and saved to {res['output_file']}",
            res["output_file"],
        ))
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Redaction Failed", err))
        self.thread_pool.start(worker)

    def _execute_insert_text(self) -> None:
        if not self.pages_data:
            QMessageBox.warning(self, "No Document", "Please add a PDF document first.")
            return

        text = self.txt_ed_insert.text().strip()
        if not text:
            return

        x, y, fsize = self.spin_ed_x.value(), self.spin_ed_y.value(), self.spin_ed_fsize.value()
        out_path, _ = QFileDialog.getSaveFileName(self, "Save PDF with Inserted Text", "edited_document.pdf", "PDF Files (*.pdf)")
        if not out_path:
            return

        item = {
            "type": "text",
            "rect": (x, y, x + 350, y + 80),
            "text": text,
            "fontsize": fsize,
            "color": (0, 0, 0),
        }

        page_meta = self.pages_data[self.editor_current_page]
        self.progress_card.start_task("Inserting Text on Page...")
        worker = TaskWorker(
            PDFEngine.insert_content_on_page,
            file_path=page_meta["source_file"],
            output_path=out_path,
            page_index=page_meta["orig_index"],
            items=[item],
        )
        worker.signals.finished.connect(lambda res: self._on_operation_done("Text Inserted", f"Saved modified PDF to {res}", res))
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Insert Failed", err))
        self.thread_pool.start(worker)

    def _execute_insert_image(self) -> None:
        if not self.pages_data:
            QMessageBox.warning(self, "No Document", "Please add a PDF document first.")
            return

        img_p = self.lbl_stamp_path.toolTip()
        if not img_p or not Path(img_p).exists():
            QMessageBox.warning(self, "No Image Selected", "Please choose an image or stamp file first.")
            return

        x, y = self.spin_ed_x.value(), self.spin_ed_y.value()
        w, h = self.spin_stamp_w.value(), self.spin_stamp_h.value()
        out_path, _ = QFileDialog.getSaveFileName(self, "Save PDF with Stamp", "stamped_document.pdf", "PDF Files (*.pdf)")
        if not out_path:
            return

        item = {
            "type": "image",
            "rect": (x, y, x + w, y + h),
            "image_path": img_p,
        }

        page_meta = self.pages_data[self.editor_current_page]
        self.progress_card.start_task("Placing Image on Page...")
        worker = TaskWorker(
            PDFEngine.insert_content_on_page,
            file_path=page_meta["source_file"],
            output_path=out_path,
            page_index=page_meta["orig_index"],
            items=[item],
        )
        worker.signals.finished.connect(lambda res: self._on_operation_done("Image Placed", f"Saved stamped PDF to {res}", res))
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Placement Failed", err))
        self.thread_pool.start(worker)
