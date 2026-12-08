from .portfolio import normalize
from .context import Context
from .inspection import inspect
from .batch import summarize
from .trial import conduct
from .receipt import issue, verify
from .pairing import policy, DEFAULT_FRESHNESS, DEFAULT_MAX_ERROR


class Workspace:
    def __init__(self, store):
        self.store = store

    def import_portfolio(self, body):
        data = normalize(body)
        return {'id': self.store.put('portfolios', data), 'portfolio': data}

    def get_portfolio(self, identity):
        return self.store.get('portfolios', identity)

    def list_portfolios(self):
        return [{'id': key, 'name': body['name'], 'revision': body['revision'], 'channels': len(body['channels'])}
                for key, body in self.store.list('portfolios')]

    @staticmethod
    def rule(body):
        return policy(**{'mode': body.get('mode', 'time'),
                         'freshness': body.get('freshness', DEFAULT_FRESHNESS),
                         'max_error': body.get('max_error', DEFAULT_MAX_ERROR)})

    def inspect(self, identity, channel, as_of, max_skew, rule=None):
        return inspect(Context(self.get_portfolio(identity)), channel, as_of, max_skew, rule)

    def summary(self, identity, as_of, max_skew, rule=None):
        return summarize(self.get_portfolio(identity), as_of, max_skew, rule)

    def trial(self, identity, target, candidate, as_of, max_skew, rule=None):
        return conduct(self.get_portfolio(identity), target, candidate, as_of, max_skew, rule)

    def issue(self, identity, as_of, max_skew, rule=None):
        result = issue(self.get_portfolio(identity), as_of, max_skew, rule)
        self.store.put('receipts', result)
        return result

    def verify(self, receipt):
        result = verify(receipt)
        self.store.put('receipts', result)
        return result
