# 1.0.0 release readiness — not yet accepted

Public PyPI is 0.1.13 as checked December 4, 2026; version 1.0.0 is unused.
This candidate changes the runtime model to independent Generic Tests per case.
Do not publish until all current-source gates and both independent reviews pass.

- Focused synthetic CLI tests cover serial/xdist create, reuse, independent import,
  private offline planning, selection, skipped results, collection failure, locks,
  uncertain creation and conflicting identity. See current profile receipts for
  final counts; early passes are not aggregate acceptance.
- Remaining: complete regressions, full harness/tests/offline/package/docs profiles,
  wheel and sdist installation/tutorial, exact-head CI, independent code acceptance,
  separate parent-coordinated documentation review and correction recheck.
- Only then protected PR merge, integrated main CI, existing trusted publishing,
  exact release artifact provenance/hash checks, public PyPI installation, tag/release
  and gated Pages publication with normally verified HTTPS checks.

No live Jira/Xray proof is claimed. Exact 8.5.3-j10 Generic creation/import remains
unverified. No permissions/workflow security changes or production access are
allowed. Never retry or find another route to forbidden historical artifact
44710901682. Historical release evidence stays attached to its original source.
