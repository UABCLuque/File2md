# Changelog

## 1.0.0 (first release)

- Convert PDF, Word, PowerPoint, Excel, HTML, CSV, JSON, XML, EPUB, Outlook messages,
  notebooks and ZIP archives to Markdown, powered by Microsoft MarkItDown
- Drag and drop, batch conversion with per-file status, progress bar and Stop
- Save to a chosen folder or next to each original file
- Safe naming: existing files are kept and the new one is saved as `name (pdf).md`,
  unless *Overwrite* is ticked
- Text-first PDF reader for academic papers: keeps columns in order, removes repeated
  headers/footers, page numbers and sideways margin text
- Clear messages for scanned, password-protected and damaged files
- Remembers the output folder, options and window size
- Command-line mode: `File2md.exe --cli FILES [-o FOLDER] [--overwrite] [--pdf-mode text|markitdown]`
