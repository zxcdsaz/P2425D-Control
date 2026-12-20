@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\P2425D Edge.exe" (
  start "" "dist\P2425D Edge.exe" %*
) else (
  python edge_main.py %*
)
