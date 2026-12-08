from .identity import digest
from .portfolio import normalize
from .batch import summarize
from .pairing import policy, DEFAULT_MODE, DEFAULT_FRESHNESS, DEFAULT_MAX_ERROR


def _is_legacy(rule):
    return (rule['mode'] == DEFAULT_MODE and rule['freshness'] == DEFAULT_FRESHNESS
            and rule['max_error'] == DEFAULT_MAX_ERROR)


def issue(portfolio, as_of, max_skew, rule=None):
    rule = policy(**(rule or {}))
    report = summarize(portfolio, as_of, max_skew, rule)
    if _is_legacy(rule):
        body = {'version': 1, 'portfolio': portfolio, 'as_of': as_of, 'max_skew': max_skew,
                'report': report}
    else:
        body = {'version': 2, 'portfolio': portfolio, 'as_of': as_of, 'max_skew': max_skew,
                'mode': rule['mode'], 'freshness': rule['freshness'], 'max_error': rule['max_error'],
                'report': report}
    return {'body': body, 'digest': digest(body)}


def verify(receipt):
    if not isinstance(receipt, dict) or not isinstance(receipt.get('body'), dict):
        raise ValueError('交接件结构无效')
    body = receipt['body']
    version = body.get('version')
    if version not in (1, 2) or digest(body) != receipt.get('digest'):
        raise ValueError('交接件版本或摘要不匹配')
    rule = {'mode': body.get('mode', DEFAULT_MODE),
            'freshness': body.get('freshness', DEFAULT_FRESHNESS),
            'max_error': body.get('max_error', DEFAULT_MAX_ERROR)}
    regenerated = issue(normalize(body['portfolio']), body['as_of'], body['max_skew'], rule)
    if regenerated != receipt:
        raise ValueError('交接件与独立复算结果不一致')
    return regenerated
