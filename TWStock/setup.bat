@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" goto install
where py >nul 2>&1
if errorlevel 1 goto fallback
py -3 -m venv ".venv"
if not errorlevel 1 goto install
:fallback
python -m venv ".venv" || goto pyfail
:install
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirement.txt || goto pipfail
if not exist .env (
    echo Dedicated database setup required before the first start.
    echo Configure .env with your local MySQL SELECT account. Follow README.md, then run setup.bat again.
    exit /b 2
)
".venv\Scripts\python.exe" -X utf8 app.py --check
if errorlevel 1 goto dbfail
echo Ready. Run start.bat
exit /b 0
:pyfail
echo Install Python 3.10 or 3.12 with venv and add it to PATH.
exit /b 1
:pipfail
echo Check network access to PyPI and Python version. Retry setup.bat.
exit /b 1
:dbfail
echo Verify .env, MySQL, schema.sql, live feed ingestion and an available local web port.
exit /b 1
