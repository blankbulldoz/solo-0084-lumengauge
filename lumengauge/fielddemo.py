"""现场争用案例：同一份资源下，便捷逐端安排与完整组安排的对照。

案例固定在一名巡线员串行完成的两个双端测量组上。逐端贪心先抢排全部甲端再排乙端，
把每条光路的两端隔开，凑不出满足时差的同组配对；完整组安排以双端组为单位回退搜索，
让每条光路的甲乙两端相邻排入，两个测量组都能支持现场复核。
"""
from .fieldplan import build, naive_arrangement

SCENARIO = {
    'name': '热门工窗争用案例',
    'as_of': 130,
    'max_skew': 1,
    'channels': [
        {'channel': 'N-17', 'priority': 10, 'duration': 1, 'location_a': '北站', 'location_b': '中心机房'},
        {'channel': 'W-04', 'priority': 5, 'duration': 1, 'location_a': '西站', 'location_b': '汇接点'}
    ],
    'staff': [
        {'id': 'S-巡线', 'places': ['北站', '中心机房', '西站', '汇接点'], 'windows': [[100, 104]]}
    ],
    'meters': [
        {'id': 'M-1490', 'carrier': 'S-巡线', 'nms': [1490], 'error': 3,
         'places': ['北站', '中心机房', '西站', '汇接点'], 'windows': [[100, 104]]},
        {'id': 'M-1310', 'carrier': 'S-巡线', 'nms': [1310], 'error': 3,
         'places': ['北站', '中心机房', '西站', '汇接点'], 'windows': [[100, 104]]}
    ]
}

NARRATIVE = (
    '一名巡线员携带两台波长专用仪表，只有一段长度 4 刻度的热门工窗，双端允许时差为 1 刻度，'
    '每次测量占用 1 刻度，四个读数必须串行完成。逐端安排按端点顺序抢占最早工窗，先把两条光路的甲端读数'
    '排在 100、101，再排乙端；于是每条光路的甲乙两端都被另一光路的甲端读数隔开，完成时刻相差 2 刻度，'
    '超过允许值，全部成为无效配对。完整组安排以同组双端为单位回退搜索，把每条光路的甲乙两端相邻排入，'
    '两个测量组的相差均为 1，满足交接条件，可据此安排现场复核。'
)


def demonstrate(portfolio):
    required = {row['channel'] for row in SCENARIO['channels']}
    missing = sorted(required - {c['id'] for c in portfolio['channels']})
    if missing:
        raise ValueError(f"争用案例需要光路 {', '.join(missing)}，请先载入演示清单")
    complete = build(portfolio, SCENARIO)
    naive = naive_arrangement(portfolio, SCENARIO)
    return {'scenario': SCENARIO, 'narrative': NARRATIVE,
            'naive': naive, 'complete': complete}
