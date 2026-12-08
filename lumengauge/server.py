import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from .http_routes import route_request
from .storage import Store
from .service import Workspace

WEB = Path(__file__).resolve().parents[1] / 'web'
ASSETS = {'/': ('index.html', 'text/html'), '/styles.css': ('styles.css', 'text/css'),
          **{f'/{name}.js': (f'{name}.js', 'text/javascript')
             for name in ('app', 'api', 'controls', 'views', 'format', 'trial', 'receipt', 'field')}}


def handler(workspace):
    class Handler(BaseHTTPRequestHandler):
        def send_bytes(self, status, mime, data):
            self.send_response(status)
            self.send_header('Content-Type', mime + '; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)

        def json(self, status, value):
            self.send_bytes(status, 'application/json', json.dumps(value, ensure_ascii=False).encode())

        def handle_request(self, method):
            path = urlsplit(self.path).path
            if method == 'GET' and path in ASSETS:
                filename, mime = ASSETS[path]
                self.send_bytes(200, mime, (WEB / filename).read_bytes())
                return
            try:
                body = {}
                if method == 'POST':
                    length = int(self.headers.get('Content-Length', '0'))
                    if not 0 < length <= 2_000_000:
                        raise ValueError('请求体大小无效')
                    body = json.loads(self.rfile.read(length))
                self.json(200, route_request(workspace, method, path, body))
            except (ValueError, KeyError, TypeError, UnicodeError) as exc:
                self.json(400, {'error': f'输入无效：{exc}'})
            except LookupError as exc:
                self.json(404, {'error': str(exc)})

        def do_GET(self):
            self.handle_request('GET')

        def do_POST(self):
            self.handle_request('POST')
    return Handler


def main():
    parser = argparse.ArgumentParser(description='光尺本地工作台')
    parser.add_argument('--port', type=int, default=8764)
    parser.add_argument('--data', default='var/lumengauge.sqlite')
    options = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', options.port), handler(Workspace(Store(options.data))))
    print(f'光尺：http://127.0.0.1:{options.port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == '__main__':
    main()
