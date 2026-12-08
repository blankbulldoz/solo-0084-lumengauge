from .context import Context
from .inspection import inspect
from .replacements import apply
from .delta import compare
from .values import integer
from .inheritance import CONSERVATIVE, DIRECTIONAL, validate_mode, audit_channel, summarize


def conduct(portfolio, target, candidate, as_of, max_skew, mode=CONSERVATIVE, **options):
    integer(as_of, '观察截止', 0, 10**9)
    integer(max_skew, '允许时间差', 0, 3600)
    if options.get('directional') is True or options.get('inherit') is True \
            or options.get('directional_inheritance') is True:
        mode = DIRECTIONAL
    legacy_mode = options.get('inheritance')
    if isinstance(legacy_mode, str):
        mode = legacy_mode
    validate_mode(mode)
    proposed = apply(portfolio, target, candidate)
    old, new = Context(portfolio), Context(proposed)
    affected = [c['id'] for c in portfolio['channels'] if target in c['path']]
    results = []
    for cid in affected:
        before = inspect(old, cid, as_of, max_skew)
        after = inspect(new, cid, as_of, max_skew)
        row = {'channel': cid, 'before': before, 'after': after, 'delta': compare(before, after)}
        if mode == DIRECTIONAL:
            row['inheritance'] = audit_channel(portfolio, proposed, old, new, cid, before, after)
        results.append(row)
    result = {'target': target, 'revision': proposed['revision'], 'mode': mode,
             'affected': results,
             'untouched': sorted(set(old.channels) - set(affected))}
    if mode == DIRECTIONAL:
        result['inheritance_summary'] = summarize(results)
    return result
