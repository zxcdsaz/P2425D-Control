@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\P2425D Control.exe" (
  start "" "dist\P2425D Control.exe" %*
) else (
  python main.py %*
)
