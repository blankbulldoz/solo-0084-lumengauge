from .context import Context
from .inspection import inspect
from .replacements import apply
from .delta import compare
from .values import integer


def conduct(portfolio, target, candidate, as_of, max_skew):
    integer(as_of, '观察截止', 0, 10**9)
    integer(max_skew, '允许时间差', 0, 3600)
    proposed = apply(portfolio, target, candidate)
    old, new = Context(portfolio), Context(proposed)
    affected = [c['id'] for c in portfolio['channels'] if target in c['path']]
    results = []
    for cid in affected:
        before = inspect(old, cid, as_of, max_skew)
        after = inspect(new, cid, as_of, max_skew)
        results.append({'channel': cid, 'before': before, 'after': after, 'delta': compare(before, after)})
    return {'target': target, 'revision': proposed['revision'], 'affected': results,
            'untouched': sorted(set(old.channels) - set(affected))}
