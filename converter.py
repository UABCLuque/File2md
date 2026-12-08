"""Core conversion logic: turn files into Markdown with MarkItDown.

This module has no user interface code, so it can be used and tested on its
own. The PySide6 app (Phase 2) calls ``convert_files`` and uses the
``on_progress`` and ``should_stop`` hooks to update the window.

Command-line use (handy for quick checks):

    python converter.py FILE [FILE ...] [-o OUTPUT_FOLDER] [--overwrite]

Without -o, each .md is saved next to its original file.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from markitdown import (
    FileConversionException,
    MarkItDown,
    MissingDependencyException,
    UnsupportedFormatException,
)


@dataclass
class ConversionResult:
    """Outcome of converting one file."""

    source: Path
    output: Path | None = None  # where the .md was written (None on failure)
    error: str | None = None  # readable error message (None on success)

    @property
    def success(self) -> bool:
        return self.error is None


# Called after each file: (number of files done so far, total files, result)
ProgressCallback = Callable[[int, int, ConversionResult], None]
# Returns True when the user asked to stop the batch
StopCheck = Callable[[], bool]


def choose_output_path(
    out_dir: Path, source: Path, overwrite: bool, taken: set[Path]
) -> Path:
    """Pick the .md path for ``source`` inside ``out_dir``.

    ``report.pdf`` becomes ``report.md``. A name is unavailable if it's already
    used in this batch (``taken``), or exists on disk and ``overwrite`` is False.
    Then the file type is added (``report (pdf).md``), and after that a number
    (``report (pdf) (1).md``, ``report (pdf) (2).md``, ...). Files without an
    extension go straight to numbers (``README (1).md``).
    """

    def available(path: Path) -> bool:
        return _key(path) not in taken and (overwrite or not path.exists())

    stem = source.stem
    candidate = out_dir / f"{stem}.md"
    if available(candidate):
        return candidate

    ext = source.suffix.lstrip(".").lower()
    base = f"{stem} ({ext})" if ext else stem
    candidate = out_dir / f"{base}.md"
    n = 1
    while not available(candidate):
        candidate = out_dir / f"{base} ({n}).md"
        n += 1
    return candidate


def _key(path: Path) -> Path:
    """Normalise a path for comparisons (Windows paths are case-insensitive)."""
    return Path(str(path.resolve()).casefold())


def friendly_error(exc: Exception) -> str:
    """Turn a MarkItDown exception into a short, readable message."""
    if isinstance(exc, UnsupportedFormatException):
        return "This file type isn't supported."
    if isinstance(exc, MissingDependencyException):
        return "A component needed for this file type is missing. " + _first_line(exc)
    if isinstance(exc, FileConversionException):
        return "The file couldn't be read. It may be damaged or password-protected."
    if isinstance(exc, PermissionError):
        return "Permission denied. The file may be open in another program."
    return _first_line(exc) or type(exc).__name__


def _first_line(exc: Exception) -> str:
    text = str(exc).strip()
    return text.splitlines()[0] if text else ""


def convert_files(
    files: Iterable[str | Path],
    out_dir: str | Path | None,
    *,
    overwrite: bool = False,
    on_progress: ProgressCallback | None = None,
    should_stop: StopCheck | None = None,
    markitdown: MarkItDown | None = None,
) -> list[ConversionResult]:
    """Convert each file to Markdown and save it in ``out_dir``.

    One failed file never stops the batch: its error is recorded in the
    result and the next file is processed. Duplicate inputs are converted once.

    Args:
        files: Paths of the files to convert.
        out_dir: Folder for the .md files (created if it doesn't exist), or
            None to save each .md next to its original file.
        overwrite: Replace existing .md files instead of picking a new name.
        on_progress: Called after each file (for progress bars).
        should_stop: Checked before each file; return True to stop early.
        markitdown: Reuse an existing MarkItDown instance (it's slow to create).
    """
    if out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
    md = markitdown or MarkItDown()

    # Remove duplicates while keeping the original order.
    unique: list[Path] = []
    seen: set[Path] = set()
    for f in files:
        p = Path(f)
        if _key(p) not in seen:
            seen.add(_key(p))
            unique.append(p)

    results: list[ConversionResult] = []
    taken: set[Path] = set()  # output paths already used in this batch
    total = len(unique)

    for i, source in enumerate(unique, start=1):
        if should_stop and should_stop():
            break

        result = _convert_one(md, source, out_dir, overwrite, taken)
        results.append(result)
        if on_progress:
            on_progress(i, total, result)

    return results


def _convert_one(
    md: MarkItDown, source: Path, out_dir: Path | None, overwrite: bool, taken: set[Path]
) -> ConversionResult:
    if not source.is_file():
        return ConversionResult(source, error="File not found.")

    try:
        converted = md.convert_local(source)
    except Exception as exc:  # any failure is reported, never raised
        return ConversionResult(source, error=friendly_error(exc))

    output = choose_output_path(out_dir or source.parent, source, overwrite, taken)
    try:
        output.write_text(converted.text_content, encoding="utf-8")
    except OSError as exc:
        return ConversionResult(source, error=f"Couldn't save the .md file: {friendly_error(exc)}")

    taken.add(_key(output))
    return ConversionResult(source, output=output)


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert files to Markdown with MarkItDown.")
    parser.add_argument("files", nargs="+", help="files to convert")
    parser.add_argument("-o", "--out-dir",
                        help="folder for the .md files (default: next to each original file)")
    parser.add_argument("--overwrite", action="store_true", help="replace existing .md files")
    args = parser.parse_args(argv)

    def report(done: int, total: int, r: ConversionResult) -> None:
        status = f"OK   -> {r.output.name}" if r.success else f"FAIL -> {r.error}"
        print(f"[{done}/{total}] {r.source.name}: {status}")

    results = convert_files(args.files, args.out_dir, overwrite=args.overwrite, on_progress=report)
    failed = sum(not r.success for r in results)
    print(f"\nDone: {len(results) - failed} converted, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(_main())
