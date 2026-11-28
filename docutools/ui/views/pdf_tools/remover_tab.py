"""Visual Page Remover tab mixin for PDFManagerView."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from docutools.core.pdf_engine import PDFEngine
from docutools.ui.components.drop_zone import DropZone
from docutools.ui.components.thumbnail_card import ThumbnailCard
from docutools.workers.task_worker import TaskWorker


class RemoverTabMixin:
    """Segregated visual page remover with per-page delete and undo support."""

    def _build_remover_tab(self) -> None:
        layout = QVBoxLayout(self.tab_remover)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        bar = QFrame()
        bar.setObjectName("removerToolbar")
        bar_lay = QHBoxLayout(bar)
        bar_lay.setContentsMargins(12, 8, 12, 8)
        bar_lay.setSpacing(8)

        lbl_r_title = QLabel("🗑️ Remove PDF Pages")
        lbl_r_title.setStyleSheet("font-weight: 700; font-size: 13.5px; color: #007aff;")
        bar_lay.addWidget(lbl_r_title)

        btn_load = QPushButton("+ Add PDF...")
        btn_load.clicked.connect(self._select_multiple_pdfs_dialog)
        bar_lay.addWidget(btn_load)

        btn_sel_all = QPushButton("Select All")
        btn_sel_all.clicked.connect(self._remover_select_all)
        bar_lay.addWidget(btn_sel_all)

        btn_desel_all = QPushButton("Clear")
        btn_desel_all.clicked.connect(self._remover_deselect_all)
        bar_lay.addWidget(btn_desel_all)

        self.btn_undo_remover = QPushButton("↩️ Undo")
        self.btn_undo_remover.setEnabled(False)
        self.btn_undo_remover.setToolTip("Restore last deleted or modified page")
        self.btn_undo_remover.setProperty("infoSoft", "true")
        self.btn_undo_remover.clicked.connect(self.undo_last_action)
        bar_lay.addWidget(self.btn_undo_remover)

        btn_remove_checked = QPushButton("🗑️ Delete Checked")
        btn_remove_checked.setProperty("dangerSoft", "true")
        btn_remove_checked.clicked.connect(self._remover_remove_checked)
        bar_lay.addWidget(btn_remove_checked)

        bar_lay.addStretch()

        self.lbl_remover_count = QLabel("0 pages")
        self.lbl_remover_count.setStyleSheet("color: #6e6e73; font-weight: 600; font-size: 11.5px;")
        bar_lay.addWidget(self.lbl_remover_count)

        btn_export_cleaned = QPushButton("💾 Save Cleaned PDF...")
        btn_export_cleaned.setProperty("class", "successButton")
        btn_export_cleaned.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_export_cleaned.clicked.connect(self._execute_export_cleaned_pdf)
        bar_lay.addWidget(btn_export_cleaned)

        layout.addWidget(bar)

        self.remover_drop = DropZone(
            title="Drop a PDF here to see pages and remove ones you don't need",
            subtitle="Click the red ✕ button on any page to remove it — or click Undo if you change your mind",
            file_filter="PDF Documents (*.pdf)",
            multi_select=True,
        )
        self.remover_drop.files_dropped.connect(self.add_pdf_files)
        layout.addWidget(self.remover_drop)

        self.remover_scroll = QScrollArea()
        self.remover_scroll.setObjectName("removerScroll")
        self.remover_scroll.setWidgetResizable(True)
        self.remover_container = QWidget()
        self.remover_grid = QGridLayout(self.remover_container)
        self.remover_grid.setContentsMargins(14, 14, 14, 14)
        self.remover_grid.setSpacing(14)
        self.remover_grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.remover_scroll.setWidget(self.remover_container)
        self.remover_scroll.hide()
        layout.addWidget(self.remover_scroll, stretch=1)

    def _refresh_remover_grid(self) -> None:
        """Redraw large, high-visibility page cards in the segregated Page Remover tab."""
        prev_sel = [w.is_selected() for w in self.remover_widgets]
        for w in self.remover_widgets:
            self.remover_grid.removeWidget(w)
            w.hide()
            w.deleteLater()
        self.remover_widgets.clear()

        if not self.pages_data:
            self.remover_scroll.hide()
            self.remover_drop.show()
            self.lbl_remover_count.setText("0 pages")
            return

        self.remover_drop.hide()
        self.remover_scroll.show()
        self.lbl_remover_count.setText(f"{len(self.pages_data)} page(s)")

        card_w, card_h = 215, 300
        container_w = max(self.remover_scroll.viewport().width(), 680)
        cols = max(1, container_w // (card_w + 16))

        for i, item in enumerate(self.pages_data):
            row = i // cols
            col = i % cols
            doc_label = f"Doc {item['doc_id']}" if len(self.loaded_documents) > 1 else ""
            card = ThumbnailCard(
                page_index=i,
                page_number=i + 1,
                pixmap_bytes=item["pixmap_bytes"],
                card_width=card_w,
                card_height=card_h,
                doc_label=doc_label,
                doc_color=item.get("doc_color", "#60a5fa"),
                rotation=item.get("rotation", 0),
            )
            card.inspect_requested.connect(lambda idx: QTimer.singleShot(0, lambda i=idx: self._open_large_preview(i)))
            card.rotate_requested.connect(self._on_card_rotate)
            card.delete_requested.connect(self._on_card_delete)
            card.move_left_requested.connect(self._on_card_move_left)
            card.move_right_requested.connect(self._on_card_move_right)
            if i < len(prev_sel):
                card.set_selected(prev_sel[i])
            self.remover_grid.addWidget(card, row, col)
            self.remover_widgets.append(card)

    def _remover_select_all(self) -> None:
        for w in self.remover_widgets:
            w.set_selected(True)

    def _remover_deselect_all(self) -> None:
        for w in self.remover_widgets:
            w.set_selected(False)

    def _remover_remove_checked(self) -> None:
        selected_indices = {i for i, w in enumerate(self.remover_widgets) if w.is_selected()}
        if not selected_indices:
            QMessageBox.information(self, "No Pages Selected", "Please select pages to remove or click the ✕ button on any page.")
            return
        self._push_undo_state()
        self.pages_data = [p for i, p in enumerate(self.pages_data) if i not in selected_indices]
        self._sync_all_page_views()

    def _execute_export_cleaned_pdf(self) -> None:
        if not self.pages_data:
            QMessageBox.warning(self, "No Pages", "No pages remaining to export.")
            return
        default_dir = str(Path(self.loaded_documents[0]["file_path"]).parent) if self.loaded_documents else ""
        default_name = f"{Path(self.loaded_documents[0]['file_path']).stem}_cleaned.pdf" if self.loaded_documents else "cleaned_document.pdf"
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Save Cleaned PDF", str(Path(default_dir) / default_name) if default_dir else default_name, "PDF Files (*.pdf)"
        )
        if not out_path:
            return
        self.progress_card.start_task("Saving cleaned PDF...")
        worker = TaskWorker(PDFEngine.assemble_pdf, pages_spec=list(self.pages_data), output_path=out_path)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(
            lambda res: self._on_operation_done("Cleaned PDF Saved", f"Saved {len(self.pages_data)} page(s) to:\n{out_path}", out_path)
        )
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Export Failed", err))
        self.thread_pool.start(worker)
