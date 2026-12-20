# -*- mode: python ; coding: utf-8 -*-
# 构建：python -m PyInstaller --clean --noconfirm "P2425D Control.spec"
# 产物：dist/P2425D Control.exe（图形界面 + 内置岛仔插件本机桥接）

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('assets/app.ico', 'assets'),
        ('assets/app.png', 'assets'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineQuick',
        'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtQuickControls2',
        'PySide6.Qt3DCore', 'PySide6.Qt3DRender', 'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets',
        'PySide6.QtSql', 'PySide6.QtTest', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets', 'PySide6.QtDBus',
        'PySide6.QtNetwork', 'PySide6.QtOpenGL', 'PySide6.QtOpenGLWidgets', 'PySide6.QtBluetooth',
        'PySide6.QtCharts', 'PySide6.QtDataVisualization', 'PySide6.QtGraphs', 'PySide6.QtHttpServer',
        'PySide6.QtLocation', 'PySide6.QtPositioning', 'PySide6.QtPrintSupport', 'PySide6.QtRemoteObjects',
        'PySide6.QtScxml', 'PySide6.QtSensors', 'PySide6.QtSerialBus', 'PySide6.QtSerialPort',
        'PySide6.QtSpatialAudio', 'PySide6.QtStateMachine', 'PySide6.QtTextToSpeech', 'PySide6.QtWebChannel',
        'PySide6.QtWebSockets', 'PySide6.QtXml', 'PySide6.QtDesigner', 'PySide6.QtHelp', 'PySide6.QtUiTools',
        'tkinter', 'unittest', 'pydoc', 'test',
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
    name='P2425D Control',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/app.ico'],
)
