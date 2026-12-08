# 边界论证手册（独立验证的数学依据）

本文件给出套件所有关键判定的**手工可算边界论证**。所有数值单位均为
十分之一 dBm/dB 的整数；区间一律是闭区间 `[lo, hi]`，等号属于区间。
预言机 `oracle.py` 的端点模型按下列公式实现，点集枚举模型在全部网格上
与之逐例一致（每次运行 91,125 例交叉核对）。

## 1. 区间算术与方向预测

设发送功率闭区间 `T=[t_lo,t_hi]`，路径累计损耗闭区间
`L=[l_lo,l_hi]`（多段损耗界分别相加：下界之和、上界之和）。

区间减法（最坏组合：最小发送减最大损耗得最小接收功率）：

```
P = T - L = [t_lo - l_hi, t_hi - l_lo]
```

多段时 `L = Σ L_i`（`[Σ lo_i, Σ hi_i]`）。反向 `ba` 遍历逆序器件并取
每段 `ba` 谱；加法可交换，所以累计界只依赖各段所选方向的界，顺序影响
损耗账条目顺序与缺谱定位，不影响总和。

**独立有限模型**：把区间当作整数点集，`P` 的点集是
`{ t - Σ l_i : t ∈ T 的整数点, l_i ∈ L_i 的整数点 }`，对小网格做笛卡尔
积枚举取 min/max，结果与上式完全相同（例如 `T=[-20,-10]`、`L=[12,12]`
枚举 2 个发送点 × 1 个损耗点得 `{-32,-22}`）。

波长门：方向发送波长 `nm = 发送端模块.tx_nm`，必须等于接收端模块
`rx_nm`，否则状态 `wavelength`（不生成预测）。任一器件在该波长无谱：
`loss_trace.total = None`，状态 `unknown`。波长不配优先于缺谱
（生产 `budget.calculate` 先归集损耗再做波长判断，二者都无副作用，
状态优先级一致）。

## 2. 接收窗口包含 / 相交 / 不交的等号边界

接收窗口 `R=[r_lo,r_hi]`，预测 `P=[p_lo,p_hi]`。闭区间关系：

| 条件（按顺序） | 关系 | 预算状态 |
|---|---|---|
| `p_hi < r_lo` 或 `p_lo > r_hi` | outside（不交） | `outside` |
| 否则 `p_lo >= r_lo` 且 `p_hi <= r_hi` | inside（完全包含，等号允许） | 进入储备判定 |
| 否则（相交但至少一边越界） | overlap | `partial` |

关键等号：

- `p_hi == r_lo`（预测上界恰好碰到窗口下沿）：交集是单点 `(r_lo)`，
  仍算相交；若预测其余部分在窗外，则 `partial`，**不是** `outside`。
- `p_lo == r_hi` 同理（PREC-001 的 partial 变体即此情形）。
- `p_lo == r_lo` 且 `p_hi <= r_hi`：完全包含，低侧余量为 0，仍属窗内。

## 3. 双侧储备：正好达标与恰好不足

定义两侧余量（都以“向窗外还有多少整数单位”计）：

```
m_low  = p_lo - r_lo     # 低功率侧（接收灵敏度方向）余量
m_high = r_hi - p_hi     # 高功率侧（过载方向）余量
m*     = min(m_low, m_high)
```

完全包含时 `m_low,m_high >= 0`。储备 `r`（整数，0..100）的判定：

| 条件 | 状态 |
|---|---|
| `relation == outside` | `outside` |
| `m_low < 0` 或 `m_high < 0` | `partial` |
| `m* < r` | `thin`（窗内但储备不足；`m* == r` 不算不足） |
| `m* >= r` | `ready` |

等号边界的穷举证明（套件 B2）：对 45×15×45 = 30,375 个
`(T,L,R)` 组合，取所有 `P ⊆ R` 的配置（3,697 个），令
`r = m*` 生产必须给 `ready`，令 `r = m*+1` 生产必须给 `thin`，
共 7,394 次调用全部一致。这把“储备正好达标 / 不足 1”从单个例子
升级为整个小整数域上的边界证明。

### 边界族 F（P1/P2 的统一手工模型）

固定 `T=[-20,-10]`、`R=[-40,-20]`、`r=2`、单段精确损耗 `l`
（损耗区间退化为 `[l,l]`）：

```
P(l)    = [-20-l, -10-l]
m_low(l)  = 20 - l
m_high(l) = l - 10
```

包含窗口 ⇔ `m_low>=0 且 m_high>=0` ⇔ `10 <= l <= 20`（闭区间）。
`ready` ⇔ `m* >= 2` ⇔ `12 <= l <= 18`。逐行手算表（`FAMILY-*` 用例）：

| l | P(l) | m_low | m_high | 手工状态 | 边界含义 |
|---:|---|---:|---:|---|---|
| 5 | `[-25,-15]` | 15 | -5 | partial | 与 R 在 `[-25,-20]` 相交，高侧越界 5 |
| 9 | `[-29,-19]` | 11 | -1 | partial | 高侧越界恰好 1 |
| 10 | `[-30,-20]` | 10 | 0 | thin | `P.hi == R.hi` 贴窗沿；储备 2 不足 |
| 11 | `[-31,-21]` | 9 | 1 | thin | 高侧余量 1 = 储备差 1 |
| **12** | `[-32,-22]` | 8 | **2** | **ready** | 高侧余量恰好等于储备 2 |
| 18 | `[-38,-28]` | **2** | 8 | ready | 低侧余量恰好等于储备 2 |
| 19 | `[-39,-29]` | 1 | 9 | thin | 低侧储备差 1 |
| 20 | `[-40,-30]` | 0 | 10 | thin | `P.lo == R.lo` 贴窗沿 |
| 21 | `[-41,-31]` | -1 | 11 | partial | 低侧越界恰好 1 |
| 31 | `[-51,-41]` | -11 | 21 | outside | `P.hi=-41 < R.lo=-40`，完全不交 |

注意 `l=5` 一行曾被误判为 outside：`P.lo=-25` 仍在 `R` 的跨度内
（`-40 <= -25 <= -20`），真正的高侧不交要求 `P.lo > R.hi=-20`，
在本锚点下需要 `l<0`（损耗非负，不可达）。三方比对中的“手工期望 vs
预言机”环节捕获了这个笔误，修正为 partial——这正说明独立论证的必要性。

### P1B 高侧减损到 outside 的阶梯

换高发送锚点 `T=[-15,-5]`，其余不变：

```
P(l)=[-15-l,-5-l]；m_low=25-l；m_high=l-15；ready 区间 17<=l<=23。
```

| l | P(l) | m_low | m_high | 状态 |
|---:|---|---:|---:|---|
| 17 | `[-32,-22]` | 8 | 2 | ready（高侧储备等号） |
| 16 | `[-31,-21]` | 9 | 1 | thin（减 1 即储备不足） |
| 15 | `[-30,-20]` | 10 | 0 | thin（贴窗沿） |
| 14 | `[-29,-19]` | 11 | -1 | partial（越界 1） |
| 5 | `[-20,-10]` | 20 | -10 | partial（在 `-20` 相触后越界） |
| 4 | `[-19,-9]` | 21 | -11 | **outside**（`P.lo=-19 > R.hi=-20`） |

**P1 结论的边界论证**：损耗 `l` 减小 → `P` 的两个端点同步**上移**
（数值变大、功率变强）。在低功率侧这会增大 `m_low`（看似更好），
但在高功率侧 `m_high=l-15`（或族 F 的 `l-10`）随 `l` 减小而减小；
当 `m_high` 从 `2`（=储备）降到 `1/0/-1/...` 时，状态依次
ready→thin→partial，继续减小到端点越过 `R.hi` 且不相交时为 outside。
因此“损耗越小验收越好”只在远离接收上限时成立；接收窗口是**双侧**
闭区间，过载侧同样是硬边界。内置样例 `E-28`（预测上界 `-22` 高于
乙模块接收上界 `-30`）是同一机理的生产数据实例。

## 4. 实测证据：误差跨窗与预测交集

接收端读数 `(q,e)` 展开为误差闭区间 `O=[q-e, q+e]`。判定顺序：

1. `reading.nm != budget.nm`（预算方向的发送波长）→ `wrong_wave`；
2. `budget.prediction is None`（wavelength/unknown）→ `unresolved`；
3. `containment(R, O)`：
   - `O ∩ R = ∅`（闭区间端点严格分离）→ `outside`（冲突）；
   - 相交但 `O ⊄ R`（含 `O` 反包 `R`、或仅端点相触后越出）→ `uncertain`；
   - `O ⊆ R` → 进入预测交集：`I = intersect(P, O)`；
     `I is not None`（含单点交集）→ `consistent`；否则 `deviation`（冲突）。

证据聚合（双方向）：两向都 `consistent` → `consistent`；任一方向
`outside/deviation` → `conflict`；其余（`wrong_wave/unresolved/uncertain`
混合）→ `incomplete`。配对不存在 → `missing`。

### P2 表（固定族 F 的 l=12 ready 与 l=11 thin，读数 q=-22）

| l | 预算 | e | O | 与 R 的关系 | 与 P 的交集 | 证据 | 整条结论 |
|---:|---|---:|---|---|---|---|---|
| 12 | ready `P=[-32,-22]` | 3 | `[-25,-19]` | 上沿 `-19>-20` 跨窗 | 不评估 | uncertain | review |
| 12 | ready | 2 | `[-24,-20]` | 上沿恰贴 `-20`，包含 | `[-24,-22]` | consistent | **accept** |
| 12 | ready | 0 | `[-22,-22]` | 窗内 | 单点 `[-22,-22]`（P 上界） | consistent | accept |
| 11 | thin `P=[-31,-21]` | 3 | `[-25,-19]` | 跨窗 | 不评估 | uncertain | review |
| 11 | thin | 2 | `[-24,-20]` | 贴边包含 | `[-24,-21]` | consistent | **review** |
| 11 | thin | 0 | `[-22,-22]` | 窗内 | 单点 `-22∈P` | consistent | **review** |

**P2 结论的边界论证**：误差宽度只改变 `O` 的端点，从而改变证据状态
（`e=3→2` 时 uncertain→consistent）；预算 `P/R/r` 完全不含读数，
同一 `l=11` 下三种误差的预算状态恒为 thin。验收规则要求“双向预算皆
ready **且** 双端观测一致”，合取式中预算支为假时，观测支再强也只能
得到 review（若证据冲突则 reject）。收窄误差是提高测量可信度的手段，
不能替代功率预算。

其他证据边界用例：`BND-02`（q=-20,e=0，O 贴上沿但与 P=[-32,-22]
有 2 单位间隙 → deviation→conflict→reject）、`BND-04`（q=-19 比
窗上沿高 1 → outside）、`BND-05`（q=-30,e=15，O=[-45,-15] 反包 R
→ uncertain）。证据网格 89,100 个 `(R,P,q,e)` 组合 + 3 个波长/
缺预测优先级例与生产 `measurement.reconcile` 逐例一致。

## 5. 配对与配置身份边界

配对候选只来自同时满足以下条件的读数：

- `channel == 本光路`；
- `tick <= as_of`（观察截止，等号保留）；
- `revision == 清单 revision`（**配置标识**；演练配置有新 revision，
  旧清单读数一律不进入候选组）。

同 session 内 `a/b` 端点两两组合，`skew=|ta-tb| <= max_skew`
（等号合格：`PAIR-02` skew=3/max=3 配对；`PAIR-02B` max=2 不配对）。
唯一排序键：

```
rank = (-min(ta,tb), -max(ta,tb), skew, session, a_id, b_id)
```

取字典序最小——即“较早端点刻度尽量晚”优先，再比“较晚端点刻度”，
再比时差、组名、读数编号。配对网格 49 个刻度对 × 5 截止 × 4 时差
= 980 例与生产 `pairing.select` 的选中编号完全一致；命名用例覆盖
最晚 min 胜出（PAIR-01）、截止过滤（PAIR-03，tick 150 > 120）、
组名字典序平局（PAIR-04）、旧 revision 整组排除（CFG-01）与
新旧共存只选当前组（CFG-02）。

**P3 结论的边界论证**：跨配置读数在过滤阶段就被移除，不会产生配对，
因此后续证据为 `missing`、验收至多 review；它不可能以“同组读数”身份
进入 `measurement.reconcile`。替换演练 `trial.conduct` 生成
`演练-<sha256>` 新配置身份，其 `inspect` 因 revision 不匹配而
`pair=unpaired`、`delta.observations_invalidated=true`；原清单对象
不被修改，原结论仍 accept。只有向演练清单补录加盖新 revision 的
读数（模拟候选配置下的新测量），配对与验收才重新成立（`P3-TRIAL`
端到端断言：补测后 session=`drill-g`、结论 accept）。

## 6. 整条光路优先级与 PREC-001

合同优先级（`oracle.qualify_spec`，逐方向谓词）：

```
reject  当且仅当  任一方向 budget ∈ {wavelength, outside, partial}
                  或 evidence == conflict
accept  当且仅当  两方向 budget 都 == ready 且 evidence == consistent
review  其余（unknown / thin / 缺配对 / missing / incomplete）
```

命名组合用例逐项锁定：`DUAL-01` 双波长交叉全 ready+一致→accept；
`DUAL-02` 单方向缺谱→unknown→review；`DUAL-05` 波长不配→reject；
`QUAL-01` 双 ready 但一方向证据 outside→conflict→reject；
`QUAL-03` 双 ready 无配对→review。

**PREC-001 边界论证**（最小反例 `DUAL-03`，束见
`findings/PREC-001-baseline-bundle.json`）：

- 方向 ab（1310）：两段 1310 损耗均 `[0,0]`，`T_OA=[-15,-5]`，
  `R_OB=[-100,-20]` → `P_ab=[-15,-5]`；`P.lo=-15 > R.hi=-20`
  → 与窗口完全不交 → **outside**（硬拒绝）。
- 方向 ba（1490）：逆序先经 S2，而 S2 只有 1310 谱 → **unknown**。
- 配对存在（tick 10/11，skew 1）；乙端读数波长 1550 ≠ ab 预算波长
  1310 → `wrong_wave`；甲端读数对 unknown 预算 → `unresolved`；
  证据聚合为 `incomplete`（非 conflict）。

按合同第 19 行（README）“任何方向……预测部分或完全超出接收窗口……
验收为不通过”，预期 **reject**。基线生产 `qualify` 先取
`worst_budget`，其折叠次序为
`('wavelength','unknown','outside','partial','thin')`，在
`{outside, unknown}` 上返回 `unknown`；旧 `qualify` 只判断折叠标签
∈ 硬拒绝集合，于是落到 review。修复（`lumengauge/qualification.py`）
改为对 `budgets.values()` 做逐方向硬拒绝存在性判断，折叠标签仅保留
作诊断字段。修复后该用例与 `DUAL-04`（partial 变体）、集成扫掠中
28 个同类世界全部三方一致，11 条现有工作流与 HTTP 样例计数不变。
