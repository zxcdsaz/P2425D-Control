@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\P2425D Bridge.exe" (
  "dist\P2425D Bridge.exe" %*
) else (
  python bridge_main.py %*
)
