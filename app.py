"""File2md: a desktop window for converting files to Markdown, powered by MarkItDown.

Run with:  python app.py
Command-line mode (no window):  python app.py --cli FILE [FILE ...] [-o FOLDER] ...
"""

from __future__ import annotations

import datetime
import os
import sys
import traceback
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QSettings, Qt, QThread, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from version import __version__

if TYPE_CHECKING:
    from converter import ConversionResult
# converter (and MarkItDown behind it) takes a few seconds to import, so it's
# imported in the background worker; the window appears right away.

APP_NAME = "File2md"
ORG_NAME = "File2md"  # settings are stored under HKCU\Software\File2md
LOG_FILE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / ORG_NAME / "error.log"


def resource_path(relative: str) -> Path:
    """Path to a bundled file, both from source and inside the PyInstaller .exe."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative

FILE_FILTER = (
    "Supported documents (*.pdf *.docx *.pptx *.xlsx *.xls *.html *.htm *.csv "
    "*.json *.xml *.txt *.md *.epub *.zip *.msg *.ipynb);;All files (*)"
)

# Per-file statuses shown in the list
WAITING = "Waiting"
CONVERTING = "Converting…"
DONE = "Done"
FAILED = "Failed"
SKIPPED = "Skipped"

COL_NAME, COL_STATUS, COL_FOLDER = range(3)
SOURCE_ROLE = Qt.UserRole  # full source path, stored on the name column
OUTPUT_ROLE = Qt.UserRole + 1  # .md path once converted

# PDF reading options shown in the window: (label, converter pdf_mode)
PDF_MODE_CHOICES = [
    ("Text-first: keeps columns in order (best for papers)", "text"),
    ("MarkItDown default: tries to detect tables (may merge columns)", "markitdown"),
]

STATUS_COLORS = {DONE: QColor("#2e7d32"), FAILED: QColor("#c62828"), SKIPPED: QColor("#8a6d00")}


def path_key(path: str | Path) -> str:
    """Normalised path for duplicate checks (Windows paths ignore case)."""
    return str(Path(path).resolve()).casefold()


class FileList(QTreeWidget):
    """List of files to convert. Accepts files dragged from File Explorer."""

    files_dropped = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setHeaderLabels(["File", "Status", "Folder"])
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)

        header = self.header()
        header.setSectionResizeMode(COL_NAME, QHeaderView.Interactive)
        header.setSectionResizeMode(COL_STATUS, QHeaderView.Interactive)
        header.setStretchLastSection(True)
        self.setColumnWidth(COL_NAME, 260)
        self.setColumnWidth(COL_STATUS, 200)

    # --- drag and drop -------------------------------------------------
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.files_dropped.emit(paths)

    # --- hint text when the list is empty ------------------------------
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.topLevelItemCount() == 0:
            painter = QPainter(self.viewport())
            painter.setPen(self.palette().placeholderText().color())
            painter.drawText(
                self.viewport().rect(),
                Qt.AlignCenter,
                "Drag and drop files here\nor click “Add files…”",
            )


class ConversionWorker(QObject):
    """Runs the conversion in a background thread so the window stays responsive."""

    progress = Signal(int, int, object)  # done, total, ConversionResult
    finished = Signal(list)  # list[ConversionResult]
    error = Signal(str)  # problem that stopped the whole batch

    def __init__(self, files: list[str], out_dir: str | None, overwrite: bool, pdf_mode: str,
                 cache: dict) -> None:
        super().__init__()
        self._files = files
        self._out_dir = out_dir
        self._overwrite = overwrite
        self._pdf_mode = pdf_mode
        self._cache = cache  # shares one MarkItDown instance between runs
        self._stop_requested = False

    def request_stop(self) -> None:
        self._stop_requested = True

    @property
    def stop_requested(self) -> bool:
        return self._stop_requested

    @Slot()
    def run(self) -> None:
        results: list[ConversionResult] = []
        try:
            from converter import convert_files  # slow first import, done off the UI thread

            if "markitdown" not in self._cache:
                from markitdown import MarkItDown

                self._cache["markitdown"] = MarkItDown()
            results = convert_files(
                self._files,
                self._out_dir,
                overwrite=self._overwrite,
                pdf_mode=self._pdf_mode,
                on_progress=lambda done, total, r: self.progress.emit(done, total, r),
                should_stop=lambda: self._stop_requested,
                markitdown=self._cache["markitdown"],
            )
        except Exception as exc:  # e.g. output folder can't be created
            self.error.emit(str(exc))
        self.finished.emit(results)


class MainWindow(QMainWindow):
    def __init__(self, settings: QSettings | None = None) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(820, 560)
        self.setMinimumSize(560, 380)

        self._settings = settings or QSettings(ORG_NAME, APP_NAME)
        self._thread: QThread | None = None
        self._worker: ConversionWorker | None = None
        self._markitdown_cache: dict = {}
        self._close_when_finished = False

        self._build_ui()
        self._restore_settings()
        self._update_controls()

    # ------------------------------------------------------------ settings
    def _restore_settings(self) -> None:
        # Read everything first: ticking a checkbox below saves the settings,
        # which would overwrite values that haven't been restored yet.
        s = self._settings
        geometry = s.value("window/geometry")
        folder = s.value("output_dir", "", type=str)
        overwrite = s.value("overwrite", False, type=bool)
        next_to_source = s.value("next_to_source", False, type=bool)
        pdf_mode = s.value("pdf_mode", "text", type=str)

        if geometry is not None:
            self.restoreGeometry(geometry)
        if folder and Path(folder).is_dir():
            self.out_edit.setText(folder)
            self.out_edit.setToolTip(folder)
        self.overwrite_check.setChecked(overwrite)
        self.next_to_source_check.setChecked(next_to_source)
        index = self.pdf_mode_combo.findData(pdf_mode)
        self.pdf_mode_combo.setCurrentIndex(max(index, 0))

    def _save_settings(self) -> None:
        s = self._settings
        s.setValue("output_dir", self.out_edit.text())
        s.setValue("overwrite", self.overwrite_check.isChecked())
        s.setValue("next_to_source", self.next_to_source_check.isChecked())
        s.setValue("pdf_mode", self.pdf_mode)
        s.setValue("window/geometry", self.saveGeometry())
        s.sync()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        # File list toolbar
        self.add_btn = QPushButton("Add files…")
        self.remove_btn = QPushButton("Remove selected")
        self.clear_btn = QPushButton("Clear")
        self.count_label = QLabel()
        top = QHBoxLayout()
        for w in (self.add_btn, self.remove_btn, self.clear_btn):
            top.addWidget(w)
        top.addStretch()
        top.addWidget(self.count_label)

        self.file_list = FileList()

        # Output folder
        self.out_edit = QLineEdit()
        self.out_edit.setReadOnly(True)
        self.out_edit.setPlaceholderText("Choose where to save the .md files…")
        self.browse_btn = QPushButton("Browse…")
        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("Save to:"))
        out_row.addWidget(self.out_edit, 1)
        out_row.addWidget(self.browse_btn)

        self.next_to_source_check = QCheckBox("Save each .md next to its original file instead")
        self.overwrite_check = QCheckBox(
            "Overwrite existing .md files (otherwise add the file type, e.g. “report (pdf).md”)"
        )

        self.pdf_mode_combo = QComboBox()
        for label, mode in PDF_MODE_CHOICES:
            self.pdf_mode_combo.addItem(label, mode)
        self.pdf_mode_combo.setToolTip(
            "Text-first reads PDFs column by column and removes repeated headers/footers.\n"
            "MarkItDown default can turn real tables into Markdown tables, but on\n"
            "two-column papers it often merges the columns line by line."
        )
        pdf_row = QHBoxLayout()
        pdf_row.addWidget(QLabel("PDF reading:"))
        pdf_row.addWidget(self.pdf_mode_combo)
        pdf_row.addStretch()

        # Progress and actions
        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setFormat("%v / %m")
        self.progress.setValue(0)
        self.convert_btn = QPushButton("Convert")
        self.convert_btn.setDefault(True)
        self.convert_btn.setMinimumWidth(100)
        self.stop_btn = QPushButton("Stop")
        self.open_btn = QPushButton("Open output folder")
        bottom = QHBoxLayout()
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(self.convert_btn)
        bottom.addWidget(self.stop_btn)
        bottom.addWidget(self.open_btn)

        layout = QVBoxLayout()
        layout.addLayout(top)
        layout.addWidget(self.file_list, 1)
        layout.addLayout(out_row)
        layout.addWidget(self.next_to_source_check)
        layout.addWidget(self.overwrite_check)
        layout.addLayout(pdf_row)
        layout.addLayout(bottom)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Add files to get started.")

        # Signals
        self.add_btn.clicked.connect(self._choose_files)
        self.remove_btn.clicked.connect(self._remove_selected)
        self.clear_btn.clicked.connect(self._clear_files)
        self.browse_btn.clicked.connect(self._choose_output_dir)
        self.convert_btn.clicked.connect(self.start_conversion)
        self.stop_btn.clicked.connect(self._stop_conversion)
        self.open_btn.clicked.connect(self._open_output_dir)
        self.next_to_source_check.toggled.connect(self._on_option_changed)
        self.overwrite_check.toggled.connect(self._on_option_changed)
        self.pdf_mode_combo.currentIndexChanged.connect(self._on_option_changed)
        self.file_list.files_dropped.connect(self.add_files)
        self.file_list.itemSelectionChanged.connect(self._update_controls)
        self.file_list.itemDoubleClicked.connect(self._open_converted_file)
        delete_shortcut = QShortcut(QKeySequence.Delete, self.file_list)
        delete_shortcut.activated.connect(self._remove_selected)

    @property
    def is_running(self) -> bool:
        return self._thread is not None

    @property
    def next_to_source(self) -> bool:
        return self.next_to_source_check.isChecked()

    @property
    def pdf_mode(self) -> str:
        return self.pdf_mode_combo.currentData()

    def _on_option_changed(self) -> None:
        self._save_settings()
        self._update_controls()

    def _update_controls(self) -> None:
        running = self.is_running
        count = self.file_list.topLevelItemCount()
        has_dest = self.next_to_source or bool(self.out_edit.text())
        self.add_btn.setEnabled(not running)
        self.remove_btn.setEnabled(not running and bool(self.file_list.selectedItems()))
        self.clear_btn.setEnabled(not running and count > 0)
        self.out_edit.setEnabled(not self.next_to_source)
        self.browse_btn.setEnabled(not running and not self.next_to_source)
        self.next_to_source_check.setEnabled(not running)
        self.overwrite_check.setEnabled(not running)
        self.pdf_mode_combo.setEnabled(not running)
        self.convert_btn.setEnabled(not running and count > 0 and has_dest)
        self.stop_btn.setEnabled(running)
        self.open_btn.setEnabled(self._output_folder_to_open() is not None)
        self.file_list.setAcceptDrops(not running)
        self.count_label.setText(f"{count} file{'s' if count != 1 else ''}")

    # --------------------------------------------------------- file list
    def _choose_files(self) -> None:
        start_dir = self._settings.value("last_input_dir", "", type=str)
        paths, _ = QFileDialog.getOpenFileNames(self, "Select files to convert", start_dir, FILE_FILTER)
        if paths:
            self._settings.setValue("last_input_dir", str(Path(paths[0]).parent))
            self.add_files(paths)

    @Slot(list)
    def add_files(self, paths: list[str]) -> None:
        """Add files to the list, skipping duplicates and folders."""
        existing = {
            path_key(self.file_list.topLevelItem(i).data(COL_NAME, SOURCE_ROLE))
            for i in range(self.file_list.topLevelItemCount())
        }
        added = skipped_folders = 0
        for p in paths:
            path = Path(p)
            if path.is_dir():
                skipped_folders += 1
                continue
            key = path_key(path)
            if key in existing:
                continue
            existing.add(key)
            item = QTreeWidgetItem([path.name, WAITING, str(path.parent)])
            item.setData(COL_NAME, SOURCE_ROLE, str(path))
            item.setToolTip(COL_NAME, str(path))
            self.file_list.addTopLevelItem(item)
            added += 1

        msg = f"Added {added} file{'s' if added != 1 else ''}."
        if skipped_folders:
            msg += f" Skipped {skipped_folders} folder(s): add the files inside instead."
        self.statusBar().showMessage(msg)
        self._update_controls()

    def _remove_selected(self) -> None:
        if self.is_running:
            return
        for item in self.file_list.selectedItems():
            self.file_list.takeTopLevelItem(self.file_list.indexOfTopLevelItem(item))
        self._update_controls()

    def _clear_files(self) -> None:
        self.file_list.clear()
        self.progress.setValue(0)
        self._update_controls()

    def _set_status(self, item: QTreeWidgetItem, status: str, tooltip: str = "") -> None:
        item.setText(COL_STATUS, status)
        item.setToolTip(COL_STATUS, tooltip)
        color = STATUS_COLORS.get(status)
        if color:
            item.setForeground(COL_STATUS, color)
        else:
            item.setData(COL_STATUS, Qt.ForegroundRole, None)  # default color

    # ------------------------------------------------------ output folder
    def _choose_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose where to save the .md files",
                                                  self.out_edit.text())
        if folder:
            self.set_output_dir(folder)

    def set_output_dir(self, folder: str) -> None:
        self.out_edit.setText(str(Path(folder)))
        self.out_edit.setToolTip(self.out_edit.text())
        self._save_settings()
        self._update_controls()

    def _output_folder_to_open(self) -> str | None:
        """Folder the "Open output folder" button should open, if any."""
        if self.next_to_source:
            # The folder of the selected file, or of the first file in the list.
            items = self.file_list.selectedItems() or self._items()[:1]
            if items:
                folder = Path(items[0].data(COL_NAME, SOURCE_ROLE)).parent
                return str(folder) if folder.is_dir() else None
            return None
        folder = self.out_edit.text()
        return folder if folder and Path(folder).is_dir() else None

    def _open_output_dir(self) -> None:
        folder = self._output_folder_to_open()
        if folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _open_converted_file(self, item: QTreeWidgetItem) -> None:
        output = item.data(COL_NAME, OUTPUT_ROLE)
        if output and not QDesktopServices.openUrl(QUrl.fromLocalFile(output)):
            self.statusBar().showMessage("No app is set up to open .md files.")

    # --------------------------------------------------------- conversion
    def _items(self) -> list[QTreeWidgetItem]:
        return [self.file_list.topLevelItem(i) for i in range(self.file_list.topLevelItemCount())]

    @Slot()
    def start_conversion(self) -> None:
        if self.is_running:
            return
        items = self._items()
        out_dir = None if self.next_to_source else self.out_edit.text()
        if not items or not (self.next_to_source or out_dir):
            return

        for item in items:
            item.setData(COL_NAME, OUTPUT_ROLE, None)
            self._set_status(item, WAITING)
        self._set_status(items[0], CONVERTING)
        self.progress.setMaximum(len(items))
        self.progress.setValue(0)
        self.statusBar().showMessage("Starting… (the first run takes a few seconds)")

        files = [item.data(COL_NAME, SOURCE_ROLE) for item in items]
        self._thread = QThread(self)
        self._worker = ConversionWorker(files, out_dir, self.overwrite_check.isChecked(),
                                        self.pdf_mode, self._markitdown_cache)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.error.connect(self._on_error)
        self._worker.finished.connect(self._on_finished)
        self._worker.finished.connect(self._thread.quit)
        self._thread.finished.connect(self._on_thread_done)
        self._thread.start()
        self._update_controls()

    def _stop_conversion(self) -> None:
        if self._worker:
            self._worker.request_stop()
            self.stop_btn.setEnabled(False)
            self.statusBar().showMessage("Stopping after the current file…")

    @Slot(int, int, object)
    def _on_progress(self, done: int, total: int, result: ConversionResult) -> None:
        items = self._items()
        item = items[done - 1]  # files are converted in list order
        if result.success:
            item.setData(COL_NAME, OUTPUT_ROLE, str(result.output))
            self._set_status(item, DONE, f"Saved as {result.output}")
            if result.output.name != Path(result.source).stem + ".md":
                item.setText(COL_STATUS, f"{DONE} → {result.output.name}")
        else:
            self._set_status(item, f"{FAILED}: {result.error}", result.error)
            item.setForeground(COL_STATUS, STATUS_COLORS[FAILED])
        if done < total and not (self._worker and self._worker.stop_requested):
            self._set_status(items[done], CONVERTING)
        self.progress.setValue(done)
        self.statusBar().showMessage(f"Converted {done} of {total}…")

    @Slot(str)
    def _on_error(self, message: str) -> None:
        QMessageBox.critical(self, APP_NAME, f"The conversion couldn't run:\n\n{message}")

    @Slot(list)
    def _on_finished(self, results: list[ConversionResult]) -> None:
        ok = sum(r.success for r in results)
        failed = len(results) - ok
        skipped = 0
        for item in self._items():
            if item.text(COL_STATUS) in (WAITING, CONVERTING):
                self._set_status(item, SKIPPED)
                skipped += 1
        summary = f"{ok} converted, {failed} failed"
        if skipped:
            summary += f", {skipped} skipped"
        self.statusBar().showMessage(f"Finished: {summary}.")

    @Slot()
    def _on_thread_done(self) -> None:
        self._thread.deleteLater()
        self._worker.deleteLater()
        self._thread = None
        self._worker = None
        self._update_controls()
        if self._close_when_finished:
            self.close()

    def closeEvent(self, event) -> None:
        if not self.is_running:
            self._save_settings()
            event.accept()
            return
        answer = QMessageBox.question(
            self, APP_NAME,
            "A conversion is still running. Stop it and quit?\n"
            "(The app will close after the current file finishes.)",
        )
        if answer == QMessageBox.Yes:
            self._close_when_finished = True
            self._stop_conversion()
        event.ignore()


def _ensure_output_streams() -> None:
    """A windowed .exe has no console (sys.stdout is None), and libraries that
    print would crash. Send their output nowhere instead."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def _install_crash_handler() -> None:
    """Save unexpected errors to a log file and show them, instead of vanishing."""

    def handle(exc_type, exc, tb) -> None:
        details = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOG_FILE.open("a", encoding="utf-8") as f:
                f.write(f"\n--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S} ---\n{details}")
        except OSError:
            pass
        sys.__excepthook__(exc_type, exc, tb)
        if QApplication.instance():
            QMessageBox.critical(
                None, APP_NAME,
                f"Something went wrong:\n\n{exc}\n\nDetails were saved to:\n{LOG_FILE}",
            )

    sys.excepthook = handle


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    _ensure_output_streams()

    if argv[:1] == ["--cli"]:
        from converter import _main as run_cli

        return run_cli(argv[1:])

    _install_crash_handler()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon = resource_path("assets/app.ico")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
