from .measurement import reconcile


def evaluate(budgets, pair):
    if pair['state'] != 'paired':
        return {'state': 'missing', 'directions': {}}
    directions = {'ab': reconcile(budgets['ab'], pair['b']), 'ba': reconcile(budgets['ba'], pair['a'])}
    states = {x['state'] for x in directions.values()}
    if states == {'consistent'}:
        status = 'consistent'
    elif 'outside' in states or 'deviation' in states:
        status = 'conflict'
    else:
        status = 'incomplete'
    return {'state': status, 'directions': directions}
