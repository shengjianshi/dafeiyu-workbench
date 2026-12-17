# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：大肥鱼工作台（Qt 原生分层渲染版，单文件）。

形象改成 Qt 原生分层合成（pet_view.py）后不再需要 QtWebEngine，
包体从 380MB 级降到 30MB 级。
"""
datas = [('assets', 'assets'), ('clearance_calc', 'clearance_calc'),
         ('insulation_calc', 'insulation_calc'), ('cad_standard', 'cad_standard')]

a = Analysis(
    ['fatfish_app.py'],
    pathex=['clearance_calc', 'insulation_calc', 'grounding_calc'],
    binaries=[],
    datas=datas,
    hiddenimports=["cad_export",
                   "grounding_docx", "grounding_docx_three", "grounding",
                   "grounding.inflow", "grounding.three_winding",
                   "grounding.pns_network", "grounding.zero_network",
                   "grounding_link", "grounding_seq", "grounding_mathdraw",
                   "grounding_preview", "grounding_design_page", "grounding.design", "grounding.touch_step", "grounding_design_docx", "grounding_plan_cad"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'pandas'],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='FatFishWorkbench',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # Qt 的 DLL 不要 UPX，容易坏、启动也更慢
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/fatfish.ico'],
)


