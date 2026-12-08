"""偏差束 / 命名用例的独立重放工具。

用法：
    python3 -m independent_verify.replay <bundle.json>
    python3 -m independent_verify.replay --case DUAL-03-PREC-CORNER-OUTSIDE
    python3 -m independent_verify.replay --list

偏差束是自包含 JSON：原始清单 + 观察参数 + 独立预言机期望 + 当时生产实际 +
差异路径。重放时重新执行生产 inspect 与独立预言机并逐项比较。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from . import catalog
from .engine import diff_projections, evaluate_input, get_dotted, oracle_projection


def replay_bundle(path: Path) -> int:
    bundle = json.loads(path.read_text(encoding="utf-8"))
    print(f"重放偏差束：{path}")
    print(f"用例：{bundle.get('id')}（{bundle.get('section')}）")
    if bundle.get("boundary_argument"):
        print(f"边界论证：{bundle['boundary_argument']}")
    inp = bundle["input"]
    prod_proj, exp_proj, _, diffs = evaluate_input(
        inp["portfolio"], inp["channel"], inp["as_of"], inp["max_skew"])
    print("\n--- 当前生产 vs 独立预言机 ---")
    if diffs:
        for d in diffs:
            print(f"  DIFF {d}")
    else:
        print("  一致：当前生产实现与独立预言机相同。")
    stored_expected = bundle.get("expected_oracle")
    if stored_expected:
        stored_diffs = diff_projections(stored_expected, exp_proj)
        if stored_diffs:
            print("\n注意：束中保存的预言机期望与当前预言机输出不同：")
            for d in stored_diffs:
                print(f"  ORACLE {d}")
    stored_actual = bundle.get("actual_production")
    if stored_actual:
        print("\n--- 束中记录的基线生产实际 ---")
        for d in bundle.get("diffs", []):
            print(f"  当时差异 {d}")
    return 1 if diffs else 0


def replay_case(cid: str) -> int:
    case = next((c for c in catalog.NAMED_CASES if c.cid == cid), None)
    if case is None:
        print(f"未找到命名用例：{cid}")
        print("可用 --list 查看全部用例编号。")
        return 2
    print(f"重放命名用例：{case.cid} — {case.title}")
    print(f"边界论证：{case.argument}\n")
    prod_proj, exp_proj, prod_full, diffs = evaluate_input(
        case.portfolio, case.channel, case.as_of, case.max_skew)
    hand_diffs = []
    for dotted, wanted in case.expect.items():
        got = get_dotted(exp_proj, dotted)
        mark = "OK " if got == wanted else "BAD"
        print(f"  [{mark}] 手工期望 {dotted} = {wanted!r}（预言机 {got!r}）")
        if got != wanted:
            hand_diffs.append(dotted)
    print("\n--- 生产 vs 预言机 ---")
    if diffs:
        for d in diffs:
            print(f"  DIFF {d}")
    else:
        print("  生产实现与独立预言机一致。")
    print(f"\n生产验收结论：{prod_full['qualification']['state']} "
          f"（budget 标签 {prod_full['qualification']['budget']}，"
          f"证据 {prod_full['qualification']['evidence']}）")
    return 1 if (diffs or hand_diffs) else 0


def list_cases() -> int:
    for case in catalog.NAMED_CASES:
        print(f"{case.cid:<42} {case.title}")
    return 0


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="重放 LumenGauge 独立验证偏差束/用例")
    parser.add_argument("bundle", nargs="?", help="偏差束 JSON 路径")
    parser.add_argument("--case", help="重放 catalog 中的命名用例编号")
    parser.add_argument("--list", action="store_true", help="列出全部命名用例")
    args = parser.parse_args(argv)
    if args.list:
        return list_cases()
    if args.case:
        return replay_case(args.case)
    if args.bundle:
        return replay_bundle(Path(args.bundle))
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
