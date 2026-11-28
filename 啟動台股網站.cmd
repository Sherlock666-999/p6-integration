@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0ops\p6.ps1" start -OpenBrowser -ReadOnlyAcceptance
if errorlevel 1 pause
