import os
import subprocess
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication

from docutools.core.conversion_engine import ConversionEngine
from docutools.core.database import Database
from docutools.core.validator import get_file_type, validate_file
from docutools.core.video_engine import VideoEngine
from docutools.ui.views.conversion_view import ConversionView


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _make_sample_mp4(path: Path) -> Path:
    """Generate a tiny 0.5s synthetic MP4 video with audio using bundled FFmpeg."""
    ffmpeg_exe = VideoEngine.get_ffmpeg_executable()
    cmd = [
        ffmpeg_exe,
        "-y",
        "-hide_banner",
        "-loglevel", "error",
        "-f", "lavfi", "-i", "color=c=blue:s=160x120:d=0.5:r=10",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
        "-t", "0.5",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert res.returncode == 0, f"Sample MP4 generation failed: {res.stderr}"
    return path


def test_validator_recognizes_video_formats(tmp_path):
    for ext in (".webm", ".mp4", ".mkv", ".avi", ".mov"):
        sample = tmp_path / f"clip{ext}"
        sample.write_bytes(b"fake video bytes")
        assert get_file_type(sample) == "video"
        ok, _ = validate_file(sample, expected_type="video")
        assert ok is True
        ok_any, _ = validate_file(sample)
        assert ok_any is True


def test_mp4_to_webm_and_roundtrip_conversions(tmp_path):
    src_mp4 = _make_sample_mp4(tmp_path / "sample.mp4")
    out_dir = tmp_path / "converted"

    # MP4 -> WEBM
    webm_out = Path(ConversionEngine.convert_video_format(src_mp4, "WEBM", out_dir))
    assert webm_out.exists()
    assert webm_out.suffix == ".webm"
    assert webm_out.stat().st_size > 0

    # WEBM -> MP4
    mp4_out = Path(ConversionEngine.convert_video_format(webm_out, "MP4", out_dir / "from_webm"))
    assert mp4_out.exists()
    assert mp4_out.suffix == ".mp4"
    assert mp4_out.stat().st_size > 0

    # WEBM -> MKV
    mkv_out = Path(ConversionEngine.convert_video_format(webm_out, "MKV", out_dir / "from_webm"))
    assert mkv_out.exists()
    assert mkv_out.suffix == ".mkv"
    assert mkv_out.stat().st_size > 0

    # WEBM -> GIF
    gif_out = Path(ConversionEngine.convert_video_format(webm_out, "GIF", out_dir / "from_webm"))
    assert gif_out.exists()
    assert gif_out.suffix == ".gif"
    assert gif_out.stat().st_size > 0

    # WEBM -> MP3
    mp3_out = Path(ConversionEngine.convert_video_format(webm_out, "MP3", out_dir / "from_webm"))
    assert mp3_out.exists()
    assert mp3_out.suffix == ".mp3"
    assert mp3_out.stat().st_size > 0


def test_same_format_does_not_overwrite_source(tmp_path):
    src_mp4 = _make_sample_mp4(tmp_path / "clip.mp4")
    out_mp4 = Path(VideoEngine.convert_video(src_mp4, "MP4", tmp_path))
    assert out_mp4.exists()
    assert out_mp4.resolve() != src_mp4.resolve()
    assert out_mp4.name == "clip_converted.mp4"


def test_unsupported_video_target_raises(tmp_path):
    src_mp4 = _make_sample_mp4(tmp_path / "clip.mp4")
    with pytest.raises(ValueError, match="Unsupported target video format"):
        VideoEngine.convert_video(src_mp4, "XYZ", tmp_path)


def test_conversion_view_includes_video_mode_and_webm(qapp, tmp_path):
    db = Database(tmp_path / "test.db")
    pool = QThreadPool()
    view = ConversionView(db, pool)

    view.switch_to_mode("video")
    assert view.combo_mode.currentText() == "Video Format Converter"

    targets = [view.combo_target_fmt.itemText(i) for i in range(view.combo_target_fmt.count())]
    assert "WEBM" in targets
    assert "MP4" in targets
    assert "MKV" in targets
    assert "AVI" in targets
    assert "MOV" in targets
    assert "GIF" in targets
    assert "MP3" in targets
    assert "WAV" in targets

    # Verify changing target format updates existing queue table rows
    sample_file = tmp_path / "demo.mp4"
    sample_file.write_bytes(b"demo")
    view._add_files_to_queue([str(sample_file)])
    assert view.table_queue.item(0, 3).text() == "WEBM"
    view.combo_target_fmt.setCurrentText("MP4")
    assert view.table_queue.item(0, 3).text() == "MP4"


def test_conversion_view_auto_switches_to_video_when_dropping_webm(qapp, tmp_path):
    db = Database(tmp_path / "auto_switch.db")
    pool = QThreadPool()
    view = ConversionView(db, pool)
    assert view.combo_mode.currentIndex() == 0

    clip = tmp_path / "clip.webm"
    clip.write_bytes(b"webm-data")
    view._add_files_to_queue([str(clip)])

    assert view.combo_mode.currentText() == "Video Format Converter"
    assert view.combo_target_fmt.currentText() == "WEBM"
    assert view.table_queue.item(0, 1).text() == "VIDEO"


def test_dashboard_and_main_window_route_webm_videos(qapp, tmp_path):
    from app.ui.dashboard import DashboardView
    from app.ui.main_window import DocuToolsMainWindow

    clip = tmp_path / "sample.webm"
    clip.write_bytes(b"webm")

    dash = DashboardView()
    dash._apply_category_filter("video")
    video_cards = [card for _, card in dash._tool_cards if not card.isHidden()]
    assert len(video_cards) >= 2

    routed = []
    dash.route_files_requested.connect(lambda files, tgt: routed.append((files, tgt)))
    dash._handle_files_dropped([str(clip)])
    assert routed == [([str(clip)], "converter:video")]
    dash.close()

    win = DocuToolsMainWindow()
    win._handle_route_files([str(clip)], "converter:video")
    assert win.stack.currentWidget() == win.pages["converter"]
    assert win.converter_view.combo_mode.currentText() == "Video Format Converter"
    assert str(clip) in win.converter_view.queue_files

    win.search_bar.setText("webm")
    win._on_search_submitted()
    assert win.stack.currentWidget() == win.pages["converter"]
    assert win.converter_view.combo_mode.currentText() == "Video Format Converter"
    win.close()
