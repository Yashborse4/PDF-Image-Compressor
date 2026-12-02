"""Simple, consumer-first Home Dashboard for DocuTools with smart file routing & category filters."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import SUPPORTED_VIDEO_EXTENSIONS
from app.core.file_manager import FileManager
from app.database.history import HistoryManager
from app.ui.widgets import FileDropArea, FluentCard, StatCard


class DashboardView(QWidget):
    """Simple, guided Home Dashboard: Drop any file OR pick a category."""

    navigate_to = Signal(str)          # Target page ID (or page:tab)
    open_file_requested = Signal(str)  # Single file path to open in default editor
    route_files_requested = Signal(list, str)  # (file_paths, target_page_id)

    _TOOLS = [
        # (category_tags, title, desc, icon, target_page)
        (
            {"popular", "pdf"},
            "Merge & Reorder PDFs",
            "Combine multiple PDFs into one file, rearrange pages, or rotate them.",
            "fa5s.file-pdf",
            "pdf_tools:organize",
        ),
        (
            {"popular", "pdf"},
            "Delete PDF Pages",
            "See every page clearly and remove pages you don't need (with Undo).",
            "fa5s.trash-alt",
            "pdf_tools:remove",
        ),
        (
            {"popular", "pdf"},
            "Shrink PDF Size",
            "Make large PDF files smaller for email or online uploads.",
            "fa5s.compress-arrows-alt",
            "pdf_tools:compress",
        ),
        (
            {"popular", "pdf"},
            "Sign & Verify PDF",
            "Drop a PDF to export a verified signed copy, or check any PDF.",
            "fa5s.file-signature",
            "pdf_tools:sign",
        ),
        (
            {"popular", "image"},
            "Shrink or Resize Photos",
            "Shrink photos to an exact file size (50 KB, 100 KB) or resize cleanly.",
            "fa5s.image",
            "image_tools",
        ),
        (
            {"popular", "image", "word", "pdf", "video"},
            "Convert Files",
            "Convert PDFs, Word docs, photos, or videos (WebM, MP4, MKV, GIF, MP3).",
            "fa5s.exchange-alt",
            "converter",
        ),
        (
            {"popular", "video"},
            "Video & WebM Converter",
            "Convert WebM, MP4, MKV, AVI, MOV videos — or turn clips into GIF or MP3.",
            "fa5s.film",
            "converter:video",
        ),
        (
            {"pdf"},
            "Split PDF",
            "Pull out specific pages or split a big PDF into smaller files.",
            "fa5s.cut",
            "pdf_tools:split",
        ),
        (
            {"pdf"},
            "Lock or Unlock PDF",
            "Protect a PDF with a password, or remove a password you know.",
            "fa5s.lock",
            "pdf_tools:protect",
        ),
        (
            {"pdf"},
            "Edit Text & Highlight",
            "Click existing text inside a PDF page to edit it, highlight, or sign.",
            "fa5s.edit",
            "pdf_editor",
        ),
        (
            {"pdf"},
            "Hide Text / Add Stamp",
            "Black out sensitive words or place an image stamp on any page.",
            "fa5s.stamp",
            "pdf_tools:editor",
        ),
        (
            {"word"},
            "Write or Edit Word Doc",
            "Open, format, and save Word (.docx) files or export to PDF.",
            "fa5s.file-word",
            "doc_editor",
        ),
        (
            {"word"},
            "Word (DOCX) to PDF",
            "Convert one or more Word documents directly to PDF.",
            "fa5s.file-export",
            "converter:docx2pdf",
        ),
        (
            {"image"},
            "Photos to PDF",
            "Combine JPG, PNG, or WebP photos into a clean PDF document.",
            "fa5s.images",
            "converter:img2pdf",
        ),
        (
            {"image", "pdf"},
            "PDF Pages to Images",
            "Save each page of a PDF as a crisp JPG or PNG picture.",
            "fa5s.photo-video",
            "converter:pdf2img",
        ),
        (
            {"image", "pdf", "word"},
            "Process Many Files at Once",
            "Shrink or convert a whole folder of PDFs, images, or docs together.",
            "fa5s.layer-group",
            "batch",
        ),
    ]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.history_mgr = HistoryManager()
        self._pending_pdf_paths: list[str] = []
        self._tool_cards: list[tuple[set[str], FluentCard]] = []

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        self.layout = QVBoxLayout(content)
        self.layout.setContentsMargins(28, 22, 28, 24)
        self.layout.setSpacing(18)

        self._build_header()
        self._build_drop_zone()
        self._build_quick_route_bar()
        self._build_tools_grid()
        self._build_recent_and_stats()

        self.layout.addStretch()
        scroll.setWidget(content)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.addWidget(scroll)

    def _build_header(self) -> None:
        header_layout = QVBoxLayout()
        header_layout.setSpacing(5)

        title = QLabel("What would you like to do?")
        title.setFont(QFont("Segoe UI Variable Display", 23, QFont.Weight.Bold))
        header_layout.addWidget(title)

        subtitle = QLabel(
            "Drop any file below, or choose a task — 100% private and works completely offline."
        )
        subtitle.setStyleSheet("color: #6e6e73; font-size: 13.5px;")
        subtitle.setWordWrap(True)
        header_layout.addWidget(subtitle)

        self.layout.addLayout(header_layout)

    def _build_drop_zone(self) -> None:
        self.drop_area = FileDropArea(
            prompt_text="Drop your PDF, Photo, Word, or Video file here (or click to browse)",
        )
        self.drop_area.files_dropped.connect(self._handle_files_dropped)
        self.layout.addWidget(self.drop_area)

    def _build_quick_route_bar(self) -> None:
        """Appears automatically when a PDF is dropped on Home so user never has to guess."""
        self.quick_route_bar = QFrame()
        self.quick_route_bar.setObjectName("quickRouteBar")
        lay = QVBoxLayout(self.quick_route_bar)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(10)

        top = QHBoxLayout()
        self.lbl_dropped_info = QLabel("File ready")
        self.lbl_dropped_info.setStyleSheet("font-weight: 700; font-size: 13.5px;")
        top.addWidget(self.lbl_dropped_info, stretch=1)

        btn_dismiss = QPushButton("✕ Cancel")
        btn_dismiss.setProperty("variant", "flat")
        btn_dismiss.clicked.connect(self.quick_route_bar.hide)
        top.addWidget(btn_dismiss)
        lay.addLayout(top)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        actions = [
            ("📑 Merge / Reorder", "pdf_tools:organize"),
            ("🗑️ Remove Pages", "pdf_tools:remove"),
            ("📉 Shrink PDF", "pdf_tools:compress"),
            ("✂️ Split Pages", "pdf_tools:split"),
            ("🔏 Sign & Verify", "pdf_tools:sign"),
            ("🔒 Lock / Unlock", "pdf_tools:protect"),
            ("✏️ Edit Text", "pdf_editor"),
        ]
        for label, target in actions:
            b = QPushButton(label)
            b.setProperty("infoSoft", "true")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=target: self._route_pending_pdfs(t))
            btn_row.addWidget(b)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        self.quick_route_bar.hide()
        self.layout.addWidget(self.quick_route_bar)

    def _build_tools_grid(self) -> None:
        bar = QHBoxLayout()
        bar.setSpacing(8)

        sec_label = QLabel("Choose a Task")
        sec_label.setFont(QFont("Segoe UI Variable Display", 15, QFont.Weight.DemiBold))
        bar.addWidget(sec_label)

        bar.addStretch()

        self.cat_group = QButtonGroup(self)
        self.cat_group.setExclusive(True)
        categories = [
            ("popular", "⭐ Most Used"),
            ("pdf", "📄 PDF Tools"),
            ("image", "🖼️ Photos & Images"),
            ("word", "📝 Word Docs"),
            ("video", "🎬 Video & WebM"),
            ("all", "All Tools"),
        ]
        for key, label in categories:
            pill = QPushButton(label)
            pill.setCheckable(True)
            pill.setProperty("filterPill", "true")
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.clicked.connect(lambda _=False, k=key: self._apply_category_filter(k))
            self.cat_group.addButton(pill)
            bar.addWidget(pill)
            if key == "popular":
                pill.setChecked(True)

        self.layout.addLayout(bar)

        self.tools_grid = QGridLayout()
        self.tools_grid.setSpacing(14)

        for tags, title, desc, icon, page_id in self._TOOLS:
            card = FluentCard(title=title, description=desc, icon_name=icon)
            card.clicked.connect(lambda p=page_id: self.navigate_to.emit(p))
            self._tool_cards.append((tags, card))

        self.layout.addLayout(self.tools_grid)
        self._apply_category_filter("popular")

    def _apply_category_filter(self, category: str) -> None:
        while self.tools_grid.count():
            self.tools_grid.takeAt(0)

        visible_cards = []
        for tags, card in self._tool_cards:
            show = category == "all" or category in tags
            card.setVisible(show)
            if show:
                visible_cards.append(card)

        for idx, card in enumerate(visible_cards):
            self.tools_grid.addWidget(card, idx // 3, idx % 3)

    def _build_recent_and_stats(self) -> None:
        # Recent Files header + compact lifetime pills
        header_layout = QHBoxLayout()
        sec_label = QLabel("Recent Files")
        sec_label.setFont(QFont("Segoe UI Variable Display", 15, QFont.Weight.DemiBold))
        header_layout.addWidget(sec_label)
        header_layout.addStretch()

        clear_btn = QPushButton("Clear Recent")
        clear_btn.setProperty("variant", "flat")
        clear_btn.clicked.connect(self._clear_recent_files)
        header_layout.addWidget(clear_btn)
        self.layout.addLayout(header_layout)

        self.recent_table = QTableWidget(0, 4)
        self.recent_table.setHorizontalHeaderLabels(["Name", "Type", "Size", "Action"])
        self.recent_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.recent_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.recent_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.recent_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.recent_table.verticalHeader().setVisible(False)
        self.recent_table.verticalHeader().setDefaultSectionSize(38)
        self.recent_table.setMinimumHeight(140)
        self.recent_table.setMaximumHeight(220)
        self.recent_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.recent_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.layout.addWidget(self.recent_table)

        # Calm Summary Stats row tucked unobtrusively below workspace tasks
        stats_layout = QHBoxLayout()
        stats_layout.setSpacing(14)

        stats_data = self.history_mgr.get_statistics()
        total_tasks = str(stats_data.get("total_tasks", 0))
        saved_bytes = FileManager.format_file_size(stats_data.get("total_bytes_saved", 0))

        self.stat_processed = StatCard(
            label="Completed Tasks",
            value=total_tasks,
            subtext="All done on this PC",
            icon_name="fa5s.tasks",
        )
        self.stat_saved = StatCard(
            label="Space Saved",
            value=saved_bytes,
            subtext="From shrinking files",
            icon_name="fa5s.hdd",
        )
        self.stat_privacy = StatCard(
            label="Privacy",
            value="100% Offline",
            subtext="Files never leave your PC",
            icon_name="fa5s.shield-alt",
        )

        stats_layout.addWidget(self.stat_processed)
        stats_layout.addWidget(self.stat_saved)
        stats_layout.addWidget(self.stat_privacy)
        self.layout.addLayout(stats_layout)

        self.refresh_recent_files()

    def refresh_stats(self) -> None:
        """Fetch updated statistics and refresh summary cards."""
        stats_data = self.history_mgr.get_statistics()
        total_tasks = str(stats_data.get("total_tasks", 0))
        saved_bytes = FileManager.format_file_size(stats_data.get("total_bytes_saved", 0))
        if hasattr(self, "stat_processed"):
            self.stat_processed.update_value(total_tasks)
        if hasattr(self, "stat_saved"):
            self.stat_saved.update_value(saved_bytes)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh_stats()
        self.refresh_recent_files()

    def refresh_recent_files(self) -> None:
        """Reload recent files from the SQLite database."""
        files = self.history_mgr.get_recent_files(limit=6)
        self.recent_table.setRowCount(len(files))

        for row_idx, f in enumerate(files):
            name_item = QTableWidgetItem(f.file_name)
            name_item.setToolTip(f.file_path)
            self.recent_table.setItem(row_idx, 0, name_item)
            self.recent_table.setItem(row_idx, 1, QTableWidgetItem(f.file_type.upper()))
            self.recent_table.setItem(row_idx, 2, QTableWidgetItem(FileManager.format_file_size(f.file_size)))

            action_btn = QPushButton("Open")
            action_btn.setProperty("variant", "flat")
            action_btn.clicked.connect(lambda _, path=f.file_path: self.open_file_requested.emit(path))
            self.recent_table.setCellWidget(row_idx, 3, action_btn)

    def _clear_recent_files(self) -> None:
        self.history_mgr.clear_recent_files()
        self.refresh_recent_files()

    def _handle_files_dropped(self, file_paths: list[str]) -> None:
        """Smartly route dropped files: show 1-click task chooser for single PDF, direct open otherwise."""
        if not file_paths:
            return

        valid_paths = [str(Path(p)) for p in file_paths if Path(p).is_file()]
        if not valid_paths:
            return

        for p in valid_paths:
            self.history_mgr.add_recent_file(Path(p))
        self.refresh_recent_files()

        pdfs = [p for p in valid_paths if Path(p).suffix.lower() == ".pdf"]
        docs = [p for p in valid_paths if Path(p).suffix.lower() in {".docx", ".doc"}]
        imgs = [p for p in valid_paths if Path(p).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}]
        vids = [p for p in valid_paths if Path(p).suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS]

        if pdfs and imgs:
            self.quick_route_bar.hide()
            self.route_files_requested.emit(pdfs + imgs, "pdf_tools:organize")
        elif len(pdfs) > 1:
            self.quick_route_bar.hide()
            self.route_files_requested.emit(pdfs, "pdf_tools:organize")
        elif len(pdfs) == 1:
            self._pending_pdf_paths = pdfs
            self.lbl_dropped_info.setText(f"📄 Ready: {Path(pdfs[0]).name} — Choose what to do:")
            self.quick_route_bar.show()
        elif vids:
            self.quick_route_bar.hide()
            self.route_files_requested.emit(vids, "converter:video")
        elif docs:
            self.quick_route_bar.hide()
            self.navigate_to.emit("doc_editor")
            self.open_file_requested.emit(docs[0])
        elif len(imgs) > 1:
            self.quick_route_bar.hide()
            self.route_files_requested.emit(imgs, "image_tools:batch")
        elif imgs:
            self.quick_route_bar.hide()
            self.navigate_to.emit("image_tools")
            self.open_file_requested.emit(imgs[0])
        else:
            QMessageBox.information(
                self,
                "Unsupported File",
                "That file type is not supported yet.\nPlease choose a PDF, Word (.docx), image, or video file.",
            )

    def _route_pending_pdfs(self, target_page: str) -> None:
        paths = list(self._pending_pdf_paths)
        self.quick_route_bar.hide()
        if paths:
            self.route_files_requested.emit(paths, target_page)
