from collections import defaultdict
from .values import integer


def select(portfolio, channel, max_skew, as_of):
    max_skew = integer(max_skew, '允许时间差', 0, 3600)
    as_of = integer(as_of, '观察截止', 0, 10**9)
    groups = defaultdict(lambda: {'a': [], 'b': []})
    for row in portfolio['readings']:
        if row['channel'] != channel['id'] or row['tick'] > as_of or row['revision'] != portfolio['revision']:
            continue
        groups[row['session']][row['endpoint']].append(row)
    latest = None
    for session, ends in groups.items():
        for a in ends['a']:
            for b in ends['b']:
                skew = abs(a['tick'] - b['tick'])
                if skew > max_skew:
                    continue
                rank = (-min(a['tick'], b['tick']), -max(a['tick'], b['tick']), skew, session, a['id'], b['id'])
                if latest is None or rank < latest[0]:
                    latest = (rank, session, a, b, skew)
    if latest is None:
        return {'state': 'unpaired', 'sessions': sorted(groups)}
    _, session, a, b, skew = latest
    return {'state': 'paired', 'session': session, 'a': a, 'b': b, 'skew': skew}
