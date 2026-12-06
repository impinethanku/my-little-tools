param(
    [string]$Python = 'python',
    [string]$OutputDirectory = (Join-Path $PSScriptRoot 'dist')
)

$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'clipnukki.py'
$icon = Join-Path $PSScriptRoot 'clipnukki.ico'
$output = [IO.Path]::GetFullPath($OutputDirectory)
$scratch = Join-Path ([IO.Path]::GetTempPath()) ("clipnukki-build-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $scratch | Out-Null

& $Python -m PyInstaller --noconfirm --onefile --windowed --name ClipNukki `
    --icon $icon --add-data "$icon;." --exclude-module tkinter `
    --specpath $scratch --workpath (Join-Path $scratch 'work') --distpath $output $source
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE."
}
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $output 'ClipNukki.exe')
