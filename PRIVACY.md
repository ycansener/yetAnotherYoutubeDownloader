# Privacy notice

**Effective date: 27 December 2026**

This notice describes the current public, open-source desktop POC. It does not
describe independently modified versions, third-party websites or services.

## No project-operated collection service

YAYD has no account system, advertising, analytics, telemetry, automatic crash
reporting or project-operated download proxy. The application does not
intentionally upload your queue, downloaded files or settings to the developer.
It does not automatically check for or install updates.

## Information kept on your device

The app saves a local SQLite database containing video titles and URLs,
download destinations and filenames, quality settings, item identifiers,
creation dates, statuses, progress, bot-check failure/retry timestamps and error
details. It also stores a revision
identifier for the legal notice you acknowledged in Qt's per-user settings.
There is no signature, identity verification or server-side acceptance record.

The queue is kept in Qt's application-data location, normally
`%APPDATA%\YAYD\YetAnotherYoutubeDownloader\state.sqlite3` on Windows. SQLite may
also create adjacent `state.sqlite3-wal` and `state.sqlite3-shm` files while the
app runs. Older `state.json` files are imported once and preserved as a backup;
later starts do not reimport them. The
acknowledgment uses the platform's Qt settings store, such as the Windows
registry or a per-user configuration file. These records are not encrypted by
YAYD; OS permissions and disk protection determine who can read them.

Video files and temporary/partial downloads are stored at your selected
destination. On a network share, the share operator, administrators and anyone
with access may be able to see them.

Download status notifications pass the video title, status and, when applicable,
scheduled retry time to your desktop's notification service. They do not include
video URLs, download paths or raw error messages. Your OS may show notifications
on the lock screen and retain them in notification history. Use your OS's
notification/privacy settings to control their visibility and retention.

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

Recognized YouTube bot-check failures can be retried automatically after the
configured Failover Cooldown. Retry deadlines are saved locally and survive
restarts; old saved bot-check failures receive a fresh cooldown when loaded.
These retries contact the same external services described above. Other failures
are not automatically retried. Pause, Cancel, Remove or confirmed Shutdown stops
the affected scheduled retries.

Closing the window with **X** keeps the app running in the system tray, including
ongoing and queued downloads. Confirming **Shutdown** cancels those downloads but
retains the saved list, including completed downloads, global settings and the
legal acknowledgment. Completed entries remain until explicitly removed.
Downloaded and partial media files are not deleted. Cancelling the shutdown
confirmation leaves the app and queue unchanged.

Removing an inactive queue item deletes its database record in a transaction;
if deletion fails, the item stays in the list. The confirmation includes an
unchecked option to permanently delete downloaded files. Without that option,
media and partial files are kept. With it, the app deletes the recorded media
file and item-specific media/partial files in the current destination; it does
not delete directories, unrelated files or files from old destinations.
Active downloads are skipped. Failed file deletion keeps the affected entry,
but some files may already have been deleted; a subsequent database failure can
also leave an entry whose files have been deleted. Deletion is not secure erasure:
filesystem recovery, SQLite pages, journals,
the legacy JSON backup and OS backups may still contain old data. To delete all
local queue data, shut down the app before deleting `state.sqlite3`, any adjacent
SQLite journal files, and the legacy `state.json` backup. Deleting only the
database while retaining the legacy backup causes a new migration.
Delete the platform settings separately to remove the legal acknowledgment.
Delete unwanted downloaded files using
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
