# Validate independent cases offline

Start with the [fresh-install guide](../README.md). From a development environment:

```sh
python tools/validate_offline.py
```

The synthetic two-case probe blocks HTTP and sockets, verifies separate PASS/FAIL
records and exact stable identity under reversed collection input order. It does
not create Jira issues or prove server compatibility. The installed README checker
also runs create/reuse/keyed import against a loopback fixture; it never contacts a
workplace server. Use the five [harness profiles](agent/testing.md) for release
verification, plus independent review and exact-head CI. No native iteration
research is part of this release. See [server limits](SERVER-COMPATIBILITY.md).
