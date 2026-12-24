@echo off
cd /d "%~dp0"
python -X utf8 chat_zh.py
if errorlevel 1 pause
