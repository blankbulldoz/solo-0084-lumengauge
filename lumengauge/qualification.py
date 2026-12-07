from .directions import worst_budget


def qualify(budgets, evidence):
    budget = worst_budget(budgets)
    observed = evidence['state']
    if budget in ('wavelength', 'outside', 'partial') or observed == 'conflict':
        state = 'reject'
    elif budget != 'ready' or observed != 'consistent':
        state = 'review'
    else:
        state = 'accept'
    return {'state': state, 'budget': budget, 'evidence': observed}
