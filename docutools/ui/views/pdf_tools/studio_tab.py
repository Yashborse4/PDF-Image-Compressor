"""Merge & Reorder Studio tab mixin for PDFManagerView."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from docutools.core.pdf_engine import PDFEngine
from docutools.core.validator import format_file_size
from docutools.ui.components.drop_zone import DropZone
from docutools.ui.components.thumbnail_card import ThumbnailCard
from docutools.workers.task_worker import TaskWorker


class StudioTabMixin:
    """Visual Merge, Reorder, Rotate, and Ready Export tab."""

    def _build_studio_tab(self) -> None:
        layout = QVBoxLayout(self.tab_studio)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # 1. Top Document Summary Strip
        self.doc_strip_frame = QFrame()
        self.doc_strip_frame.setObjectName("docStripFrame")
        strip_layout = QHBoxLayout(self.doc_strip_frame)
        strip_layout.setContentsMargins(8, 4, 8, 4)
        strip_layout.setSpacing(8)

        lbl_doc_title = QLabel("Loaded Files:")
        lbl_doc_title.setStyleSheet("font-weight: 600; color: #94a3b8; font-size: 11px;")
        strip_layout.addWidget(lbl_doc_title)

        self.chips_container = QWidget()
        self.chips_layout = QHBoxLayout(self.chips_container)
        self.chips_layout.setContentsMargins(0, 0, 0, 0)
        self.chips_layout.setSpacing(6)
        strip_layout.addWidget(self.chips_container)

        strip_layout.addStretch()

        self.lbl_workspace_stat = QLabel("0 pages in workspace")
        self.lbl_workspace_stat.setStyleSheet("font-weight: 600; color: #60a5fa; font-size: 11px;")
        strip_layout.addWidget(self.lbl_workspace_stat)

        self.btn_add_more = QPushButton("+ Add More...")
        self.btn_add_more.setStyleSheet("padding: 3px 8px; font-size: 11px;")
        self.btn_add_more.clicked.connect(self._select_multiple_pdfs_dialog)
        strip_layout.addWidget(self.btn_add_more)

        self.btn_clear_all = QPushButton("Clear All")
        self.btn_clear_all.setStyleSheet("padding: 3px 8px; font-size: 11px; color: #ef4444;")
        self.btn_clear_all.clicked.connect(self._clear_studio)
        strip_layout.addWidget(self.btn_clear_all)

        self.doc_strip_frame.hide()
        layout.addWidget(self.doc_strip_frame)

        # 2. Clean Streamlined Page Organizer Toolbar
        self.organizer_toolbar = QFrame()
        self.organizer_toolbar.setObjectName("organizerToolbar")
        tb_layout = QHBoxLayout(self.organizer_toolbar)
        tb_layout.setContentsMargins(10, 6, 10, 6)
        tb_layout.setSpacing(6)

        btn_sel_all = QPushButton("Select All")
        btn_sel_all.clicked.connect(self._select_all_pages)
        tb_layout.addWidget(btn_sel_all)

        btn_desel_all = QPushButton("Clear")
        btn_desel_all.setToolTip("Clear page selection")
        btn_desel_all.clicked.connect(self._deselect_all_pages)
        tb_layout.addWidget(btn_desel_all)

        div1 = QFrame()
        div1.setFrameShape(QFrame.Shape.VLine)
        div1.setStyleSheet("color: rgba(128, 128, 128, 0.35); margin: 0 4px;")
        tb_layout.addWidget(div1)

        self.btn_rotate_selected = QPushButton("⟳ Rotate 90°")
        self.btn_rotate_selected.setToolTip("Rotate checked pages 90° clockwise")
        self.btn_rotate_selected.clicked.connect(self._rotate_selected_pages)
        tb_layout.addWidget(self.btn_rotate_selected)

        self.btn_remove_selected = QPushButton("🗑️ Delete Selected")
        self.btn_remove_selected.setToolTip("Remove all checked pages")
        self.btn_remove_selected.setProperty("dangerSoft", "true")
        self.btn_remove_selected.clicked.connect(self._remove_selected_pages)
        tb_layout.addWidget(self.btn_remove_selected)

        self.btn_undo_studio = QPushButton("↩️ Undo")
        self.btn_undo_studio.setEnabled(False)
        self.btn_undo_studio.setToolTip("Undo last page change")
        self.btn_undo_studio.setProperty("infoSoft", "true")
        self.btn_undo_studio.clicked.connect(self.undo_last_action)
        tb_layout.addWidget(self.btn_undo_studio)

        self.btn_inspect_large = QPushButton("🔍 View Large")
        self.btn_inspect_large.setToolTip("Inspect and zoom pages in a large viewer")
        self.btn_inspect_large.setProperty("infoSoft", "true")
        self.btn_inspect_large.clicked.connect(lambda: self._open_large_preview(0))
        tb_layout.addWidget(self.btn_inspect_large)

        tb_layout.addStretch()

        self.combo_thumb_size = QComboBox()
        self.combo_thumb_size.addItems(["Size: Normal", "Size: Large", "Size: Extra Large"])
        self.combo_thumb_size.setToolTip("Resize page previews")
        self.combo_thumb_size.currentIndexChanged.connect(self._on_thumb_size_changed)
        tb_layout.addWidget(self.combo_thumb_size)

        self.organizer_toolbar.hide()
        layout.addWidget(self.organizer_toolbar)

        # 3. Main Central Splitter (Organizer Grid on Left + Ready Options Panel on Right)
        self.studio_splitter = QSplitter(Qt.Orientation.Horizontal)

        self.grid_container = QWidget()
        grid_vbox = QVBoxLayout(self.grid_container)
        grid_vbox.setContentsMargins(0, 0, 0, 0)
        grid_vbox.setSpacing(0)

        self.studio_drop = DropZone(
            title="Drop PDFs or Photos (JPG, PNG) here to combine & arrange",
            subtitle="Add PDFs and images in any order — reorder, rotate, delete pages, then save as one PDF",
            file_filter="PDF & Photos (*.pdf *.jpg *.jpeg *.png *.webp *.bmp *.tiff *.tif)",
            multi_select=True,
        )
        self.studio_drop.files_dropped.connect(self.add_pdf_files)
        grid_vbox.addWidget(self.studio_drop)

        self.thumbnail_scroll = QScrollArea()
        self.thumbnail_scroll.setObjectName("thumbnailScroll")
        self.thumbnail_scroll.setWidgetResizable(True)
        self.thumbnail_container = QWidget()
        self.thumbnail_grid = QGridLayout(self.thumbnail_container)
        self.thumbnail_grid.setSpacing(12)
        self.thumbnail_grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.thumbnail_scroll.setWidget(self.thumbnail_container)
        self.thumbnail_scroll.hide()
        grid_vbox.addWidget(self.thumbnail_scroll, stretch=1)

        self.studio_splitter.addWidget(self.grid_container)

        # --- Right Container: Ready & Export PDF Panel ---
        self.options_panel = QFrame()
        self.options_panel.setObjectName("pdfOptionsPanel")
        self.options_panel.setMinimumWidth(320)
        self.options_panel.setMaximumWidth(420)

        panel_scroll = QScrollArea()
        panel_scroll.setWidgetResizable(True)
        panel_scroll.setStyleSheet("border: none; background: transparent;")

        panel_inner = QWidget()
        panel_inner.setStyleSheet("background: transparent;")
        panel_layout = QVBoxLayout(panel_inner)
        panel_layout.setContentsMargins(14, 14, 14, 14)
        panel_layout.setSpacing(12)

        lbl_panel_title = QLabel("Save & Export PDF")
        lbl_panel_title.setStyleSheet("font-size: 15px; font-weight: 700; color: #007aff;")
        panel_layout.addWidget(lbl_panel_title)

        lbl_panel_sub = QLabel("Export your combined PDF as-is, or check any optional extras below.")
        lbl_panel_sub.setStyleSheet("color: #6e6e73; font-size: 11px;")
        lbl_panel_sub.setWordWrap(True)
        panel_layout.addWidget(lbl_panel_sub)

        self.summary_badge = QFrame()
        self.summary_badge.setProperty("class", "cardFrame")
        sum_lay = QVBoxLayout(self.summary_badge)
        sum_lay.setContentsMargins(10, 8, 10, 8)
        sum_lay.setSpacing(4)
        self.lbl_sum_pages = QLabel("Pages to Export: 0")
        self.lbl_sum_pages.setStyleSheet("font-weight: 700; color: #007aff; font-size: 13px;")
        self.lbl_sum_docs = QLabel("Merged Documents: 0")
        self.lbl_sum_docs.setStyleSheet("color: #6e6e73; font-size: 11px;")
        sum_lay.addWidget(self.lbl_sum_pages)
        sum_lay.addWidget(self.lbl_sum_docs)
        panel_layout.addWidget(self.summary_badge)

        grp_scope = QGroupBox("Pages to Include")
        lay_scope = QVBoxLayout(grp_scope)
        lay_scope.setSpacing(6)
        self.rad_export_all = QRadioButton("All Pages")
        self.rad_export_all.setChecked(True)
        self.rad_export_all.toggled.connect(self._update_export_summary)
        self.rad_export_selected = QRadioButton("Checked Pages Only")
        self.rad_export_selected.toggled.connect(self._update_export_summary)
        lay_scope.addWidget(self.rad_export_all)
        lay_scope.addWidget(self.rad_export_selected)
        panel_layout.addWidget(grp_scope)

        # Optional: Compression
        grp_comp = QGroupBox("Optional: Make File Smaller")
        lay_comp = QVBoxLayout(grp_comp)
        lay_comp.setSpacing(6)
        self.chk_compress = QCheckBox("Shrink output PDF size")
        self.chk_compress.setToolTip("Make the saved PDF smaller for email or upload")
        lay_comp.addWidget(self.chk_compress)

        self.frame_comp_opts = QFrame()
        row_prof = QHBoxLayout(self.frame_comp_opts)
        row_prof.setContentsMargins(0, 2, 0, 0)
        row_prof.addWidget(QLabel("Level:"))
        self.combo_compress_profile = QComboBox()
        self.combo_compress_profile.addItems(["Balanced (Recommended)", "Smallest Size", "Best Quality"])
        self.combo_compress_profile.setCurrentIndex(0)
        row_prof.addWidget(self.combo_compress_profile)
        lay_comp.addWidget(self.frame_comp_opts)
        self.frame_comp_opts.hide()
        self.chk_compress.toggled.connect(self.frame_comp_opts.setVisible)
        panel_layout.addWidget(grp_comp)

        # Optional: Password Lock
        grp_sec = QGroupBox("Optional: Password Lock")
        lay_sec = QVBoxLayout(grp_sec)
        lay_sec.setSpacing(6)
        self.chk_protect = QCheckBox("Lock with a password")
        lay_sec.addWidget(self.chk_protect)

        self.frame_sec_opts = QFrame()
        lay_sec_opts = QVBoxLayout(self.frame_sec_opts)
        lay_sec_opts.setContentsMargins(0, 2, 0, 0)
        lay_sec_opts.setSpacing(6)
        self.txt_protect_pwd = QLineEdit()
        self.txt_protect_pwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_protect_pwd.setPlaceholderText("Enter password to open PDF")
        lay_sec_opts.addWidget(self.txt_protect_pwd)

        row_perms = QHBoxLayout()
        self.chk_allow_print = QCheckBox("Allow Printing")
        self.chk_allow_print.setChecked(True)
        self.chk_allow_copy = QCheckBox("Allow Copying")
        self.chk_allow_copy.setChecked(True)
        row_perms.addWidget(self.chk_allow_print)
        row_perms.addWidget(self.chk_allow_copy)
        lay_sec_opts.addLayout(row_perms)
        lay_sec.addWidget(self.frame_sec_opts)
        self.frame_sec_opts.hide()
        self.chk_protect.toggled.connect(self.frame_sec_opts.setVisible)
        panel_layout.addWidget(grp_sec)

        # Optional: Watermark
        grp_wm = QGroupBox("Optional: Watermark")
        lay_wm = QVBoxLayout(grp_wm)
        lay_wm.setSpacing(6)
        self.chk_watermark = QCheckBox("Add watermark text")
        lay_wm.addWidget(self.chk_watermark)

        self.frame_wm_opts = QFrame()
        lay_wm_opts = QVBoxLayout(self.frame_wm_opts)
        lay_wm_opts.setContentsMargins(0, 2, 0, 0)
        lay_wm_opts.setSpacing(6)
        self.txt_watermark = QLineEdit("CONFIDENTIAL")
        lay_wm_opts.addWidget(self.txt_watermark)

        row_tags = QHBoxLayout()
        row_tags.setSpacing(4)
        for tag in ["CONFIDENTIAL", "APPROVED", "DRAFT", "FINAL"]:
            btn_t = QPushButton(tag)
            btn_t.setStyleSheet("font-size: 10px; padding: 3px 6px; min-height: 0px;")
            btn_t.clicked.connect(lambda chk=False, t=tag: self.txt_watermark.setText(t))
            row_tags.addWidget(btn_t)
        lay_wm_opts.addLayout(row_tags)
        lay_wm.addWidget(self.frame_wm_opts)
        self.frame_wm_opts.hide()
        self.chk_watermark.toggled.connect(self.frame_wm_opts.setVisible)
        panel_layout.addWidget(grp_wm)

        # Optional: Sign & Verify
        grp_sign = QGroupBox("Optional: Sign & Verify")
        lay_sign = QVBoxLayout(grp_sign)
        lay_sign.setSpacing(6)
        self.chk_sign = QCheckBox("Sign & mark as verified PDF")
        self.chk_sign.setToolTip("Automatically sign and verify your PDF — no setup needed")
        lay_sign.addWidget(self.chk_sign)

        self.frame_sign_opts = QFrame()
        lay_so = QVBoxLayout(self.frame_sign_opts)
        lay_so.setContentsMargins(0, 2, 0, 0)
        lay_so.setSpacing(6)

        self.chk_sign_visible = QCheckBox("Add visible 'Verified' stamp on page")
        self.chk_sign_visible.setChecked(True)
        lay_so.addWidget(self.chk_sign_visible)

        self.chk_studio_custom_cert = QCheckBox("Use custom certificate (.p12 / .pfx)")
        self.chk_studio_custom_cert.setChecked(False)
        lay_so.addWidget(self.chk_studio_custom_cert)

        self.studio_cert_box = QWidget()
        cert_lay = QVBoxLayout(self.studio_cert_box)
        cert_lay.setContentsMargins(0, 0, 0, 0)
        cert_lay.setSpacing(6)

        row_c = QHBoxLayout()
        self.txt_sign_cert = QLineEdit()
        self.txt_sign_cert.setPlaceholderText("Path to .p12/.pfx certificate...")
        row_c.addWidget(self.txt_sign_cert, stretch=1)
        btn_browse_c = QPushButton("Browse...")
        btn_browse_c.clicked.connect(self._browse_signing_cert)
        row_c.addWidget(btn_browse_c)
        cert_lay.addLayout(row_c)

        self.txt_sign_pwd = QLineEdit()
        self.txt_sign_pwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_sign_pwd.setPlaceholderText("Certificate password")
        cert_lay.addWidget(self.txt_sign_pwd)

        self.txt_sign_reason = QLineEdit("Verified & Approved")
        self.txt_sign_reason.setPlaceholderText("Signing reason (optional)")
        cert_lay.addWidget(self.txt_sign_reason)

        self.txt_sign_loc = QLineEdit()
        self.txt_sign_loc.setPlaceholderText("Location (optional)")
        cert_lay.addWidget(self.txt_sign_loc)

        self.studio_cert_box.hide()
        self.chk_studio_custom_cert.toggled.connect(self.studio_cert_box.setVisible)
        lay_so.addWidget(self.studio_cert_box)

        self.frame_sign_opts.hide()
        self.chk_sign.toggled.connect(self.frame_sign_opts.setVisible)
        lay_sign.addWidget(self.frame_sign_opts)
        panel_layout.addWidget(grp_sign)

        panel_layout.addStretch()

        self.btn_export_ready = QPushButton("💾 Save & Export PDF...")
        self.btn_export_ready.setProperty("class", "primaryButton")
        self.btn_export_ready.setMinimumHeight(42)
        self.btn_export_ready.setStyleSheet("font-size: 13.5px; font-weight: 700;")
        self.btn_export_ready.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_ready.clicked.connect(self._execute_assemble_ready_pdf)
        panel_layout.addWidget(self.btn_export_ready)

        panel_scroll.setWidget(panel_inner)
        panel_outer_layout = QVBoxLayout(self.options_panel)
        panel_outer_layout.setContentsMargins(0, 0, 0, 0)
        panel_outer_layout.addWidget(panel_scroll)

        self.studio_splitter.addWidget(self.options_panel)
        self.studio_splitter.setStretchFactor(0, 3)
        self.studio_splitter.setStretchFactor(1, 1)

        layout.addWidget(self.studio_splitter, stretch=1)

    def _on_thumb_size_changed(self, idx: int) -> None:
        if idx == 0:
            self.thumbnail_card_w, self.thumbnail_card_h = 180, 255
        elif idx == 1:
            self.thumbnail_card_w, self.thumbnail_card_h = 240, 330
        elif idx == 2:
            self.thumbnail_card_w, self.thumbnail_card_h = 310, 420
        self._refresh_thumbnail_grid()

    def _refresh_thumbnail_grid(self) -> None:
        """Redraw thumbnail cards from current pages_data."""
        prev_selections = [w.is_selected() for w in self.thumbnail_widgets]

        for w in self.thumbnail_widgets:
            self.thumbnail_grid.removeWidget(w)
            w.hide()
            w.deleteLater()
        self.thumbnail_widgets.clear()

        if not self.pages_data:
            self.thumbnail_scroll.hide()
            self.organizer_toolbar.hide()
            self.studio_drop.show()
            return

        self.studio_drop.hide()
        self.organizer_toolbar.show()
        self.thumbnail_scroll.show()

        container_w = max(self.thumbnail_scroll.viewport().width(), 650)
        cols = max(1, container_w // (self.thumbnail_card_w + 16))

        for i, item in enumerate(self.pages_data):
            row = i // cols
            col = i % cols

            doc_label = f"Doc {item['doc_id']}" if len(self.loaded_documents) > 1 else ""
            card = ThumbnailCard(
                page_index=i,
                page_number=i + 1,
                pixmap_bytes=item["pixmap_bytes"],
                card_width=self.thumbnail_card_w,
                card_height=self.thumbnail_card_h,
                doc_label=doc_label,
                doc_color=item.get("doc_color", "#60a5fa"),
                rotation=item.get("rotation", 0),
            )
            card.selection_changed.connect(self._on_card_selection_changed)
            card.inspect_requested.connect(lambda idx: QTimer.singleShot(0, lambda i=idx: self._open_large_preview(i)))
            card.rotate_requested.connect(self._on_card_rotate)
            card.delete_requested.connect(self._on_card_delete)
            card.move_left_requested.connect(self._on_card_move_left)
            card.move_right_requested.connect(self._on_card_move_right)

            if i < len(prev_selections):
                card.set_selected(prev_selections[i])

            self.thumbnail_grid.addWidget(card, row, col)
            self.thumbnail_widgets.append(card)

        self._update_export_summary()

    def _on_card_selection_changed(self, index: int, is_selected: bool) -> None:
        self._update_export_summary()

    def _select_all_pages(self) -> None:
        for w in self.thumbnail_widgets:
            w.set_selected(True)
        self._update_export_summary()

    def _deselect_all_pages(self) -> None:
        for w in self.thumbnail_widgets:
            w.set_selected(False)
        self._update_export_summary()

    def _invert_selection(self) -> None:
        for w in self.thumbnail_widgets:
            w.set_selected(not w.is_selected())
        self._update_export_summary()

    def _remove_selected_pages(self) -> None:
        selected_indices = {i for i, w in enumerate(self.thumbnail_widgets) if w.is_selected()}
        if not selected_indices:
            QMessageBox.information(self, "No Pages Selected", "Please select at least one page using the checkboxes to remove.")
            return
        self._push_undo_state()
        self.pages_data = [p for i, p in enumerate(self.pages_data) if i not in selected_indices]
        self._sync_all_page_views()

    def _rotate_selected_pages(self) -> None:
        selected = [i for i, w in enumerate(self.thumbnail_widgets) if w.is_selected() and i < len(self.pages_data)]
        if not selected:
            QMessageBox.information(self, "No Pages Selected", "Please select at least one page to rotate.")
            return
        self._push_undo_state()
        for i in selected:
            new_rot = (self.pages_data[i].get("rotation", 0) + 90) % 360
            self.pages_data[i]["rotation"] = new_rot
            if i < len(self.thumbnail_widgets):
                self.thumbnail_widgets[i].set_pixmap(self.pages_data[i]["pixmap_bytes"], rotation=new_rot)
            if i < len(self.remover_widgets):
                self.remover_widgets[i].set_pixmap(self.pages_data[i]["pixmap_bytes"], rotation=new_rot)
        self._refresh_editor_canvas()

    def _update_export_summary(self) -> None:
        total = len(self.pages_data)
        selected_count = sum(1 for w in self.thumbnail_widgets if w.is_selected())

        self.lbl_workspace_stat.setText(f"{total} page(s) in workspace")
        self.lbl_sum_pages.setText(f"Pages to Export: {selected_count if self.rad_export_selected.isChecked() else total}")
        self.lbl_sum_docs.setText(f"Merged Documents: {len(self.loaded_documents)}")

        self.rad_export_all.setText(f"Export All Remaining Pages ({total})")
        self.rad_export_selected.setText(f"Export Selected Pages Only ({selected_count})")

    def _execute_assemble_ready_pdf(self) -> None:
        if not self.pages_data:
            QMessageBox.warning(self, "No Pages", "Workspace is empty. Please add PDF or photo files first.")
            return

        if self.rad_export_selected.isChecked():
            pages_to_export = [p for i, p in enumerate(self.pages_data) if self.thumbnail_widgets[i].is_selected()]
            if not pages_to_export:
                QMessageBox.warning(self, "No Pages Selected", "Please select at least one page or choose 'Export All Remaining Pages'.")
                return
        else:
            pages_to_export = self.pages_data

        out_path, _ = QFileDialog.getSaveFileName(self, "Save Ready PDF Document", "ready_document.pdf", "PDF Files (*.pdf)")
        if not out_path:
            return

        prof_map = {0: "medium", 1: "high", 2: "low"}
        comp_profile = prof_map.get(self.combo_compress_profile.currentIndex(), "medium")
        user_pwd = self.txt_protect_pwd.text().strip() if self.chk_protect.isChecked() else None
        wm_text = self.txt_watermark.text().strip() if self.chk_watermark.isChecked() else None

        if self.chk_sign.isChecked():
            if self.chk_protect.isChecked():
                QMessageBox.warning(
                    self, "Choose One Security Option",
                    "You can't add a password lock and a digital signature at the same time.\n"
                    "Please uncheck either Password Lock or Sign & Verify.",
                )
                return
            if hasattr(self, "chk_studio_custom_cert") and self.chk_studio_custom_cert.isChecked():
                sign_cert = self.txt_sign_cert.text().strip()
                sign_pwd = self.txt_sign_pwd.text()
                sign_reason = self.txt_sign_reason.text().strip() or "Verified & Approved"
                sign_loc = self.txt_sign_loc.text().strip()
                if not sign_cert or not Path(sign_cert).is_file():
                    QMessageBox.warning(
                        self, "Certificate Missing",
                        "Please select a valid .p12/.pfx file or uncheck 'Use custom certificate'.",
                    )
                    return
            else:
                sign_cert, sign_pwd = PDFEngine.ensure_default_signing_cert()
                sign_reason = "Verified & Approved"
                sign_loc = ""
            sign_vis = self.chk_sign_visible.isChecked()
        else:
            sign_cert = sign_pwd = sign_reason = sign_loc = None
            sign_vis = False

        self.progress_card.start_task("Assembling and Readying Final PDF...")

        worker = TaskWorker(
            PDFEngine.assemble_pdf,
            pages_spec=pages_to_export,
            output_path=out_path,
            compress=self.chk_compress.isChecked(),
            compress_profile=comp_profile,
            user_password=user_pwd,
            allow_printing=self.chk_allow_print.isChecked(),
            allow_copying=self.chk_allow_copy.isChecked(),
            watermark_text=wm_text,
            sign_certificate_path=sign_cert,
            sign_password=sign_pwd,
            sign_reason=sign_reason,
            sign_location=sign_loc,
            sign_visible=sign_vis,
        )
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(self._on_assembly_finished)
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("PDF Assembly Failed", err))
        self.thread_pool.start(worker)

    def _on_assembly_finished(self, result: Dict[str, Any]) -> None:
        out_file = result["output_file"]
        pages_count = result["pages_count"]
        size_str = format_file_size(result["file_size"])

        self.db.add_recent_file(out_file, file_type="pdf")
        is_signed = result.get("signed", False)
        self.db.log_operation(
            module="PDF Tools",
            action="Save & Export PDF",
            input_summary=Path(self.loaded_documents[0]["file_path"]).name if self.loaded_documents else "Multi-PDF",
            output_file=out_file,
            final_size=result.get("file_size"),
            status="success",
        )

        signed_note = "\n🔏 Signed & verified." if is_signed else ""
        msg = f"Your PDF has been saved!{signed_note}\n\nPages: {pages_count}\nSize: {size_str}\nSaved to: {out_file}"
        self._on_operation_done("PDF Saved", msg, out_file)
