@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0compress.ps1" -Mode Manual %*
set "compress_exit=%errorlevel%"
if not defined VIDEO_COMPRESS_NO_PAUSE pause
exit /b %compress_exit%
