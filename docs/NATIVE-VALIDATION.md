# Native iterations are outside the 1.0.0 model

The plugin creates or reuses **separate Generic Test issues** for individual pytest
cases, then imports their independent results by key. It does not send native
iteration rows, datasets or experimental iteration payloads. There is no fallback
to comments as a representation of distinct Test issues.

No live Xray 8.5.3-j10 validation has occurred. Future native integration would need
separate user agreement and authoritative version-specific evidence; older research
probes in repository history are not current usage instructions or validation.
See [server compatibility](SERVER-COMPATIBILITY.md) for required live checks of the
actual independent-Test workflow. Routine checks use synthetic local HTTP fixtures.
