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
2. Click **Browse…** to choose where the `.md` files are saved.
3. Click **Convert**. Each file shows its status; failures say why. **Stop** ends the
   batch after the current file. Double-click a converted file to open its `.md`.

Command line (no window):

```powershell
.\.venv\Scripts\python.exe converter.py OUTPUT_FOLDER file1.pdf file2.docx [--overwrite]
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Project layout

| File | Purpose |
|---|---|
| `app.py` | PySide6 desktop window; runs conversions in a background thread |
| `converter.py` | Core conversion logic (no UI): naming, clash handling, error reporting |
| `tests/` | Automated tests for the converter and the window |
