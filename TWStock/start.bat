@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" goto fail
if not exist .env goto fail
".venv\Scripts\python.exe" -c "import flask, mysql.connector, dotenv" || goto fail
".venv\Scripts\python.exe" -X utf8 launch.py
if errorlevel 1 goto fail
start "" http://127.0.0.1:8126/
exit /b %errorlevel%
:fail
echo Run setup.bat and configure .env first. See README.md
exit /b 1
