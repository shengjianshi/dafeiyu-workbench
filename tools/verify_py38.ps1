# py38 兼容性验证（Win7 那条构建线用的是 Python 3.8 + PyQt5 5.15）
#
# 用法：
#   pwsh -File tools\verify_py38.ps1
#
# 说明：
#   - 虚拟环境默认放 C:\Temp\py38venv（**必须是 ASCII 路径**，
#     放在含中文的目录下 Qt 会找不到 platform plugin，报 "Could not find the Qt platform plugin windows"）
#   - 依次做：语法编译 → 三个计算模块测试 → 顶部公共测试（含转图工具单元测试）→ Qt 冒烟（出图）
#   - 转图工具的“真 Visio / 真 LibreOffice”集成测试默认跳过（需要额外软件），见 docs/visio-converter.md

param(
    [string]$Venv = 'C:\Temp\py38venv'
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$vp = Join-Path $Venv 'Scripts\python.exe'
$fail = 0

function Step($name) { Write-Host "`n=== $name ===" -ForegroundColor Cyan }

Step "准备 Python 3.8 虚拟环境"
if (-not (Test-Path $vp)) {
    $py38 = (py -3.8 -c "import sys; print(sys.executable)" 2>$null)
    if (-not $py38) { throw "找不到 Python 3.8，请先安装：winget install -e --id Python.Python.3.8" }
    & $py38 -m venv $Venv
    & $vp -m pip install --disable-pip-version-check -q "PyQt5==5.15.11" pytest
}
& $vp -c "import sys; from PyQt5.QtCore import QT_VERSION_STR; print('  Python', sys.version.split()[0], '| Qt', QT_VERSION_STR)"

Step "1/6 全仓库语法编译（3.8 语法）"
& $vp -m compileall -q $repo
if ($LASTEXITCODE -ne 0) { $fail = 1; Write-Host "  编译失败" -ForegroundColor Red } else { Write-Host "  OK" -ForegroundColor Green }

Push-Location $repo
try {
    Step "2/6 insulation_calc 测试"
    & $vp -m pytest -q insulation_calc/tests
    if ($LASTEXITCODE -ne 0) { $fail = 1 }

    Step "3/6 clearance_calc 测试"
    & $vp -m pytest -q clearance_calc/tests
    if ($LASTEXITCODE -ne 0) { $fail = 1 }

    Step "4/6 grounding_calc 测试"
    & $vp -m pytest -q grounding_calc/tests
    if ($LASTEXITCODE -ne 0) { $fail = 1 }

    Step "5/6 顶部公共测试 + 转图工具单元测试"
    & $vp -m pytest -q tests -p no:cacheprovider
    if ($LASTEXITCODE -ne 0) { $fail = 1 }
}
finally { Pop-Location }

Step "6/6 Qt 冒烟：QGuiApplication + 出 PNG"
$tmp = Join-Path $env:TEMP "py38_smoke.png"
$code = @'
import sys
from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen
app = QGuiApplication(sys.argv)
img = QImage(200, 200, QImage.Format_ARGB32)
img.fill(QColor("white"))
p = QPainter(img)
p.setRenderHint(QPainter.Antialiasing, True)
p.setPen(QPen(QColor("black"), 2))
p.drawEllipse(QPointF(100, 100), 60, 60)
p.end()
ok = img.save(sys.argv[1])
print("  platform=%s saved=%s" % (app.platformName(), ok))
sys.exit(0 if ok else 1)
'@
$smoke = Join-Path $env:TEMP "py38_smoke.py"
Set-Content -Path $smoke -Value $code -Encoding UTF8
& $vp $smoke $tmp
if ($LASTEXITCODE -ne 0) { $fail = 1; Write-Host "  Qt 起不来：多半是 venv 放在中文路径下" -ForegroundColor Red }

if ($fail -eq 0) { Write-Host "`n全部通过（Python 3.8 兼容）" -ForegroundColor Green }
else { Write-Host "`n有失败项，见上面输出" -ForegroundColor Red }
exit $fail
