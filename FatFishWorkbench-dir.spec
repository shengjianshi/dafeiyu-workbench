# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：大肥鱼工作台（onedir）。

和 FatFishWorkbench.spec 同一套配置，区别只在最后：不塞进单文件，
而是摊在目录里，冷启动更快。形象是 Qt 原生分层渲染，不再需要 QtWebEngine。
"""
datas = [('assets', 'assets'), ('clearance_calc', 'clearance_calc'),
         ('insulation_calc', 'insulation_calc')]

a = Analysis(
    ['fatfish_app.py'],
    pathex=['clearance_calc', 'insulation_calc'],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy', 'pandas'],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='FatFishWorkbench',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/fatfish.ico'],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='FatFishWorkbench',
)
