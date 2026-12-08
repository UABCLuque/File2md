# PyInstaller build recipe for MarkItDown App. Build with:  .\build.ps1
# Produces dist\MarkItDownApp\MarkItDownApp.exe plus its _internal folder.
# A folder build starts much faster than a single-file .exe, which would unpack
# ~500 MB of libraries to a temp folder on every launch.

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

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
    name="MarkItDownApp",
    icon="assets/app.ico",
    console=False,  # windowed app: no black console window
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="MarkItDownApp", upx=False)
