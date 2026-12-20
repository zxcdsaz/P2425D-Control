@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/5] 单元测试
python -m unittest discover -s tests -v || exit /b 1
echo [2/5] 插件离线测试
node daozai-plugin\fixtures\test_actions.cjs >nul || exit /b 1
echo [3/5] 构建桥接版
python -m PyInstaller --clean --noconfirm P2425D_Bridge.spec || exit /b 1
echo [4/5] 构建完整图形版
python -m PyInstaller --clean --noconfirm P2425D_Control.spec || exit /b 1
echo [5/5] 构建桌面浮条版
python -m PyInstaller --clean --noconfirm P2425D_Edge.spec || exit /b 1
echo 完成：dist\P2425D Control.exe、dist\P2425D Edge.exe、dist\P2425D Bridge.exe
