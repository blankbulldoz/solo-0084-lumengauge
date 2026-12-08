from pathlib import Path


def route_request(workspace, method, path, body):
    if method == 'GET' and path == '/api/lumen/portfolios':
        return workspace.list_portfolios()
    if method == 'POST' and path == '/api/lumen/import':
        return workspace.import_portfolio(body)
    if method == 'POST' and path == '/api/lumen/example':
        import json
        example = Path(__file__).resolve().parents[1] / 'examples' / 'commission.json'
        return workspace.import_portfolio(json.loads(example.read_text(encoding='utf-8')))
    if method == 'POST' and path == '/api/lumen/verify':
        return workspace.verify(body)
    if method == 'POST' and path == '/api/lumen/open':
        return workspace.get_portfolio(body['id'])
    if method == 'POST' and path == '/api/lumen/inspect':
        return workspace.inspect(body['id'], body['channel'], body['as_of'], body['max_skew'])
    if method == 'POST' and path == '/api/lumen/summary':
        return workspace.summary(body['id'], body['as_of'], body['max_skew'])
    if method == 'POST' and path == '/api/lumen/trial':
        mode = body.get('mode', 'conservative')
        if isinstance(body.get('inheritance'), str):
            mode = body['inheritance']
        if body.get('directional_inheritance') is True or body.get('inherit_directions') is True \
                or body.get('directional') is True or body.get('inherit') is True:
            mode = 'directional'
        return workspace.trial(body['id'], body['target'], body['candidate'],
                               body['as_of'], body['max_skew'], mode)
    if method == 'POST' and path == '/api/lumen/receipt':
        return workspace.issue(body['id'], body['as_of'], body['max_skew'])
    raise LookupError('接口不存在')
