"""Text-first PDF to Markdown, built for papers and multi-column layouts.

MarkItDown 0.1.10 switches a whole PDF to a "table mode" if any single page
looks like a table. That mode reads straight across each line of the page, so
two-column papers come out with both columns merged line by line and justified
text mistaken for tables. This module reads PDFs with pdfminer's layout analysis
instead, which keeps columns in reading order, and then cleans the result:

* text printed sideways (e.g. along the page edge) is dropped
* headers/footers that repeat on many pages, and bare page numbers, are dropped
* lines that fill the width of their text block are joined into paragraphs;
  short lines (author blocks, lists, references) keep their line breaks
* each page starts with an invisible ``<!-- page N -->`` marker

It doesn't create Markdown headings or tables, and images/equations drawn as
images aren't included.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pdfminer.high_level import extract_pages
from pdfminer.layout import LAParams, LTChar, LTTextContainer, LTTextLine

MARGIN_FRACTION = 0.08  # top/bottom share of the page where headers/footers live
REPEAT_FRACTION = 0.3  # a margin line on >= 30% of pages counts as a header/footer
MIN_REPEAT_PAGES = 3  # ...and it must appear on at least this many pages
FULL_LINE_FRACTION = 0.85  # lines at least this wide (vs. their block) continue a paragraph
# pdfminer splits a line where the gap between characters exceeds char_margin x
# the character width. Justified text has wide word gaps, and the default (2.0)
# strands words on their own lines, so pages are read with 4.0 first. But if a
# PDF stores text line by line across both columns and the column gap is narrow,
# 4.0 can join the columns; such pages are detected and re-read with 2.0.
LAYOUT = LAParams(char_margin=4.0)
SAFE_LAYOUT = LAParams(char_margin=2.0)
WIDE_LINE_FRACTION = 0.6  # a line wider than this share of the page may span columns
GUTTER_TOLERANCE = 12.0  # points; gaps this close horizontally line up as a column gap

BULLETS = ("•", "●", "▪", "◦", "‣")


class NoTextFoundError(Exception):
    """The PDF has no extractable text (usually a scan, which needs OCR)."""


@dataclass
class _Line:
    text: str
    width: float
    in_margin: bool


def pdf_to_markdown(path: str | Path) -> str:
    """Convert a PDF to Markdown text using pdfminer's layout analysis."""
    pages = list(_read_pages(Path(path)))
    if not any(block for page in pages for block in page):
        raise NoTextFoundError("No text found in this PDF.")

    repeated = _repeated_margin_lines(pages)
    out: list[str] = []
    for number, blocks in enumerate(pages, start=1):
        paragraphs = []
        for block in blocks:
            kept = [
                line for line in block
                if not (line.in_margin and (_is_page_number(line.text) or _normalise(line.text) in repeated))
            ]
            paragraph = _join_lines(kept)
            if paragraph:
                paragraphs.append(paragraph)
        if paragraphs:
            out.append(f"<!-- page {number} -->\n\n" + "\n\n".join(paragraphs))
    return "\n\n".join(out).strip() + "\n"


def _read_pages(path: Path):
    """Yield each page as a list of text blocks (each a list of _Line), in reading order."""
    for index, page in enumerate(extract_pages(str(path), laparams=LAYOUT)):
        if _has_merged_columns(page):
            page = next(iter(extract_pages(str(path), page_numbers=[index], laparams=SAFE_LAYOUT)))
        yield _page_blocks(page)


def _has_merged_columns(page) -> bool:
    """True if wide lines share a big gap at the same x position (a column gap).

    Only gaps in the middle half of the page count: aligned gaps near the left
    edge are hanging indents, like the one after "[1]" in a reference list.
    """
    gaps: list[tuple[float, int]] = []  # (x position of gap, line id)
    wide_lines = 0
    middle_start = page.x0 + 0.25 * page.width
    middle_end = page.x1 - 0.25 * page.width
    for element in page:
        if not isinstance(element, LTTextContainer):
            continue
        for line in element:
            if not isinstance(line, LTTextLine) or line.width <= WIDE_LINE_FRACTION * page.width:
                continue
            wide_lines += 1
            chars = [c for c in line if isinstance(c, LTChar)]
            for a, b in zip(chars, chars[1:]):
                # A gap the default 2.0 would have split on, in the middle of the page.
                x = (a.x1 + b.x0) / 2
                if (b.x0 - a.x1 > SAFE_LAYOUT.char_margin * max(a.width, b.width)
                        and middle_start < x < middle_end):
                    gaps.append((x, id(line)))
    if not gaps:
        return False

    needed = max(3, math.ceil(0.3 * wide_lines))
    gaps.sort()
    start = 0
    for end in range(len(gaps)):
        while gaps[end][0] - gaps[start][0] > GUTTER_TOLERANCE:
            start += 1
        if len({line_id for _, line_id in gaps[start:end + 1]}) >= needed:
            return True
    return False


def _page_blocks(page) -> list[list[_Line]]:
    """A page's text blocks in reading order, each a list of _Line."""
    top_zone = page.y1 - page.height * MARGIN_FRACTION
    bottom_zone = page.y0 + page.height * MARGIN_FRACTION
    blocks: list[list[_Line]] = []
    for element in page:
        if not isinstance(element, LTTextContainer):
            continue  # skip images, drawings and text inside figures
        lines = []
        for line in element:
            if not isinstance(line, LTTextLine):
                continue
            chars = [c for c in line if isinstance(c, LTChar)]
            if not chars or sum(not c.upright for c in chars) * 2 > len(chars):
                continue  # sideways text, e.g. the conference name up the margin
            text = _clean(line.get_text())
            if text:
                in_margin = line.y0 >= top_zone or line.y1 <= bottom_zone
                lines.append(_Line(text, line.width, in_margin))
        if lines:
            blocks.append(lines)
    return blocks


def _clean(text: str) -> str:
    """Collapse runs of whitespace (justified text has lots of double spaces)."""
    return re.sub(r"\s+", " ", text.replace("\x00", "")).strip()


def _normalise(text: str) -> str:
    """Comparable form of a line: lowercase, digits ignored (page numbers, dates)."""
    return re.sub(r"\d+", "#", text.lower())


def _is_page_number(text: str) -> bool:
    return re.fullmatch(r"(page\s*)?\d{1,4}(\s*(of|/)\s*\d{1,4})?", text, re.IGNORECASE) is not None


def _repeated_margin_lines(pages: list[list[list[_Line]]]) -> set[str]:
    """Normalised margin lines that appear on many pages (running headers/footers)."""
    threshold = max(MIN_REPEAT_PAGES, math.ceil(REPEAT_FRACTION * len(pages)))
    counts: Counter[str] = Counter()
    for blocks in pages:
        counts.update({_normalise(l.text) for block in blocks for l in block if l.in_margin})
    return {text for text, n in counts.items() if n >= threshold}


def _join_lines(lines: list[_Line]) -> str:
    """Join a block's lines: full-width lines flow into a paragraph, short ones keep breaks."""
    if not lines:
        return ""
    block_width = max(l.width for l in lines)
    out = ""
    previous: _Line | None = None
    for line in lines:
        text = line.text
        if text.startswith(BULLETS):
            text = "- " + text[1:].lstrip()
        if previous is None:
            out = text
        elif text.startswith("- "):
            out += "\n" + text
        elif previous.width >= FULL_LINE_FRACTION * block_width:
            # Paragraph continues. "multi-" + "user" -> "multi-user" (no space).
            out += text if out.endswith("-") else " " + text
        else:
            out += "\n" + text
        previous = line
    return out
