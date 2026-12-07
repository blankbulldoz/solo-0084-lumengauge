from .intervals import containment, intersect


def reconcile(budget, reading):
    observed = [reading['power'] - reading['error'], reading['power'] + reading['error']]
    result = {'reading': reading['id'], 'observed': observed, 'prediction': budget['prediction']}
    if reading['nm'] != budget['nm']:
        return {**result, 'state': 'wrong_wave'}
    if budget['prediction'] is None:
        return {**result, 'state': 'unresolved'}
    relation = containment(budget['rx'], observed)
    if relation == 'outside':
        return {**result, 'state': 'outside'}
    if relation == 'overlap':
        return {**result, 'state': 'uncertain'}
    shared = intersect(budget['prediction'], observed)
    return {**result, 'state': 'consistent' if shared is not None else 'deviation', 'intersection': shared}
