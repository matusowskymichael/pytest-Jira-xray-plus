"""The site must display current release notes as well as older fork notes."""

import shutil
import subprocess
import sys
from pathlib import Path


def test_generated_changelog_contains_current_and_unreleased_notes(tmp_path):
    root = Path(__file__).parents[1]
    for name in ['README.md', 'CHANGELOG.rst', 'docs/CASE-REPORT.md', 'tools/prepare_docs_site.py']:
        destination = tmp_path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, destination)
    shutil.copytree(root / 'website', tmp_path / 'website')
    subprocess.run([sys.executable, str(tmp_path / 'tools/prepare_docs_site.py')], check=True, capture_output=True)
    rendered = (tmp_path / '.docs-source/project/changelog.md').read_text()
    assert '## 1.0.0 [2026-12-04]' in rendered
    assert 'independent Generic Test' in rendered
    assert rendered.index('## Unreleased') < rendered.index('## 1.0.0') < rendered.index('## 0.1.13')
    assert '## Unreleased' in rendered and 'explicit permission confirmation' in rendered
    assert '## 0.1.9 [2026-10-17]' in rendered and 'Omit xdist worker-header-only comments' in rendered
    assert 'Preserve opt-in reports when integer parameters' in rendered
    assert 'Create missing parent folders' in rendered
    assert 'Avoid repeated linear Test-key scans' in rendered
    assert 'Reject empty or whitespace-only upload base URLs' in rendered
    assert '## 0.1.8 [2026-10-17]' in rendered and 'Report expected path expansion' in rendered
    assert '## 0.1.7 [2026-10-17]' in rendered and 'Classify disallowed duplicate Test keys' in rendered
    assert '## 0.1.6 [2026-10-16]' in rendered and 'shared README badges' in rendered
    assert '## 0.1.5 [2026-10-16]' in rendered and 'Validate malformed defects' in rendered
    assert '## 0.1.4 [2026-10-16]' in rendered and '## 0.1.3 (2026-10-15)' in rendered
    assert '0.9.4 [2026-04-24]' not in rendered
    assert (
        rendered.index('## Unreleased')
        < rendered.index('## 0.1.9')
        < rendered.index('## 0.1.8')
        < rendered.index('## 0.1.7')
        < rendered.index('## 0.1.6')
        < rendered.index('## 0.1.5')
        < rendered.index('## 0.1.4')
    )


def test_uv_guide_is_generated_and_links_both_install_paths(tmp_path):
    root = Path(__file__).parents[1]
    for name in ['README.md', 'CHANGELOG.rst', 'docs/CASE-REPORT.md', 'tools/prepare_docs_site.py']:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)
    shutil.copytree(root / 'website', tmp_path / 'website')
    subprocess.run([sys.executable, str(tmp_path / 'tools/prepare_docs_site.py')], check=True, capture_output=True)
    guide = (tmp_path / '.docs-source/guides/uv.md').read_text()
    assert guide == (root / 'website/guides/uv.md').read_text()
    for command in [
        'uv init --python 3.12 xray-demo',
        'uv add --dev pytest pytest-jira-xray-plus',
        'uv run pytest -q --xray-case-config=case-config.json --xray-case-plan=plan.json',
    ]:
        assert command in guide
    assert 'uv.lock' in guide and 'no Test keys and cannot be uploaded' in guide
    assert '../tutorial/install.md' in guide and '../tutorial/upload.md' in guide
    overview = (tmp_path / '.docs-source/tutorial/index.md').read_text()
    assert '../guides/uv.md' in overview and '(install.md)' in overview
    install = (tmp_path / '.docs-source/tutorial/install.md').read_text()
    assert 'python -m venv .venv' in install and 'uv init' in install
    assert 'guides/uv.md' in (root / 'mkdocs.yml').read_text()


def test_published_status_and_ci_plan_safety_are_current():
    root = Path(__file__).parents[1]
    compatibility = (root / 'docs/SERVER-COMPATIBILITY.md').read_text()
    readiness = (root / 'docs/RELEASE-READINESS.md').read_text()
    assert 'published 1.0.0' in compatibility
    assert 'Full release gates remain pending' not in compatibility
    assert 'not yet accepted' not in readiness and 'version 1.0.0 is unused' not in readiness
    assert 'Loopback fixtures simulate Jira/Xray responses' in readiness
    assert 'Live Xray 8.5.3-j10 Generic Test creation/import remains unverified' in readiness
    for path in ['README.md', 'website/guides/uv.md']:
        guide = (root / path).read_text()
        assert 'initially absent' in guide and 'exit 1' in guide and 'invocation' in guide
