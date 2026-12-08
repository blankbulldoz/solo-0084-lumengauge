from .directions import calculate_both
from .pairing import select, policy
from .evidence import evaluate
from .qualification import qualify


def inspect(context, channel_id, as_of, max_skew, rule=None):
    rule = policy(**(rule or {}))
    channel = context.channel(channel_id)
    budgets = calculate_both(context, channel)
    pair = select(context.portfolio, channel, max_skew, as_of, budgets=budgets, rule=rule)
    evidence = evaluate(budgets, pair)
    return {'channel': channel_id, 'as_of': as_of, 'max_skew': max_skew,
            'mode': rule['mode'], 'freshness': rule['freshness'], 'max_error': rule['max_error'],
            'budget': budgets, 'pair': pair, 'evidence': evidence,
            'qualification': qualify(budgets, evidence)}
