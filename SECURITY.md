# Security reporting

Report concerns about the current `main` branch or a package built from it. Include the exact commit or version, runtime, the affected entry point and a minimal fictional example. There is no maintained historical release branch.

## Contact the maintainer privately

Use **Security and quality → Report a vulnerability** on the [repository](https://github.com/Echo-Scorpion/manufacturing-quantities) when that control is available. If it is unavailable, use the private channel through which the maintainer provided access. If you have no private channel, open a blank issue titled **Private security contact requested** asking for one. Include no details of the problem in that issue.

Keep sensitive reports out of public issues, discussions, pull requests and logs. Never share credentials, private supplier data, live order identifiers or a real database. Give the maintainer time to reproduce the issue, agree on a fix and coordinate disclosure.

## Integration boundary

The caller controls authentication, authorization, revocation, transaction boundaries and filesystem permissions. A successful preview or replay does not authorize an order. Protect the SQLite journal, validate incoming data and recheck approvals against fresh source revisions before taking action. Use [the recovery guide](docs/GUIDE.md#recovery-and-boundaries) after a lost reply.
