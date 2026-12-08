# 光尺 LumenGauge · 独立自动化验证套件（`independent_verify/`）

一套与生产代码 `lumengauge/` **完全解耦**、可长期重复执行的独立验证。它不把
现有函数的输出当作期望值，而是用另一个独立有限模型和可手工算出的边界论证
推导预期，再与生产实现三方比对；发现偏差时自动保存最小可重放束。

## 运行

在仓库根目录（与运行 `python3 -m lumengauge.verify_workflow ...` 相同的位置）：

```bash
python3 -m independent_verify
# 或
./run_independent_verify.sh
```

常用选项：

```bash
python3 -m independent_verify --no-legacy                 # 跳过 11 条现有工作流复跑
python3 -m independent_verify --report-dir /tmp/iv        # 自定义报告目录
python3 -m independent_verify.replay --list               # 列出 44 个命名用例
python3 -m independent_verify.replay --case DUAL-03-PREC-CORNER-OUTSIDE
python3 -m independent_verify.replay var/independent-verify/deviations/<id>.json
```

- 退出码 `0` = 全部一致；`1` = 存在偏差/失败（适合接 CI 或定时复核）。
- 默认产物目录 `var/independent-verify/`（`var/` 已在 `.gitignore`）：
  - `report-latest.json` / `report-latest.md`：范围、分区计数、差异、现有工作流状态；
  - `runs/run-<UTC时间>.json`：每次运行的历史报告；
  - `deviations/<用例>.json`：每个偏差的自包含可重放束（输入、独立期望、
    生产实际、差异路径、边界论证、重放命令）。
- 套件自身约 1 秒跑完（含 11 条真实工作流约 0.5 秒），确定性可重复
  （集成扫掠种子固定 `20261208`）。

## 独立性与三层判定

| 层 | 文件 | 说明 |
|---|---|---|
| 独立预言机 | `oracle.py` | **不导入 `lumengauge`**；只用标准库。两套互相独立的推导：A 端点不等式/闭区间余量决策树；B 整数点集 + 笛卡尔积枚举（Minkowski 和/差、子集/交集）。每次网格运行对 91,125 例交叉核对 A=B。 |
| 可穷举生成 | `generator.py` | 小整数网格：功率区间轴 `-4..4`（45 个闭区间）、损耗轴 `0..4`（15）、储备 `0/1/2`、读数中心 `-5..5`、误差 `0..3`、配对刻度 `0..6`、截止/时差网格；另有 240 个固定种子组合世界。 |
| 手工边界用例 | `catalog.py` | 44 个最小受控用例，每个带 `expect` 字面值与中文边界论证；运行时要求 **手工期望 = 独立模型 = 生产实现** 三方一致。 |
| 执行/比对/落盘 | `engine.py` | 调用生产 `normalize/Context/inspect`（以及 `budget.calculate`、`measurement.reconcile`、`pairing.select`、`trial.conduct`）作为被测系统；投影语义字段后深比较；写报告与偏差束；进程内复跑 11 条 `verify_workflow`。 |
| 重放 | `replay.py` | 重放偏差束或命名用例，打印逐条期望与生产结论。 |

覆盖的规则边界（详见 [`BOUNDARY_ARGUMENTS.md`](BOUNDARY_ARGUMENTS.md)）：

1. 方向预测闭区间加减：`P=[T.lo-L.hi, T.hi-L.lo]`，双向不同波长（1310/1490）、
   逆序遍历、`ab/ba` 各自损耗谱、缺谱 `unknown`、波长不配 `wavelength`。
2. 接收窗口包含/相交/不交的**等号边界**：端点相触算相交/包含（闭区间）。
3. 双侧余量 `m_low=P.lo-R.lo`、`m_high=R.hi-P.hi` 与储备门槛：
   `min(m) == r` 恰好达标 `ready`，`min(m) == r-1` 不足 `thin`；
   B2 扫掠对 3,697 个包含配置逐一验证 `r=m*`→ready、`r=m*+1`→thin。
4. 读数误差区间 `O=[p-e,p+e]`：跨窗 `uncertain`、窗内与预测点交/面交
   `consistent`（单点交集也算）、窗内但与预测不交 `deviation`、完全出窗
   `outside`、波长错 `wrong_wave`、预算未决 `unresolved`。
5. 同组配对：配置标识 `revision` 过滤、`tick<=as_of`、`skew<=max_skew`
   （等号合格）、`(-min tick,-max tick,skew,session,ids)` 唯一排序。
6. 整条光路优先级：任何方向 `wavelength/outside/partial` 或证据 `conflict`
   → `reject`；否则双向 `ready` 且证据 `consistent` → `accept`；其余
   `review`。

## 三条特别证明（套件内 12 条主张全部断言）

- **P1 减小损耗不一定让验收更好**：损耗减小使预测区间整体**上移**
  （接收功率变大），在窗口高功率侧（过载端）会吃掉高侧余量。边界族
  `T=[-20,-10], R=[-40,-20], r=2` 中 `l=12` ready（高侧余量恰=2），
  仅把损耗减 1 到 `l=11` 即退化为 thin；另一高发送锚点族中
  `l=17→16→15→14→5→4` 给出 `ready→thin→thin→partial→partial→outside`
  的完整劣化阶梯（`P1B-*` 用例）。
- **P2 收窄误差可以改变观测状态但不能替代预算**：固定 `l=11` 的 thin 预算，
  读数 `q=-22` 的误差 `e=3→2` 使证据 `uncertain→consistent`；但三种误差
  宽度下整条光路都是 `review`。只有预算本身 ready（`l=12`）时，收窄误差
  才能把结论从 review 变为 accept（`P2-*` 六行表）。预算状态在同一 l 下
  不随误差变化。
- **P3 跨配置读数不能变成有效证据**：`revision` 不匹配的同组读数在配对
  过滤阶段被剔除（`CFG-01/02`、配对网格）；替换演练生成的演练配置身份
  与旧读数不同，演练后配对 `unpaired`、证据 `missing`、结论不能 accept，
  且 `observations_invalidated=True`；源清单原结论仍 accept。给演练配置
  补盖新标识的读数后才能重新配对复核（`P3-TRIAL` 端到端主张）。

## 本轮发现并修复的生产偏差：PREC-001

独立扫掠在“一个方向硬越界 + 另一方向缺谱 unknown + 证据非冲突”的组合上
发现生产验收优先级与合同不符：`lumengauge/qualification.py` 先把双向预算
折叠成单个“最坏标签”（`worst_budget` 次序中 `unknown` 先于 `outside/partial`），
再只对该标签判拒绝，导致 `{outside, unknown}` 被误判 `review`（合同要求
`reject`）。最小反例与基线证据保存在 [`findings/FINDINGS.md`](findings/FINDINGS.md)
与 [`findings/`](findings/)（基线偏差束 + 红色运行日志）。修复为逐方向存在性
硬拒绝谓词；修复后本套件 280,034 项检查全绿、11 条现有工作流与 HTTP 冒烟
全部保持通过，`DUAL-03/04` 成为永久回归用例。

## 与现有生产工作流的关系

- 不修改 Web、服务入口、存储、交接等模块；唯一生产改动是
  `lumengauge/qualification.py` 的验收聚合谓词（见 FINDINGS）。
- 现有 11 条 `python3 -m lumengauge.verify_workflow <workflow>` 命令在修复后
  逐条复跑通过；套件第 7 区段还会在同一进程内复跑全部 11 条。
- 报告与偏差束写入 gitignore 的 `var/`；`findings/` 下的历史证据随仓库保留。
