"""Modular sub-tab mixins for PDFManagerView."""

from docutools.ui.views.pdf_tools.compress_tab import CompressTabMixin
from docutools.ui.views.pdf_tools.editor_tab import EditorTabMixin
from docutools.ui.views.pdf_tools.protect_tab import ProtectTabMixin
from docutools.ui.views.pdf_tools.remover_tab import RemoverTabMixin
from docutools.ui.views.pdf_tools.signing_tab import SigningTabMixin
from docutools.ui.views.pdf_tools.split_tab import SplitTabMixin
from docutools.ui.views.pdf_tools.studio_tab import StudioTabMixin

__all__ = [
    "StudioTabMixin",
    "RemoverTabMixin",
    "SplitTabMixin",
    "CompressTabMixin",
    "ProtectTabMixin",
    "SigningTabMixin",
    "EditorTabMixin",
]
