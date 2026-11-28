"""
Interactive Page Thumbnail Card for PDF Manager.
Displays high-fidelity page preview, page number, selection checkbox, and rotate/delete actions.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap, QTransform
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

try:
    import shiboken6
    _has_shiboken = True
except ImportError:
    _has_shiboken = False


class ThumbnailCard(QFrame):
    """Visual page card for PDF thumbnail grids."""

    selection_changed = Signal(int, bool)  # (page_index, is_selected)
    rotate_requested = Signal(int)         # (page_index)
    delete_requested = Signal(int)         # (page_index)
    move_left_requested = Signal(int)      # (page_index)
    move_right_requested = Signal(int)     # (page_index)
    inspect_requested = Signal(int)        # (page_index)

    def __init__(
        self,
        page_index: int,
        page_number: int,
        pixmap_bytes: bytes,
        card_width: int = 180,
        card_height: int = 255,
        doc_label: str = "",
        doc_color: str = "#60a5fa",
        rotation: int = 0,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.page_index = page_index
        self.page_number = page_number
        self.card_width = card_width
        self.card_height = card_height
        self.doc_label = doc_label
        self.doc_color = doc_color
        self.rotation = rotation % 360
        self.setFixedSize(card_width, card_height)
        self.setProperty("class", "cardFrame")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        # Top bar: Checkbox + Doc Badge + Page Badge + Inspect + Rotate + Delete
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(2, 2, 2, 2)
        top_bar.setSpacing(3)

        self.chk_select = QCheckBox()
        self.chk_select.setToolTip("Select page")
        self.chk_select.toggled.connect(lambda checked: self.selection_changed.emit(self.page_index, checked))
        top_bar.addWidget(self.chk_select)

        if doc_label:
            self.lbl_doc = QLabel(doc_label)
            self.lbl_doc.setStyleSheet(
                f"background-color: {doc_color}22; color: {doc_color}; border: 1px solid {doc_color}66; "
                "font-weight: 700; font-size: 10px; border-radius: 3px; padding: 1px 4px;"
            )
            self.lbl_doc.setToolTip(f"Source: {doc_label}")
            top_bar.addWidget(self.lbl_doc)
            self.lbl_page = QLabel(f"P{page_number}")
        else:
            self.lbl_page = QLabel(f"Page {page_number}")

        self.lbl_page.setStyleSheet("font-weight: 700; font-size: 11px; color: #007aff;")
        top_bar.addWidget(self.lbl_page)

        top_bar.addStretch()

        small_btn_css = "padding: 0px; min-height: 0px; font-size: 11px; border-radius: 5px;"

        self.btn_inspect = QPushButton("🔍")
        self.btn_inspect.setFixedSize(22, 22)
        self.btn_inspect.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_inspect.setToolTip("View page larger")
        self.btn_inspect.setStyleSheet(small_btn_css)
        self.btn_inspect.clicked.connect(lambda: self._emit_if_alive(self.inspect_requested))
        top_bar.addWidget(self.btn_inspect)

        self.btn_rotate = QPushButton("⟳")
        self.btn_rotate.setFixedSize(22, 22)
        self.btn_rotate.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_rotate.setToolTip("Rotate 90°")
        self.btn_rotate.setStyleSheet("padding: 0px; min-height: 0px; font-size: 12px; border-radius: 5px;")
        self.btn_rotate.clicked.connect(lambda: self._emit_if_alive(self.rotate_requested))
        top_bar.addWidget(self.btn_rotate)

        self.btn_delete = QPushButton("✕")
        self.btn_delete.setFixedSize(22, 22)
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.setToolTip("Delete this page")
        self.btn_delete.setStyleSheet(
            "QPushButton { padding: 0px; min-height: 0px; font-size: 11px; font-weight: bold; color: #ef4444; "
            "background-color: rgba(239, 68, 68, 0.14); border: 1px solid rgba(239, 68, 68, 0.35); border-radius: 5px; }"
            "QPushButton:hover { background-color: #ef4444; color: #ffffff; border-color: #ef4444; }"
        )
        self.btn_delete.clicked.connect(lambda: self._emit_if_alive(self.delete_requested))
        top_bar.addWidget(self.btn_delete)

        layout.addLayout(top_bar)

        # Bright paper canvas so PDF page content stands out clearly in Dark & Light modes
        self.lbl_image = QLabel()
        self.lbl_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_image.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lbl_image.setToolTip("Double-click or click 🔍 to view larger")
        self.lbl_image.setStyleSheet(
            "background-color: #ffffff; border-radius: 6px; border: 1px solid #cbd5e1; padding: 2px;"
        )
        self.set_pixmap(pixmap_bytes, rotation=self.rotation)
        layout.addWidget(self.lbl_image, stretch=1)

        # Bottom Bar: Move Earlier / Later arrows
        bot_bar = QHBoxLayout()
        bot_bar.setContentsMargins(2, 2, 2, 2)
        bot_bar.setSpacing(4)

        self.btn_left = QPushButton("◀")
        self.btn_left.setFixedSize(26, 20)
        self.btn_left.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_left.setToolTip("Move page earlier")
        self.btn_left.setStyleSheet("padding: 0px; min-height: 0px; font-size: 9px; border-radius: 5px;")
        self.btn_left.clicked.connect(lambda: self._emit_if_alive(self.move_left_requested))
        bot_bar.addWidget(self.btn_left)

        bot_bar.addStretch()

        self.btn_right = QPushButton("▶")
        self.btn_right.setFixedSize(26, 20)
        self.btn_right.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_right.setToolTip("Move page later")
        self.btn_right.setStyleSheet("padding: 0px; min-height: 0px; font-size: 9px; border-radius: 5px;")
        self.btn_right.clicked.connect(lambda: self._emit_if_alive(self.move_right_requested))
        bot_bar.addWidget(self.btn_right)

        layout.addLayout(bot_bar)

    def _is_alive(self) -> bool:
        return not (_has_shiboken and not shiboken6.isValid(self))

    def _emit_if_alive(self, sig: Signal) -> None:
        if self._is_alive():
            sig.emit(self.page_index)

    def _request_inspect_deferred(self) -> None:
        # Opening PagePreviewDialog synchronously runs a nested event loop; deferring
        # avoids deleting this ThumbnailCard while still inside its own signal/event stack.
        if not self._is_alive():
            return
        idx = self.page_index
        QTimer.singleShot(0, lambda: self._safe_emit_inspect(idx))

    def _safe_emit_inspect(self, idx: int) -> None:
        if self._is_alive():
            self.inspect_requested.emit(idx)

    def mouseDoubleClickEvent(self, event) -> None:
        if not self._is_alive():
            return
        super().mouseDoubleClickEvent(event)
        self._request_inspect_deferred()

    def set_pixmap(self, pixmap_bytes: bytes, rotation: int = 0) -> None:
        self.rotation = rotation % 360
        px = QPixmap()
        px.loadFromData(pixmap_bytes)
        if self.rotation != 0 and not px.isNull():
            px = px.transformed(QTransform().rotate(self.rotation), Qt.TransformationMode.SmoothTransformation)
        img_w = max(self.card_width - 18, 120)
        img_h = max(self.card_height - 68, 140)
        if not px.isNull():
            scaled = px.scaled(img_w, img_h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.lbl_image.setPixmap(scaled)
        rot_suffix = f" ({self.rotation}°)" if self.rotation else ""
        if self.doc_label:
            self.lbl_page.setText(f"P{self.page_number}{rot_suffix}")
        else:
            self.lbl_page.setText(f"Page {self.page_number}{rot_suffix}")

    def is_selected(self) -> bool:
        return self.chk_select.isChecked()

    def set_selected(self, selected: bool) -> None:
        self.chk_select.setChecked(selected)
