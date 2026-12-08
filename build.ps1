# Build File2md into dist\File2md and package it for a GitHub release.
# Usage (from the project folder):
#   powershell -ExecutionPolicy Bypass -File .\build.ps1             (runs tests first)
#   powershell -ExecutionPolicy Bypass -File .\build.ps1 -SkipTests
# Output:
#   dist\File2md\File2md.exe                         the app (needs the whole folder)
#   dist\File2md-<version>-windows-x64.zip           upload this to the release
#   dist\File2md-<version>-windows-x64.zip.sha256    checksum, upload it too
param([switch]$SkipTests)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = ".\.venv\Scripts\python.exe"
$version = (& $python -c "from version import __version__; print(__version__)").Trim()

if (-not $SkipTests) {
    Write-Host "Running tests..."
    & $python -m pytest -q -p no:cacheprovider
    if ($LASTEXITCODE -ne 0) { throw "Tests failed; not building." }
}

Write-Host "Building File2md $version with PyInstaller (this takes a few minutes)..."
& $python -m PyInstaller File2md.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

Write-Host "Adding license files..."
& $python tools\collect_licenses.py dist\File2md
if ($LASTEXITCODE -ne 0) { throw "Collecting licenses failed." }

$zip = "dist\File2md-$version-windows-x64.zip"
Remove-Item "dist\File2md-*-windows-x64.zip*" -ErrorAction SilentlyContinue
Compress-Archive -Path "dist\File2md" -DestinationPath $zip
$hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
Set-Content -Path "$zip.sha256" -Value "$hash  $(Split-Path $zip -Leaf)" -Encoding ascii

$size = (Get-ChildItem "dist\File2md" -Recurse | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("Done: dist\File2md\File2md.exe ({0:N0} MB folder)" -f $size)
Write-Host ("      {0} ({1:N0} MB), SHA-256 {2}" -f $zip, ((Get-Item $zip).Length / 1MB), $hash)
