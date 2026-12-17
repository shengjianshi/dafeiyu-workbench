# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：大肥鱼工作台 · macOS 版（.app bundle）。

和 Windows 的 dir spec 区别：
  1. 最后 CALLECT 出 .app（BUNDLE），而不是裸目录
  2. 用 PyQt5 5.15.11（macOS 11+ 的 arm64/x86_64 轮子），与 Windows 端同一套代码
  3. 信息写入 Info.plist（最低系统、高分屏）
不签名；分发时用户需右键 → 打开，或系统设置里放行。
"""
from PyInstaller.building.osx import BUNDLE

a = Analysis(
    ['fatfish_app.py'],
    pathex=['clearance_calc', 'insulation_calc', 'grounding_calc'],
    binaries=[],
    datas=[('assets', 'assets'), ('clearance_calc', 'clearance_calc'),
           ('insulation_calc', 'insulation_calc'), ('cad_standard', 'cad_standard')],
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
    [],
    exclude_binaries=True,
    name='DaFeiYuWorkbench',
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
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='DaFeiYuWorkbench',
)

app = BUNDLE(
    coll,
    name='DaFeiYuWorkbench.app',
    icon=None,
    bundle_identifier='org.shengjianshi.dafeiyu-workbench',
    info_plist={
        'CFBundleShortVersionString': '0.8.2',
        'CFBundleVersion': '0.8.2',
        'NSHighResolutionCapable': True,
        'LSMinimumSystemVersion': '10.14',
        'NSHumanReadableCopyright': 'GPL-3.0. Character: original design by Shangshan Wuxing, maid ver. ZipZipPipe; DeepSeek mark',
    },
)


