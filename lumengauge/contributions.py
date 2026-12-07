from .segments import profile
from .intervals import add


def loss_trace(context, channel, direction, nm):
    sequence = channel['path'] if direction == 'ab' else reversed(channel['path'])
    result, total, missing = [], [0, 0], []
    for key in sequence:
        segment = context.segments[key]
        loss = profile(segment, nm, direction)
        if loss is None:
            missing.append(key)
        else:
            total = add(total, loss)
        result.append({'id': key, 'label': segment['label'], 'loss': loss,
                       'cumulative': None if missing else total.copy()})
    return {'entries': result, 'missing': missing, 'total': None if missing else total}
