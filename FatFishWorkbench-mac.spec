# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：大肥鱼工作台 · macOS 版（.app bundle）。

和 Windows 的 dir spec 区别：
  1. 最后 CALLECT 出 .app（BUNDLE），而不是裸目录
  2. 版本钉在 PyQt6 6.11.0 系列 —— 6.12 起要求 macOS 14+，6.11 是 10.14+
  3. 信息写入 Info.plist（最低系统、高分屏）
不签名；分发时用户需右键 → 打开，或系统设置里放行。
"""
from PyInstaller.building.osx import BUNDLE

a = Analysis(
    ['fatfish_app.py'],
    pathex=['clearance_calc'],
    binaries=[],
    datas=[('assets', 'assets'), ('clearance_calc', 'clearance_calc')],
    hiddenimports=[
        'PyQt6.QtWebEngineCore',
        'PyQt6.QtWebEngineWidgets',
        'PyQt6.QtWebEngineQuick',
        'PyQt6.QtWebChannel',
        'PyQt6.QtQuickWidgets',
        'PyQt6.QtQuick',
        'PyQt6.QtQml',
        'PyQt6.QtQmlModels',
        'PyQt6.QtNetwork',
        'PyQt6.QtPositioning',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy', 'pandas'],
    noarchive=False,
    optimize=0,
)

# 瘦身：去掉 devtools 资源和多余语言包
_KEEP = {'zh-cn.pak', 'zh-tw.pak', 'en-us.pak', 'en-gb.pak'}


def _needed(entry):
    dest = entry[0].replace('\\', '/').lower()
    if 'devtools' in dest:
        return False
    if dest.endswith('.debug.pak') or dest.endswith('.debug.bin'):
        return False
    if 'qtwebengine_locales/' in dest:
        return dest.rsplit('/', 1)[-1] in _KEEP
    return True


_dropped = [x for x in (a.datas + a.binaries) if not _needed(x)]
a.datas = [x for x in a.datas if _needed(x)]
a.binaries = [x for x in a.binaries if _needed(x)]
print(f"[size] pruned {len(_dropped)} files")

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
        'CFBundleShortVersionString': '0.5.1',
        'CFBundleVersion': '0.5.1',
        'NSHighResolutionCapable': True,
        'LSMinimumSystemVersion': '10.14',
        'NSHumanReadableCopyright': 'GPL-3.0. Character assets: Coopanion (AGPL-3.0)',
    },
)
