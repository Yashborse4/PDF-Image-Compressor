"""
Adobe-style Signature Builder (Type / Draw / Upload) & 1-Click Sign Dialog.
Generates crisp visual signature PNG stamps and pairs seamlessly with automatic
cryptographic PAdES PDF signing so users never need certificate/password setup.
"""

from __future__ import annotations

import datetime
import os
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from docutools.core.database import Database
from docutools.core.pdf_engine import PDFEngine

_INK_COLORS = [
    ("Navy", "#1e3a8a"),
    ("Black", "#111827"),
    ("Blue", "#2563eb"),
]

_SCRIPT_STYLES = [
    ("Handwritten Script", "segoesc.ttf"),
    ("Clean Cursive", "Inkfree.ttf"),
    ("Brush Script", "BRUSHSCI.TTF"),
    ("Classic Serif", "georgiai.ttf"),
    ("Clean Sans", "segoeui.ttf"),
]


def _resolve_signature_font(font_file: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a script/serif TrueType font cleanly with safe cross-platform fallbacks."""
    fonts_dir = Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts"
    candidates = [
        fonts_dir / font_file,
        fonts_dir / "segoesc.ttf",
        fonts_dir / "Inkfree.ttf",
        fonts_dir / "georgiai.ttf",
        fonts_dir / "segoeui.ttf",
        fonts_dir / "arial.ttf",
    ]
    for cand in candidates:
        if cand.is_file():
            try:
                return ImageFont.truetype(str(cand), size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def get_signature_assets_dir() -> Path:
    """Return persistent storage directory for saved user signature stamps."""
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "DocuTools" / "signatures"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    c = hex_color.lstrip("#")
    if len(c) == 6:
        return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha)
    return (30, 58, 138, alpha)


def render_typed_signature_png(
    name: str,
    out_path: str | Path,
    font_family: str = "segoesc.ttf",
    ink_hex: str = "#1e3a8a",
    include_verified_footer: bool = True,
) -> Path:
    """Render a typed full name into an authentic Adobe-style signature PNG (thread-safe via Pillow)."""
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    clean_name = (name or "").strip() or "Verified Signer"
    w, h = 540, 170
    img = Image.new("RGBA", (w, h), (255, 255, 255, 245))
    draw = ImageDraw.Draw(img)

    ink_rgba = _hex_to_rgba(ink_hex, 255)
    bar_rgba = _hex_to_rgba(ink_hex, 220)

    # Outer rounded border & left accent bar
    draw.rounded_rectangle([1, 1, w - 2, h - 2], radius=10, fill=(255, 255, 255, 245), outline=(203, 213, 225, 220), width=2)
    draw.rounded_rectangle([10, 14, 15, h - 14], radius=2, fill=bar_rgba)

    # Fit handwritten name font cleanly inside stamp box
    pt_size = 46
    font = _resolve_signature_font(font_family, pt_size)
    while pt_size > 20:
        font = _resolve_signature_font(font_family, pt_size)
        bbox = draw.textbbox((0, 0), clean_name, font=font)
        tw = bbox[2] - bbox[0]
        if tw <= w - 58:
            break
        pt_size -= 3

    bbox = draw.textbbox((0, 0), clean_name, font=font)
    th = max(bbox[3] - bbox[1], 1)
    avail_h = h - (56 if include_verified_footer else 24)
    tx = 28
    ty = max(12, int((avail_h - th) / 2) + 8 - bbox[1])
    draw.text((tx, ty), clean_name, font=font, fill=ink_rgba)

    if include_verified_footer:
        date_str = datetime.date.today().strftime("%Y-%m-%d")
        footer_text = f"Digitally Signed & Verified  •  {date_str}"
        sub_font = _resolve_signature_font("segoeuisl.ttf", 14)
        draw.text((28, h - 38), footer_text, font=sub_font, fill=(71, 85, 105, 255))

    img.save(str(dest), format="PNG")
    return dest


def render_drawn_signature_png(
    raw_drawing: QImage,
    out_path: str | Path,
    signer_name: str = "",
    include_verified_footer: bool = True,
) -> Optional[Path]:
    """Composite freehand strokes into a clean framed signature stamp PNG."""
    if raw_drawing.isNull():
        return None

    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    w, h = 540, 170
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(255, 255, 255, 245))

    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    painter.setPen(QPen(QColor(203, 213, 225, 220), 2))
    painter.setBrush(QColor(255, 255, 255, 245))
    painter.drawRoundedRect(QRectF(2, 2, w - 4, h - 4), 10, 10)

    draw_h = h - (48 if include_verified_footer else 16)
    target_rect = QRectF(18, 10, w - 36, draw_h)
    scaled = raw_drawing.scaled(
        int(target_rect.width()),
        int(target_rect.height()),
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    dx = target_rect.x() + (target_rect.width() - scaled.width()) / 2.0
    dy = target_rect.y() + (target_rect.height() - scaled.height()) / 2.0
    painter.drawImage(QPointF(dx, dy), scaled)

    if include_verified_footer:
        date_str = datetime.date.today().strftime("%Y-%m-%d")
        label = f"✓ {signer_name.strip()}  •  Signed {date_str}" if signer_name.strip() else f"✓ Digitally Signed & Verified  •  {date_str}"
        sub_font = QFont("Segoe UI", 10)
        sub_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(sub_font)
        painter.setPen(QColor("#475569"))
        painter.drawText(
            QRectF(18, h - 38, w - 36, 26),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )

    painter.end()
    img.save(str(dest), "PNG")
    return dest


class SignatureCanvas(QFrame):
    """Smooth mouse/stylus freehand drawing canvas for handwritten signatures."""

    strokes_changed = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(110)
        self.setMaximumHeight(140)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setStyleSheet(
            "background-color: #ffffff; border: 1.5px dashed #cbd5e1; border-radius: 8px;"
        )
        self._ink_color = QColor("#1e3a8a")
        self._strokes: List[Tuple[QColor, List[QPointF]]] = []
        self._current_pts: List[QPointF] = []

    def set_ink_color(self, hex_color: str) -> None:
        self._ink_color = QColor(hex_color)

    def clear(self) -> None:
        self._strokes.clear()
        self._current_pts.clear()
        self.update()
        self.strokes_changed.emit()

    def has_strokes(self) -> bool:
        return any(len(pts) >= 2 for _, pts in self._strokes) or len(self._current_pts) >= 2

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._current_pts = [event.position()]
            self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton and self._current_pts:
            self._current_pts.append(event.position())
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._current_pts:
            self._current_pts.append(event.position())
            if len(self._current_pts) >= 2:
                self._strokes.append((QColor(self._ink_color), list(self._current_pts)))
            self._current_pts.clear()
            self.update()
            self.strokes_changed.emit()
        super().mouseReleaseEvent(event)

    def _paint_strokes(self, painter: QPainter) -> None:
        all_strokes = list(self._strokes)
        if len(self._current_pts) >= 2:
            all_strokes.append((self._ink_color, self._current_pts))
        for color, pts in all_strokes:
            pen = QPen(color, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath(pts[0])
            for i in range(1, len(pts)):
                prev = pts[i - 1]
                curr = pts[i]
                mid = QPointF((prev.x() + curr.x()) / 2.0, (prev.y() + curr.y()) / 2.0)
                path.quadTo(prev, mid)
            path.lineTo(pts[-1])
            painter.drawPath(path)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.has_strokes():
            painter.setPen(QColor("#94a3b8"))
            painter.setFont(QFont("Segoe UI", 10))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "✍️ Draw your signature here with your mouse")
        else:
            # Subtle signature guide line
            guide_y = self.height() - 22
            painter.setPen(QPen(QColor("#e2e8f0"), 1, Qt.PenStyle.DashLine))
            painter.drawLine(24, guide_y, self.width() - 24, guide_y)
            self._paint_strokes(painter)
        painter.end()

    def render_strokes_image(self) -> QImage:
        """Export only the ink strokes onto a transparent QImage."""
        img = QImage(max(self.width(), 440), max(self.height(), 120), QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._paint_strokes(painter)
        painter.end()
        return img


class SignatureBuilderWidget(QWidget):
    """Adobe-style Type / Draw / Upload signature builder with live preview & persistence."""

    signature_changed = Signal()

    def __init__(self, db: Optional[Database] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.db = db
        self._ink_hex: str = _INK_COLORS[0][1]
        self._uploaded_path: str = ""
        self._default_stamp_path = get_signature_assets_dir() / "default_signature.png"

        self._init_ui()
        self._restore_saved()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Mode switcher pills + Ink colors
        top_bar = QHBoxLayout()
        top_bar.setSpacing(6)

        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        for idx, label in enumerate(["⌨️ Type Name", "✍️ Draw Signature", "🖼️ Upload Image"]):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("filterPill", "true")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_mode(i))
            self._mode_group.addButton(btn, idx)
            top_bar.addWidget(btn)
            if idx == 0:
                btn.setChecked(True)

        top_bar.addStretch()

        lbl_ink = QLabel("Ink:")
        lbl_ink.setStyleSheet("color: #6e6e73; font-size: 11px; font-weight: 600;")
        top_bar.addWidget(lbl_ink)

        self._ink_group = QButtonGroup(self)
        self._ink_group.setExclusive(True)
        for idx, (cname, hex_c) in enumerate(_INK_COLORS):
            dot = QPushButton()
            dot.setFixedSize(22, 22)
            dot.setCheckable(True)
            dot.setToolTip(cname)
            dot.setCursor(Qt.CursorShape.PointingHandCursor)
            dot.setStyleSheet(
                f"QPushButton {{ background-color: {hex_c}; border: 2px solid transparent; border-radius: 11px; padding: 0; }}"
                f"QPushButton:checked {{ border: 2.5px solid #60cdff; }}"
            )
            dot.clicked.connect(lambda _=False, h=hex_c: self._set_ink(h))
            self._ink_group.addButton(dot, idx)
            top_bar.addWidget(dot)
            if idx == 0:
                dot.setChecked(True)

        layout.addLayout(top_bar)

        # Stacked mode inputs
        self.stack = QStackedWidget()

        # Page 0: Type
        p_type = QWidget()
        tl = QVBoxLayout(p_type)
        tl.setContentsMargins(0, 2, 0, 2)
        tl.setSpacing(6)
        type_row = QHBoxLayout()
        self.txt_typed_name = QLineEdit()
        self.txt_typed_name.setPlaceholderText("Type your full name (e.g. John Doe)...")
        self.txt_typed_name.textChanged.connect(self._on_typed_changed)
        type_row.addWidget(self.txt_typed_name, stretch=2)

        self.combo_script = QComboBox()
        for style_label, _fam in _SCRIPT_STYLES:
            self.combo_script.addItem(style_label)
        self.combo_script.currentIndexChanged.connect(self._on_typed_changed)
        type_row.addWidget(self.combo_script, stretch=1)
        tl.addLayout(type_row)
        self.stack.addWidget(p_type)

        # Page 1: Draw
        p_draw = QWidget()
        dl = QVBoxLayout(p_draw)
        dl.setContentsMargins(0, 2, 0, 2)
        dl.setSpacing(6)
        self.canvas = SignatureCanvas()
        self.canvas.strokes_changed.connect(self._refresh_preview)
        dl.addWidget(self.canvas)
        draw_bar = QHBoxLayout()
        draw_bar.addStretch()
        btn_clear = QPushButton("Clear Drawing")
        btn_clear.clicked.connect(self.canvas.clear)
        draw_bar.addWidget(btn_clear)
        dl.addLayout(draw_bar)
        self.stack.addWidget(p_draw)

        # Page 2: Upload
        p_upload = QWidget()
        ul = QHBoxLayout(p_upload)
        ul.setContentsMargins(0, 4, 0, 4)
        ul.setSpacing(8)
        self.txt_upload_path = QLineEdit()
        self.txt_upload_path.setPlaceholderText("Choose a PNG or JPG image of your handwritten signature...")
        self.txt_upload_path.setReadOnly(True)
        ul.addWidget(self.txt_upload_path, stretch=1)
        btn_up = QPushButton("Browse Image…")
        btn_up.clicked.connect(self._browse_image)
        ul.addWidget(btn_up)
        self.stack.addWidget(p_upload)

        layout.addWidget(self.stack)

        # Live Signature Preview Pill
        preview_box = QFrame()
        preview_box.setStyleSheet(
            "background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 4px;"
        )
        p_lay = QHBoxLayout(preview_box)
        p_lay.setContentsMargins(8, 4, 8, 4)
        self.lbl_preview = QLabel("Default Badge: ✓ Digitally Signed & Verified")
        self.lbl_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_preview.setMinimumHeight(56)
        self.lbl_preview.setMaximumHeight(76)
        self.lbl_preview.setStyleSheet("color: #475569; font-size: 11.5px; border: none; background: transparent;")
        p_lay.addWidget(self.lbl_preview, stretch=1)
        layout.addWidget(preview_box)

    def _restore_saved(self) -> None:
        if self.db is not None:
            saved_name = str(self.db.get_setting("last_signer_name", "") or "").strip()
            if saved_name:
                self.txt_typed_name.setText(saved_name)
        self._refresh_preview()

    def _switch_mode(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        self._refresh_preview()

    def _set_ink(self, hex_color: str) -> None:
        self._ink_hex = hex_color
        self.canvas.set_ink_color(hex_color)
        self._refresh_preview()

    def _on_typed_changed(self) -> None:
        if self.db is not None:
            name = self.txt_typed_name.text().strip()
            self.db.set_setting("last_signer_name", name)
        self._refresh_preview()

    def _browse_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose Signature Image", "", "Images (*.png *.jpg *.jpeg *.bmp)"
        )
        if path:
            self._uploaded_path = path
            self.txt_upload_path.setText(path)
            self._refresh_preview()

    def signer_display_name(self) -> str:
        name = self.txt_typed_name.text().strip()
        return name if name else "DocuTools Verified Signer"

    def current_mode(self) -> int:
        return self.stack.currentIndex()

    def export_signature_png(self, target_path: Optional[str | Path] = None) -> Optional[Path]:
        """Render the current Type / Draw / Upload signature to PNG, or None to use standard verified badge."""
        dest = Path(target_path) if target_path else self._default_stamp_path
        mode = self.current_mode()
        if mode == 0:  # Type
            typed = self.txt_typed_name.text().strip()
            if not typed:
                return None
            idx = self.combo_script.currentIndex()
            fam = _SCRIPT_STYLES[idx][1] if 0 <= idx < len(_SCRIPT_STYLES) else "segoesc.ttf"
            return render_typed_signature_png(typed, dest, font_family=fam, ink_hex=self._ink_hex)
        elif mode == 1:  # Draw
            if not self.canvas.has_strokes():
                return None
            return render_drawn_signature_png(
                self.canvas.render_strokes_image(),
                dest,
                signer_name=self.txt_typed_name.text().strip(),
            )
        elif mode == 2:  # Upload
            if self._uploaded_path and Path(self._uploaded_path).is_file():
                return Path(self._uploaded_path)
            return None
        return None

    def _refresh_preview(self) -> None:
        temp_preview = get_signature_assets_dir() / "_preview_stamp.png"
        png_p = self.export_signature_png(temp_preview)
        if png_p and png_p.is_file():
            px = QPixmap(str(png_p))
            if not px.isNull():
                scaled = px.scaled(280, 68, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                self.lbl_preview.setText("")
                self.lbl_preview.setPixmap(scaled)
                self.signature_changed.emit()
                return
        self.lbl_preview.setPixmap(QPixmap())
        self.lbl_preview.setText("Default Stamp: ✓ Digitally Signed & Verified  (or type/draw above)")
        self.signature_changed.emit()


class EasySignDialog(QDialog):
    """Adobe-style zero-friction signing dialog for interactive PDF placement in Edit PDF."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        visible_signature: bool = True,
        db: Optional[Database] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sign PDF Document")
        self.setMinimumWidth(560)
        self.db = db
        self.visible_signature = visible_signature
        self.result_spec: Optional[dict] = None

        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title = QLabel("✍️ Sign PDF Document" if self.visible_signature else "🔏 Quick Digital Signature")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #007aff;")
        layout.addWidget(title)

        sub = QLabel(
            "Type or draw your signature below — DocuTools automatically adds a cryptographic digital seal."
            if self.visible_signature
            else "Applies an instant cryptographic PAdES seal so any future edits are detected automatically."
        )
        sub.setStyleSheet("color: #6e6e73; font-size: 12px;")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        self.builder = SignatureBuilderWidget(db=self.db, parent=self)
        layout.addWidget(self.builder)

        # Optional custom PKCS#12 toggle
        self.chk_custom_cert = QCheckBox("Use my own certificate file (.p12 / .pfx) — optional")
        self.chk_custom_cert.setChecked(False)
        layout.addWidget(self.chk_custom_cert)

        self.adv_box = QWidget()
        adv_l = QVBoxLayout(self.adv_box)
        adv_l.setContentsMargins(0, 4, 0, 0)
        adv_l.setSpacing(6)
        row_c = QHBoxLayout()
        self.txt_cert = QLineEdit()
        self.txt_cert.setPlaceholderText("Path to .p12 / .pfx certificate...")
        row_c.addWidget(self.txt_cert, stretch=1)
        btn_b = QPushButton("Browse…")
        btn_b.clicked.connect(self._browse_cert)
        row_c.addWidget(btn_b)
        adv_l.addLayout(row_c)

        self.txt_pwd = QLineEdit()
        self.txt_pwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_pwd.setPlaceholderText("Certificate password")
        adv_l.addWidget(self.txt_pwd)

        self.adv_box.hide()
        self.chk_custom_cert.toggled.connect(self.adv_box.setVisible)
        layout.addWidget(self.adv_box)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        self.btn_sign = QPushButton("✍️ Sign & Save PDF…")
        self.btn_sign.setProperty("class", "successButton")
        self.btn_sign.setMinimumHeight(38)
        self.btn_sign.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sign.clicked.connect(self._on_accept)
        btn_row.addWidget(self.btn_sign)
        layout.addLayout(btn_row)

    def _browse_cert(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose Certificate", "", "PKCS#12 (*.p12 *.pfx)")
        if path:
            self.txt_cert.setText(path)

    def _on_accept(self) -> None:
        if self.chk_custom_cert.isChecked():
            cert_path = self.txt_cert.text().strip()
            pwd = self.txt_pwd.text()
            if not cert_path or not Path(cert_path).is_file():
                QMessageBox.warning(self, "Certificate Missing", "Select a valid .p12/.pfx file or uncheck the custom certificate box.")
                return
            try:
                from pdfcore import signing

                signing.load_pkcs12_signer(cert_path, pwd)
            except Exception as exc:
                QMessageBox.warning(self, "Invalid Certificate or Password", f"Could not unlock certificate:\n{exc}")
                return
        else:
            cert_path, pwd = PDFEngine.ensure_default_signing_cert(
                common_name=self.builder.signer_display_name()
            )

        sig_img = None
        if self.visible_signature:
            stamp_dest = get_signature_assets_dir() / "default_signature.png"
            sig_img = self.builder.export_signature_png(stamp_dest)
            if sig_img is None:
                # Guarantee a clean Adobe-style badge even if the user left Name & Draw blank
                sig_img = render_typed_signature_png(
                    self.builder.signer_display_name(),
                    stamp_dest,
                )

        self.result_spec = {
            "cert_path": Path(cert_path),
            "password": pwd,
            "image_path": sig_img,
            "signer_name": self.builder.signer_display_name(),
            "reason": "Verified & Approved",
            "location": None,
        }
        self.accept()
