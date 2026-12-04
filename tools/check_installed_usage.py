"""Run README commands against an installed distribution, with synthetic online checks."""

import email.parser
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from synthetic_case_server import synthetic_server

root = Path(__file__).resolve().parents[1]
readme = (root / 'README.md').read_text()
python = str(Path(sys.argv[1]).absolute())
env = {k: v for k, v in os.environ.items() if not k.startswith(('PYTEST', 'XRAY_', 'PYTHONPATH'))}
events = re.findall(r'<!-- (tutorial|run|config):(\w+) -->\s*```\w+\n(.*?)```', readme, re.S)
assert events
blocked = """import requests

def blocked(*args, **kwargs):
    raise AssertionError('Offline tutorial must never use HTTP')
requests.sessions.Session.request = blocked
"""

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    (path / 'conftest.py').write_text(blocked)
    seen = []
    for kind, name, content in events:
        if kind == 'tutorial':
            (path / 'test_example.py').write_text(content)
            continue
        if kind == 'config':
            json.loads(content)
            (path / 'case-config.json').write_text(content)
            continue
        args = shlex.split(content)
        assert args[:3] in (['python', '-m', 'pytest'], ['python', '-m', 'json.tool'])
        result = subprocess.run([python, *args[1:]], cwd=path, env=env, capture_output=True, text=True, timeout=90)
        assert result.returncode == (1 if name == 'failure' else 0), result.stdout + result.stderr
        seen.append(name)
        if name == 'manual_export':
            manual = json.loads((path / 'results.json').read_text())
            assert [(test['testKey'], test['status']) for test in manual['tests']] == [('DEMO-101', 'PASS')]
        plan = next((arg.split('=', 1)[1] for arg in args if arg.startswith('--xray-case-plan=')), None)
        if plan:
            data = json.loads((path / plan).read_text())
            cases = data['cases']
            assert len(cases) == (1 if name in {'selection', 'singleton'} else 2)
            assert len({case['identity'] for case in cases}) == len(cases)
            assert {case['status'] for case in cases} == (
                {'PASS', 'FAIL'} if name == 'failure' else {'NOT_RUN'} if name == 'collect_plan' else {'PASS'}
            )
            assert all(secret not in json.dumps(data) for secret in ['one-plus-one', 'two-plus-one', 'test_add_one'])
    assert seen == [
        'basic',
        'plan',
        'inspect_plan',
        'collect_plan',
        'singleton',
        'inspect_singleton',
        'audit',
        'inspect_audit',
        'values',
        'failure',
        'parallel',
        'selection',
        'manual_export',
    ], seen
    print(f'PASS: all {len(seen)} documented offline commands; HTTP blocked')
    # Separate synthetic online protocol proof through the installed entry point.
    (path / 'conftest.py').write_text('')
    passing = next(content for kind, name, content in events if kind == 'tutorial' and name == 'passing')
    failing = next(content for kind, name, content in events if kind == 'tutorial' and name == 'failing')
    (path / 'test_example.py').write_text(passing)
    selected_identity = json.loads((path / 'singleton.json').read_text())['cases'][0]['identity']
    with synthetic_server() as (base_url, state):
        online_env = {**env, 'XRAY_API_BASE_URL': base_url, 'XRAY_API_KEY': 'synthetic-only'}
        command = [
            python,
            '-m',
            'pytest',
            '-q',
            '--xray-case-config=case-config.json',
            '--xray-case-map=case-map.json',
            '--jira-xray',
            '--api-key-auth',
            '--execution=DEMO-1',
        ]
        confirmed = None
        for iteration in range(3):
            extra = ['--xray-create-tests', '--xray-single-writer'] if iteration == 0 else []
            if iteration:
                (path / 'test_example.py').write_text(failing)
            result = subprocess.run(
                command + extra, cwd=path, env=online_env, capture_output=True, text=True, timeout=90
            )
            assert result.returncode == (1 if iteration else 0), result.stdout + result.stderr
            records = json.loads((path / 'case-map.json').read_text())['cases']
            assert len(records) == 2 and all(record['state'] == 'confirmed' for record in records.values())
            keys = {identity: record['key'] for identity, record in records.items()}
            assert len(set(keys.values())) == 2
            if confirmed is None:
                confirmed = keys
            assert keys == confirmed
            selected_key = keys[selected_identity]
            statuses = {test['testKey']: test['status'] for test in state['imports'][-1]['tests']}
            assert statuses[selected_key] == 'PASS'
            assert set(statuses.values()) == ({'PASS', 'FAIL'} if iteration else {'PASS'})
        assert state['creates'] == 2 and len(state['imports']) == 3
        assert state['imports'][1] == state['imports'][2]
    print('PASS: installed create, reuse and independent import against loopback synthetic Jira/Xray')

if len(sys.argv) > 2:
    wheel = Path(sys.argv[2])
    with zipfile.ZipFile(wheel) as archive:
        metadata_path = next(n for n in archive.namelist() if n.endswith('.dist-info/METADATA'))
        metadata = email.parser.BytesParser().parsebytes(archive.read(metadata_path))
        assert metadata['Version'] == '1.0.0'
        assert metadata['Description-Content-Type'] == 'text/markdown'
        assert metadata.get_payload(decode=True).decode('utf-8').strip() == readme.strip()
    from readme_renderer.markdown import render

    html = render(readme)
    assert html and '<table>' in html and 'test_add_one' in html
    assert 'Troubleshooting' in html and 'All package options' in html
    assert '<script' not in html
    anchors = set(re.findall(r'id="([^"]+)"', html))
    assert all(link in anchors for link in re.findall(r'href="#([^"]+)"', html))
    assert all(link.startswith(('https://', '#')) for link in re.findall(r'href="([^"]+)"', html))
    (wheel.parent / 'README-preview.html').write_text(html)
    print('PASS: candidate version, complete tutorial metadata and PyPI Markdown rendering')
