from .portfolio import normalize
from .context import Context
from .inspection import inspect
from .batch import summarize
from .trial import conduct
from .receipt import issue, verify
from .fieldplan import build
from .fielddemo import demonstrate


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

    def inspect(self, identity, channel, as_of, max_skew):
        return inspect(Context(self.get_portfolio(identity)), channel, as_of, max_skew)

    def summary(self, identity, as_of, max_skew):
        return summarize(self.get_portfolio(identity), as_of, max_skew)

    def trial(self, identity, target, candidate, as_of, max_skew):
        return conduct(self.get_portfolio(identity), target, candidate, as_of, max_skew)

    def issue(self, identity, as_of, max_skew):
        result = issue(self.get_portfolio(identity), as_of, max_skew)
        self.store.put('receipts', result)
        return result

    def verify(self, receipt):
        result = verify(receipt)
        self.store.put('receipts', result)
        return result

    def field_plan(self, identity, plan):
        return build(self.get_portfolio(identity), plan)

    def field_demo(self, identity):
        return demonstrate(self.get_portfolio(identity))
