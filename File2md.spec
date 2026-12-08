# PyInstaller build recipe for File2md. Build with:  .\build.ps1
# Produces dist\File2md\File2md.exe plus its _internal folder.
# A folder build starts much faster than a single-file .exe, which would unpack
# ~500 MB of libraries to a temp folder on every launch.

import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

project = Path(SPECPATH)
version = re.search(r'__version__ = "([^"]+)"', (project / "version.py").read_text()).group(1)
numbers = tuple(int(n) for n in version.split(".")) + (0,) * (4 - len(version.split(".")))

# Shown in the .exe's Properties > Details tab.
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers, mask=0x3F, flags=0x0,
                      OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", "File2md - convert documents to Markdown"),
            StringStruct("ProductName", "File2md"),
            StringStruct("FileVersion", version),
            StringStruct("ProductVersion", version),
            StringStruct("InternalName", "File2md"),
            StringStruct("OriginalFilename", "File2md.exe"),
            StringStruct("LegalCopyright", "Copyright (c) 2026 Luque. MIT License."),
        ])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

datas = [("assets/app.ico", "assets")]
# magika (MarkItDown's file-type detector) loads its AI model from files next to
# its code; pdfminer needs its character maps; markitdown has small data files.
for package in ("magika", "markitdown", "pdfminer"):
    datas += collect_data_files(package)

# MarkItDown loads some converters only when needed; include them all.
hiddenimports = collect_submodules("markitdown")

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "PySide6.Qt3DCore",
              "PySide6.QtWebEngineCore", "PySide6.QtQuick", "PySide6.QtQml"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="File2md",
    icon="assets/app.ico",
    version=version_info,
    console=False,  # windowed app: no black console window
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="File2md", upx=False)
