# Authorized 1.0.0 per-case Generic Tests

Michael explicitly approved a breaking 1.0.0 integration: create and reuse one
Jira Xray Generic Test issue for each selected pytest parameter combination,
then import each independent result into the explicitly chosen Test Execution.
Use deterministic project/logical-test/stable-case identity without exposing raw
parameter values or IDs in summaries by default. Offline planning is independent
of authentication and explicit permission to create issues. Validate configuration,
permissions and exact identity; fail closed on uncertain creation, conflicting
mapping, concurrent writers and partial results. xdist workers never create issues.
Do not modify or delete existing Jira issues. Ordinary unique manual mappings remain
useful; no shared-key aggregation fallback or migration guide is requested.

Target Jira Server/DC and Generic Tests on Xray 8.5.3-j10, using documented Jira
issue creation and Xray JSON keyed import. Synthetic fixtures are not live server
validation. No workplace access, credentials, permission changes or security bypass.
No changes to paused PR47 or PR42. Preserve their evidence and all historical proof.

Update all current usage, API, compatibility, privacy, failure and release docs,
site generators and installed tutorial checks for fresh 1.0.0 use. Preserve workflow
security and exact artifact gates; version substitutions only where required.
Obtain independent code/harness review and separate parent-coordinated docs review
with findings corrected and rechecked before merge or publication. Draft PR first,
exact-head green CI, protected PR merge only, then existing trusted release and
Pages flows with public artifacts/install/provenance/docs verification. Never retry
historical Forbidden artifact 44710901682. Stop after this release iteration.
