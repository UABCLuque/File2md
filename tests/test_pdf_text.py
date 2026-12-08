"""Tests for the text-first PDF reader, using PDFs generated with Qt."""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from markitdown import MarkItDown  # noqa: E402
from PySide6.QtCore import QMarginsF  # noqa: E402
from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPainter, QPdfWriter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from converter import NO_TEXT_MESSAGE, convert_files  # noqa: E402
from pdfminer.high_level import extract_pages  # noqa: E402

from pdf_text import (  # noqa: E402
    LAYOUT,
    NoTextFoundError,
    _has_merged_columns,
    _join_lines,
    _Line,
    pdf_to_markdown,
)

PAGE_W, PAGE_H = 595, 842  # A4 in points

LEFT = [f"Left column sentence {i:02d} keeps going with plenty of words." for i in range(12)]
RIGHT = [f"Right column sentence {i:02d} keeps going with plenty of words." for i in range(12)]


@pytest.fixture(scope="session", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def make_pdf(path: Path, pages) -> Path:
    """Write a PDF; each item in ``pages`` is a function(painter) that draws one page."""
    writer = QPdfWriter(str(path))
    writer.setResolution(72)  # 1 unit = 1 point
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    painter = QPainter(writer)
    painter.setFont(QFont("Arial", 9))
    for i, draw in enumerate(pages):
        if i:
            writer.newPage()
        draw(painter)
    painter.end()
    return path


def two_columns(painter, header=None, page_number=None, sideways=None, right_x=315):
    """Two columns of 9pt text with 11pt line spacing, written line by line across
    the page (left 1, right 1, left 2, ...), the order that's hardest to read."""
    if header:
        painter.drawText(40, 30, header)
    for i, (left, right) in enumerate(zip(LEFT, RIGHT)):
        y = 120 + i * 11
        painter.drawText(40, y, left)
        painter.drawText(right_x, y, right)
    if page_number is not None:
        painter.drawText(290, 820, str(page_number))
    if sideways:
        painter.save()
        painter.translate(20, 700)
        painter.rotate(-90)
        painter.drawText(0, 0, sideways)
        painter.restore()


def assert_columns_in_order(text):
    last_left = max(text.index(s) for s in LEFT)
    first_right = min(text.index(s) for s in RIGHT)
    assert last_left < first_right


def test_columns_are_read_in_order(tmp_path):
    pdf = make_pdf(tmp_path / "cols.pdf", [two_columns])

    text = pdf_to_markdown(pdf)

    assert_columns_in_order(text)
    # Each column's full-width lines are joined into one paragraph.
    assert f"{LEFT[0]} {LEFT[1]}" in text


def test_narrow_column_gap_is_not_merged(tmp_path):
    # A ~14pt gap: char_margin=4 alone would join the columns into one line;
    # the page must be detected and re-read with the safe setting.
    pdf = make_pdf(tmp_path / "narrow.pdf", [lambda p: two_columns(p, right_x=300)])

    text = pdf_to_markdown(pdf)

    assert_columns_in_order(text)
    assert not any(LEFT[0] in line and "Right column" in line for line in text.splitlines())


def test_reference_list_is_not_mistaken_for_columns(tmp_path):
    # "[1]   Author..." has an aligned gap on every line, but near the left edge.
    refs = [f"Author {i}, A long reference title that fills most of the page width, 2020."
            for i in range(1, 11)]

    def draw(p):
        for i, ref in enumerate(refs):
            y = 120 + i * 11
            p.drawText(40, y, f"[{i + 1}]")
            p.drawText(70, y, ref)

    pdf = make_pdf(tmp_path / "refs.pdf", [draw])
    page = next(iter(extract_pages(str(pdf), laparams=LAYOUT)))

    assert not _has_merged_columns(page)
    assert f"[1] {refs[0]}" in pdf_to_markdown(pdf)


def test_repeated_headers_page_numbers_and_sideways_text_are_removed(tmp_path):
    pages = [
        lambda p, n=n: two_columns(p, header="Journal of Testing, Vol. 3", page_number=n,
                                   sideways="SIDEWAYS CONFERENCE BANNER")
        for n in range(1, 4)
    ]
    pdf = make_pdf(tmp_path / "headers.pdf", pages)

    text = pdf_to_markdown(pdf)

    assert "Journal of Testing" not in text
    assert "SIDEWAYS" not in text and "BANNER" not in text
    assert not any(line.strip() in {"1", "2", "3"} for line in text.splitlines())
    assert text.count(LEFT[0]) == 3  # body text kept on every page
    assert "<!-- page 1 -->" in text and "<!-- page 3 -->" in text


def test_header_on_only_one_page_is_kept(tmp_path):
    pdf = make_pdf(tmp_path / "once.pdf", [
        lambda p: two_columns(p, header="Special note on page one"),
        two_columns,
        two_columns,
    ])

    assert "Special note on page one" in pdf_to_markdown(pdf)


def test_pdf_without_text_raises(tmp_path):
    pdf = make_pdf(tmp_path / "scan.pdf", [lambda p: p.drawRect(50, 50, 300, 300)])

    with pytest.raises(NoTextFoundError):
        pdf_to_markdown(pdf)


def test_join_lines_keeps_short_lines_and_bullets():
    full, short = 300.0, 120.0
    lines = [
        _Line("A full-width line that runs into the next multi-", full, False),
        _Line("user line and ends the paragraph.", full, False),
        _Line("• first bullet", short, False),
        _Line("• second bullet", short, False),
        _Line("Short line", short, False),
        _Line("Another short line", short, False),
    ]

    assert _join_lines(lines) == (
        "A full-width line that runs into the next multi-user line and ends the paragraph.\n"
        "- first bullet\n"
        "- second bullet\n"
        "Short line\n"
        "Another short line"
    )


# --- through convert_files ----------------------------------------------------

@pytest.fixture(scope="module")
def md():
    return MarkItDown()


def test_convert_files_uses_text_mode_by_default(tmp_path, md):
    pdf = make_pdf(tmp_path / "paper.pdf", [two_columns])

    [r] = convert_files([pdf], tmp_path / "out", markitdown=md)

    assert r.success
    assert "<!-- page 1 -->" in r.output.read_text(encoding="utf-8")


def test_convert_files_markitdown_mode(tmp_path, md):
    pdf = make_pdf(tmp_path / "paper.pdf", [two_columns])

    [r] = convert_files([pdf], tmp_path / "out", pdf_mode="markitdown", markitdown=md)

    text = " ".join(r.output.read_text(encoding="utf-8").split())  # Qt puts tabs between words
    assert r.success and LEFT[0] in text and "<!-- page" not in text


@pytest.mark.parametrize("mode", ["text", "markitdown"])
def test_scanned_pdf_reports_clear_error(tmp_path, md, mode):
    pdf = make_pdf(tmp_path / "scan.pdf", [lambda p: p.drawRect(50, 50, 300, 300)])

    [r] = convert_files([pdf], tmp_path / "out", pdf_mode=mode, markitdown=md)

    assert r.error == NO_TEXT_MESSAGE
    assert not (tmp_path / "out" / "scan.md").exists()


def test_damaged_pdf_reports_error(tmp_path, md):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-1.4 this is not really a pdf \x00\x01")

    [r] = convert_files([bad], tmp_path / "out", markitdown=md)

    assert not r.success and r.error


def test_unknown_pdf_mode_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        convert_files([], tmp_path, pdf_mode="fancy")
