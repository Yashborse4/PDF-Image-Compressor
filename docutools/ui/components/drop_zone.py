"""
Drag-and-drop file target widget for DocuTools with visual feedback and file dialog fallback.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


class DropZone(QFrame):
    """
    Interactive drop zone area accepting dragged files from Windows Explorer.
    Emits files_dropped(List[str]) signal.
    """
    files_dropped = Signal(list)

    def __init__(
        self,
        title: str = "Drag & Drop files here",
        subtitle: str = "or click browse to select from your computer",
        file_filter: str = "All Supported Files (*.pdf *.docx *.png *.jpg *.jpeg *.webp)",
        multi_select: bool = True,
        compact: bool = False,
        parent: Optional[QFrame] = None
    ):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.file_filter = file_filter
        self.multi_select = multi_select

        self.setObjectName("dropZone")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setProperty("dragActive", False)
        self._is_hovered = False

        # Common UI Elements
        self.icon_label = QLabel("📥")
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.title_label = QLabel(title)
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setWordWrap(True)

        self.btn_browse = QPushButton("Browse Files...")
        self.btn_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_browse.setProperty("class", "primaryButton")
        self.btn_browse.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: #ffffff;
                font-weight: 600;
                border-radius: 7px;
                padding: 7px 16px;
                border: none;
            }
            QPushButton:hover {
                background-color: #3b82f6;
            }
        """)
        self.btn_browse.clicked.connect(self._open_file_dialog)

        if compact:
            layout = QHBoxLayout(self)
            layout.setContentsMargins(18, 12, 18, 12)
            layout.setSpacing(14)

            self.icon_label.setStyleSheet("font-size: 24px; background: transparent; border: none;")
            layout.addWidget(self.icon_label)

            text_col = QVBoxLayout()
            text_col.setSpacing(2)
            self.title_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            self.title_label.setStyleSheet("font-size: 13.5px; font-weight: 600; background: transparent; border: none;")
            self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            self.subtitle_label.setStyleSheet("font-size: 11.5px; color: #6e6e73; background: transparent; border: none;")
            text_col.addWidget(self.title_label)
            text_col.addWidget(self.subtitle_label)
            layout.addLayout(text_col, stretch=1)

            layout.addWidget(self.btn_browse)
        else:
            layout = QVBoxLayout(self)
            layout.setContentsMargins(24, 22, 24, 22)
            layout.setSpacing(8)
            layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

            self.icon_label.setStyleSheet("font-size: 34px; background: transparent; border: none;")
            layout.addWidget(self.icon_label)

            self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.title_label.setStyleSheet("font-size: 14.5px; font-weight: 600; background: transparent; border: none;")
            layout.addWidget(self.title_label)

            self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.subtitle_label.setStyleSheet("font-size: 12px; color: #6e6e73; background: transparent; border: none;")
            layout.addWidget(self.subtitle_label)

            btn_layout = QHBoxLayout()
            btn_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            btn_layout.addWidget(self.btn_browse)
            layout.addLayout(btn_layout)

        self._update_style()

    def _update_style(self) -> None:
        self.setProperty("dragActive", self._is_hovered)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            self._is_hovered = True
            self._update_style()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._is_hovered = False
        self._update_style()
        event.accept()

    def dropEvent(self, event: QDropEvent) -> None:
        self._is_hovered = False
        self._update_style()

        urls = event.mimeData().urls()
        file_paths = [Path(u.toLocalFile()).resolve() for u in urls if u.isLocalFile()]
        valid_paths = [str(p) for p in file_paths if p.is_file()]

        if valid_paths:
            self.files_dropped.emit(valid_paths)
            event.acceptProposedAction()
        else:
            event.ignore()

    def _open_file_dialog(self) -> None:
        if self.multi_select:
            files, _ = QFileDialog.getOpenFileNames(self, "Select Files", "", self.file_filter)
            if files:
                self.files_dropped.emit(files)
        else:
            file_name, _ = QFileDialog.getOpenFileName(self, "Select File", "", self.file_filter)
            if file_name:
                self.files_dropped.emit([file_name])
