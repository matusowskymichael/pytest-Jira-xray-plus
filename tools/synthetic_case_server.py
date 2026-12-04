"""Loopback-only synthetic Jira/Xray fixture for tests and installed tutorial checks."""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


@contextmanager
def synthetic_server():
    state = {'issues': {}, 'imports': [], 'creates': 0, 'requests': []}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, data, status=200):
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def do_GET(self):
            from urllib.parse import parse_qs, urlsplit

            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query)
            path = parsed.path
            state['requests'].append(('GET', path))
            if path == '/rest/api/2/project/DEMO':
                self.reply({'key': 'DEMO'})
            elif path == '/rest/api/2/issue/DEMO-1':
                self.reply({'key': 'DEMO-1', 'fields': {'project': {'key': 'DEMO'}, 'issuetype': {'id': '101'}}})
            elif path == '/rest/api/2/mypermissions':
                self.reply(
                    {'permissions': {name: {'havePermission': True} for name in query['permissions'][0].split(',')}}
                )
            elif path.startswith('/rest/api/2/issue/createmeta/'):
                fields = ['project', 'issuetype', 'summary', 'labels', 'customfield_10', 'customfield_11']
                self.reply(
                    {
                        'startAt': 0,
                        'isLast': True,
                        'values': [
                            {'fieldId': name, 'required': True, 'allowedValues': [{'value': 'Generic'}]}
                            for name in fields
                        ],
                    }
                )
            elif path == '/rest/api/2/search':
                label = query['jql'][0].split('labels = "')[1].rstrip('"')
                found = [{'key': key} for key, fields in state['issues'].items() if label in fields['labels']]
                self.reply({'issues': found, 'total': len(found)})
            elif path.startswith('/rest/api/2/issue/'):
                key = path.rsplit('/', 1)[1]
                self.reply({'key': key, 'fields': state['issues'][key]})
            else:
                self.reply({}, 404)

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            state['requests'].append(('POST', self.path))
            if self.path == '/rest/api/2/issue':
                state['creates'] += 1
                if state.get('fail_second_create') and state['creates'] == 2:
                    self.reply({'error': 'synthetic failure'}, 500)
                    return
                key = f'DEMO-{100 + state["creates"]}'
                state['issues'][key] = data['fields']
                self.reply({'key': key}, 201)
            elif self.path == '/rest/raven/2.0/import/execution':
                state['imports'].append(data)
                self.reply({'testExecIssue': {'key': data['testExecutionKey']}})
            else:
                self.reply({}, 404)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f'http://127.0.0.1:{server.server_port}'
    try:
        yield base_url, state
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
