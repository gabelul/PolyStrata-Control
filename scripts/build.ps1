param(
    [string]$Python = ''
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

if (-not $Python) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) {
        $Python = $cmd.Source
    } elseif (Test-Path 'C:\Users\gabif\scoop\apps\python\current\python.exe') {
        $Python = 'C:\Users\gabif\scoop\apps\python\current\python.exe'
    } else {
        throw 'Python not found. Pass -Python <path-to-python.exe>.'
    }
}

$bpy = Join-Path $repo '.venv-build\Scripts\python.exe'
if (-not (Test-Path $bpy)) {
    & $Python -m venv .venv-build
}

$icon = Join-Path $repo 'assets\polystrata.ico'
$app = Join-Path $repo 'src\polystrata_gui.pyw'
$dist = Join-Path $repo 'dist'
$work = Join-Path $repo 'build\pyinstaller'
$spec = Join-Path $repo 'build'

& $bpy -m pip install --disable-pip-version-check -q pyinstaller

Get-Process PolyStrata -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 400

& $bpy -m PyInstaller --noconfirm --clean --onefile --noconsole `
    --name PolyStrata `
    --icon $icon `
    --add-data "$icon;." `
    --distpath $dist `
    --workpath $work `
    --specpath $spec `
    $app

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }
Write-Host "Built $repo\dist\PolyStrata.exe"
