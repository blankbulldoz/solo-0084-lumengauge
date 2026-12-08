from .directions import worst_budget

# 合同（README「验算与验收」）：任何方向波长不配、预测部分或完全超出接收窗口，
# 或者实测冲突，验收为不通过。该判断是逐方向的存在性谓词，不能只对双向折叠
# 后的单个“最坏标签”判断——worst_budget 的折叠次序里 unknown 先于
# outside/partial，若另一方向硬越界而本方向缺谱，折叠标签会是 unknown，
# 从而掩盖应当 reject 的方向（独立验证套件 PREC-001 反例锁定）。
HARD_REJECT_BUDGET_STATES = ('wavelength', 'outside', 'partial')


def qualify(budgets, evidence):
    budget = worst_budget(budgets)
    observed = evidence['state']
    any_hard_budget = any(row['state'] in HARD_REJECT_BUDGET_STATES
                          for row in budgets.values())
    if any_hard_budget or observed == 'conflict':
        state = 'reject'
    elif budget != 'ready' or observed != 'consistent':
        state = 'review'
    else:
        state = 'accept'
    return {'state': state, 'budget': budget, 'evidence': observed}
