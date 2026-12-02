"""
Unit tests for DocuTools SQLite database layer.
"""

import tempfile
from pathlib import Path
from docutools.core.database import Database


def test_database_settings():
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = Path(tmp_dir) / "test.db"
        db = Database(db_file)

        # Test default
        assert db.get_setting("theme") == "dark"

        # Update setting
        db.set_setting("theme", "light")
        assert db.get_setting("theme") == "light"

        # Complex setting (dict)
        db.set_setting("custom_config", {"a": 1, "b": "hello"})
        assert db.get_setting("custom_config") == {"a": 1, "b": "hello"}


def test_database_recent_files():
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = Path(tmp_dir) / "test.db"
        db = Database(db_file)

        # Create dummy file
        test_file = Path(tmp_dir) / "sample.pdf"
        test_file.write_text("dummy content")

        db.add_recent_file(test_file, file_type="pdf")
        recents = db.get_recent_files()
        assert len(recents) == 1
        assert recents[0]["file_name"] == "sample.pdf"
        assert recents[0]["file_type"] == "pdf"


def test_database_history():
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = Path(tmp_dir) / "test.db"
        db = Database(db_file)

        op_id = db.log_operation(
            module="PDF Manager",
            action="Merge",
            output_file="out.pdf",
            initial_size=5000,
            final_size=4000,
            status="success"
        )
        assert op_id > 0

        history = db.get_history()
        assert len(history) == 1
        assert history[0]["module"] == "PDF Manager"
        assert history[0]["action"] == "Merge"
        assert history[0]["status"] == "success"


def test_history_manager_accepts_optional_file_type_and_videos(tmp_path):
    from app.database.database import Database as AppDB
    from app.database.history import HistoryManager

    app_db = AppDB(tmp_path / "app.db")
    mgr = HistoryManager(app_db)

    webm_file = tmp_path / "movie.webm"
    webm_file.write_bytes(b"1234")
    mgr.add_recent_file(webm_file)
    recents = mgr.get_recent_files(limit=5)
    assert len(recents) == 1
    assert recents[0].file_type == "video"

    pdf_file = tmp_path / "doc.pdf"
    pdf_file.write_bytes(b"%PDF-1.4\n")
    mgr.add_recent_file(pdf_file, "pdf")
    recents = mgr.get_recent_files(limit=5)
    assert len(recents) == 2
