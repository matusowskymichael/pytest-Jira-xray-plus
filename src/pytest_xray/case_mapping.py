"""Private deterministic case identities and a fail-closed local creation journal.

The journal serializes writers on one filesystem; it is not a Jira uniqueness
constraint. All creators must share it or be externally serialized.
"""

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from pytest_xray.exceptions import XrayError


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode()
    ).hexdigest()


def case_identity(project, namespace, logical_test, parameter_id):
    return fingerprint(['pytest-xray-case-v1', project, namespace, logical_test, parameter_id])


def load_case_config(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise XrayError('Cannot read case configuration JSON') from None
    patterns = {
        'project': r'[A-Z][A-Z0-9_]*',
        'test_issue_type': r'[0-9]+',
        'execution_issue_type': r'[0-9]+',
        'test_type_field': r'customfield_[0-9]+',
        'definition_field': r'customfield_[0-9]+',
    }
    if not isinstance(value, dict) or set(value) - {*patterns, 'namespace', 'extra_fields'}:
        raise XrayError('Unknown case configuration fields')
    for field, pattern in patterns.items():
        if not isinstance(value.get(field), str) or not re.fullmatch(pattern, value[field]):
            raise XrayError(f'Invalid case configuration: {field}')
    if not isinstance(value.get('namespace'), str) or not value['namespace'].strip():
        raise XrayError('Case configuration requires a stable suite namespace')
    if value['test_type_field'] == value['definition_field']:
        raise XrayError('Test type and Generic definition fields must differ')
    extra = value.setdefault('extra_fields', {})
    protected = {'project', 'issuetype', 'summary', 'labels', value['test_type_field'], value['definition_field']}
    if not isinstance(extra, dict) or protected.intersection(extra):
        raise XrayError('extra_fields cannot override case identity or type')
    return value


def creation_fields(config, identity):
    return {
        **config['extra_fields'],
        'project': {'key': config['project']},
        'issuetype': {'id': config['test_issue_type']},
        'summary': f'pytest case {identity}',
        'labels': [f'pytest-case-{identity}'],
        config['test_type_field']: {'value': 'Generic'},
        config['definition_field']: f'pytest-xray-case-v1:{identity}',
    }


class MappingJournal:
    """Lock and persist intent before any potentially successful create request."""

    def __init__(self, path, binding):
        self.path = Path(path).expanduser().resolve()
        self.lock = self.path.with_name(self.path.name + '.lock')
        self.binding = fingerprint(binding)
        self.data = {'schema_version': 1, 'binding': self.binding, 'cases': {}}
        self.owned = False

    def __enter__(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            self.owned = True
            with os.fdopen(fd, 'w') as stream:
                stream.write('Active case-map writer. Do not remove until its process has stopped.\n')
                stream.flush()
                os.fsync(stream.fileno())
            if self.path.exists():
                self.data = json.loads(self.path.read_text(encoding='utf-8'))
            if (
                not isinstance(self.data, dict)
                or self.data.get('schema_version') != 1
                or self.data.get('binding') != self.binding
                or not isinstance(self.data.get('cases'), dict)
            ):
                raise XrayError('Case map schema or server/configuration binding mismatch')
            keys = []
            for identity, record in self.data['cases'].items():
                if (
                    not re.fullmatch('[0-9a-f]{64}', identity)
                    or not isinstance(record, dict)
                    or record.get('state') not in {'pending', 'confirmed'}
                ):
                    raise XrayError('Invalid case map record')
                key = record.get('key')
                if key is not None:
                    if not isinstance(key, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]*-[1-9][0-9]*', key):
                        raise XrayError('Invalid mapped Test key')
                    keys.append(key)
                elif record['state'] == 'confirmed':
                    raise XrayError('Confirmed case map record has no Test key')
            if len(keys) != len(set(keys)):
                raise XrayError('Case map assigns one Test to multiple cases')
            return self
        except (OSError, ValueError) as exc:
            self.__exit__(None, None, None)
            raise XrayError(f'Cannot lock/read case map ({type(exc).__name__}); preserve pending records') from None
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def save(self, identity, state, key=None):
        self.data['cases'][identity] = {'state': state, **({'key': key} if key else {})}
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(self.data, stream, indent=2, sort_keys=True)
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            temporary = None
            # Persist the rename on systems supporting directory fsync.
            if os.name != 'nt':
                fd = os.open(self.path.parent, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        except OSError:
            raise XrayError('Cannot durably save case map; no further network writes are safe') from None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def __exit__(self, *args):
        if self.owned:
            self.lock.unlink()
            self.owned = False
