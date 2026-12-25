# Security policy

YAYD is experimental open-source software. Only the current `main` branch and
latest published POC build are maintained; there is no guaranteed response
time, security audit, support period or automatic update service.

## Report a vulnerability

Use GitHub's **Report a vulnerability** feature on this repository's Security
tab if private reporting is enabled. If it is unavailable, open an issue asking
for a private reporting channel **without publishing exploit details, secrets,
private URLs or personal data**. Do not invent an email address or assume a
public issue is confidential.

Provide affected versions/platforms, impact and a minimal reproduction through
the agreed private channel. Do not test against other people's devices,
accounts, content or infrastructure without authorization.

## Safe use

Use trusted builds, keep your OS and dependencies updated, protect network-share
credentials, verify downloaded media, and back up important files. The app
stores queue data locally without its own encryption. Its included QuickJS-NG
and minimal FFmpeg helpers process remote challenge data and downloaded media
locally. Separate processes are not an OS security sandbox; do not run the app
as administrator. Updating the app also updates its bundled helpers.

The [Disclaimer](DISCLAIMER.md), [Privacy notice](PRIVACY.md) and third-party
licenses apply. None of these notices guarantees security or excludes
non-waivable legal rights.
