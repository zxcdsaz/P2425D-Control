# -*- mode: python ; coding: utf-8 -*-
# 构建：python -m PyInstaller --clean --noconfirm "P2425D Bridge.spec"
# 产物：dist/P2425D Bridge.exe（控制台程序，仅标准库 + ctypes，无 Qt 依赖）

a = Analysis(
    ['bridge_main.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6', 'tkinter', 'unittest', 'pydoc', 'test',
        'numpy', 'PIL', 'pymupdf', 'pydicom', 'onnxruntime',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='P2425D Bridge',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/app.ico'],
)
