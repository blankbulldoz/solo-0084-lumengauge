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
    if method == 'POST' and path == '/api/lumen/infer-demo':
        import json
        demo = Path(__file__).resolve().parents[1] / 'examples' / 'inference-demo.json'
        return workspace.import_portfolio(json.loads(demo.read_text(encoding='utf-8')))
    if method == 'POST' and path == '/api/lumen/verify':
        return workspace.verify(body)
    if method == 'POST' and path == '/api/lumen/open':
        return workspace.get_portfolio(body['id'])
    if method == 'POST' and path == '/api/lumen/inspect':
        return workspace.inspect(body['id'], body['channel'], body['as_of'], body['max_skew'])
    if method == 'POST' and path == '/api/lumen/summary':
        return workspace.summary(body['id'], body['as_of'], body['max_skew'])
    if method == 'POST' and path == '/api/lumen/trial':
        return workspace.trial(body['id'], body['target'], body['candidate'], body['as_of'], body['max_skew'])
    if method == 'POST' and path == '/api/lumen/infer':
        return workspace.infer(body['id'], body['target'], body['nm'], body['direction'],
                               body['as_of'], body['max_skew'])
    if method == 'POST' and path == '/api/lumen/receipt':
        return workspace.issue(body['id'], body['as_of'], body['max_skew'])
    raise LookupError('接口不存在')
