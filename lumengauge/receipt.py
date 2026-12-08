from .identity import digest
from .portfolio import normalize
from .batch import summarize


def issue(portfolio, as_of, max_skew):
    body = {'version': 1, 'portfolio': portfolio, 'as_of': as_of, 'max_skew': max_skew,
            'report': summarize(portfolio, as_of, max_skew)}
    return seal(body)


def seal(body):
    return {'body': body, 'digest': digest(body)}


def verify(receipt):
    if not isinstance(receipt, dict) or not isinstance(receipt.get('body'), dict):
        raise ValueError('交接件结构无效')
    body = receipt['body']
    if body.get('version') not in (1, 2) or digest(body) != receipt.get('digest'):
        raise ValueError('交接件版本或摘要不匹配')
    if body['version'] == 2:
        from .confluence import regenerate
        regenerated = regenerate(body)
    else:
        regenerated = issue(normalize(body['portfolio']), body['as_of'], body['max_skew'])
    if regenerated != receipt:
        raise ValueError('交接件与独立复算结果不一致')
    return regenerated
