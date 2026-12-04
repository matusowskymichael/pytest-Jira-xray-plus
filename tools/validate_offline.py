"""Check independent cases and stable identity under reordering; network blocked."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

source = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'src'
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    (root / 'conftest.py').write_text("""import requests
import socket
def blocked(*args, **kwargs): raise AssertionError('Offline: network forbidden')
requests.sessions.Session.request = blocked
socket.socket.connect = blocked
socket.create_connection = blocked
""")
    (root / 'config.json').write_text(
        json.dumps(
            {
                'project': 'SYN',
                'namespace': 'offline-validation',
                'test_issue_type': '100',
                'execution_issue_type': '101',
                'test_type_field': 'customfield_10',
                'definition_field': 'customfield_11',
            }
        )
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith(('XRAY_', 'PYTEST_'))}
    env.update(PYTHONPATH=str(source), PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    previous = None
    for values, ids in [([0, 1], ['case-a', 'case-b']), ([1, 0], ['case-b', 'case-a'])]:
        (root / 'test_demo.py').write_text(f"""import pytest
@pytest.mark.parametrize('value', {values!r}, ids={ids!r})
def test_demo(value): assert value == 1
""")
        result = subprocess.run(
            [
                sys.executable,
                '-m',
                'pytest',
                '-p',
                'pytest_xray.plugin',
                '-q',
                '--xray-case-config=config.json',
                '--xray-case-plan=plan.json',
            ],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 1, result.stdout + result.stderr
        plan = json.loads((root / 'plan.json').read_text())
        assert len(plan['cases']) == 2
        assert {case['status'] for case in plan['cases']} == {'PASS', 'FAIL'}
        assert all(raw not in json.dumps(plan) for raw in ['case-a', 'case-b', 'test_demo'])
        if previous is not None:
            assert previous == plan
        previous = plan
    print('PASS: separate PASS/FAIL cases; exact stable private plan under reorder; HTTP/socket blocked')
    print('No live Jira/Xray compatibility or native iteration validation.')
