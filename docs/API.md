# 1.0.0 API decision record

Automatic case mapping uses Jira Server/DC issue creation followed by Xray JSON
import with explicit Test keys. Each selected combination gets its own Test and
independent result; no native iteration or comment representation replaces it.

## Protocol

1. Compute a versioned SHA-256 identity from project, namespace, logical test and
   structured parameter identity (specified below). Never send raw parameters/IDs by default.
2. Acquire the authoritative local map lock before online reads/writes. Check Jira
   project, selected execution type, project permissions and paginated create
   metadata for configured Test issue/field IDs and the Generic value.
3. Verify each mapped key by exact project/type/definition/identity label. For an
   unmapped case, search the exact label and verify the full definition; reject
   multiple matches or mismatches. Never match summaries or change existing Tests.
4. Only with explicit creation permission and serialized-writer assertion, persist
   pending intent before POST `/rest/api/2/issue`. Persist the returned key, verify
   it, then confirm. An uncertain outcome is never automatically resubmitted.
5. Resolve every case before POST `/rest/raven/2.0/import/execution`, using the
   chosen `testExecutionKey` and separate `tests[].testKey/status` entries. A partial
   creation failure retains mapping progress but withholds import. An import can
   have side effects before failing; no automatic retry/rollback is provided.

## Identity encoding

The canonical JSON array is `["pytest-xray-case-v1", project, namespace,
logical_test, parameter_identity]`, serialized with sorted object keys, ASCII
escaping and compact separators, then SHA-256 hashed. `logical_test` combines
pytest's parent node ID and original function name. `parameter_identity` is null
for ordinary tests; otherwise it contains `parameters` (insertion-ordered
`callspec.params` names), `axes` (sorted groups of sorted parameter names, including
fixture axes), and `ids` (ordered `callspec._idlist` components). Raw values are
not inputs. Parameter renames/order and stacked-axis order can change the hash,
even when the same values are exercised. Row reordering with matching stable IDs
preserves identity. The README's `test_pair` example demonstrates decorator order;
keep this structure stable to reuse a Test rather than authorize a new one.

## Why not create through Xray testInfo?

Xray documents creation/matching by Generic definition through `testInfo`, but it
can update existing Test specifications. Explicit Jira creation plus verified-key
import makes the no-edit boundary visible. Neither protocol establishes global
uniqueness or replay safety. Jira labels and search are not uniqueness constraints.
One map and externally serialized creators are required; independent map copies
cannot be detected reliably and are unsupported.

## Official references and limits

- [Jira create issue and metadata](https://developer.atlassian.com/server/jira/platform/jira-rest-api-example-create-issue-7897248/)
- [Jira DC 10 metadata endpoints](https://developer.atlassian.com/server/jira/platform/rest/v10006/api-group-issue/)
- [Xray Server/DC JSON execution import](https://getxraydocs.atlassian.net/wiki/spaces/XRAY/pages/301406948)
- [Xray Generic definition matching](https://getxraydocs.atlassian.net/wiki/spaces/XRAY/pages/1813184538/Using%2BXray%2BJSON%2BFormat%2Bto%2BImport%2BExecution%2BResults)

These establish documented API intent, not validation of an installed Xray
8.5.3-j10 instance, custom Automatic type or concurrent behavior. Synthetic fixtures
exercise the client contract only. Cloud creation and native iteration import are
not implemented. Historical 0.x behavior is recorded in changelog and immutable
release/evidence history, not the current usage contract.
