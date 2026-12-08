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
| `converter.py` | Core conversion logic (no UI): naming, clash handling, error reporting |
| `tests/` | Automated tests for the converter |
