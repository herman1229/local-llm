@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -X utf8 -m resilience.rag --case examples/case2.input.json
if errorlevel 1 pause
