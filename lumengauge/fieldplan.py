"""现场测量方案：在人员、仪表和半开工窗约束下安排可完整复核的双端测量组。

方案对象是用户离线给出的计划输入，不属于不可变清单，也不会改写任何清单或实测事实。
同一测量组包含一条光路的甲乙两端读数：两端完成刻度均不晚于观察截止，且相差不超过
允许值；同一名人员或同一台仪表的占用区间（半开区间）不得重叠。
"""
from .values import integer, text, records, unique
from .intervals import bounds
from .context import Context
from .directions import calculate_both

# 端点 -> 该端点作为接收端时对应的方向
END_DIRECTION = {'a': 'ba', 'b': 'ab'}
END_ORDER = ('a', 'b')
MAX_WINDOWS = 20
MAX_OPTIONS = 4000
MAX_NODES = 200000


def _windows(value):
    if not isinstance(value, list) or not value or len(value) > MAX_WINDOWS:
        raise ValueError(f'半开工作时段必须为非空数组，最多 {MAX_WINDOWS} 段')
    result = [bounds(row, '半开工作时段', 0, 10**9) for row in value]
    return sorted(result)


def _places(value, label):
    if not isinstance(value, list) or not value or len(value) > 200 or any(not isinstance(x, str) or not x.strip() for x in value):
        raise ValueError(f'{label}必须为非空位置数组')
    places = [x.strip() for x in value]
    if len(set(places)) != len(places):
        raise ValueError(f'{label}存在重复位置')
    return sorted(places)


def _channel_row(row, channels):
    cid = text(row['channel'], '光路编号')
    if cid not in channels:
        raise ValueError('测量方案引用未知光路')
    if row['location_a'] == row['location_b']:
        raise ValueError('甲乙端位置必须不同')
    return {'channel': cid, 'priority': integer(row['priority'], '优先级', 0, 1000),
            'duration': integer(row['duration'], '占用刻度数', 1, 100000),
            'location_a': text(row['location_a'], '甲端位置'),
            'location_b': text(row['location_b'], '乙端位置')}


def _staff_row(row):
    return {'id': text(row['id'], '人员编号'), 'places': _places(row['places'], '可达位置'),
            'windows': _windows(row['windows'])}


def _meter_row(row, staff):
    carrier = text(row['carrier'], '携带人员')
    if carrier not in staff:
        raise ValueError('仪表必须由已知人员携带')
    nms = row['nms']
    if not isinstance(nms, list) or not nms or len(nms) > 40:
        raise ValueError('仪表支持波长必须为非空数组')
    waves = [integer(nm, '支持波长', 800, 1800) for nm in nms]
    if len(set(waves)) != len(waves):
        raise ValueError('仪表支持波长重复')
    return {'id': text(row['id'], '仪表编号'), 'carrier': carrier, 'nms': sorted(waves),
            'error': integer(row['error'], '仪表误差上限', 0, 100),
            'places': _places(row['places'], '仪表可达位置'), 'windows': _windows(row['windows'])}


def normalize_plan(data):
    if not isinstance(data, dict):
        raise ValueError('现场测量方案必须为对象')
    as_of = integer(data['as_of'], '观察截止', 0, 10**9)
    max_skew = integer(data['max_skew'], '允许时间差', 0, 3600)
    staff = unique([_staff_row(x) for x in records(data['staff'], '现场人员', 100)], 'id', '现场人员')
    meters = unique([_meter_row(x, staff) for x in records(data['meters'], '现场仪表', 200)], 'id', '现场仪表')
    carriers = {row['carrier'] for row in meters.values()}
    for sid in staff:
        if sid not in carriers:
            raise ValueError(f'人员 {sid} 未携带任何仪表，无法独立出读数')
    return {'name': text(data['name'], '方案名称'), 'as_of': as_of, 'max_skew': max_skew,
            'channels': data.get('channels', []), 'staff': sorted(staff.values(), key=lambda r: r['id']),
            'meters': sorted(meters.values(), key=lambda r: r['id']), '_staff': staff, '_meters': meters}


def _overlap(a_start, a_end, b_start, b_end):
    """两个半开区间 [start, end) 是否重叠。"""
    return a_start < b_end and b_start < a_end


def _window_candidates(place, nm, duration, as_of, staff, meters):
    """枚举单个端点的全部可行（人员, 仪表, 起始刻度, 完成刻度, 误差）候选。"""
    found = []
    for person in staff.values():
        if place not in person['places']:
            continue
        for meter in meters.values():
            if meter['carrier'] != person['id'] or nm not in meter['nms'] or place not in meter['places']:
                continue
            for pw in person['windows']:
                for mw in meter['windows']:
                    left = max(pw[0], mw[0])
                    right = min(pw[1], mw[1])
                    # 占用区间 [start, start+duration) 的完成刻度 start+duration 必须不晚于观察截止。
                    latest = min(right - duration, as_of - duration)
                    if latest < left:
                        continue
                    for start in range(left, latest + 1):
                        found.append((person['id'], meter['id'], start, start + duration, meter['error']))
                        if len(found) >= MAX_OPTIONS:
                            raise ValueError('可行测量候选过多，请缩小工作时段或占用刻度数')
    return found


def _assurance(budget, error):
    """按接收窗口判断误差扩展后的读数区间是否仍被窗口保证。

    返回 (判断, 窗口保证余量)。预算未决或预测跨界时只能现场复核。
    """
    prediction = budget['prediction']
    if prediction is None:
        return 'field_check', None
    low = prediction[0] - error - budget['rx'][0]
    high = budget['rx'][1] - (prediction[1] + error)
    return ('assured', min(low, high)) if min(low, high) >= 0 else ('field_check', min(low, high))


def _analyze_channel(plan, row, context):
    channel = context.channel(row['channel'])
    budgets = calculate_both(context, channel)
    ends = {}
    blocked = []
    for end in END_ORDER:
        budget = budgets[END_DIRECTION[end]]
        place = row['location_a'] if end == 'a' else row['location_b']
        if budget['state'] in ('wavelength', 'unknown'):
            blocked.append({'endpoint': end, 'reason': 'budget_unresolved',
                            'detail': f"{end}端方向预算{budget['state']}，未安排测量"})
            continue
        candidates = _window_candidates(place, budget['nm'], row['duration'], plan['as_of'],
                                        plan['_staff'], plan['_meters'])
        if not candidates:
            blocked.append({'endpoint': end, 'reason': 'no_resource',
                            'detail': f"{end}端位置 {place} 在 {budget['nm']}nm 无可用人员/仪表工窗"})
            continue
        ends[end] = {'budget': budget, 'candidates': candidates}
    if blocked:
        return {'row': row, 'blocked': blocked, 'options': []}
    options = []
    for ca in ends['a']['candidates']:
        for cb in ends['b']['candidates']:
            if abs(ca[3] - cb[3]) > plan['max_skew']:
                continue
            if ca[0] == cb[0] and _overlap(ca[2], ca[3], cb[2], cb[3]):
                continue
            if ca[1] == cb[1] and _overlap(ca[2], ca[3], cb[2], cb[3]):
                continue
            aa, _ = _assurance(ends['a']['budget'], ca[4])
            ab, _ = _assurance(ends['b']['budget'], cb[4])
            assurance = 'assured' if aa == 'assured' and ab == 'assured' else 'field_check'
            options.append({'a': ca, 'b': cb, 'assurance': assurance})
    if not options:
        return {'row': row, 'blocked': [], 'options': [],
                'reasons': [{'endpoint': 'group', 'reason': 'contention',
                             'detail': '两端各自存在可行读数，但工窗争用或时差限制使完整双端组无法成立'}]}
    options.sort(key=lambda o: (0 if o['assurance'] == 'assured' else 1,
                                max(o['a'][3], o['b'][3]), abs(o['a'][3] - o['b'][3]),
                                o['a'][0], o['b'][0], o['a'][1], o['b'][1]))
    return {'row': row, 'blocked': [], 'options': options[:MAX_OPTIONS],
            'ends': ends}


def _assignments(option):
    return [(option[e][0], option[e][1], option[e][2], option[e][3]) for e in END_ORDER]


def _compatible(chosen, option):
    for (sid_a, mid_a, sa, ea) in chosen:
        for (sid_b, mid_b, sb, eb) in _assignments(option):
            if sid_a == sid_b and _overlap(sa, ea, sb, eb):
                return False
            if mid_a == mid_b and _overlap(sa, ea, sb, eb):
                return False
    return True


def build(portfolio, data):
    plan = normalize_plan(data)
    context = Context(portfolio)
    rows = unique([_channel_row(x, context.channels) for x in records(plan['channels'], '待验收光路', 500)],
                  'channel', '待验收光路')
    plan['channels'] = sorted(rows.values(), key=lambda r: r['channel'])
    analyses = {r['channel']: _analyze_channel(plan, r, context) for r in plan['channels']}
    ordered = sorted(plan['channels'], key=lambda r: (-r['priority'], r['channel']))

    best = {'picked': {}, 'nodes': 0, 'limited': False}

    # 按优先级从高到低固定排列；等覆盖数时优先覆盖排在前面的高优先级光路。
    def preference(picked):
        vector = tuple(1 if row['channel'] in picked else 0 for row in ordered)
        field_checks = sum(1 for cid in picked if picked[cid]['assurance'] != 'assured')
        return vector, field_checks

    def better(candidate, current):
        cand_vec, cand_checks = preference(candidate)
        cur_vec, cur_checks = preference(current)
        if cand_vec != cur_vec:
            return cand_vec > cur_vec
        return cand_checks < cur_checks

    def search(index, picked):
        best['nodes'] += 1
        if best['nodes'] > MAX_NODES:
            best['limited'] = True
            return
        if index == len(ordered):
            if len(picked) > len(best['picked']) or (len(picked) == len(best['picked']) and better(picked, best['picked'])):
                best['picked'] = dict(picked)
            return
        # 当前分支最多还能再安排剩余（不含当前层）的光路，无机会超过已知最优即剪枝。
        if len(picked) + len(ordered) - index - 1 < len(best['picked']):
            return
        cid = ordered[index]['channel']
        analysis = analyses[cid]
        search(index + 1, picked)
        chosen = [item for option in picked.values() for item in _assignments(option)]
        for option in analysis['options']:
            if _compatible(chosen, option):
                picked[cid] = option
                search(index + 1, picked)
                del picked[cid]

    search(0, {})

    groups, group_no = [], 0
    for row in plan['channels']:
        cid = row['channel']
        if cid not in best['picked']:
            continue
        group_no += 1
        option = best['picked'][cid]
        ends = analyses[cid]['ends']
        entries = []
        for end in END_ORDER:
            pick = option[end]
            budget = ends[end]['budget']
            assurance, headroom = _assurance(budget, pick[4])
            entries.append({'endpoint': end, 'staff': pick[0], 'meter': pick[1], 'nm': budget['nm'],
                            'start': pick[2], 'finish': pick[3], 'error': pick[4],
                            'assurance': assurance, 'window_headroom': headroom,
                            'budget_state': budget['state'],
                            'location': row['location_a'] if end == 'a' else row['location_b']})
        groups.append({'group': group_no, 'channel': cid, 'priority': row['priority'],
                       'skew': abs(option['a'][3] - option['b'][3]), 'assurance': option['assurance'],
                       'ends': entries})

    unscheduled = []
    for row in plan['channels']:
        cid = row['channel']
        if cid in best['picked']:
            continue
        analysis = analyses[cid]
        reasons = analysis['blocked'] or analysis.get('reasons') or \
            [{'endpoint': 'group', 'reason': 'contention', 'detail': '资源被更高优先级测量组占用，未排入本方案'}]
        unscheduled.append({'channel': cid, 'priority': row['priority'], 'reasons': reasons})

    return {'name': plan['name'], 'as_of': plan['as_of'], 'max_skew': plan['max_skew'],
            'plan': {k: plan[k] for k in ('name', 'as_of', 'max_skew', 'channels', 'staff', 'meters')},
            'groups': groups, 'unscheduled': unscheduled,
            'coverage': {'requested': len(plan['channels']), 'scheduled': len(groups),
                         'assured': sum(1 for g in groups if g['assurance'] == 'assured'),
                         'field_check': sum(1 for g in groups if g['assurance'] == 'field_check')},
            'search': {'nodes': best['nodes'], 'limited': best['limited']}}


def naive_arrangement(portfolio, data):
    """便捷的逐端贪心安排：只按端点顺序抢占最早工窗，不保证双端组成立。"""
    plan = normalize_plan(data)
    context = Context(portfolio)
    rows = unique([_channel_row(x, context.channels) for x in records(plan['channels'], '待验收光路', 500)],
                  'channel', '待验收光路')
    plan['channels'] = sorted(rows.values(), key=lambda r: r['channel'])
    occupied = []
    placements = []
    channel_order = sorted(plan['channels'], key=lambda r: (-r['priority'], r['channel']))
    # 逐端作业：先抢排所有光路的甲端，再回头排乙端，不保证两端能凑成同组。
    for end in END_ORDER:
        for row in channel_order:
            channel = context.channel(row['channel'])
            budgets = calculate_both(context, channel)
            budget = budgets[END_DIRECTION[end]]
            place = row['location_a'] if end == 'a' else row['location_b']
            if budget['state'] in ('wavelength', 'unknown'):
                placements.append({'channel': row['channel'], 'endpoint': end, 'state': 'blocked',
                                   'reason': 'budget_unresolved',
                                   'detail': f"{end}端方向预算{budget['state']}，未安排测量"})
                continue
            candidates = _window_candidates(place, budget['nm'], row['duration'], plan['as_of'],
                                            plan['_staff'], plan['_meters'])
            chosen = None
            for pick in sorted(candidates, key=lambda c: (c[2], c[0], c[1])):
                if all(not (pick[0] == sid and _overlap(pick[2], pick[3], s, e)) and
                       not (pick[1] == mid and _overlap(pick[2], pick[3], s, e))
                       for sid, mid, s, e in occupied):
                    chosen = pick
                    break
            if chosen is None:
                placements.append({'channel': row['channel'], 'endpoint': end, 'state': 'blocked',
                                   'reason': 'no_resource',
                                   'detail': f"{end}端位置 {place} 在 {budget['nm']}nm 无空闲人员/仪表工窗"})
                continue
            occupied.append((chosen[0], chosen[1], chosen[2], chosen[3]))
            assurance, headroom = _assurance(budget, chosen[4])
            placements.append({'channel': row['channel'], 'endpoint': end, 'state': 'placed',
                               'staff': chosen[0], 'meter': chosen[1], 'nm': budget['nm'],
                               'start': chosen[2], 'finish': chosen[3], 'error': chosen[4],
                               'assurance': assurance, 'window_headroom': headroom, 'location': place})
    pairs = []
    for row in plan['channels']:
        cid = row['channel']
        ends = {p['endpoint']: p for p in placements if p['channel'] == cid and p['state'] == 'placed'}
        if set(ends) != set(END_ORDER):
            pairs.append({'channel': cid, 'valid': False,
                          'detail': '仅安排单端或两端均缺，无法组成同一测量组'})
            continue
        skew = abs(ends['a']['finish'] - ends['b']['finish'])
        valid = skew <= plan['max_skew']
        pairs.append({'channel': cid, 'valid': valid, 'skew': skew,
                      'detail': '双端完成时刻相差在允许值内' if valid else
                      f"双端相差 {skew} 刻度，超过允许值 {plan['max_skew']}，配对无效"})
    valid_groups = sum(1 for p in pairs if p['valid'])
    return {'as_of': plan['as_of'], 'max_skew': plan['max_skew'], 'placements': placements,
            'pairs': pairs, 'valid_groups': valid_groups}
