# Runs the unit tests and the full HTTP workflow check in a throwaway MySQL instance.
#   powershell -ExecutionPolicy Bypass -File .\Verify-on-Windows.ps1
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$venvPy = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPy)) { Write-Host "Run Start-Reversal-Desk.ps1 once first to create .venv." -ForegroundColor Red; exit 1 }
& $venvPy -m pip install --disable-pip-version-check -q -r requirements-dev.txt
$env:NO_PROXY = '127.0.0.1,localhost'
Write-Host "`nUnit tests" -ForegroundColor Cyan
& $venvPy -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host "`nWorkflow check (temporary database)" -ForegroundColor Cyan
& $venvPy -u checks\verify_workflow.py
exit $LASTEXITCODE
