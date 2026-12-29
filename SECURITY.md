# Security reporting

Report concerns about the current `main` branch or a package built from it. Include the exact commit or version, runtime, the affected entry point and a minimal fictional example. There is no maintained historical release branch.

## Contact the maintainer privately

[Report a vulnerability privately on GitHub](https://github.com/Echo-Scorpion/manufacturing-quantities/security/advisories/new). If you cannot use the form, contact the maintainer through an existing private channel. If you have no such channel, open an issue titled **Private security contact requested** and include no details of the problem.

Keep sensitive reports out of public issues, discussions, pull requests and logs. Never share credentials, private supplier data, live order identifiers or a real database. Give the maintainer time to reproduce the issue, agree on a fix and coordinate disclosure.

## Integration boundary

The caller controls authentication, authorization, revocation, transaction boundaries and filesystem permissions. A successful preview or replay does not authorize an order. Protect the SQLite journal, validate incoming data and recheck approvals against fresh source revisions before taking action. Use [the recovery guide](docs/GUIDE.md#recovery-and-boundaries) after a lost reply.
