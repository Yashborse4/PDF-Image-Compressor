"""Settings and preferences view for DocuTools with plain-English options."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.core.settings import Settings


class SettingsView(QWidget):
    """View to view and modify user preferences with immediate live updates."""

    theme_changed = Signal(str)  # 'dark' or 'light'
    settings_changed = Signal(str, object)  # (setting_key, new_value)

    _PRESET_KEYS = ["recommended", "lossless", "high"]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = Settings.get_instance()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        title = QLabel("Settings & Preferences")
        title.setFont(QFont("Segoe UI Variable Display", 19, QFont.Weight.Bold))
        layout.addWidget(title)

        sub = QLabel("Changes take effect right away across the entire app.")
        sub.setProperty("class", "subheading")
        layout.addWidget(sub)

        # Settings Form Card
        form_card = QFrame()
        form_card.setProperty("card", "true")
        form_layout = QGridLayout(form_card)
        form_layout.setContentsMargins(22, 22, 22, 22)
        form_layout.setSpacing(16)

        row = 0

        # Theme
        theme_lbl = QLabel("Appearance:")
        theme_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Medium))
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Dark Mode", "Light Mode"])
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        form_layout.addWidget(theme_lbl, row, 0)
        form_layout.addWidget(self.theme_combo, row, 1)
        row += 1

        # Default Save Folder
        out_lbl = QLabel("Default Save Folder:")
        out_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Medium))
        out_row = QHBoxLayout()
        self.out_input = QLineEdit()
        self.out_input.setReadOnly(True)
        browse_btn = QPushButton("Choose Folder…")
        browse_btn.clicked.connect(self._browse_output_dir)
        out_row.addWidget(self.out_input)
        out_row.addWidget(browse_btn)
        form_layout.addWidget(out_lbl, row, 0)
        form_layout.addLayout(out_row, row, 1)
        row += 1

        # Open Output Folder
        self.open_folder_chk = QCheckBox("Open output folder automatically after saving a file")
        self.open_folder_chk.stateChanged.connect(self._on_open_folder_changed)
        form_layout.addWidget(self.open_folder_chk, row, 0, 1, 2)
        row += 1

        # Default PDF Shrink Level
        pdf_preset_lbl = QLabel("Default PDF Shrink Level:")
        pdf_preset_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Medium))
        self.pdf_preset_combo = QComboBox()
        self.pdf_preset_combo.addItems([
            "Balanced (Recommended — Smaller file, crisp text)",
            "Light Shrink (Keep highest image quality)",
            "Smallest Size (Best for email & uploads)",
        ])
        self.pdf_preset_combo.currentIndexChanged.connect(self._on_pdf_preset_changed)
        form_layout.addWidget(pdf_preset_lbl, row, 0)
        form_layout.addWidget(self.pdf_preset_combo, row, 1)
        row += 1

        # Default Image Quality
        img_q_lbl = QLabel("Default Image Quality (10–100%):")
        img_q_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Medium))
        self.img_q_spin = QSpinBox()
        self.img_q_spin.setRange(10, 100)
        self.img_q_spin.setSuffix("%")
        self.img_q_spin.valueChanged.connect(self._on_img_quality_changed)
        form_layout.addWidget(img_q_lbl, row, 0)
        form_layout.addWidget(self.img_q_spin, row, 1)
        row += 1

        layout.addWidget(form_card)

        actions_layout = QHBoxLayout()
        reset_btn = QPushButton("Reset to Defaults")
        reset_btn.setProperty("variant", "flat")
        reset_btn.clicked.connect(self._reset_defaults)
        actions_layout.addWidget(reset_btn)
        actions_layout.addStretch()

        layout.addLayout(actions_layout)
        layout.addStretch()

        self.sync_from_settings()

    def sync_from_settings(self) -> None:
        """Synchronize all UI controls with persisted Settings without emitting redundant signals."""
        widgets = (
            self.theme_combo,
            self.open_folder_chk,
            self.pdf_preset_combo,
            self.img_q_spin,
        )
        for w in widgets:
            w.blockSignals(True)

        current_theme = self.settings.get("theme", "dark")
        self.theme_combo.setCurrentIndex(0 if current_theme == "dark" else 1)

        self.out_input.setText(self.settings.get("default_output_dir", str(Path.home() / "Documents")))
        self.open_folder_chk.setChecked(bool(self.settings.get("open_output_folder_after_process", True)))

        preset = self.settings.get("pdf_compression_preset", "recommended")
        idx = self._PRESET_KEYS.index(preset) if preset in self._PRESET_KEYS else 0
        self.pdf_preset_combo.setCurrentIndex(idx)

        self.img_q_spin.setValue(int(self.settings.get("image_compression_quality", 80)))

        for w in widgets:
            w.blockSignals(False)

    def _browse_output_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Default Save Folder", self.out_input.text())
        if chosen:
            self.out_input.setText(chosen)
            self.settings.set("default_output_dir", chosen)
            self.settings_changed.emit("default_output_dir", chosen)

    def _on_theme_changed(self, index: int) -> None:
        theme = "dark" if index == 0 else "light"
        self.settings.set("theme", theme)
        self.theme_changed.emit(theme)
        self.settings_changed.emit("theme", theme)

    def _on_open_folder_changed(self, state: int) -> None:
        val = bool(state)
        self.settings.set("open_output_folder_after_process", val)
        self.settings_changed.emit("open_output_folder_after_process", val)

    def _on_pdf_preset_changed(self, index: int) -> None:
        preset = self._PRESET_KEYS[index] if 0 <= index < len(self._PRESET_KEYS) else "recommended"
        self.settings.set("pdf_compression_preset", preset)
        self.settings_changed.emit("pdf_compression_preset", preset)

    def _on_img_quality_changed(self, val: int) -> None:
        self.settings.set("image_compression_quality", val)
        self.settings_changed.emit("image_compression_quality", val)

    def _reset_defaults(self) -> None:
        confirm = QMessageBox.question(
            self,
            "Reset Settings",
            "Reset all preferences back to factory defaults?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.settings.reset_to_defaults()
            self.sync_from_settings()
            default_dir = self.settings.get("default_output_dir")
            self.theme_changed.emit(self.settings.get("theme", "dark"))
            self.settings_changed.emit("default_output_dir", default_dir)
            self.settings_changed.emit("pdf_compression_preset", "recommended")
            self.settings_changed.emit("image_compression_quality", 80)
            self.settings_changed.emit("open_output_folder_after_process", True)
