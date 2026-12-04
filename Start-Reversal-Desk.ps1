# Reversal Desk launcher for Windows PowerShell.
# Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File .\Start-Reversal-Desk.ps1
# Creates .venv on first run, installs requirements, asks for MySQL settings,
# starts the app and opens the browser when it is ready.
param(
    [int]$Port = 8765,
    [switch]$PrepareOnly
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Fail($msg) {
    Write-Host ""
    Write-Host "  $msg" -ForegroundColor Red
    Write-Host "  See the Windows section in README.md." -ForegroundColor Red
    Read-Host "Press Enter to close"
    exit 1
}

Write-Host ""
Write-Host "  Reversal Desk" -ForegroundColor Cyan
Write-Host "  -------------"

# 1. Python
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { Fail "Python launcher 'py' not found. Install Python 3.11+ from python.org and tick 'Add to PATH'." }

$venvPy = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPy)) {
    Write-Host "  Creating virtual environment (first run only)..."
    & py -m venv .venv
    if ($LASTEXITCODE -ne 0) { Fail "Could not create .venv." }
}

# 2. Dependencies
& $venvPy -c "import fastapi,uvicorn,mysql.connector,sklearn,pandas,joblib,python_multipart; assert sklearn.__version__ == '1.9.1'" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "  Installing Python packages (first run only, a few minutes)..."
    & $venvPy -m pip install --disable-pip-version-check -r requirements.txt
    if ($LASTEXITCODE -ne 0) { Fail "pip install failed. Check your internet connection." }
}

# 3. MySQL settings (skipped if MYSQL_USER is already set in this session)
if (-not $env:MYSQL_USER) {
    Write-Host ""
    Write-Host "  MySQL connection settings. Press Enter to accept the value in brackets."
    $u = Read-Host "  MySQL username [root]";              if (-not $u) { $u = 'root' }
    $h = Read-Host "  MySQL host [127.0.0.1]";             if (-not $h) { $h = '127.0.0.1' }
    $p = Read-Host "  MySQL port [3306]";                  if (-not $p) { $p = '3306' }
    $d = Read-Host "  Database [reversal_desk]";           if (-not $d) { $d = 'reversal_desk' }
    $secure = Read-Host "  MySQL password (hidden)" -AsSecureString
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
    $env:MYSQL_USER = $u; $env:MYSQL_HOST = $h; $env:MYSQL_PORT = $p; $env:MYSQL_DATABASE = $d
    if ($plain) { $env:MYSQL_PASSWORD = $plain; $env:MYSQL_PWD = $plain }
}

# 4. Open the browser once the server answers.
$url = "http://127.0.0.1:$Port/"
if (-not $PrepareOnly) {
    $null = Start-Job -ArgumentList $url, $PSScriptRoot -ScriptBlock {
        param($url, $root)
        for ($i = 0; $i -lt 300; $i++) {
            try { Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2 | Out-Null; Start-Process $url; break }
            catch { Start-Sleep -Seconds 2 }
        }
    }
    Write-Host ""
    Write-Host "  First run imports 406,829 invoice lines; this can take a few minutes."
    Write-Host "  Your browser opens at $url when the app is ready."
    Write-Host "  Stop the app with Ctrl+C."
    Write-Host ""
}

# 5. Start
$args2 = @('-u', 'start.py', '--port', $Port)
if ($PrepareOnly) { $args2 += '--prepare-only' }
& $venvPy @args2
if ($LASTEXITCODE -ne 0) { Fail "The app stopped with an error. Read the message above." }
