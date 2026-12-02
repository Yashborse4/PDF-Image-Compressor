"""Apple-inspired Light & Dark Design System and stylesheets for DocuTools."""

from __future__ import annotations

from typing import Literal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

ThemeMode = Literal["dark", "light"]

DARK_PALETTE = {
    "bg_main": "#1c1c1e",
    "bg_sidebar": "#151517",
    "bg_header": "#222225",
    "bg_card": "#262629",
    "bg_card_hover": "#2f2f34",
    "bg_well": "#161618",
    "bg_input": "#1e1e21",
    "border": "#38383d",
    "border_light": "#4c4c54",
    "border_focus": "#0a84ff",
    "accent": "#0a84ff",
    "accent_fluent": "#60cdff",
    "accent_hover": "#409cff",
    "accent_pressed": "#0066cc",
    "accent_subtle": "rgba(10, 132, 255, 0.16)",
    "text_primary": "#ffffff",
    "text_secondary": "#d1d5db",
    "text_muted": "#9ca3af",
    "success": "#30d158",
    "warning": "#ffd60a",
    "danger": "#ff453a",
}

LIGHT_PALETTE = {
    "bg_main": "#f5f5f7",        # Apple signature warm-cool off-white canvas
    "bg_sidebar": "#ebecef",     # Clean macOS-style sidebar surface
    "bg_header": "#ffffff",      # Crisp white toolbar
    "bg_card": "#ffffff",        # Elevated white cards
    "bg_card_hover": "#fafafc",  # Subtle lift on hover
    "bg_well": "#f2f2f7",        # Apple systemGray6 inset well
    "bg_input": "#ffffff",       # Crisp input background
    "border": "#e5e5ea",         # Apple separator hairline
    "border_light": "#c7c7cc",   # Apple systemGray3 dashed/hover border
    "border_focus": "#007aff",   # Apple System Blue focus ring
    "accent": "#007aff",         # Apple System Blue
    "accent_fluent": "#007aff",  # High-contrast blue for light mode
    "accent_hover": "#0066d6",
    "accent_pressed": "#0051ad",
    "accent_subtle": "rgba(0, 122, 255, 0.10)",
    "text_primary": "#1d1d1f",   # Apple primary label ink
    "text_secondary": "#48484a", # Apple secondary label ink
    "text_muted": "#6e6e73",     # Apple caption/tertiary ink
    "success": "#28cd41",
    "warning": "#ff9f0a",
    "danger": "#ff3b30",
}


def generate_qss(mode: ThemeMode = "dark") -> str:
    """Generate cohesive Apple-inspired QSS stylesheet for Light and Dark modes."""
    c = DARK_PALETTE if mode == "dark" else LIGHT_PALETTE
    from pathlib import Path
    from docutools.core.assets import get_asset_path

    check_path = Path(get_asset_path("checkmark.svg"))
    check_rule = f'image: url("{check_path.as_posix()}");' if check_path.exists() else ""

    return f"""
    /* Global Application Reset */
    * {{
        font-family: "Segoe UI Variable Text", "Segoe UI", -apple-system, sans-serif;
        font-size: 13px;
        color: {c["text_primary"]};
        outline: none;
    }}

    QMainWindow, QDialog, QScrollArea, #centralWorkArea {{
        background-color: {c["bg_main"]};
    }}

    QWidget {{
        background-color: transparent;
    }}

    QLabel[class="heading"] {{
        font-size: 20px;
        font-weight: 700;
        color: {c["text_primary"]};
    }}

    QLabel[class="subheading"] {{
        font-size: 12.5px;
        color: {c["text_muted"]};
    }}

    /* Sidebar Navigation Container */
    #sidebarContainer {{
        background-color: {c["bg_sidebar"]};
        border-right: 1px solid {c["border"]};
    }}

    /* Header & Status Bar */
    #headerContainer {{
        background-color: {c["bg_header"]};
        border-bottom: 1px solid {c["border"]};
    }}

    QStatusBar {{
        background-color: {c["bg_header"]};
        border-top: 1px solid {c["border"]};
        color: {c["text_muted"]};
    }}

    /* Elevated Cards */
    QFrame[card="true"], QFrame[class="cardFrame"] {{
        background-color: {c["bg_card"]};
        border: 1px solid {c["border"]};
        border-radius: 12px;
    }}

    QFrame[card="true"]:hover {{
        border: 1px solid {c["border_light"]};
        background-color: {c["bg_card_hover"]};
    }}

    QFrame[card="true"] QLabel, QFrame[class="cardFrame"] QLabel {{
        border: none;
        background: transparent;
    }}

    /* Named Enterprise Panes & Toolbars (Theme-Adaptive) */
    #pdfNavRibbon, #docStripFrame, #pdfOptionsPanel, #removerToolbar,
    #organizerToolbar, #signHeaderCard, #paneVerify, #paneSign,
    #paneProtect, #paneUnprotect, #pdfPreviewPane, #quickRouteBar {{
        background-color: {c["bg_card"]};
        border: 1px solid {c["border"]};
        border-radius: 12px;
    }}

    #previewToolbar {{
        background-color: {c["bg_well"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
    }}

    #pdfNavRibbon QLabel, #docStripFrame QLabel, #pdfOptionsPanel QLabel,
    #pdfOptionsPanel QCheckBox, #pdfOptionsPanel QRadioButton,
    #removerToolbar QLabel, #organizerToolbar QLabel,
    #signHeaderCard QLabel, #quickRouteBar QLabel,
    #paneVerify QLabel, #paneSign QLabel, #paneSign QCheckBox,
    #paneProtect QLabel, #paneProtect QCheckBox,
    #paneUnprotect QLabel, #paneUnprotect QCheckBox,
    #pdfPreviewPane QLabel {{
        border: none;
        background: transparent;
    }}

    /* PDF Workbench Mode Pills (Theme-Adaptive) */
    QPushButton[pdfTab="true"] {{
        background-color: transparent;
        color: {c["text_secondary"]};
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 6px 11px;
        font-size: 12.5px;
        font-weight: 600;
        min-height: 18px;
    }}

    QPushButton[pdfTab="true"]:hover {{
        background-color: {c["bg_well"]};
        color: {c["text_primary"]};
    }}

    QPushButton[pdfTab="true"]:checked {{
        background-color: {c["accent_subtle"]};
        color: {c["accent_fluent"]};
        border: 1px solid {c["accent"]};
    }}

    /* Home Category Filter Pills */
    QPushButton[filterPill="true"] {{
        background-color: {c["bg_card"]};
        color: {c["text_secondary"]};
        border: 1px solid {c["border"]};
        border-radius: 16px;
        padding: 6px 14px;
        font-size: 12.5px;
        font-weight: 600;
    }}

    QPushButton[filterPill="true"]:hover {{
        background-color: {c["bg_card_hover"]};
        border: 1px solid {c["border_light"]};
        color: {c["text_primary"]};
    }}

    QPushButton[filterPill="true"]:checked {{
        background-color: {c["accent"]};
        color: #ffffff;
        border: 1px solid {c["accent"]};
    }}

    /* Tinted Danger & Quick Action Buttons (Theme-Adaptive) */
    QPushButton[dangerSoft="true"] {{
        background-color: rgba(239, 68, 68, 0.12);
        color: {c["danger"]};
        border: 1px solid rgba(239, 68, 68, 0.35);
        border-radius: 8px;
        font-weight: 600;
        padding: 5px 12px;
    }}

    QPushButton[dangerSoft="true"]:hover {{
        background-color: {c["danger"]};
        color: #ffffff;
        border-color: {c["danger"]};
    }}

    QPushButton[infoSoft="true"] {{
        background-color: {c["accent_subtle"]};
        color: {c["accent_fluent"]};
        border: 1px solid {c["accent"]};
        border-radius: 8px;
        font-weight: 600;
        padding: 5px 12px;
    }}

    QPushButton[infoSoft="true"]:hover {{
        background-color: {c["accent"]};
        color: #ffffff;
    }}

    /* Doc chips inside workspace strip */
    QFrame[docChip="true"] {{
        background-color: {c["bg_well"]};
        border-radius: 6px;
        padding: 2px 6px;
    }}

    /* Sidebar Section Labels */
    QLabel[sidebarSection="true"] {{
        color: {c["text_muted"]};
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 0.8px;
        padding: 8px 12px 2px 12px;
        background: transparent;
        border: none;
    }}

    #progressCard {{
        background-color: {c["bg_card"]};
        border: 1px solid {c["accent"]};
        border-radius: 10px;
    }}

    #progressCard QLabel {{
        border: none;
        background: transparent;
    }}

    /* Drop Zones (Home & Tool Tabs) */
    #FileDropArea, QFrame#dropZone {{
        border: 1.5px dashed {c["border_light"]};
        border-radius: 14px;
        background-color: {c["bg_card"]};
    }}

    #FileDropArea:hover, #FileDropArea[dragActive="true"],
    QFrame#dropZone:hover, QFrame#dropZone[dragActive="true"] {{
        border: 2px dashed {c["accent"]};
        background-color: {c["accent_subtle"]};
    }}

    #FileDropArea QLabel, QFrame#dropZone QLabel {{
        border: none;
        background: transparent;
    }}

    /* Scroll Wells */
    #previewScroll, #removerScroll, #thumbnailScroll {{
        background-color: {c["bg_well"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
    }}

    /* GroupBoxes */
    QGroupBox {{
        background-color: transparent;
        border: 1px solid {c["border"]};
        border-radius: 10px;
        margin-top: 12px;
        padding: 12px 12px 10px 12px;
        font-weight: 600;
        color: {c["text_secondary"]};
    }}

    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 12px;
        padding: 0 6px;
        color: {c["text_muted"]};
        font-size: 11.5px;
        background-color: transparent;
    }}

    /* Toolbars */
    QToolBar {{
        background-color: {c["bg_header"]};
        border: none;
        border-bottom: 1px solid {c["border"]};
        padding: 4px 10px;
        spacing: 6px;
    }}

    QToolBar::separator {{
        background-color: {c["border"]};
        width: 1px;
        margin: 4px 6px;
    }}

    /* Splitter Handle */
    QSplitter::handle {{
        background-color: transparent;
    }}
    QSplitter::handle:hover {{
        background-color: {c["border_light"]};
        border-radius: 2px;
    }}

    /* Pill Search Bar */
    QLineEdit#searchBar {{
        background-color: {c["bg_well"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border"]};
        border-radius: 17px;
        padding: 6px 14px;
        font-size: 12px;
    }}

    QLineEdit#searchBar:focus {{
        border: 1.5px solid {c["border_focus"]};
        background-color: {c["bg_card"]};
    }}

    /* Modern Rounded Buttons */
    QPushButton {{
        background-color: {c["bg_card"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border_light"]};
        border-radius: 8px;
        padding: 6px 14px;
        font-weight: 500;
        min-height: 18px;
    }}

    QPushButton:hover {{
        background-color: {c["bg_well"]};
        border: 1px solid {c["border_light"]};
    }}

    QPushButton:pressed {{
        background-color: {c["border"]};
    }}

    QPushButton:disabled {{
        background-color: {c["bg_well"]};
        color: {c["text_muted"]};
        border: 1px solid {c["border"]};
    }}

    /* Accent / Primary Buttons (Apple Blue) */
    QPushButton[variant="accent"], QPushButton[class="primaryButton"] {{
        background-color: {c["accent"]};
        color: #ffffff;
        border: 1px solid {c["accent"]};
        border-radius: 8px;
        font-weight: 600;
    }}

    QPushButton[variant="accent"]:hover, QPushButton[class="primaryButton"]:hover {{
        background-color: {c["accent_hover"]};
        border: 1px solid {c["accent_hover"]};
    }}

    QPushButton[variant="accent"]:pressed, QPushButton[class="primaryButton"]:pressed {{
        background-color: {c["accent_pressed"]};
        border: 1px solid {c["accent_pressed"]};
    }}

    QPushButton[class="successButton"] {{
        background-color: #059669;
        color: #ffffff;
        border: none;
        border-radius: 8px;
        font-weight: 600;
    }}

    QPushButton[class="successButton"]:hover {{
        background-color: #047857;
    }}

    QPushButton[class="dangerButton"] {{
        background-color: rgba(239, 68, 68, 0.12);
        color: {c["danger"]};
        border: 1px solid rgba(239, 68, 68, 0.35);
        border-radius: 8px;
        font-weight: 600;
    }}

    /* Subdued / Flat Buttons */
    QPushButton[variant="flat"] {{
        background-color: transparent;
        border: none;
        border-radius: 7px;
        color: {c["text_secondary"]};
        padding: 6px 14px;
    }}

    QPushButton[variant="flat"]:hover {{
        background-color: {c["bg_well"]};
        color: {c["text_primary"]};
    }}

    /* Sidebar Navigation Pill Buttons */
    QPushButton[nav="true"] {{
        background-color: transparent;
        border: none;
        border-left: 3px solid transparent;
        border-radius: 8px;
        padding: 9px 12px;
        text-align: left;
        font-size: 13px;
        font-weight: 500;
        color: {c["text_secondary"]};
        margin: 1px 4px;
    }}

    QPushButton[nav="true"]:hover {{
        background-color: {c["accent_subtle"]};
        color: {c["text_primary"]};
    }}

    QPushButton[nav="true"]:checked, QPushButton[nav="true"][active="true"] {{
        background-color: {c["accent_subtle"]};
        color: {c["accent_fluent"]};
        font-weight: 600;
        border-left: 3px solid {c["accent_fluent"]};
    }}

    /* Input Fields with Focus Ring */
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background-color: {c["bg_input"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border_light"]};
        border-radius: 8px;
        padding: 6px 10px;
        selection-background-color: {c["accent"]};
        selection-color: #ffffff;
    }}

    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 1.5px solid {c["border_focus"]};
    }}

    QComboBox::drop-down {{
        border: none;
        padding-right: 10px;
    }}

    QComboBox QAbstractItemView {{
        background-color: {c["bg_card"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        selection-background-color: {c["accent_subtle"]};
        selection-color: {c["text_primary"]};
        padding: 6px;
    }}

    /* Sleek Scrollbars */
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px 0px;
    }}

    QScrollBar::handle:vertical {{
        background: {c["border_light"]};
        border-radius: 4px;
        min-height: 28px;
    }}

    QScrollBar::handle:vertical:hover {{
        background: {c["text_muted"]};
    }}

    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 0px 2px;
    }}

    QScrollBar::handle:horizontal {{
        background: {c["border_light"]};
        border-radius: 4px;
        min-width: 28px;
    }}

    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
    }}

    /* Rounded Tables & Lists */
    QTableWidget, QTableView, QListWidget {{
        background-color: {c["bg_card"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
        gridline-color: {c["border"]};
        selection-background-color: {c["accent_subtle"]};
        selection-color: {c["text_primary"]};
    }}

    QTableWidget::item, QTableView::item {{
        padding: 4px 8px;
        border-bottom: 1px solid {c["border"]};
    }}

    QHeaderView::section {{
        background-color: {c["bg_well"]};
        color: {c["text_secondary"]};
        padding: 6px 12px;
        min-height: 26px;
        border: none;
        border-bottom: 1px solid {c["border"]};
        font-weight: 600;
        font-size: 12px;
    }}

    /* Rounded Progress Capsule */
    QProgressBar {{
        background-color: {c["bg_well"]};
        border: 1px solid {c["border"]};
        border-radius: 6px;
        text-align: center;
        height: 12px;
        font-size: 10px;
        color: {c["text_secondary"]};
    }}

    QProgressBar::chunk {{
        background-color: {c["accent_fluent"]};
        border-radius: 5px;
    }}

    /* Tab Widget */
    QTabWidget::pane {{
        border: 1px solid {c["border"]};
        border-radius: 12px;
        background-color: {c["bg_card"]};
        top: -1px;
    }}

    QTabBar::tab {{
        background-color: {c["bg_well"]};
        color: {c["text_secondary"]};
        padding: 8px 16px;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        margin-right: 3px;
        font-weight: 500;
    }}

    QTabBar::tab:selected {{
        background-color: {c["bg_card"]};
        color: {c["text_primary"]};
        font-weight: 600;
        border: 1px solid {c["border"]};
        border-bottom: 2px solid {c["accent_fluent"]};
    }}

    QTabBar::tab:hover:!selected {{
        background-color: {c["bg_card_hover"]};
    }}

    /* Tooltips */
    QToolTip {{
        background-color: {c["bg_card"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border_light"]};
        border-radius: 7px;
        padding: 6px 10px;
        font-size: 12px;
    }}

    /* Checkbox & Radio Buttons */
    QCheckBox, QRadioButton {{
        spacing: 8px;
        color: {c["text_primary"]};
    }}

    QCheckBox::indicator, QRadioButton::indicator {{
        width: 18px;
        height: 18px;
        border-radius: 5px;
        border: 1px solid {c["border_light"]};
        background: {c["bg_input"]};
    }}

    QRadioButton::indicator {{
        border-radius: 9px;
    }}

    QCheckBox::indicator:hover, QRadioButton::indicator:hover {{
        border: 1px solid {c["border_focus"]};
    }}

    QCheckBox::indicator:checked {{
        background-color: {c["accent"]};
        border: 1px solid {c["accent"]};
        {check_rule}
    }}

    QRadioButton::indicator:checked {{
        background: qradialgradient(
            cx:0.5, cy:0.5, radius:0.48, fx:0.5, fy:0.5,
            stop:0 #ffffff, stop:0.42 #ffffff,
            stop:0.5 {c["accent"]}, stop:1 {c["accent"]}
        );
        border: 1px solid {c["accent"]};
    }}
    """


def apply_theme(app: QApplication, mode: ThemeMode = "dark") -> None:
    """Apply the styled QSS stylesheet and Qt palette to the application."""
    c = DARK_PALETTE if mode == "dark" else LIGHT_PALETTE
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(c["bg_main"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(c["text_primary"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(c["bg_input"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(c["bg_well"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(c["text_primary"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(c["bg_card"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(c["text_primary"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(c["accent"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)

    qss = generate_qss(mode)
    app.setStyleSheet(qss)
