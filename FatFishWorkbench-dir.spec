# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：大肥鱼工作台（onedir）。

和 FatFishWorkbench.spec 同一套收集与瘦身，区别只在最后：不再把 400MB 塞进单文件，
而是摊在目录里。启动时省掉"解包到 %TEMP%"这一步，冷启动从 5 秒级降到 1 秒级。
"""
from PyInstaller.utils.hooks import collect_all

hiddenimports, datas, binaries = [], [], []
for _pkg in (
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
):
    try:
        _d, _b, _h = collect_all(_pkg)
    except Exception:
        continue
    datas += _d
    binaries += _b
    hiddenimports += _h

datas += [('assets', 'assets'), ('clearance_calc', 'clearance_calc')]

a = Analysis(
    ['fatfish_app.py'],
    pathex=['clearance_calc'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy', 'pandas'],
    noarchive=False,
    optimize=0,
)

_KEEP_LOCALES = {'zh-cn.pak', 'zh-tw.pak', 'en-us.pak', 'en-gb.pak'}


def _needed(entry):
    dest = entry[0].replace('\\', '/')
    low = dest.lower()
    if 'devtools' in low:
        return False
    if low.endswith('.debug.pak') or low.endswith('.debug.bin'):
        return False
    if 'qtwebengine_locales/' in low:
        return low.rsplit('/', 1)[-1] in _KEEP_LOCALES
    if '/translations/' in low and not low.endswith('.pak'):
        return False
    return True


_dropped = [x for x in (a.datas + a.binaries) if not _needed(x)]
a.datas = [x for x in a.datas if _needed(x)]
a.binaries = [x for x in a.binaries if _needed(x)]
print(f"[size] pruned {len(_dropped)} files from the bundle")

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
