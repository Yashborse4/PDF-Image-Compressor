"""
Reusable Embedded Continuous Scrollable PDF & Image Previewer / Instant Output Viewer.
Provides effortless vertical scrolling through all PDF pages with automatic fit-to-width
and one-click file/folder actions.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import List, Optional

import fitz
from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from docutools.core.validator import format_file_size


class PDFPreviewWidget(QFrame):
    """Embedded continuous scrollable live PDF & Image previewer and instant output viewer."""

    close_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("pdfPreviewPane")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(340)

        self.file_path: Optional[Path] = None
        self._doc: Optional[fitz.Document] = None
        self.total_pages: int = 0
        self.current_page: int = 0
        self._is_output: bool = False
        self._is_image: bool = False
        self._image_pixmap: Optional[QPixmap] = None
        self._page_labels: List[QLabel] = []
        self._last_render_w: int = 0

        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.timeout.connect(self._rerender_on_resize)

        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # 1. Clean Header Bar (Mode Badge + File Info + Close)
        header_row = QHBoxLayout()
        header_row.setSpacing(8)

        self.lbl_badge = QLabel("👁 Live PDF Preview")
        self.lbl_badge.setStyleSheet(
            "background-color: rgba(0, 122, 255, 0.14); color: #007aff; "
            "border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700;"
        )
        header_row.addWidget(self.lbl_badge)

        self.lbl_file_info = QLabel("No file loaded")
        self.lbl_file_info.setStyleSheet("font-size: 11.5px; font-weight: 600;")
        header_row.addWidget(self.lbl_file_info, stretch=1)

        btn_close = QPushButton("✕")
        btn_close.setToolTip("Hide Preview Pane")
        btn_close.setFixedSize(26, 26)
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setStyleSheet(
            "QPushButton { background: transparent; color: #9ca3af; border: none; border-radius: 5px; font-weight: bold; }"
            "QPushButton:hover { background-color: rgba(239, 68, 68, 0.2); color: #ef4444; }"
        )
        btn_close.clicked.connect(self.close_requested.emit)
        header_row.addWidget(btn_close)
        layout.addLayout(header_row)

        # 2. Continuous Scrollable Page Stream (Zero button clutter)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("previewScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.verticalScrollBar().setSingleStep(36)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        self.scroll_container = QWidget()
        self.scroll_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.pages_layout = QVBoxLayout(self.scroll_container)
        self.pages_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.pages_layout.setContentsMargins(12, 12, 12, 12)
        self.pages_layout.setSpacing(14)
        self.pages_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        self.lbl_canvas = QLabel(
            "👁 Live PDF Preview & Instant Output Viewer\n\n"
            "Select any PDF or run an operation\n"
            "to scroll through the output here immediately."
        )
        self.lbl_canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_canvas.setWordWrap(True)
        self.lbl_canvas.setStyleSheet("color: #6e6e73; font-size: 12px; padding: 24px;")
        self.pages_layout.addWidget(self.lbl_canvas)

        self.scroll.setWidget(self.scroll_container)
        layout.addWidget(self.scroll, stretch=1)

        # 3. Quick Output Actions Footer
        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.btn_open_external = QPushButton("📂 Open File")
        self.btn_open_external.setEnabled(False)
        self.btn_open_external.clicked.connect(self._open_external)
        footer.addWidget(self.btn_open_external)

        self.btn_open_folder = QPushButton("📁 Show in Folder")
        self.btn_open_folder.setEnabled(False)
        self.btn_open_folder.clicked.connect(self._open_folder)
        footer.addWidget(self.btn_open_folder)
        layout.addLayout(footer)

    def _clear_page_widgets(self) -> None:
        self._page_labels.clear()
        while self.pages_layout.count():
            item = self.pages_layout.takeAt(0)
            w = item.widget()
            if w is not None and w is not self.lbl_canvas:
                w.hide()
                w.deleteLater()

    def clear(self) -> None:
        """Close any loaded document and reset to empty state."""
        if self._doc is not None:
            try:
                self._doc.close()
            except Exception:
                pass
            self._doc = None
        self.file_path = None
        self._image_pixmap = None
        self._is_image = False
        self.total_pages = 0
        self.current_page = 0
        self.lbl_file_info.setText("No file loaded")
        self.btn_open_external.setEnabled(False)
        self.btn_open_folder.setEnabled(False)
        self._clear_page_widgets()
        self.lbl_canvas.setPixmap(QPixmap())
        self.lbl_canvas.setText(
            "👁 Live PDF Preview & Instant Output Viewer\n\n"
            "Select any PDF or run an operation\n"
            "to scroll through the output here immediately."
        )
        self.lbl_canvas.show()
        self.pages_layout.addWidget(self.lbl_canvas)

    def load_file(
        self,
        file_path: str | Path,
        password: Optional[str] = None,
        is_output: bool = False,
    ) -> bool:
        """Load either a PDF or an image file into the continuous scrollable viewer."""
        p = Path(file_path)
        if not p.is_file():
            return False
        if p.suffix.lower() == ".pdf":
            return self.load_pdf(p, password=password, is_output=is_output)
        if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}:
            return self.load_image(p, is_output=is_output)
        return False

    def load_image(self, file_path: str | Path, is_output: bool = True) -> bool:
        """Load an exported or source image into the scrollable viewer."""
        p = Path(file_path)
        if not p.is_file():
            return False
        if self._doc is not None:
            try:
                self._doc.close()
            except Exception:
                pass
            self._doc = None

        px = QPixmap()
        if not px.load(str(p)):
            return False

        self.file_path = p
        self._is_image = True
        self._image_pixmap = px
        self.total_pages = 1
        self.current_page = 0
        self._is_output = is_output

        self._update_badge(is_output, is_image=True)
        size_str = format_file_size(p.stat().st_size)
        self.lbl_file_info.setText(f"{p.name}  •  {px.width()}×{px.height()} px  •  {size_str}")
        self.btn_open_external.setEnabled(True)
        self.btn_open_folder.setEnabled(True)

        self._clear_page_widgets()
        avail_w = max(280, self.scroll.viewport().width() - 36)
        scaled = px.scaledToWidth(avail_w, Qt.TransformationMode.SmoothTransformation) if px.width() > avail_w else px
        self.lbl_canvas.setText("")
        self.lbl_canvas.setPixmap(scaled)
        self.lbl_canvas.show()
        self.pages_layout.addWidget(self.lbl_canvas)
        return True

    def load_pdf(
        self,
        file_path: str | Path,
        password: Optional[str] = None,
        is_output: bool = False,
    ) -> bool:
        """Load all pages of a PDF into the continuous scrollable viewer."""
        p = Path(file_path)
        if not p.is_file():
            return False

        if self._doc is not None:
            try:
                self._doc.close()
            except Exception:
                pass
            self._doc = None

        try:
            doc = fitz.open(stream=p.read_bytes(), filetype="pdf")
            if doc.needs_pass:
                if password and doc.authenticate(password):
                    pass
                else:
                    doc.close()
                    self.file_path = p
                    self.total_pages = 0
                    self.lbl_file_info.setText(f"{p.name} (Encrypted)")
                    self.btn_open_external.setEnabled(True)
                    self.btn_open_folder.setEnabled(True)
                    self._clear_page_widgets()
                    self.lbl_canvas.setPixmap(QPixmap())
                    self.lbl_canvas.setText(f"🔒 '{p.name}' is password-protected.\nUnlock or enter password to preview.")
                    self.lbl_canvas.show()
                    self.pages_layout.addWidget(self.lbl_canvas)
                    return False

            self._doc = doc
            self._is_image = False
            self._image_pixmap = None
            self.file_path = p
            self.total_pages = len(doc)
            self.current_page = 0
            self._is_output = is_output

            self._update_badge(is_output, is_image=False)
            size_str = format_file_size(p.stat().st_size)
            self.lbl_file_info.setText(f"{p.name}  •  {self.total_pages} pg  •  {size_str}")
            self.btn_open_external.setEnabled(True)
            self.btn_open_folder.setEnabled(True)

            self._render_all_pages()
            return True
        except Exception as exc:
            self._clear_page_widgets()
            self.lbl_canvas.setPixmap(QPixmap())
            self.lbl_canvas.setText(f"Could not preview '{p.name}':\n{exc}")
            self.lbl_canvas.show()
            self.pages_layout.addWidget(self.lbl_canvas)
            return False

    def _update_badge(self, is_output: bool, is_image: bool = False) -> None:
        if is_output:
            self.lbl_badge.setText("✨ Instant Output Viewer")
            self.lbl_badge.setStyleSheet(
                "background-color: rgba(16, 185, 129, 0.16); color: #10b981; "
                "border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700;"
            )
        else:
            self.lbl_badge.setText("👁 Live Image Preview" if is_image else "👁 Live PDF Preview")
            self.lbl_badge.setStyleSheet(
                "background-color: rgba(0, 122, 255, 0.14); color: #007aff; "
                "border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700;"
            )

    def _render_all_pages(self) -> None:
        if self._doc is None or self.total_pages == 0:
            return
        self._clear_page_widgets()
        self.lbl_canvas.hide()

        self._last_render_w = max(280, self.scroll.viewport().width() - 40)
        avail_w = self._last_render_w
        max_render_pages = min(self.total_pages, 50)

        for idx in range(max_render_pages):
            page = self._doc[idx]
            zoom = max(0.3, min(2.5, avail_w / max(page.rect.width, 1.0)))
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            px = QPixmap()
            px.loadFromData(pix.tobytes("png"), "PNG")

            if idx == 0:
                self.lbl_canvas.setPixmap(px)

            page_lbl = QLabel()
            page_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            page_lbl.setPixmap(px)
            page_lbl.setStyleSheet("background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; padding: 2px;")
            self.pages_layout.addWidget(page_lbl)
            self._page_labels.append(page_lbl)

            caption = QLabel(f"Page {idx + 1} of {self.total_pages}")
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            caption.setStyleSheet("color: #6e6e73; font-size: 10.5px; border: none; background: transparent;")
            self.pages_layout.addWidget(caption)

        if self.total_pages > max_render_pages:
            note = QLabel(f"Showing first {max_render_pages} of {self.total_pages} pages. Click 'Open File' below to view all pages.")
            note.setWordWrap(True)
            note.setAlignment(Qt.AlignmentFlag.AlignCenter)
            note.setStyleSheet("color: #6e6e73; font-size: 11px; padding: 8px;")
            self.pages_layout.addWidget(note)

        self.pages_layout.activate()
        self.scroll_container.adjustSize()
        self.scroll.verticalScrollBar().setValue(0)

    def _rerender_on_resize(self) -> None:
        if not self.isVisible():
            return
        avail_w = max(280, self.scroll.viewport().width() - 40)
        if abs(avail_w - self._last_render_w) < 24:
            return
        self._last_render_w = avail_w
        if self._is_image and self._image_pixmap and not self._image_pixmap.isNull():
            scaled = (
                self._image_pixmap.scaledToWidth(avail_w, Qt.TransformationMode.SmoothTransformation)
                if self._image_pixmap.width() > avail_w
                else self._image_pixmap
            )
            self.lbl_canvas.setPixmap(scaled)
        elif self._doc is not None and self.total_pages > 0:
            self._render_all_pages()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._resize_timer.start(60)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._resize_timer.start(80)

    def _open_external(self) -> None:
        if self.file_path and self.file_path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.file_path)))

    def _open_folder(self) -> None:
        if self.file_path and self.file_path.exists():
            if os.name == "nt":
                subprocess.Popen(["explorer", "/select,", str(self.file_path.resolve())])
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.file_path.parent)))
