# GitHub Hardening

- CI uses read-only permissions.
- Concurrent pushes cancel older CI runs for the same ref.
- CI validates Python 3.13 and 3.14.
- CI performs an archive smoke test.
- Release workflow only runs on version tags.
- Release workflow verifies archive contents before publishing.
