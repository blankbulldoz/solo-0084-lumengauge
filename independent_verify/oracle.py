"""独立有限模型预言机（independent finite-model oracle）。

本模块只依赖 Python 标准库，**绝不导入 ``lumengauge``**。所有期望值都从
``PROJECT_SPEC.md`` / ``README.md`` 写明的合同规则重新推导，并且同时提供
两条互相独立的推导路径，运行器会对穷举网格交叉核对二者：

模型 A —— 端点不等式模型（可手工算出的边界论证）
------------------------------------------------
所有量都是十分之一 dBm/dB 的整数，区间为闭区间 ``[lo, hi]``。

* 区间减法（发送功率减去累计损耗）：
      P = T - L = [T.lo - L.hi, T.hi - L.lo]
* 双侧余量（相对接收窗口 R=[R.lo, R.hi]）：
      m_low  = P.lo - R.lo     # 低功率侧（灵敏度端）余量
      m_high = R.hi  - P.hi     # 高功率侧（过载端）余量
* 方向预算状态（闭区间，等号算相交/包含）：
      P 与 R 完全不相交                -> outside
      相交但 P 未被 R 完全包含          -> partial（至少一侧余量 < 0）
      P ⊆ R 但 min(m_low,m_high) < r   -> thin（储备不足，等号达标）
      P ⊆ R 且两侧余量都 >= r          -> ready
  波长不一致 -> wavelength；任一器件在该波长缺谱 -> unknown（预测为 None）。

模型 B —— 整数点集有限模型（另一种独立实现）
------------------------------------------
把每个闭区间看成它包含的整数点集合 ``{lo, lo+1, ..., hi}``。累计损耗与
预测功率通过对小整数点集做笛卡尔积枚举（Minkowski 和 / 差）取极值得到；
包含 = 点集子集；相交 = 点集交集非空。因为所有边界都是整数且判定只依赖
端点比较，模型 B 与模型 A 在本套件的全部网格上必须逐例一致。

实测证据规则同样用点集关系独立给出：读数闭区间 O=[p-e, p+e]；
波长不符 -> wrong_wave；预算无预测 -> unresolved；O 与 R 不交 -> outside；
O 跨出 R 但相交 -> uncertain；O ⊆ R 时与 P 相交 -> consistent，否则
deviation。双方向证据聚合与整条光路验收优先级按合同逐方向谓词实现。
"""

from itertools import product
from typing import Dict, List, Optional, Sequence, Tuple

Interval = Tuple[int, int]

# 验收硬拒绝的方向预算状态（合同：任何方向命中即不通过）。
HARD_REJECT_BUDGET_STATES = ("wavelength", "outside", "partial")
# 预算状态的完整次序，仅用于生成“最坏标签”这类诊断信息。
BUDGET_STATE_ORDER = ("wavelength", "unknown", "outside", "partial", "thin", "ready")


# ---------------------------------------------------------------------------
# 基础闭区间运算（独立实现）
# ---------------------------------------------------------------------------

def iv(lo: int, hi: int) -> Interval:
    """构造闭区间，校验整数与次序。"""
    if type(lo) is not int or type(hi) is not int:
        raise TypeError("区间边界必须是整数")
    if lo > hi:
        raise ValueError(f"区间下界 {lo} 大于上界 {hi}")
    return (lo, hi)


def points(interval: Interval) -> frozenset:
    """区间包含的全部整数点（有限模型的基本对象）。"""
    lo, hi = interval
    return frozenset(range(lo, hi + 1))


def add_iv(a: Interval, b: Interval) -> Interval:
    """闭区间加法界。"""
    return (a[0] + b[0], a[1] + b[1])


def sub_iv(a: Interval, b: Interval) -> Interval:
    """闭区间减法界 ``a - b``：下界取 a.lo-b.hi，上界取 a.hi-b.lo。"""
    return (a[0] - b[1], a[1] - b[0])


def intersect_iv(a: Interval, b: Interval) -> Optional[Interval]:
    """闭区间交集；端点相等时交集为单点区间 ``(x, x)``，仍算相交。"""
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    return (lo, hi) if lo <= hi else None


def containment(outer: Interval, inner: Interval) -> str:
    """``inner`` 相对 ``outer`` 的关系：inside / overlap / outside。

    闭区间语义：边界相等视为包含/相交（例如 ``inner.hi == outer.hi`` 时
    仍为 inside；两端恰好相触时为 overlap 而非 outside）。
    """
    if inner[0] >= outer[0] and inner[1] <= outer[1]:
        return "inside"
    return "overlap" if intersect_iv(outer, inner) is not None else "outside"


# ---------------------------------------------------------------------------
# 模型 B：整数点集 / 笛卡尔积枚举推导
# ---------------------------------------------------------------------------

def enumerated_sum(intervals: Sequence[Interval]) -> Interval:
    """对若干损耗区间的整数点做笛卡尔积求和，取 min/max。

    这是累计损耗界的有限枚举推导，不使用区间加法公式。
    """
    point_sets = [points(item) for item in intervals]
    lo = hi = None
    for combo in product(*point_sets):
        total = sum(combo)
        lo = total if lo is None else min(lo, total)
        hi = total if hi is None else max(hi, total)
    return (lo, hi)


def enumerated_prediction(tx: Interval, loss_intervals: Sequence[Interval]) -> Interval:
    """枚举 ``t - (l1 + ... + lk)`` 的全部整数取值并取极值。"""
    loss_point_sets = [points(item) for item in loss_intervals]
    lo = hi = None
    for t in points(tx):
        for losses in product(*loss_point_sets):
            power = t - sum(losses)
            lo = power if lo is None else min(lo, power)
            hi = power if hi is None else max(hi, power)
    return (lo, hi)


# ---------------------------------------------------------------------------
# 方向预算分类（模型 A 端点式 / 模型 B 点集式）
# ---------------------------------------------------------------------------

def margins(prediction: Interval, receiver: Interval) -> Tuple[int, int]:
    """返回 ``(low_margin, high_margin)``。"""
    return prediction[0] - receiver[0], receiver[1] - prediction[1]


def classify_endpoint(prediction: Interval, receiver: Interval, reserve: int) -> Dict:
    """模型 A：按合同决策树用端点不等式分类。"""
    relation = containment(receiver, prediction)
    low_margin, high_margin = margins(prediction, receiver)
    if relation == "outside":
        state = "outside"
    elif low_margin < 0 or high_margin < 0:
        # 相交但越出至少一条窗口边界（含预测反包窗口、端点相触越界）。
        state = "partial"
    elif min(low_margin, high_margin) < reserve:
        # 完全在窗内，但至少一侧余量未达储备；等号 ``== reserve`` 算达标。
        state = "thin"
    else:
        state = "ready"
    return {
        "state": state,
        "relation": relation,
        "low_margin": low_margin,
        "high_margin": high_margin,
        "reserve": reserve,
        "prediction": list(prediction),
    }


def classify_pointset(prediction: Interval, receiver: Interval, reserve: int) -> Dict:
    """模型 B：用整数点集的不交/子集关系分类，余量由端点极值给出。"""
    pred_points, rx_points = points(prediction), points(receiver)
    low_margin, high_margin = margins(prediction, receiver)
    if pred_points.isdisjoint(rx_points):
        state = "outside"
        relation = "outside"
    elif not pred_points.issubset(rx_points):
        state = "partial"
        relation = "overlap" if not pred_points.isdisjoint(rx_points) else "outside"
    else:
        relation = "inside"
        if min(low_margin, high_margin) < reserve:
            state = "thin"
        else:
            state = "ready"
    return {
        "state": state,
        "relation": relation,
        "low_margin": low_margin,
        "high_margin": high_margin,
        "reserve": reserve,
        "prediction": list(prediction),
    }


def direction_budget(*, tx_nm: int, rx_nm: int, tx: Interval, rx: Interval,
                    reserve: int, loss_intervals: Optional[Sequence[Interval]]) -> Dict:
    """单方向预算的独立完整推导。

    ``loss_intervals=None`` 表示路径上至少一个器件在该波长缺谱（未知证据）；
    波长不配优先于缺谱，与生产 ``budget.calculate`` 的状态优先级一致。
    """
    if tx_nm != rx_nm:
        return {"state": "wavelength", "nm": tx_nm, "prediction": None,
                "low_margin": None, "high_margin": None, "reserve": reserve,
                "loss_total": None, "missing": True}
    if loss_intervals is None:
        return {"state": "unknown", "nm": tx_nm, "prediction": None,
                "low_margin": None, "high_margin": None, "reserve": reserve,
                "loss_total": None, "missing": True}
    total = (0, 0)
    for loss in loss_intervals:
        total = add_iv(total, loss)
    prediction = sub_iv(tx, total)
    result = classify_endpoint(prediction, rx, reserve)
    result["nm"] = tx_nm
    result["loss_total"] = list(total)
    result["missing"] = False
    return result


# ---------------------------------------------------------------------------
# 实测证据（读数误差区间 vs 接收窗口 / 预测交集）
# ---------------------------------------------------------------------------

def observed_interval(power: int, error: int) -> Interval:
    """读数闭区间 ``[power-error, power+error]``。"""
    return (power - error, power + error)


def evidence_direction(*, budget_nm: int, prediction: Optional[Interval],
                      rx: Interval, reading_nm: int, power: int, error: int) -> Dict:
    """单方向读数证据状态的独立判定（合同规则）。"""
    observed = observed_interval(power, error)
    if reading_nm != budget_nm:
        return {"state": "wrong_wave", "observed": list(observed), "intersection": None}
    if prediction is None:
        return {"state": "unresolved", "observed": list(observed), "intersection": None}
    relation = containment(rx, observed)
    if relation == "outside":
        # 误差区间与接收窗口完全不交（闭区间：端点相触仍相交，走 uncertain）。
        return {"state": "outside", "observed": list(observed), "intersection": None}
    if relation == "overlap":
        # 跨窗：部分相交，或误差区间反包整个窗口。
        return {"state": "uncertain", "observed": list(observed), "intersection": None}
    shared = intersect_iv(prediction, observed)
    return {
        "state": "consistent" if shared is not None else "deviation",
        "observed": list(observed),
        "intersection": list(shared) if shared is not None else None,
    }


def aggregate_evidence(direction_states: Dict[str, str]) -> str:
    """双方向证据聚合：双一致才 consistent；任一冲突即 conflict；否则 incomplete。"""
    states = set(direction_states.values())
    if states == {"consistent"}:
        return "consistent"
    if "outside" in states or "deviation" in states:
        return "conflict"
    return "incomplete"


# ---------------------------------------------------------------------------
# 同组配对（独立实现同一确定性规则，用于差分核对生产 pairing）
# ---------------------------------------------------------------------------

def pair_select(readings: Sequence[Dict], channel_id: str, as_of: int,
                max_skew: int, revision: str) -> Dict:
    """按合同独立实现配对选择。

    过滤：同光路、``tick <= as_of``、``revision == 清单配置标识``。
    排序键：``(-min(tick), -max(tick), skew, session, a_id, b_id)`` 取最小，
    即“较早端点刻度尽量晚 → 较晚端点刻度 → 时差 → 组 → 读数编号”。
    """
    groups: Dict[str, Dict[str, List[Dict]]] = {}
    for row in readings:
        if row["channel"] != channel_id:
            continue
        if row["tick"] > as_of:
            continue
        if row["revision"] != revision:
            continue
        groups.setdefault(row["session"], {"a": [], "b": []})[row["endpoint"]].append(row)

    best = None
    for session, ends in groups.items():
        for a in ends["a"]:
            for b in ends["b"]:
                skew = abs(a["tick"] - b["tick"])
                if skew > max_skew:
                    continue
                rank = (-min(a["tick"], b["tick"]),
                        -max(a["tick"], b["tick"]),
                        skew, session, a["id"], b["id"])
                candidate = (rank, session, a, b, skew)
                if best is None or rank < best[0]:
                    best = candidate
    if best is None:
        return {"state": "unpaired", "sessions": sorted(groups)}
    _, session, a, b, skew = best
    return {"state": "paired", "session": session, "skew": skew,
            "a_id": a["id"], "b_id": b["id"], "a_tick": a["tick"], "b_tick": b["tick"]}


# ---------------------------------------------------------------------------
# 整条光路验收优先级（合同逐方向谓词，独立于生产 worst_budget 折叠）
# ---------------------------------------------------------------------------

def qualify_spec(budget_states: Dict[str, str], evidence_state: str) -> str:
    """按 README 合同实现通过 / 待复核 / 不通过优先级。

    1. 任何方向 wavelength/outside/partial，或实测证据聚合为 conflict
       （任一方向 outside/deviation）-> reject；
    2. 否则双向预算皆 ready 且双端证据一致 -> accept；
    3. 其余（unknown/thin、缺配对、incomplete/missing 等）-> review。
    注意拒绝判断是“逐方向存在性”谓词，不能把双向状态折叠成单个最坏标签
    后再判断——否则一个方向 unknown 会掩盖另一方向的硬拒绝状态。
    """
    if (any(state in HARD_REJECT_BUDGET_STATES for state in budget_states.values())
            or evidence_state == "conflict"):
        return "reject"
    if any(state != "ready" for state in budget_states.values()) or evidence_state != "consistent":
        return "review"
    return "accept"


def worst_label(budget_states: Dict[str, str]) -> str:
    """按生产 ``directions.worst_budget`` 的同一折叠次序给出诊断标签。"""
    states = list(budget_states.values())
    for state in BUDGET_STATE_ORDER:
        if state in states:
            return state
    return "ready"


# ---------------------------------------------------------------------------
# 整条光路的独立有限模型验算（消费原始清单 dict，不经过 lumengauge）
# ---------------------------------------------------------------------------

def inspect_oracle(portfolio: Dict, channel_id: str, as_of: int, max_skew: int) -> Dict:
    """对一条光路执行完整独立验算，输出与生产 inspect 同构的语义投影。"""
    optics = {row["id"]: row for row in portfolio["optics"]}
    segments = {row["id"]: row for row in portfolio["segments"]}
    channel = next(row for row in portfolio["channels"] if row["id"] == channel_id)

    budgets: Dict[str, Dict] = {}
    traces: Dict[str, Dict] = {}
    rx_windows: Dict[str, Interval] = {}

    for direction in ("ab", "ba"):
        src_end, dst_end = ("a", "b") if direction == "ab" else ("b", "a")
        tx_module = optics[channel[src_end]]
        rx_module = optics[channel[dst_end]]
        nm = tx_module["tx_nm"]
        order = channel["path"] if direction == "ab" else list(reversed(channel["path"]))

        loss_intervals: List[Interval] = []
        missing: List[str] = []
        for segment_id in order:
            segment = segments[segment_id]
            profile = next((p for p in segment["profiles"] if p["nm"] == nm), None)
            if profile is None:
                missing.append(segment_id)
            else:
                loss_intervals.append(tuple(profile[direction]))  # type: ignore[arg-type]

        tx_interval = tuple(tx_module["tx"])
        rx_interval = tuple(rx_module["rx"])
        rx_windows[direction] = rx_interval  # type: ignore[assignment]
        # 损耗账独立归集：即使波长不配导致预算状态为 wavelength，
        # 生产 loss_trace 仍给出已算得的累计界（仅预算预测不生成）。
        if missing:
            trace_total = None
        else:
            trace_total = (0, 0)
            for loss_interval in loss_intervals:
                trace_total = add_iv(trace_total, loss_interval)
            trace_total = list(trace_total)
        budget = direction_budget(
            tx_nm=nm, rx_nm=rx_module["rx_nm"], tx=tx_interval,  # type: ignore[arg-type]
            rx=rx_interval, reserve=rx_module["reserve"],  # type: ignore[arg-type]
            loss_intervals=None if missing else loss_intervals,
        )
        budgets[direction] = budget
        traces[direction] = {"total": trace_total, "missing": missing}

    pair = pair_select(portfolio["readings"], channel_id, as_of, max_skew,
                       portfolio["revision"])

    if pair["state"] == "paired":
        # ab 方向使用乙端(b)读数；ba 方向使用甲端(a)读数。
        reading_b = next(r for r in portfolio["readings"] if r["id"] == pair["b_id"])
        reading_a = next(r for r in portfolio["readings"] if r["id"] == pair["a_id"])
        evidence_ab = evidence_direction(
            budget_nm=budgets["ab"]["nm"], prediction=_as_interval(budgets["ab"]["prediction"]),
            rx=rx_windows["ab"], reading_nm=reading_b["nm"],
            power=reading_b["power"], error=reading_b["error"])
        evidence_ba = evidence_direction(
            budget_nm=budgets["ba"]["nm"], prediction=_as_interval(budgets["ba"]["prediction"]),
            rx=rx_windows["ba"], reading_nm=reading_a["nm"],
            power=reading_a["power"], error=reading_a["error"])
        direction_evidence = {"ab": evidence_ab, "ba": evidence_ba}
        evidence_state = aggregate_evidence(
            {"ab": evidence_ab["state"], "ba": evidence_ba["state"]})
        evidence = {"state": evidence_state, "directions": direction_evidence}
    else:
        evidence = {"state": "missing", "directions": {}}

    budget_states = {d: budgets[d]["state"] for d in ("ab", "ba")}
    qualification = {
        "state": qualify_spec(budget_states, evidence["state"]),
        "budget_label": worst_label(budget_states),
        "evidence": evidence["state"],
    }
    return {"pair": pair, "budgets": budgets, "traces": traces,
            "evidence": evidence, "qualification": qualification}


def _as_interval(value) -> Optional[Interval]:
    return None if value is None else (value[0], value[1])
