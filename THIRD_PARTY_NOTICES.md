# 第三方组件与素材

本仓库的代码以 GPL-3.0 发布，但**形象素材另有许可**，分发时两者都要遵守。

## 代码依赖

| 组件 | 许可 | 说明 |
|---|---|---|
| PyQt5 5.15 | GPL v3 / 商业许可 | 本程序选择 GPL v3，因此整体以 GPL-3.0 发布 |
| Qt 5.15 | LGPL v3 / GPL v3 | 随 PyQt5 wheel 分发（不含 QtWebEngine） |
| Python 3.8 | PSF License | 用 3.8 构建，Win7 也能跑 |
| pywin32 306 | PSF License | 「大肥鱼转图工具」调用 Visio COM 用；带 `pythoncom`、`pywintypes` 等运行库 |
| PyInstaller 6.22.3 | GPL v2+（含 bootloader 例外） | 打包工具；Windows 产物含其 bootloader |
| LibreOffice 25.2.7.2（可选外部依赖） | MPL-2.0 / LGPL v3 等 | 不随仓库或转图 zip 附带；Win7 测试时可另装官方 MSI，仅用于兜底 PDF |

## 形象素材 `assets/pet_flat/`（当前默认形象）

| 项 | 内容 |
|---|---|
| 文件 | `neutral` / `sleep` / `pout` / `angry` / `smile` / `shy` / `sigh` / `bowl`（八态，724×1400 透明 PNG，同一画框）+ `blink` 眨眼帧 |
| 形象作者 | B 站 UP **「ZipZipPipe」**、**「这个刀子真甜」** |
| 表情差分 | 在上述立绘上用 即梦（Seedream 5.5）的「智能改图 / 局部重绘」生成，只重绘眼睛与嘴，其余像素保持原样 |
| 处理 | 去白底、裁掉平台水印、统一归一化到同一画框；眨眼帧由 neutral 与 sleep 的眼睛区域合成 |
| 动效参考 | 待机动作参考了即梦 Seedance 生成的 5 秒动画（仅取运动幅度，不直接使用其画面） |
| 围裙标志 | **DeepSeek 图形商标**，归其所有者；本程序与 DeepSeek 官方无关，不代表任何背书 |

说明：新版立绘与表情差分的形象权利归上述两位作者；本程序仅供私人使用。
公开分发或商用前，请自行确认作者与商标权利人的要求。

## 形象素材 `assets/pet_parts/`（旧版分层分件，仍保留作回退）

| 项 | 内容 |
|---|---|
| 文件 | `01_身体部件/`（24 张透明分件，含白色蕾丝头饰 bonnet）、`02_表情部件/`（眼睛/闭眼/嘴/红晕等表情层）、`layer_order.json` |
| 角色原设 | **「溟月」（上善无形）** |
| DeepSeek 女仆装二创参考 | **ZipZipPipe** |
| 形象出处 | [Pal-AI-Lab/Coopanion](https://github.com/Pal-AI-Lab/Coopanion) 的「DeepSeek 大肥鱼」桌宠形象 |
| 围裙标志 | **DeepSeek 图形商标**，归其所有者；本程序与 DeepSeek 官方无关，不代表任何背书 |
| 当前文件 | `assets/pet_parts/` 下的 39 层透明 PNG（3072 画布）与 `layer_order.json`，由维护者整理 |

说明：角色形象、二创设定与商标权利归上表所列各方；本程序仅供私人使用。
公开分发或商用前，请自行确认原设作者（上善无形）、二创作者（ZipZipPipe）
以及商标权利人（DeepSeek）的要求。

## 不在本仓库中的素材

- `archive/classic_pet/`（早期雪碧图版）使用的形象来自
  [PC2005-cloud/dsh-pet](https://github.com/PC2005-cloud/dsh-pet)，
  **禁止商用、公开二创须署名**，因此不纳入开源仓库
- 早期 WebEngine 骨骼版（`whale_pet.py` + `assets/whale_pack/`）已移除：
  程序改用 Qt 原生分层合成，包体从 380MB 级降到 30MB 级
- 打包用的启动图 `assets/splash.png` 为本仓库自绘，不含第三方素材

## 计算依据

- DL/T 5352-2018《高压配电装置设计规范》
- GB 50053-2013《20kV 及以下变电所设计规范》
- Q/GDW 13001-2025《国家电网公司输变电工程通用设计》
