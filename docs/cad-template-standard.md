# CAD 出图标准模板（2026-12-17 主人定）

> **以后不管出什么图（接地网、净距、……），一律用这一套标准模板。**
> 标准库和样板就放在 `gh-repo/cad_standard/`：
> - `标注模板.dwg` —— 标准样式库（文字 / 标注 / 多行引线 / 线型 / 块），带主人调的样本
> - `标注模板_复核.dwg` —— 按标准库重新画的一份干净样本（一文字、一标注、一引线、5 线型、5 块）
>
> 出图时：**直接拿这套当底**（或按其表里的值写 DXF），不要自创样式/字号/颜色/线型。

## 一、标准库内容（最终版）

### 文字样式
| 名字 | 字体 | 说明 |
|---|---|---|
| `JJB_TXT` | gbenor.shx + `!gbcbig.shx` | **唯一标准字**，width 1.0 |
| `Standard` | txt + gbcbig.shx | CAD 强制保留（删不掉） |

- 所有文字（TEXT/MTEXT/标注文字/引线文字/接地线线型里的字）都用 **JJB_TXT**。
- 不要再用 HZ1、工程字、EESLTYPE、Annotative。
- 标注样式的 `dimtxsty`、接地线线型的 340 文字样式、已生成的标注块里的 MTEXT style
  都已改成 JJB_TXT（删旧字样式前务必先改引用，否则 DXFOUT 会断）。

### 标注样式（DimStyle）
- **`seikentsukaiNB`**：dimscale 100、dimasz 1.5、dimtxt 3.0、dimexe 1.0、dimgap 0.3、
  dimtad 1、dimtix 1、dimatfit 0、dimclrd/dimclre/dimclrt 3、dimlwd 18、dimlwe 15、
  dimtxsty **JJB_TXT**、dimdec 0、dimexo 0、dimdli 0。
- `Standard`（CAD 自带）。
- 不要加每尺寸的替代 override（曾按主人 21:00 版做过 dimscale 500/dimlfac 0.001/dimdec 1
  → 主人说格式错了，已全部倒回原样）。尺寸还是按样式默认显示 mm 整数（6000…）。

### 多行引线样式（MLeaderStyle）
- **`seikentsukaiNB`**：char_height **350**、text_style **JJB_TXT**、
  text_left/right_attachment 6、text_bottom/top_attachment 9、text_angle_type 1、
  **text_alignment_type 2（居中）**、**text_color −1073741824（ByBlock）**、
  leader_type 1、leader_linetype ByBlock、leader_lineweight −2、
  has_landing 1、landing_gap_size 2.0、has_dogleg 1、dogleg_length 0.0、
  arrow 无（size 0）、scale 1.0、is_annotative 0、break_gap 0.125。
- `Standard`（CAD 自带）。
- **行间距 400**（主人 2026-12-17 定）是 **MLEADER 对象**上的，不在 MLEADERSTYLE：
  - 行距样式 = **至少**（line_spacing_style 1）
  - 行距比例 TextLineSpacingFactor = **0.6857142857142858**（= 400 ÷ (350 × 5/3)）
  - 行间距 TextLineSpacingDistance = **400.0**（字高 350 时）
  - DXF 里 = MLEADER context MTEXT 的 `line_spacing_factor`（tag 45）= 0.685714…；
    `line_spacing_style`（tag 170）= 1。
- 现在模板里的样本（两条：主人粘的 / 我画的）都是这些值。

### 线型
| 线型 | 图案（mm 图、LTSCALE=1、对象线型比例=1） |
|---|---|
| `HIDDEN` | 250 / −125（总 375） |
| `CENTER2` | 952.5 / −158.75 / 158.75 / −158.75（总 1428.75） |
| `接地线` | 复杂线型：文字 "/"（scale 200，y −100，文字 JJB_TXT） + 500 线 − 200 空 − 60 线 − 200 空，总 1460 |
| 另 | ByBlock / ByLayer / Continuous / Standard 等系统线型 |

- HIDDEN/CENTER2 原来是英制图案（0.25/−0.125、19.05/…），在 mm 图上 LTSCALE=1 看不见，
  主人之前得给对象单独改线型比例（HIDDEN 1000 / CENTER2 50）。
  **现在把倍数烘进线型定义**，对象线型比例一律 **1**、全局 **$LTSCALE=1** ✓。

### 块（符号）
- `垂直接地极`：CIRCLE r300 + 两条 45° X 线（±212.13）
- `离子接地极`：同心圆 r300 + r500 + 同样的 X
- `接地检查井`：闭合矩形 1000×700 + 5 条折线
- `接地深井`：CIRCLE r500 + 竖线 (0,−500)–(0,500) + 两条箭头线 (±173.21,−200)→(0,−500)
- `------xian------`（旧符号）
- `_CLOSEDFILLED`：**不要删**——标注箭头块，留下的 seikentsukaiNB 样本箭头引用它
- `_None` 已删（箭头改为无）；`Standard` 文字/标注/引线样式、`Continuous` 线型：CAD 强制，删了会补回

## 二、⚠️ 坑（改模板/出图前务必看）

1. **DXF→DWG 的 accoreconsole SAVEAS 会把 MLEADER 的行距比例打回 1.0！**
   用 ezdxf 写好 DXF 再 SAVEAS 成 DWG，读回一定是 lsf=1.0。
   必须在 DWG 上用 **AutoCAD COM**（PowerShell `New-Object -ComObject AutoCAD.Application.25`）：
   ```powershell
   $o = $doc.HandleToObject("1469B5")   # 要改的 MULTILEADER handle
   $o.TextLineSpacingDistance = 400.0  # 自动算 TextLineSpacingFactor=.685714…
   $doc.SaveAs("C:\Temp\cadread\xxx.dwg")
   ```
   改完用 accoreconsole `_.DXFOUT` 读回验证（lsf=0.685714…，char_height 350 → 400mm）。
   - accoreconsole 里没有 ActiveX（`vlax-ename->vla-object` 返回 nil）；
     AutoLISP `entmod` 改 `(45 . 0.6857)` 内存里能改但马上被 AutoCAD 摦回 1.0 —— 只能走 COM。
   - **每次再经 DXF→DWG 存盘都会丢，必须重新 COM 设一遍。**
2. **WBLOCK `*` 会丢掉没用到的样式**（只剩用到的几个、块全没）。
   做模板/存 DWG 用 SAVEAS：`_.SAVEAS` → 先答文件格式 `2018` → 再答文件名（ASCII 路径）。
   WBLOCK 的输出路径也必须是 ASCII。
3. **删文字样式前先把引用改到 JJB_TXT**：dimstyle 的 dimtxsty（工程字）、
   线型 接地线 的 340（EESLTYPE）、以及匿名标注块 *D8 里 MTEXT 的 style（工程字）。
   漏一个 → 文件能写但 AutoCAD 读后 DXFOUT 残缺（只有 3 万字节、没 EOF、可能像卡住）。
   检查方法：读回 DXFOUT 看结尾是不是 `EOF`、EZdxF 能不能读。
4. 删 `_None` 块前把 MLEADER 的 arrow_head_handle 清掉（`"0"`）并确认 style 的 arrow 已 None。
5. 别删 `_CLOSEDFILLED`（dim 箭头用）、`Standard` 文字/标注/多行引线样式、`Continuous` 线型——CAD 会补回或坏。
6. `mleader.copy()` 后不要 `translate()`（dogleg_vector 归一化 0 除崩）——
   手动平移 context.base_point / plane_origin / mtext.insert / leaders[*].last_leader_point /
   lines[*].vertices 的 Vec3 坐标。
7. **用 ezdxf 的 MLeader builder 画会让 `property_override_flags=2147483647`（全位）**，
   会把 attachment=1 / arrow size=4 等 ezdxf 默认值顶上去 —— 不再像样式。
   要让引线真正跟样式走：从模板里好的那条 mleader `copy()` 用，或只改必要字段。
   样式里两条关键值 text_alignment_type=2、text_color=−1073741824 已写入
   `cad_export.SEIKENTSUKAI_MLEADERSTYLE`。
8. 主 `标注模板.dwg` 的说明文字还是旧计数（"（6 个）"），以 `标注模板_复核.dwg` 为准看样本。
9. 自动保存截图/临时文件 `.tmp/`、HANDOFF.md 不入库；模板二进制放 `gh-repo/cad_standard/` 已入库。

## 三、常用入口
- 样式定义常量：`gh-repo/cad_export.py`
  （`STYLE_NAME="JJB_TXT"`、`SEIKENTSUKAI_DIMSTYLE`、`SEIKENTSUKAI_MLEADERSTYLE`、`GROUND_LINETYPE`）
- 复核/重建样本的脚本：`.tmp/build_verify_template.py`、`.tmp/adjust_mleader_style.py`、
  `.tmp/set_template_line_spacing.py`、`.tmp/fix_linetype_scale.py`、`.tmp/final_prune_template.py`
- 关键历史：HANDOFF.md 的 2026-12-17 21:xx 各段（base.dwg 样式 → 块 → 模板 → 引线/行距/线型）

## 四、接地网平面图特别规则（接地特色 —— 只用于接地图，**不改标准模板**）

依据：Desktop `接地网平面图_74x53.dwg`（2026-12-17 21:00 主人调的那版）。
画接地网图时，在标准样式之上**局部**加这些；标准模板 / `cad_export` 标准值一律不动。

1. **尺寸标注**（所有 22 个 DIMENSION，样式仍 `seikentsukaiNB`）加**对象级替代**：
   - `dimscale = 500.0`（标准的 100 × 5）
   - `dimlfac = 0.001`（mm → m）
   - `dimdec = 1`
   - `dimzin = 0`
   → 尺寸读成 `6.0 / 72.0 / 51.0`（米制 1 位小数）。
2. **文字高 ×5**（接地网图专用字号）：
   - 图名 700 → **3500**
   - 正文说明 350 → **1750**
   - 图例标题 450 → **2250**
   - 图例名 300 → **1500**
   - 位置也按主人的版：图名 y=69000；三行说明 59000 / 56000 / 53000；
     图例标题 (−7080, −5916)；图例名 y=−11666（x −80 / 21757 / 43651 / 61878）。
3. **多行引线**：字高 350 → **1750**（接地网图）；行距比例仍 0.685714…（至少）。
4. **图例 4 个块**放大 **3 倍**（xscale=yscale=zscale=3），位置
   (−4580 / 17257 / 39151 / 57378, −10416)。
5. 其余（网格/线型/颜色/块本体/标准样式表/标注样式里的 dimscale 等）都不动。
6. **正经图（主图）里画的所有块放大 2 倍**（x/y/z scale = 2）：
   - 垂直接地极 96 个（主图里的，不是图例里的）→ 2×（r300 → 600）
   - 接地检查井 2 个 → 2×
   - 以后用到的离子接地极 / 接地深井主图实例也一样 2×
   - **图例**里那 4 个样块保持 **3×**（第 4 条），别弄混

> ⚠️ 这些是接地网平面图的“特色”，别写回 `cad_standard/` 的模板、别改 `cad_export` 的标准常量；
> 只在画接地网图的图层/对象上做。
## 五、页面集成：接地设计页「导出接地图」（2026-12-17 晚，2026-12-18 凌晨改 DWG）

- 按钮在接地设计页顶部那排（`导出计算书` 旁边、`退出` 前）：**「导出接地图」**
  → 按当前算例 `_last` 快照直接导出到 **桌面**：`接地网平面图_YYYYmmdd_HHMMSS.dwg`（**AutoCAD 2004 DWG / AC1018**）。
- `gh-repo/grounding_plan_cad.py`：
  - `build_grounding_plan_dxf(last, out_path)` —— 画图为 DXF（底 = `cad_standard/标注模板.dxf`）：
    - layout / deep / ion_plan 来自页面快照；rod 位 = `vertical_electrode_positions(layout, DEFAULT_FILL, deep.positions)`；
      离子按 `ion_plan.replaced` 均匀挑（`i*n//k`）；接地检查井 2 座 = 两侧最外竖线的端跨跨中（不在交点）
    - 接地特色照第四节：字高×5、dim override（dimscale500 / dimlfac.001 / dimdec1 / dimzin0）、引线 1750（行距 .685714 → 2000）、
      主图块×2、图例块×3；4 类引线说明按当前是否有垂直接地极 / 离子 / 深井 / 检查井自动取舍
  - `export_grounding_plan_dwg(last, dest_dir=None)` —— 页面按钮走这个：
    1. 临时 DXF（`C:\Temp\FatFishWorkbench\grounding_plan_<ts>_<pid>.dxf`，ASCII 路径）
    2. `accoreconsole /i dxf /s scr` → `_.SAVEAS` → **`2004`**（→ AC1018 DWG；之前 2018 是 AC1032，主人要 2004 版）
    3. AutoCAD COM（PowerShell `New-Object -ComObject AutoCAD.Application.25`）逐条 MULTILEADER
       `TextLineSpacingDistance = 2000`（字高 1750 → 比例 .685714…；DXF→DWG 会把行距打回 1.0，必须补）
    4. 复制到 dest_dir；找不到 accoreconsole 会抛错（可用环境变量 `AUTOCAD_ACCORECONSOLE` 指定）。
    实测 24离+72垂示意：约 12 秒，产物 AC1018，读回 lsf .685714/2000、块 105、DIM 22、ML 4、audit 0。
- 测试 `tests/test_grounding_plan_cad.py`（2 条：24离+72垂示意；无措施默认；只测 DXF 构建）。
- 依赖 & Win7 兼容（2026-12-17 深夜做）：
  - Win7 = py3.8 → **ezdxf 1.1.4 + numpy 1.24.4**（开发机的 ezdxf 1.4.5 要 Python ≥3.10，不能用）。
    已装进 `C:\Temp\py38venv` 并验证：py38 下全量 **205 passed**。
  - 三份 spec（dir / onefile / mac）都：datas 加 `cad_standard`、hiddenimports 加 `grounding_plan_cad`、
    **numpy 从 excludes 去掉**（让 ezdxf 能打进包）。
  - 用 py3.8 + PyInstaller 6.22.3 实打 `artifacts/dist/FatFishWorkbench`（约 142 MB，240 文件），exe 冒烟启动 OK；
    archive 里确认有 ezdxf / numpy / grounding_plan_cad，`_internal/cad_standard/` 有模板。
  - DWG 还需本机有完整版 AutoCAD 的 accoreconsole + COM：`_find_accoreconsole` 现在搜 2004–2026 年份目录，
    COM ProgID 依次试 AutoCAD.Application.25 → .24 → … → .16 → AutoCAD.Application；可用环境变量
    `AUTOCAD_ACCORECONSOLE` 指定。**Win7 真机 + 老 CAD 尚未实测**（主人 12-18 去找带 CAD 的 Win7）。