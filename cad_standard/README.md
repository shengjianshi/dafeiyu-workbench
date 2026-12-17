# cad_standard —— CAD 出图标准模板（2026-12-17 主人定）

以后不管出什么图（接地网、净距……）都用这一套，不要自创样式。

- `标注模板.dwg` —— 标准库（文字样式、标注样式、多行引线样式、线型、块），带主人调的样本
- `标注模板_复核.dwg` —— 按标准库重新画的一份干净样本
  （一文字、一标注、一引线、5 条线型、5 个块）

**完整规格 + 坑：** [../docs/cad-template-standard.md](../docs/cad-template-standard.md)

速记：
- 文字 `JJB_TXT`（gbenor.shx + !gbcbig.shx）
- 标注样式 `seikentsukaiNB`（dimtxsty=JJB_TXT，dimscale 100 …）
- 多行引线样式 `seikentsukaiNB`（字高 350、居中、文字颜色 ByBlock），**行距 400**（比例 0.685714…、至少）
- 线型 HIDDEN 250/−125、CENTER2 952.5/−158.75/158.75/−158.75、接地线 1460；对象线型比例一律 1
- 块：垂直接地极、离子接地极、接地检查井、接地深井（+ ------xian------）
- ⚠️ DXF→DWG 的 SAVEAS 会把 MLEADER 行距打回 1.0，必须用 AutoCAD COM 设
  `TextLineSpacingDistance = 400` 再读回验证
