from itertools import product
from .context import Context
from .budget import calculate
from .directions import calculate_both, worst_budget
from .margins import evaluate
from .segments import normalize as normalize_segment
from .values import integer, records, text
from .identity import digest

SEVERITY = {'ready': 0, 'thin': 1, 'partial': 2, 'outside': 3, 'unknown': 4, 'wavelength': 5}
MAX_POSITIONS = 12
MAX_CANDIDATES = 8
MAX_COMBINATIONS = 100000
NEAREST_LIMIT = 5
NOTE = '选型结果仅为理论预算，不继承原实测验收状态'


def _direction(budget, reserve):
    result = {'nm': budget['nm'], 'transmitter': budget['transmitter'], 'receiver': budget['receiver']}
    if budget['state'] == 'wavelength':
        return {**result, 'state': 'wavelength', 'violations': ['wavelength']}
    if budget['prediction'] is None:
        return {**result, 'state': 'unknown', 'violations': ['unknown'],
                'missing': budget['loss_trace']['missing']}
    assessed = evaluate(budget['prediction'], budget['rx'], reserve)
    prediction, window = budget['prediction'], budget['rx']
    violations = []
    if prediction[0] < window[0]:
        violations.append('low_window')
    if prediction[1] > window[1]:
        violations.append('high_window')
    if not violations:
        if assessed['low_margin'] < reserve:
            violations.append('low_margin')
        if assessed['high_margin'] < reserve:
            violations.append('high_margin')
    return {**result, 'state': assessed['state'], 'prediction': prediction, 'rx': window,
            'low_margin': assessed['low_margin'], 'high_margin': assessed['high_margin'],
            'reserve': reserve, 'violations': violations}


def _required_report(context, required, reserve):
    report, violations = [], []
    for cid in required:
        channel = context.channels[cid]
        directions = {}
        for direction in ('ab', 'ba'):
            outcome = _direction(calculate(context, channel, direction), reserve)
            directions[direction] = outcome
            for constraint in outcome['violations']:
                violation = {'channel': cid, 'direction': direction, 'constraint': constraint}
                if 'prediction' in outcome:
                    violation.update({'prediction': outcome['prediction'], 'rx': outcome['rx'],
                                      'low_margin': outcome['low_margin'],
                                      'high_margin': outcome['high_margin']})
                if constraint == 'unknown':
                    violation['missing'] = outcome['missing']
                violations.append(violation)
        report.append({'channel': cid, 'directions': directions})
    return report, violations


def _slots(context, positions):
    positions = records(positions, '选型位置', MAX_POSITIONS)
    if not positions:
        raise ValueError('至少需要一个选型位置')
    slots, seen = [], set()
    for position in positions:
        target = text(position['target'], '选型器件')
        if target in seen:
            raise ValueError(f'选型器件重复：{target}')
        seen.add(target)
        existing = context.segments.get(target)
        if existing is None:
            raise ValueError(f'未知选型器件：{target}')
        options = [{'key': 'keep', 'option': existing['label'], 'cost': 0, 'kept': True,
                    'profiles': existing['profiles']}]
        keys = {'keep'}
        for index, candidate in enumerate(records(position['candidates'], '候选器件', MAX_CANDIDATES)):
            key = text(candidate.get('key') or f'c{index + 1}', '候选标识')
            if key in keys:
                raise ValueError(f'候选标识重复：{key}')
            keys.add(key)
            cost = integer(candidate['cost'], '候选费用', 0, 10**9)
            changed = normalize_segment({**candidate, 'id': target})
            if changed['profiles'] == existing['profiles']:
                raise ValueError(f'候选损耗谱与原器件一致：{key}')
            options.append({'key': key, 'option': changed['label'], 'cost': cost, 'kept': False,
                            'profiles': changed['profiles']})
        slots.append({'target': target, 'label': existing['label'], 'options': options})
    total = 1
    for slot in slots:
        total *= len(slot['options'])
    if total > MAX_COMBINATIONS:
        raise ValueError(f'组合规模 {total} 超出上限 {MAX_COMBINATIONS}')
    return slots, total


def _choices(slots, picks):
    return [{'target': slot['target'], 'label': slot['label'], 'key': option['key'],
             'option': option['option'], 'cost': option['cost'], 'kept': option['kept']}
            for slot, option in zip(slots, picks)]


def _apply(portfolio, slots, picks):
    replaced = {slot['target']: option for slot, option in zip(slots, picks) if not option['kept']}
    segments = []
    for row in portfolio['segments']:
        option = replaced.get(row['id'])
        segments.append(row if option is None else
                        {'id': row['id'], 'label': option['option'], 'profiles': option['profiles']})
    return Context({**portfolio, 'segments': segments})


def _affected(context, proposed, replaced, required):
    affected = []
    for cid in sorted(context.channels):
        if cid in required:
            continue
        channel = context.channels[cid]
        if not replaced.intersection(channel['path']):
            continue
        before = calculate_both(context, channel)
        after = calculate_both(proposed, channel)
        directions = {d: {'before': before[d]['state'], 'after': after[d]['state'],
                          'prediction_before': before[d]['prediction'],
                          'prediction_after': after[d]['prediction']} for d in ('ab', 'ba')}
        old, new = worst_budget(before), worst_budget(after)
        if SEVERITY[new] > SEVERITY[old]:
            risk = 'degraded'
        elif any(row['before'] != row['after'] for row in directions.values()):
            risk = 'changed'
        else:
            risk = 'steady'
        affected.append({'channel': cid, 'before': old, 'after': new, 'risk': risk,
                         'directions': directions})
    return affected


def solve(portfolio, required, cost_limit, reserve, positions):
    cost_limit = integer(cost_limit, '总费用上限', 0, 10**9)
    reserve = integer(reserve, '验收储备', 0, 100)
    context = Context(portfolio)
    if not isinstance(required, list) or not required or len(required) > 50 \
            or any(not isinstance(cid, str) for cid in required):
        raise ValueError('必须光路必须为非空编号数组')
    if len(set(required)) != len(required):
        raise ValueError('必须光路重复')
    for cid in required:
        if cid not in context.channels:
            raise ValueError(f'未知必须光路：{cid}')
    slots, total = _slots(context, positions)
    baseline_report, baseline_violations = _required_report(context, required, reserve)
    best, nearest = None, []
    within_cost = power_ok = 0
    cheapest_power_ok = None
    cheaper_stats = {}
    for order, picks in enumerate(product(*(slot['options'] for slot in slots))):
        cost = sum(option['cost'] for option in picks)
        replacements = sum(1 for option in picks if not option['kept'])
        if all(option['kept'] for option in picks):
            proposed, report, violations = context, baseline_report, baseline_violations
        else:
            proposed = _apply(portfolio, slots, picks)
            report, violations = _required_report(proposed, required, reserve)
        over_cost = cost > cost_limit
        within_cost += 0 if over_cost else 1
        if not violations:
            power_ok += 1
            if cheapest_power_ok is None or cost < cheapest_power_ok:
                cheapest_power_ok = cost
        if not violations and not over_cost:
            key = (cost, replacements, order)
            if best is None or key < best['key']:
                best = {'key': key, 'cost': cost, 'replacements': replacements,
                        'picks': picks, 'report': report, 'context': proposed}
        cheaper_stats[(cost, bool(violations))] = cheaper_stats.get((cost, bool(violations)), 0) + 1
        rank = (len(violations), over_cost, cost, replacements, order)
        if len(nearest) < NEAREST_LIMIT or rank < nearest[-1][0]:
            nearest.append((rank, {'cost': cost, 'replacements': replacements, 'over_cost': over_cost,
                                   'choices': _choices(slots, picks), 'violations': violations}))
            nearest.sort(key=lambda item: item[0])
            del nearest[NEAREST_LIMIT:]
    if best is not None:
        picks = best['picks']
        choices = _choices(slots, picks)
        replaced = {slot['target'] for slot, option in zip(slots, picks) if not option['kept']}
        affected = _affected(context, best['context'], replaced, set(required))
        cheaper_rejected = sum(count for (cost, _), count in cheaper_stats.items()
                               if cost < best['cost'])
        revision = '选型-' + digest({'revision': portfolio['revision'], 'reserve': reserve,
                                     'choices': [(c['target'], c['key']) for c in choices]})[:24]
        return {'status': 'feasible', 'revision': revision, 'reserve': reserve,
                'cost_limit': cost_limit, 'combinations': total, 'cheaper_rejected': cheaper_rejected,
                'solution': {'cost': best['cost'], 'replacements': best['replacements'],
                             'choices': choices},
                'required': best['report'], 'baseline': baseline_report, 'affected': affected,
                'untouched': sorted(set(context.channels) - set(required)
                                    - {row['channel'] for row in affected}),
                'provisional': True, 'note': NOTE}
    blocker = 'power' if cheapest_power_ok is None else 'cost'
    return {'status': 'infeasible', 'blocker': blocker, 'reserve': reserve,
            'cost_limit': cost_limit, 'combinations': total,
            'analysis': {'within_cost': within_cost, 'power_ok': power_ok,
                         'cheapest_power_ok_cost': cheapest_power_ok},
            'nearest': [payload for _, payload in nearest],
            'provisional': True, 'note': NOTE}
