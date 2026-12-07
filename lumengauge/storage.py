import sqlite3
from contextlib import contextmanager
from pathlib import Path
import json
from .identity import canonical, digest


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS portfolios (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, body TEXT NOT NULL)')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()

    def put(self, kind, body):
        table = self.table(kind)
        identity = digest(body) if kind == 'portfolios' else body['digest']
        with self.connect() as db:
            db.execute(f'INSERT OR IGNORE INTO {table}(id, body) VALUES (?, ?)', (identity, canonical(body)))
        return identity

    def get(self, kind, identity):
        table = self.table(kind)
        with self.connect() as db:
            row = db.execute(f'SELECT body FROM {table} WHERE id=?', (identity,)).fetchone()
        if row is None:
            raise ValueError('记录不存在')
        return json.loads(row[0])

    def list(self, kind):
        table = self.table(kind)
        with self.connect() as db:
            return [(key, json.loads(body)) for key, body in db.execute(f'SELECT id,body FROM {table} ORDER BY id')]

    @staticmethod
    def table(kind):
        if kind not in ('portfolios', 'receipts'):
            raise ValueError('未知记录类型')
        return kind
