from .context import Context
from .inspection import inspect
from collections import Counter
from .values import integer


def summarize(portfolio, as_of, max_skew):
    integer(as_of, '观察截止', 0, 10**9)
    integer(max_skew, '允许时间差', 0, 3600)
    context = Context(portfolio)
    results = [inspect(context, key, as_of, max_skew) for key in sorted(context.channels)]
    counts = Counter(row['qualification']['state'] for row in results)
    return {'results': results, 'counts': {state: counts[state] for state in ('accept', 'review', 'reject')}}
