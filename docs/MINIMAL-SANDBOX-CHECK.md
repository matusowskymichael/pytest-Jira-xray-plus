# Optional authorized live validation — not performed

Development and release checks use synthetic data only. Nobody needs to send
credentials, server URLs, real issue keys or workplace data to maintainers.
Exact Xray 8.5.3-j10 behavior remains unverified until a separately authorized
operator tests it in a disposable matching-version sandbox.

Use the fresh-install README with synthetic cases, actual administrator-confirmed
field/type IDs, a disposable existing Test Execution and one authoritative map.
Confirm two distinct Generic Tests and independent PASS/FAIL results. Rerun in
reuse-only mode and confirm no extra Tests. Confirm skipped case ABORTED separately.
Check permission denial, required fields and a locally simulated uncertain response
without blindly replaying writes. Record only sanitized outcomes and version/type
facts. Do not modify existing Test specifications to make a check pass.

If no authorized sandbox exists, record not attempted. No native iteration probes,
comment fallback or custom Automatic-to-Generic assumption are needed. The plugin
cannot establish cross-host uniqueness; serialize all creators and preserve pending
map records. See [compatibility](SERVER-COMPATIBILITY.md).
