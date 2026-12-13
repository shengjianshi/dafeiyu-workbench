# 接地模块公式表（LaTeX）

> 对应代码：`grounding_calc/grounding/inflow.py`、`grounding_preview.py`、`grounding_seq.py`
> 依据：GB/T 50065-2011 附录 B（入地电流部分）+ 短路电流计算教材口径
> 所有电抗默认**标幺值**（右上角 `*`），基准 $S_B=100\,\mathrm{MVA}$、$U_B$ 取平均额定电压。

---

## 一、基准量

$$
I_B=\frac{S_B}{\sqrt{3}\,U_B},\qquad Z_B=\frac{U_B^{2}}{S_B}
$$

$$
I_{k3}^{*}=\frac{I_{k3}}{I_B},\qquad I_{k1}^{*}=\frac{I_{k1}}{I_B}
$$

- $U_B$：平均额定电压（110→115、220→230、35→37、10→10.5 kV）
- $I_{k3}$、$I_{k1}$：该电压等级母线的三相短路电流、单相接地电流（kA）

---

## 二、系统正序电抗（三相短路，只看高压侧）

三相短路时低压侧不参与，主变不进正序路径：

$$
X_{s1}^{*}=\frac{1}{I_{k3}^{*}}=\frac{I_B}{I_{k3}}
$$

$$
Z_1=\frac{U_{ph}}{I_{k3}},\qquad U_{ph}=\frac{U_n}{\sqrt{3}}
$$

## 三、单相接地与零序比值

$$
I_{k1}=\frac{3U_{ph}}{Z_1+Z_2+Z_0},\qquad Z_1=Z_2
$$

$$
\frac{Z_0}{Z_1}=\frac{3I_{k3}}{I_{k1}}-2
$$

$$
X^{\left(0\right)*}=\frac{3}{I_{k1}^{*}}-2X_{s1}^{*}
$$

## 四、主变零序电抗

有名值（单台，折算到故障侧）：

$$
X_T=\frac{U_k\%}{100}\cdot\frac{U_N^{2}}{S_N}
$$

标幺值（容量基准 + 电压基准 $U_N/U_B$ 换算 + 并联台数 $N$）：

$$
X_T^{*}=\frac{U_k\%}{100}\cdot\frac{S_B}{S_N}\cdot\left(\frac{U_N}{U_B}\right)^{2}\cdot\frac{1}{N}
$$

中性点经小电阻 $R_n$ 接地时：

$$
X_{T0}=X_T+3R_n
$$

## 五、系统零序电抗（由并联关系反推）

零序网络：故障点处 $X_{s0}$ 与 $X_T$ 并联：

$$
X^{\left(0\right)*}=\frac{X_{s0}^{*}\,X_T^{*}}{X_{s0}^{*}+X_T^{*}}
$$

反解：

$$
X_{s0}^{*}=\frac{X^{\left(0\right)*}X_T^{*}}{X_T^{*}-X^{\left(0\right)*}}
$$

## 六、入地电流 I_n（零序分流器）

$$
I_n=I_{k1}\cdot\frac{X_{s0}^{*}}{X_{s0}^{*}+X_T^{*}}
=I_{k1}\cdot\frac{X^{\left(0\right)*}}{X_T^{*}}
$$

推导：零序电流 $I_0=I_{k1}/3$ 按阻抗反比分流，流入主变支路

$$
I_T^{(0)}=I_0\cdot\frac{X_{s0}^{*}}{X_{s0}^{*}+X_T^{*}},
\qquad I_n=3I_T^{(0)}
$$

## 七、附录 B 主公式（后续步骤）

$$
I_g=\left(I_{max}-I_n\right)S_{f1}\qquad\text{(B.0.1-1，站内)}
$$

$$
I_g=I_n\,S_{f2}\qquad\text{(B.0.1-2，站外)}
$$

$$
I_G=D_f\,I_g
$$

$$
V=I_G\,R\qquad\text{(B.0.4)}
$$

分流系数（$s>10$ 简化式，B.0.2-11）：

$$
S_{f1}=1-\left[e^{-\beta}\left(1-\frac{Z_m}{Z_s}\right)+\frac{Z_m}{Z_s}\right]
$$

衰减系数（表 B.0.3 的精确式）：

$$
D_f=\sqrt{1+\frac{T_a}{t_f}\left(1-e^{-2t_f/T_a}\right)},\qquad
T_a=\frac{X/R}{\omega}
$$

## 八、界面公式标注

- 系统简图：$I_{k1}$、$I_n$
- 正序图：$X_{s1}^{*}$、$I_{k3}^{*}$
- 零序图：$X_{s0}^{*}$、$X_T^{*}$、$I_K^{\left(0\right)}=I_{k1}/3$、$I_n=3I_T^{\left(0\right)}$

---

## 记号对照

| LaTeX | 含义 |
|---|---|
| $I_{k3}$ | 三相短路电流（kA） |
| $I_{k1}$ | 单相接地电流（kA） |
| $I_B$ | 基准电流（kA） |
| $I_n$ | 流经本站中性点的故障电流（kA） |
| $X_{s1}^{*}$ | 系统侧正序电抗（标幺） |
| $X_{s0}^{*}$ | 系统侧零序电抗（标幺） |
| $X_T^{*}$ | 主变零序电抗（标幺，含台数） |
| $X^{(0)*}$ | 零序并联等效电抗（标幺） |
| $U_k\%$ | 变压器短路阻抗百分数 |
| $S_N$ | 单台变压器额定容量（MVA） |
| $U_N$ | 变压器额定电压（kV） |
| $N$ | 并联变压器台数 |
| $R_n$ | 中性点接地电阻（Ω） |
