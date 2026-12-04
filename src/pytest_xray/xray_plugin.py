# Modified in the parameter-details prototype; see NOTICE.
import datetime as dt
import json
import os
import re
from pathlib import Path
from typing import Any, Optional, Protocol, Union

import pytest
from _pytest.config import Config, ExitCode
from _pytest.mark import Mark
from _pytest.nodes import Item
from _pytest.reports import TestReport
from _pytest.terminal import TerminalReporter

from pytest_xray.case_report import scalar_values
from pytest_xray.comment_limits import bound_comments
from pytest_xray.constant import (
    JIRA_CLOUD,
    XRAY_ADD_CAPTURES,
    XRAY_ALLOW_DUPLICATE_IDS,
    XRAY_EXECUTION_ID,
    XRAY_MARKER_NAME,
    XRAY_TEST_PLAN_ID,
    XRAYPATH,
)
from pytest_xray.exceptions import XrayError
from pytest_xray.file_publisher import FilePublisher
from pytest_xray.helper import (
    STATUS_STR_MAPPER_CLOUD,
    STATUS_STR_MAPPER_JIRA,
    Status,
    TestCase,
    TestExecution,
)


class Publisher(Protocol):
    def publish(self, data: dict[str, Any]) -> str: ...


class XrayPlugin:
    """Collects results from pytest and exports to Jira Xray server."""

    def __init__(self, config: pytest.Config, publisher: Publisher) -> None:
        self.truncated_comments = 0
        self.collection_failed = False
        self.worker_failed = False
        self.config = config
        self.parameter_details = config.getoption('--xray-parameter-details', default=False)
        self.publisher = publisher
        self.test_execution_id: str = self.config.getoption(XRAY_EXECUTION_ID)
        self.test_plan_id: str = self.config.getoption(XRAY_TEST_PLAN_ID)
        self.is_cloud_server: str = self.config.getoption(JIRA_CLOUD)
        self.allow_duplicate_ids: bool = self.config.getoption(XRAY_ALLOW_DUPLICATE_IDS)
        logfile = self.config.getoption(XRAYPATH)
        self.add_captures: bool = self.config.getoption(XRAY_ADD_CAPTURES)
        self.logfile: Optional[str] = self._get_normalize_logfile(logfile) if logfile else None
        self.issue_id: Union[str, None] = None  # issue id returned by XRAY server
        self.exception: Union[Exception, None] = None  # keeps an exception if raised by XrayPublisher
        self.test_execution: TestExecution = TestExecution(
            test_execution_key=self.test_execution_id, test_plan_key=self.test_plan_id
        )
        # The plugin owns these aggregates until the final payload hook runs.
        # Keep the public execution list for first-observed export ordering.
        self._test_cases_by_key: dict[str, TestCase] = {}
        self.status_str_mapper: dict[Status, str] = STATUS_STR_MAPPER_JIRA
        if self.is_cloud_server:
            self.status_str_mapper = STATUS_STR_MAPPER_CLOUD

    @staticmethod
    def _get_normalize_logfile(logfile: str) -> str:
        logfile = os.path.expanduser(os.path.expandvars(logfile))
        logfile = os.path.normpath(os.path.abspath(logfile))
        return logfile

    def _get_test_keys(self, item: Item) -> list[str]:
        """Return JIRA ids associated with test item"""
        test_keys: list[str] = []
        marker = self._get_xray_marker(item)

        if not marker:
            return test_keys

        if len(marker.args) == 0:
            raise XrayError(
                'pytest.mark.xray needs at least one argument, '
                f'the test {item.nodeid} does not seem to be decorated in proper way.'
            )
        if isinstance(marker.args[0], str):
            test_keys = list(marker.args)
        elif isinstance(marker.args[0], list):
            test_keys = marker.args[0]
        else:
            raise XrayError(f'xray marker can only accept strings or lists but got {type(marker.args[0])}')
        if not test_keys or any(not isinstance(key, str) or not key.strip() for key in test_keys):
            raise XrayError('xray marker requires nonempty string test keys')
        # Repeating one key in one marker must not duplicate comments or evidence.
        return list(dict.fromkeys(test_keys))

    def _get_defects(self, item: Item) -> list[str]:
        """Return JIRA ids for defects associated with test item"""
        marker = self._get_xray_marker(item)

        if not marker:
            return []

        defects = marker.kwargs.get('defects', [])

        if not isinstance(defects, list) or any(not isinstance(value, str) or not value.strip() for value in defects):
            raise XrayError('xray marker defects must be a list of nonempty strings (an empty list is allowed)')
        return defects

    def _verify_jira_ids_for_items(self, items: list[Item]) -> None:
        """Verify duplicated jira ids."""
        jira_ids: set[str] = set()
        duplicated_jira_ids: list[str] = []

        for item in items:
            test_keys = self._get_test_keys(item)
            if not test_keys:
                continue

            for test_key in test_keys:
                if test_key in jira_ids:
                    duplicated_jira_ids.append(test_key)
                else:
                    jira_ids.add(test_key)

            if duplicated_jira_ids:
                raise XrayError(f'Duplicated test case ids: {duplicated_jira_ids}')

    @staticmethod
    def _get_xray_marker(item: Item) -> Optional[Mark]:
        return item.get_closest_marker(XRAY_MARKER_NAME)

    def pytest_sessionstart(self, session):
        self.test_execution.start_date = dt.datetime.now(tz=dt.timezone.utc)

    @pytest.hookimpl(tryfirst=True, hookwrapper=True)
    def pytest_runtest_makereport(self, item, call):
        outcome = yield
        report = outcome.get_result()
        if self.parameter_details and hasattr(item, 'callspec'):
            # Snapshot only scalar values; never call arbitrary user __repr__.
            report.xray_parameters = scalar_values(item.callspec.params)

        if not hasattr(report, 'test_keys'):
            report.test_keys = {}
        test_keys = self._get_test_keys(item)
        if test_keys and item.nodeid not in report.test_keys:
            report.test_keys[item.nodeid] = test_keys

        if not hasattr(report, 'defects'):
            report.defects = {}
        defects = self._get_defects(item)
        if defects and item.nodeid not in report.defects:
            report.defects[item.nodeid] = defects

    def pytest_runtest_logreport(self, report: TestReport):
        status = self._get_status_from_report(report)
        if status is None:
            return

        test_keys = getattr(report, 'test_keys', {}).get(report.nodeid)
        if test_keys is None:
            return

        defects = getattr(report, 'defects', {}).get(report.nodeid)
        evidences = getattr(report, 'evidences', [])

        # pytest renders an xdist worker header even when there is no diagnostic.
        comment = report.longreprtext if report.longrepr is not None else ''
        if self.add_captures:
            if comment != '':
                comment += '\n'
            if report.capstdout:
                comment += f'{"-" * 29} Captured stdout call {"-" * 29}\n{report.capstdout}'
            if report.capstderr:
                comment += f'{"-" * 29} Captured stderr call {"-" * 29}\n{report.capstderr}'
            if report.caplog:
                # Remove the ncurses escape chars used to color log level
                logt = re.subn('\x1b.*?m', '', report.caplog)
                comment += f'{"-" * 30} Captured log call {"-" * 31}\n{logt[0]}'

        if self.parameter_details and hasattr(report, 'xray_parameters'):
            details = json.dumps(
                {
                    'nodeid': report.nodeid,
                    'parameters': report.xray_parameters,
                    'phase': report.when,
                    'pytest_outcome': report.outcome,
                    'xray_status': self.status_str_mapper[status],
                },
                ensure_ascii=True,
                sort_keys=True,
            )
            comment = f'pytest parameter case: {details}\n{comment}'

        for test_key in test_keys:
            new_test_case = TestCase(
                test_key=test_key,
                status=status,
                comment=comment,
                status_str_mapper=self.status_str_mapper,
                evidences=evidences,
                defects=defects,
            )
            try:
                test_case = self._test_cases_by_key[test_key]
            except KeyError:
                self.test_execution.append(new_test_case)
                self._test_cases_by_key[test_key] = new_test_case
            else:
                test_case.merge(new_test_case)

    def _get_status_from_report(self, report) -> Optional[Status]:
        if report.outcome == 'rerun':
            return Status.FAIL
        if report.failed:
            if report.when != 'call':
                return Status.FAIL
            if hasattr(report, 'wasxfail'):
                return Status.PASS
            return Status.FAIL
        if report.skipped:
            if hasattr(report, 'wasxfail'):
                return Status.FAIL
            return Status.ABORTED
        if report.passed and report.when == 'call':
            return Status.PASS

        return None

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config: Config, items: list[Item]) -> None:
        # Validate selected tests after pytest -k/-m filtering, before fixtures run.
        try:
            for item in items:
                self._get_defects(item)
                self._get_test_keys(item)
            self._verify_jira_ids_for_items(items)
        except XrayError as exc:
            # A collect report reaches the xdist controller; UsageError here
            # can let workers announce runnable items before exiting.
            config.hook.pytest_deselected(items=items[:])
            items.clear()
            config.hook.pytest_collectreport(
                report=pytest.CollectReport(
                    nodeid='xray marker configuration',
                    outcome='failed',
                    longrepr=exc.message,
                    result=[],
                )
            )

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_failed = True

    @pytest.hookimpl(optionalhook=True)
    def pytest_testnodedown(self, node, error):
        if error:
            self.worker_failed = True

    def pytest_sessionfinish(self, session: pytest.Session) -> None:
        if hasattr(self.config, 'workerinput'):  # skipping on xdist
            return
        self.test_execution.finish_date = dt.datetime.now(tz=dt.timezone.utc)
        results = self.test_execution.as_dict()
        if not self.collection_failed and not self.worker_failed:
            session.config.pluginmanager.hook.pytest_xray_results(results=results, session=session)
        try:
            results, self.truncated_comments = bound_comments(
                results, self.config.getoption('--xray-comment-limit'), self.config.getoption('--xray-full-report')
            )
            if not isinstance(self.publisher, FilePublisher) and (
                self.worker_failed
                or self.collection_failed
                or session.shouldfail
                or session.shouldstop
                or session.exitstatus not in (ExitCode.OK, ExitCode.TESTS_FAILED)
                or not results['tests']
            ):
                raise XrayError('Upload withheld: session incomplete, worker crashed, or no marked results')
            self.issue_id = self.publisher.publish(results)
        except XrayError as exc:
            self.exception = exc
            if session.exitstatus == ExitCode.OK:
                session.exitstatus = ExitCode.INTERNAL_ERROR

    def pytest_terminal_summary(self, terminalreporter: TerminalReporter, exitstatus: ExitCode, config: Config) -> None:
        if self.truncated_comments:
            terminalreporter.write_line(
                f'XRAY: truncated {self.truncated_comments} comment(s) to '
                f'{self.config.getoption("--xray-comment-limit")} UTF-8 bytes; complete payload saved to '
                f'{self.config.getoption("--xray-full-report")}',
                yellow=True,
            )
        if self.exception:
            terminalreporter.ensure_newline()
            if isinstance(self.publisher, FilePublisher):
                terminalreporter.section('Xray file export', sep='-', red=True, bold=True)
                terminalreporter.write_line('Could not export Xray results to file!')
            else:
                terminalreporter.section('Jira XRAY', sep='-', red=True, bold=True)
                terminalreporter.write_line('Could not publish results to Jira XRAY!')
            if self.exception.message:  # type: ignore[attr-defined]
                terminalreporter.write_line(self.exception.message)  # type: ignore[attr-defined]
        else:
            if self.issue_id and self.logfile:
                terminalreporter.write_sep(
                    '-', f'Generated XRAY execution report file: {Path(self.logfile).absolute()}'
                )
            elif self.issue_id:
                terminalreporter.write_sep('-', f'Uploaded results to JIRA XRAY. Test Execution Id: {self.issue_id}')
