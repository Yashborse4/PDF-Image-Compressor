"""Lock / Unlock PDF tab mixin for PDFManagerView."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from docutools.core.pdf_engine import PDFEngine
from docutools.workers.task_worker import TaskWorker


class ProtectTabMixin:
    """Lock a PDF with a password or unlock a password-protected PDF."""

    def _build_protect_tab(self) -> None:
        outer = QVBoxLayout(self.tab_protect)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(12)
        splitter.setMaximumWidth(980)

        # --- Left Pane: Lock PDF ---
        card = QFrame()
        card.setObjectName("paneProtect")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 16, 18, 16)
        card_layout.setSpacing(12)

        h_box = QHBoxLayout()
        icon_lbl = QLabel("🔒")
        icon_lbl.setStyleSheet("font-size: 22px;")
        h_box.addWidget(icon_lbl)
        h_text = QVBoxLayout()
        t_lbl = QLabel("Lock PDF with Password")
        t_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #007aff;")
        s_lbl = QLabel("Require a password before anyone can open this PDF.")
        s_lbl.setStyleSheet("color: #6e6e73; font-size: 11.5px;")
        s_lbl.setWordWrap(True)
        h_text.addWidget(t_lbl)
        h_text.addWidget(s_lbl)
        h_box.addLayout(h_text, stretch=1)
        card_layout.addLayout(h_box)

        grp_source = QGroupBox("PDF File")
        lay_source = QHBoxLayout(grp_source)
        self.txt_protect_file = QLineEdit()
        self.txt_protect_file.setPlaceholderText("Choose a PDF to lock...")
        if self._get_first_doc_path():
            self.txt_protect_file.setText(self._get_first_doc_path())
        lay_source.addWidget(self.txt_protect_file, stretch=1)
        btn_browse_prot = QPushButton("Browse…")
        btn_browse_prot.clicked.connect(self._browse_protect_file)
        lay_source.addWidget(btn_browse_prot)
        card_layout.addWidget(grp_source)

        grp_pw = QGroupBox("Set Password")
        lay_pw = QGridLayout(grp_pw)
        lay_pw.setSpacing(8)
        lay_pw.addWidget(QLabel("Password:"), 0, 0)
        self.txt_tab_user_pw = QLineEdit()
        self.txt_tab_user_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_tab_user_pw.setPlaceholderText("Type a password to open this PDF")
        lay_pw.addWidget(self.txt_tab_user_pw, 0, 1)

        self.chk_show_passwords = QCheckBox("Show password")
        self.chk_show_passwords.toggled.connect(self._toggle_show_passwords)
        lay_pw.addWidget(self.chk_show_passwords, 1, 1)
        card_layout.addWidget(grp_pw)

        self.chk_lock_adv = QCheckBox("More permission options (Optional)")
        self.chk_lock_adv.setChecked(False)
        card_layout.addWidget(self.chk_lock_adv)

        self.lock_adv_box = QWidget()
        adv_l = QVBoxLayout(self.lock_adv_box)
        adv_l.setContentsMargins(0, 0, 0, 0)
        adv_l.setSpacing(8)

        row_opw = QHBoxLayout()
        row_opw.addWidget(QLabel("Admin Password:"))
        self.txt_tab_owner_pw = QLineEdit()
        self.txt_tab_owner_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_tab_owner_pw.setPlaceholderText("Optional")
        row_opw.addWidget(self.txt_tab_owner_pw, stretch=1)
        adv_l.addLayout(row_opw)

        self.chk_tab_allow_print = QCheckBox("Allow printing")
        self.chk_tab_allow_print.setChecked(True)
        self.chk_tab_allow_copy = QCheckBox("Allow copying text")
        self.chk_tab_allow_copy.setChecked(False)
        adv_l.addWidget(self.chk_tab_allow_print)
        adv_l.addWidget(self.chk_tab_allow_copy)

        row_p_out = QHBoxLayout()
        row_p_out.addWidget(QLabel("Save As:"))
        self.txt_protect_out = QLineEdit()
        self.txt_protect_out.setPlaceholderText("Ask me when saving")
        row_p_out.addWidget(self.txt_protect_out, stretch=1)
        btn_browse_out = QPushButton("Choose…")
        btn_browse_out.clicked.connect(self._browse_protect_out)
        row_p_out.addWidget(btn_browse_out)
        adv_l.addLayout(row_p_out)

        self.lock_adv_box.hide()
        self.chk_lock_adv.toggled.connect(self.lock_adv_box.setVisible)
        card_layout.addWidget(self.lock_adv_box)

        card_layout.addStretch()

        btn_run_protect = QPushButton("🔒 Lock & Save PDF...")
        btn_run_protect.setProperty("class", "primaryButton")
        btn_run_protect.setMinimumHeight(42)
        btn_run_protect.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_run_protect.setStyleSheet("font-size: 13.5px; font-weight: 700;")
        btn_run_protect.clicked.connect(self._execute_protect_tab)
        card_layout.addWidget(btn_run_protect)
        splitter.addWidget(card)

        # --- Right Pane: Unlock PDF ---
        unprot_card = QFrame()
        unprot_card.setObjectName("paneUnprotect")
        unprot_layout = QVBoxLayout(unprot_card)
        unprot_layout.setContentsMargins(18, 16, 18, 16)
        unprot_layout.setSpacing(12)

        uh_box = QHBoxLayout()
        u_icon = QLabel("🔓")
        u_icon.setStyleSheet("font-size: 22px;")
        uh_box.addWidget(u_icon)
        uh_text = QVBoxLayout()
        ut_lbl = QLabel("Unlock PDF (Remove Password)")
        ut_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #059669;")
        us_lbl = QLabel("Save an unlocked copy that opens without asking for a password.")
        us_lbl.setStyleSheet("color: #6e6e73; font-size: 11.5px;")
        us_lbl.setWordWrap(True)
        uh_text.addWidget(ut_lbl)
        uh_text.addWidget(us_lbl)
        uh_box.addLayout(uh_text, stretch=1)
        unprot_layout.addLayout(uh_box)

        grp_u_src = QGroupBox("Locked PDF File")
        lay_u_src = QHBoxLayout(grp_u_src)
        self.txt_unprotect_file = QLineEdit()
        self.txt_unprotect_file.setPlaceholderText("Choose a locked PDF...")
        if self._get_first_doc_path():
            self.txt_unprotect_file.setText(self._get_first_doc_path())
        lay_u_src.addWidget(self.txt_unprotect_file, stretch=1)
        btn_u_src = QPushButton("Browse…")
        btn_u_src.clicked.connect(self._browse_unprotect_file)
        lay_u_src.addWidget(btn_u_src)
        unprot_layout.addWidget(grp_u_src)

        grp_u_pw = QGroupBox("Current Password")
        lay_u_pw = QGridLayout(grp_u_pw)
        lay_u_pw.setSpacing(8)
        lay_u_pw.addWidget(QLabel("Password:"), 0, 0)
        self.txt_unprotect_pw = QLineEdit()
        self.txt_unprotect_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_unprotect_pw.setPlaceholderText("Enter password (or leave blank if restriction-only)")
        lay_u_pw.addWidget(self.txt_unprotect_pw, 0, 1)

        self.chk_show_unprotect_pw = QCheckBox("Show password")
        self.chk_show_unprotect_pw.toggled.connect(
            lambda show: self.txt_unprotect_pw.setEchoMode(QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password)
        )
        lay_u_pw.addWidget(self.chk_show_unprotect_pw, 1, 1)
        unprot_layout.addWidget(grp_u_pw)

        self.chk_unlock_adv = QCheckBox("Custom save location (Optional)")
        self.chk_unlock_adv.setChecked(False)
        unprot_layout.addWidget(self.chk_unlock_adv)

        self.txt_unprotect_out = QLineEdit()
        self.txt_unprotect_out.setPlaceholderText("Ask me when saving")
        self.txt_unprotect_out.hide()
        self.chk_unlock_adv.toggled.connect(self.txt_unprotect_out.setVisible)
        unprot_layout.addWidget(self.txt_unprotect_out)

        unprot_layout.addStretch()

        btn_run_unprotect = QPushButton("🔓 Unlock & Save PDF...")
        btn_run_unprotect.setProperty("class", "successButton")
        btn_run_unprotect.setMinimumHeight(42)
        btn_run_unprotect.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_run_unprotect.setStyleSheet("font-size: 13.5px; font-weight: 700;")
        btn_run_unprotect.clicked.connect(self._execute_unprotect_tab)
        unprot_layout.addWidget(btn_run_unprotect)
        splitter.addWidget(unprot_card)

        layout.addWidget(splitter, stretch=1)
        scroll.setWidget(inner)

    def _browse_protect_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Select PDF to Lock", "", "PDF Files (*.pdf)")
        if file_path:
            self.txt_protect_file.setText(file_path)
            self.show_input_preview(file_path)

    def _browse_protect_out(self) -> None:
        initial = self.txt_protect_out.text() or ""
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Protected PDF As", initial, "PDF Files (*.pdf)")
        if file_path:
            self.txt_protect_out.setText(file_path)

    def _toggle_show_passwords(self, show: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password
        self.txt_tab_user_pw.setEchoMode(mode)
        self.txt_tab_owner_pw.setEchoMode(mode)

    def _execute_protect_tab(self) -> None:
        src = self.txt_protect_file.text().strip()
        if not src or not Path(src).is_file():
            QMessageBox.warning(self, "Invalid File", "Please select a valid PDF file to protect.")
            return

        user_pw = self.txt_tab_user_pw.text()
        owner_pw = self.txt_tab_owner_pw.text() or user_pw
        if not user_pw and not owner_pw:
            QMessageBox.warning(self, "Missing Password", "Please specify at least a password to open the PDF.")
            return

        out = self.txt_protect_out.text().strip()
        if not out:
            src_p = Path(src)
            default_out = str(src_p.parent / f"{src_p.stem}_protected.pdf")
            out, _ = QFileDialog.getSaveFileName(self, "Save Protected PDF As", default_out, "PDF Files (*.pdf)")
            if not out:
                return
            self.txt_protect_out.setText(out)

        allow_print = self.chk_tab_allow_print.isChecked()
        allow_copy = self.chk_tab_allow_copy.isChecked()

        self.progress_card.start_task(f"Locking {Path(src).name}...")

        def _worker_task(progress_callback=None):
            return PDFEngine.protect_pdf(
                file_path=src,
                output_path=out,
                user_password=user_pw,
                owner_password=owner_pw,
                allow_printing=allow_print,
                allow_copying=allow_copy,
                progress_callback=progress_callback,
            )

        def _on_success(res):
            self.progress_card.complete_task("PDF locked cleanly!")
            self.db.log_operation(
                module="PDF Tools",
                action="Lock PDF",
                input_summary=Path(src).name,
                output_file=out,
                status="success",
            )
            self.db.add_recent_file(out, file_type="pdf")
            self.show_output_preview(out, password=user_pw)
            QMessageBox.information(
                self,
                "PDF Locked",
                f"Your PDF is now password-protected.\n\nSaved to: {out}",
            )

        def _on_error(err):
            self.progress_card.fail_task(str(err))
            QMessageBox.critical(self, "Could Not Lock PDF", f"Could not lock PDF:\n{err}")

        worker = TaskWorker(_worker_task)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(_on_success)
        worker.signals.error.connect(lambda err, tb: _on_error(err))
        self.thread_pool.start(worker)

    def _browse_unprotect_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Select Protected PDF", "", "PDF Files (*.pdf)")
        if file_path:
            self.txt_unprotect_file.setText(file_path)

    def _browse_unprotect_out(self) -> None:
        initial = self.txt_unprotect_out.text() or ""
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Unlocked PDF As", initial, "PDF Files (*.pdf)")
        if file_path:
            self.txt_unprotect_out.setText(file_path)

    def _execute_unprotect_tab(self) -> None:
        src = self.txt_unprotect_file.text().strip()
        if not src or not Path(src).is_file():
            QMessageBox.warning(self, "Invalid File", "Please select a valid protected PDF file.")
            return

        password = self.txt_unprotect_pw.text()
        out = self.txt_unprotect_out.text().strip()
        if not out:
            src_p = Path(src)
            default_out = str(src_p.parent / f"{src_p.stem}_unlocked.pdf")
            out, _ = QFileDialog.getSaveFileName(self, "Save Unlocked PDF As", default_out, "PDF Files (*.pdf)")
            if not out:
                return
            self.txt_unprotect_out.setText(out)

        self.progress_card.start_task(f"Removing password from {Path(src).name}...")

        def _on_success(res: str) -> None:
            self.progress_card.complete_task("PDF password removed!")
            self.db.log_operation(
                module="PDF Tools",
                action="Remove PDF Password",
                input_summary=Path(src).name,
                output_file=res,
                status="success",
            )
            QMessageBox.information(
                self,
                "Password Removed",
                f"PDF unlocked successfully!\n\nSaved to: {res}",
            )
            self.show_output_preview(res)

        def _on_error(err: str, tb: str) -> None:
            self.progress_card.fail_task(str(err))
            QMessageBox.critical(self, "Unlock Failed", f"Could not remove PDF password:\n{err}")

        worker = TaskWorker(PDFEngine.remove_password, src, out, password)
        worker.signals.progress.connect(self.progress_card.update_progress)
        worker.signals.finished.connect(_on_success)
        worker.signals.error.connect(_on_error)
        self.thread_pool.start(worker)
