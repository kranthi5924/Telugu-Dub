@echo off
"%~dp0MithiOffline\python.exe" -B -X utf8 "%~dp0install.py" --pro
if errorlevel 1 pause
