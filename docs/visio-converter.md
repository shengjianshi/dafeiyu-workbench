# 大肥鱼转图工具（Visio → PDF / DWG / DXF）

v0.1.0 命令行原型。目标运行环境：**Windows 7 SP1 x64 及以上**，运行时基线 **Python 3.8 / PyQt5 5.15**。
Win7 真机尚未实测；开发机已用 Python 3.8.10 x64 验证。

## 用法

```bat
FatFishVisioTool.exe --help
FatFishVisioTool.exe "图纸.vsdx"
FatFishVisioTool.exe "图纸.vsdx" -o "D:\转图输出" --to pdf,dwg
FatFishVisioTool.exe "D:\图纸文件夹" -r -o "D:\转图输出"
FatFishVisioTool.exe "图纸.vsdx" --engine libreoffice --to pdf
```

- 输入：`.vsdx`、`.vsdm`、`.vsd`、`.vdx` 文件或文件夹（`-r` 递归）。
- 输出：默认写到第一个输入所在目录的 `转换结果\`；`-o` 可指定。
- 默认格式：`pdf,dwg,dxf`；`--to` 可选 `pdf,dwg,dxf,all`。
- 默认不覆盖：同名产物自动加 `_2`、`_3`……；`--overwrite` 才覆盖（本次运行内仍不互撞）。
- 每次运行在输出目录写 `转换报告.txt`（UTF-8 BOM，Win7 记事本可看）和 `转换报告.json`。
- 退出码：`0` 全部成功；`2` 部分成功；`1` 失败。
- 完全本地离线运行；不联网、不上传。源文件只读打开，不修改。

## 引擎选择

| 模式 | 行为 |
|---|---|
| `--engine auto`（默认） | Visio COM 可用时用 Visio 原生引擎；否则找 LibreOffice，仅能兜底导出 PDF |
| `--engine visio` | 只用 Visio 原生引擎；不可用即失败，不偷换引擎 |
| `--engine libreoffice` | 强制走 LibreOffice 兼容模式（只出 PDF；请求 DWG/DXF 会明确报不支持） |

没装 Visio 而请求 `pdf,dwg`：PDF 照常生成，DWG 在报告里标为不可用，总状态“部分成功”，退出码 2。不会伪造空 DWG。

### Visio 原生引擎（`visio-native`）

- 通过 `pywin32==306` 动态 COM 调 `Visio.Application`，每次 `CoCreateInstance` 新开一个专用隐藏实例。
- 文档用 `OpenEx` 的**只读 + 禁宏 + 不进最近列表**打开；不能加 `visOpenHidden`，否则 `Page.Export` 会报“标识您正导出的文件类型”。`Application.Visible=False` 不影响导出。
- PDF：`Document.ExportAsFixedFormat(1, path, 1, 0)`，一次导出全部页。
- DWG/DXF：**逐页 `Page.Export(path)`**，不是 `Document.SaveAs`。PDF 为 `<原名>.pdf` 一份；DWG/DXF 每页一份 `<原名>_p01_<页名>.dwg`。
- 产物先写任务临时目录，文件头校验通过后原子搬到最终名；失败不会留下半截产物。
- 打开旧格式 `.vsd` 时 Visio 自己要用可写的 TEMP；所以启动专用实例前把本进程的 `TEMP/TMP` 临时指到输出目录下的 `.ffvt_v_*`，`CoCreateInstance` 后立即恢复。实测冻结版下系统 TEMP 不可写时 `.vsd` 会报“访问被拒绝”，`vsdx` 却没事。
- COM 清理顺序：`Quit` → 放掉全部引用 → `gc.collect` → `CoUninitialize`。顺序错了 `CoUninitialize` 会抛 `RPC_E_DISCONNECTED (0x80010108)`。

注意：Visio 官方导出的 DWG/DXF 属于交换文件，不等于原生工厂图块/标注；
仍需在 CAD 中核对文字、图框、图层、标注语义。

### LibreOffice 兼容引擎（`libreoffice-compatible`）

- 只用于没装 Visio 时兜底 **PDF**；LibreOffice Draw 不能导出 DWG/DXF。
- 自动找 `--soffice`、`FATFISH_SOFFICE`、PATH、`Program Files\LibreOffice\program\soffice.com` 等；也可手动 `--soffice` 指定。
- Win7 SP1 最后可用的基线版本固定为 **25.2.7.2**（TDF 系统要求表）。它是历史版本，不享受安全更新；仅离线转换可信图纸，不要暴露到不可信输入环境。
- 命令：`soffice.com --headless ... --convert-to pdf:draw_pdf_Export --outdir <任务目录> <源>`；
  每次任务独立 profile，结束后清理；自带 180 秒超时（`--timeout` 可调），超时只 `taskkill /T /F /PID` 本任务的子进程树。
- 实测踩过的三个坑（已在代码里处理）：
  1. **PyInstaller 冻结后 `tempfile.tempdir` 被缓存成工作目录**，必须显式给 `dir=`；且标准库 `tempfile.mkdtemp` 在 Windows 权限异常时可能循环重试几千次，改用 `fsutil.make_temp_dir`（`uuid` + 一次 `os.mkdir`，失败立即抛）。
  2. **冻结后的 exe 启动的 LibreOffice 子进程拿不到可写的系统 TEMP**（本机测试环境实测 `SfxBaseModel::impl_store ... Error Area:Io Class:Write Code:16`）。所以清掉 `_PYI_*`、PyInstaller 加进 PATH 的 `pywin32_system32`，并把子进程的 `TEMP/TMP/TMPDIR` 指到本任务输出目录下的临时子目录。
  3. **中文深路径**：LibreOffice profile 会生成层级很深的扩展缓存，普通 Win32 路径超过 260 字符就删不掉；`fsutil.remove_tree` 统一用 `\\?\` 前缀并处理只读/延迟释放；profile 优先放 `%TEMP%`，不可写时退到输出目录也能在结束时清理。
- 版式、字体、连接线都是 **兼容模式**，报告里会亮黄灯提醒逐页对照；不能宣传成 Visio 原排版。

## 代码结构

| 文件 | 职责 |
|---|---|
| `visio_tool.py` | 顶层入口（PyInstaller 脚本入口） |
| `diagram_convert/cli.py` | argparse、输入展开、退出码、打印/保存报告 |
| `diagram_convert/converter.py` | 自动选引擎、批处理调度、单文件异常隔离 |
| `diagram_convert/engine_visio.py` | 只做 Visio COM 原生导出 |
| `diagram_convert/engine_libreoffice.py` | 只做 LibreOffice 兼容 PDF 子进程 |
| `diagram_convert/fsutil.py` | 安全临时目录创建/清理（Win7 长路径） |
| `diagram_convert/naming.py` | 页名清洗、防重名、文件名/路径长度限制 |
| `diagram_convert/validator.py` | 产物最小校验（存在、非空、PDF/DWG/DXF 文件头） |
| `diagram_convert/models.py` | Artifact / JobResult / RunReport 数据模型 |
| `diagram_convert/reporting.py` | 中文文本报告 + JSON 报告 |
| `FatFishVisioTool-dir.spec` | Windows 命令行 onedir 打包配置 |

不要求运行时安装 PyQt5；窗口界面以后可再加，命令行核心与 UI 解耦。

## 构建（Python 3.8）

```powershell
# 开发虚拟环境（ASCII 路径，pywin32 306 有 cp38-win_amd64 wheel）
C:\Temp\py38venv\Scripts\python.exe -m pip install pywin32==306 pyinstaller==6.22.3

cd gh-repo
C:\Temp\py38venv\Scripts\python.exe -m PyInstaller --noconfirm --clean `
  --distpath ..\artifacts\ffvt\dist --workpath ..\artifacts\ffvt\build `
  FatFishVisioTool-dir.spec
```

产物：`artifacts\ffvt\dist\FatFishVisioTool\FatFishVisioTool.exe`（onedir，约 21 MB）。
不要用 Python 3.12 或更新版 pywin32 打包 Win7 版本。

## 测试

```powershell
cd gh-repo
# 纯逻辑 + 调度层（不需要 Visio / LibreOffice）
C:\Temp\py38venv\Scripts\python.exe -m pytest tests\test_diagram_convert*.py -q -p no:cacheprovider

# 真 Visio（需已激活 Visio + pywin32 306）
$env:FATFISH_TEST_VISIO='1'
C:\Temp\py38venv\Scripts\python.exe -m pytest tests\test_diagram_convert_integration.py -q -p no:cacheprovider

# 真 LibreOffice（soffice.com 路径按实际）
$env:FATFISH_TEST_LO='1'
$env:FATFISH_SOFFICE='C:\Program Files\LibreOffice\program\soffice.com'
C:\Temp\py38venv\Scripts\python.exe -m pytest tests\test_diagram_convert_integration.py -q -p no:cacheprovider
```

可选排障：设置 `FATFISH_CONVERT_TRACE=<文件>` 会把引擎步骤写入该文件（另有 `.stack` 堆栈转储）；`FATFISH_CONVERT_DEBUG=1` 打印异常堆栈。正式使用不要设置。

### 开发机实测记录（2026-12-16，非 Win7）

- 测试稿 `tests/fixtures/visio/测试接线图.vsdx`：自造 2 页，中文文字、彩色填充、直线、椭圆、第二页文字+线；另有 Visio 另存的旧格式 `.vsd`。
- Python 3.8.10 + pywin32 306 + Visio Pro LTSC 2024（16.0）：原生导出 1 PDF（2 页文本可提取）+ 每页 DWG/DXF，共 5 个产物；源文件 SHA-256 前后不变；无残留 Visio 进程。
- AutoCAD 2025 Core Console 打开两页 DWG：
  - 第 1 页 8 个实体：2 LWPOLYLINE、2 HATCH、2 MTEXT、1 LINE、1 ELLIPSE，中文文字读出正常；
  - 第 2 页 3 个实体：1 LWPOLYLINE、1 MTEXT、1 LINE，中文文字读出正常。
- 两页 DXF 用 ezdxf 读取结构：AC1015，audit 0 errors；第 1 页 2 LWPOLYLINE、2 HATCH、2 MTEXT、1 LINE、1 ELLIPSE；第 2 页 1 LWPOLYLINE、1 MTEXT、1 LINE。
- LibreOffice 25.2.7.2（从官方 MSI 解出测试）：同一 `.vsdx` 兼容导出 2 页 PDF，文本可提取；请求 `pdf,dwg` 时退出码 2、只交付 PDF 并明确报 DWG 不可用。
- 打包后的 exe 冒烟：默认 auto 走 Visio 原生成功（exit 0）；`--engine libreoffice --to pdf,dwg` 走兼容成功出 PDF + 报 DWG 不可用（exit 2）；`--engine libreoffice --to pdf` exit 0；结束后无残留 Visio / soffice 进程、无临时目录残留。
- Win7 SP1 x64 真机未测，必须按 `docs/visio-win7-test.txt` 明天现场验证：
  Win7 上的旧版 Visio 行为、25.2.7.2 在 Win7 上的实际版式、以及打包 bootloader 的 Win7 启动。
