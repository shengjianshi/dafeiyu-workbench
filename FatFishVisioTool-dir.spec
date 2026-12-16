# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：大肥鱼转图工具（命令行，onedir）。

用 Python 3.8 + pywin32 306 构建，目标 Win7 SP1 x64 及以上。
构建命令（产物放仓库外的 artifacts）：
  python -m PyInstaller --noconfirm --clean ^
    --distpath ..\\artifacts\\ffvt\\dist --workpath ..\\artifacts\\ffvt\\build ^
    FatFishVisioTool-dir.spec
"""

import os

_REPO = os.path.abspath(SPECPATH)

a = Analysis(
    ['visio_tool.py'],
    pathex=[_REPO],
    binaries=[],
    datas=[],
    hiddenimports=[
        'diagram_convert', 'diagram_convert.cli', 'diagram_convert.converter',
        'diagram_convert.engine_visio', 'diagram_convert.engine_libreoffice',
        'diagram_convert.models', 'diagram_convert.naming',
        'diagram_convert.fsutil', 'diagram_convert.reporting',
        'diagram_convert.validator',
        'win32com', 'win32com.client', 'win32com.client.dynamic',
        'pythoncom', 'pywintypes',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy', 'pandas', 'PIL', 'PyQt5', 'PySide6'],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='FatFishVisioTool',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[os.path.join(_REPO, 'assets', 'fatfish.ico')],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='FatFishVisioTool',
)
