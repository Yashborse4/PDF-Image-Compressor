"""
All-in-One PDF Studio & Manager View Coordinator for DocuTools.
Composes modular tab mixins from ``docutools.ui.views.pdf_tools`` while owning
shared workspace state, undo history, multi-file ingestion, and live preview.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from docutools.core.database import Database
from docutools.core.pdf_engine import PDFEngine
from docutools.core.validator import get_file_type, validate_file
from docutools.ui.components.page_preview_dialog import PagePreviewDialog
from docutools.ui.components.pdf_preview_widget import PDFPreviewWidget
from docutools.ui.components.progress_card import ProgressCard
from docutools.ui.components.thumbnail_card import ThumbnailCard
from docutools.ui.views.pdf_tools import (
    CompressTabMixin,
    EditorTabMixin,
    ProtectTabMixin,
    RemoverTabMixin,
    SigningTabMixin,
    SplitTabMixin,
    StudioTabMixin,
)
from docutools.workers.task_worker import TaskWorker

DOC_PALETTE = ["#3b82f6", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899", "#06b6d4"]


class PDFManagerView(
    StudioTabMixin,
    RemoverTabMixin,
    SplitTabMixin,
    CompressTabMixin,
    ProtectTabMixin,
    SigningTabMixin,
    EditorTabMixin,
    QWidget,
):
    """Unified PDF & Photo Workbench coordinating modular tab mixins."""

    def __init__(self, db: Database, thread_pool: QThreadPool, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.db = db
        self.thread_pool = thread_pool

        self.loaded_documents: List[Dict[str, Any]] = []
        self.pages_data: List[Dict[str, Any]] = []
        self._undo_stack: List[List[Dict[str, Any]]] = []
        self.thumbnail_widgets: List[ThumbnailCard] = []
        self.remover_widgets: List[ThumbnailCard] = []

        self.thumbnail_card_w: int = 180
        self.thumbnail_card_h: int = 255

        self.editor_current_page: int = 0
        self.editor_zoom: float = 1.2
        self.editor_total_pages: int = 0

        self._init_ui()

    @property
    def current_pdf_path(self) -> Optional[str]:
        if self.loaded_documents:
            return self.loaded_documents[0]["file_path"]
        return None

    def _get_first_doc_path(self) -> Optional[str]:
        return self.current_pdf_path

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 12, 16, 14)
        main_layout.setSpacing(10)

        ribbon_frame = QFrame()
        ribbon_frame.setObjectName("pdfNavRibbon")
        ribbon_lay = QHBoxLayout(ribbon_frame)
        ribbon_lay.setContentsMargins(8, 6, 8, 6)
        ribbon_lay.setSpacing(4)

        self.mode_btn_group = QButtonGroup(self)
        self.mode_btn_group.setExclusive(True)
        mode_buttons = [
            ("📑 Merge", 0),
            ("🗑️ Remove Pages", 1),
            ("✂️ Split", 2),
            ("📉 Shrink", 3),
            ("🔒 Lock / Unlock", 4),
            ("🔏 Sign && Verify", 5),
            ("🪄 Redact && Stamp", 6),
        ]
        for label, tab_idx in mode_buttons:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("pdfTab", "true")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, idx=tab_idx: self.switch_to_tab(idx))
            self.mode_btn_group.addButton(btn, tab_idx)
            ribbon_lay.addWidget(btn)
            if tab_idx == 0:
                btn.setChecked(True)

        ribbon_lay.addStretch()

        self.btn_toggle_preview = QPushButton("👁 Preview")
        self.btn_toggle_preview.setCheckable(True)
        self.btn_toggle_preview.setChecked(False)
        self.btn_toggle_preview.setProperty("filterPill", "true")
        self.btn_toggle_preview.setToolTip("Show or hide the scrollable Live PDF Preview")
        self.btn_toggle_preview.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_preview.toggled.connect(self._toggle_preview_pane)
        ribbon_lay.addWidget(self.btn_toggle_preview)

        self.btn_open_pdf = QPushButton("➕ Add PDF / Photo")
        self.btn_open_pdf.setProperty("class", "primaryButton")
        self.btn_open_pdf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_pdf.clicked.connect(self._select_multiple_pdfs_dialog)
        ribbon_lay.addWidget(self.btn_open_pdf)

        main_layout.addWidget(ribbon_frame)

        self.progress_card = ProgressCard()
        main_layout.addWidget(self.progress_card)

        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.tabs.setDocumentMode(True)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.tab_studio = QWidget()
        self.tab_remover = QWidget()
        self.tab_split = QWidget()
        self.tab_compress = QWidget()
        self.tab_protect = QWidget()
        self.tab_sign = QWidget()
        self.tab_editor = QWidget()

        self.tabs.addTab(self.tab_studio, "Organize & Merge")
        self.tabs.addTab(self.tab_remover, "Page Remover")
        self.tabs.addTab(self.tab_split, "Split & Extract")
        self.tabs.addTab(self.tab_compress, "Compress & Optimize")
        self.tabs.addTab(self.tab_protect, "Password & Permissions")
        self.tabs.addTab(self.tab_sign, "Digital Signatures")
        self.tabs.addTab(self.tab_editor, "In-Place Content Editor")

        self.workspace_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.workspace_splitter.setHandleWidth(8)
        self.workspace_splitter.addWidget(self.tabs)

        self.preview_widget = PDFPreviewWidget()
        self.preview_widget.close_requested.connect(self._hide_preview_pane)
        self.preview_widget.hide()
        self.workspace_splitter.addWidget(self.preview_widget)
        self.workspace_splitter.setStretchFactor(0, 3)
        self.workspace_splitter.setStretchFactor(1, 2)

        main_layout.addWidget(self.workspace_splitter, stretch=1)

        self._build_studio_tab()
        self._build_remover_tab()
        self._build_split_tab()
        self._build_compress_tab()
        self._build_protect_tab()
        self._build_signing_tab()
        self._build_editor_tab()

    # =========================================================================
    # NAVIGATION & LIVE PREVIEW
    # =========================================================================
    def _toggle_preview_pane(self, visible: bool) -> None:
        self.preview_widget.setVisible(visible)
        if visible and self.preview_widget.file_path is None and self._get_first_doc_path():
            self.preview_widget.load_file(self._get_first_doc_path(), is_output=False)

    def _hide_preview_pane(self) -> None:
        self.btn_toggle_preview.setChecked(False)
        self.preview_widget.hide()

    def show_input_preview(self, file_path: str | Path, password: Optional[str] = None) -> None:
        if file_path and Path(file_path).is_file():
            if not self.preview_widget.isVisible():
                self.preview_widget.setVisible(True)
                self.btn_toggle_preview.blockSignals(True)
                self.btn_toggle_preview.setChecked(True)
                self.btn_toggle_preview.blockSignals(False)
            self.preview_widget.load_file(file_path, password=password, is_output=False)

    def show_output_preview(self, file_path: str | Path, password: Optional[str] = None) -> None:
        if file_path and Path(file_path).is_file() and str(file_path).lower().endswith(".pdf"):
            if not self.preview_widget.isVisible():
                self.preview_widget.setVisible(True)
                self.btn_toggle_preview.blockSignals(True)
                self.btn_toggle_preview.setChecked(True)
                self.btn_toggle_preview.blockSignals(False)
            self.preview_widget.load_pdf(file_path, password=password, is_output=True)

    def load_files_for_tab(self, file_paths: List[str], target_tab: str = "organize") -> None:
        self.switch_to_tab(target_tab)
        if not file_paths:
            return
        first = file_paths[0]
        if Path(first).is_file():
            for attr in (
                "txt_split_file",
                "txt_compress_file",
                "txt_protect_file",
                "txt_unprotect_file",
                "txt_tab_sign_in",
                "txt_tab_verify_file",
            ):
                if hasattr(self, attr):
                    getattr(self, attr).setText(first)
        if target_tab in {"organize", "merge", "studio", "remove", "remover", "delete", "editor", "edit"}:
            self.add_pdf_files(file_paths)
        elif Path(first).is_file():
            self.show_input_preview(first)

    def _on_tab_changed(self, index: int) -> None:
        btn = self.mode_btn_group.button(index)
        if btn and not btn.isChecked():
            btn.setChecked(True)

    def switch_to_tab(self, target: str | int) -> None:
        tab_map = {
            "studio": 0, "organize": 0, "merge": 0,
            "remove": 1, "remover": 1, "delete": 1,
            "split": 2,
            "compress": 3,
            "protect": 4, "unprotect": 4, "unlock": 4, "decrypt": 4, "security": 4,
            "sign": 5, "signature": 5,
            "editor": 6, "edit": 6,
        }
        idx = tab_map.get(target.lower(), 0) if isinstance(target, str) else max(0, min(6, target))
        self.tabs.setCurrentIndex(idx)
        btn = self.mode_btn_group.button(idx)
        if btn:
            btn.setChecked(True)

    # =========================================================================
    # MULTI-FILE INGESTION & WORKSPACE STATE
    # =========================================================================
    def _select_multiple_pdfs_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select PDF(s) or Photo(s) to Add",
            "",
            "PDF & Photos (*.pdf *.jpg *.jpeg *.png *.webp *.bmp *.tiff *.tif);;PDF Files (*.pdf);;Images (*.jpg *.jpeg *.png *.webp *.bmp *.tiff *.tif)",
        )
        if files:
            self.add_pdf_files(files)

    def _select_pdf_dialog(self) -> None:
        self._select_multiple_pdfs_dialog()

    def load_pdf(self, file_path: str) -> None:
        self.add_pdf_files([file_path])

    def add_pdf_files(self, file_paths: List[str]) -> None:
        """Add one or more PDF or image files into the active workspace queue."""
        valid_paths = []
        for p_str in file_paths:
            ftype = get_file_type(p_str)
            if ftype in {"pdf", "image"}:
                is_valid, msg = validate_file(p_str, expected_type=ftype)
            else:
                is_valid, msg = False, "Please select PDF or image files (JPG, PNG, WebP, BMP, TIFF)."
            if is_valid:
                valid_paths.append(str(Path(p_str).resolve()))
            else:
                QMessageBox.warning(self, "Invalid File", f"{Path(p_str).name}: {msg}")

        if not valid_paths:
            return

        self.progress_card.start_task(f"Importing {len(valid_paths)} file(s)...")

        def import_worker(progress_callback=None):
            new_docs, new_pages = [], []
            start_doc_id = len(self.loaded_documents) + 1

            for doc_idx, file_p in enumerate(valid_paths):
                curr_doc_id = start_doc_id + doc_idx
                color = DOC_PALETTE[(curr_doc_id - 1) % len(DOC_PALETTE)]

                info = PDFEngine.get_document_info(file_p)
                doc_name = info["file_name"]
                page_count = info["page_count"]

                new_docs.append({
                    "id": curr_doc_id,
                    "file_path": file_p,
                    "file_name": doc_name,
                    "file_size": info["file_size"],
                    "page_count": page_count,
                    "color": color,
                })

                for p_i in range(page_count):
                    if progress_callback:
                        pct = int(((doc_idx * 100) + ((p_i + 1) / max(page_count, 1) * 100)) / (len(valid_paths) * 100) * 100)
                        progress_callback(pct, f"Loading {doc_name} — page {p_i + 1}/{page_count}...")

                    thumb_bytes = PDFEngine.render_page_thumbnail(file_p, p_i, target_width=280)
                    new_pages.append({
                        "doc_id": curr_doc_id,
                        "doc_name": doc_name,
                        "doc_color": color,
                        "source_file": file_p,
                        "orig_index": p_i,
                        "rotation": 0,
                        "pixmap_bytes": thumb_bytes,
                    })

            return new_docs, new_pages

        worker = TaskWorker(import_worker)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(self._on_files_imported)
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Failed to import files", err))
        self.thread_pool.start(worker)

    def _on_files_imported(self, result: tuple) -> None:
        new_docs, new_pages = result
        self.loaded_documents.extend(new_docs)
        self.pages_data.extend(new_pages)

        for d in new_docs:
            self.db.add_recent_file(d["file_path"], file_type=get_file_type(d["file_path"]))

        if new_docs:
            first_path = new_docs[0]["file_path"]
            for attr in (
                "txt_split_file",
                "txt_compress_file",
                "txt_protect_file",
                "txt_unprotect_file",
                "txt_tab_sign_in",
                "txt_tab_verify_file",
            ):
                if hasattr(self, attr) and not getattr(self, attr).text():
                    getattr(self, attr).setText(first_path)

        self.editor_total_pages = len(self.pages_data)
        self.editor_current_page = 0

        self.progress_card.complete_task(f"Loaded {len(new_docs)} file(s) with {len(new_pages)} total page(s).")
        self.progress_card.hide()

        self._refresh_chips()
        self._sync_all_page_views()
        if new_docs:
            first_file = new_docs[0]["file_path"]
            if self.preview_widget.isVisible() or first_file.lower().endswith(".pdf"):
                self.show_input_preview(first_file)

    def _remove_document(self, doc_id: int) -> None:
        self.loaded_documents = [d for d in self.loaded_documents if d["id"] != doc_id]
        self.pages_data = [p for p in self.pages_data if p["doc_id"] != doc_id]

        if not self.pages_data:
            self._clear_studio()
        else:
            self._refresh_chips()
            self._sync_all_page_views()

    def _clear_studio(self) -> None:
        self.loaded_documents.clear()
        self.pages_data.clear()
        self._undo_stack.clear()
        self._update_undo_buttons()

        for grid, wlist in ((self.thumbnail_grid, self.thumbnail_widgets), (self.remover_grid, self.remover_widgets)):
            for w in wlist:
                grid.removeWidget(w)
                w.hide()
                w.deleteLater()
            wlist.clear()

        while self.chips_layout.count():
            item = self.chips_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self.doc_strip_frame.hide()
        self.organizer_toolbar.hide()
        self.thumbnail_scroll.hide()
        self.studio_drop.show()
        self.remover_scroll.hide()
        self.remover_drop.show()
        self.lbl_remover_count.setText("0 pages")

        self.editor_total_pages = 0
        self.editor_current_page = 0
        self.editor_canvas_lbl.setPixmap(QPixmap())
        self.editor_canvas_lbl.setText("Open a PDF file to view and edit pages.")
        self.lbl_ed_page.setText("No document loaded")

        self._update_export_summary()

    def _refresh_chips(self) -> None:
        while self.chips_layout.count():
            item = self.chips_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not self.loaded_documents:
            self.doc_strip_frame.hide()
            return

        for doc in self.loaded_documents:
            chip = QFrame()
            chip.setProperty("docChip", "true")
            color = doc["color"]
            chip.setStyleSheet(f"border: 1px solid {color}; border-radius: 6px; padding: 2px 6px;")
            c_lay = QHBoxLayout(chip)
            c_lay.setContentsMargins(4, 2, 4, 2)
            c_lay.setSpacing(6)

            lbl_name = QLabel(f"📄 {doc['file_name']} ({doc['page_count']}p)")
            lbl_name.setStyleSheet(f"color: {color}; font-weight: 600; font-size: 11px;")
            c_lay.addWidget(lbl_name)

            btn_del = QPushButton("✕")
            btn_del.setFixedSize(16, 16)
            btn_del.setToolTip(f"Remove {doc['file_name']} from workspace")
            btn_del.setStyleSheet("padding: 0; font-size: 9px; color: #f87171; border: none; background: transparent;")
            btn_del.clicked.connect(lambda chk=False, d_id=doc["id"]: self._remove_document(d_id))
            c_lay.addWidget(btn_del)

            self.chips_layout.addWidget(chip)

        self.doc_strip_frame.show()

    # =========================================================================
    # SHARED PAGE ACTIONS, UNDO & LARGE INSPECTOR
    # =========================================================================
    def _push_undo_state(self) -> None:
        self._undo_stack.append([dict(p) for p in self.pages_data])
        if len(self._undo_stack) > 30:
            self._undo_stack.pop(0)
        self._update_undo_buttons()

    def _update_undo_buttons(self) -> None:
        count = len(self._undo_stack)
        enabled = count > 0
        label = f"↩️ Undo ({count})" if count > 0 else "↩️ Undo"
        for attr in ("btn_undo_studio", "btn_undo_remover"):
            if hasattr(self, attr):
                getattr(self, attr).setEnabled(enabled)
                getattr(self, attr).setText(label)

    def undo_last_action(self) -> None:
        if not self._undo_stack:
            return
        self.pages_data = self._undo_stack.pop()
        self._update_undo_buttons()
        self._sync_all_page_views()

    def _on_card_rotate(self, index: int) -> None:
        if 0 <= index < len(self.pages_data):
            self._push_undo_state()
            new_rot = (self.pages_data[index].get("rotation", 0) + 90) % 360
            self.pages_data[index]["rotation"] = new_rot
            if index < len(self.thumbnail_widgets):
                self.thumbnail_widgets[index].set_pixmap(self.pages_data[index]["pixmap_bytes"], rotation=new_rot)
            if index < len(self.remover_widgets):
                self.remover_widgets[index].set_pixmap(self.pages_data[index]["pixmap_bytes"], rotation=new_rot)
            self._refresh_editor_canvas()

    def _on_card_delete(self, index: int) -> None:
        if 0 <= index < len(self.pages_data):
            self._push_undo_state()
            del self.pages_data[index]
            self._sync_all_page_views()

    def _on_card_move_left(self, index: int) -> None:
        if index > 0:
            self._push_undo_state()
            self.pages_data[index - 1], self.pages_data[index] = self.pages_data[index], self.pages_data[index - 1]
            self._sync_all_page_views()

    def _on_card_move_right(self, index: int) -> None:
        if index < len(self.pages_data) - 1:
            self._push_undo_state()
            self.pages_data[index + 1], self.pages_data[index] = self.pages_data[index], self.pages_data[index + 1]
            self._sync_all_page_views()

    def _sync_all_page_views(self) -> None:
        self._refresh_thumbnail_grid()
        self._refresh_remover_grid()
        self._update_export_summary()
        self._refresh_editor_canvas()

    def _open_large_preview(self, initial_index: int = 0) -> None:
        if not self.pages_data:
            QMessageBox.information(self, "No Document", "Please add at least one PDF or photo first.")
            return

        selected_indices = {i for i, w in enumerate(self.thumbnail_widgets) if w.is_selected()}
        primary_file = self.pages_data[0]["source_file"]

        dialog = PagePreviewDialog(
            file_path=primary_file,
            pages_data=self.pages_data,
            initial_index=initial_index,
            selected_indices=selected_indices,
            parent=self,
        )

        def on_selection_changed(idx: int, is_sel: bool):
            if 0 <= idx < len(self.thumbnail_widgets):
                self.thumbnail_widgets[idx].set_selected(is_sel)
            self._update_export_summary()

        def on_extract(selected_list: list):
            dialog.accept()
            self._deselect_all_pages()
            for idx in selected_list:
                if 0 <= idx < len(self.thumbnail_widgets):
                    self.thumbnail_widgets[idx].set_selected(True)
            self.rad_export_selected.setChecked(True)
            self._execute_assemble_ready_pdf()

        dialog.selection_changed.connect(on_selection_changed)
        dialog.select_all_requested.connect(self._select_all_pages)
        dialog.deselect_all_requested.connect(self._deselect_all_pages)
        dialog.rotate_page_requested.connect(self._on_card_rotate)
        dialog.delete_page_requested.connect(self._on_card_delete)
        dialog.extract_requested.connect(on_extract)

        dialog.exec()

    # =========================================================================
    # COMMON FEEDBACK HANDLERS
    # =========================================================================
    def _on_operation_done(self, title: str, message: str, file_path: Optional[str] = None) -> None:
        self.progress_card.complete_task(message)
        if file_path and Path(file_path).exists():
            self.show_output_preview(file_path)
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(message)
        box.setIcon(QMessageBox.Icon.Information)

        if file_path and Path(file_path).exists():
            btn_open_folder = box.addButton("Open Folder", QMessageBox.ButtonRole.ActionRole)
            box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
            box.exec()
            if box.clickedButton() == btn_open_folder:
                subprocess.Popen(["explorer", "/select,", str(Path(file_path).resolve())])
        else:
            box.exec()

    def _on_worker_error(self, title: str, error_msg: str) -> None:
        self.progress_card.fail_task(error_msg)
        QMessageBox.critical(self, title, f"An error occurred during processing:\n\n{error_msg}")
