"""1-Click Sign & Verify tab mixin for PDFManagerView."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from docutools.core.pdf_engine import PDFEngine
from docutools.ui.components.digital_signature_dialog import DigitalSignatureDialog
from docutools.ui.components.drop_zone import DropZone
from docutools.workers.task_worker import TaskWorker


class SigningTabMixin:
    """1-click PDF signing and tamper verification tab."""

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
        layout.setSpacing(16)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        # ── SECTION 1: SIGN ──────────────────────────────────────────────────
        sign_card = QFrame()
        sign_card.setObjectName("paneSign")
        sign_card.setMaximumWidth(880)
        sign_layout = QVBoxLayout(sign_card)
        sign_layout.setContentsMargins(20, 16, 20, 16)
        sign_layout.setSpacing(10)

        lbl_sign_title = QLabel("✍️  Sign & Export a Verified PDF")
        lbl_sign_title.setStyleSheet("font-size: 15.5px; font-weight: 700;")
        sign_layout.addWidget(lbl_sign_title)

        lbl_sign_hint = QLabel("Drop any PDF below and save a signed, verified copy right away — no setup or certificate needed.")
        lbl_sign_hint.setStyleSheet("color: #6e6e73; font-size: 12px;")
        lbl_sign_hint.setWordWrap(True)
        sign_layout.addWidget(lbl_sign_hint)

        self.sign_drop_zone = DropZone(
            title="Drop PDF here to Sign & Export Verified PDF",
            subtitle="Signs automatically on drop — or pick a file below",
            file_filter="PDF Documents (*.pdf)",
            multi_select=False,
            compact=True,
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
        verify_card.setMaximumWidth(880)
        verify_layout = QVBoxLayout(verify_card)
        verify_layout.setContentsMargins(22, 18, 22, 18)
        verify_layout.setSpacing(12)

        v_title_row = QHBoxLayout()
        lbl_verify_title = QLabel("🔍  Check if a PDF is Signed & Untouched")
        lbl_verify_title.setStyleSheet("font-size: 16px; font-weight: 700;")
        v_title_row.addWidget(lbl_verify_title, stretch=1)

        self.lbl_tab_net_status = QLabel("🟡 Checking certificate mode…")
        self.lbl_tab_net_status.setStyleSheet("color: #6e6e73; font-size: 11px; font-weight: 600;")
        v_title_row.addWidget(self.lbl_tab_net_status)
        net_timer = QTimer(self)
        net_timer.setSingleShot(True)
        net_timer.timeout.connect(self._update_tab_network_status)
        net_timer.start(80)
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
        self.table_tab_signatures.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_tab_signatures.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table_tab_signatures.setShowGrid(False)
        self.table_tab_signatures.setMinimumHeight(110)
        self.table_tab_signatures.setMaximumHeight(160)
        verify_layout.addWidget(self.table_tab_signatures)

        layout.addWidget(verify_card)
        layout.addStretch()
        scroll.setWidget(inner)

    def _open_digital_signature_suite(self) -> None:
        dialog = DigitalSignatureDialog(
            parent=self,
            initial_pdf_path=self._get_first_doc_path(),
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
        dialog.tabs.setCurrentIndex(2)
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
            out_file,
        )
        self.txt_tab_verify_file.setText(out_file)
        self._execute_tab_verify()

    def _on_signature_applied_from_dialog(self, out_path: str) -> None:
        self.db.add_recent_file(out_path, file_type="pdf")
        self.txt_tab_verify_file.setText(out_path)
        self.show_output_preview(out_path)
        self._execute_tab_verify()
