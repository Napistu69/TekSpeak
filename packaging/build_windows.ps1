<#
TekSpeak Windows build - the same steps as .github/workflows/windows-ci.yml, for running on your own PC.

Run from the repo folder in PowerShell:
    powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
Options:
    -SkipTests       build without running the test suite
    -SkipInstaller   make only the portable zip
    -Python <cmd>    Python 3.12 (default: "py -3.12")

Makes dist\TekSpeak\TekSpeak.exe and, in release\, TekSpeak-<version>-win64-setup.exe,
TekSpeak-<version>-win64-portable.zip and SHA256SUMS.txt. Touches nothing outside this folder except pip's cache.
#>
param(
    [switch]$SkipTests,
    [switch]$SkipInstaller,
    [string]$Python = "py -3.12"
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
function Step($t) { Write-Host "`n== $t ==" -ForegroundColor DarkYellow }
function Run($cmd) {
    Write-Host "> $cmd"
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    try { Invoke-Expression $cmd } finally { $ErrorActionPreference = $prev }
    if ($LASTEXITCODE -ne 0) { throw "Failed (exit $LASTEXITCODE): $cmd" }
}
function PythonCmd($spec) {
    if (Test-Path -LiteralPath $spec) { return "& '$((Resolve-Path -LiteralPath $spec).Path)'" }
    return $spec
}

Step "1/5  Python virtual environment (.venv-build)"
if (!(Test-Path .venv-build\Scripts\python.exe)) { Run "$(PythonCmd $Python) -m venv .venv-build" }
$py = (Resolve-Path .venv-build\Scripts\python.exe).Path
Run "& '$py' -m pip install --upgrade pip"
Run "& '$py' -m pip install -e `".[dev]`""

if (-not $SkipTests) {
    Step "2/5  Tests"
    $env:QT_QPA_PLATFORM = "offscreen"
    Run "& '$py' -m pytest -q"
    Remove-Item Env:QT_QPA_PLATFORM
} else { Step "2/5  Tests skipped (-SkipTests)" }

Step "3/5  PyInstaller one-folder build"
Run "& '$py' -m PyInstaller packaging\tekspeak.spec --noconfirm"

Step "4/5  Smoke test the built program"
$p = Start-Process -FilePath dist\TekSpeak\TekSpeak.exe -ArgumentList "--diagnose", "diagnose.json" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "--diagnose failed (exit $($p.ExitCode))" }
Get-Content diagnose.json
$p = Start-Process -FilePath dist\TekSpeak\TekSpeak.exe -ArgumentList "--smoke-gui" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "GUI smoke test failed (exit $($p.ExitCode))" }
if (Get-ChildItem -Recurse dist\TekSpeak | Where-Object { $_.Name -match "(?i)espeak|phonemizer|asio|num2words|misaki" }) {
    throw "A GPL or non-open component was bundled"
}

Step "5/5  Installer, portable zip and SHA256SUMS.txt"
$v = (& $py -c "import sys; sys.path.insert(0,'src'); from tekspeak.branding import APP_VERSION; print(APP_VERSION)").Trim()
if (-not $SkipInstaller -and -not (Get-Command iscc -ErrorAction SilentlyContinue)) { choco install innosetup -y --no-progress }
& "$PSScriptRoot\make_release.ps1" -AppDir dist\TekSpeak -Version $v -OutDir release -SkipInstaller:$SkipInstaller
Write-Host "`nDone: release\" -ForegroundColor Green
