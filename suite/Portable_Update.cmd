@echo off
"%~dp0MithiOffline\python.exe" -B -X utf8 "%~dp0install.py" --portable
if errorlevel 1 pause
