@echo off
setlocal
"%~dp0MithiOffline\python.exe" -B -X utf8 "%~dp0install.py" --wizard --restore
set "code=%errorlevel%"
pause
exit /b %code%
