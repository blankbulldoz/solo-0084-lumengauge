"""验证执行引擎：独立预言机 / 手工边界值 / 生产实现 三方比对与产物落盘。"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import catalog, generator as g, oracle

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT_DIR = REPO_ROOT / "var" / "independent-verify"
LEGACY_WORKFLOWS = ("intake", "budget", "direction", "pair", "reconcile",
                     "qualification", "segments", "trial", "compare",
                     "receipt", "verify")


# ---------------------------------------------------------------------------
# 投影与差异
# ---------------------------------------------------------------------------

def _budget_projection(row: Dict) -> Dict[str, Any]:
    """统一预算投影形状：wavelength/unknown 时生产结果不含余量/储备键。"""
    unresolved = row.get("state") in ("wavelength", "unknown")
    return {
        "state": row.get("state"),
        "nm": row.get("nm"),
        "prediction": row.get("prediction"),
        "low_margin": None if unresolved else row.get("low_margin"),
        "high_margin": None if unresolved else row.get("high_margin"),
        "reserve": None if unresolved else row.get("reserve"),
    }


def production_projection(result: Dict) -> Dict[str, Any]:
    """把生产 inspect 结果投影到与预言机相同的语义字段。"""
    pair = result["pair"]
    proj_pair = {
        "state": pair["state"],
        "session": pair.get("session"),
        "skew": pair.get("skew"),
        "a": pair["a"]["id"] if pair["state"] == "paired" else None,
        "b": pair["b"]["id"] if pair["state"] == "paired" else None,
        "sessions": pair.get("sessions"),
    }
    budgets, traces = {}, {}
    for direction in ("ab", "ba"):
        budgets[direction] = _budget_projection(result["budget"][direction])
        b = result["budget"][direction]
        traces[direction] = {"total": b["loss_trace"]["total"],
                            "missing": b["loss_trace"]["missing"]}
    evidence = result["evidence"]
    evidence_proj: Dict[str, Any] = {"state": evidence["state"]}
    for direction, row in evidence.get("directions", {}).items():
        evidence_proj[direction] = {k: row.get(k) for k in
                                    ("state", "observed", "intersection")}
    return {
        "pair": proj_pair,
        "budget": budgets,
        "trace": traces,
        "evidence": evidence_proj,
        "qualification": {"state": result["qualification"]["state"],
                          "budget": result["qualification"].get("budget"),
                          "evidence": result["qualification"].get("evidence")},
    }


def oracle_projection(exp: Dict) -> Dict[str, Any]:
    pair = exp["pair"]
    evidence_proj: Dict[str, Any] = {"state": exp["evidence"]["state"]}
    if exp["evidence"]["state"] != "missing":
        for direction in ("ab", "ba"):
            evidence_proj[direction] = {
                k: exp["evidence"]["directions"][direction].get(k)
                for k in ("state", "observed", "intersection")}
    return {
        "pair": {
            "state": pair["state"], "session": pair.get("session"),
            "skew": pair.get("skew"),
            "a": pair.get("a_id"), "b": pair.get("b_id"),
            "sessions": pair.get("sessions"),
        },
        "budget": {d: _budget_projection(exp["budgets"][d]) for d in ("ab", "ba")},
        "trace": {d: {"total": exp["traces"][d]["total"],
                      "missing": exp["traces"][d]["missing"]}
                  for d in ("ab", "ba")},
        "evidence": evidence_proj,
        "qualification": {"state": exp["qualification"]["state"],
                          "budget": exp["qualification"].get("budget_label"),
                          "evidence": exp["qualification"].get("evidence")},
    }


def diff_projections(expected: Any, actual: Any, path: str = "") -> List[str]:
    diffs: List[str] = []
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(set(expected) | set(actual)):
            child = f"{path}.{key}" if path else str(key)
            if key not in expected:
                diffs.append(f"{child}: 实际多出字段 {actual[key]!r}")
            elif key not in actual:
                diffs.append(f"{child}: 实际缺失（期望 {expected[key]!r}）")
            else:
                diffs.extend(diff_projections(expected[key], actual[key], child))
    elif isinstance(expected, list) and isinstance(actual, list):
        if expected != actual:
            diffs.append(f"{path}: 期望 {expected!r} 实际 {actual!r}")
    elif expected != actual:
        diffs.append(f"{path}: 期望 {expected!r} 实际 {actual!r}")
    return diffs


def get_dotted(proj: Dict, dotted: str) -> Any:
    cur: Any = proj
    for part in dotted.split("."):
        if isinstance(cur, dict):
            cur = cur[part]
        else:
            return "<missing>"
    return cur


# ---------------------------------------------------------------------------
# 单次完整输入评估（生产 + 独立预言机）
# ---------------------------------------------------------------------------

def evaluate_input(portfolio: Dict, channel: str, as_of: int, max_skew: int
                   ) -> Tuple[Dict, Dict, Dict, List[str]]:
    """返回 (生产投影, 预言机投影, 生产完整结果, 差异列表)。"""
    from lumengauge.context import Context
    from lumengauge.inspection import inspect
    from lumengauge.portfolio import normalize

    normalized = normalize(portfolio)
    prod_full = inspect(Context(normalized), channel, as_of, max_skew)
    prod_proj = production_projection(prod_full)
    exp_full = oracle.inspect_oracle(portfolio, channel, as_of, max_skew)
    exp_proj = oracle_projection(exp_full)
    return prod_proj, exp_proj, prod_full, diff_projections(exp_proj, prod_proj)


# ---------------------------------------------------------------------------
# 偏差束
# ---------------------------------------------------------------------------

def write_deviation_bundle(report_dir: Path, case_id: str, section: str,
                           portfolio: Dict, channel: str, as_of: int, max_skew: int,
                           expected: Dict, actual: Dict, diffs: List[str],
                           argument: str = "", extra: Optional[Dict] = None) -> Path:
    dev_dir = report_dir / "deviations"
    dev_dir.mkdir(parents=True, exist_ok=True)
    bundle = {
        "bundle_schema": "lumen-independent-deviation/1",
        "id": case_id,
        "section": section,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "replay": f"python3 -m independent_verify.replay {dev_dir / (case_id.replace('/', '_') + '.json')}",
        "boundary_argument": argument,
        "input": {"portfolio": portfolio, "channel": channel,
                  "as_of": as_of, "max_skew": max_skew},
        "expected_oracle": expected,
        "actual_production": actual,
        "diffs": diffs,
    }
    if extra:
        bundle.update(extra)
    path = dev_dir / f"{case_id.replace('/', '_')}.json"
    path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2, sort_keys=True),
                    encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# 区段记录器
# ---------------------------------------------------------------------------

class Recorder:
    def __init__(self, report_dir: Path):
        self.report_dir = report_dir
        self.sections: List[Dict] = []
        self.deviations: List[Dict] = []
        self.oracle_cross_checks = 0
        self.oracle_cross_failures: List[str] = []

    def section(self, sid: str, title: str, checks: int, passed: int,
                duration_ms: int, notes: str = "") -> None:
        self.sections.append({"id": sid, "title": title, "checks": checks,
                             "passed": passed, "failed": checks - passed,
                             "duration_ms": duration_ms, "notes": notes})

    def record_deviation(self, case_id: str, section: str, portfolio: Dict,
                         channel: str, as_of: int, max_skew: int,
                         expected: Dict, actual: Dict, diffs: List[str],
                         argument: str = "") -> Path:
        path = write_deviation_bundle(self.report_dir, case_id, section,
                                     portfolio, channel, as_of, max_skew,
                                     expected, actual, diffs, argument)
        self.deviations.append({"id": case_id, "section": section,
                                "bundle": str(path), "diffs": diffs[:8]})
        return path


# ---------------------------------------------------------------------------
# 区段 1：预算闭区间 / 双侧储备 / 预测边界 穷举差分
# ---------------------------------------------------------------------------

def run_budget_grid(rec: Recorder) -> None:
    from lumengauge.budget import calculate as prod_calculate
    from lumengauge.portfolio import normalize

    raw = g.symmetric_family_portfolio(loss=0)
    norm = normalize(raw)
    from lumengauge.context import Context
    ctx = Context(norm)
    channel = norm["channels"][0]
    oa, ob, seg = ctx.optics["OA"], ctx.optics["OB"], ctx.segments["SG"]
    profile = seg["profiles"][0]

    checks = passed = 0
    failures: List[str] = []
    started = time.perf_counter()
    for tx in g.POWER_INTERVALS:
        for loss in g.LOSS_INTERVALS:
            for rx in g.POWER_INTERVALS:
                for reserve in g.RESERVE_GRID:
                    oa["tx"] = list(tx)
                    ob["rx"] = list(rx)
                    ob["reserve"] = reserve
                    profile["ab"] = list(loss)
                    prod = prod_calculate(ctx, channel, "ab")
                    pred_ep = oracle.sub_iv(tx, loss)
                    exp = oracle.classify_endpoint(pred_ep, rx, reserve)
                    exp_ps = oracle.classify_pointset(pred_ep, rx, reserve)
                    rec.oracle_cross_checks += 1
                    if exp["state"] != exp_ps["state"] or exp["relation"] != exp_ps["relation"]:
                        rec.oracle_cross_failures.append(
                            f"oracle 双模型不一致 tx={tx} loss={loss} rx={rx} r={reserve}: "
                            f"endpoint={exp['state']} pointset={exp_ps['state']}")
                    checks += 1
                    ok = (prod["state"] == exp["state"]
                          and prod["prediction"] == list(pred_ep)
                          and prod["low_margin"] == exp["low_margin"]
                          and prod["high_margin"] == exp["high_margin"]
                          and prod["reserve"] == reserve)
                    if ok:
                        passed += 1
                    elif len(failures) < 5:
                        failures.append(
                            f"tx={tx} loss={loss} rx={rx} r={reserve}: "
                            f"prod={prod['state']}/{prod['prediction']}/"
                            f"m{prod['low_margin']},{prod['high_margin']} "
                            f"oracle={exp['state']}/{list(pred_ep)}/"
                            f"m{exp['low_margin']},{exp['high_margin']}")
                        portfolio = g.symmetric_family_portfolio(
                            loss=loss[0] if loss[0] == loss[1] else 0,
                            reserve=reserve, tx=tx, rx=rx)
                        # 区间损耗用网格原值重建（非退化损耗也可表达）
                        portfolio["segments"][0]["profiles"][0]["ab"] = list(loss)
                        portfolio["segments"][0]["profiles"][0]["ba"] = list(loss)
                        prod_proj, exp_proj, _, diffs = evaluate_input(
                            portfolio, "C1", 100, 10)
                        rec.record_deviation(
                            f"BUDGET-GRID-{checks}", "budget-grid", portfolio, "C1",
                            100, 10, exp_proj, prod_proj, diffs or failures[-1:],
                            "预算网格差分：闭区间端点与储备比较")
    # B2：储备“正好达标 / 恰好不足 1”的全配置精确边界扫掠
    exact_checks = exact_passed = 0
    for tx in g.POWER_INTERVALS:
        for loss in g.LOSS_INTERVALS:
            for rx in g.POWER_INTERVALS:
                oa["tx"] = list(tx)
                ob["rx"] = list(rx)
                profile["ab"] = list(loss)
                pred = oracle.sub_iv(tx, loss)
                base = oracle.classify_endpoint(pred, rx, 0)
                if base["relation"] != "inside":
                    continue
                mstar = min(base["low_margin"], base["high_margin"])
                for reserve, wanted in ((mstar, "ready"), (mstar + 1, "thin")):
                    ob["reserve"] = reserve
                    exact_checks += 1
                    prod = prod_calculate(ctx, channel, "ab")
                    if prod["state"] == wanted:
                        exact_passed += 1
                    elif len(failures) < 10:
                        failures.append(
                            f"reserve-exact tx={tx} loss={loss} rx={rx} r={reserve}: "
                            f"want {wanted} got {prod['state']}")
    duration = int((time.perf_counter() - started) * 1000)
    total_checks = checks + exact_checks
    total_passed = passed + exact_passed
    notes = (f"笛卡尔网格 {checks} 例（T区间{len(g.POWER_INTERVALS)}×L区间"
             f"{len(g.LOSS_INTERVALS)}×R区间{len(g.POWER_INTERVALS)}×储备{len(g.RESERVE_GRID)}）；"
             f"储备等号精确扫掠 {exact_checks} 例；预言机双模型交叉 {rec.oracle_cross_checks} 例。")
    if failures:
        notes += " 首批差异：" + " | ".join(failures[:3])
    rec.section("budget-grid", "套件1 功率闭区间·双侧储备·预测边界穷举",
                total_checks, total_passed, duration, notes)


# ---------------------------------------------------------------------------
# 区段 2：读数误差区间 / 窗口包含相交 / 预测交集 穷举差分
# ---------------------------------------------------------------------------

def run_evidence_grid(rec: Recorder) -> None:
    from lumengauge.measurement import reconcile as prod_reconcile

    checks = passed = 0
    failures: List[str] = []
    started = time.perf_counter()
    for rx in g.POWER_INTERVALS:
        for pred in g.POWER_INTERVALS:
            for q in g.READING_POWER_AXIS:
                for error in g.ERROR_GRID:
                    budget = {"nm": 1310, "prediction": list(pred), "rx": list(rx)}
                    reading = {"id": "G", "nm": 1310, "power": q, "error": error}
                    prod = prod_reconcile(budget, reading)
                    exp = oracle.evidence_direction(
                        budget_nm=1310, prediction=pred, rx=rx,
                        reading_nm=1310, power=q, error=error)
                    checks += 1
                    ok = (prod["state"] == exp["state"]
                          and prod["observed"] == exp["observed"]
                          and prod.get("intersection") == exp["intersection"])
                    if ok:
                        passed += 1
                    elif len(failures) < 5:
                        failures.append(
                            f"rx={rx} pred={pred} q={q} e={error}: "
                            f"prod={prod['state']}/{prod['observed']}/"
                            f"{prod.get('intersection')} "
                            f"oracle={exp['state']}/{exp['observed']}/"
                            f"{exp['intersection']}")
                        portfolio = g.symmetric_family_portfolio(
                            loss=0, tx=pred, rx=rx, reserve=0, nm=1310,
                            readings=[g.reading("rB", "C1", "b", session="g",
                                               revision="FAM-R1", nm=1310,
                                               tick=10, power=q, error=error)])
                        prod_proj, exp_proj, _, diffs = evaluate_input(
                            portfolio, "C1", 100, 10)
                        rec.record_deviation(
                            f"EVID-GRID-{checks}", "evidence-grid", portfolio, "C1",
                            100, 10, exp_proj, prod_proj, diffs or failures[-1:],
                            "证据区间网格差分")
    # 波长不符 / 预算无预测 的优先级子扫掠
    special = 0
    special_passed = 0
    for reading_nm, pred_value, want_kind in (
            (1490, (-30, -20), "wrong_wave"),
            (1310, None, "unresolved"),
            (1490, None, "wrong_wave")):
        budget = {"nm": 1310, "prediction": None if pred_value is None else list(pred_value),
                  "rx": [-40, -20]}
        reading = {"id": "S", "nm": reading_nm, "power": -22, "error": 1}
        prod = prod_reconcile(budget, reading)
        exp = oracle.evidence_direction(
            budget_nm=1310, prediction=pred_value, rx=(-40, -20),
            reading_nm=reading_nm, power=-22, error=1)
        special += 1
        if prod["state"] == exp["state"] == want_kind:
            special_passed += 1
        else:
            failures.append(f"evidence-special {reading_nm}/{pred_value}: "
                            f"prod={prod['state']} oracle={exp['state']} want={want_kind}")
    duration = int((time.perf_counter() - started) * 1000)
    rec.section("evidence-grid", "套件2 读数误差跨窗·包含相交·预测交集穷举",
                checks + special, passed + special_passed, duration,
                f"网格 {checks} 例（R区间{len(g.POWER_INTERVALS)}×P区间"
                f"{len(g.POWER_INTERVALS)}×读数中心{len(g.READING_POWER_AXIS)}"
                f"×误差{len(g.ERROR_GRID)}）+ 波长/缺预测 {special} 例。"
                + (" 差异：" + " | ".join(failures[:3]) if failures else ""))


# ---------------------------------------------------------------------------
# 区段 3：配对规则穷举差分（刻度/截止/时差/配置过滤）
# ---------------------------------------------------------------------------

def run_pairing_grid(rec: Recorder) -> None:
    from lumengauge.pairing import select as prod_select

    checks = passed = 0
    failures: List[str] = []
    started = time.perf_counter()
    for ta in g.TICK_AXIS:
        for tb in g.TICK_AXIS:
            readings = [
                {"id": f"a{ta}", "channel": "C1", "endpoint": "a",
                 "session": "s", "revision": "CUR", "nm": 1550,
                 "tick": ta, "power": -22, "error": 0},
                {"id": f"b{tb}", "channel": "C1", "endpoint": "b",
                 "session": "s", "revision": "CUR", "nm": 1550,
                 "tick": tb, "power": -22, "error": 0},
            ]
            portfolio = {"revision": "CUR", "readings": readings}
            for as_of in g.AS_OF_GRID:
                for skew in g.SKEW_GRID:
                    prod = prod_select(portfolio, {"id": "C1"}, skew, as_of)
                    exp = oracle.pair_select(readings, "C1", as_of, skew, "CUR")
                    checks += 1
                    if prod["state"] != exp["state"]:
                        ok = False
                    elif prod["state"] == "paired":
                        ok = (prod["session"] == exp["session"]
                              and prod["skew"] == exp["skew"]
                              and prod["a"]["id"] == exp["a_id"]
                              and prod["b"]["id"] == exp["b_id"])
                    else:
                        ok = True
                    if ok:
                        passed += 1
                    elif len(failures) < 5:
                        failures.append(
                            f"ta={ta} tb={tb} as_of={as_of} skew={skew}: "
                            f"prod={prod['state']} {prod.get('session')} "
                            f"{prod.get('skew')} exp={exp['state']} "
                            f"{exp.get('session')} {exp.get('skew')}")
                        full_portfolio = g.portfolio(
                            revision="CUR",
                            optics=[
                                g.optic("OA", tx_nm=1550, rx_nm=1550, tx=[-20, -10],
                                        rx=[-40, -20], reserve=2),
                                g.optic("OB", tx_nm=1550, rx_nm=1550, tx=[-20, -10],
                                        rx=[-40, -20], reserve=2)],
                            segments=[g.segment("SG", [g.profile(1550, [12, 12], [12, 12])])],
                            channels=[g.channel("C1", "OA", "OB", ["SG"])],
                            readings=[g.reading(r["id"], "C1", r["endpoint"], session="s",
                                                revision="CUR", nm=1550, tick=r["tick"],
                                                power=-22, error=0) for r in readings])
                        prod_proj, exp_proj, _, diffs = evaluate_input(
                            full_portfolio, "C1", as_of, skew)
                        rec.record_deviation(
                            f"PAIR-GRID-{checks}", "pairing-grid", full_portfolio, "C1",
                            as_of, skew, exp_proj["pair"], prod_proj["pair"],
                            diffs or failures[-1:], "配对网格差分")
    duration = int((time.perf_counter() - started) * 1000)
    rec.section("pairing-grid", "套件3 同组配对·截止·时差边界穷举",
                checks, passed, duration,
                f"刻度对 {len(g.TICK_AXIS)**2} × 截止 {len(g.AS_OF_GRID)} × "
                f"时差 {len(g.SKEW_GRID)} = {checks} 例。"
                + (" 差异：" + " | ".join(failures[:3]) if failures else ""))


# ---------------------------------------------------------------------------
# 区段 4：命名手工边界用例（三方比对）
# ---------------------------------------------------------------------------

def run_named_cases(rec: Recorder) -> Tuple[Dict[str, Dict], int, int]:
    results: Dict[str, Dict] = {}
    checks = passed = 0
    started = time.perf_counter()
    for case in catalog.NAMED_CASES:
        checks += 1
        try:
            prod_proj, exp_proj, _, prod_diffs = evaluate_input(
                case.portfolio, case.channel, case.as_of, case.max_skew)
            hand_diffs: List[str] = []
            for dotted, wanted in case.expect.items():
                got_oracle = get_dotted(exp_proj, dotted)
                if got_oracle != wanted:
                    hand_diffs.append(
                        f"手工期望 {dotted}={wanted!r} 与独立预言机 {got_oracle!r} 不一致")
            all_diffs = prod_diffs + hand_diffs
            results[case.cid] = {"ok": not all_diffs, "diffs": all_diffs,
                                  "prod": prod_proj, "oracle": exp_proj, "case": case}
            if not all_diffs:
                passed += 1
            else:
                path = rec.record_deviation(
                    case.cid, "named-cases", case.portfolio, case.channel,
                    case.as_of, case.max_skew, exp_proj, prod_proj, all_diffs,
                    case.argument)
                print(f"  [偏差] {case.cid} -> {path}")
                for d in all_diffs[:6]:
                    print(f"         {d}")
        except Exception as exc:  # 生产或预言机抛错本身就是偏差
            tb = traceback.format_exc(limit=3)
            results[case.cid] = {"ok": False, "diffs": [f"执行异常: {exc}"],
                                 "prod": None, "oracle": None, "case": case, "trace": tb}
            rec.record_deviation(case.cid, "named-cases", case.portfolio, case.channel,
                                 case.as_of, case.max_skew, {}, {},
                                 [f"执行异常: {exc}", tb], case.argument)
            print(f"  [异常] {case.cid}: {exc}")
    duration = int((time.perf_counter() - started) * 1000)
    rec.section("named-cases", "套件4 手工边界命名用例（含三条特别证明表）",
                checks, passed, duration,
                f"{checks} 个最小用例全部要求 手工论证=独立模型=生产实现。")
    return results, checks, passed


# ---------------------------------------------------------------------------
# 区段 5：三条特别证明的跨用例主张 + P3 替换演练端到端
# ---------------------------------------------------------------------------

def run_special_proofs(rec: Recorder, named_results: Dict[str, Dict]) -> Tuple[int, int]:
    checks = passed = 0
    started = time.perf_counter()
    proof_notes: List[str] = []

    def claim(cid: str, ok: bool, detail: str, bundle: Optional[Dict] = None) -> None:
        nonlocal checks, passed
        checks += 1
        if ok:
            passed += 1
        else:
            rec.deviations.append({"id": cid, "section": "proofs",
                                   "bundle": "(见命名用例偏差束)", "diffs": [detail]})
            print(f"  [证明失败] {cid}: {detail}")
        proof_notes.append(("PASS " if ok else "FAIL ") + cid + " " + detail)

    def state_of(cid: str, path: str = "qualification.state"):
        r = named_results.get(cid)
        if not r or r.get("prod") is None:
            return None
        return get_dotted(r["prod"], path)

    def budget_state(cid: str, direction: str = "ab"):
        r = named_results.get(cid)
        return get_dotted(r["prod"], f"budget.{direction}.state") if r and r.get("prod") else None

    # ---- 证明 P1：减小损耗不一定让验收更好 ----
    claim("P1-12-ready", budget_state("FAMILY-L12") == "ready",
          f"l=12 高侧余量恰好=储备2 -> {budget_state('FAMILY-L12')}（期望 ready）")
    claim("P1-11-thin-after-one-unit-cut",
          budget_state("FAMILY-L11") == "thin" and budget_state("FAMILY-L12") == "ready",
          "损耗 12->11（减小 1 个单位）使 ready 退化为 thin：高功率侧余量被吃掉")
    seq = [budget_state(f"FAMILY-L{l}") for l in (12, 11, 10, 9, 5)]
    claim("P1-sequence-worsens", seq == ["ready", "thin", "thin", "partial", "partial"],
          f"锚点 T=[-20,-10]/R=[-40,-20] 下持续减小损耗的状态序列 {seq} "
          "（期望 ready/thin/thin/partial/partial）；机理：损耗减小使预测区间整体上移，"
          "越过接收窗口上沿（过载）")
    p1b_seq = [budget_state(f"P1B-L{l}") for l in (17, 16, 15, 14, 5, 4)]
    claim("P1B-high-side-ladder",
          p1b_seq == ["ready", "thin", "thin", "partial", "partial", "outside"],
          f"高发送锚点 T=[-15,-5] 的减损阶梯 {p1b_seq}（期望 "
          "ready/thin/thin/partial/partial/outside）：l=4 时 P=[-19,-9] 与 "
          "R=[-40,-20] 完全不交，证明减损可把光路推到 outside")
    claim("P1B-l4-disjoint", budget_state("P1B-L4") == "outside",
          f"P1B-L4 状态 {budget_state('P1B-L4')}（期望 outside）")

    # ---- 证明 P2：收窄误差改变观测状态，但不能替代预算 ----
    p2_11_e3 = named_results.get("P2-L11-E3")
    p2_11_e2 = named_results.get("P2-L11-E2")
    ev_e3 = get_dotted(p2_11_e3["prod"], "evidence.ab.state") if p2_11_e3 and p2_11_e3.get("prod") else None
    ev_e2 = get_dotted(p2_11_e2["prod"], "evidence.ab.state") if p2_11_e2 and p2_11_e2.get("prod") else None
    claim("P2-narrow-changes-evidence", ev_e3 == "uncertain" and ev_e2 == "consistent",
          f"固定 l=11：误差 e=3 -> 证据 {ev_e3}（跨窗）；e=2 -> {ev_e2}（收窄到窗内并与预测相交）")
    quals_thin = [state_of(f"P2-L11-E{e}") for e in (3, 2, 0)]
    claim("P2-thin-budget-never-accept", quals_thin == ["review", "review", "review"],
          f"thin 预算下三种误差宽度的整条结论 {quals_thin}（期望全 review）："
          "读数再准也不能把储备不足的预算变成通过")
    quals_ready = [state_of(f"P2-L12-E{e}") for e in (3, 2, 0)]
    claim("P2-ready-budget-error-unblocks", quals_ready == ["review", "accept", "accept"],
          f"ready 预算下 e=3/2/0 结论 {quals_ready}：收窄误差可把观测从待核实变为一致，"
          "但前提是预算本身已 ready")
    budget_invariant = {budget_state("P2-L11-E3"), budget_state("P2-L11-E2"),
                        budget_state("P2-L11-E0")}
    claim("P2-budget-ignores-error", budget_invariant == {"thin"},
          f"同一 l=11 仅改误差，预算状态集合 {budget_invariant}（期望 {{'thin'}}）："
          "误差区间不参与预算计算")

    # ---- 证明 P3：跨配置读数不能成为有效证据（含替换演练端到端） ----
    claim("P3-old-only-unpaired",
          state_of("CFG-01-OLD-REVISION-READINGS-EXCLUDED", "pair.state") == "unpaired"
          and state_of("CFG-01-OLD-REVISION-READINGS-EXCLUDED") == "review",
          "旧 revision 唯一配对被过滤 -> unpaired -> review")
    claim("P3-current-coexist-accept",
          state_of("CFG-02-OLD-AND-CURRENT-COEXIST") == "accept",
          "新旧组共存时只选当前配置组，当前证据可支撑 accept")
    p3_trial_ok, p3_detail = run_p3_trial(rec)
    claim("P3-trial-drill-config-invalidates-old-readings", p3_trial_ok, p3_detail)

    duration = int((time.perf_counter() - started) * 1000)
    rec.section("proofs", "套件5 三条特别证明（减损反劣化 / 误差不替代预算 / 跨配置无效）",
                checks, passed, duration, "；".join(proof_notes))
    return checks, passed


def run_p3_trial(rec: Recorder) -> Tuple[bool, str]:
    """通过真实替换演练入口验证：演练配置不继承旧读数；新配置新读数可复核。"""
    from lumengauge.replacements import apply
    from lumengauge.context import Context
    from lumengauge.inspection import inspect
    from lumengauge.portfolio import normalize
    from lumengauge.trial import conduct

    port = g.symmetric_family_portfolio(
        loss=12, revision="P3-R1",
        readings=g.symmetric_pair(power=-22, error=2, revision="P3-R1"))
    candidate = {"label": "grid-seg-candidate",
                 "profiles": [g.profile(1550, [13, 13], [13, 13])]}
    try:
        trial = conduct(port, "SG", candidate, 100, 10)
        affected = trial["affected"]
        assert len(affected) == 1, f"受影响光路数 {len(affected)}"
        after = affected[0]["after"]
        invalidated = affected[0]["delta"]["observations_invalidated"]
        after_pair = after["pair"]["state"]
        after_evidence = after["evidence"]["state"]
        after_qual = after["qualification"]["state"]
        # 源清单不变且原结论仍 accept
        orig = inspect(Context(normalize(port)), "C1", 100, 10)
        orig_qual = orig["qualification"]["state"]
        # 演练配置身份与原 revision 不同
        proposal = apply(port, "SG", candidate)
        drill_revision = proposal["revision"]
        assert drill_revision != "P3-R1"
        # 给演练配置补一组加盖其新配置标识的读数（模拟补测）
        proposal["readings"].extend([
            g.reading("newA", "C1", "a", session="drill-g", revision=drill_revision,
                      nm=1550, tick=10, power=-22, error=2),
            g.reading("newB", "C1", "b", session="drill-g", revision=drill_revision,
                      nm=1550, tick=11, power=-22, error=2),
        ])
        new_inspect = inspect(Context(normalize(proposal)), "C1", 100, 10)
        new_qual = new_inspect["qualification"]["state"]
        new_pair_session = new_inspect["pair"].get("session")
        ok = (invalidated is True and after_pair == "unpaired"
              and after_evidence == "missing" and after_qual == "review"
              and orig_qual == "accept" and new_qual == "accept"
              and new_pair_session == "drill-g")
        detail = (f"演练 revision={drill_revision[:20]}…；演练后旧读数失效 "
                  f"(invalidated={invalidated}, pair={after_pair}, "
                  f"evidence={after_evidence}, qual={after_qual})；"
                  f"原清单仍 {orig_qual}；加盖新配置标识的补测配对 "
                  f"session={new_pair_session} 后 {new_qual}")
        if not ok:
            rec.record_deviation(
                "P3-TRIAL", "proofs", port, "C1", 100, 10,
                {"after_pair": "unpaired", "after_qual": "review",
                 "orig_qual": "accept", "new_qual": "accept"},
                {"after_pair": after_pair, "after_qual": after_qual,
                 "orig_qual": orig_qual, "new_qual": new_qual},
                [detail], "P3 替换演练配置隔离")
        return ok, detail
    except Exception as exc:
        rec.record_deviation("P3-TRIAL-EXC", "proofs", port, "C1", 100, 10, {}, {},
                             [f"P3 演练异常: {exc}", traceback.format_exc(limit=4)],
                             "P3 替换演练")
        return False, f"P3 演练异常: {exc}"


# ---------------------------------------------------------------------------
# 区段 6：确定性集成扫掠（组合宽度）
# ---------------------------------------------------------------------------

def run_integration_sweep(rec: Recorder, count: int = 240) -> None:
    worlds = g.integration_worlds(count=count)
    checks = passed = 0
    started = time.perf_counter()
    for world in worlds:
        checks += 1
        try:
            prod_proj, exp_proj, _, diffs = evaluate_input(
                world["portfolio"], "C1", world["as_of"], world["max_skew"])
            if not diffs:
                passed += 1
            else:
                rec.record_deviation(world["id"], "integration-sweep",
                                     world["portfolio"], "C1",
                                     world["as_of"], world["max_skew"],
                                     exp_proj, prod_proj, diffs, world["argument"])
                print(f"  [偏差] {world['id']}: {diffs[:3]}")
        except Exception as exc:
            rec.record_deviation(world["id"], "integration-sweep",
                                 world["portfolio"], "C1", world["as_of"],
                                 world["max_skew"], {}, {},
                                 [f"执行异常: {exc}", traceback.format_exc(limit=3)],
                                 world["argument"])
    duration = int((time.perf_counter() - started) * 1000)
    rec.section("integration-sweep", "套件6 双波长/缺谱/配对组合确定性扫掠",
                checks, passed, duration,
                f"{count} 个种子固定世界（seed=20261208），覆盖优先级组合与跨配置读数。")


# ---------------------------------------------------------------------------
# 区段 7：保留的现有生产工作流（11 条 verify_workflow）
# ---------------------------------------------------------------------------

def run_legacy_workflows(rec: Recorder) -> Dict[str, str]:
    from lumengauge.verify_workflow import verify as legacy_verify

    results: Dict[str, str] = {}
    checks = passed = 0
    started = time.perf_counter()
    for workflow in LEGACY_WORKFLOWS:
        checks += 1
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                legacy_verify(workflow)
            results[workflow] = "ok"
            passed += 1
        except Exception as exc:
            results[workflow] = f"FAIL: {exc}"
            rec.deviations.append({"id": f"LEGACY-{workflow}", "section": "legacy",
                                   "bundle": "", "diffs": [str(exc)]})
            print(f"  [现有工作流失败] {workflow}: {exc}")
    duration = int((time.perf_counter() - started) * 1000)
    rec.section("legacy-workflows", "套件7 现有 11 条生产工作流保持绿色",
                checks, passed, duration,
                "通过 lumengauge.verify_workflow 在临时库执行真实领域操作。")
    return results


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------

def write_reports(report_dir: Path, report: Dict) -> Tuple[Path, Path]:
    report_dir.mkdir(parents=True, exist_ok=True)
    json_path = report_dir / "report-latest.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True),
                         encoding="utf-8")
    md_path = report_dir / "report-latest.md"
    md_path.write_text(render_markdown(report), encoding="utf-8")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    history = report_dir / "runs"
    history.mkdir(exist_ok=True)
    (history / f"run-{stamp}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return json_path, md_path


def render_markdown(report: Dict) -> str:
    lines = [
        "# 光尺 LumenGauge 独立验证报告",
        "",
        f"- 生成时间（UTC）：{report['generated_at']}",
        f"- Python：{report['python']}",
        f"- 仓库根：`{report['repo_root']}`",
        f"- 总体状态：**{'GREEN 全部一致' if report['status'] == 'green' else 'RED 存在偏差'}**",
        "",
        "## 验证范围（可穷举整数域）",
        "",
        f"- 预算网格：功率区间 {g_len(g.POWER_INTERVALS)} × 损耗区间 "
        f"{len(g.LOSS_INTERVALS)} × 接收区间 {len(g.POWER_INTERVALS)} × 储备 "
        f"{len(g.RESERVE_GRID)} = {report['scope']['budget_grid_cases']} 例，"
        "另加储备等号精确扫掠。",
        f"- 证据网格：{len(g.POWER_INTERVALS)}×{len(g.POWER_INTERVALS)}×"
        f"{len(g.READING_POWER_AXIS)}×{len(g.ERROR_GRID)} = "
        f"{report['scope']['evidence_grid_cases']} 例。",
        f"- 配对网格：{len(g.TICK_AXIS)**2} 刻度对 × {len(g.AS_OF_GRID)} 截止 × "
        f"{len(g.SKEW_GRID)} 时差 = {report['scope']['pairing_grid_cases']} 例。",
        f"- 手工命名用例：{report['scope']['named_cases']} 个（含 F 族 10 行边界阶梯、"
        "P2 六行误差表、双波长/缺谱/优先级/跨配置组合）。",
        f"- 集成扫掠：{report['scope']['integration_worlds']} 个确定性世界。",
        f"- 预言机双模型交叉核对：{report['scope']['oracle_cross_checks']} 例。",
        "",
        "## 分区结果",
        "",
        "| 区段 | 检查数 | 通过 | 失败 | 耗时ms | 说明 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for s in report["sections"]:
        note = s["notes"].replace("|", "/").replace("\n", " ")
        if len(note) > 180:
            note = note[:177] + "…"
        lines.append(f"| {s['id']} | {s['checks']} | {s['passed']} | {s['failed']} "
                     f"| {s['duration_ms']} | {note} |")
    lines += [
        "",
        f"**合计：{report['totals']['checks']} 项检查，通过 "
        f"{report['totals']['passed']}，失败 {report['totals']['failed']}。**",
        "",
        "## 偏差与可重放束",
        "",
    ]
    if not report["deviations"]:
        lines.append("本轮未发现 手工论证 / 独立模型 / 生产实现 之间的偏差。")
    else:
        for d in report["deviations"]:
            lines.append(f"- `{d['id']}`（{d['section']}）：束 `{d['bundle']}`")
            for diff in d.get("diffs", []):
                lines.append(f"  - {diff}")
        lines += ["", "重放任意偏差束：", "",
                  "```bash",
                  "python3 -m independent_verify.replay var/independent-verify/deviations/<id>.json",
                  "```"]
    lines += ["", "## 现有生产工作流", "",
              "| 工作流 | 结果 |", "|---|---|"]
    for w, status in report.get("legacy", {}).items():
        lines.append(f"| `{w}` | {status} |")
    lines.append("")
    return "\n".join(lines)


def g_len(seq) -> int:
    return len(seq)


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def run(report_dir: Path = DEFAULT_REPORT_DIR, include_legacy: bool = True) -> Dict:
    report_dir.mkdir(parents=True, exist_ok=True)
    rec = Recorder(report_dir)
    print("=" * 72)
    print("光尺 LumenGauge 独立自动化验证（独立有限模型 vs 生产实现）")
    print(f"报告目录：{report_dir}")
    print("-" * 72)
    print("枚举范围（小整数域，可逐例穷举）：")
    print(f"  套件1 预算/边界：T区间 {len(g.POWER_INTERVALS)}×L区间 "
          f"{len(g.LOSS_INTERVALS)}×R区间 {len(g.POWER_INTERVALS)}×储备 "
          f"{len(g.RESERVE_GRID)} = "
          f"{len(g.POWER_INTERVALS) * len(g.LOSS_INTERVALS) * len(g.POWER_INTERVALS) * len(g.RESERVE_GRID)} 例"
          " + 储备等号精确扫掠")
    print(f"  套件2 证据：R {len(g.POWER_INTERVALS)}×P {len(g.POWER_INTERVALS)}"
          f"×读数中心 {len(g.READING_POWER_AXIS)}×误差 {len(g.ERROR_GRID)} = "
          f"{len(g.POWER_INTERVALS) ** 2 * len(g.READING_POWER_AXIS) * len(g.ERROR_GRID)} 例")
    print(f"  套件3 配对：刻度对 {len(g.TICK_AXIS) ** 2}×截止 "
          f"{len(g.AS_OF_GRID)}×时差 {len(g.SKEW_GRID)} = "
          f"{len(g.TICK_AXIS) ** 2 * len(g.AS_OF_GRID) * len(g.SKEW_GRID)} 例")
    print(f"  套件4 手工命名用例 {len(catalog.NAMED_CASES)} 个；"
          f"套件6 组合世界 {len(g.integration_worlds())} 个（固定种子）")
    print("=" * 72)

    run_budget_grid(rec)
    run_evidence_grid(rec)
    run_pairing_grid(rec)
    named_results, named_checks, named_passed = run_named_cases(rec)
    proof_checks, proof_passed = run_special_proofs(rec, named_results)
    run_integration_sweep(rec)
    legacy = run_legacy_workflows(rec) if include_legacy else {}

    # 预言机自身双模型不一致也算失败
    oracle_fail = len(rec.oracle_cross_failures)
    if oracle_fail:
        rec.section("oracle-self-check", "预言机双模型自洽", rec.oracle_cross_checks,
                    rec.oracle_cross_checks - oracle_fail, 0,
                    "端点模型与点集模型不一致：" + " | ".join(rec.oracle_cross_failures[:3]))
    else:
        rec.section("oracle-self-check", "预言机双模型自洽", rec.oracle_cross_checks,
                    rec.oracle_cross_checks, 0,
                    "端点不等式模型与整数点集枚举模型在全部网格上逐例一致。")

    totals_checks = sum(s["checks"] for s in rec.sections)
    totals_passed = sum(s["passed"] for s in rec.sections)
    # 偏差数 = 命名/网格/扫掠记录的偏差束 + 预言机不一致 + 遗留工作流失败
    legacy_fail = sum(1 for v in legacy.values() if v != "ok")
    status = "green" if (totals_passed == totals_checks and not rec.deviations
                         and oracle_fail == 0 and legacy_fail == 0) else "red"
    report = {
        "suite": "independent-verify",
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "python": sys.version.split()[0],
        "repo_root": str(REPO_ROOT),
        "status": status,
        "scope": {
            "budget_grid_cases": len(g.POWER_INTERVALS) * len(g.LOSS_INTERVALS)
            * len(g.POWER_INTERVALS) * len(g.RESERVE_GRID),
            "evidence_grid_cases": len(g.POWER_INTERVALS) * len(g.POWER_INTERVALS)
            * len(g.READING_POWER_AXIS) * len(g.ERROR_GRID),
            "pairing_grid_cases": len(g.TICK_AXIS) ** 2 * len(g.AS_OF_GRID)
            * len(g.SKEW_GRID),
            "named_cases": len(catalog.NAMED_CASES),
            "integration_worlds": len(g.integration_worlds()),
            "oracle_cross_checks": rec.oracle_cross_checks,
        },
        "sections": rec.sections,
        "totals": {"checks": totals_checks, "passed": totals_passed,
                   "failed": totals_checks - totals_passed},
        "deviations": rec.deviations,
        "legacy": legacy,
    }
    json_path, md_path = write_reports(report_dir, report)

    print("-" * 72)
    for s in rec.sections:
        flag = "OK " if s["failed"] == 0 else "FAIL"
        print(f"[{flag}] {s['id']:<22} {s['passed']:>6}/{s['checks']:<6} "
              f"{s['duration_ms']:>7}ms  {s['title']}")
    print("-" * 72)
    print(f"合计 {totals_passed}/{totals_checks} 项通过；偏差束 {len(rec.deviations)} 个；"
          f"现有工作流失败 {legacy_fail} 个；状态 {status.upper()}")
    print(f"JSON 报告：{json_path}")
    print(f"Markdown 报告：{md_path}")
    if rec.deviations:
        print("偏差重放：python3 -m independent_verify.replay <bundle.json>")
    return report


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="LumenGauge 独立有限模型验证套件")
    parser.add_argument("--report-dir", default=str(DEFAULT_REPORT_DIR),
                        help="报告与偏差束输出目录（默认 var/independent-verify）")
    parser.add_argument("--no-legacy", action="store_true",
                        help="跳过现有 11 条 verify_workflow 的进程内复跑")
    args = parser.parse_args(argv)
    report = run(Path(args.report_dir), include_legacy=not args.no_legacy)
    return 0 if report["status"] == "green" else 1


if __name__ == "__main__":
    raise SystemExit(main())
