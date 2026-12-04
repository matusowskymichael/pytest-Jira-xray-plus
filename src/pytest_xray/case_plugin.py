"""Selected per-case model: offline plan or controller-owned create/reuse/import."""

import os
from pathlib import Path

import pytest
from _pytest.mark.structures import ParameterSet

from pytest_xray.case_mapping import MappingJournal, case_identity, creation_fields, load_case_config
from pytest_xray.case_server import CaseServer
from pytest_xray.comment_limits import bound_comments
from pytest_xray.exceptions import XrayError
from pytest_xray.file_publisher import FilePublisher
from pytest_xray.helper import get_api_key_auth, get_basic_auth
from pytest_xray.xray_publisher import ApiKeyAuth


def explicit_case_ids(item):
    """Accept auditable static IDs; positional/default IDs can silently alias new data.

    Dynamic metafunc parametrization needs an explicit identity contract;
    do not guess whether its generated IDs are stable.
    """
    covered = set()
    axes = []
    for marker in item.iter_markers('parametrize'):
        if len(marker.args) < 2:
            return False
        names, values = marker.args[:2]
        names = [name.strip() for name in names.split(',')] if isinstance(names, str) else list(names)
        if not isinstance(values, (list, tuple)):
            return False
        ids = marker.kwargs.get('ids')
        if ids is None and len(marker.args) > 3:
            ids = marker.args[3]
        if ids is not None and (not isinstance(ids, (list, tuple)) or len(ids) != len(values)):
            return False
        resolved = []
        for index, value in enumerate(values):
            explicit = value.id if isinstance(value, ParameterSet) else None
            explicit = explicit if explicit is not None else (ids[index] if ids is not None else None)
            if not isinstance(explicit, str) or not explicit:
                return False
            resolved.append(explicit)
        if len(set(resolved)) != len(resolved):
            return False
        axes.append(sorted(names))
        covered.update(names)
    for name in set(item.callspec.params) - covered:
        fixtures = item._fixtureinfo.name2fixturedefs.get(name, ())
        if not fixtures:
            return False
        fixture = fixtures[-1]
        values, ids = fixture.params, fixture.ids
        if not isinstance(values, (list, tuple)) or (
            ids is not None and (not isinstance(ids, (list, tuple)) or len(ids) != len(values))
        ):
            return False
        resolved = [
            (
                value.id
                if isinstance(value, ParameterSet) and value.id is not None
                else ids[index]
                if ids is not None
                else None
            )
            for index, value in enumerate(values)
        ]
        if any(not isinstance(value, str) or not value for value in resolved) or len(set(resolved)) != len(resolved):
            return False
        axes.append([name])
        covered.add(name)
    ids = list(item.callspec._idlist)
    if covered != set(item.callspec.params) or len(ids) != len(axes):
        return False
    return {'parameters': list(item.callspec.params), 'axes': sorted(axes), 'ids': ids}


class CasePlugin:
    def __init__(self, config):
        self.config = config
        self.settings = load_case_config(config.getoption('--xray-case-config'))
        self.identities = {}
        self.selected = set()
        self.completed = set()
        self.statuses = {}
        self.evidence = {}
        self.collection_failed = False
        self.worker_failed = False
        self.worker_collections = []
        self.error = None

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, items):
        for item in items:
            if item.get_closest_marker('xray'):
                self._collection_error(items, 'Case generation cannot be combined with manual xray key markers')
                return
            callspec = getattr(item, 'callspec', None)
            if callspec and not explicit_case_ids(item):
                self._collection_error(
                    items, 'Case generation requires explicit unique string IDs for every parameter axis'
                )
                return
            logical = item.parent.nodeid + '::' + (getattr(item, 'originalname', None) or item.name)
            identity = case_identity(
                self.settings['project'],
                self.settings['namespace'],
                logical,
                explicit_case_ids(item) if callspec else None,
            )
            if identity in self.selected:
                self._collection_error(items, 'Duplicate case identity; use unique stable pytest IDs')
                return
            self.identities[item.nodeid] = identity
            self.selected.add(identity)

    def _collection_error(self, items, message):
        self.config.hook.pytest_deselected(items=items[:])
        items.clear()
        self.collection_failed = True
        self.config.hook.pytest_collectreport(
            report=pytest.CollectReport(nodeid='case configuration', outcome='failed', longrepr=message, result=[])
        )

    def pytest_collectreport(self, report):
        self.collection_failed |= report.failed

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self, item, call):
        outcome = yield
        outcome.get_result().xray_identity = self.identities.get(item.nodeid)

    def pytest_runtest_logreport(self, report):
        identity = getattr(report, 'xray_identity', None)
        if not identity:
            return
        # Conservative retry semantics: any failed attempt remains FAIL.
        previous = self.statuses.get(identity)
        if report.failed or report.outcome == 'rerun':
            status = 'FAIL'
        elif report.skipped:
            status = 'FAIL' if hasattr(report, 'wasxfail') else 'ABORTED'
        elif report.when == 'call' and report.passed:
            status = 'PASS'
        else:
            status = previous
        priority = {None: 0, 'PASS': 1, 'ABORTED': 2, 'FAIL': 3}
        if priority[status] > priority[previous]:
            self.statuses[identity] = status
        self.evidence.setdefault(identity, []).extend(getattr(report, 'evidences', []))
        if report.when == 'teardown':
            self.completed.add(identity)

    @pytest.hookimpl(optionalhook=True)
    def pytest_testnodedown(self, node, error):
        data = node.workeroutput.get('xray_generated_cases')
        if error or not isinstance(data, dict):
            self.worker_failed = True
            return
        self.collection_failed |= data['collection_failed']
        self.worker_collections.append(set(data['selected']))

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self, session, exitstatus):
        if hasattr(self.config, 'workerinput'):
            self.config.workeroutput['xray_generated_cases'] = {
                'selected': sorted(self.selected),
                'collection_failed': self.collection_failed,
            }
            return
        try:
            if self.worker_collections:
                self.selected = self.worker_collections[0]
                if any(cases != self.selected for cases in self.worker_collections):
                    raise XrayError('Workers selected different case identities; no upload')
            if self.collection_failed or self.worker_failed or exitstatus not in (0, 1, 5):
                raise XrayError('Incomplete collection or worker/session failure; no creation or import')
            if not self.config.option.collectonly and self.completed != self.selected:
                raise XrayError('Incomplete case results; no creation or import')
            cases = [
                {
                    'identity': identity,
                    'status': self.statuses.get(identity, 'NOT_RUN'),
                    'create_fields': creation_fields(self.settings, identity),
                }
                for identity in sorted(self.selected)
            ]
            plan = self.config.getoption('--xray-case-plan')
            if plan:
                FilePublisher(plan).publish({'schema_version': 1, 'project': self.settings['project'], 'cases': cases})
                return
            if self.config.option.collectonly or not cases:
                return
            if self.config.getoption('--api-key-auth'):
                options = get_api_key_auth()
                auth = ApiKeyAuth(options['API_KEY'])
            else:
                options = get_basic_auth()
                auth = (options['USER'], options['PASSWORD'])
            if options['VERIFY'] is not True:
                raise XrayError('Case creation/import requires verified TLS')
            server = CaseServer(options['BASE_URL'], auth, self.settings)
            execution = self.config.getoption('--execution')
            create = self.config.getoption('--xray-create-tests')
            with MappingJournal(self.config.getoption('--xray-case-map'), [server.base_url, self.settings]) as journal:
                server.validate(execution, create)
                tests = [
                    {'testKey': server.resolve(journal, case['identity'], create), 'status': case['status']}
                    for case in cases
                ]
                for case, test in zip(cases, tests, strict=True):
                    if self.evidence.get(case['identity']):
                        test['evidences'] = self.evidence[case['identity']]
                results = {'testExecutionKey': execution, 'tests': tests}
                expected_keys = [test['testKey'] for test in tests]
                session.config.hook.pytest_xray_results(results=results, session=session)
                if (
                    results.get('testExecutionKey') != execution
                    or not isinstance(results.get('tests'), list)
                    or [test.get('testKey') for test in results['tests']] != expected_keys
                    or any(test.get('status') not in {'PASS', 'FAIL', 'ABORTED'} for test in results['tests'])
                    or any('testInfo' in test for test in results['tests'])
                ):
                    raise XrayError('Result hook changed case identities, execution or supported statuses')
                results, _ = bound_comments(results, self.config.getoption('--xray-comment-limit'), None)
                server.publish(execution, results['tests'])
        except (XrayError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            self.error = exc.message if isinstance(exc, XrayError) else f'Case workflow failed ({type(exc).__name__})'
            session.exitstatus = pytest.ExitCode.INTERNAL_ERROR

    def pytest_terminal_summary(self, terminalreporter):
        if self.error:
            terminalreporter.write_line(self.error, red=True)


def configure_cases(config):
    for option in ('--xray-case-config', '--xray-case-plan', '--xray-case-map'):
        if config.getoption(option) == '':
            raise pytest.UsageError(f'{option} requires a nonempty file path')
    selected = config.getoption('--xray-case-config')
    related = ['--xray-case-plan', '--xray-case-map', '--xray-create-tests', '--xray-single-writer']
    if not selected:
        if any(config.getoption(flag) for flag in related):
            raise pytest.UsageError('Case workflow options require --xray-case-config')
        return False
    try:
        paths = [
            Path(os.path.expandvars(config.getoption(flag)) if flag == '--xray-case-plan' else config.getoption(flag))
            .expanduser()
            .resolve()
            for flag in ('--xray-case-config', '--xray-case-map', '--xray-case-plan')
            if config.getoption(flag)
        ]
    except (OSError, RuntimeError):
        raise pytest.UsageError('Cannot resolve case configuration/output paths') from None
    if len(set(paths)) != len(paths):
        raise pytest.UsageError('Case configuration, plan and map paths must be different')
    if config.getoption('--xray-comment-limit') < 256:
        raise pytest.UsageError('--xray-comment-limit must be at least 256 bytes')
    plan = config.getoption('--xray-case-plan')
    create = config.getoption('--xray-create-tests')
    forbidden = [
        '--cloud',
        '--client-secret-auth',
        '--xraypath',
        '--allow-duplicate-ids',
        '--xray-parameter-details',
        '--xray-full-report',
        '--testplan',
        '--add-captures',
        '--xray-case-report',
        '--xray-case-values',
        '--xray-case-redact-identities',
    ]
    if any(config.getoption(flag) for flag in forbidden):
        raise pytest.UsageError('Unsupported option with independent case workflow')
    if plan:
        if create or config.getoption('--jira-xray') or config.getoption('--xray-case-map'):
            raise pytest.UsageError('Offline case plan cannot be combined with upload, creation or a writable map')
    elif not config.option.collectonly and (
        not config.getoption('--jira-xray')
        or not config.getoption('--xray-case-map')
        or not config.getoption('--execution')
    ):
        raise pytest.UsageError('Case upload requires --jira-xray, --execution and --xray-case-map')
    if create and not config.getoption('--xray-single-writer'):
        raise pytest.UsageError('Creation requires --xray-single-writer and a shared authoritative case map')
    try:
        config.pluginmanager.register(CasePlugin(config), 'xray-generated-cases')
    except XrayError as exc:
        raise pytest.UsageError(exc.message) from None
    return True
