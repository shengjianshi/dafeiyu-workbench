# 大肥鱼工作台

本地桌面小工具：**配电装置净距 · 海拔修正** 计算 + 一只会动的桌宠。

![截图](docs/preview.png)

中文介绍（背景与截图）：
[B站专栏 · 10kV~750kV 净距自动出表，海拔还能自动修正](https://www.bilibili.com/opus/1278318830111686665)

## 功能

- **净距计算**：依据 DL/T 5352-2018 / GB 50053-2013 / Q/GDW 13001-2025，
  勾选电压等级（10kV ~ 750kV）与户内/户外，按海拔自动修正，出表可复制、导出 CSV / Word
- **桌宠**：WebGL2 分层骨骼形象，点击互动、说话气泡、
  计算完成/出错时切换表情、闲置 5 分钟打盹

## 下载

到 [Releases](https://github.com/shengjianshi/dafeiyu-workbench/releases) 下载：

| 平台 | 文件 | 说明 |
|---|---|---|
| Windows 10/11 x64 | `FatFishWorkbench-win64.zip` | 解压即用；先右键 exe → 属性 → 勾「解除锁定」 |
| macOS（Apple Silicon） | `DaFeiYuWorkbench-mac-arm64.dmg` | 双击挂载，拖进「应用程序」；首次需右键 → 打开 |

两个平台都未做代码签名，首次启动会被系统拦一次，属正常现象。
Intel Mac 暂不支持（arm64 构建无法在 Intel 上运行）。

## 运行

需要 Windows 10/11 x64 和 Python 3.12。

```bash
pip install PyQt6 PyQt6-WebEngine
python fatfish_app.py
```

快捷键：`回车` 说话 · `F5` 重载形象 · `Esc` 退出当前功能页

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
| `whale_pet.py` | 桌宠宿主：本地静态服务 + QtWebEngine |
| `clearance_page.py` | 净距计算页面 |
| `clearance_calc/` | 计算内核 |
| `assets/whale_pack/` | 形象素材（骨骼、拆件、表情） |
| `FatFishWorkbench-dir.spec` | onedir 打包配置 |

桌宠启动时会在 `127.0.0.1` 开一个随机端口的静态服务，只服务 `assets/whale_pack/`，
不联网、不监听外部地址，程序退出即关。

## 许可

- 本仓库代码：**GNU GPL v3**（因使用 GPL v3 的 PyQt6），见 [LICENSE](LICENSE)
- 形象素材：来自 [Pal-AI-Lab/Coopanion](https://github.com/Pal-AI-Lab/Coopanion) 的
  `cortico-world-desktop-pet` 分包，**AGPL-3.0-or-later**；
  角色原设 澜月（上善无影），DeepSeek 女仆二创 ZipZipPipe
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

The animated mascot is served by a loopback-only HTTP server (`127.0.0.1`, random port) that
only exposes the bundled visual assets in `assets/whale_pack/`; it is closed when the program
exits. No telemetry, no analytics, no remote update channel.

### Installation and uninstallation

The program is a portable folder: no registry writes, no files outside its own directory.
Uninstall by deleting the folder.

在签名接入之前，Release 中的二进制未签名，Windows SmartScreen 可能提示"未知发布者"；
用户可右键文件 → 属性 → 勾选"解除锁定"后运行。
