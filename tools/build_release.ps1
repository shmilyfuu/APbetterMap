param(
    [switch]$IncludeMaps
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$version = python -c "from bsm.version import VERSION; print(VERSION)"
if ($LASTEXITCODE -ne 0) { throw 'Cannot read version' }
$version = $version.Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid version' }
python -m PyInstaller --noconfirm --clean --onedir --windowed --name APbetterMap --icon assets/app.ico --add-data "assets;assets" --add-data "bsm/web;bsm/web" --collect-all windows_capture --collect-submodules winrt --distpath dist --workpath build app.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
$dist = Join-Path $PWD 'dist/APbetterMap'
if (-not (Test-Path (Join-Path $dist 'APbetterMap.exe'))) { throw 'Missing executable' }
if ($IncludeMaps) {
    foreach ($name in @('tiles', 'poi', 'native')) {
        $source = Join-Path $PWD "maps/$name"
        if (Test-Path $source) {
            New-Item -ItemType Directory -Force (Join-Path $dist 'maps') | Out-Null
            Copy-Item -LiteralPath $source -Destination (Join-Path $dist 'maps') -Recurse -Force
        }
    }
}
$releaseDir = Join-Path $PWD 'release'
New-Item -ItemType Directory -Force $releaseDir | Out-Null
$suffix = if ($IncludeMaps) { 'full' } else { 'portable' }
$zip = Join-Path $releaseDir "APbetterMap-v$version-win64-$suffix.zip"
Compress-Archive -Path (Join-Path $dist '*') -DestinationPath $zip -Force
Get-FileHash -Algorithm SHA256 $zip | ForEach-Object {
    "$($_.Hash.ToLower())  $(Split-Path -Leaf $zip)" | Set-Content -Encoding ascii "$zip.sha256"
}
Write-Output $zip
