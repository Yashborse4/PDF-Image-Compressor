# DocuTools Architecture

DocuTools is structured into four clean layers with clear dependency boundaries:

```text
app/                  -> Application shell, theming, settings, navigation, main window
docutools/ui/         -> PySide6 views, reusable components, and PDF tools tab mixins
docutools/core/       -> Headless document engines (PDF, conversion, compression, OCR, validation)
src/pdfcore & pdfapp/ -> Embedded interactive PDF viewer, editor, annotations, and signing backend
```

---

## 1. Application Shell (`app/`)

- `app/main_window.py` — Top-level `MainWindow`, frameless/custom title bar, sidebar navigation, global keyboard shortcuts, and drag-and-drop routing.
- `app/theme/` — Material/dark/light QSS theme engine, palette tokens, and dynamic theme switching.
- `app/config/` — Persistent user settings (`AppSettings`), preferences, and configuration defaults.
- `app/widgets/` — Shell-level reusable chrome widgets (e.g., sidebar, title bar, status indicators).

## 2. UI Views & Components (`docutools/ui/`)

- `docutools/ui/views/pdf_manager_view.py` — Thin coordinator (`PDFManagerView`) managing shared document queue state (`loaded_documents`, `pages_data`, `_undo_stack`), mode ribbon, scrollable live preview pane, and file import/undo/feedback flows.
- `docutools/ui/views/pdf_tools/` — Single-responsibility tab mixins composed by `PDFManagerView`:
  - `studio_tab.py` (`StudioTabMixin`) — Merge, Reorder, Rotate & mixed PDF/image queue assembly.
  - `remover_tab.py` (`RemoverTabMixin`) — Visual Page Remover with undoable deletion.
  - `split_tab.py` (`SplitTabMixin`) — Split by page ranges or fixed chunk sizes.
  - `compress_tab.py` (`CompressTabMixin`) — PDF size optimization.
  - `protect_tab.py` (`ProtectTabMixin`) — Password protection and unlocking.
  - `signing_tab.py` (`SigningTabMixin`) — 1-click digital signing and signature verification.
  - `editor_tab.py` (`EditorTabMixin`) — Text redaction and watermark stamping.
- `docutools/ui/views/converter_view.py`, `image_view.py`, `ocr_view.py`, `settings_view.py` — Dedicated feature views.
- `docutools/ui/components/` — Reusable UI primitives (`DropZone`, `PageThumbnailWidget`, `PDFPreviewWidget`, `ToastManager`, `ProgressOverlay`, `CheckMark` / custom controls).

## 3. Headless Core Engines (`docutools/core/`)

All business logic in `docutools/core/` is UI-independent and testable headless:

- `docutools/core/pdf_engine.py` — Backwards-compatible `PDFEngine` facade delegating to modular domain services under `docutools/core/pdf/`:
  - `docutools/core/pdf/rendering.py` — Document loading (PDF + image-to-PDF), metadata, thumbnail & high-res rendering.
  - `docutools/core/pdf/assembly.py` — Assembly, merging, splitting (ranges/pages/chunks), extraction, rotation, and compression.
  - `docutools/core/pdf/security.py` — Encryption, decryption, and encryption inspection.
  - `docutools/core/pdf/editing.py` — Annotations, watermarks, text search, redaction, and page content insertion.
  - `docutools/core/pdf/signing_service.py` — Digital signing, certificate generation, signature verification, and stripping.
- `docutools/core/conversion_engine.py` — Format conversion (PDF <-> Word/Images/Video facade).
- `docutools/core/video_engine.py` — FFmpeg-backed video transcoding (WebM, MP4, MKV, AVI, MOV, GIF, MP3, WAV).
- `docutools/core/image_engine.py` — Image resizing, format conversion, and optimization.
- `docutools/core/ocr_engine.py` — Tesseract OCR extraction.
- `docutools/core/validator.py` — Extension validation, file type classification, and size formatting.

## 4. Interactive PDF Core (`src/pdfcore/` & `src/pdfapp/`)

Low-level interactive PDF viewing/editing subsystem (PyMuPDF + pyHanko cryptographic signing + interactive canvas/tools), integrated cleanly into the DocuTools workspace and packaging spec (`DocuTools.spec`).

---

## Packaging & Tests

- **Packaging**: `DocuTools.spec` collects `docutools`, `app`, `pdfcore`, and `pdfapp` submodules dynamically; `scripts/build_docutools.ps1` builds the directory bundle, portable executable, ZIP archive, and WiX MSI installer.
- **Tests**: `tests/` exercises core engines headless and UI views under `QT_QPA_PLATFORM=offscreen`.
