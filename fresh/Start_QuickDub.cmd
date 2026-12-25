@echo off
cd /d "%~dp0"
"MithiOffline\python.exe" -B -X utf8 "App\server.py"
if errorlevel 1 pause
