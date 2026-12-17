# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：大肥鱼工作台（onedir）。

和 FatFishWorkbench.spec 同一套配置，区别只在最后：不塞进单文件，
而是摊在目录里，冷启动更快。形象是 Qt 原生分层渲染，不再需要 QtWebEngine。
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

# ---- 瘦身 ----
# 只留 QtWidgets 需要的东西：
#   Quick/Qml/DBus/WebSockets/Svg 用不到，全部丢掉；
#   翻译只留中文和英文（PyQt5 自带 75 个 .qm，占 4.9 MB）。
# 注意：ANGLE（libEGL/libGLESv2/d3dcompiler_47）和 opengl32sw 必须留着 ——
#       老 Win7 机器的显卡驱动常常没有像样的 OpenGL，靠它们兜底。
_DROP_DLLS = ('qt5quick', 'qt5qml', 'qt5qmlmodels', 'qt5dbus', 'qt5websockets', 'qt5svg')
_KEEP_QM = ('qt_zh_cn', 'qtbase_zh_cn', 'qt_zh_tw', 'qtbase_zh_tw', 'qt_en')


def _keep(entry):
    dest = entry[0].replace('\\', '/').lower()
    name = dest.rsplit('/', 1)[-1]
    if name.startswith(_DROP_DLLS):
        return False
    if '/translations/' in dest and name.endswith('.qm'):
        return name.rsplit('.', 1)[0] in _KEEP_QM
    if '/qml/' in dest:
        return False
    return True


_dropped = [x for x in (a.datas + a.binaries) if not _keep(x)]
a.datas = [x for x in a.datas if _keep(x)]
a.binaries = [x for x in a.binaries if _keep(x)]
print(f"[size] pruned {len(_dropped)} files")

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


