"""Execute the documented uv project workflow against public PyPI, never Jira.

Explicit maintainer check; uv is not required by plugin users or pip-based CI.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check():
    uv = shutil.which('uv')
    if not uv:
        raise SystemExit('Install uv following Astral documentation before running this explicit check')
    events = re.findall(
        r'<!-- uv-(command|file):([^ ]+) -->\s*```\w+\n(.*?)```', (ROOT / 'website/guides/uv.md').read_text(), re.S
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(('UV_', 'XRAY_', 'JIRA_', 'PYTEST', 'PYTHONPATH', 'VIRTUAL_ENV'))
    }
    with tempfile.TemporaryDirectory(prefix='xray-uv-guide-') as directory:
        base = Path(directory)
        env.update(
            UV_CACHE_DIR=str(base / 'cache'), UV_DEFAULT_INDEX='https://pypi.org/simple', UV_PYTHON_DOWNLOADS='never'
        )
        cwd = base
        seen = []
        for kind, name, content in events:
            if kind == 'file':
                (cwd / name).write_text(content)
                continue
            args = shlex.split(content)
            if name == 'enter':
                assert args == ['cd', 'xray-demo']
                cwd = base / 'xray-demo'
                (cwd / 'conftest.py').write_text("""import requests

def blocked(*args, **kwargs):
    raise AssertionError('uv offline guide must not contact Jira or any HTTP endpoint')
requests.sessions.Session.request = blocked
""")
                continue
            assert args[0] == 'uv'
            result = subprocess.run([uv, *args[1:]], cwd=cwd, env=env, capture_output=True, text=True, timeout=180)
            assert result.returncode == 0, result.stdout + result.stderr
            seen.append(name)
            if name == 'plan':
                plan = json.loads((cwd / 'plan.json').read_text())
                assert len(plan['cases']) == 2
                identities = {case['identity'] for case in plan['cases']}
                assert len(identities) == 2 and {c['status'] for c in plan['cases']} == {'PASS'}
                assert all('testKey' not in c for c in plan['cases'])
            if name == 'select':
                selected = json.loads((cwd / 'selected.json').read_text())['cases']
                assert len(selected) == 1 and selected[0]['identity'] in identities
        assert seen == ['init', 'add', 'test', 'plan', 'inspect', 'select'], seen
        assert (cwd / '.venv').is_dir() and (cwd / 'uv.lock').is_file()
        probe = subprocess.run(
            [
                uv,
                'run',
                'python',
                '-c',
                'from importlib.metadata import version, entry_points; '
                "assert version('pytest-jira-xray-plus') == '1.0.0'; "
                "assert any(e.name == 'xray' and e.value == 'pytest_xray.plugin' "
                "for e in entry_points(group='pytest11')); print('public 1.0.0 entry point verified')",
            ],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        print(probe.stdout.strip())
        repeated = subprocess.run(
            [uv, 'run', 'pytest', '-q', '--xray-case-config=case-config.json', '--xray-case-plan=plan.json'],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
        )
        assert repeated.returncode == 0, repeated.stdout + repeated.stderr
        assert json.loads((cwd / 'plan.json').read_text()) == plan
        test = cwd / 'test_example.py'
        test.write_text(test.read_text().replace('(2, 3)', '(2, 99)'))
        failed = subprocess.run(
            [uv, 'run', 'pytest', '-q', '--xray-case-config=case-config.json', '--xray-case-plan=failed.json'],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
        )
        assert failed.returncode == 1, failed.stdout + failed.stderr
        cases = json.loads((cwd / 'failed.json').read_text())['cases']
        assert {c['identity'] for c in cases} == identities and {c['status'] for c in cases} == {'PASS', 'FAIL'}
        print(subprocess.check_output([uv, '--version'], text=True).strip())
        print(
            'PASS: six documented uv commands, public 1.0.0, lock/environment, distinct stable identities, '
            'selection and mixed results; pytest HTTP blocked'
        )


if __name__ == '__main__':
    check()
