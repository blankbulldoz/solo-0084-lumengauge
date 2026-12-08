"""可手工算出边界的命名用例与三条特别证明的数据/论证表。

每个 :class:`NamedCase` 同时携带：
- ``portfolio`` / 观察参数：最小受控输入；
- ``expect``：手工边界论证得到的投影期望值（点路径 -> 字面值）；
- ``argument``：中文边界推导，写入报告与偏差束。

运行器做三方比对：手工期望 == 独立预言机 == 生产实现。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import generator as g


@dataclass(frozen=True)
class NamedCase:
    cid: str
    title: str
    argument: str
    portfolio: Dict
    expect: Dict[str, object]
    channel: str = "C1"
    as_of: int = 100
    max_skew: int = 10
    tags: tuple = ()


# ---------------------------------------------------------------------------
# 单调边界族 F：T=[-20,-10], R=[-40,-20], 储备 r=2，单段精确损耗 l。
# P(l)=[-20-l, -10-l]；m_low=20-l；m_high=l-10。
# 包含窗口 <=> 10<=l<=20；r=2 下 ready <=> 12<=l<=18。
# 下表每个状态都可由整数不等式逐行手算。
# ---------------------------------------------------------------------------

FAMILY_REVISION = "FAM-R1"

# (l, prediction, low_margin, high_margin, hand_state)
FAMILY_ROWS = [
    (5,  [-25, -15],  15,  -5, "partial"),   # P 与 R 在 [-25,-20] 相交，高侧越界 5
    (9,  [-29, -19],  11,  -1, "partial"),    # 高侧越界 1 个单位，仍相交
    (10, [-30, -20],  10,   0, "thin"),      # 预测上界恰好贴窗口上沿（闭区间包含）
    (11, [-31, -21],   9,   1, "thin"),      # 高侧余量 1，比储备 2 少恰好 1
    (12, [-32, -22],   8,   2, "ready"),     # 高侧余量恰好等于储备 2
    (18, [-38, -28],   2,   8, "ready"),     # 低侧余量恰好等于储备 2
    (19, [-39, -29],   1,   9, "thin"),      # 低侧余量 1，储备不足 1
    (20, [-40, -30],   0,  10, "thin"),      # 预测下界恰好贴窗口下沿
    (21, [-41, -31],  -1,  11, "partial"),    # 低侧越界 1 个单位
    (31, [-51, -41], -11,  21, "outside"),   # P 整体低于窗口下沿（灵敏度侧不交）
]

# P1B 高功率侧完整劣化阶梯：T=[-15,-5]（发送上沿更高），R=[-40,-20]，r=2。
# P(l)=[-15-l,-5-l]；m_low=25-l；m_high=l-15。
# 减小损耗使 P 上移：l=17 ready（高侧储备恰等 2）->16 thin（差 1）
# ->15 thin（上沿贴窗）->14 partial（高侧越 1）->5 partial（在 -20 相触）
# ->4 outside（P.lo=-19 > R.hi=-20，完全不交）。
P1B_ROWS = [
    (17, [-32, -22], 8, 2, "ready"),
    (16, [-31, -21], 9, 1, "thin"),
    (15, [-30, -20], 10, 0, "thin"),
    (14, [-29, -19], 11, -1, "partial"),
    (5,  [-20, -10], 20, -10, "partial"),
    (4,  [-19, -9],  21, -11, "outside"),
]


def _qual_expectation(state: str, with_readings: bool) -> str:
    """按验收优先级从预算状态推导整条光路结论（无配对读数时）。"""
    if state in ("wavelength", "outside", "partial"):
        return "reject"
    if with_readings and state == "ready":
        return "accept"
    return "review"


def family_case(loss: int, row: tuple, *, with_readings: bool = False,
                power: int = -22, error: int = 2, cid: Optional[str] = None,
                as_of: int = 100, max_skew: int = 10,
                tx=(-20, -10), rx=(-40, -20), reserve: int = 2,
                prefix: str = "FAMILY") -> NamedCase:
    """把边界族一行变成完整命名用例（可选同组读数）。"""
    l, pred, low, high, state = row
    readings = g.symmetric_pair(power=power, error=error) if with_readings else []
    port = g.symmetric_family_portfolio(loss=loss, reserve=reserve, tx=tx, rx=rx,
                                        readings=readings)
    expect = {
        "pair.state": "paired" if with_readings else "unpaired",
        "budget.ab.state": state,
        "budget.ab.prediction": list(pred),
        "budget.ab.low_margin": low,
        "budget.ab.high_margin": high,
        "budget.ba.state": state,
        "budget.ba.prediction": list(pred),
        "budget.ba.low_margin": low,
        "budget.ba.high_margin": high,
        "qualification.state": _qual_expectation(state, with_readings),
    }
    if with_readings:
        expect.update({
            "pair.session": "g", "pair.skew": 1, "pair.a": "rA", "pair.b": "rB",
            "evidence.ab.state": "consistent",
            "evidence.ba.state": "consistent",
            "evidence.state": "consistent" if state == "ready" else "incomplete",
        })
    return NamedCase(
        cid=cid or f"{prefix}-L{l}",
        title=f"边界族：损耗 l={l}（{state}）",
        argument=(f"l={l}：P={pred}，m_low={low}，m_high={high}，r={reserve}；"
                 f"按闭区间边界规则手工判定为 {state}；整条光路优先级 "
                 f"{_qual_expectation(state, with_readings)}。"),
        portfolio=port, expect=expect, as_of=as_of, max_skew=max_skew,
        tags=("family", "boundary"),
    )


# P2 证明表：固定读数中心 q=-22，扫误差 e 与预算档位 l∈{12 ready,11 thin}。
# 每行手算证据状态与整条光路结论（双方向对称）。
P2_ROWS = [
    # l, e, observed, evidence_state, qualification_state
    (12, 3, [-25, -19], "uncertain",    "review"),  # 误差区间上沿 -19 越过 R.hi=-20
    (12, 2, [-24, -20], "consistent",   "accept"),  # 上沿恰好贴 -20；与 P[-32,-22] 交 [-24,-22]
    (12, 0, [-22, -22], "consistent",   "accept"),  # 单点 -22 与 P 端点 -22 闭交集
    (11, 3, [-25, -19], "uncertain",    "review"),  # 预算 thin + 证据跨窗
    (11, 2, [-24, -20], "consistent",   "review"),  # 证据一致但预算储备不足 -> 仍待复核
    (11, 0, [-22, -22], "consistent",   "review"),  # 读数再准也不能把 thin 预算变成通过
]


def p2_case(l: int, e: int, observed: List[int], ev_state: str, qual: str) -> NamedCase:
    port = g.symmetric_family_portfolio(
        loss=l, readings=g.symmetric_pair(power=-22, error=e))
    return NamedCase(
        cid=f"P2-L{l}-E{e}",
        title=f"证明 P2：l={l}（{'ready' if l == 12 else 'thin'}）误差 e={e}",
        argument=(f"q=-22,e={e} -> O={observed}；R=[-40,-20]；"
                  f"l={l} 时 P={[-20-l, -10-l]}。证据 {ev_state}；"
                  f"整条光路按优先级为 {qual}（误差不进入预算计算）。"),
        portfolio=port,
        expect={
            "pair.state": "paired", "pair.session": "g", "pair.skew": 1,
            "budget.ab.state": "ready" if l == 12 else "thin",
            "budget.ba.state": "ready" if l == 12 else "thin",
            "evidence.ab.state": ev_state,
            "evidence.ab.observed": observed,
            "evidence.ba.state": ev_state,
            "evidence.ba.observed": observed,
            "evidence.state": "consistent" if ev_state == "consistent" else "incomplete",
            "qualification.state": qual,
        },
        tags=("proof-p2", "error-window"),
    )


# ---------------------------------------------------------------------------
# 双波长交叉 + 缺谱 + 配对组合（独立手算，数值与内置样例同构但更小）
# ---------------------------------------------------------------------------

def dual_accept_portfolio(*, with_wrong_reading: bool = False,
                          west_ceiling_reading: bool = False) -> Dict:
    """DUAL-01：甲发 1310 收 1490，乙发 1490 收 1310；两段损耗谱齐全。

    ab(1310) 累计损耗 [8+28,12+36]=[36,48] -> P_ab=[-78,-46]，
      对 R_乙=[-180,-20]：m_low=102, m_high=26, r=15 -> ready。
    ba(1490) 逆序 [S2.ba 23,33 + S1.ba 7,11]=[30,44] -> P_ba=[-79,-45]，
      对 R_甲=[-180,-20]：m_low=101, m_high=25, r=15 -> ready。
    读数 -60±3 -> O=[-63,-57]，两方向均与预测闭相交且在窗内 -> consistent。
    """
    r_b_power, r_b_error, r_b_nm = -60, 3, 1310
    if west_ceiling_reading:
        r_b_power, r_b_error, r_b_nm = -10, 0, 1310   # O=[-10,-10] 完全在窗口上沿之外
    if with_wrong_reading:
        r_b_nm = 1550                                  # 乙端读数波长与 ab 预算波长不符
    return g.portfolio(
        revision="DUAL-R1",
        optics=[
            g.optic("OA", tx_nm=1310, rx_nm=1490, tx=[-30, -10], rx=[-180, -20], reserve=15),
            g.optic("OB", tx_nm=1490, rx_nm=1310, tx=[-35, -15], rx=[-180, -20], reserve=15),
        ],
        segments=[
            g.segment("S1", [g.profile(1310, [8, 12], [8, 12]),
                              g.profile(1490, [7, 11], [7, 11])]),
            g.segment("S2", [g.profile(1310, [28, 36], [27, 37]),
                              g.profile(1490, [24, 32], [23, 33])]),
        ],
        channels=[g.channel("C1", "OA", "OB", ["S1", "S2"])],
        readings=[
            g.reading("rdA", "C1", "a", session="rack-main", revision="DUAL-R1",
                      nm=1490, tick=100, power=-60, error=3),
            g.reading("rdB", "C1", "b", session="rack-main", revision="DUAL-R1",
                      nm=r_b_nm, tick=103, power=r_b_power, error=r_b_error),
        ],
    )


def dual_missing_portfolio() -> Dict:
    """DUAL-02：S2 缺 1490 谱 -> ba 未知；ab 仍 ready。"""
    base = dual_accept_portfolio()
    base["segments"][1]["profiles"] = [p for p in base["segments"][1]["profiles"]
                                       if p["nm"] == 1310]
    return base


def prec_corner_portfolio(*, partial: bool = False) -> Dict:
    """PREC-001 最小反例：一方向硬越界、另一方向缺谱，且证据非冲突。

    ab(1310)：两段 1310 损耗均为 [0,0]。
      outside 变体：OA.tx=[-15,-5] -> P_ab=[-15,-5]，与 R_乙=[-100,-20]
        完全不交（P.lo=-15 > R.hi=-20）-> outside。
      partial 变体：OA.tx=[-20,-10] -> P_ab=[-20,-10]，P.lo 恰等于 R.hi=-20
        （端点相触仍相交），但 P.hi=-10 越上沿 -> partial。
    ba(1490)：逆序先遇 S2（无 1490 谱）-> unknown。
    配对存在但乙端读数波长错为 1550 -> ab 证据 wrong_wave；甲端读数对
    unknown 预算 -> unresolved；聚合 incomplete（不是 conflict）。
    合同优先级：任何方向 outside/partial -> reject。
    """
    tx_a = [-20, -10] if partial else [-15, -5]
    return g.portfolio(
        revision="PREC-R1",
        optics=[
            g.optic("OA", tx_nm=1310, rx_nm=1490, tx=tx_a, rx=[-100, -20], reserve=5),
            g.optic("OB", tx_nm=1490, rx_nm=1310, tx=[-20, -10], rx=[-100, -20], reserve=5),
        ],
        segments=[
            g.segment("S1", [g.profile(1310, [0, 0], [0, 0]),
                              g.profile(1490, [10, 10], [10, 10])]),
            g.segment("S2", [g.profile(1310, [0, 0], [0, 0])]),
        ],
        channels=[g.channel("C1", "OA", "OB", ["S1", "S2"])],
        readings=[
            g.reading("rA", "C1", "a", session="g", revision="PREC-R1",
                      nm=1490, tick=10, power=-50, error=0),
            g.reading("rB", "C1", "b", session="g", revision="PREC-R1",
                      nm=1550, tick=11, power=-50, error=0),
        ],
    )


def wavelength_mismatch_portfolio() -> Dict:
    """DUAL-05：把乙模块接收波长改为 1550，与 ab 发送 1310 不配。"""
    port = dual_accept_portfolio()
    port["optics"][1]["rx_nm"] = 1550
    return port


# ---------------------------------------------------------------------------
# 静态命名用例目录
# ---------------------------------------------------------------------------

def build_named_cases() -> List[NamedCase]:
    cases: List[NamedCase] = []

    # --- F 族十行（P1 的完整边界阶梯） ---
    for row in FAMILY_ROWS:
        cases.append(family_case(row[0], row))

    # --- P1B 高功率侧减损劣化阶梯（含真正的 high-side outside） ---
    for row in P1B_ROWS:
        cases.append(family_case(row[0], row, tx=(-15, -5), rx=(-40, -20),
                                 reserve=2, prefix="P1B",
                                 cid=f"P1B-L{row[0]}"))

    # --- P2 六行证明表 ---
    for l, e, observed, ev, qual in P2_ROWS:
        cases.append(p2_case(l, e, observed, ev, qual))

    # --- 闭区间等号 / 储备精确边界的独立小例 ---
    cases.append(NamedCase(
        "BND-01-LOW-TOUCH-RESERVE-ZERO",
        "预测下界贴窗口下沿且储备为 0：等号达标 ready",
        "T=[-6,-4], L=[2,2] -> P=[-8,-6]；R=[-8,-2]：P.lo=R.lo=-8（闭区间包含）；"
        "m_low=0,m_high=4；r=0 时 min=0 不小于 0 -> ready。无读数 -> 光路待复核。",
        g.symmetric_family_portfolio(loss=2, reserve=0, tx=(-6, -4), rx=(-8, -2)),
        {"pair.state": "unpaired",
         "budget.ab.state": "ready", "budget.ab.prediction": [-8, -6],
         "budget.ab.low_margin": 0, "budget.ab.high_margin": 4,
         "budget.ba.state": "ready", "budget.ba.prediction": [-8, -6],
         "qualification.state": "review"},
        tags=("boundary", "reserve"),
    ))
    cases.append(NamedCase(
        "BND-06-RESERVE-EXACT-BOTH-SIDES",
        "双侧余量都恰好等于储备：ready",
        "l=15,r=5：P=[-35,-25]，R=[-40,-20]；m_low=5,m_high=5；min=5 >= r=5 -> ready。",
        g.symmetric_family_portfolio(loss=15, reserve=5),
        {"budget.ab.state": "ready", "budget.ab.prediction": [-35, -25],
         "budget.ab.low_margin": 5, "budget.ab.high_margin": 5,
         "qualification.state": "review"},
        tags=("boundary", "reserve"),
    ))
    cases.append(NamedCase(
        "BND-07-RESERVE-SHORT-ONE",
        "双侧余量 5 而储备 6：差恰好 1 -> thin",
        "同 BND-06 但 r=6：min(m)=5 < 6 -> thin（储备不足，不是预算越界）。",
        g.symmetric_family_portfolio(loss=15, reserve=6),
        {"budget.ab.state": "thin", "budget.ab.prediction": [-35, -25],
         "budget.ab.low_margin": 5, "budget.ab.high_margin": 5,
         "qualification.state": "review"},
        tags=("boundary", "reserve"),
    ))

    # --- 证据边界：窗沿偏差 / 点交集 / 窗外 1 单位 / 误差反包窗口 ---
    cases.append(NamedCase(
        "BND-02-READING-AT-CEILING-DEVIATION",
        "读数恰在窗口上沿但与预测不相交 -> deviation 冲突",
        "l=12 -> P=[-32,-22], R=[-40,-20]；q=-20,e=0 -> O=[-20,-20] ⊆ R（贴上沿）；"
        "P 上界 -22 与 O=-20 之间有 2 单位间隙，交集为空 -> deviation -> 证据冲突 -> reject。",
        g.symmetric_family_portfolio(
            loss=12, readings=g.symmetric_pair(power=-20, error=0)),
        {"pair.state": "paired", "evidence.ab.state": "deviation",
         "evidence.ab.observed": [-20, -20], "evidence.ab.intersection": None,
         "evidence.ba.state": "deviation", "evidence.ba.intersection": None,
         "evidence.state": "conflict", "qualification.state": "reject"},
        tags=("evidence", "intersection"),
    ))
    cases.append(NamedCase(
        "BND-03-POINT-INTERSECTION-CONSISTENT",
        "读数单点恰好落在预测上界：闭点交集 -> consistent",
        "q=-22,e=0 -> O=[-22,-22]；P=[-32,-22]，交集为单点 [-22,-22]（left<=right）"
        " -> consistent；双向 ready -> accept。",
        g.symmetric_family_portfolio(
            loss=12, readings=g.symmetric_pair(power=-22, error=0)),
        {"pair.state": "paired", "evidence.ab.state": "consistent",
         "evidence.ab.observed": [-22, -22], "evidence.ab.intersection": [-22, -22],
         "evidence.state": "consistent", "qualification.state": "accept"},
        tags=("evidence", "intersection"),
    ))
    cases.append(NamedCase(
        "BND-04-READING-ONE-UNIT-ABOVE-CEILING",
        "精确读数比窗口上沿高 1：完全不交 -> outside 冲突",
        "q=-19,e=0 -> O=[-19,-19]；R.hi=-20，-19>-20 且不相等 -> 不交 -> "
        "evidence outside -> conflict -> reject（预算本身 ready 也不能救）。",
        g.symmetric_family_portfolio(
            loss=12, readings=g.symmetric_pair(power=-19, error=0)),
        {"evidence.ab.state": "outside", "evidence.ab.observed": [-19, -19],
         "evidence.state": "conflict", "qualification.state": "reject"},
        tags=("evidence",),
    ))
    cases.append(NamedCase(
        "BND-05-ERROR-INTERVAL-CONTAINS-WINDOW",
        "误差区间反包整个接收窗口：跨窗 -> uncertain 待核实",
        "q=-30,e=15 -> O=[-45,-15]；R=[-40,-20] 是 O 的真子集，"
        "containment(R,O)=overlap -> uncertain；聚合 incomplete -> review。",
        g.symmetric_family_portfolio(
            loss=12, readings=g.symmetric_pair(power=-30, error=15)),
        {"evidence.ab.state": "uncertain", "evidence.ab.observed": [-45, -15],
         "evidence.ba.state": "uncertain", "evidence.state": "incomplete",
         "qualification.state": "review"},
        tags=("evidence", "error-window"),
    ))

    # --- 配对规则边界 ---
    cases.append(NamedCase(
        "PAIR-01-LATEST-MIN-TICK-WINS",
        "两组都合格：较早端点刻度更晚的组胜出",
        "g1 刻度 (100,103)，g2 刻度 (110,112)；排序首键 -min：g2=-110 < g1=-100 "
        "-> 选 g2/p2a/p2b（skew=2）。读数 e=2,q=-22 对 l=12 预算一致 -> accept。",
        g.symmetric_family_portfolio(loss=12, readings=[
            g.reading("p1a", "C1", "a", session="g1", revision=FAMILY_REVISION,
                      nm=1550, tick=100, power=-22, error=2),
            g.reading("p1b", "C1", "b", session="g1", revision=FAMILY_REVISION,
                      nm=1550, tick=103, power=-22, error=2),
            g.reading("p2a", "C1", "a", session="g2", revision=FAMILY_REVISION,
                      nm=1550, tick=110, power=-22, error=2),
            g.reading("p2b", "C1", "b", session="g2", revision=FAMILY_REVISION,
                      nm=1550, tick=112, power=-22, error=2),
        ]),
        {"pair.state": "paired", "pair.session": "g2", "pair.skew": 2,
         "pair.a": "p2a", "pair.b": "p2b", "qualification.state": "accept"},
        as_of=120, max_skew=10, tags=("pairing",),
    ))
    cases.append(NamedCase(
        "PAIR-02-SKEW-EQUALITY-ACCEPTED",
        "时差恰好等于允许值：闭区间允许 -> 配对",
        "刻度 10/13，skew=3；max_skew=3，规则是 skew > max_skew 才排除，等号合格。",
        g.symmetric_family_portfolio(
            loss=12, readings=g.symmetric_pair(tick_a=10, tick_b=13, power=-22, error=2)),
        {"pair.state": "paired", "pair.skew": 3},
        max_skew=3, tags=("pairing", "boundary"),
    ))
    cases.append(NamedCase(
        "PAIR-02B-SKEW-ONE-EXCEEDS",
        "时差比允许值大 1：不配对",
        "同一读数 skew=3，max_skew=2 -> 3>2 排除；无其他合格对 -> unpaired -> review。",
        g.symmetric_family_portfolio(
            loss=12, readings=g.symmetric_pair(tick_a=10, tick_b=13, power=-22, error=2)),
        {"pair.state": "unpaired", "evidence.state": "missing",
         "qualification.state": "review"},
        max_skew=2, tags=("pairing", "boundary"),
    ))
    cases.append(NamedCase(
        "PAIR-03-ASOF-CUTOFF-FILTERS-LATE-END",
        "较晚端点刻度超过观察截止：该读数被过滤，组内不成对",
        "b 端 tick=150 > as_of=120 被过滤；只剩 a 端 -> 无完整对 -> unpaired。",
        g.symmetric_family_portfolio(
            loss=12, readings=g.symmetric_pair(tick_a=100, tick_b=150)),
        {"pair.state": "unpaired", "qualification.state": "review"},
        as_of=120, tags=("pairing",),
    ))
    cases.append(NamedCase(
        "PAIR-04-SESSION-TIEBREAK",
        "刻度/时差完全相同：按组名字典序再按编号确定唯一配对",
        "s-A 与 s-B 各有 (10,11) 对，排序键前三项相同，第四项 session：'s-A'<'s-B' "
        "-> 选 s-A/taA/tbA。",
        g.symmetric_family_portfolio(loss=12, readings=[
            g.reading("taA", "C1", "a", session="s-A", revision=FAMILY_REVISION,
                      nm=1550, tick=10, power=-22, error=2),
            g.reading("tbA", "C1", "b", session="s-A", revision=FAMILY_REVISION,
                      nm=1550, tick=11, power=-22, error=2),
            g.reading("taB", "C1", "a", session="s-B", revision=FAMILY_REVISION,
                      nm=1550, tick=10, power=-22, error=2),
            g.reading("tbB", "C1", "b", session="s-B", revision=FAMILY_REVISION,
                      nm=1550, tick=11, power=-22, error=2),
        ]),
        {"pair.state": "paired", "pair.session": "s-A", "pair.a": "taA", "pair.b": "tbA"},
        tags=("pairing",),
    ))

    # --- 双波长 / 缺谱 / 优先级组合 ---
    cases.append(NamedCase(
        "DUAL-01-CROSSED-WAVELENGTH-ACCEPT",
        "两方向不同波长且损耗方向独立：双向 ready + 一致 -> accept",
        "见 dual_accept_portfolio 注释的逐项算术；ab P=[-78,-46]（1310），"
        "ba P=[-79,-45]（1490 逆序+ba 谱）；读数 -60±3 两向均一致。",
        dual_accept_portfolio(),
        {"pair.state": "paired", "pair.session": "rack-main", "pair.skew": 3,
         "pair.a": "rdA", "pair.b": "rdB",
         "budget.ab.nm": 1310, "budget.ab.state": "ready",
         "budget.ab.prediction": [-78, -46], "budget.ab.low_margin": 102,
         "budget.ab.high_margin": 26,
         "budget.ba.nm": 1490, "budget.ba.state": "ready",
         "budget.ba.prediction": [-79, -45], "budget.ba.low_margin": 101,
         "budget.ba.high_margin": 25,
         "trace.ab.total": [36, 48], "trace.ab.missing": [],
         "trace.ba.total": [30, 44], "trace.ba.missing": [],
         "evidence.ab.state": "consistent", "evidence.ab.observed": [-63, -57],
         "evidence.ab.intersection": [-63, -57],
         "evidence.ba.state": "consistent", "evidence.ba.observed": [-63, -57],
         "evidence.state": "consistent", "qualification.state": "accept"},
        as_of=120, max_skew=10, tags=("dual-wavelength", "accept"),
    ))
    cases.append(NamedCase(
        "DUAL-02-MISSING-SPECTRUM-REVIEW",
        "一个方向缺损耗谱：该方向 unknown，整条光路待复核",
        "S2 缺 1490 谱 -> ba 累计 None/missing=['S2']；ab 仍 ready；"
        "ba 证据 unresolved，聚合 incomplete；无硬拒绝状态但非双 ready -> review。",
        dual_missing_portfolio(),
        {"budget.ab.state": "ready", "budget.ab.prediction": [-78, -46],
         "budget.ba.state": "unknown", "budget.ba.prediction": None,
         "trace.ba.total": None, "trace.ba.missing": ["S2"],
         "evidence.ab.state": "consistent", "evidence.ba.state": "unresolved",
         "evidence.state": "incomplete", "qualification.state": "review"},
        as_of=120, tags=("missing-spectrum", "review"),
    ))
    cases.append(NamedCase(
        "DUAL-03-PREC-CORNER-OUTSIDE",
        "PREC-001：一方向 outside、另一方向 unknown 且证据非冲突 -> 合同要求 reject",
        "ab P=[-15,-5] 与 R=[-100,-20] 不交 -> outside；ba 缺谱 unknown；"
        "ab 读数波长错 -> wrong_wave，ba unresolved，证据聚合 incomplete。"
        "合同：任何方向预测完全超出窗口即不通过（与 unknown 共存时优先级仍为 reject）。",
        prec_corner_portfolio(partial=False),
        {"budget.ab.state": "outside", "budget.ab.prediction": [-15, -5],
         "budget.ab.low_margin": 85, "budget.ab.high_margin": -15,
         "budget.ba.state": "unknown", "trace.ba.missing": ["S2"],
         "pair.state": "paired", "pair.skew": 1,
         "evidence.ab.state": "wrong_wave", "evidence.ab.observed": [-50, -50],
         "evidence.ba.state": "unresolved",
         "evidence.state": "incomplete",
         "qualification.state": "reject"},
        tags=("precedence", "finding-prec-001", "reject"),
    ))
    cases.append(NamedCase(
        "DUAL-04-PREC-CORNER-PARTIAL",
        "PREC-001 变体：一方向 partial（端点相触越界）、另一方向 unknown -> reject",
        "ab P=[-20,-10] 与 R=[-100,-20] 在 -20 相触后高侧越界 -> partial；"
        "其余同 DUAL-03 -> 合同 reject。",
        prec_corner_portfolio(partial=True),
        {"budget.ab.state": "partial", "budget.ab.prediction": [-20, -10],
         "budget.ab.low_margin": 80, "budget.ab.high_margin": -10,
         "budget.ba.state": "unknown",
         "evidence.state": "incomplete", "qualification.state": "reject"},
        tags=("precedence", "finding-prec-001", "reject"),
    ))
    cases.append(NamedCase(
        "DUAL-05-WAVELENGTH-MISMATCH-REJECT",
        "发送/接收波长不配：wavelength 硬拒绝，不受另一方向 ready 影响",
        "OB.rx_nm=1550 与 ab 发送 1310 不符 -> ab wavelength；ba(1490) 仍 ready；"
        "验收优先级首条即 reject。",
        wavelength_mismatch_portfolio(),
        {"budget.ab.state": "wavelength", "budget.ab.prediction": None,
         "budget.ba.state": "ready", "budget.ba.prediction": [-79, -45],
         "qualification.state": "reject"},
        as_of=120, tags=("dual-wavelength", "wavelength", "reject"),
    ))
    cases.append(NamedCase(
        "QUAL-01-CONFLICT-OVERRIDES-READY-BUDGET",
        "双向预算都 ready，但一个方向实测完全出窗 -> 冲突 -> reject",
        "DUAL-01 中 rB 改为 -10±0 -> O=[-10,-10] 完全在 R_乙=[-180,-20] 之外 "
        "-> evidence outside/conflict；预算结论不抵消实测冲突。",
        dual_accept_portfolio(west_ceiling_reading=True),
        {"budget.ab.state": "ready", "budget.ba.state": "ready",
         "evidence.ab.state": "outside", "evidence.state": "conflict",
         "qualification.state": "reject"},
        as_of=120, tags=("qualification-priority", "conflict", "reject"),
    ))
    cases.append(NamedCase(
        "QUAL-03-READY-BUT-UNPAIRED-REVIEW",
        "预算双向 ready 但没有任何读数配对：证据缺失 -> 待复核",
        "l=12 族无读数 -> pair unpaired/evidence missing；不满足“双端观测一致” "
        "-> review（不是通过也不是不通过）。",
        g.symmetric_family_portfolio(loss=12),
        {"pair.state": "unpaired", "evidence.state": "missing",
         "budget.ab.state": "ready", "budget.ba.state": "ready",
         "qualification.state": "review"},
        tags=("qualification-priority", "review"),
    ))

    # --- 跨配置读数（P3 的静态部分；演练端到端在 proofs 段执行） ---
    cases.append(NamedCase(
        "CFG-01-OLD-REVISION-READINGS-EXCLUDED",
        "同组旧配置读数被 revision 过滤：不能成为有效证据",
        "清单 revision=FAM-R1，唯一一对读数 revision=FAM-OLD；配对过滤要求 "
        "row.revision == portfolio.revision -> 无配对 -> missing -> review，"
        "尽管读数数值本身完美。",
        g.symmetric_family_portfolio(
            loss=12,
            readings=g.symmetric_pair(revision="FAM-OLD", session="old-rack")),
        {"pair.state": "unpaired", "pair.sessions": [],
         "evidence.state": "missing", "qualification.state": "review"},
        tags=("cross-config", "proof-p3"),
    ))
    cases.append(NamedCase(
        "CFG-02-OLD-AND-CURRENT-COEXIST",
        "旧配置组被忽略，当前配置组正常配对并可通过",
        "old-rack(FAM-OLD, 10/11) 被过滤；new-rack(FAM-R1, 100/103, e=2) "
        "入选；l=12 预算 ready、证据一致 -> accept。",
        g.symmetric_family_portfolio(loss=12, readings=[
            *g.symmetric_pair(revision="FAM-OLD", session="old-rack",
                              tick_a=10, tick_b=11, id_a="oldA", id_b="oldB"),
            *g.symmetric_pair(revision="FAM-R1", session="new-rack",
                              tick_a=100, tick_b=103, power=-22, error=2,
                              id_a="curA", id_b="curB"),
        ]),
        {"pair.state": "paired", "pair.session": "new-rack",
         "pair.a": "curA", "pair.b": "curB", "pair.skew": 3,
         "qualification.state": "accept"},
        as_of=120, max_skew=10, tags=("cross-config", "proof-p3"),
    ))

    # --- 反向遍历与方向专属损耗界 ---
    cases.append(NamedCase(
        "SEG-01-REVERSE-ORDER-DIRECTION-LOSS",
        "ba 逆序经过器件并取 ba 损耗谱：累计界独立手算",
        "path=[S1,S2]，同波长 1310。ab：S1.ab[10,20]+S2.ab[1,2]=[11,22] -> "
        "P_ab=[-32,-11]。ba 逆序：S2.ba[3,4]+S1.ba[100,200]=[103,204] -> "
        "P_ba=[-214,-103]。窗口 [-300,0]、r=0 双向 ready。",
        g.portfolio(
            revision="DIR-R1",
            optics=[
                g.optic("OA", tx_nm=1310, rx_nm=1310, tx=[-10, 0], rx=[-300, 0], reserve=0),
                g.optic("OB", tx_nm=1310, rx_nm=1310, tx=[-10, 0], rx=[-300, 0], reserve=0),
            ],
            segments=[
                g.segment("S1", [g.profile(1310, [10, 20], [100, 200])]),
                g.segment("S2", [g.profile(1310, [1, 2], [3, 4])]),
            ],
            channels=[g.channel("C1", "OA", "OB", ["S1", "S2"])],
        ),
        {"budget.ab.state": "ready", "budget.ab.prediction": [-32, -11],
         "trace.ab.total": [11, 22],
         "budget.ba.state": "ready", "budget.ba.prediction": [-214, -103],
         "trace.ba.total": [103, 204],
         "qualification.state": "review"},
        tags=("direction", "reverse"),
    ))

    return cases


NAMED_CASES: List[NamedCase] = build_named_cases()
