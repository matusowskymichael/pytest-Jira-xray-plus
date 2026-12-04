"""Synthetic Server/DC protocol through the installed pytest entry point."""

import json
import os
import subprocess
import sys

import pytest

from pytest_xray.case_mapping import MappingJournal, case_identity
from pytest_xray.exceptions import XrayError


@pytest.fixture
def case_workspace(tmp_path):
    settings = {
        'project': 'DEMO',
        'namespace': 'synthetic-suite',
        'test_issue_type': '100',
        'execution_issue_type': '101',
        'test_type_field': 'customfield_10',
        'definition_field': 'customfield_11',
        'extra_fields': {},
    }
    (tmp_path / 'cases.json').write_text(json.dumps(settings))
    (tmp_path / 'test_cases.py').write_text("""import pytest
@pytest.mark.parametrize('value', [True, False], ids=['secret-alpha', 'secret-beta'])
def test_example(value):
    assert value
""")
    return tmp_path, settings


def run_cases(path, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith(('XRAY_', 'JIRA_', 'PYTEST_'))}
    env.update(
        {
            'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1',
            'XRAY_API_BASE_URL': 'http://127.0.0.1:1',
            'XRAY_API_USER': 'synthetic',
            'XRAY_API_PASSWORD': 'synthetic',
        }
    )
    # Auth variable names follow the public plugin contract.
    env.update({'XRAY_API_BASE_URL': getattr(run_cases, 'server', 'http://127.0.0.1:1')})
    return subprocess.run(
        [
            sys.executable,
            '-m',
            'pytest',
            '-p',
            'pytest_xray.plugin',
            '-p',
            'xdist.plugin',
            '-p',
            'pytest_rerunfailures',
            '-q',
            '--xray-case-config',
            'cases.json',
            *args,
        ],
        cwd=path,
        env=env,
        text=True,
        capture_output=True,
        timeout=60,
    )


@pytest.fixture
def jira_fixture():
    from tools.synthetic_case_server import synthetic_server

    with synthetic_server() as (base_url, state):
        run_cases.server = base_url
        try:
            yield state
        finally:
            del run_cases.server


def test_offline_plan_has_distinct_private_case_identities(case_workspace):
    path, _ = case_workspace
    result = run_cases(path, '--xray-case-plan', 'plan.json')
    assert result.returncode == 1, result.stdout + result.stderr
    plan = json.loads((path / 'plan.json').read_text())
    assert len({case['identity'] for case in plan['cases']}) == 2
    assert {case['status'] for case in plan['cases']} == {'PASS', 'FAIL'}
    assert 'secret-' not in json.dumps(plan)
    assert not (path / 'map.json').exists()


@pytest.mark.parametrize('workers', [[], ['-n', '2']])
def test_cli_creates_reuses_and_imports_independent_results(case_workspace, jira_fixture, workers):
    path, _ = case_workspace
    args = [
        '--jira-xray',
        '--execution',
        'DEMO-1',
        '--xray-case-map',
        'map.json',
        '--xray-create-tests',
        '--xray-single-writer',
        *workers,
    ]
    first = run_cases(path, *args)
    assert first.returncode == 1, first.stdout + first.stderr
    assert jira_fixture['creates'] == 2
    imported = jira_fixture['imports'][0]
    assert imported['testExecutionKey'] == 'DEMO-1'
    assert len({test['testKey'] for test in imported['tests']}) == 2
    assert {test['status'] for test in imported['tests']} == {'PASS', 'FAIL'}
    second = run_cases(path, *args)
    assert second.returncode == 1, second.stdout + second.stderr
    assert jira_fixture['creates'] == 2
    assert jira_fixture['imports'][1] == imported
    assert 'secret-' not in (path / 'map.json').read_text()
    assert not (path / 'map.json.lock').exists()


def test_mapping_lock_is_exclusive_and_does_not_remove_other_lock(tmp_path):
    path = tmp_path / 'map.json'
    with MappingJournal(path, ['server', 'config']) as journal:
        journal.save('a' * 64, 'pending')
        with pytest.raises(XrayError, match='Cannot lock'), MappingJournal(path, ['server', 'config']):
            pytest.fail('Second writer acquired lock')
        assert journal.lock.exists()
    with MappingJournal(path, ['server', 'config']) as journal:
        assert journal.data['cases']['a' * 64] == {'state': 'pending'}


def test_identity_changes_for_project_namespace_logical_test_and_case():
    baseline = ['DEMO', 'suite', 'test_a.py::test_a', 'case']
    identity = case_identity(*baseline)
    assert identity == case_identity(*baseline)
    for position in range(4):
        changed = baseline.copy()
        changed[position] += 'other'
        assert case_identity(*changed) != identity


def test_pending_create_is_not_repeated_after_uncertain_response(case_workspace, jira_fixture, monkeypatch):
    from pytest_xray.case_server import CaseServer

    path, config = case_workspace
    server = CaseServer(run_cases.server, ('synthetic', 'synthetic'), config)
    original = server.request

    def request(method, endpoint, **kwargs):
        if method == 'POST':
            raise XrayError('Synthetic lost connection')
        return original(method, endpoint, **kwargs)

    monkeypatch.setattr(server, 'request', request)
    with (
        MappingJournal(path / 'map.json', [server.base_url, config]) as journal,
        pytest.raises(XrayError, match='lost connection'),
    ):
        server.resolve(journal, 'b' * 64, True)
    monkeypatch.setattr(server, 'request', original)
    with (
        MappingJournal(path / 'map.json', [server.base_url, config]) as journal,
        pytest.raises(XrayError, match='Uncertain prior'),
    ):
        server.resolve(journal, 'b' * 64, True)
    assert jira_fixture['creates'] == 0


def test_pending_acknowledged_create_recovers_without_second_post(case_workspace, jira_fixture, monkeypatch):
    from pytest_xray.case_server import CaseServer

    path, config = case_workspace
    server = CaseServer(run_cases.server, ('synthetic', 'synthetic'), config)
    original = server.request

    def request(method, endpoint, **kwargs):
        result = original(method, endpoint, **kwargs)
        if method == 'POST':
            raise XrayError('Synthetic lost acknowledgement')
        return result

    monkeypatch.setattr(server, 'request', request)
    with (
        MappingJournal(path / 'map.json', [server.base_url, config]) as journal,
        pytest.raises(XrayError, match='lost acknowledgement'),
    ):
        server.resolve(journal, 'c' * 64, True)
    assert jira_fixture['creates'] == 1
    monkeypatch.setattr(server, 'request', original)
    with MappingJournal(path / 'map.json', [server.base_url, config]) as journal:
        assert server.resolve(journal, 'c' * 64, True) == 'DEMO-101'
    assert jira_fixture['creates'] == 1


def test_conflicting_existing_definition_is_not_adopted(case_workspace, jira_fixture):
    from pytest_xray.case_mapping import creation_fields
    from pytest_xray.case_server import CaseServer

    path, config = case_workspace
    identity = 'd' * 64
    fields = creation_fields(config, identity)
    fields[config['definition_field']] = 'different identity'
    jira_fixture['issues']['DEMO-200'] = fields
    server = CaseServer(run_cases.server, ('synthetic', 'synthetic'), config)
    with (
        MappingJournal(path / 'map.json', [server.base_url, config]) as journal,
        pytest.raises(XrayError, match='mismatch'),
    ):
        server.resolve(journal, identity, True)
    assert jira_fixture['creates'] == 0


def test_creation_requires_both_explicit_permission_and_single_writer(case_workspace, jira_fixture):
    path, _ = case_workspace
    result = run_cases(
        path, '--jira-xray', '--execution', 'DEMO-1', '--xray-case-map', 'map.json', '--xray-create-tests'
    )
    assert result.returncode == 4
    assert jira_fixture['requests'] == []
    result = run_cases(path, '--jira-xray', '--execution', 'DEMO-1', '--xray-case-map', 'map.json')
    assert result.returncode == 3
    assert jira_fixture['creates'] == 0
    assert jira_fixture['imports'] == []


@pytest.mark.parametrize('flags', [[], ['-n', '2']])
def test_selection_and_skipped_case_independence(case_workspace, jira_fixture, flags):
    path, _ = case_workspace
    (path / 'test_cases.py').write_text("""import pytest
@pytest.mark.parametrize('value', [True, pytest.param(False, marks=pytest.mark.skip)], ids=['ok','skip'])
def test_example(value):
    assert value
""")
    result = run_cases(path, '--xray-case-plan', 'plan.json', *flags)
    assert result.returncode == 0, result.stdout + result.stderr
    assert {case['status'] for case in json.loads((path / 'plan.json').read_text())['cases']} == {'PASS', 'ABORTED'}
    result = run_cases(path, '--xray-case-plan', 'plan.json', '-k', 'ok', *flags)
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(json.loads((path / 'plan.json').read_text())['cases']) == 1
    assert jira_fixture['requests'] == []


def test_collect_only_plan_never_requests_authentication(case_workspace, jira_fixture):
    path, _ = case_workspace
    result = run_cases(path, '--collect-only', '--xray-case-plan', 'plan.json')
    assert result.returncode == 0, result.stdout + result.stderr
    assert {case['status'] for case in json.loads((path / 'plan.json').read_text())['cases']} == {'NOT_RUN'}
    assert jira_fixture['requests'] == []


@pytest.mark.parametrize('flags', [[], ['-n', '2']])
def test_collection_errors_withhold_all_mutations(case_workspace, jira_fixture, flags):
    path, _ = case_workspace
    (path / 'test_bad.py').write_text('invalid python!')
    result = run_cases(
        path,
        '--jira-xray',
        '--execution',
        'DEMO-1',
        '--xray-case-map',
        'map.json',
        '--xray-create-tests',
        '--xray-single-writer',
        *flags,
    )
    assert result.returncode != 0
    assert jira_fixture['requests'] == []


def test_positional_parameter_ids_fail_before_network(case_workspace, jira_fixture):
    path, _ = case_workspace
    (path / 'test_cases.py').write_text(
        "import pytest\n@pytest.mark.parametrize('value', [{'name':'alpha'}])\ndef test_example(value): pass\n"
    )
    result = run_cases(
        path,
        '--jira-xray',
        '--execution',
        'DEMO-1',
        '--xray-case-map',
        'map.json',
        '--xray-create-tests',
        '--xray-single-writer',
    )
    assert result.returncode != 0
    assert 'explicit unique string IDs' in result.stdout
    assert jira_fixture['requests'] == []


def test_partial_import_is_not_success(case_workspace, monkeypatch):
    from pytest_xray.case_server import CaseServer

    _, config = case_workspace
    server = CaseServer('https://synthetic.invalid', ('synthetic', 'synthetic'), config)
    monkeypatch.setattr(
        server,
        'request',
        lambda *a, **k: {
            'testExecIssue': {'key': 'DEMO-1'},
            'testIssues': {'error': [{'messages': ['synthetic error']}]},
        },
    )
    with pytest.raises(XrayError, match='partial/failed'):
        server.publish('DEMO-1', [{'testKey': 'DEMO-101', 'status': 'PASS'}])


def test_expected_failure_is_fail_not_skip(case_workspace):
    path, _ = case_workspace
    (path / 'test_cases.py').write_text('import pytest\n@pytest.mark.xfail\ndef test_example(): assert False\n')
    result = run_cases(path, '--xray-case-plan', 'plan.json')
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads((path / 'plan.json').read_text())['cases'][0]['status'] == 'FAIL'


def test_plan_cannot_overwrite_configuration(case_workspace):
    path, _ = case_workspace
    before = (path / 'cases.json').read_bytes()
    result = run_cases(path, '--xray-case-plan', './cases.json')
    assert result.returncode == 4
    assert (path / 'cases.json').read_bytes() == before


def test_structured_axis_ids_do_not_alias_joined_pytest_ids(case_workspace):
    path, _ = case_workspace
    identities = []
    for x_id, y_id in [('c', 'a-b'), ('b-c', 'a')]:
        (path / 'test_cases.py').write_text(f"""import pytest
@pytest.mark.parametrize('x', [1], ids=[{x_id!r}])
@pytest.mark.parametrize('y', [2], ids=[{y_id!r}])
def test_example(x,y): pass
""")
        result = run_cases(path, '--xray-case-plan', 'plan.json')
        assert result.returncode == 0, result.stdout + result.stderr
        identities.append(json.loads((path / 'plan.json').read_text())['cases'][0]['identity'])
    assert identities[0] != identities[1]


@pytest.mark.parametrize('response', [{'testExecIssue': None}, {'testExecIssue': [], 'testIssues': None}])
def test_malformed_import_acknowledgement_is_controlled(case_workspace, monkeypatch, response):
    from pytest_xray.case_server import CaseServer

    _, config = case_workspace
    server = CaseServer('https://synthetic.invalid', ('synthetic', 'synthetic'), config)
    monkeypatch.setattr(server, 'request', lambda *a, **k: response)
    with pytest.raises(XrayError, match='Malformed Xray'):
        server.publish('DEMO-1', [{'testKey': 'DEMO-101', 'status': 'PASS'}])


def test_explicit_fixture_ids_map_each_combination(case_workspace):
    path, _ = case_workspace
    (path / 'test_cases.py').write_text("""import pytest
@pytest.fixture(params=[1,2], ids=['first','second'])
def value(request): return request.param
@pytest.mark.parametrize('other', [3,4], ids=['third','fourth'])
def test_example(value,other): assert value < other
""")
    result = run_cases(path, '--xray-case-plan', 'plan.json', '-n', '2')
    assert result.returncode == 0, result.stdout + result.stderr
    cases = json.loads((path / 'plan.json').read_text())['cases']
    assert len({case['identity'] for case in cases}) == 4
    assert {case['status'] for case in cases} == {'PASS'}


@pytest.mark.parametrize('workers', [[], ['-n', '2']])
def test_phases_xpasses_and_reruns_preserve_independent_statuses(case_workspace, workers):
    path, _ = case_workspace
    (path / 'test_cases.py').write_text("""import pytest
@pytest.fixture
def setup_error(): pytest.fail('synthetic setup')
@pytest.fixture
def teardown_error():
    yield
    pytest.fail('synthetic teardown')
def test_setup(setup_error): pass
def test_teardown(teardown_error): pass
@pytest.mark.xfail(strict=True)
def test_strict_xpass(): pass
@pytest.mark.xfail
def test_xpass(): pass
@pytest.mark.skip
def test_skip(): pass
attempt = 0
@pytest.mark.flaky(reruns=1)
def test_retry():
    global attempt
    attempt += 1
    assert attempt > 1
""")
    result = run_cases(path, '--xray-case-plan', 'plan.json', '-p', 'pytest_rerunfailures', *workers)
    assert result.returncode == 1, result.stdout + result.stderr
    cases = json.loads((path / 'plan.json').read_text())['cases']
    assert len(cases) == 6
    assert sorted(case['status'] for case in cases) == ['ABORTED', 'FAIL', 'FAIL', 'FAIL', 'FAIL', 'PASS']


def test_partial_creation_retains_map_without_import_or_automatic_retry(case_workspace, jira_fixture):
    path, _ = case_workspace
    jira_fixture['fail_second_create'] = True
    args = [
        '--jira-xray',
        '--execution',
        'DEMO-1',
        '--xray-case-map',
        'map.json',
        '--xray-create-tests',
        '--xray-single-writer',
    ]
    result = run_cases(path, *args)
    assert result.returncode == 3, result.stdout + result.stderr
    assert jira_fixture['imports'] == []
    records = json.loads((path / 'map.json').read_text())['cases']
    assert sorted(record['state'] for record in records.values()) == ['confirmed', 'pending']
    jira_fixture['fail_second_create'] = False
    result = run_cases(path, *args)
    assert result.returncode == 3
    assert 'Uncertain prior' in result.stdout
    assert jira_fixture['creates'] == 2 and jira_fixture['imports'] == []


def test_result_hook_cannot_redirect_case_import(case_workspace, jira_fixture):
    path, _ = case_workspace
    (path / 'conftest.py').write_text("""def pytest_xray_results(results, session):
    results['testExecutionKey'] = 'DEMO-999'
""")
    result = run_cases(
        path,
        '--jira-xray',
        '--execution',
        'DEMO-1',
        '--xray-case-map',
        'map.json',
        '--xray-create-tests',
        '--xray-single-writer',
    )
    assert result.returncode == 3
    assert 'Result hook changed' in result.stdout
    assert jira_fixture['imports'] == []


@pytest.mark.parametrize('fixture', [False, True])
def test_arbitrary_value_id_attribute_is_not_an_explicit_pytest_id(case_workspace, fixture):
    path, _ = case_workspace
    declaration = (
        '@pytest.fixture(params=[Value()])\ndef value(request): return request.param\n'
        if fixture
        else "@pytest.mark.parametrize('value', [Value()])\n"
    )
    (path / 'test_cases.py').write_text(
        """import pytest
class Value:
    @property
    def id(self): raise AssertionError('must not read arbitrary data attribute')
"""
        + declaration
        + 'def test_example(value): pass\n'
    )
    result = run_cases(path, '--xray-case-plan', 'plan.json')
    assert result.returncode != 0
    assert 'explicit unique string IDs' in result.stdout
    assert 'must not read arbitrary' not in result.stdout
    assert not (path / 'plan.json').exists()


def test_expanded_plan_path_cannot_overwrite_config(case_workspace, monkeypatch):
    path, _ = case_workspace
    monkeypatch.setenv('SYNTHETIC_CASE_CONFIG_PATH', str(path / 'cases.json'))
    before = (path / 'cases.json').read_bytes()
    result = run_cases(path, '--xray-case-plan', '$SYNTHETIC_CASE_CONFIG_PATH')
    assert result.returncode == 4
    assert (path / 'cases.json').read_bytes() == before


@pytest.mark.parametrize('variant', ['stacked', 'names', 'rename'])
def test_documented_parameter_structure_changes_identity(case_workspace, variant):
    path, settings = case_workspace
    sources = {
        'stacked': [
            "@pytest.mark.parametrize('x', [1], ids=['ex'])\n@pytest.mark.parametrize('y', [2], ids=['why'])",
            "@pytest.mark.parametrize('y', [2], ids=['why'])\n@pytest.mark.parametrize('x', [1], ids=['ex'])",
        ],
        'names': [
            "@pytest.mark.parametrize('x,y', [(1,2)], ids=['pair'])",
            "@pytest.mark.parametrize('y,x', [(2,1)], ids=['pair'])",
        ],
        'rename': [
            "@pytest.mark.parametrize('x,y', [(1,2)], ids=['pair'])",
            "@pytest.mark.parametrize('renamed,y', [(1,2)], ids=['pair'])",
        ],
    }
    identities = []
    for index, decorators in enumerate(sources[variant]):
        arguments = 'renamed,y' if variant == 'rename' and index else 'x,y'
        (path / 'test_cases.py').write_text(f'import pytest\n{decorators}\ndef test_pair({arguments}): pass\n')
        result = run_cases(path, '--xray-case-plan=plan.json')
        assert result.returncode == 0, result.stdout + result.stderr
        identities.append(json.loads((path / 'plan.json').read_text())['cases'][0]['identity'])
    assert identities[0] != identities[1]
    if variant == 'stacked':
        for actual, parameters, ids in zip(identities, [['y', 'x'], ['x', 'y']], [['why', 'ex'], ['ex', 'why']]):
            assert actual == case_identity(
                settings['project'],
                settings['namespace'],
                'test_cases.py::test_pair',
                {'parameters': parameters, 'axes': [['x'], ['y']], 'ids': ids},
            )
