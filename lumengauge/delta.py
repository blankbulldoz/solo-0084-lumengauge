def compare(before, after):
    result = {}
    for direction in ('ab', 'ba'):
        old, new = before['budget'][direction], after['budget'][direction]
        changes = None
        if old['prediction'] is not None and new['prediction'] is not None:
            changes = [new['prediction'][i] - old['prediction'][i] for i in (0, 1)]
        result[direction] = {'old_state': old['state'], 'new_state': new['state'], 'power_change': changes}
    return {'directions': result, 'old_qualification': before['qualification']['state'],
            'new_qualification': after['qualification']['state'], 'observations_invalidated':
            before['pair']['state'] == 'paired' and after['pair']['state'] != 'paired'}
