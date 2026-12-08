# 验证发现记录（Findings）

本目录保存独立验证套件在开发过程中捕获的偏差证据。运行期新偏差会自动
写入 `var/independent-verify/deviations/`（gitignore 的运行产物）；
已确认并修复的发现把最小束归档到这里，作为长期回归证据。

## PREC-001 · 双向预算折叠导致验收优先级被缺谱方向掩盖（已修复）

- **发现方式**：`python3 -m independent_verify` 首次对基线运行；
  手工用例 `DUAL-03-PREC-CORNER-OUTSIDE` / `DUAL-04-...-PARTIAL`
  与集成扫掠中 28 个确定性世界出现 `qualification.state` 分歧。
  基线红色运行日志：[`baseline-run-red.log`](baseline-run-red.log)。
- **最小可重放束**：
  - [`PREC-001-baseline-bundle.json`](PREC-001-baseline-bundle.json)（outside 变体）
  - [`PREC-001-variant-partial-baseline-bundle.json`](PREC-001-variant-partial-baseline-bundle.json)（partial 端点相触变体）
- **重放命令**（修复后的当前代码应输出“一致”，退出码 0）：

  ```bash
  python3 -m independent_verify.replay independent_verify/findings/PREC-001-baseline-bundle.json
  python3 -m independent_verify.replay --case DUAL-03-PREC-CORNER-OUTSIDE
  ```

### 输入（最小清单，全部为小整数）

一条光路 `C1`，双波长交叉模块、两段器件：

| 实体 | 关键值 |
|---|---|
| OA（甲） | tx_nm=1310, rx_nm=1490, `tx=[-15,-5]`, `rx=[-100,-20]`, reserve=5 |
| OB（乙） | tx_nm=1490, rx_nm=1310, `tx=[-20,-10]`, `rx=[-100,-20]`, reserve=5 |
| S1 | 1310 `ab=ba=[0,0]`；1490 `ab=ba=[10,10]` |
| S2 | 仅 1310 谱 `ab=ba=[0,0]`（**缺 1490 谱**） |
| 光路 | `C1: OA—[S1,S2]—OB` |
| 读数 | `rA`@a 组 g rev `PREC-R1` nm=1490 tick=10 power=-50 err=0；`rB`@b 同组 nm=**1550** tick=11 power=-50 err=0 |
| 复核参数 | `as_of=100`, `max_skew=10` |

### 独立边界论证的预期

- `ab`（1310，正向经 S1+S2）：累计损耗 `[0,0]` →
  `P_ab=[-15-0,-5-0]=[-15,-5]`；接收窗 `R_OB=[-100,-20]`。
  `P.lo=-15 > R.hi=-20`，闭区间下完全不交 → 预算 `outside`
  （`low_margin=85, high_margin=-15`）。
- `ba`（1490，逆序 S2→S1）：S2 无 1490 谱 → 累计损耗未知 →
  预算 `unknown`，`missing=['S2']`。
- 配对：同组、同 revision、tick 10/11、skew=1 ≤ 10 → paired。
- 证据：ab 使用乙端读数 `rB`，其波长 1550 ≠ 方向预算波长 1310 →
  `wrong_wave`；ba 使用甲端 `rA`，预算无预测 → `unresolved`；
  聚合 `incomplete`（**不是 conflict**）。
- 合同（README「验算与验收」）：“任何方向波长不配、预测部分或完全
  超出接收窗口，或者实测冲突，验收为不通过” → **`reject`**。

### 基线生产实际（修复前）

```json
{"state": "review", "budget": "unknown", "evidence": "incomplete"}
```

根因：`lumengauge/directions.py` 的 `worst_budget` 按
`('wavelength','unknown','outside','partial','thin')` 折叠双向状态，
`{outside, unknown}` 被折叠为 `unknown`；旧
`lumengauge/qualification.py` 仅在折叠标签
`∈ ('wavelength','outside','partial')` 时 reject，于是硬越界方向被
缺谱方向掩盖。

### 修复与回归锁定

- 修改 `lumengauge/qualification.py`：拒绝判定改为对
  `budgets.values()` 逐方向检查硬拒绝状态（并保留 `worst_budget`
  标签作为诊断字段）。这是满足合同的最小改动。
- 回归用例：`DUAL-03-PREC-CORNER-OUTSIDE`、
  `DUAL-04-PREC-CORNER-PARTIAL` 已进入 `catalog.NAMED_CASES`，
  每次运行三方比对；集成扫掠的固定种子世界包含同类组合。
- 验证结果：修复后完整套件 **280,034/280,034 项通过（GREEN）**；
  11 条 `lumengauge.verify_workflow` 命令全部仍 OK；HTTP 实测
  `/api/lumen/summary` 对内置样例计数仍为
  `{accept:1, review:0, reject:2}`，对本最小束 `/api/lumen/inspect`
  返回 `qualification.state=reject`。

### 过程中被三方比对捕获的验证侧自身错误（已更正）

- 手工边界表 F 的 `l=5` 行曾误标 `outside`：实际 `P=[-25,-15]`
  与 `R=[-40,-20]` 相交于 `[-25,-20]`，应为 `partial`；真正的
  高侧 outside 阶梯改由 P1B 锚点 `T=[-15,-5]` 的 `l=4` 给出。
- 独立预言机 `qualify_spec` 一度漏写 `evidence=='conflict'` 拒绝分支，
  被 11 个“生产 reject / 预言机 review”的集成世界反向捕获并修正。
- 若干用例构造错误（`CFG-02` 的 `as_of=100` 截断 tick=103、
  `CFG-01` 的 `sessions` 应为过滤后会话列表 `[]`、P1B-L14
  `low_margin` 笔误 10→11、B2 扫掠未随配置更新共享上下文行），
  均由“手工期望=独立模型=生产”的三方机制定位并修复。
