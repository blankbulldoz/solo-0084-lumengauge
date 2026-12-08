from .context import Context
from .inspection import inspect
from collections import Counter
from .values import integer
from .pairing import policy


def summarize(portfolio, as_of, max_skew, rule=None):
    integer(as_of, '观察截止', 0, 10**9)
    integer(max_skew, '允许时间差', 0, 3600)
    rule = policy(**(rule or {}))
    context = Context(portfolio)
    results = [inspect(context, key, as_of, max_skew, rule) for key in sorted(context.channels)]
    counts = Counter(row['qualification']['state'] for row in results)
    return {'mode': rule['mode'], 'freshness': rule['freshness'], 'max_error': rule['max_error'],
            'results': results, 'counts': {state: counts[state] for state in ('accept', 'review', 'reject')}}
