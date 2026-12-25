# Contributing

YAYD is a public, MIT-licensed open-source POC. Contributions are welcome through
GitHub issues and pull requests. Read [README](README.md),
[LICENSE](LICENSE), [DISCLAIMER](DISCLAIMER.md) and
[THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md) first.

Discuss significant behavior or dependency changes before submitting them.
Keep changes focused, preserve per-item settings and existing queue behavior,
and add tests for newly introduced or fixed behavior.

```powershell
uv sync --frozen --extra dev --python 3.12
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

Submit only code and assets you have the right to contribute. Unless explicitly
stated otherwise and agreed by maintainers, submitted contributions are
provided under this project's MIT License; third-party material must retain
its actual license and required notices. This is not a copyright assignment
or a separate contributor license agreement.

Do not contribute piracy, DRM bypass, unauthorized access, copyrighted sample
media without permission, credentials or personal data. Use self-generated
or appropriately licensed media in tests. Report sensitive vulnerabilities
according to [SECURITY](SECURITY.md), not in a public pull request.

Update privacy/legal documents if data handling or distribution changes.
Respectful, constructive communication is expected.
