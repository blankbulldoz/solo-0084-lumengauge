from .directions import calculate_both
from .pairing import select
from .evidence import evaluate
from .qualification import qualify


def inspect(context, channel_id, as_of, max_skew):
    channel = context.channel(channel_id)
    budgets = calculate_both(context, channel)
    pair = select(context.portfolio, channel, max_skew, as_of)
    evidence = evaluate(budgets, pair)
    return {'channel': channel_id, 'as_of': as_of, 'max_skew': max_skew,
            'budget': budgets, 'pair': pair, 'evidence': evidence, 'qualification': qualify(budgets, evidence)}
