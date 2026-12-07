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
| 角色原设 | **「溟月」（上善无形）** |
| DeepSeek 女仆装二创参考 | **ZipZipPipe** |
| 形象出处 | [Pal-AI-Lab/Coopanion](https://github.com/Pal-AI-Lab/Coopanion) 的「DeepSeek 大肥鱼」桌宠形象 |
| 围裙标志 | **DeepSeek 图形商标**，归其所有者；本程序与 DeepSeek 官方无关，不代表任何背书 |
| 当前文件 | 由维护者（传说圣剑使）用 GPT 依据自绘三视图逐件描摹生成（3072 画布），**未包含上游素材文件** |

说明：上游 Coopanion 已在 `THIRD_PARTY_NOTICES` 中明确，其鲸鱼娘贴图/图标
**排除在 AGPL 授权之外**（"excluded from upstream's AGPL grant"），
形象与商标按上表署名与归属处理；本仓库因此不再附带 AGPL 素材许可文件。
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
