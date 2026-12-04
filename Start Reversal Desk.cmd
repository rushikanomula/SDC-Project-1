@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -m venv .venv
  if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -c "import fastapi,uvicorn,mysql.connector,sklearn,pandas,joblib,python_multipart; assert sklearn.__version__ == '1.9.1'" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto error
)
if not defined MYSQL_USER (
  echo.
  echo MySQL connection settings
  echo Press Enter to use username root. Enter your MySQL username only if it is different.
  set /p "MYSQL_USER=MySQL username [root]: "
  if not defined MYSQL_USER set "MYSQL_USER=root"
  set /p "MYSQL_HOST=MySQL host [127.0.0.1]: "
  if not defined MYSQL_HOST set "MYSQL_HOST=127.0.0.1"
  set /p "MYSQL_PORT=MySQL port [3306]: "
  if not defined MYSQL_PORT set "MYSQL_PORT=3306"
  set /p "MYSQL_DATABASE=Database [reversal_desk]: "
  if not defined MYSQL_DATABASE set "MYSQL_DATABASE=reversal_desk"
  set /p "MYSQL_PASSWORD=MySQL password (input visible): "
  if defined MYSQL_PASSWORD set "MYSQL_PWD=%MYSQL_PASSWORD%"
)
".venv\Scripts\python.exe" -u start.py
if errorlevel 1 goto error
exit /b 0
:error
echo The app could not start. Read the message above and the setup section in README.md.
pause
exit /b 1
