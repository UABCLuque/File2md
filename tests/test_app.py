"""Tests that drive the PySide6 window without showing it on screen."""

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QMimeData, QPointF, QSettings, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDropEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import COL_NAME, COL_STATUS, OUTPUT_ROLE, MainWindow  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


def temp_settings(tmp_path) -> QSettings:
    """Settings stored in a temporary file, so tests never touch the real ones."""
    return QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)


@pytest.fixture
def window(qapp, tmp_path):
    w = MainWindow(settings=temp_settings(tmp_path))
    yield w
    wait_until(lambda: not w.is_running)
    w.close()
    w.deleteLater()


def wait_until(condition, timeout=60.0):
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > end:
            raise TimeoutError("condition not met in time")
        QApplication.processEvents()
        time.sleep(0.01)


def make_html(path: Path, heading="Hello") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"<h1>{heading}</h1><p>text</p>", encoding="utf-8")
    return path


def statuses(w):
    return [w.file_list.topLevelItem(i).text(COL_STATUS) for i in range(w.file_list.topLevelItemCount())]


def test_add_files_skips_duplicates_and_folders(window, tmp_path):
    a = make_html(tmp_path / "a.html")
    window.add_files([str(a), str(a), str(tmp_path)])

    assert window.file_list.topLevelItemCount() == 1
    assert "Skipped 1 folder" in window.statusBar().currentMessage()


def test_drop_files_onto_list(window, tmp_path):
    files = [make_html(tmp_path / "one.html"), make_html(tmp_path / "two.html")]
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(f)) for f in files])
    event = QDropEvent(QPointF(10, 10), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)

    window.file_list.dropEvent(event)

    assert window.file_list.topLevelItemCount() == 2


def test_convert_button_needs_files_and_folder(window, tmp_path):
    assert not window.convert_btn.isEnabled()
    window.add_files([str(make_html(tmp_path / "a.html"))])
    assert not window.convert_btn.isEnabled()
    window.set_output_dir(str(tmp_path / "out"))
    assert window.convert_btn.isEnabled()


def test_full_conversion_updates_statuses(window, tmp_path):
    good = make_html(tmp_path / "in" / "good.html")
    clash = make_html(tmp_path / "other" / "good.html", "Second")
    missing = tmp_path / "missing.pdf"
    out = tmp_path / "out"
    window.add_files([str(good), str(missing), str(clash)])
    window.set_output_dir(str(out))

    window.start_conversion()
    assert window.is_running and not window.convert_btn.isEnabled()
    wait_until(lambda: not window.is_running)

    assert statuses(window) == ["Done", "Failed: File not found.", "Done → good (html).md"]
    assert window.progress.value() == 3
    assert "2 converted, 1 failed" in window.statusBar().currentMessage()
    first = window.file_list.topLevelItem(0).data(COL_NAME, OUTPUT_ROLE)
    assert Path(first) == out / "good.md" and Path(first).exists()
    assert window.convert_btn.isEnabled() and window.open_btn.isEnabled()


def test_save_next_to_original_files(window, tmp_path):
    a = make_html(tmp_path / "a" / "one.html")
    b = make_html(tmp_path / "b" / "two.html")
    window.add_files([str(a), str(b)])
    assert not window.convert_btn.isEnabled()  # no output folder yet

    window.next_to_source_check.setChecked(True)
    assert window.convert_btn.isEnabled()
    assert not window.browse_btn.isEnabled()
    assert window.open_btn.isEnabled()

    window.start_conversion()
    wait_until(lambda: not window.is_running)

    assert statuses(window) == ["Done", "Done"]
    assert (tmp_path / "a" / "one.md").exists()
    assert (tmp_path / "b" / "two.md").exists()


def test_settings_are_remembered(qapp, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    first = MainWindow(settings=temp_settings(tmp_path))
    first.set_output_dir(str(out))
    first.overwrite_check.setChecked(True)
    first.next_to_source_check.setChecked(True)
    first.pdf_mode_combo.setCurrentIndex(first.pdf_mode_combo.findData("markitdown"))
    first.close()

    second = MainWindow(settings=temp_settings(tmp_path))

    assert second.out_edit.text() == str(out)
    assert second.overwrite_check.isChecked()
    assert second.next_to_source_check.isChecked()
    assert second.pdf_mode == "markitdown"
    second.close()


def test_pdf_mode_defaults_to_text(window):
    assert window.pdf_mode == "text"


def test_missing_remembered_folder_is_ignored(qapp, tmp_path):
    settings = temp_settings(tmp_path)
    settings.setValue("output_dir", str(tmp_path / "deleted-folder"))

    w = MainWindow(settings=settings)

    assert w.out_edit.text() == ""
    w.close()


def test_stop_skips_remaining_files(window, tmp_path):
    files = [str(make_html(tmp_path / f"p{i}.html")) for i in range(30)]
    window.add_files(files)
    window.set_output_dir(str(tmp_path / "out"))

    window.start_conversion()
    window._stop_conversion()  # same as clicking Stop
    wait_until(lambda: not window.is_running)

    result = statuses(window)
    assert "Skipped" in result
    assert "Converting…" not in result and "Waiting" not in result
    assert "skipped" in window.statusBar().currentMessage()
