"""Shared test setup. pytest loads this before any test module."""

import os

# Run Qt without showing windows.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# The offscreen platform finds no fonts on Windows by default, so text drawn into
# generated test PDFs would be missing. Point it at the system font folder.
_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
if os.path.isdir(_fonts):
    os.environ.setdefault("QT_QPA_FONTDIR", _fonts)
