"""Main application window for DocuTools combining navigation, header, and tool views with smooth transitions."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThreadPool
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from config import SUPPORTED_VIDEO_EXTENSIONS
from app.core.logging import get_logger
from app.core.settings import Settings
from app.database.history import HistoryManager
from app.ui.about_view import AboutView
from app.ui.dashboard import DashboardView
from app.ui.history_view import HistoryView
from app.ui.pdf_editor_view import AdvancedPdfEditorView
from app.ui.settings_view import SettingsView
from app.ui.sidebar import SidebarWidget
from app.ui.theme import apply_theme
from app.ui.transitions import SmoothStackedWidget

# Import processing views from docutools
from docutools.core.database import Database as DocuToolsDB
from docutools.ui.views.batch_processing_view import BatchProcessingView
from docutools.ui.views.conversion_view import ConversionView
from docutools.ui.views.document_studio_view import DocumentStudioView
from docutools.ui.views.image_studio_view import ImageStudioView
from docutools.ui.views.pdf_manager_view import PDFManagerView

logger = get_logger("main_window")


class DocuToolsMainWindow(QMainWindow):
    """The unified primary desktop window for DocuTools with Windows 11 Fluent UI and smooth transitions."""

    PAGE_TITLES = {
        "home": ("Home", "Pick a task or drop any file to get started"),
        "pdf_tools": ("PDF Tools", "Combine, remove pages, split, shrink, lock, or sign PDFs"),
        "pdf_editor": ("Edit PDF", "Click any text on a page to edit, highlight, or sign"),
        "doc_editor": ("Word Editor", "Write or edit Word documents and export as PDF"),
        "image_tools": ("Image Tools", "Resize, shrink to an exact KB size, or convert photos"),
        "converter": ("Convert Files", "Convert between PDF, Word, images, and videos (WebM, MP4, MKV)"),
        "batch": ("Bulk Process", "Shrink or convert many files at once"),
        "history": ("History", "Recent files and tasks completed on this PC"),
        "settings": ("Settings", "Theme, save folder, and default quality"),
        "about": ("About DocuTools", "App version, privacy guarantee, and licenses"),
    }

    def __init__(self) -> None:
        super().__init__()
        self.settings = Settings.get_instance()
        self.history_mgr = HistoryManager()
        self.legacy_db = DocuToolsDB()
        self.thread_pool = QThreadPool.globalInstance()

        self.setWindowTitle("DocuTools — Professional Document & Image Suite")
        from docutools.core.assets import get_app_icon_path

        icon_path = get_app_icon_path(ico=True)
        if Path(icon_path).exists():
            self.setWindowIcon(QIcon(icon_path))

        self.resize(
            self.settings.get("window_width", 1280),
            self.settings.get("window_height", 820),
        )
        self.setMinimumSize(960, 600)

        self._build_ui()
        self._setup_status_bar()
        self._sync_initial_settings()

    def _sync_initial_settings(self) -> None:
        """Apply persisted user settings to tool views immediately on startup."""
        for key in ("default_output_dir", "image_compression_quality", "pdf_compression_preset"):
            val = self.settings.get(key)
            if val is not None:
                self._on_setting_changed(key, val)
        self.status_label.setText("Ready — 100% offline & private")

    def _build_ui(self) -> None:
        central_widget = QWidget(self)
        central_widget.setObjectName("centralWorkArea")
        central_widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCentralWidget(central_widget)

        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Left Sidebar
        self.sidebar = SidebarWidget(theme_mode=self.settings.get("theme", "dark"), parent=self)
        self.sidebar.page_selected.connect(self._navigate_to_page)
        root_layout.addWidget(self.sidebar)

        # 2. Main Work Area (Header + Smooth Stacked Pages)
        work_area = QWidget()
        work_layout = QVBoxLayout(work_area)
        work_layout.setContentsMargins(0, 0, 0, 0)
        work_layout.setSpacing(0)

        # Header
        self._build_header(work_layout)

        # Smooth Stacked Pages
        self.stack = SmoothStackedWidget(self)
        self.pages: dict[str, QWidget] = {}

        # 0. Dashboard View
        self.dashboard_view = DashboardView(self)
        self.dashboard_view.navigate_to.connect(self._navigate_to_page)
        self.dashboard_view.open_file_requested.connect(self._handle_open_file)
        self.dashboard_view.route_files_requested.connect(self._handle_route_files)
        self._add_page("home", self.dashboard_view)

        # 1. PDF Tools (Manager)
        self.pdf_tools_view = PDFManagerView(self.legacy_db, self.thread_pool, self)
        self._add_page("pdf_tools", self.pdf_tools_view)

        # 2. PDF Editor (In-place editor & annotations)
        self.pdf_editor_view = AdvancedPdfEditorView(self)
        self._add_page("pdf_editor", self.pdf_editor_view)

        # 3. Document Editor (Word-style DOCX & rich text)
        self.doc_editor_view = DocumentStudioView(self.legacy_db, self.thread_pool, self)
        self.doc_editor_view.set_embedded_mode(True)
        self._add_page("doc_editor", self.doc_editor_view)

        # 4. Image Tools (Image Studio)
        self.image_tools_view = ImageStudioView(self.legacy_db, self.thread_pool, self)
        self.image_tools_view.set_embedded_mode(True)
        self._add_page("image_tools", self.image_tools_view)

        # 5. File Converter
        self.converter_view = ConversionView(self.legacy_db, self.thread_pool, self)
        self.converter_view.set_embedded_mode(True)
        self._add_page("converter", self.converter_view)

        # 6. Batch Processing Queue
        self.batch_view = BatchProcessingView(self.legacy_db, self.thread_pool, self)
        self.batch_view.set_embedded_mode(True)
        self._add_page("batch", self.batch_view)

        # 7. Processing History
        self.history_view = HistoryView(self)
        self._add_page("history", self.history_view)

        # 8. Settings
        self.settings_view = SettingsView(self)
        self.settings_view.theme_changed.connect(self._on_theme_changed)
        self.settings_view.settings_changed.connect(self._on_setting_changed)
        self._add_page("settings", self.settings_view)

        # 9. About
        self.about_view = AboutView(self)
        self._add_page("about", self.about_view)

        work_layout.addWidget(self.stack)
        root_layout.addWidget(work_area)

    def _build_header(self, parent_layout: QVBoxLayout) -> None:
        self.header = QFrame()
        self.header.setObjectName("headerContainer")
        self.header.setFixedHeight(58)

        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(28, 0, 24, 0)
        header_layout.setSpacing(16)

        # Breadcrumbs & Title
        import qtawesome as qta
        from PySide6.QtGui import QPixmap
        from docutools.core.assets import get_app_icon_path

        crumb_layout = QHBoxLayout()
        crumb_layout.setSpacing(10)
        crumb_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        header_icon_lbl = QLabel()
        header_icon_lbl.setFixedSize(26, 26)
        header_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_png = get_app_icon_path(ico=False)
        if Path(icon_png).exists():
            header_icon_lbl.setPixmap(QPixmap(icon_png).scaled(24, 24, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        else:
            header_icon_lbl.setPixmap(qta.icon("fa5s.file-pdf", color="#60cdff").pixmap(QSize(22, 22)))
        header_icon_lbl.setStyleSheet("background: transparent; border: none;")
        crumb_layout.addWidget(header_icon_lbl)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        self.header_title = QLabel("Home")
        self.header_title.setFont(QFont("Segoe UI Variable Display", 13, QFont.Weight.Bold))
        title_box.addWidget(self.header_title)

        self.header_sub = QLabel("Pick a task or drop any file to get started")
        self.header_sub.setStyleSheet("color: #6e6e73; font-size: 10.5px;")
        title_box.addWidget(self.header_sub)
        crumb_layout.addLayout(title_box)

        header_layout.addLayout(crumb_layout)
        header_layout.addStretch()

        # Pill Search Bar
        self.search_bar = QLineEdit()
        self.search_bar.setObjectName("searchBar")
        self.search_bar.setPlaceholderText("Find a tool (e.g. merge, remove pages, shrink)...")
        self.search_bar.addAction(qta.icon("fa5s.search", color="#9ca3af"), QLineEdit.ActionPosition.LeadingPosition)
        self.search_bar.setFixedWidth(310)
        self.search_bar.returnPressed.connect(self._on_search_submitted)
        header_layout.addWidget(self.search_bar)

        # Theme toggle button
        self.theme_btn = QPushButton()
        self.theme_btn.setProperty("variant", "flat")
        self.theme_btn.setToolTip("Switch Light / Dark Mode")
        is_dark = self.settings.get("theme", "dark") == "dark"
        self.theme_btn.setIcon(qta.icon("fa5s.sun" if is_dark else "fa5s.moon", color="#60cdff" if is_dark else "#007aff"))
        self.theme_btn.clicked.connect(self._toggle_theme)
        header_layout.addWidget(self.theme_btn)

        parent_layout.addWidget(self.header)

    def _setup_status_bar(self) -> None:
        self.status_bar = QStatusBar(self)
        self.setStatusBar(self.status_bar)

        self.status_label = QLabel("DocuTools Suite Ready")
        self.status_label.setStyleSheet("color: #9ca3af; font-size: 11px; padding-left: 8px;")
        self.status_bar.addWidget(self.status_label, 1)

        privacy_label = QLabel("● 100% Offline & Private")
        privacy_label.setStyleSheet("color: #10b981; font-weight: 600; font-size: 11px; padding-right: 14px;")
        self.status_bar.addPermanentWidget(privacy_label)

    def _add_page(self, page_id: str, widget: QWidget) -> None:
        self.pages[page_id] = widget
        self.stack.addWidget(widget)

    def _navigate_to_page(self, page_id: str) -> None:
        """Switch active page with smooth transition and update header breadcrumb."""
        sub_tab = None
        if ":" in page_id:
            page_id, sub_tab = page_id.split(":", 1)

        if page_id in self.pages:
            target = self.pages[page_id]
            self.stack.fade_to_widget(target)

            if sub_tab and hasattr(target, "switch_to_tab"):
                target.switch_to_tab(sub_tab)
            elif sub_tab and hasattr(target, "switch_to_mode"):
                target.switch_to_mode(sub_tab)

            title, sub = self.PAGE_TITLES.get(page_id, ("DocuTools", ""))
            self.header_title.setText(title)
            self.header_sub.setText(sub)

            # Keep sidebar in sync if navigation was triggered from dashboard
            self.sidebar.select_page(page_id, emit_signal=False)

            # Refresh history if navigating to history
            if page_id == "history" and hasattr(self.history_view, "refresh_history"):
                self.history_view.refresh_history()

    def _on_search_submitted(self) -> None:
        """Handle quick search query and navigate to relevant tool."""
        query = self.search_bar.text().lower().strip()
        if not query:
            return

        if any(w in query for w in ["compress", "shrink", "smaller", "deflate"]):
            self._navigate_to_page("pdf_tools:compress")
        elif any(w in query for w in ["remove", "delete", "erase"]):
            self._navigate_to_page("pdf_tools:remove")
        elif any(w in query for w in ["split", "extract", "range", "burst", "separate"]):
            self._navigate_to_page("pdf_tools:split")
        elif any(w in query for w in ["protect", "lock", "unlock", "encrypt", "decrypt", "password"]):
            self._navigate_to_page("pdf_tools:protect")
        elif any(w in query for w in ["merge", "combine", "reorder", "rotate", "organize", "page"]):
            self._navigate_to_page("pdf_tools:organize")
        elif any(w in query for w in ["sign", "verify", "signature", "certificate", "pades"]):
            self._navigate_to_page("pdf_tools:sign")
        elif any(w in query for w in ["redact", "stamp", "hide text"]):
            self._navigate_to_page("pdf_tools:editor")
        elif any(w in query for w in ["edit", "annotation", "annotate", "text", "highlight"]):
            self._navigate_to_page("pdf_editor")
        elif any(w in query for w in ["doc", "docx", "word", "rich", "write"]):
            self._navigate_to_page("doc_editor")
        elif any(w in query for w in ["image", "resize", "crop", "photo", "pic", "kb", "target"]):
            self._navigate_to_page("image_tools")
        elif any(w in query for w in ["video", "webm", "mp4", "mkv", "avi", "mov", "gif", "mp3", "wav"]):
            self._navigate_to_page("converter:video")
        elif any(w in query for w in ["convert", "conversion", "jpg", "png", "webp", "export"]):
            self._navigate_to_page("converter")
        elif any(w in query for w in ["batch", "queue", "bulk", "many"]):
            self._navigate_to_page("batch")
        elif any(w in query for w in ["history", "log", "audit", "recent"]):
            self._navigate_to_page("history")
        elif any(w in query for w in ["setting", "pref", "theme", "dark", "light"]):
            self._navigate_to_page("settings")
        elif any(w in query for w in ["about", "license", "version"]):
            self._navigate_to_page("about")
        else:
            self.status_label.setText(f"No match for '{query}'. Try 'merge', 'remove', 'shrink', 'sign'...")

        self.search_bar.clear()

    def _handle_open_file(self, file_path_str: str) -> None:
        """Route file to the corresponding editor module with smooth transition."""
        path = Path(file_path_str)
        ext = path.suffix.lower()

        if ext == ".pdf":
            self._navigate_to_page("pdf_editor")
            self.pdf_editor_view.load_pdf(str(path))
            self.status_label.setText(f"Opened PDF: {path.name}")
        elif ext in {".docx", ".doc"}:
            self._navigate_to_page("doc_editor")
            if hasattr(self.doc_editor_view, "load_docx"):
                self.doc_editor_view.load_docx(str(path))
            self.status_label.setText(f"Opened Word Doc: {path.name}")
        elif ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}:
            self._navigate_to_page("image_tools")
            if hasattr(self.image_tools_view, "load_image"):
                self.image_tools_view.load_image(str(path))
            self.status_label.setText(f"Opened Image: {path.name}")
        elif ext in SUPPORTED_VIDEO_EXTENSIONS:
            self._navigate_to_page("converter:video")
            if hasattr(self.converter_view, "_add_files_to_queue"):
                self.converter_view._add_files_to_queue([str(path)])
            self.status_label.setText(f"Loaded Video in Converter: {path.name}")

    def _handle_route_files(self, file_paths: list[str], target_page: str) -> None:
        """Load dropped files directly into the selected tool and sub-tab."""
        if not file_paths:
            return
        self._navigate_to_page(target_page)
        page_id = target_page.split(":", 1)[0]
        sub_tab = target_page.split(":", 1)[1] if ":" in target_page else None

        if page_id == "pdf_tools":
            if hasattr(self.pdf_tools_view, "load_files_for_tab"):
                self.pdf_tools_view.load_files_for_tab(file_paths, sub_tab or "organize")
            else:
                self.pdf_tools_view.add_pdf_files(file_paths)
        elif page_id == "pdf_editor":
            self.pdf_editor_view.load_pdf(file_paths[0])
        elif page_id == "image_tools":
            if sub_tab == "batch" and hasattr(self.image_tools_view, "tabs"):
                self.image_tools_view.tabs.setCurrentIndex(1)
                self.image_tools_view._add_batch_files(file_paths)
            else:
                self.image_tools_view.load_image(file_paths[0])
        elif page_id == "doc_editor":
            self.doc_editor_view.load_docx(file_paths[0])
        elif page_id == "converter":
            if sub_tab and hasattr(self.converter_view, "switch_to_mode"):
                self.converter_view.switch_to_mode(sub_tab)
            if hasattr(self.converter_view, "_add_files_to_queue"):
                self.converter_view._add_files_to_queue(file_paths)

        self.status_label.setText(f"Ready: {len(file_paths)} file(s) loaded")

    def _toggle_theme(self) -> None:
        """Toggle between dark and light themes."""
        current = self.settings.get("theme", "dark")
        new_theme = "light" if current == "dark" else "dark"
        self.settings.set("theme", new_theme)
        self._on_theme_changed(new_theme)

    def _on_theme_changed(self, new_theme: str) -> None:
        """Apply theme update across entire app and keep Sidebar & Settings synced."""
        import qtawesome as qta
        app = QApplication.instance()
        if app:
            apply_theme(app, new_theme)
        is_dark = new_theme == "dark"
        self.theme_btn.setIcon(qta.icon("fa5s.sun" if is_dark else "fa5s.moon", color="#60cdff" if is_dark else "#007aff"))
        if hasattr(self, "sidebar"):
            self.sidebar.update_theme(new_theme)
        if hasattr(self, "settings_view"):
            self.settings_view.sync_from_settings()
        self.status_label.setText(f"Switched to {new_theme.title()} Mode")
        logger.info("Theme switched to %s", new_theme)

    def _on_setting_changed(self, key: str, value: object) -> None:
        """Immediately propagate updated Settings into all active views."""
        if key == "default_output_dir" and isinstance(value, str):
            if hasattr(self.converter_view, "txt_output_dir"):
                self.converter_view.txt_output_dir.setText(value)
            if hasattr(self.batch_view, "txt_out_dir"):
                self.batch_view.txt_out_dir.setText(value)
        elif key == "image_compression_quality" and isinstance(value, int):
            if hasattr(self.image_tools_view, "slider_quality"):
                self.image_tools_view.slider_quality.setValue(value)
        elif key == "pdf_compression_preset" and isinstance(value, str):
            preset_idx_map = {"recommended": 0, "high": 1, "lossless": 2}
            idx = preset_idx_map.get(value, 0)
            if hasattr(self.pdf_tools_view, "combo_compress_level"):
                self.pdf_tools_view.combo_compress_level.setCurrentIndex(idx)
            if hasattr(self.pdf_tools_view, "combo_compress_profile"):
                self.pdf_tools_view.combo_compress_profile.setCurrentIndex(idx)
        if key != "theme":
            self.status_label.setText(f"Saved: {key.replace('_', ' ').title()}")

    def closeEvent(self, event) -> None:
        """Persist window geometry on exit."""
        self.settings.set("window_width", self.width())
        self.settings.set("window_height", self.height())
        super().closeEvent(event)
