# MarkItDown App

A desktop app for converting documents (PDF, Word, PowerPoint, Excel, HTML, CSV, ...)
to Markdown using Microsoft's [MarkItDown](https://github.com/microsoft/markitdown).
You pick the files and the output folder; the app writes one `.md` file per input.

## Setup

Requires Python 3.10+ (developed on 3.12).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Usage

Desktop app:

```powershell
.\.venv\Scripts\python.exe app.py
```

1. Click **Add files…** or drag files from File Explorer onto the list.
2. Click **Browse…** to choose where the `.md` files are saved, or tick
   **Save each .md next to its original file**.
3. Click **Convert**. Each file shows its status; failures say why. **Stop** ends the
   batch after the current file. Double-click a converted file to open its `.md`.

The app remembers the output folder, both checkboxes, the window size and position,
and the last folder you added files from (stored in the Windows registry under
`HKEY_CURRENT_USER\Software\MarkItDownApp`).

Command line (no window):

```powershell
.\.venv\Scripts\python.exe converter.py file1.pdf file2.docx [-o OUTPUT_FOLDER] [--overwrite]
```

Without `-o`, each `.md` is saved next to its original file.

### PDF reading

PDFs have two reading modes (the **PDF reading** setting in the app, `--pdf-mode` on the
command line):

- **Text-first** (default, `pdf_text.py`): reads with pdfminer's layout analysis, so
  multi-column papers stay in reading order. Removes sideways margin text, running
  headers/footers and page numbers, joins lines into paragraphs, and marks each page
  with an invisible `<!-- page N -->` comment. No Markdown headings or tables.
- **MarkItDown default**: MarkItDown's own reader. It can turn real tables into
  Markdown tables, but if any page looks like a table it reads the whole document
  straight across each line, which merges the columns of two-column papers.

PDFs with no text (scans) are reported as needing OCR rather than saved empty.

### Output names

`report.pdf` becomes `report.md`. If that name is taken (by another file in the same
batch, or an existing file when overwrite is off), the file type is added:
`report (pdf).md`, then a number: `report (pdf) (1).md`.

## Building the .exe

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Runs the tests, builds `dist\MarkItDownApp\MarkItDownApp.exe` with PyInstaller (recipe in
`MarkItDownApp.spec`), and zips the folder to `dist\MarkItDownApp.zip`. The `.exe` needs
the `_internal` folder next to it, so share or move the whole `MarkItDownApp` folder (or
the zip), not the `.exe` alone. No Python install is needed on the target PC.

The `.exe` also has a command-line mode with the same options as `converter.py`:

```powershell
Start-Process .\dist\MarkItDownApp\MarkItDownApp.exe -ArgumentList '--cli', 'file.pdf', '-o', 'out' -Wait
```

Unexpected errors are logged to `%LOCALAPPDATA%\MarkItDownApp\error.log`.
To change the icon, edit and run `tools\make_icon.py`.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Project layout

| File | Purpose |
|---|---|
| `app.py` | PySide6 desktop window; runs conversions in a background thread |
| `converter.py` | Core conversion logic (no UI): naming, clash handling, error reporting |
| `pdf_text.py` | Text-first PDF reader for papers and multi-column layouts |
| `tests/` | Automated tests for the converter, the PDF reader and the window |
| `MarkItDownApp.spec`, `build.ps1` | PyInstaller recipe and build script |
| `assets/`, `tools/make_icon.py` | App icon and the script that draws it |
