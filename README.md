# 大肥鱼工作台

本地桌面小工具：**配电装置净距 · 海拔修正** 计算 + 一只会动的桌宠。

![截图](docs/preview.png)

中文介绍（背景与截图）：
[B站专栏 · 10kV~750kV 净距自动出表，海拔还能自动修正](https://www.bilibili.com/opus/1278318830111686665)

## 功能

- **净距计算**：依据 DL/T 5352-2018 / GB 50053-2013 / Q/GDW 13001-2025，
  勾选电压等级（10kV ~ 750kV）与户内/户外，按海拔自动修正，出表可复制、导出 CSV / Word；
  新增「导出到CAD」：把结果写成 DXF 并按 AutoCAD 原生剪贴板格式放进剪贴板，
  回到 CAD **图纸里直接 Ctrl+V**（点一下插入点）就得到原生线段+文字的表格
  （多电压合并一张多行表，0.4kV 另起一张；工程字、数据字高 350 / 宽度 1 / 颜色 ByLayer，
  最小字高不低于 300）
- **入地电流计算**：GB/T 50065-2011 附录 B，两 / 三电压等级（110-35、330-35、330-110-35、220-110-35、110-35-10 等），
  由三相 / 单相短路电流反推系统正序与零序阻抗；三绕组新模型三侧三相反推 X1/X2/X3，
  零序按 X5 步进解 X4/X6（取 I_G 最大），110-35-10 走老算法只算高压侧；
  标幺基准 `S_B = 100 MVA`、`U_B = 主分接电压`（Uk 直接按 S_B/S_N 折算）；
  可导出带公式、正序 / 零序图和明细表的 Word 计算书，支持「导出到接地设计」传 I_G
- **接地设计**：GB/T 50065-2011 —— 允许接地电阻（有效 2000/I_G；非有效 4 Ω）→ 热稳定 + 腐蚀选扁钢
  （50×4 起，常用 8 档）→ 水平地网 A.0.3 → 垂直接地极（或离子接地极）→ 深井 A.0.5
  （可加物理降阻）→ 就近光伏地网并联 → 接触/跨步电位差（4.2.2 + 附录 D + 附录 C 的 C_s）；
  降阻措施可多选，入地电流从「入地电流计算」页读，底部有接地网平面示意预览
- **桌宠**：新版单张立绘形象（常态 / 笑 / 委屈 / 害羞 / 无奈 / 生气 / 端碗 / 睡着 八态切换），
  呼吸缩放、微摆轻浮、说话气泡、点一下叫醒；闲置久了自己端碗讨投喂
- 回落：取不到新版素材时，自动用旧的 42 层分件合成（呼吸、晃头、摆尾、眨眼）

## 更新（v0.8.2）

- 接地设计页新增「导出接地图」：按当前算例出接地网平面图（DXF → AutoCAD 2004 DWG，存桌面；
  标准模板样式 JJB_TXT / seikentsukaiNB、接地特色标注、主图块 ×2、图例 ×3），导出时有进度提示
- CAD 标准模板入库：`cad_standard/` + `docs/cad-template-standard.md`（以后所有图统一用这一套）
- Win7 兼容：ezdxf 1.1.4 + numpy 1.24.4 进包；兼容 2004–2026 的 accoreconsole 与老版 COM
- 修复接地设计页下拉菜单黑底（表层厚度 h_s / 接地方式）

## 更新（v0.8.1）

- 净距页新增「导出到CAD」：生成 DXF 并按 AutoCAD 原生剪贴板格式放进剪贴板，
  在 CAD 图纸里直接 Ctrl+V、点一下插入点，就得到原生线段 + 文字的表格
  （多电压合并一张多行表，0.4kV 另起一张；工程字、数据字高 350 / 宽度 1 / ByLayer，
  表头行 800 高、数据行 600 高，第一列电压写 kV）
- 入地电流计算「自动计算」改回默认勾选

## 更新（v0.8.0）

- 「接地计算」更名「入地电流计算」，新增「导出到接地设计」按钮（带计算时间，供接地设计模块导入 I_G）
- 新三绕组模型：三侧三相最小二乘反推 X1/X2/X3；零序按 X5 步进逐档解 X4/X6，取 I_G 最大
- 支持中压侧无源（X3=∞）与联络阻抗极大（弱耦合）自动判别；110-35-10 走老算法只算高压侧
- 主分接改为输入值（默认 765/525/345/230/110/63/37/10.5）；Uk 直接按 S_B/S_N 折算（不做电压换算）
- 正序/零序等效图与计算书接入新模型；输入框禁滚轮；顶部「计算」按钮 +「自动计算」开关（默认开）；结果区提示卡片

## 更新（v0.7.0）

- 新增入地电流计算：两 / 三电压等级，正序、零序阻抗反推，入地电流 I_G
- 三绕组（含自耦变）4→4 反推，零序网节点电压法、支路电流、中性点电流合成
- 中压侧有源 / 无源自动判别；110-35-10 这类中压非有效接地只算高压侧
- 标幺基准统一为 S_B = 100 MVA、U_B = 平均额定电压
- Word 计算书：公式、数据表，并嵌入正序 / 零序等效图

## 下载

到 [Releases](https://github.com/shengjianshi/dafeiyu-workbench/releases) 下载：

| 平台 | 文件 | 说明 |
|---|---|---|
| Windows 7 SP1 / 8 / 10 / 11 x64 | `FatFishWorkbench-win64.zip` | 解压即用；先右键 exe → 属性 → 勾「解除锁定」 |
| macOS（Apple Silicon） | `DaFeiYuWorkbench-mac-arm64.dmg` | 双击挂载，拖进「应用程序」；首次需右键 → 打开 |

两个平台都未做代码签名，首次启动会被系统拦一次，属正常现象。
Intel Mac 暂不支持（arm64 构建无法在 Intel 上运行）。

## 运行

需要 Windows 7 SP1 及以上、Python 3.8+。

```bash
pip install PyQt5==5.15.11
python fatfish_app.py
```

快捷键：`回车` 说话 · `F5` 重载形象 · `Esc` 退出当前功能页 · `Ctrl+Alt+Y` 睡眠/叫醒（调试）

## 打包

```bash
pip install pyinstaller
python -m PyInstaller --noconfirm --clean FatFishWorkbench-dir.spec
```

产物在 `dist/FatFishWorkbench/`，整个目录一起分发。
（`FatFishWorkbench.spec` 是单文件版，启动要多花几秒解包，仅便携场景使用。）

## 结构

| 文件 | 作用 |
|---|---|
| `fatfish_app.py` | 主窗口、功能面板、台词 |
| `pet_flat.py` | 桌宠（新版）：单张立绘六态切换、呼吸/微摆、气泡 |
| `pet_view.py` | 桌宠（旧版）：42 层分件合成、表情、程序动画、气泡 |
| `clearance_page.py` | 净距计算页面 |
| `clearance_calc/` | 计算内核 |
| `cad_export.py` | 公用 CAD 导出：DXF + AutoCAD 原生剪贴板 + 统一工程字样式 |
| `assets/pet_flat/` | 新版形象立绘（8 态 + 眨眼帧，724×1400，同一画框） |
| `assets/pet_parts/` | 旧版形象分件（身体 24 张 + 表情层 + layer_order.json） |
| `FatFishWorkbench-dir.spec` | onedir 打包配置 |

形象全部本地读取：新版整图直接贴、旧版按 `layer_order.json` 叠分件，不起本地服务、不联网。

## 公用 CAD 导出模块

`cad_export.py` 是所有模块共用的图纸导出入口：

- 统一文字样式：`JJB_TXT`（工程字 `gbenor.shx` + 大字体 `gbcbig.shx`，宽度因子 1）
- 统一字高：数据 350、标题 400、最小 300；表头行 800 高、数据行 600 高；颜色全部 ByLayer
- 生成最小 R12 DXF 并按 AutoCAD 原生剪贴板格式放进剪贴板，回到 CAD **图纸里直接 Ctrl+V**

其他模块这样用：

```python
from cad_export import CadTable, copy_tables_to_clipboard

tables = [CadTable(
    title="某某表",
    headers=[("A1",), ("A2",)],
    rows=[("35kV(户外)", ["470", "470"])],
)]
copy_tables_to_clipboard(tables)
```

如果有自己的线 / 文字图元，可用 `build_dxf_from_primitives()` 或
`copy_dxf_bytes_to_clipboard()`；临时文件放 `%TEMP%/FatFishWorkbench/`，保留一天后自动清理。

## 许可

- 本仓库代码：**GNU GPL v3**（因使用 GPL v3 的 PyQt5），见 [LICENSE](LICENSE)
- 形象素材（新版，`assets/pet_flat/`）：B 站 UP **「ZipZipPipe」**、**「这个刀子真甜」**；
  表情差分由 即梦（Seedream 5.5）局部重绘生成
- 形象素材（旧版分件，`assets/pet_parts/`）：角色原设 **「溟月」（上善无形）**，
  DeepSeek 女仆装二创参考 **ZipZipPipe**，形象出自
  [Coopanion](https://github.com/Pal-AI-Lab/Coopanion)（Pal-AI-Lab）的「DeepSeek 大肥鱼」
- 围裙上的标志为 **DeepSeek 图形商标**（归其所有者，不代表背书）

- Qt 6：LGPL v3 / GPL v3

第三方组件与素材的完整说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 代码签名策略 / Code signing policy

**Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).**

- **Builds**: GitHub Actions (`windows-latest`), workflow [`.github/workflows/build.yml`](.github/workflows/build.yml) —
  triggered by `v*` tags or manual dispatch; every release artifact is produced from this repository only
- **Committers and reviewers**: [shengjianshi](https://github.com/shengjianshi) (sole maintainer)
- **Approvers**: [shengjianshi](https://github.com/shengjianshi)
- **Signed artifacts**: `FatFishWorkbench.exe` and `FatFishWorkbench-win64.zip` attached to
  [Releases](https://github.com/shengjianshi/dafeiyu-workbench/releases)

### Privacy policy

This program will not transfer any information to other networked systems unless specifically
requested by the user or the person installing or operating it.

The animated mascot is rendered locally with Qt: layered PNG parts in `assets/pet_parts/`
are composited in-process. No HTTP server, no network access at runtime.
No telemetry, no analytics, no remote update channel.

### Installation and uninstallation

The program is a portable folder: no registry writes, no files outside its own directory.
Uninstall by deleting the folder.

在签名接入之前，Release 中的二进制未签名，Windows SmartScreen 可能提示"未知发布者"；
用户可右键文件 → 属性 → 勾选"解除锁定"后运行。


