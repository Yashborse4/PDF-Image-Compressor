"""Collapsible sidebar navigation organized into clear sections with Light/Dark theme support."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class SidebarWidget(QWidget):
    """Left navigation panel with grouped sections, pill active states, and smooth collapse."""

    page_selected = Signal(str)  # Emits page ID

    NAV_ITEMS = [
        ("home", "Home", "fa5s.home"),
        ("pdf_tools", "PDF Tools", "fa5s.file-pdf"),
        ("pdf_editor", "Edit PDF", "fa5s.edit"),
        ("doc_editor", "Word Editor", "fa5s.file-word"),
        ("image_tools", "Image Tools", "fa5s.image"),
        ("converter", "Convert Files", "fa5s.exchange-alt"),
        ("batch", "Bulk Process", "fa5s.layer-group"),
        ("history", "History", "fa5s.history"),
        ("settings", "Settings", "fa5s.cog"),
        ("about", "About", "fa5s.info-circle"),
    ]

    SECTION_BREAKS = {
        "pdf_tools": "DOCUMENT TOOLS",
        "history": "LIBRARY & APP",
    }

    EXPANDED_WIDTH = 224
    COLLAPSED_WIDTH = 68

    def __init__(self, theme_mode: str = "dark", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sidebarContainer")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(self.EXPANDED_WIDTH)
        self._is_collapsed = False
        self._anim: QPropertyAnimation | None = None
        self._theme_mode = theme_mode
        self._active_page_id = "home"
        self._section_labels: list[QLabel] = []

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 14, 8, 14)
        main_layout.setSpacing(3)

        # 1. App Brand Header
        self.brand_container = QWidget()
        brand_layout = QHBoxLayout(self.brand_container)
        brand_layout.setContentsMargins(6, 2, 6, 10)
        brand_layout.setSpacing(10)

        import qtawesome as qta
        self.brand_badge = QFrame()
        self.brand_badge.setFixedSize(34, 34)
        self.brand_badge.setStyleSheet(
            "background-color: rgba(0, 122, 255, 0.14); "
            "border: none; border-radius: 9px;"
        )
        b_layout = QVBoxLayout(self.brand_badge)
        b_layout.setContentsMargins(0, 0, 0, 0)
        b_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.brand_icon = QLabel()
        self.brand_icon.setFixedSize(18, 18)
        self.brand_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.brand_icon.setPixmap(qta.icon("fa5s.shapes", color="#007aff").pixmap(QSize(18, 18)))
        self.brand_icon.setStyleSheet("background: transparent; border: none;")
        b_layout.addWidget(self.brand_icon)
        brand_layout.addWidget(self.brand_badge, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.brand_text_box = QWidget()
        b_text_layout = QVBoxLayout(self.brand_text_box)
        b_text_layout.setContentsMargins(0, 0, 0, 0)
        b_text_layout.setSpacing(1)

        self.brand_title = QLabel("DocuTools")
        self.brand_title.setFont(QFont("Segoe UI Variable Display", 13, QFont.Weight.Bold))
        b_text_layout.addWidget(self.brand_title)

        self.brand_sub = QLabel("Simple & Private")
        self.brand_sub.setStyleSheet("color: #6e6e73; font-size: 10px; font-weight: 500;")
        b_text_layout.addWidget(self.brand_sub)

        brand_layout.addWidget(self.brand_text_box)
        brand_layout.addStretch()
        main_layout.addWidget(self.brand_container)

        # Subtle divider
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("background-color: rgba(128, 128, 128, 0.22); max-height: 1px; margin: 2px 6px 6px 6px;")
        main_layout.addWidget(divider)

        # 2. Nav Buttons grouped cleanly
        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}

        for item_id, label, icon_name in self.NAV_ITEMS:
            if item_id == "history":
                main_layout.addStretch()
                sep = QFrame()
                sep.setFrameShape(QFrame.Shape.HLine)
                sep.setStyleSheet("background-color: rgba(128, 128, 128, 0.20); max-height: 1px; margin: 6px 8px 2px 8px;")
                main_layout.addWidget(sep)

            if item_id in self.SECTION_BREAKS:
                sec_lbl = QLabel(self.SECTION_BREAKS[item_id])
                sec_lbl.setProperty("sidebarSection", "true")
                self._section_labels.append(sec_lbl)
                main_layout.addWidget(sec_lbl)

            btn = QPushButton(f"  {label}")
            btn.setIconSize(QSize(17, 17))
            btn.setCheckable(True)
            btn.setProperty("nav", "true")
            btn.setToolTip(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)

            btn.clicked.connect(lambda checked=False, id_=item_id: self._on_item_clicked(id_))

            self.button_group.addButton(btn)
            self._buttons[item_id] = btn
            main_layout.addWidget(btn)

        # 3. Bottom Collapse / Expand Toggle
        collapse_box = QHBoxLayout()
        collapse_box.setContentsMargins(4, 8, 4, 2)

        self.collapse_btn = QPushButton()
        self.collapse_btn.setProperty("variant", "flat")
        self.collapse_btn.setIconSize(QSize(15, 15))
        self.collapse_btn.setToolTip("Collapse Sidebar")
        self.collapse_btn.clicked.connect(self.toggle_collapse)

        collapse_box.addWidget(self.collapse_btn)
        collapse_box.addStretch()
        main_layout.addLayout(collapse_box)

        if "home" in self._buttons:
            self._buttons["home"].setChecked(True)
        self._update_icons("home")

    def update_theme(self, mode: str) -> None:
        """Update sidebar icon contrast when switching between Dark and Light mode."""
        self._theme_mode = mode
        self._update_icons(self._active_page_id)

    def _update_icons(self, active_page_id: str) -> None:
        """Update icon colors for active vs inactive items."""
        import qtawesome as qta
        self._active_page_id = active_page_id
        is_light = self._theme_mode == "light"
        active_color = "#007aff" if is_light else "#60cdff"
        inactive_color = "#48484a" if is_light else "#9ca3af"

        for item_id, _, icon_name in self.NAV_ITEMS:
            btn = self._buttons[item_id]
            color = active_color if item_id == active_page_id else inactive_color
            btn.setIcon(qta.icon(icon_name, color=color))

        c_icon = "fa5s.angle-double-right" if self._is_collapsed else "fa5s.angle-double-left"
        self.collapse_btn.setIcon(qta.icon(c_icon, color=inactive_color))

    def select_page(self, page_id: str, emit_signal: bool = True) -> None:
        """Programmatically switch active navigation button."""
        if page_id in self._buttons:
            self._buttons[page_id].setChecked(True)
            self._update_icons(page_id)
            if emit_signal:
                self.page_selected.emit(page_id)

    def _on_item_clicked(self, page_id: str) -> None:
        """Handle nav button click."""
        self._update_icons(page_id)
        self.page_selected.emit(page_id)

    def toggle_collapse(self) -> None:
        """Smoothly animate collapse/expansion of the navigation sidebar."""
        self._is_collapsed = not self._is_collapsed
        target_w = self.COLLAPSED_WIDTH if self._is_collapsed else self.EXPANDED_WIDTH

        self._anim = QPropertyAnimation(self, b"minimumWidth", self)
        self._anim.setDuration(180)
        self._anim.setStartValue(self.width())
        self._anim.setEndValue(target_w)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._anim_max = QPropertyAnimation(self, b"maximumWidth", self)
        self._anim_max.setDuration(180)
        self._anim_max.setStartValue(self.width())
        self._anim_max.setEndValue(target_w)
        self._anim_max.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _on_finish():
            self.setFixedWidth(target_w)
            self.brand_text_box.setVisible(not self._is_collapsed)
            for lbl in self._section_labels:
                lbl.setVisible(not self._is_collapsed)
            for item_id, label, _ in self.NAV_ITEMS:
                btn = self._buttons[item_id]
                btn.setText("" if self._is_collapsed else f"  {label}")
            self._update_icons(self._active_page_id)
            self.collapse_btn.setToolTip("Expand Sidebar" if self._is_collapsed else "Collapse Sidebar")

        self._anim.finished.connect(_on_finish)
        self._anim.start()
        self._anim_max.start()
