# Build MarkItDown App into dist\MarkItDownApp and zip it for sharing.
# Usage (from the project folder):  .\build.ps1          (runs tests first)
#                                   .\build.ps1 -SkipTests
param([switch]$SkipTests)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = ".\.venv\Scripts\python.exe"

if (-not $SkipTests) {
    Write-Host "Running tests..."
    & $python -m pytest -q -p no:cacheprovider
    if ($LASTEXITCODE -ne 0) { throw "Tests failed; not building." }
}

Write-Host "Building with PyInstaller (this takes a few minutes)..."
& $python -m PyInstaller MarkItDownApp.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

$zip = "dist\MarkItDownApp.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path "dist\MarkItDownApp" -DestinationPath $zip

$size = (Get-ChildItem "dist\MarkItDownApp" -Recurse | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("Done: dist\MarkItDownApp\MarkItDownApp.exe ({0:N0} MB folder), zipped to {1} ({2:N0} MB)" -f $size, $zip, ((Get-Item $zip).Length / 1MB))
