from collections import defaultdict
from .values import integer

DEFAULT_MODE = 'time'
DEFAULT_FRESHNESS = 10**9
DEFAULT_MAX_ERROR = 100
MODES = ('time', 'evidence')

# 读数自身的落选理由（与配对结构无关）
READING_REASONS = ('wrong_wave', 'error_over', 'stale')
# 测量组结构层面的落选理由
SESSION_REASONS = ('single_end', 'skew_over')


def policy(mode=DEFAULT_MODE, freshness=DEFAULT_FRESHNESS, max_error=DEFAULT_MAX_ERROR):
    """规范化复核策略：模式、现场读数新鲜期、可接受仪表误差界。"""
    if mode not in MODES:
        raise ValueError('复核模式必须为 time（时间优先）或 evidence（证据优先）')
    freshness = integer(freshness, '现场读数新鲜期', 0, 10**9)
    max_error = integer(max_error, '可接受仪表误差界', 0, 100)
    return {'mode': mode, 'freshness': freshness, 'max_error': max_error}


def _candidate_rank(session, a, b, skew):
    return (-min(a['tick'], b['tick']), -max(a['tick'], b['tick']), skew, session, a['id'], b['id'])


def _reading_reasons(reading, target_nm, as_of, rule):
    reasons = []
    if reading['nm'] != target_nm:
        reasons.append('wrong_wave')
    if reading['error'] > rule['max_error']:
        reasons.append('error_over')
    if as_of - reading['tick'] > rule['freshness']:
        reasons.append('stale')
    return reasons


def _evidence_select(groups, as_of, max_skew, budgets, rule):
    """证据优先：只在同配置、同光路、同组、截止时刻与允许时差内挑选，
    优先双端波长正确且误差合格、仍在新鲜期内的完整配对，不跨组拼对。"""
    target_nm = {'a': budgets['ba']['nm'], 'b': budgets['ab']['nm']}
    candidates, session_reports = [], []
    observations = {}

    def reading_view(row):
        reasons = _reading_reasons(row, target_nm[row['endpoint']], as_of, rule)
        view = {key: row[key] for key in ('id', 'channel', 'endpoint', 'session', 'revision',
                                          'nm', 'tick', 'power', 'error')}
        view.update({'valid': not reasons, 'reasons': reasons, 'session_reason': None,
                     'usable': False})
        observations[row['id']] = view
        return view

    for session in sorted(groups):
        ends = groups[session]
        for row in ends['a'] + ends['b']:
            reading_view(row)
        structural = []
        if not ends['a'] or not ends['b']:
            structural.append('single_end')
        session_reports.append({'session': session,
                                'endpoints': sorted([row['endpoint'] for row in ends['a'] + ends['b']]),
                                'reasons': structural})

    for session, ends in groups.items():
        for a in ends['a']:
            for b in ends['b']:
                skew = abs(a['tick'] - b['tick'])
                if skew > max_skew:
                    report = next(row for row in session_reports if row['session'] == session)
                    if 'skew_over' not in report['reasons']:
                        report['reasons'].append('skew_over')
                    continue
                reasons = {a['endpoint']: observations[a['id']]['reasons'],
                           b['endpoint']: observations[b['id']]['reasons']}
                candidates.append({'rank': _candidate_rank(session, a, b, skew), 'session': session,
                                   'a': a, 'b': b, 'skew': skew,
                                   'eligible': not reasons['a'] and not reasons['b'], 'reasons': reasons})
    candidates.sort(key=lambda item: item['rank'])

    for report in session_reports:
        for row in groups[report['session']]['a'] + groups[report['session']]['b']:
            observations[row['id']]['session_reason'] = report['reasons'][0] if report['reasons'] else None

    chosen = next((item for item in candidates if item['eligible']), None)
    base = {'mode': 'evidence', 'freshness': rule['freshness'], 'max_error': rule['max_error'],
            'sessions': session_reports,
            'candidates': [{key: item[key] for key in ('session', 'a', 'b', 'skew', 'eligible', 'reasons')}
                           for item in candidates],
            'observations': [observations[key] for key in sorted(observations)]}
    if chosen is None:
        return {'state': 'unpaired', **base}
    for endpoint in ('a', 'b'):
        observations[chosen[endpoint]['id']]['usable'] = True
    return {'state': 'paired', 'session': chosen['session'], 'a': chosen['a'], 'b': chosen['b'],
            'skew': chosen['skew'], 'eligible': True, **base}


def select(portfolio, channel, max_skew, as_of, budgets=None, rule=None):
    max_skew = integer(max_skew, '允许时间差', 0, 3600)
    as_of = integer(as_of, '观察截止', 0, 10**9)
    rule = policy(**(rule or {}))
    groups = defaultdict(lambda: {'a': [], 'b': []})
    for row in portfolio['readings']:
        if row['channel'] != channel['id'] or row['tick'] > as_of or row['revision'] != portfolio['revision']:
            continue
        groups[row['session']][row['endpoint']].append(row)
    if rule['mode'] == 'evidence':
        if budgets is None:
            raise ValueError('证据优先模式需要双向预算以核对读数波长')
        return _evidence_select(groups, as_of, max_skew, budgets, rule)
    latest = None
    for session, ends in groups.items():
        for a in ends['a']:
            for b in ends['b']:
                skew = abs(a['tick'] - b['tick'])
                if skew > max_skew:
                    continue
                rank = _candidate_rank(session, a, b, skew)
                if latest is None or rank < latest[0]:
                    latest = (rank, session, a, b, skew)
    if latest is None:
        return {'state': 'unpaired', 'sessions': sorted(groups)}
    _, session, a, b, skew = latest
    return {'state': 'paired', 'session': session, 'a': a, 'b': b, 'skew': skew}
