"""Jira Server/DC creation with explicit identity checks and no write retries."""

import re
from urllib.parse import urlsplit

import requests

from pytest_xray.case_mapping import creation_fields
from pytest_xray.exceptions import XrayError


class CaseServer:
    def __init__(self, base_url, auth, config):
        parsed = urlsplit(base_url)
        if (
            parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or not parsed.hostname
            or parsed.scheme not in {'https', 'http'}
            or (parsed.scheme != 'https' and parsed.hostname not in {'localhost', '127.0.0.1', '::1'})
        ):
            raise XrayError('Case server requires HTTPS (HTTP is only allowed for loopback fixtures)')
        self.base_url = base_url.rstrip('/')
        self.auth = auth
        self.config = config

    def request(self, method, path, **kwargs):
        try:
            response = requests.request(
                method,
                self.base_url + path,
                auth=self.auth,
                verify=True,
                timeout=(10, 60),
                allow_redirects=False,
                **kwargs,
            )
            if not 200 <= response.status_code < 300:
                raise XrayError(f'Jira/Xray {method} failed with HTTP {response.status_code}; no automatic retry')
            value = response.json()
            if not isinstance(value, dict):
                raise ValueError('object required')
            return value
        except (requests.RequestException, ValueError) as exc:
            raise XrayError(
                f'Jira/Xray {method} response unavailable ({type(exc).__name__}); no automatic retry'
            ) from None

    def validate(self, execution, create):
        config = self.config
        project = config['project']
        if not re.fullmatch(re.escape(project) + r'-[1-9][0-9]*', execution or ''):
            raise XrayError('An explicit Test Execution key in the configured project is required')
        value = self.request('GET', f'/rest/api/2/project/{project}')
        if value.get('key') != project:
            raise XrayError('Jira project does not match configured project')
        value = self.request('GET', f'/rest/api/2/issue/{execution}', params={'fields': 'project,issuetype'})
        fields = value.get('fields', {})
        if (
            value.get('key') != execution
            or fields.get('project', {}).get('key') != project
            or fields.get('issuetype', {}).get('id') != config['execution_issue_type']
        ):
            raise XrayError('Target issue is not the configured Test Execution type/project')
        required = ['BROWSE_PROJECTS', 'EDIT_ISSUES'] + (['CREATE_ISSUES'] if create else [])
        permissions = self.request(
            'GET', '/rest/api/2/mypermissions', params={'issueKey': execution, 'permissions': ','.join(required)}
        ).get('permissions', {})
        if any(permissions.get(key, {}).get('havePermission') is not True for key in required):
            raise XrayError('Required Jira project/execution permissions are not confirmed')
        if not create:
            return
        metadata = {}
        start = 0
        for _ in range(100):
            page = self.request(
                'GET',
                f'/rest/api/2/issue/createmeta/{project}/issuetypes/{config["test_issue_type"]}',
                params={'startAt': start, 'maxResults': 100},
            )
            values = page.get('values')
            if not isinstance(values, list) or page.get('startAt') != start:
                raise XrayError('Unsupported Jira create metadata pagination')
            for field in values:
                if not isinstance(field, dict) or not isinstance(field.get('fieldId'), str):
                    raise XrayError('Invalid Jira create field metadata')
                metadata[field['fieldId']] = field
            if page.get('isLast') is True:
                break
            if not values:
                raise XrayError('Incomplete Jira create metadata')
            start += len(values)
        else:
            raise XrayError('Jira create metadata exceeds supported page limit')
        proposed = creation_fields(config, '0' * 64)
        if any(key not in metadata for key in proposed):
            raise XrayError('Configured fields are not available on the Test create screen')
        if any(
            field.get('required') and not field.get('hasDefaultValue') and key not in proposed
            for key, field in metadata.items()
        ):
            raise XrayError('Required Jira creation fields are missing; configure extra_fields')
        allowed = metadata[config['test_type_field']].get('allowedValues', [])
        if not any(isinstance(value, dict) and value.get('value') == 'Generic' for value in allowed):
            raise XrayError('Configured Test Type field does not explicitly offer Generic')

    def verify(self, key, identity):
        config = self.config
        if not isinstance(key, str) or not re.fullmatch(re.escape(config['project']) + r'-[1-9][0-9]*', key):
            raise XrayError('Returned Test key is outside the configured project')
        expected = creation_fields(config, identity)
        value = self.request('GET', f'/rest/api/2/issue/{key}', params={'fields': ','.join(expected)})
        fields = value.get('fields', {})
        test_type = fields.get(config['test_type_field'])
        if (
            value.get('key') != key
            or fields.get('project', {}).get('key') != config['project']
            or fields.get('issuetype', {}).get('id') != config['test_issue_type']
            or not (isinstance(test_type, dict) and test_type.get('value') == 'Generic')
            or fields.get(config['definition_field']) != expected[config['definition_field']]
            or f'pytest-case-{identity}' not in fields.get('labels', [])
        ):
            raise XrayError('Existing Test identity/project/type mismatch; no issue was modified')
        return key

    def find(self, identity):
        value = self.request(
            'GET',
            '/rest/api/2/search',
            params={
                'jql': f'project = "{self.config["project"]}" AND labels = "pytest-case-{identity}"',
                'fields': 'key',
                'maxResults': 2,
                'startAt': 0,
            },
        )
        issues, total = value.get('issues'), value.get('total')
        if not isinstance(issues, list) or type(total) is not int or total != len(issues) or total > 1:
            raise XrayError('Ambiguous or incomplete Test identity search; no creation allowed')
        return self.verify(issues[0].get('key'), identity) if issues else None

    def resolve(self, journal, identity, create):
        record = journal.data['cases'].get(identity)
        if record and record.get('key'):
            key = self.verify(record['key'], identity)
            if record['state'] != 'confirmed':
                journal.save(identity, 'confirmed', key)
            return key
        found = self.find(identity)
        if found:
            journal.save(identity, 'confirmed', found)
            return found
        if record:
            raise XrayError('Uncertain prior Test creation; reconcile the pending map record before any retry')
        if not create:
            raise XrayError('Case has no Test mapping; explicit --xray-create-tests is required')
        journal.save(identity, 'pending')
        value = self.request('POST', '/rest/api/2/issue', json={'fields': creation_fields(self.config, identity)})
        key = value.get('key')
        if not isinstance(key, str) or not re.fullmatch(re.escape(self.config['project']) + r'-[1-9][0-9]*', key):
            raise XrayError('Create response has no valid Test key; pending mapping retained')
        journal.save(identity, 'pending', key)
        self.verify(key, identity)
        journal.save(identity, 'confirmed', key)
        return key

    def publish(self, execution, tests):
        response = self.request(
            'POST', '/rest/raven/2.0/import/execution', json={'testExecutionKey': execution, 'tests': tests}
        )
        execution_response = response.get('testExecIssue')
        test_response = response.get('testIssues', {})
        if not isinstance(execution_response, dict) or not isinstance(test_response, dict):
            raise XrayError('Malformed Xray import acknowledgement; reconcile execution before retrying')
        if response.get('errors') or response.get('error') or test_response.get('error'):
            raise XrayError('Xray reported a partial/failed import; reconcile execution before retrying')
        if execution_response.get('key') != execution:
            raise XrayError('Import response does not confirm chosen Test Execution; do not blindly retry')
