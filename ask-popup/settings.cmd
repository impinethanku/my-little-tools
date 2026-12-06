@echo off
rem Opens the Ask Popup settings window. Double-click this file or run it from a terminal.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw "%~dp0ask_popup.py" settings %*) || (python "%~dp0ask_popup.py" settings %*)
