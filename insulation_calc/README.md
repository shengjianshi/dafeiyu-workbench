# insulation —— 设备绝缘水平与海拔修正（GB 311.1-2012）

大肥鱼工作台「设备绝缘水平」模块的计算内核。纯标准库，无第三方依赖，Python ≥ 3.10。

> **数据状态：空表。**
> `insulation/tables.py` 里的 `LEVELS` 等主人提供表样与数值后逐条录入。
> 在录入之前，`compute()` 会返回空表并明确提示"数据尚未录入"，
> **不会凭空编造任何耐受电压。**

## 一、能算什么

| 输入 | 输出 |
|---|---|
| 标称电压（3~1000kV） | 设备最高电压 Um（GB 156 / GB 311.1-2012 标准值） |
| 海拔（0~6000m） | 外绝缘的耐受电压海拔修正（≤1000m 不修正） |
| 户内 / 户外 | 取干试 / 湿试那一组数据 |

修正口径：海拔 > 1000m 时，外绝缘每升高 100m 提高 1%，按 5kV 步长向上取整；内绝缘不修正。
（GB 311.1-2012 本身走 GB/T 16927.1 的大气校正，两套口径不同，换口径只需改
`core.RATE_PER_100M` 与 `core._factor()` 一处。）

## 二、跑起来

```python
from insulation import compute

r = compute("110", altitude_m=3000)
print(r.title)          # 110kV（Um=126kV）户外设备绝缘水平（GB 311.1-2012）
for row in r.matrix():
    print(row)
```

## 三、录入数据

只改 `insulation/tables.py` 的 `LEVELS`，一行一个「设备类型 + 绝缘部位」：

```python
LevelRow(
    key="110-T1", device="主变压器", insulation="内绝缘",
    pf_kv=200, li_kv=480, si_kv=None, external=False,
    basis="GB 311.1-2012 表 2",
)
```

- 范围 I（≤220kV）：工频 + 雷电冲击，`si_kv=None`
- 范围 II（≥330kV）：操作冲击 + 雷电冲击
- `external=True` 的才是外绝缘，才随海拔修正

录完跑一遍自检：

```python
from insulation import check
print(check())      # [] 表示结构上没问题（数值仍需人工对规范）
```

## 四、测试

```powershell
python -m pytest -q
```

## 五、没做的

- 配合系数校核（避雷器保护水平 vs 设备绝缘水平）
- 变压器中性点间隙
- 设备绝缘水平的数值本身（等数据）

这几块等规范原文到手再接，不先搭空壳。
