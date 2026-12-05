# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：大肥鱼工作台（含 QtWebEngine 动效版形象）。

QtWebEngine 需要 Qt6WebEngineCore.dll、QtWebEngineProcess.exe、qtwebengine_resources.pak、
icudtl.dat、locales 等一大票东西，靠 PyInstaller 自带的 hook 收集；这里显式 collect_all
一遍，避免因为 import 写在 try/except 里被静态分析漏掉。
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

# ---- 瘦身：QtWebEngine 默认会带一堆用不上的东西 ----
# devtools 资源 83MB、.debug.pak/.debug.bin 4.5MB、53 种语言包 43MB（只留中繁英）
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
        return False          # qtbase_*.qm 之类的 Qt 自带翻译，用不到
    return True


_dropped = [x for x in (a.datas + a.binaries) if not _needed(x)]
a.datas = [x for x in a.datas if _needed(x)]
a.binaries = [x for x in a.binaries if _needed(x)]
print(f"[size] pruned {len(_dropped)} files from the bundle")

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
