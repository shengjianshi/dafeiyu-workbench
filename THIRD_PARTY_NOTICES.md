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
| 来源 | 由维护者（传说圣剑使）用 GPT 依据自绘三视图逐件描摹生成（3072 画布） |
| 权属 | **本项目自有素材**：仓库内不含任何第三方角色素材文件 |
| 沿革 | 早期版本曾使用 [Pal-AI-Lab/Coopanion](https://github.com/Pal-AI-Lab/Coopanion) 的「澜月（上善无影）」分件（DeepSeek 女仆二创 ZipZipPipe，AGPL-3.0-or-later），已整体移除 |

说明：现行分件为 AI 生成的再绘制，未复制、未包含原 Coopanion 素材的任何文件或数据，
因此不继承其 AGPL-3.0-or-later 许可；原 `LICENSE-AGPL-3.0.txt` 已随素材一并删除。
形象设定在沿革上与该角色有渊源，特此致谢。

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
