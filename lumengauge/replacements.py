from copy import deepcopy
from .segments import normalize
from .identity import digest


def apply(portfolio, target, candidate):
    existing = next((s for s in portfolio['segments'] if s['id'] == target), None)
    if existing is None:
        raise ValueError('未知替换器件')
    if not isinstance(candidate, dict):
        raise ValueError('替换配置必须为对象')
    changed = normalize({**candidate, 'id': target})
    proposal = deepcopy(portfolio)
    if changed == existing:
        raise ValueError('替换参数没有变化')
    proposal['segments'] = [changed if s['id'] == target else s for s in proposal['segments']]
    proposal['revision'] = '演练-' + digest({'revision': portfolio['revision'], 'segment': changed, 'target': target})[:24]
    return proposal
