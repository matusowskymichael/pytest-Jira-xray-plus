"""Reproduce CI plan handoff limits with an explicitly supplied installed Python."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

python = str(Path(sys.argv[1]).absolute())
env = {k: v for k, v in os.environ.items() if not k.startswith(('PYTEST', 'PYTHONPATH', 'XRAY_', 'JIRA_'))}
version = subprocess.check_output(
    [python, '-c', "from importlib.metadata import version; print(version('pytest-jira-xray-plus'))"],
    cwd=tempfile.gettempdir(),
    env=env,
    text=True,
).strip()
assert version == '1.0.0', version
print('Installed package:', version)
with tempfile.TemporaryDirectory(prefix='xray-plan1211-') as d:
    p = Path(d)
    (p / 'conftest.py').write_text(
        "import requests\ndef blocked(*a, **kw): raise AssertionError('Unexpected HTTP')\n"
        'requests.sessions.Session.request=blocked\n'
    )
    (p / 'case-config.json').write_text(
        json.dumps(
            {
                'project': 'DEMO',
                'namespace': 'ci-safety',
                'test_issue_type': '100',
                'execution_issue_type': '101',
                'test_type_field': 'customfield_10',
                'definition_field': 'customfield_11',
                'extra_fields': {},
            }
        )
    )
    source = (
        "import pytest\n@pytest.mark.parametrize('ok', [True, True], ids=['first','second'])\n"
        'def test_case(ok): assert ok\n'
    )
    (p / 'test_cases.py').write_text(source)

    def run(name, *extra):
        r = subprocess.run(
            [python, '-m', 'pytest', '-q', '--xray-case-config=case-config.json', '--xray-case-plan=' + name, *extra],
            cwd=p,
            env=env,
            text=True,
            capture_output=True,
            timeout=60,
        )
        print(name, extra, 'exit', r.returncode, 'exists', (p / name).exists())
        return r

    assert run('reused.json').returncode == 0
    old = (p / 'reused.json').read_bytes()
    (p / 'test_cases.py').write_text(source.replace('[True, True]', '[False, True]'))
    assert run('reused.json', '-x').returncode == 3
    assert (p / 'reused.json').read_bytes() == old
    assert run('fresh.json', '-x').returncode == 3
    assert not (p / 'fresh.json').exists()
    assert run('completed.json').returncode == 1
    cases = json.loads((p / 'completed.json').read_text())['cases']
    assert len(cases) == 2 and {c['status'] for c in cases} == {'PASS', 'FAIL'}
    print(
        'PASS: published 1.0.0 fail-fast leaves old plan unchanged, creates no fresh plan; '
        'completed mixed results produce plan with exit 1. HTTP blocked.'
    )
