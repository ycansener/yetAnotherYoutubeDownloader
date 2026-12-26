# Privacy notice

**Effective date: 26 December 2026**

This notice describes the current public, open-source desktop POC. It does not
describe independently modified versions, third-party websites or services.

## No project-operated collection service

YAYD has no account system, advertising, analytics, telemetry, automatic crash
reporting or project-operated download proxy. The application does not
intentionally upload your queue, downloaded files or settings to the developer.
It does not automatically check for or install updates.

## Information kept on your device

The app saves a queue/settings file containing video titles and URLs,
download destinations and filenames, quality settings, item identifiers,
creation dates, statuses, progress and error details. It also stores a revision
identifier for the legal notice you acknowledged in Qt's per-user settings.
There is no signature, identity verification or server-side acceptance record.

The queue is kept in Qt's application-data location, normally
`%APPDATA%\YAYD\YetAnotherYoutubeDownloader\state.json` on Windows. The
acknowledgment uses the platform's Qt settings store, such as the Windows
registry or a per-user configuration file. These records are not encrypted by
YAYD; OS permissions and disk protection determine who can read them.

Video files and temporary/partial downloads are stored at your selected
destination. On a network share, the share operator, administrators and anyone
with access may be able to see them.

## Connections to external services

When you fetch metadata or start a download, yt-dlp connects directly to
YouTube, Google/CDN infrastructure and hosts used to serve the requested
content. Those services receive normal network-request information, including
your IP address, requested resource and protocol/client information, and may
process it under their own policies. Requests may follow service redirects.
The app is not an anonymity tool.

Opening a video or a source/legal link launches your default browser, where
browser cookies, account state, history and the destination site's privacy
policy apply. Opening a destination launches your OS's file manager.
Network-share access uses credentials already managed by your OS.

The app does not provide cookie import or login management. Its included
QuickJS-NG runtime and EJS solver run locally. The app does not download or
install executable tools at runtime. Its included minimal FFmpeg runs as a
separate local process; the app does not send
media to a developer-operated conversion service. Build scripts, unlike the
runtime app, contact package and source hosts to prepare distributions.

## Retention and deletion

Closing the window with **X** keeps the app running in the system tray, including
ongoing and queued downloads. Confirming **Shutdown** cancels those downloads and
clears all saved queue records; global settings and the legal acknowledgment remain.
Downloaded and partial media files are not deleted. Cancelling the shutdown
confirmation leaves the app and queue unchanged.

Removing a queue item removes its saved queue record after the next successful
save; it does not delete media or partial files. Close the app before deleting
its state file or platform settings. Delete unwanted downloaded files using
your file manager. Network-share retention, OS backups, browser history and
external-service logs are outside the app's control.

Errors can contain URLs and file paths. Before posting logs, screenshots or
issues, remove private URLs, usernames, destination paths, credentials and
other personal or confidential information.

## Questions and changes

For a general privacy question, use the
[project issue tracker](https://github.com/ycansener/yetAnotherYoutubeDownloader/issues)
without posting personal data. See [Security policy](SECURITY.md) for sensitive
vulnerability reports. Changes to data handling should update this notice
before release. Applicable privacy rights remain unaffected.
