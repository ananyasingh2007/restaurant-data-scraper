# CreateZip.ps1 - Run this to package RestaurantScraper for GitHub
# Right-click this file → "Run with PowerShell"

$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$dest = Join-Path (Split-Path -Parent $src) "GitHub_Task2.zip"

if (Test-Path $dest) { Remove-Item $dest }

$files = @(
    "config\config.yaml",
    "src\__init__.py",
    "src\logger_setup.py",
    "src\data_loader.py",
    "src\menu_scraper.py",
    "src\links_scraper.py",
    "src\validator.py",
    "src\output_handler.py",
    "main.py",
    "requirements.txt",
    "README.md"
)

Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open($dest, 'Create')

foreach ($f in $files) {
    $fullPath = Join-Path $src $f
    if (Test-Path $fullPath) {
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $fullPath, $f) | Out-Null
        Write-Host "Added: $f"
    } else {
        Write-Host "MISSING: $f"
    }
}

$zip.Dispose()
Write-Host "`nDone! ZIP saved to: $dest"
Read-Host "Press Enter to close"
