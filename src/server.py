"""HTTP-сервер «Список покупок»: тонкий адаптер над ядром из main.py.

Запуск: python src/server.py [порт]    (по умолчанию 8000)
Страница: http://127.0.0.1:8000/
API:
  POST /api/split      тело {"recipes": ["…", …], "convert": false} -> {result} или {error}
  POST /api/validate   тело {"recipes": ["…", …]} -> {ok: true} или {error}
  POST /api/export     тело {"recipes": ["…", …], "convert": false} -> .txt файл
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from main import parse_recipe, run, use_utf8_output

INDEX = Path(__file__).resolve().parent / 'index.html'
ERROR_PREFIX = 'Ошибка: '


class Handler(BaseHTTPRequestHandler):
    """GET / — страница, POST /api/* — JSON API."""

    def do_GET(self):
        if self.path in ('/', '/index.html'):
            body = INDEX.read_bytes()
            self._send(200, 'text/html; charset=utf-8', body)
        else:
            self._json(404, {'error': 'not found'})

    def do_POST(self):
        if self.path == '/api/split':
            self._handle_split()
        elif self.path == '/api/validate':
            self._handle_validate()
        elif self.path == '/api/export':
            self._handle_export()
        else:
            self._json(404, {'error': 'not found'})

    def _read_json(self):
        try:
            length = int(self.headers.get('Content-Length') or 0)
            return json.loads(self.rfile.read(length) or b'{}')
        except (ValueError, TypeError):
            return None

    def _handle_split(self):
        payload = self._read_json()
        if payload is None:
            return self._json(400, {'error': 'нужно JSON-тело вида {"recipes": ["…"]}'})

        recipes = payload.get('recipes')
        convert = bool(payload.get('convert', False))

        if not isinstance(recipes, list) or not all(isinstance(r, str) for r in recipes):
            return self._json(400, {'error': 'recipes должен быть списком строк'})

        code, text = run(recipes, convert=convert)
        if code:
            message = text[len(ERROR_PREFIX):] if text.startswith(ERROR_PREFIX) else text
            return self._json(400, {'error': message})
        self._json(200, {'result': text})

    def _handle_validate(self):
        payload = self._read_json()
        if payload is None:
            return self._json(400, {'error': 'нужно JSON-тело'})

        recipes = payload.get('recipes')
        if not isinstance(recipes, list) or not all(isinstance(r, str) for r in recipes):
            return self._json(400, {'error': 'recipes должен быть списком строк'})

        for r in recipes:
            if not r.strip():
                continue
            try:
                parse_recipe(r)
            except Exception as e:
                return self._json(200, {'ok': False, 'error': str(e)})
        return self._json(200, {'ok': True})

    def _handle_export(self):
        payload = self._read_json()
        if payload is None:
            return self._json(400, {'error': 'нужно JSON-тело'})

        recipes = payload.get('recipes')
        convert = bool(payload.get('convert', False))

        if not isinstance(recipes, list) or not all(isinstance(r, str) for r in recipes):
            return self._json(400, {'error': 'recipes должен быть списком строк'})

        code, text = run(recipes, convert=convert)
        if code:
            message = text[len(ERROR_PREFIX):] if text.startswith(ERROR_PREFIX) else text
            return self._json(400, {'error': message})

        self.send_response(200)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Disposition', 'attachment; filename="spisok-pokupok.txt"')
        self.send_header('Content-Length', str(len(text.encode('utf-8'))))
        self.end_headers()
        self.wfile.write(text.encode('utf-8'))

    def _json(self, status, obj):
        self._send(status, 'application/json; charset=utf-8',
                   json.dumps(obj, ensure_ascii=False).encode('utf-8'))

    def _send(self, status, content_type, body):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


def serve(port=8000):
    use_utf8_output()
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    actual = server.server_address[1]
    print(f'Сервер запущен: http://127.0.0.1:{actual}   (остановить — Ctrl+C)', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('Сервер остановлен')
    finally:
        server.server_close()


if __name__ == '__main__':
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
