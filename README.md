# File2md

**Convert documents to Markdown on Windows. Pick or drop your files, choose a folder, click Convert.**

File2md is a small desktop app built on Microsoft's [MarkItDown](https://github.com/microsoft/markitdown).
It turns PDFs, Word, PowerPoint, Excel, HTML and more into clean `.md` files, and it has
its own PDF reader that keeps two-column academic papers in the right reading order.

![File2md window after converting six files](assets/screenshot.png)

## Download

1. Go to the [latest release](../../releases/latest) and download
   `File2md-<version>-windows-x64.zip`.
2. Unzip it anywhere (for example into `Documents`).
3. Open the `File2md` folder and double-click **File2md.exe**.

No installation or Python needed. Windows 10/11, 64-bit.

> **"Windows protected your PC"?** File2md isn't code-signed (signing certificates are
> paid), so Windows SmartScreen may warn the first time. Click **More info → Run anyway**.
> You can check the download against the `.sha256` file published with each release.

Keep `File2md.exe` inside its folder: it needs the `_internal` folder next to it. To start
it more easily, right-click `File2md.exe` → **Send to → Desktop (create shortcut)**.

## Features

- **Drag and drop** files from File Explorer, or use **Add files…**
- **Batch conversion** with a status for each file, a progress bar and a Stop button
- **Save to a folder** of your choice, or **next to each original file**
- **Never overwrites by accident**: if `report.md` exists, the new file becomes
  `report (pdf).md` (or tick *Overwrite* to replace)
- **Paper-friendly PDF reading** (see below)
- **Clear errors**: damaged, password-protected or scanned files say why they failed;
  one bad file never stops the batch
- **Remembers your settings** (output folder, options, window size)
- **Private**: everything runs on your PC. Files are never uploaded anywhere.

## Supported files

PDF, Word (`.docx`), PowerPoint (`.pptx`), Excel (`.xlsx`, `.xls`), HTML, CSV, JSON, XML,
plain text, EPUB, Outlook messages (`.msg`), Jupyter notebooks and ZIP archives (their
contents are converted).

## PDF reading

The **PDF reading** setting has two modes:

| Mode | Best for | What it does |
|---|---|---|
| **Text-first** (default) | Papers, reports, multi-column layouts | Keeps columns in reading order; removes repeated headers/footers, page numbers and sideways margin text; joins lines into paragraphs; marks pages with an invisible `<!-- page N -->` comment |
| **MarkItDown default** | PDFs with simple tables | Can turn tables into Markdown tables, but on two-column papers it often merges the columns line by line |

**Limitations:** scanned PDFs (images of text) have no text to extract and need OCR, which
File2md doesn't do. Equations drawn as images and figures aren't included, and the
text-first mode doesn't create Markdown headings or tables.

## Command line

`File2md.exe` can also convert without opening a window:

```powershell
Start-Process .\File2md.exe -ArgumentList '--cli', 'paper.pdf', 'notes.docx', '-o', 'out' -Wait
```

Options: `-o FOLDER` (default: next to each file), `--overwrite`, `--pdf-mode text|markitdown`.

## Troubleshooting

Unexpected errors are shown on screen and saved to `%LOCALAPPDATA%\File2md\error.log`.
Please include that file when [reporting a problem](../../issues).

---

## Building from source

Requires Python 3.10+ (developed on 3.12) on Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py                 # run the app
.\.venv\Scripts\python.exe -m pytest              # run the tests
powershell -ExecutionPolicy Bypass -File .\build.ps1   # build the release zip
```

`build.ps1` runs the tests, builds `dist\File2md\File2md.exe` with PyInstaller (recipe in
`File2md.spec`), adds license files, and creates `dist\File2md-<version>-windows-x64.zip`
plus its `.sha256` checksum. The version number lives in `version.py`.

| File | Purpose |
|---|---|
| `app.py` | PySide6 desktop window; runs conversions in a background thread |
| `converter.py` | Core conversion logic (no UI): naming, clash handling, errors, `--cli` |
| `pdf_text.py` | Text-first PDF reader for papers and multi-column layouts |
| `version.py` | The app's version number |
| `tests/` | Automated tests for the converter, the PDF reader and the window |
| `File2md.spec`, `build.ps1` | PyInstaller recipe and build script |
| `tools/collect_licenses.py` | Writes third-party notices and license files into the build |
| `tools/make_icon.py`, `assets/` | Draws the app icon; icon and screenshot |
| `licenses/` | Full LGPL-3.0, GPL-3.0 and Apache-2.0 texts included in releases |

## License and credits

File2md is released under the [MIT License](LICENSE).

It's built on [MarkItDown](https://github.com/microsoft/markitdown) (MIT),
[pdfminer.six](https://github.com/pdfminer/pdfminer.six) (MIT) and
[Qt for Python / PySide6](https://doc.qt.io/qtforpython/) (LGPL-3.0), among others.
Each release includes `THIRD_PARTY_NOTICES.txt` and a `licenses` folder covering every
bundled package.

File2md is an independent project and is not affiliated with or endorsed by Microsoft.
