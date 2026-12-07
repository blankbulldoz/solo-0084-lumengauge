from .intervals import containment


def evaluate(prediction, receiver, reserve):
    lower = prediction[0] - receiver[0]
    upper = receiver[1] - prediction[1]
    relation = containment(receiver, prediction)
    if relation == 'outside':
        state = 'outside'
    elif min(lower, upper) < 0:
        state = 'partial'
    elif min(lower, upper) < reserve:
        state = 'thin'
    else:
        state = 'ready'
    return {'state': state, 'low_margin': lower, 'high_margin': upper, 'reserve': reserve}
