# Published 1.0.0 — verification and remaining limits

[PyPI 1.0.0](https://pypi.org/project/pytest-jira-xray-plus/1.0.0/) was published on
December 4, 2026 from commit `a9c8ba6b23551650bc4552f6a31e07034e2a3914`.
The [GitHub release](https://github.com/matusowskymichael/pytest-Jira-xray-plus/releases/tag/v1.0.0)
records the same commit and public wheel/sdist hashes. Do not resume historical
candidate instructions or dispatch another release to clear old pending notes.

- [Independent acceptance](agent/evidence/XRAY-CASES-001-24dde76-independent-review.json)
  and separate documentation review preceded PR48 merge. Release-source checks
  passed 679 tests plus 19 subtests, all five profiles and exact-head/main CI.
- [Trusted publication](https://github.com/matusowskymichael/pytest-Jira-xray-plus/actions/runs/47309133159)
  and [verified tag/release workflow](https://github.com/matusowskymichael/pytest-Jira-xray-plus/actions/runs/47309736912)
  succeeded. Public wheel and sdist installation and the installed tutorial passed.
  Published provenance subjects matched public hashes and the configured publisher.
- Synthetic checks exercise serial/xdist case creation, reuse, independent result
  import, privacy, incomplete collection, locks and uncertain/partial failure.
  Loopback fixtures simulate Jira/Xray responses; they are not a real Xray server.
- The local download of publisher artifact `15828232770` returned Forbidden.
  It was not retried or retrieved by another route; a local publisher-ZIP comparison
  remains unverified. The successful hosted verification is separate evidence,
  not a claim that this local check passed. Historical artifact `44710901682`
  remains off limits too.

**Live Xray 8.5.3-j10 Generic Test creation/import remains unverified.** No workplace
server, real Jira data or credentials were used. Custom Automatic type mapping,
native iterations/datasets and distributed uniqueness are not established.
Publication does not replace authorized live validation before production adoption.
Current documentation-only maintenance does not change the published artifacts.
