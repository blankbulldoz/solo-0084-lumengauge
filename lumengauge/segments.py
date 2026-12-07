from .values import text, records, unique, integer
from .intervals import bounds


def normalize(row):
    profiles = []
    for profile in records(row['profiles'], '损耗谱', 40):
        profiles.append({'nm': integer(profile['nm'], '波长', 800, 1800),
                         'ab': bounds(profile['ab'], '正向损耗', 0, 500),
                         'ba': bounds(profile['ba'], '反向损耗', 0, 500)})
    unique(profiles, 'nm', '波长')
    if not profiles:
        raise ValueError('器件必须有损耗谱')
    return {'id': text(row['id'], '器件编号'), 'label': text(row['label'], '器件名称'),
            'profiles': sorted(profiles, key=lambda p: p['nm'])}


def profile(segment, nm, direction):
    for row in segment['profiles']:
        if row['nm'] == nm:
            return row[direction]
    return None
