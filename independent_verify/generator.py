"""小而可穷举的整数网格与受控光路构造器。

网格全部使用整数（十分之一 dBm/dB 单位），范围刻意小到可以逐例枚举，
但覆盖所有边界事件：闭区间等号、余量 0、储备等号、端点相触、误差跨窗、
预测点交集、配置标识过滤等。
"""

from typing import Dict, List, Sequence, Tuple

# 功率端点轴（十分之一 dBm）。9 个整数点 -> 45 个合法闭区间。
POWER_AXIS: Tuple[int, ...] = tuple(range(-4, 5))
# 损耗端点轴（十分之一 dB），非负。5 个点 -> 15 个合法闭区间。
LOSS_AXIS: Tuple[int, ...] = tuple(range(0, 5))
# 储备网格（十分之一 dB）。
RESERVE_GRID: Tuple[int, ...] = (0, 1, 2)
# 读数中心功率轴与误差网格。
READING_POWER_AXIS: Tuple[int, ...] = tuple(range(-5, 6))
ERROR_GRID: Tuple[int, ...] = (0, 1, 2, 3)
# 配对刻度 / 截止 / 时差网格。
TICK_AXIS: Tuple[int, ...] = tuple(range(0, 7))
AS_OF_GRID: Tuple[int, ...] = (3, 4, 5, 6, 7)
SKEW_GRID: Tuple[int, ...] = (0, 1, 2, 3)

WAVELENGTHS = (1310, 1490, 1550)


def all_intervals(axis: Sequence[int]) -> List[Tuple[int, int]]:
    """枚举轴上所有 ``lo <= hi`` 的闭区间。"""
    return [(axis[i], axis[j]) for i in range(len(axis)) for j in range(i, len(axis))]


POWER_INTERVALS = all_intervals(POWER_AXIS)   # 45
LOSS_INTERVALS = all_intervals(LOSS_AXIS)     # 15


# ---------------------------------------------------------------------------
# 清单片段构造小工具（产出的是原始清单 dict，交给生产 normalize 校验）
# ---------------------------------------------------------------------------

def optic(oid: str, *, tx_nm: int, rx_nm: int, tx: Sequence[int],
          rx: Sequence[int], reserve: int, label: str = "") -> Dict:
    return {"id": oid, "label": label or oid, "tx_nm": tx_nm, "rx_nm": rx_nm,
            "tx": list(tx), "rx": list(rx), "reserve": reserve}


def profile(nm: int, ab: Sequence[int], ba: Sequence[int]) -> Dict:
    return {"nm": nm, "ab": list(ab), "ba": list(ba)}


def segment(sid: str, profiles: Sequence[Dict], label: str = "") -> Dict:
    return {"id": sid, "label": label or sid, "profiles": list(profiles)}


def channel(cid: str, a: str, b: str, path: Sequence[str], label: str = "") -> Dict:
    return {"id": cid, "label": label or cid, "a": a, "b": b, "path": list(path)}


def reading(rid: str, cid: str, endpoint: str, *, session: str, revision: str,
            nm: int, tick: int, power: int, error: int) -> Dict:
    return {"id": rid, "channel": cid, "endpoint": endpoint, "session": session,
            "revision": revision, "nm": nm, "tick": tick,
            "power": power, "error": error}


def portfolio(*, revision: str = "VER-R1", optics: Sequence[Dict],
              segments: Sequence[Dict], channels: Sequence[Dict],
              readings: Sequence[Dict] = (), name: str = "独立验证受控清单") -> Dict:
    return {"name": name, "revision": revision,
            "optics": list(optics), "segments": list(segments),
            "channels": list(channels), "readings": list(readings)}


def symmetric_family_portfolio(*, loss: int, reserve: int = 2,
                               tx: Sequence[int] = (-20, -10),
                               rx: Sequence[int] = (-40, -20),
                               nm: int = 1550, revision: str = "FAM-R1",
                               readings: Sequence[Dict] = (),
                               segment_id: str = "SG", channel_id: str = "C1") -> Dict:
    """P1/P2 使用的单调边界族：双向同波长、同模块参数、单段精确损耗 ``loss``。

    手工边界论证（m 为损耗精确值 l）：
      P(l) = [tx.lo-l, tx.hi-l] = [-20-l, -10-l]
      m_low  = P.lo - rx.lo = 20 - l
      m_high = rx.hi - P.hi = l - 10
    包含窗口要求 10 <= l <= 20；储备 r=2 的 ready 区间为 12 <= l <= 18。
    """
    return portfolio(
        revision=revision,
        optics=[
            optic("OA", tx_nm=nm, rx_nm=nm, tx=tx, rx=rx, reserve=reserve),
            optic("OB", tx_nm=nm, rx_nm=nm, tx=tx, rx=rx, reserve=reserve),
        ],
        segments=[segment(segment_id, [profile(nm, [loss, loss], [loss, loss])])],
        channels=[channel(channel_id, "OA", "OB", [segment_id])],
        readings=readings,
    )


def symmetric_pair(*, cid: str = "C1", revision: str = "FAM-R1", session: str = "g",
                   nm: int = 1550, tick_a: int = 10, tick_b: int = 11,
                   power: int = -22, error: int = 0,
                   id_a: str = "rA", id_b: str = "rB") -> List[Dict]:
    """构造同组双端读数（甲端 a 用于 ba，乙端 b 用于 ab）。"""
    return [
        reading(id_a, cid, "a", session=session, revision=revision, nm=nm,
               tick=tick_a, power=power, error=error),
        reading(id_b, cid, "b", session=session, revision=revision, nm=nm,
               tick=tick_b, power=power, error=error),
    ]


# ---------------------------------------------------------------------------
# 集成扫掠：确定性种子生成的结构化受控世界（补充命名用例之外的广度）
# ---------------------------------------------------------------------------

def integration_worlds(count: int = 240, seed: int = 20261208) -> List[Dict]:
    """生成 ``count`` 个小受控光路世界。

    每个世界都是合法清单；旋钮从边界相关的小池子里确定性抽取，覆盖
    单波长对称 / 双波长交叉、缺谱、储备边界、配对与配置标识组合。
    返回 ``[{"id", "portfolio", "as_of", "max_skew", "argument"}]``。
    """
    import random

    rng = random.Random(seed)
    worlds: List[Dict] = []
    loss_choices = [0, 5, 9, 10, 11, 12, 13, 18, 19, 20, 21, 31]
    reserve_choices = [0, 1, 2, 3, 5, 15]
    tx_choices = [(-20, -10), (-15, -5), (-30, -10), (-35, -15), (-25, -10)]
    rx_choices = [(-40, -20), (-100, -20), (-180, -20), (-30, -30), (-160, -20)]
    power_choices = [-22, -20, -19, -60, -76, -80, -142, -168]
    error_choices = [0, 1, 2, 3, 4]

    for idx in range(count):
        wid = f"WORLD-{idx:03d}"
        dual = (idx % 3 != 0)  # 约 2/3 双波长交叉
        revision = "W-R1"
        as_of = rng.choice([10, 12, 50, 120, 200])
        max_skew = rng.choice([0, 1, 2, 3, 10, 30])

        if dual:
            oa = optic("OA", tx_nm=1310, rx_nm=1490,
                       tx=rng.choice(tx_choices), rx=rng.choice(rx_choices),
                       reserve=rng.choice(reserve_choices))
            ob = optic("OB", tx_nm=1490, rx_nm=1310,
                       tx=rng.choice(tx_choices), rx=rng.choice(rx_choices),
                       reserve=rng.choice(reserve_choices))
            seg_profiles = [
                profile(1310, rng.choice(LOSS_INTERVALS), rng.choice(LOSS_INTERVALS)),
                profile(1490, rng.choice(LOSS_INTERVALS), rng.choice(LOSS_INTERVALS)),
            ]
            if idx % 5 == 0:
                # 缺 1490 谱 -> ba 未知
                seg_profiles = [p for p in seg_profiles if p["nm"] != 1490]
            segs = [segment("S1", seg_profiles)]
            path = ["S1"]
            nm_ab, nm_ba = 1310, 1490
        else:
            nm = rng.choice(WAVELENGTHS)
            loss = rng.choice(loss_choices)
            oa = optic("OA", tx_nm=nm, rx_nm=nm,
                       tx=rng.choice(tx_choices), rx=rng.choice(rx_choices),
                       reserve=rng.choice(reserve_choices))
            ob = optic("OB", tx_nm=nm, rx_nm=nm,
                       tx=rng.choice(tx_choices), rx=rng.choice(rx_choices),
                       reserve=rng.choice(reserve_choices))
            segs = [segment("S1", [profile(nm, [loss, loss], [loss, loss])])]
            path = ["S1"]
            nm_ab = nm_ba = nm

        readings: List[Dict] = []
        mode = idx % 4
        if mode in (0, 1, 2):
            # 同组配对：可能再混入旧配置读数
            sess = f"g{idx % 2}"
            ta, tb = rng.choice(TICK_AXIS), rng.choice(TICK_AXIS)
            if mode == 2:
                # 跨配置（旧 revision）读数，必须被配对过滤
                readings.append(reading(f"{wid}-oldA", "C1", "a", session="old",
                                        revision="W-OLD", nm=nm_ba, tick=ta,
                                        power=rng.choice(power_choices),
                                        error=rng.choice(error_choices)))
                readings.append(reading(f"{wid}-oldB", "C1", "b", session="old",
                                        revision="W-OLD", nm=nm_ab, tick=tb,
                                        power=rng.choice(power_choices),
                                        error=rng.choice(error_choices)))
            cur_rev = revision
            readings.append(reading(f"{wid}-rA", "C1", "a", session=sess,
                                    revision=cur_rev, nm=nm_ba, tick=ta,
                                    power=rng.choice(power_choices),
                                    error=rng.choice(error_choices)))
            readings.append(reading(f"{wid}-rB", "C1", "b", session=sess,
                                    revision=cur_rev, nm=nm_ab, tick=tb,
                                    power=rng.choice(power_choices),
                                    error=rng.choice(error_choices)))
        # mode == 3：无读数 -> unpaired/missing

        data = portfolio(revision=revision, optics=[oa, ob], segments=segs,
                         channels=[channel("C1", "OA", "OB", path)],
                         readings=readings, name=wid)
        worlds.append({"id": wid, "portfolio": data, "as_of": as_of,
                       "max_skew": max_skew,
                       "argument": "确定性随机网格世界；期望由独立点集/端点模型给出"})
    return worlds
