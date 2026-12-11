# Server compatibility — published 1.0.0

Jira plus Xray are required. The intended target is Generic Tests on on-premises
Xray **8.5.3-j10**, but this exact installed server/version has not been tested.
No workplace server, private data or credentials are used during development.

Automatic creation uses Jira REST v2 create metadata/issue APIs and Xray Server/DC
`/rest/raven/2.0/import/execution` keyed JSON. Configure actual issue type IDs,
custom field IDs and all required creation fields; never copy synthetic numeric
IDs as production configuration. Generic must be explicitly available. A custom
Automatic type is not assumed to be Generic. Cloud, native iterations/datasets,
distributed uniqueness and silent fallback to shared-key comments are unsupported.

Current automatic collection supports static pytest parametrization with explicit
unique string IDs on every axis. Dynamic metafunc parametrization and
callable/default IDs are rejected pending a reliable explicit identity contract.
Ordinary manual key mapping remains separate and does not create issues.

The client validates project/execution type, basic Jira permissions and exact
existing identity; this cannot prove all Xray-specific permissions or field plugin
representations. Metadata shape/type differences fail closed. An authorized live
validation must confirm creation, exact reuse, independent PASS/FAIL/ABORTED import,
permission denial and uncertainty handling before production adoption.

Use one durable shared map with serialized creators. Its lock protects one map on
a filesystem, not independent maps or all Jira callers. Search may lag creation.
Pending intent blocks automatic recreation after an uncertain response; multiple
matches or a modified/moved mapped issue require operator reconciliation.

TLS verification and redirects are strict. HTTP is allowed only on loopback for
synthetic fixtures. No automatic write retries, cleanup of server issues, settings
changes or credential creation occur. Import failure may be partial; inspect the
execution before deciding to rerun.

Version [1.0.0 was published](https://pypi.org/project/pytest-jira-xray-plus/1.0.0/)
on December 4, 2026. Offline tests and loopback simulated Jira/Xray fixtures verify
client behavior, including distinct per-case keys and results; they do not prove
compatibility with a deployed server. Package publication is complete, while
live Xray 8.5.3-j10 validation remains unverified. See
[release verification and its limits](RELEASE-READINESS.md).
