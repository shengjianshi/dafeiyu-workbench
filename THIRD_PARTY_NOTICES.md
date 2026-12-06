# 第三方组件与素材

本仓库的代码以 GPL-3.0 发布，但**形象素材另有许可**，分发时两者都要遵守。

## 代码依赖

| 组件 | 许可 | 说明 |
|---|---|---|
| PyQt6 | GPL v3 / 商业许可 | 本程序选择 GPL v3，因此整体以 GPL-3.0 发布 |
| Qt 6 | LGPL v3 / GPL v3 | 随 PyQt6 wheel 分发（不再使用 QtWebEngine） |
| Python 3.12 | PSF License | |

## 形象素材 `assets/pet_parts/`

| 项 | 内容 |
|---|---|
| 文件 | `01_身体部件/`（24 张透明分件，含白色蕾丝头饰 bonnet）、`02_表情部件/`（眼睛/闭眼/嘴/红晕等表情层）、`layer_order.json` |
| 来源 | 由维护者（传说圣剑使）用 GPT 按下述角色设定的三视图描摹生成（3072 画布） |
| 角色原设 | 澜月（上善无影）· [Pal-AI-Lab/Coopanion](https://github.com/Pal-AI-Lab/Coopanion) 的 `cortico-world-desktop-pet` 分包 |
| DeepSeek 女仆二创 | ZipZipPipe |
| 原素材许可 | **AGPL-3.0-or-later** |

说明：本版分件是照着上述二创设定重绘的作品，仅随本程序做个人使用；
公开分发或商用前，请自行确认与原素材 AGPL-3.0-or-later 条款的关系
（AGPL 要求分发二进制时提供完整对应源码）。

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
