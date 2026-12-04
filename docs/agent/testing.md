# Setup, verification and measured limits

Use Python 3.12+ in a fresh environment. Do not co-install upstream pytest-jira-xray.
Setup installs public development tools; it does not create credentials or call Jira:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e . -r requirements-tests.txt -r requirements-docs.txt build==1.6.1 wheel==0.48.0 twine==7.0.0 'readme-renderer[md]' playwright==1.64.0
python tools/install_build_dependencies.py
python -m playwright install chromium
```

For optional static diagnostics, use existing declared tools:

```sh
python -m pip install ruff==0.14.3 mypy==1.18.2 types-requests==2.33.0.20261006
```

PowerShell uses `.venv\Scripts\Activate.ps1`. Linux/macOS are the documented
shell examples; CI is Linux. Python 3.12, 3.13 and 3.14 are the existing matrix.
Set `CHROMIUM_PATH` to an installed Chromium when appropriate. The browser script
uses a temporary local server at the real Pages base path, not the hosted site.

Run a profile with `python tools/agent.py check --profile NAME`:

| Profile | Actual verification |
| --- | --- |
| `harness` | Nonempty stdlib unittest lifecycle/negative fixtures and architecture boundary checks. |
| `tests` | Existing `python -m pytest -q`, including the new harness tests. |
| `offline` | `tools/reproduce.py src --details` and `tools/validate_offline.py`. |
| `package` | Existing build, Twine checks, fresh owned venv, wheel install and all README examples/metadata. Requires package-index access for that venv's dependencies. |
| `docs` | Existing generator, strict MkDocs build, link check, desktop/mobile Chromium check. |
| `lint-baseline` | Existing Ruff rules across src/tests/tools; diagnostic, not a claimed green gate. |
| `type-baseline` | Existing mypy configuration across src/tests; diagnostic. |

Each profile uses fixed argv, fails on a nonzero/timeout/missing executable, and
writes JSON plus logs under `.harness/evidence`. It records the task, tested HEAD,
relevant content digest, exact normalized commands, status, exit codes and time.
Package checks recreate only the harness-owned `.harness/installed` environment.
Do not put work there. No command deletes tracked files, deploys or publishes.

## Baseline audit, 2026-10-16

At `8160bec9fb777fc86c28985040f8e4a46253dc6f` the working tree and remote main were
clean and equal; version is 0.1.3. Release CI recorded 115 tests and 14 installed
README commands on Python 3.12–3.14. That is historical evidence, not a new run.
There was no AGENTS.md, .agents skill, task ledger, tox/pre-commit config or shared
check entry point. Existing docs described API/report behavior but no module map.
`docs/VALIDATION.md` records an earlier 69-test validation and is now labeled historical.

Measured static baseline: mypy 1.18.2 reported no issues in 25 source files.
Ruff 0.14.3 reports five pre-existing issues: case_report.py line length, and
import order/line length in check_docs_browser.py and prepare_docs_site.py.
This harness does not rewrite runtime or hide those findings. Its own new files
must pass Ruff. Broad lint remediation is a separately scoped follow-up.

Dependency lower bounds and transitive dependencies are not a lockfile. Build
versions and docs tools are pinned, source archive metadata is normalized, and
CI/publisher hashes protect actual released files. Prior local and CI wheels
had different archive bytes despite identical member contents: do not promise
cross-host bitwise reproducibility. Record resolved versions with release evidence.

## October 26 action maintenance

PR #32 updates checkout to the immutable v7.0.1 SHA. Official
[checkout documentation](https://github.com/actions/checkout/blob/v7.0.1/README.md)
requires a Node 24 capable runner (2.327.1+); these workflows use GitHub-hosted
ubuntu-latest. Credential persistence remains disabled. The release workflow
checks out explicit main and never opts into unsafe fork checkout. Current
[release notes](https://github.com/actions/checkout/releases/tag/v7.0.1) document
the security/default-input fixes. No runtime usage commands change.

PR #33 updates setup-python to its immutable v7.0.0 SHA. Official
[release notes](https://github.com/actions/setup-python/releases/tag/v7.0.0)
describe the ESM migration and removal of the unused pip-install input. The
[README](https://github.com/actions/setup-python/blob/v7.0.0/README.md) retains
the Node24 runner requirement. Explicit Python versions (3.12–3.14) and current
installation commands remain unchanged; no token, permission or cache expansion.

PR #34 updates download-artifact to its immutable v8.0.2 SHA. Its official
[README](https://github.com/actions/download-artifact/blob/v8.0.2/README.md)
supports artifact IDs from upload-artifact v4+ and fails digest mismatches by
default. This repository runs on GitHub.com, not unsupported GHES. The Python
3.12 CI job now downloads its uploaded wheel/sdist by ID with merge-multiple,
compares the exact file set and SHA256 values with a separate pre-upload record,
and reinstalls the downloaded wheel to run all guide commands. This exercises
the publisher handoff without dispatching publication, supplying a personal token, entering
the pypi environment or changing workflow permissions. Other matrix jobs retain
their existing package checks. The publisher's existing hashes and opt-in remain.

PR #35 aligns setuptools 84.2.0 in pyproject.toml, test/publisher installation
commands and the development command above. The release builder deliberately
uses --no-isolation, so its installed backend must satisfy the exact build-system
requirement; updating only the manifest causes a missing-dependency build failure.
The [official setuptools history](https://setuptools.pypa.io/en/latest/history.html#v84-2-0)
describes the 84.2.0 packaging/extension updates. This project builds a pure-Python
wheel and verifies its full metadata and installed guide on Python 3.12–3.14.
This maintenance does not change package version, runtime dependencies or user
commands and does not authorize publishing another 0.1.10 distribution.

## October 30 build setup correction

`python tools/install_build_dependencies.py` installs the checkout’s
`[build-system].requires` using the active Python interpreter. CI, publisher setup
and the full beginner guide use this same command instead of copying the backend
pin. Re-run setup after changing the manifest; installation failures stop the job.
The existing non-isolated builder still checks its dependencies. No backend update,
workflow permission, publication or package version change is included.

The [PyPA specification](https://packaging.python.org/en/latest/specifications/pyproject-toml/#declaring-build-system-dependencies-the-build-system-table)
defines these requirements as the dependencies needed to execute the build system.
This helper is for this repository’s explicit manifest, not a general build frontend.

## November 1 PR38 dependency verification

The setup commands above remain valid: install the test/docs requirements and
run `python tools/install_build_dependencies.py` after changing the checkout.
Do not copy a backend pin into workflow commands. PR38 selects coverage 7.17.0,
setuptools 84.2.1 and Material 9.8.0; package/runtime versions and options are unchanged.

- [Coverage 7.17.0](https://github.com/coveragepy/coveragepy/releases/tag/7.17.0)
  requires Python 3.11+, within this project's 3.12–3.14 matrix. Its parallel-data
  and branch-accounting corrections require the actual coverage job, not just pytest.
- [Setuptools 84.2.1](https://setuptools.pypa.io/en/latest/history.html#v84-2-1)
  fixes extension/ABI tagging. This pure-Python package still needs its wheel/sdist,
  metadata and installed-guide checks with the declared backend.
- [Material 9.8.0](https://github.com/squidfunk/mkdocs-material/releases/tag/9.8.0)
  requires Python 3.11+ and raises security-related dependency minimums. This site
  does not use the removed recommended RSS/redirects extras. Validate strict build,
  links, desktop/mobile navigation, search and theme switching. The upstream
  May 5, 2027 end-of-life notice remains visible; no theme migration is included.

Main already contains the user-merged setup-python 7.1.0, upload-artifact 7.0.2
and PyPI publishing action 1.14.3 pins. PR38 preserves those exact workflows and
controls. CI's nonpublishing artifact handoff tests the current upload/download
pair. The completed October 30 ledger is archived at its accepted commit; its old
proofs do not certify the new pins. A fresh task, receipts and independent review
are required before merge. No publishing workflow is dispatched for verification.

## November 6 docs-checker regression

Run `python -m pytest -q tests/test_docs_links.py` for normal and optimized-mode
positive/negative controls. Missing targets, missing fragments and a missing
search index must exit nonzero without PASS even under -O/-OO. The full docs
profile keeps its normal invocation, strict build, link and local browser checks.
The [Python assert specification](https://docs.python.org/3/reference/simple_stmts.html#the-assert-statement)
explains why assertions cannot enforce these unconditional validation gates.
No runtime, dependencies, publishing or workflow permissions are changed.

## Selected-test runtime regression (0.1.11)

`tests/test_selected_markers.py` covers -k/-m selection in serial and xdist,
excluded duplicates/malformed markers, and selected duplicate controls before
fixtures. The unchanged plugin fails 12 selection tests; the scoped hook-ordering
fix makes them pass. Existing key/defect/duplicate validation tests remain gates.
The installed README checker now executes 17 commands, including selected serial
and xdist previews with HTTP blocked. The only checker change validates these new
usage commands. Official [pytest hook ordering documentation](https://docs.pytest.org/en/stable/how-to/writing_hook_functions.html#hook-function-ordering-call-example)
describes trylast collection hooks. This guarantees ordering after standard
pytest filters, not every third-party late hook or wrapper.

## November 20 offline failure diagnostic candidate

`tests/test_offline_failure_summary.py` runs real subprocesses with HTTP blocked.
Directory and regular-file parent failures cover passing/failing tests in serial
and xdist, unchanged exit codes, retained file errors, preserved existing content
and temporary-file cleanup. Success controls retain the generated-report message.
The eight failure cases fail against unchanged main; both success controls pass.
Existing `test_xray_plugin.py` online failure and `test_report_cleanup.py` cases
remain required controls. This candidate is unreleased; no workplace validation.


## PR46 bounded artifact visibility continuation (no publication)

The failed current CI logs show an upload ID absent from the immediate downloader
listing. The pinned downloader lists artifacts with `latest: true` before filtering
IDs; rerun names must therefore be unique per attempt. Distribution artifacts now
include the run-attempt suffix; the download still uses the exact upload output ID.

A test-workflow-only metadata guard uses GitHub's documented public
[run-artifact endpoint](https://docs.github.com/en/rest/actions/artifacts#list-workflow-run-artifacts),
without authentication or new permissions. It checks exact ID, attempt-specific
name, run, repository, head SHA and uploaded ZIP digest. Only a successful empty
listing is retried: four requests, two seconds between them, five-second request
timeouts. HTTP errors (including 401/403/404/429), TLS/transport errors, malformed
metadata and mismatched provenance/digests fail immediately. No fallback lookup,
ignored failure or checksum relaxation. The pinned downloader and subsequent exact
file-set/SHA256/installed-guide checks remain unchanged. The publisher is untouched.

Run `python -m pytest -q tests/test_artifact_visibility.py` to exercise the exact
inline workflow guard using synthetic responses. The interleaved no-capture
benchmark uses seven warmed AB/BA pairs per workload and compares entire payloads
after timestamp-only normalization. No publisher, tag or approval dispatch is
allowed in this continuation; merging runs tests/docs/harness, not publication.

## December 4 development/docs dependency revalidation

A maintainer candidate carries the two updates separately from untouched PR #42.
The prior accepted ledger was archived from `a49206c`, explicitly reopened before
any pin change, and retained as history. The new task protects both updated
requirement files and all runtime/tests/tools/workflows; fresh evidence is required.

Official [coverage 7.18.0 notes](https://github.com/coveragepy/coveragepy/releases/tag/7.18.0)
describe report-context, HTML context-refresh and branch-tracing corrections, plus
source glob support. Run `python tools/measure_coverage.py` to exercise actual
subprocess measurement and report generation; preserve its exact source/runner
provenance rather than compare percentages from different revisions blindly.

[Material 9.8.1](https://github.com/squidfunk/mkdocs-material/releases/tag/9.8.1)
updates upstream build/container dependencies;
[9.8.2](https://github.com/squidfunk/mkdocs-material/releases/tag/9.8.2) fixes a
privacy-plugin path traversal. The repository enables only the search plugin;
no privacy-plugin exposure or workplace compromise is claimed. Strict builds,
links, search, theme, mobile navigation and installed tutorial commands remain
gates. No theme migration, runtime dependency change or PyPI release is included.
