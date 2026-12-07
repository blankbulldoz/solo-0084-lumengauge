from .budget import calculate


def calculate_both(context, channel):
    return {direction: calculate(context, channel, direction) for direction in ('ab', 'ba')}


def worst_budget(budgets):
    states = [row['state'] for row in budgets.values()]
    for state in ('wavelength', 'unknown', 'outside', 'partial', 'thin'):
        if state in states:
            return state
    return 'ready'
