"""Tests for converter.py. Run with:  python -m pytest"""

import sys
from pathlib import Path

import pytest
from markitdown import MarkItDown
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from converter import choose_output_path, convert_files  # noqa: E402


@pytest.fixture(scope="session")
def md():
    # Creating MarkItDown is slow, so share one across all tests.
    return MarkItDown()


def make_html(path: Path, heading: str = "Hello") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"<html><body><h1>{heading}</h1><p>Some <b>bold</b> text.</p></body></html>",
                    encoding="utf-8")
    return path


def make_xlsx(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    wb.active.append(["Item", "Cost"])
    wb.active.append(["Keyboard", 49.99])
    wb.save(path)
    return path


def test_converts_and_names_output_after_source(tmp_path, md):
    src = make_html(tmp_path / "in" / "page.html")
    out = tmp_path / "out"

    [r] = convert_files([src], out, markitdown=md)

    assert r.success
    assert r.output == out / "page.md"
    text = r.output.read_text(encoding="utf-8")
    assert "# Hello" in text and "**bold**" in text


def test_creates_missing_output_folder(tmp_path, md):
    src = make_html(tmp_path / "page.html")
    out = tmp_path / "does" / "not" / "exist"

    [r] = convert_files([src], out, markitdown=md)

    assert r.success and out.is_dir()


def test_same_name_from_different_folders_does_not_clash(tmp_path, md):
    a = make_html(tmp_path / "a" / "notes.html", "From A")
    b = make_html(tmp_path / "b" / "notes.html", "From B")
    out = tmp_path / "out"

    ra, rb = convert_files([a, b], out, markitdown=md)

    assert ra.output.name == "notes.md"
    assert rb.output.name == "notes (html).md"
    assert "From A" in ra.output.read_text(encoding="utf-8")
    assert "From B" in rb.output.read_text(encoding="utf-8")


def test_existing_file_is_kept_without_overwrite(tmp_path, md):
    src = make_html(tmp_path / "page.html")
    out = tmp_path / "out"
    out.mkdir()
    (out / "page.md").write_text("OLD", encoding="utf-8")

    [r] = convert_files([src], out, markitdown=md)

    assert r.output.name == "page (html).md"
    assert (out / "page.md").read_text(encoding="utf-8") == "OLD"


def test_same_name_different_types_adds_file_type(tmp_path, md):
    html = make_html(tmp_path / "report.html")
    xlsx = make_xlsx(tmp_path / "report.xlsx")

    rh, rx = convert_files([html, xlsx], tmp_path / "out", markitdown=md)

    assert rh.output.name == "report.md"
    assert rx.output.name == "report (xlsx).md"


def test_third_clash_adds_number_after_file_type(tmp_path, md):
    files = [make_html(tmp_path / d / "notes.HTML", d) for d in ("a", "b", "c")]

    results = convert_files(files, tmp_path / "out", markitdown=md)

    assert [r.output.name for r in results] == ["notes.md", "notes (html).md", "notes (html) (1).md"]


def test_file_without_extension_gets_number(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "README.md").write_text("existing", encoding="utf-8")

    path = choose_output_path(out, tmp_path / "README", overwrite=False, taken=set())

    assert path.name == "README (1).md"


def test_save_next_to_original_files(tmp_path, md):
    a = make_html(tmp_path / "a" / "one.html")
    b = make_xlsx(tmp_path / "b" / "two.xlsx")

    ra, rb = convert_files([a, b], None, markitdown=md)

    assert ra.output == tmp_path / "a" / "one.md"
    assert rb.output == tmp_path / "b" / "two.md"


def test_existing_file_is_replaced_with_overwrite(tmp_path, md):
    src = make_html(tmp_path / "page.html")
    out = tmp_path / "out"
    out.mkdir()
    (out / "page.md").write_text("OLD", encoding="utf-8")

    [r] = convert_files([src], out, overwrite=True, markitdown=md)

    assert r.output == out / "page.md"
    assert "# Hello" in r.output.read_text(encoding="utf-8")


def test_bad_files_are_reported_and_batch_continues(tmp_path, md):
    good1 = make_html(tmp_path / "good1.html")
    missing = tmp_path / "missing.pdf"
    damaged = tmp_path / "damaged.xlsx"
    damaged.write_bytes(b"PK\x03\x04 this is not a real spreadsheet \x00\x01\x02")
    good2 = make_xlsx(tmp_path / "good2.xlsx")

    results = convert_files([good1, missing, damaged, good2], tmp_path / "out", markitdown=md)

    assert [r.success for r in results] == [True, False, False, True]
    assert results[1].error == "File not found."
    assert results[2].error  # some readable message
    assert results[2].output is None
    assert "| Keyboard |" in results[3].output.read_text(encoding="utf-8")


def test_duplicate_inputs_are_converted_once(tmp_path, md):
    src = make_html(tmp_path / "page.html")

    results = convert_files([src, src], tmp_path / "out", markitdown=md)

    assert len(results) == 1
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["page.md"]


def test_progress_callback_reports_each_file(tmp_path, md):
    files = [make_html(tmp_path / f"p{i}.html") for i in range(3)]
    calls = []

    convert_files(files, tmp_path / "out", markitdown=md,
                  on_progress=lambda done, total, r: calls.append((done, total, r.source.name)))

    assert calls == [(1, 3, "p0.html"), (2, 3, "p1.html"), (3, 3, "p2.html")]


def test_should_stop_ends_batch_early(tmp_path, md):
    files = [make_html(tmp_path / f"p{i}.html") for i in range(5)]
    done = []

    results = convert_files(files, tmp_path / "out", markitdown=md,
                            on_progress=lambda d, t, r: done.append(d),
                            should_stop=lambda: len(done) >= 2)

    assert len(results) == 2
