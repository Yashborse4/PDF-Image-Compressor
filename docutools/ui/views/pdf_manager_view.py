"""
All-in-One PDF Studio & Manager View for DocuTools.
Unified Single-Window PDF Workbench:
- Merge multiple PDFs into a single workspace
- Remove unneeded pages instantly (individual ✕ or bulk selection)
- Reorder and rotate pages visually with high-res thumbnails
- Large Page Inspector with zoom, selection, and rotation
- One-click Ready & Export with built-in compression, password protection, and watermarking
- All in the same window for rapid PDF assembly
- Additional sub-tabs for in-place text replacement/redaction and batch splitting
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from docutools.core.database import Database
from docutools.core.pdf_engine import PDFEngine
from docutools.core.validator import format_file_size, get_file_type, validate_file
from docutools.ui.components.digital_signature_dialog import DigitalSignatureDialog
from docutools.ui.components.drop_zone import DropZone
from docutools.ui.components.page_preview_dialog import PagePreviewDialog
from docutools.ui.components.pdf_preview_widget import PDFPreviewWidget
from docutools.ui.components.progress_card import ProgressCard
from docutools.ui.components.thumbnail_card import ThumbnailCard
from docutools.workers.task_worker import TaskWorker

DOC_PALETTE = ["#3b82f6", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899", "#06b6d4"]


class PDFManagerView(QWidget):
    """Integrated All-in-One PDF Studio and processing module."""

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

        # Advanced Editor state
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

        # Unified Enterprise Mode Toolbar (Single Navigation Control + Primary CTA)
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

        # Global Progress Card
        self.progress_card = ProgressCard()
        main_layout.addWidget(self.progress_card)

        # Main Workspace Container (QTabBar hidden — controlled cleanly by top segmented bar)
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

    def _toggle_preview_pane(self, visible: bool) -> None:
        self.preview_widget.setVisible(visible)
        if visible and self.preview_widget.file_path is None and self._get_first_doc_path():
            self.preview_widget.load_pdf(self._get_first_doc_path(), is_output=False)

    def _hide_preview_pane(self) -> None:
        self.btn_toggle_preview.setChecked(False)
        self.preview_widget.hide()

    def show_input_preview(self, file_path: str | Path, password: Optional[str] = None) -> None:
        """Load an input PDF into the live previewer (show pane first so width is accurate)."""
        if file_path and Path(file_path).is_file():
            if not self.preview_widget.isVisible():
                self.preview_widget.setVisible(True)
                self.btn_toggle_preview.blockSignals(True)
                self.btn_toggle_preview.setChecked(True)
                self.btn_toggle_preview.blockSignals(False)
            self.preview_widget.load_pdf(file_path, password=password, is_output=False)

    def show_output_preview(self, file_path: str | Path, password: Optional[str] = None) -> None:
        """Immediately display an exported PDF in the Instant Output Viewer."""
        if file_path and Path(file_path).is_file() and str(file_path).lower().endswith(".pdf"):
            if not self.preview_widget.isVisible():
                self.preview_widget.setVisible(True)
                self.btn_toggle_preview.blockSignals(True)
                self.btn_toggle_preview.setChecked(True)
                self.btn_toggle_preview.blockSignals(False)
            self.preview_widget.load_pdf(file_path, password=password, is_output=True)

    def load_files_for_tab(self, file_paths: List[str], target_tab: str = "organize") -> None:
        """Switch to the requested PDF tool tab and pre-load the dropped file(s)."""
        self.switch_to_tab(target_tab)
        if not file_paths:
            return
        first = file_paths[0]
        if Path(first).is_file():
            if hasattr(self, "txt_split_file"):
                self.txt_split_file.setText(first)
            if hasattr(self, "txt_compress_file"):
                self.txt_compress_file.setText(first)
            if hasattr(self, "txt_protect_file"):
                self.txt_protect_file.setText(first)
            if hasattr(self, "txt_unprotect_file"):
                self.txt_unprotect_file.setText(first)
            if hasattr(self, "txt_tab_sign_in"):
                self.txt_tab_sign_in.setText(first)
            if hasattr(self, "txt_tab_verify_file"):
                self.txt_tab_verify_file.setText(first)
        if target_tab in {"organize", "merge", "studio", "remove", "remover", "delete", "editor", "edit"}:
            self.add_pdf_files(file_paths)
        elif Path(first).is_file():
            self.show_input_preview(first)

    def _on_tab_changed(self, index: int) -> None:
        btn = self.mode_btn_group.button(index)
        if btn and not btn.isChecked():
            btn.setChecked(True)

    def switch_to_tab(self, target: str | int) -> None:
        """Switch active tab in PDF Manager."""
        tab_map = {
            "studio": 0,
            "organize": 0,
            "merge": 0,
            "remove": 1,
            "remover": 1,
            "delete": 1,
            "split": 2,
            "compress": 3,
            "protect": 4,
            "unprotect": 4,
            "unlock": 4,
            "decrypt": 4,
            "security": 4,
            "sign": 5,
            "signature": 5,
            "editor": 6,
            "edit": 6,
        }
        if isinstance(target, str):
            idx = tab_map.get(target.lower(), 0)
        else:
            idx = max(0, min(6, target))
        self.tabs.setCurrentIndex(idx)
        btn = self.mode_btn_group.button(idx)
        if btn:
            btn.setChecked(True)

    # =========================================================================
    # TAB 1: ALL-IN-ONE SINGLE-WINDOW PDF STUDIO
    # =========================================================================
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

        # --- Left Container: Drop Zone + Thumbnail Grid ---
        self.grid_container = QWidget()
        grid_vbox = QVBoxLayout(self.grid_container)
        grid_vbox.setContentsMargins(0, 0, 0, 0)
        grid_vbox.setSpacing(0)

        self.studio_drop = DropZone(
            title="Drop PDFs or Photos (JPG, PNG) here to combine & arrange",
            subtitle="Add PDFs and images in any order — reorder, rotate, delete pages, then save as one PDF",
            file_filter="PDF & Photos (*.pdf *.jpg *.jpeg *.png *.webp *.bmp *.tiff *.tif)",
            multi_select=True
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

        # Live export summary card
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

        # Scope Selection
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

        # Option: Compression (progressive disclosure)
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

        # Option: Security & Password (progressive disclosure)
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

        # Option: Watermark (progressive disclosure)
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

        # Option: Digital Signature (1-click auto cert by default!)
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

        # Primary Big Export Action Button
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

    # =========================================================================
    # TAB 2: IN-PLACE CONTENT EDITOR (Redaction, Text Box, Stamps)
    # =========================================================================
    def _build_editor_tab(self) -> None:
        layout = QVBoxLayout(self.tab_editor)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Editor toolbar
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

        # Tool operations
        tools_tab = QTabWidget()

        # 1. Redact / Replace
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

        # 2. Insert Text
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

        # 3. Insert Stamp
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

        # Editor Canvas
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

    # =========================================================================
    # TAB 2: SEGREGATED VISUAL PDF PAGE REMOVER (WITH CROSS DELETE & UNDO)
    # =========================================================================
    def _build_remover_tab(self) -> None:
        layout = QVBoxLayout(self.tab_remover)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # Action Bar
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

        # Empty Drop Zone
        self.remover_drop = DropZone(
            title="Drop a PDF here to see pages and remove ones you don't need",
            subtitle="Click the red ✕ button on any page to remove it — or click Undo if you change your mind",
            file_filter="PDF Documents (*.pdf)",
            multi_select=True,
        )
        self.remover_drop.files_dropped.connect(self.add_pdf_files)
        layout.addWidget(self.remover_drop)

        # Scrollable Page Grid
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

    # =========================================================================
    # TAB 3: SPLIT DOCUMENT (Scroll-safe + Drop Zone + Simple Controls)
    # =========================================================================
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

    # =========================================================================
    # TAB 4: SHRINK PDF SIZE (Plain English + Drop Zone + Scroll-Safe)
    # =========================================================================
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

        card = QFrame()
        card.setProperty("class", "cardFrame")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(14)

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
            subtitle="Or click Browse below to pick a PDF",
            file_filter="PDF Documents (*.pdf)",
            multi_select=False,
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
                progress_callback=progress_callback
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
                status="success"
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

    # =========================================================================
    # TAB 4: DEDICATED PDF PASSWORDS & SECURITY PERMISSIONS
    # =========================================================================
    def _build_protect_tab(self) -> None:
        outer = QVBoxLayout(self.tab_protect)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(12)

        # --- Left Pane: Encrypt / Protect PDF ---
        card = QFrame()
        card.setObjectName("paneProtect")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 16, 18, 16)
        card_layout.setSpacing(12)

        h_box = QHBoxLayout()
        icon_lbl = QLabel("🔒")
        icon_lbl.setStyleSheet("font-size: 22px;")
        h_box.addWidget(icon_lbl)
        h_text = QVBoxLayout()
        t_lbl = QLabel("Lock PDF with Password")
        t_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #007aff;")
        s_lbl = QLabel("Require a password before anyone can open this PDF.")
        s_lbl.setStyleSheet("color: #6e6e73; font-size: 11.5px;")
        s_lbl.setWordWrap(True)
        h_text.addWidget(t_lbl)
        h_text.addWidget(s_lbl)
        h_box.addLayout(h_text, stretch=1)
        card_layout.addLayout(h_box)

        grp_source = QGroupBox("PDF File")
        lay_source = QHBoxLayout(grp_source)
        self.txt_protect_file = QLineEdit()
        self.txt_protect_file.setPlaceholderText("Choose a PDF to lock...")
        if self._get_first_doc_path():
            self.txt_protect_file.setText(self._get_first_doc_path())
        lay_source.addWidget(self.txt_protect_file, stretch=1)
        btn_browse_prot = QPushButton("Browse…")
        btn_browse_prot.clicked.connect(self._browse_protect_file)
        lay_source.addWidget(btn_browse_prot)
        card_layout.addWidget(grp_source)

        grp_pw = QGroupBox("Set Password")
        lay_pw = QGridLayout(grp_pw)
        lay_pw.setSpacing(8)
        lay_pw.addWidget(QLabel("Password:"), 0, 0)
        self.txt_tab_user_pw = QLineEdit()
        self.txt_tab_user_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_tab_user_pw.setPlaceholderText("Type a password to open this PDF")
        lay_pw.addWidget(self.txt_tab_user_pw, 0, 1)

        self.chk_show_passwords = QCheckBox("Show password")
        self.chk_show_passwords.toggled.connect(self._toggle_show_passwords)
        lay_pw.addWidget(self.chk_show_passwords, 1, 1)
        card_layout.addWidget(grp_pw)

        self.chk_lock_adv = QCheckBox("More permission options (Optional)")
        self.chk_lock_adv.setChecked(False)
        card_layout.addWidget(self.chk_lock_adv)

        self.lock_adv_box = QWidget()
        adv_l = QVBoxLayout(self.lock_adv_box)
        adv_l.setContentsMargins(0, 0, 0, 0)
        adv_l.setSpacing(8)

        row_opw = QHBoxLayout()
        row_opw.addWidget(QLabel("Admin Password:"))
        self.txt_tab_owner_pw = QLineEdit()
        self.txt_tab_owner_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_tab_owner_pw.setPlaceholderText("Optional")
        row_opw.addWidget(self.txt_tab_owner_pw, stretch=1)
        adv_l.addLayout(row_opw)

        self.chk_tab_allow_print = QCheckBox("Allow printing")
        self.chk_tab_allow_print.setChecked(True)
        self.chk_tab_allow_copy = QCheckBox("Allow copying text")
        self.chk_tab_allow_copy.setChecked(False)
        adv_l.addWidget(self.chk_tab_allow_print)
        adv_l.addWidget(self.chk_tab_allow_copy)

        row_p_out = QHBoxLayout()
        row_p_out.addWidget(QLabel("Save As:"))
        self.txt_protect_out = QLineEdit()
        self.txt_protect_out.setPlaceholderText("Ask me when saving")
        row_p_out.addWidget(self.txt_protect_out, stretch=1)
        btn_browse_out = QPushButton("Choose…")
        btn_browse_out.clicked.connect(self._browse_protect_out)
        row_p_out.addWidget(btn_browse_out)
        adv_l.addLayout(row_p_out)

        self.lock_adv_box.hide()
        self.chk_lock_adv.toggled.connect(self.lock_adv_box.setVisible)
        card_layout.addWidget(self.lock_adv_box)

        card_layout.addStretch()

        btn_run_protect = QPushButton("🔒 Lock & Save PDF...")
        btn_run_protect.setProperty("class", "primaryButton")
        btn_run_protect.setMinimumHeight(42)
        btn_run_protect.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_run_protect.setStyleSheet("font-size: 13.5px; font-weight: 700;")
        btn_run_protect.clicked.connect(self._execute_protect_tab)
        card_layout.addWidget(btn_run_protect)
        splitter.addWidget(card)

        # --- Right Pane: Unlock / Remove PDF Password ---
        unprot_card = QFrame()
        unprot_card.setObjectName("paneUnprotect")
        unprot_layout = QVBoxLayout(unprot_card)
        unprot_layout.setContentsMargins(18, 16, 18, 16)
        unprot_layout.setSpacing(12)

        uh_box = QHBoxLayout()
        u_icon = QLabel("🔓")
        u_icon.setStyleSheet("font-size: 22px;")
        uh_box.addWidget(u_icon)
        uh_text = QVBoxLayout()
        ut_lbl = QLabel("Unlock PDF (Remove Password)")
        ut_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #059669;")
        us_lbl = QLabel("Save an unlocked copy that opens without asking for a password.")
        us_lbl.setStyleSheet("color: #6e6e73; font-size: 11.5px;")
        us_lbl.setWordWrap(True)
        uh_text.addWidget(ut_lbl)
        uh_text.addWidget(us_lbl)
        uh_box.addLayout(uh_text, stretch=1)
        unprot_layout.addLayout(uh_box)

        grp_u_src = QGroupBox("Locked PDF File")
        lay_u_src = QHBoxLayout(grp_u_src)
        self.txt_unprotect_file = QLineEdit()
        self.txt_unprotect_file.setPlaceholderText("Choose a locked PDF...")
        if self._get_first_doc_path():
            self.txt_unprotect_file.setText(self._get_first_doc_path())
        lay_u_src.addWidget(self.txt_unprotect_file, stretch=1)
        btn_u_src = QPushButton("Browse…")
        btn_u_src.clicked.connect(self._browse_unprotect_file)
        lay_u_src.addWidget(btn_u_src)
        unprot_layout.addWidget(grp_u_src)

        grp_u_pw = QGroupBox("Current Password")
        lay_u_pw = QGridLayout(grp_u_pw)
        lay_u_pw.setSpacing(8)
        lay_u_pw.addWidget(QLabel("Password:"), 0, 0)
        self.txt_unprotect_pw = QLineEdit()
        self.txt_unprotect_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_unprotect_pw.setPlaceholderText("Enter password (or leave blank if restriction-only)")
        lay_u_pw.addWidget(self.txt_unprotect_pw, 0, 1)

        self.chk_show_unprotect_pw = QCheckBox("Show password")
        self.chk_show_unprotect_pw.toggled.connect(
            lambda show: self.txt_unprotect_pw.setEchoMode(QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password)
        )
        lay_u_pw.addWidget(self.chk_show_unprotect_pw, 1, 1)
        unprot_layout.addWidget(grp_u_pw)

        self.chk_unlock_adv = QCheckBox("Custom save location (Optional)")
        self.chk_unlock_adv.setChecked(False)
        unprot_layout.addWidget(self.chk_unlock_adv)

        self.txt_unprotect_out = QLineEdit()
        self.txt_unprotect_out.setPlaceholderText("Ask me when saving")
        self.txt_unprotect_out.hide()
        self.chk_unlock_adv.toggled.connect(self.txt_unprotect_out.setVisible)
        unprot_layout.addWidget(self.txt_unprotect_out)

        unprot_layout.addStretch()

        btn_run_unprotect = QPushButton("🔓 Unlock & Save PDF...")
        btn_run_unprotect.setProperty("class", "successButton")
        btn_run_unprotect.setMinimumHeight(42)
        btn_run_unprotect.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_run_unprotect.setStyleSheet("font-size: 13.5px; font-weight: 700;")
        btn_run_unprotect.clicked.connect(self._execute_unprotect_tab)
        unprot_layout.addWidget(btn_run_unprotect)
        splitter.addWidget(unprot_card)

        layout.addWidget(splitter, stretch=1)
        scroll.setWidget(inner)

    def _browse_protect_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Select PDF to Lock", "", "PDF Files (*.pdf)")
        if file_path:
            self.txt_protect_file.setText(file_path)
            self.show_input_preview(file_path)

    def _browse_protect_out(self) -> None:
        initial = self.txt_protect_out.text() or ""
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Protected PDF As", initial, "PDF Files (*.pdf)")
        if file_path:
            self.txt_protect_out.setText(file_path)

    def _toggle_show_passwords(self, show: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password
        self.txt_tab_user_pw.setEchoMode(mode)
        self.txt_tab_owner_pw.setEchoMode(mode)

    def _execute_protect_tab(self) -> None:
        src = self.txt_protect_file.text().strip()
        if not src or not Path(src).is_file():
            QMessageBox.warning(self, "Invalid File", "Please select a valid PDF file to protect.")
            return

        user_pw = self.txt_tab_user_pw.text()
        owner_pw = self.txt_tab_owner_pw.text() or user_pw
        if not user_pw and not owner_pw:
            QMessageBox.warning(self, "Missing Password", "Please specify at least a User Open Password.")
            return

        out = self.txt_protect_out.text().strip()
        if not out:
            src_p = Path(src)
            default_out = str(src_p.parent / f"{src_p.stem}_protected.pdf")
            out, _ = QFileDialog.getSaveFileName(self, "Save Protected PDF As", default_out, "PDF Files (*.pdf)")
            if not out:
                return
            self.txt_protect_out.setText(out)

        allow_print = self.chk_tab_allow_print.isChecked()
        allow_copy = self.chk_tab_allow_copy.isChecked()

        self.progress_card.start_task(f"Locking {Path(src).name}...")

        def _worker_task(progress_callback=None):
            return PDFEngine.protect_pdf(
                file_path=src,
                output_path=out,
                user_password=user_pw,
                owner_password=owner_pw,
                allow_printing=allow_print,
                allow_copying=allow_copy,
                progress_callback=progress_callback
            )

        def _on_success(res):
            self.progress_card.complete_task("PDF locked cleanly!")
            self.db.log_operation(
                module="PDF Tools",
                action="Lock PDF",
                input_summary=Path(src).name,
                output_file=out,
                status="success"
            )
            self.db.add_recent_file(out, file_type="pdf")
            self.show_output_preview(out, password=user_pw)
            QMessageBox.information(
                self,
                "PDF Locked",
                f"Your PDF is now password-protected.\n\nSaved to: {out}"
            )

        def _on_error(err):
            self.progress_card.fail_task(str(err))
            QMessageBox.critical(self, "Could Not Lock PDF", f"Could not lock PDF:\n{err}")

        worker = TaskWorker(_worker_task)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(_on_success)
        worker.signals.error.connect(lambda err, tb: _on_error(err))
        self.thread_pool.start(worker)

    def _browse_unprotect_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Select Protected PDF", "", "PDF Files (*.pdf)")
        if file_path:
            self.txt_unprotect_file.setText(file_path)

    def _browse_unprotect_out(self) -> None:
        initial = self.txt_unprotect_out.text() or ""
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Unlocked PDF As", initial, "PDF Files (*.pdf)")
        if file_path:
            self.txt_unprotect_out.setText(file_path)

    def _execute_unprotect_tab(self) -> None:
        src = self.txt_unprotect_file.text().strip()
        if not src or not Path(src).is_file():
            QMessageBox.warning(self, "Invalid File", "Please select a valid protected PDF file.")
            return

        password = self.txt_unprotect_pw.text()
        out = self.txt_unprotect_out.text().strip()
        if not out:
            src_p = Path(src)
            default_out = str(src_p.parent / f"{src_p.stem}_unlocked.pdf")
            out, _ = QFileDialog.getSaveFileName(self, "Save Unlocked PDF As", default_out, "PDF Files (*.pdf)")
            if not out:
                return
            self.txt_unprotect_out.setText(out)

        self.progress_card.start_task(f"Removing password from {Path(src).name}...")

        def _on_success(res: str) -> None:
            self.progress_card.complete_task("PDF password removed!")
            self.db.log_operation(
                module="PDF Tools",
                action="Remove PDF Password",
                input_summary=Path(src).name,
                output_file=res,
                status="success",
            )
            QMessageBox.information(
                self,
                "Password Removed",
                f"PDF unlocked successfully!\n\nSaved to: {res}",
            )
            self.show_output_preview(res)

        def _on_error(err: str, tb: str) -> None:
            self.progress_card.fail_task(str(err))
            QMessageBox.critical(self, "Unlock Failed", f"Could not remove PDF password:\n{err}")

        worker = TaskWorker(PDFEngine.remove_password, src, out, password)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(_on_success)
        worker.signals.error.connect(_on_error)
        self.thread_pool.start(worker)

    # =========================================================================
    # MULTI-PDF INGESTION & DOCUMENT MANAGEMENT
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
        """Single file load compatibility."""
        self.add_pdf_files([file_path])

    def add_pdf_files(self, file_paths: List[str]) -> None:
        """Add one or more PDF or image files (JPG, PNG, etc.) into the active workspace queue."""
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

        self.progress_card.start_task(f"Importing {len(valid_paths)} PDF document(s)...")

        def import_worker(progress_callback=None):
            new_docs = []
            new_pages = []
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
                        "pixmap_bytes": thumb_bytes
                    })

            return new_docs, new_pages

        worker = TaskWorker(import_worker)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(self._on_files_imported)
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Failed to import PDF(s)", err))
        self.thread_pool.start(worker)

    def _on_files_imported(self, result: tuple) -> None:
        new_docs, new_pages = result
        self.loaded_documents.extend(new_docs)
        self.pages_data.extend(new_pages)

        for d in new_docs:
            self.db.add_recent_file(d["file_path"], file_type=get_file_type(d["file_path"]))

        if new_docs:
            first_path = new_docs[0]["file_path"]
            if hasattr(self, "txt_split_file") and not self.txt_split_file.text():
                self.txt_split_file.setText(first_path)
            if hasattr(self, "txt_compress_file") and not self.txt_compress_file.text():
                self.txt_compress_file.setText(first_path)
            if hasattr(self, "txt_protect_file") and not self.txt_protect_file.text():
                self.txt_protect_file.setText(first_path)
            if hasattr(self, "txt_unprotect_file") and not self.txt_unprotect_file.text():
                self.txt_unprotect_file.setText(first_path)
            if hasattr(self, "txt_tab_sign_in") and not self.txt_tab_sign_in.text():
                self.txt_tab_sign_in.setText(first_path)
            if hasattr(self, "txt_tab_verify_file") and not self.txt_tab_verify_file.text():
                self.txt_tab_verify_file.setText(first_path)

        self.editor_total_pages = len(self.pages_data)
        self.editor_current_page = 0

        self.progress_card.complete_task(f"Loaded {len(new_docs)} document(s) with {len(new_pages)} total page(s).")
        self.progress_card.hide()

        self._refresh_chips()
        self._refresh_thumbnail_grid()
        self._refresh_remover_grid()
        self._update_export_summary()
        self._refresh_editor_canvas()
        if new_docs:
            first_file = new_docs[0]["file_path"]
            if self.preview_widget.isVisible() or first_file.lower().endswith(".pdf"):
                if not self.preview_widget.isVisible():
                    self.preview_widget.setVisible(True)
                    self.btn_toggle_preview.blockSignals(True)
                    self.btn_toggle_preview.setChecked(True)
                    self.btn_toggle_preview.blockSignals(False)
                self.preview_widget.load_file(first_file, is_output=False)

    def _remove_document(self, doc_id: int) -> None:
        """Remove an entire document and its pages from the workspace."""
        self.loaded_documents = [d for d in self.loaded_documents if d["id"] != doc_id]
        self.pages_data = [p for p in self.pages_data if p["doc_id"] != doc_id]

        if not self.pages_data:
            self._clear_studio()
        else:
            self._refresh_chips()
            self._refresh_thumbnail_grid()
            self._refresh_remover_grid()
            self._update_export_summary()
            self._refresh_editor_canvas()

    def _clear_studio(self) -> None:
        """Reset workspace completely."""
        self.loaded_documents.clear()
        self.pages_data.clear()
        self._undo_stack.clear()
        self._update_undo_buttons()

        for w in self.thumbnail_widgets:
            self.thumbnail_grid.removeWidget(w)
            w.hide()
            w.deleteLater()
        self.thumbnail_widgets.clear()

        for w in self.remover_widgets:
            self.remover_grid.removeWidget(w)
            w.hide()
            w.deleteLater()
        self.remover_widgets.clear()

        # Clear chips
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
        self.editor_canvas_lbl.setText("Open a PDF file to view and edit pages.")

        self._update_export_summary()

    def _refresh_chips(self) -> None:
        """Render loaded document badges."""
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
    # THUMBNAIL GRID, REORDERING & REMOVAL
    # =========================================================================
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

    def _push_undo_state(self) -> None:
        """Save a shallow-copied snapshot of pages_data onto the undo stack."""
        snapshot = [dict(p) for p in self.pages_data]
        self._undo_stack.append(snapshot)
        if len(self._undo_stack) > 30:
            self._undo_stack.pop(0)
        self._update_undo_buttons()

    def _update_undo_buttons(self) -> None:
        count = len(self._undo_stack)
        enabled = count > 0
        label = f"↩️ Undo ({count})" if count > 0 else "↩️ Undo"
        if hasattr(self, "btn_undo_studio"):
            self.btn_undo_studio.setEnabled(enabled)
            self.btn_undo_studio.setText(label)
        if hasattr(self, "btn_undo_remover"):
            self.btn_undo_remover.setEnabled(enabled)
            self.btn_undo_remover.setText(label)

    def undo_last_action(self) -> None:
        """Restore the previous page list snapshot from the undo stack."""
        if not self._undo_stack:
            return
        self.pages_data = self._undo_stack.pop()
        self._update_undo_buttons()
        self._refresh_thumbnail_grid()
        self._refresh_remover_grid()
        self._update_export_summary()
        self._refresh_editor_canvas()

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
        self._refresh_thumbnail_grid()
        self._refresh_remover_grid()
        self._update_export_summary()
        self._refresh_editor_canvas()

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
        self.progress_card.start_task("Exporting cleaned PDF...")
        worker = TaskWorker(PDFEngine.assemble_pdf, pages_spec=list(self.pages_data), output_path=out_path)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(
            lambda res: self._on_operation_done("Cleaned PDF Saved", f"Saved {len(self.pages_data)} page(s) to:\n{out_path}", out_path)
        )
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Export Failed", err))
        self.thread_pool.start(worker)

    def _remove_selected_pages(self) -> None:
        """Remove all checked pages from the assembled document."""
        selected_indices = {i for i, w in enumerate(self.thumbnail_widgets) if w.is_selected()}
        if not selected_indices:
            QMessageBox.information(self, "No Pages Selected", "Please select at least one page using the checkboxes to remove.")
            return

        self._push_undo_state()
        self.pages_data = [p for i, p in enumerate(self.pages_data) if i not in selected_indices]
        self._refresh_thumbnail_grid()
        self._refresh_remover_grid()
        self._update_export_summary()
        self._refresh_editor_canvas()

    def _rotate_selected_pages(self) -> None:
        """Rotate all checked pages 90 degrees clockwise in a single undoable batch."""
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
        """Remove single page from workspace (undoable)."""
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

    def _update_export_summary(self) -> None:
        """Update live counts on right-hand Ready panel."""
        total = len(self.pages_data)
        selected_count = sum(1 for w in self.thumbnail_widgets if w.is_selected())

        self.lbl_workspace_stat.setText(f"{total} page(s) in workspace")
        self.lbl_sum_pages.setText(f"Pages to Export: {selected_count if self.rad_export_selected.isChecked() else total}")
        self.lbl_sum_docs.setText(f"Merged Documents: {len(self.loaded_documents)}")

        self.rad_export_all.setText(f"Export All Remaining Pages ({total})")
        self.rad_export_selected.setText(f"Export Selected Pages Only ({selected_count})")

    # =========================================================================
    # LARGE PAGE INSPECTION
    # =========================================================================
    def _open_large_preview(self, initial_index: int = 0) -> None:
        """Open high-visibility page inspection dialog with zoom, rotate, select-all, and removal."""
        if not self.pages_data:
            QMessageBox.information(self, "No Document", "Please add at least one PDF document first.")
            return

        selected_indices = {i for i, w in enumerate(self.thumbnail_widgets) if w.is_selected()}
        primary_file = self.pages_data[0]["source_file"]

        dialog = PagePreviewDialog(
            file_path=primary_file,
            pages_data=self.pages_data,
            initial_index=initial_index,
            selected_indices=selected_indices,
            parent=self
        )

        def on_selection_changed(idx: int, is_sel: bool):
            if 0 <= idx < len(self.thumbnail_widgets):
                self.thumbnail_widgets[idx].set_selected(is_sel)
            self._update_export_summary()

        def on_select_all():
            self._select_all_pages()

        def on_deselect_all():
            self._deselect_all_pages()

        def on_rotate_page(idx: int):
            self._on_card_rotate(idx)

        def on_delete_page(idx: int):
            self._on_card_delete(idx)

        def on_extract(selected_list: list):
            dialog.accept()
            self._deselect_all_pages()
            for idx in selected_list:
                if 0 <= idx < len(self.thumbnail_widgets):
                    self.thumbnail_widgets[idx].set_selected(True)
            self.rad_export_selected.setChecked(True)
            self._execute_assemble_ready_pdf()

        dialog.selection_changed.connect(on_selection_changed)
        dialog.select_all_requested.connect(on_select_all)
        dialog.deselect_all_requested.connect(on_deselect_all)
        dialog.rotate_page_requested.connect(on_rotate_page)
        dialog.delete_page_requested.connect(on_delete_page)
        dialog.extract_requested.connect(on_extract)

        dialog.exec()

    # =========================================================================
    # ONE-CLICK READY & EXPORT ENGINE EXECUTION
    # =========================================================================
    def _execute_assemble_ready_pdf(self) -> None:
        """Assemble all remaining or selected pages with compression, security, and watermarking."""
        if not self.pages_data:
            QMessageBox.warning(self, "No Pages", "Workspace is empty. Please add PDF files first.")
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

        # Profile string mapping: Balanced -> medium, Smallest -> high, Best -> low
        prof_map = {0: "medium", 1: "high", 2: "low"}
        comp_profile = prof_map.get(self.combo_compress_profile.currentIndex(), "medium")
        user_pwd = self.txt_protect_pwd.text().strip() if self.chk_protect.isChecked() else None
        wm_text = self.txt_watermark.text().strip() if self.chk_watermark.isChecked() else None

        if self.chk_sign.isChecked():
            if self.chk_protect.isChecked():
                QMessageBox.warning(
                    self, "Choose One Security Option",
                    "You can't add a password lock and a digital signature at the same time.\n"
                    "Please uncheck either Password Lock or Sign & Verify."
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
                        "Please select a valid .p12/.pfx file or uncheck 'Use custom certificate'."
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

    def _resolve_split_source(self, out_dir: str) -> Optional[str]:
        """Use either the standalone Split PDF file picker or the current workspace pages."""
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
        """Split selected PDF or workspace by page ranges."""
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

    # =========================================================================
    # IN-PLACE CONTENT EDITOR METHODS
    # =========================================================================
    def _choose_stamp_image(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Select Image or Signature Stamp", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if p:
            self.lbl_stamp_path.setText(Path(p).name)
            self.lbl_stamp_path.setToolTip(p)

    def _on_canvas_clicked(self, event) -> None:
        pos = event.pos()
        zoom = max(self.editor_zoom, 0.1)
        pdf_x = int(pos.x() / zoom)
        pdf_y = int(pos.y() / zoom)
        self.spin_ed_x.setValue(pdf_x)
        self.spin_ed_y.setValue(pdf_y)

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
                rotation=page_meta.get("rotation", 0)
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
            replacement_text=replace_text
        )
        worker.signals.finished.connect(lambda res: self._on_operation_done(
            "Redaction Complete",
            f"Successfully redacted/replaced {res['occurrences_redacted']} occurrences and saved to {res['output_file']}",
            res['output_file']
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

        x = self.spin_ed_x.value()
        y = self.spin_ed_y.value()
        fsize = self.spin_ed_fsize.value()

        out_path, _ = QFileDialog.getSaveFileName(self, "Save PDF with Inserted Text", "edited_document.pdf", "PDF Files (*.pdf)")
        if not out_path:
            return

        item = {
            "type": "text",
            "rect": (x, y, x + 350, y + 80),
            "text": text,
            "fontsize": fsize,
            "color": (0, 0, 0)
        }

        page_meta = self.pages_data[self.editor_current_page]
        self.progress_card.start_task("Inserting Text on Page...")
        worker = TaskWorker(
            PDFEngine.insert_content_on_page,
            file_path=page_meta["source_file"],
            output_path=out_path,
            page_index=page_meta["orig_index"],
            items=[item]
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

        x = self.spin_ed_x.value()
        y = self.spin_ed_y.value()
        w = self.spin_stamp_w.value()
        h = self.spin_stamp_h.value()

        out_path, _ = QFileDialog.getSaveFileName(self, "Save PDF with Stamp", "stamped_document.pdf", "PDF Files (*.pdf)")
        if not out_path:
            return

        item = {
            "type": "image",
            "rect": (x, y, x + w, y + h),
            "image_path": img_p
        }

        page_meta = self.pages_data[self.editor_current_page]
        self.progress_card.start_task("Placing Image on Page...")
        worker = TaskWorker(
            PDFEngine.insert_content_on_page,
            file_path=page_meta["source_file"],
            output_path=out_path,
            page_index=page_meta["orig_index"],
            items=[item]
        )
        worker.signals.finished.connect(lambda res: self._on_operation_done("Image Placed", f"Saved stamped PDF to {res}", res))
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Placement Failed", err))
        self.thread_pool.start(worker)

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
            btn_ok = box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
            box.exec()
            if box.clickedButton() == btn_open_folder:
                import subprocess
                subprocess.Popen(["explorer", "/select,", str(Path(file_path).resolve())])
        else:
            box.exec()

    def _on_worker_error(self, title: str, error_msg: str) -> None:
        self.progress_card.fail_task(error_msg)
        QMessageBox.critical(self, title, f"An error occurred during processing:\n\n{error_msg}")

    # =========================================================================
    # TAB 4: DIGITAL SIGNING & VERIFICATION SUITE
    # =========================================================================
    def _build_signing_tab(self) -> None:
        """Simple scroll-safe 2-panel layout: Sign (top) + Verify (bottom)."""
        outer = QVBoxLayout(self.tab_sign)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(18)

        # ── SECTION 1: SIGN ──────────────────────────────────────────────────
        sign_card = QFrame()
        sign_card.setObjectName("paneSign")
        sign_layout = QVBoxLayout(sign_card)
        sign_layout.setContentsMargins(22, 18, 22, 18)
        sign_layout.setSpacing(12)

        lbl_sign_title = QLabel("✍️  Sign & Export a Verified PDF")
        lbl_sign_title.setStyleSheet("font-size: 16px; font-weight: 700;")
        sign_layout.addWidget(lbl_sign_title)

        lbl_sign_hint = QLabel("Drop any PDF below and save a signed, verified copy right away — no setup or certificate needed.")
        lbl_sign_hint.setStyleSheet("color: #6e6e73; font-size: 12px;")
        lbl_sign_hint.setWordWrap(True)
        sign_layout.addWidget(lbl_sign_hint)

        self.sign_drop_zone = DropZone(
            title="Drop PDF here to Sign & Export Verified PDF",
            subtitle="Signs automatically as soon as you drop a PDF — or browse below",
            file_filter="PDF Documents (*.pdf)",
            multi_select=False,
        )
        self.sign_drop_zone.files_dropped.connect(self._on_sign_file_dropped)
        sign_layout.addWidget(self.sign_drop_zone)

        row_sign_file = QHBoxLayout()
        self.txt_tab_sign_in = QLineEdit()
        self.txt_tab_sign_in.setPlaceholderText("Choose a PDF to sign...")
        if self._get_first_doc_path():
            self.txt_tab_sign_in.setText(self._get_first_doc_path())
        row_sign_file.addWidget(self.txt_tab_sign_in, stretch=1)
        btn_sign_browse = QPushButton("Browse…")
        btn_sign_browse.clicked.connect(self._browse_tab_sign_in)
        row_sign_file.addWidget(btn_sign_browse)
        sign_layout.addLayout(row_sign_file)

        self.chk_tab_sign_vis = QCheckBox("Show a visible 'Digitally Signed & Verified' badge on the first page")
        self.chk_tab_sign_vis.setChecked(True)
        sign_layout.addWidget(self.chk_tab_sign_vis)

        self.chk_use_custom_cert = QCheckBox("Use my own certificate file (.p12 / .pfx) — optional")
        self.chk_use_custom_cert.setChecked(False)
        sign_layout.addWidget(self.chk_use_custom_cert)

        self.sign_advanced_box = QWidget()
        adv_lay = QVBoxLayout(self.sign_advanced_box)
        adv_lay.setContentsMargins(0, 4, 0, 0)
        adv_lay.setSpacing(8)

        row_cert = QHBoxLayout()
        row_cert.addWidget(QLabel("Certificate:"))
        self.txt_tab_sign_cert = QLineEdit()
        self.txt_tab_sign_cert.setPlaceholderText("Path to .p12 / .pfx file…")
        row_cert.addWidget(self.txt_tab_sign_cert, stretch=1)
        btn_cert = QPushButton("Browse…")
        btn_cert.clicked.connect(self._browse_tab_sign_cert)
        row_cert.addWidget(btn_cert)
        adv_lay.addLayout(row_cert)

        row_pwd = QHBoxLayout()
        row_pwd.addWidget(QLabel("Password:"))
        self.txt_tab_sign_pwd = QLineEdit()
        self.txt_tab_sign_pwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_tab_sign_pwd.setPlaceholderText("Certificate password")
        row_pwd.addWidget(self.txt_tab_sign_pwd, stretch=1)
        adv_lay.addLayout(row_pwd)

        self.txt_tab_sign_reason = QLineEdit("Verified & Approved")
        self.txt_tab_sign_reason.hide()
        self.txt_tab_sign_loc = QLineEdit()
        self.txt_tab_sign_loc.hide()

        self.sign_advanced_box.hide()
        self.chk_use_custom_cert.toggled.connect(self.sign_advanced_box.setVisible)
        sign_layout.addWidget(self.sign_advanced_box)

        btn_sign = QPushButton("✍️  Sign & Save as Verified PDF")
        btn_sign.setProperty("class", "successButton")
        btn_sign.setMinimumHeight(44)
        btn_sign.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_sign.setStyleSheet("font-size: 14px; font-weight: 700;")
        btn_sign.clicked.connect(self._execute_tab_sign)
        sign_layout.addWidget(btn_sign)

        layout.addWidget(sign_card)

        # ── SECTION 2: VERIFY ────────────────────────────────────────────────
        verify_card = QFrame()
        verify_card.setObjectName("paneVerify")
        verify_layout = QVBoxLayout(verify_card)
        verify_layout.setContentsMargins(22, 18, 22, 18)
        verify_layout.setSpacing(12)

        v_title_row = QHBoxLayout()
        lbl_verify_title = QLabel("🔍  Check if a PDF is Signed & Untouched")
        lbl_verify_title.setStyleSheet("font-size: 16px; font-weight: 700;")
        v_title_row.addWidget(lbl_verify_title, stretch=1)

        self.lbl_tab_net_status = QLabel("● Checking…")
        self.lbl_tab_net_status.setStyleSheet("color: #6e6e73; font-size: 11px; font-weight: 600;")
        v_title_row.addWidget(self.lbl_tab_net_status)
        self._update_tab_network_status()
        verify_layout.addLayout(v_title_row)

        row_v = QHBoxLayout()
        self.txt_tab_verify_file = QLineEdit()
        self.txt_tab_verify_file.setPlaceholderText("Choose a PDF to check…")
        row_v.addWidget(self.txt_tab_verify_file, stretch=1)
        btn_browse_v = QPushButton("Browse…")
        btn_browse_v.clicked.connect(self._browse_tab_verify_file)
        row_v.addWidget(btn_browse_v)
        btn_verify = QPushButton("🔍  Check Now")
        btn_verify.setProperty("class", "primaryButton")
        btn_verify.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_verify.clicked.connect(self._execute_tab_verify)
        row_v.addWidget(btn_verify)
        verify_layout.addLayout(row_v)

        self.lbl_tab_verify_banner = QLabel("No PDF checked yet.")
        self.lbl_tab_verify_banner.setWordWrap(True)
        self.lbl_tab_verify_banner.setStyleSheet(
            "background-color: rgba(128, 128, 128, 0.10); border: 1px solid rgba(128, 128, 128, 0.28); "
            "border-radius: 8px; padding: 10px; font-weight: 600;"
        )
        verify_layout.addWidget(self.lbl_tab_verify_banner)

        self.table_tab_signatures = QTableWidget(0, 3)
        self.table_tab_signatures.setHorizontalHeaderLabels(["Field", "Signed By", "Status"])
        self.table_tab_signatures.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table_tab_signatures.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_tab_signatures.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table_tab_signatures.verticalHeader().setVisible(False)
        self.table_tab_signatures.setMinimumHeight(110)
        self.table_tab_signatures.setMaximumHeight(160)
        verify_layout.addWidget(self.table_tab_signatures)

        layout.addWidget(verify_card)
        layout.addStretch()
        scroll.setWidget(inner)


    # --- Digital Signature Event Handlers ---
    def _open_digital_signature_suite(self) -> None:
        first_doc = self._get_first_doc_path()
        dialog = DigitalSignatureDialog(
            parent=self,
            initial_pdf_path=first_doc,
            database=self.db,
            thread_pool=self.thread_pool,
        )
        dialog.signature_applied.connect(self._on_signature_applied_from_dialog)
        dialog.exec()

    def _open_create_cert_dialog(self) -> None:
        dialog = DigitalSignatureDialog(
            parent=self,
            database=self.db,
            thread_pool=self.thread_pool,
        )
        dialog.tabs.setCurrentIndex(2)  # Certificate generator tab
        dialog.exec()

    def _browse_signing_cert(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Signing Certificate", "", "PKCS#12 Bundles (*.p12 *.pfx);;All Files (*.*)"
        )
        if path:
            self.txt_sign_cert.setText(path)
            self.db.set_setting("last_signing_cert", path)

    def _browse_tab_verify_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select PDF to Inspect", "", "PDF Documents (*.pdf)"
        )
        if path:
            self.txt_tab_verify_file.setText(path)
            self.show_input_preview(path)
            self._execute_tab_verify()

    def _browse_tab_sign_in(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select PDF to Sign", "", "PDF Documents (*.pdf)"
        )
        if path:
            self.txt_tab_sign_in.setText(path)
            self.show_input_preview(path)

    def _browse_tab_sign_cert(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Certificate", "", "PKCS#12 Bundles (*.p12 *.pfx);;All Files (*.*)"
        )
        if path:
            self.txt_tab_sign_cert.setText(path)
            self.db.set_setting("last_signing_cert", path)

    def _update_tab_network_status(self) -> None:
        net = PDFEngine.check_online_cert_status(timeout=0.5)
        if net["online"]:
            self.lbl_tab_net_status.setText(f"🟢 {net['status_text']}")
            self.lbl_tab_net_status.setStyleSheet("color: #34d399; font-size: 11px; font-weight: 600;")
        else:
            self.lbl_tab_net_status.setText(f"🟡 {net['status_text']}")
            self.lbl_tab_net_status.setStyleSheet("color: #fbbf24; font-size: 11px; font-weight: 600;")

    def _execute_tab_verify(self) -> None:
        file_path = self.txt_tab_verify_file.text().strip()
        if not file_path or not Path(file_path).is_file():
            QMessageBox.warning(self, "Invalid File", "Please select a valid PDF file.")
            return

        self._update_tab_network_status()

        password: Optional[str] = None
        if PDFEngine.is_pdf_encrypted(file_path):
            pwd, ok = QInputDialog.getText(
                self,
                "Encrypted PDF",
                "This PDF is password-protected.\nEnter the PDF password to verify signatures:",
                QLineEdit.EchoMode.Password,
            )
            if not ok:
                return
            password = pwd

        try:
            results = PDFEngine.verify_signatures(file_path, password=password)
            self.table_tab_signatures.setRowCount(0)

            if not results:
                self.lbl_tab_verify_banner.setText("⚪ No digital signatures found in this PDF.")
                self.lbl_tab_verify_banner.setStyleSheet(
                    "background-color: rgba(128, 128, 128, 0.12); border: 1px solid rgba(128, 128, 128, 0.35); "
                    "border-radius: 8px; padding: 10px; font-weight: 600;"
                )
                return

            has_tampered = any(r.get("tampered") or not r.get("intact") for r in results)
            all_valid = all(r.get("is_valid") for r in results)

            if has_tampered:
                self.lbl_tab_verify_banner.setText("🚨 WARNING: This PDF was changed after signing!")
                self.lbl_tab_verify_banner.setStyleSheet(
                    "background-color: rgba(239, 68, 68, 0.14); border: 1px solid #ef4444; "
                    "border-radius: 8px; padding: 10px; color: #ef4444; font-weight: 700;"
                )
            elif all_valid:
                self.lbl_tab_verify_banner.setText(f"✅ VERIFIED & UNCHANGED ({len(results)} signature{'s' if len(results) > 1 else ''}).")
                self.lbl_tab_verify_banner.setStyleSheet(
                    "background-color: rgba(16, 185, 129, 0.14); border: 1px solid #10b981; "
                    "border-radius: 8px; padding: 10px; color: #059669; font-weight: 700;"
                )
            else:
                self.lbl_tab_verify_banner.setText("⚠️ Signature present (local/self-signed certificate).")
                self.lbl_tab_verify_banner.setStyleSheet(
                    "background-color: rgba(245, 158, 11, 0.14); border: 1px solid #f59e0b; "
                    "border-radius: 8px; padding: 10px; color: #d97706; font-weight: 600;"
                )

            for row, r in enumerate(results):
                self.table_tab_signatures.insertRow(row)
                self.table_tab_signatures.setItem(row, 0, QTableWidgetItem(r.get("field_name") or "Sig"))
                self.table_tab_signatures.setItem(row, 1, QTableWidgetItem(r.get("signer_name") or "Unknown"))
                intact = r.get("intact") and not r.get("tampered")
                st_item = QTableWidgetItem("✅ Intact" if intact else "❌ Modified")
                st_item.setForeground(Qt.GlobalColor.green if intact else Qt.GlobalColor.red)
                self.table_tab_signatures.setItem(row, 2, st_item)

        except Exception as exc:
            QMessageBox.critical(self, "Verification Failed", f"Could not verify signatures:\n{exc}")

    def _on_sign_file_dropped(self, files: List[str]) -> None:
        if files and Path(files[0]).is_file():
            self.txt_tab_sign_in.setText(files[0])
            self.show_input_preview(files[0])
            self._execute_tab_sign()

    def _execute_tab_sign(self) -> None:
        in_pdf = self.txt_tab_sign_in.text().strip()
        if not in_pdf or not Path(in_pdf).is_file():
            QMessageBox.warning(self, "Missing Document", "Please select or drop a valid PDF to sign.")
            return

        if self.chk_use_custom_cert.isChecked():
            cert_p = self.txt_tab_sign_cert.text().strip()
            pwd = self.txt_tab_sign_pwd.text()
            if not cert_p or not Path(cert_p).is_file():
                QMessageBox.warning(self, "Missing Certificate", "Please select a valid .p12/.pfx certificate.")
                return
            reason = self.txt_tab_sign_reason.text().strip() or "Verified & Approved"
            location = self.txt_tab_sign_loc.text().strip()
        else:
            cert_p, pwd = PDFEngine.ensure_default_signing_cert()
            reason = "Verified & Approved"
            location = ""

        visible = self.chk_tab_sign_vis.isChecked()

        out_path, _ = QFileDialog.getSaveFileName(
            self, "Save Verified PDF", str(Path(in_pdf).parent / f"{Path(in_pdf).stem}_verified.pdf"), "PDF Documents (*.pdf)"
        )
        if not out_path:
            return

        self.progress_card.start_task("Digitally signing document...")

        def _do_sign(progress_callback=None):
            return PDFEngine.sign_pdf(
                file_path=in_pdf,
                output_path=out_path,
                certificate_path=cert_p,
                password=pwd,
                reason=reason,
                location=location,
                visible=visible,
                progress_callback=progress_callback,
            )

        worker = TaskWorker(_do_sign)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(lambda res: self._on_tab_sign_success(res))
        worker.signals.error.connect(lambda err, tb: self._on_worker_error("Digital Signing Failed", err))
        self.thread_pool.start(worker)

    def _on_tab_sign_success(self, res: Dict[str, Any]) -> None:
        out_file = res["output_file"]
        signer = res.get("signer_name") or "Signer"
        self.db.add_recent_file(out_file, file_type="pdf")
        self.db.log_operation(
            module="Digital Signature",
            action="Direct Sign PDF",
            input_summary=f"Signed as {signer}",
            output_file=out_file,
            status="success",
        )
        self._on_operation_done(
            "Document Signed",
            f"Successfully applied cryptographic digital signature!\n\nSigner: {signer}\nOutput: {out_file}",
            out_file
        )
        self.txt_tab_verify_file.setText(out_file)
        self._execute_tab_verify()

    def _on_signature_applied_from_dialog(self, out_path: str) -> None:
        self.db.add_recent_file(out_path, file_type="pdf")
        self.txt_tab_verify_file.setText(out_path)
        self.show_output_preview(out_path)
        self._execute_tab_verify()
