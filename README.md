![YAYD desktop app showing a download queue with progress, quality settings and completed history](docs/images/app-screenshot.png)

*Windows app screenshot with illustrative sample downloads.*

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="src/yayd/resources/assets/logo-dark.png">
  <img src="src/yayd/resources/assets/logo-light.png" width="540" alt="YAYD - Yet Another YouTube Downloader">
</picture>

# Yet Another YouTube Downloader (YAYD)

**Public, open-source software under the [MIT License](LICENSE).**
A Windows-first, native desktop download manager inspired by qBittorrent's queue.
Built with Python, PySide6 (Qt), yt-dlp and FFmpeg; the same application can be
packaged for Windows, macOS and Linux.

> **Use at your own risk.** You are responsible for content permissions,
> copyright/neighboring rights, royalties, lawful use and service terms.
> Publicly available content is not automatically lawful to download.
> The software is provided "AS IS"; warranty/liability limitations apply only
> to the extent permitted by law. Read the [Disclaimer](DISCLAIMER.md) and
> [Responsible use terms](TERMS_OF_USE.md). No disclaimer guarantees immunity
> from all claims or removes non-waivable legal rights.

## Features

- Native desktop interface with an original YAYD icon/logo and a qBittorrent-style queue.
- Video URLs and automatic playlist expansion with checkboxes and per-video quality.
- Per-item quality/destination settings and global defaults; local and network folders.
- Status, progress, speed, ETA, actual quality and creation date, with clickable titles.
- SQLite-backed persistent queue, settings and download history; completed items
  stay listed until explicitly removed.
- Right-click actions for pause/resume/retry/cancel, removal with optional file
  deletion, and editing selected items.
- Configurable concurrency, successful-download cooldown and bot-check-only
  automatic retries with a separate failover cooldown.
- Desktop status-change notifications with click-to-restore behavior.
- Close-to-tray background operation, tray restore and confirmed shutdown.
- First-use risk acknowledgment before the queue starts, and an **About & legal**
  viewer containing bundled legal documents and dependency notices offline.

## User guide

- [Getting started on Windows](#try-it-on-windows)
- [Main controls](#main-controls)
- [Queue and download statuses](#queue-and-download-statuses)
- [Right-click actions](#right-click-actions)
- [Settings and their purposes](#settings-and-their-purposes)
- [Desktop notifications](#desktop-notifications)
- [System tray and shutdown](#system-tray-and-shutdown)
- [Queue persistence and recovery](#queue-persistence-and-recovery)
- [Quality options](#quality-options)
- [Destinations and cooldown behavior](#destinations-and-queue-behavior)
- [POC boundaries](#poc-boundaries)
- [License and legal notices](#license-legal-notices-and-community)

## Downloads

[GitHub Actions builds](https://github.com/ycansener/yetAnotherYoutubeDownloader/actions)
produce Windows ZIPs and macOS/Linux tar.gz packages. Artifacts may require a
GitHub sign-in and can expire. Extract the entire package, preserving its
`_internal` directory and `third-party-sources` folder. macOS uses an `.app`;
Linux uses the `YetAnotherYoutubeDownloader` executable. Archives preserve
Unix executable permissions.

This is an unsigned, experimental POC, not a Windows installation wizard.
Signing/notarization, installers and automatic upgrades are not implemented.
Use current builds; earlier experimental artifacts required external tools
and are superseded by the standalone packages.

## Try it on Windows

The locally built portable app is:

```text
dist\YetAnotherYoutubeDownloader\YetAnotherYoutubeDownloader.exe
```

**The packaged app is standalone: no Python, Deno, Node.js, FFmpeg installation
or additional tool download is needed.** Extract the complete archive and run
the application. It includes a compact QuickJS-NG runtime for YouTube's
JavaScript challenges and a minimal FFmpeg/FFprobe build for lossless merging.
These helpers run locally and never download executable tools at runtime.
Their licenses, exact sources and build instructions are included.

FFmpeg is built without GPL/nonfree features or external codec libraries.
It copies compressed streams; it does not transcode or upscale videos.
No codec, patent or royalty clearance is implied by bundling it.

1. Read the first-use risk notice and linked documents. Check the acknowledgment
   to continue, or choose **Exit**; no downloads start before acknowledgment.
2. Open **Settings** (gear icon) and use **Browse...** beside **Default download folder**
   to pick your own location, then **Save**. The initial default is your operating
   system's Downloads folder. Your choice is saved across restarts and applies to
   new queue items only; existing items keep their destinations. Settings also
   includes maximum quality, concurrent download count (1-8),
   **Pause after download** (0-3600 seconds), and
   **Failover Cooldown** (30-86400 seconds, default 300 / 5 minutes).
3. Click the green **Add Link** button (link icon), enter a YouTube video or
   playlist URL, and **Fetch videos**.
4. Check the videos you want. Each row has its own quality selector; use
   **Apply quality to selected** for batch changes. Choose a destination and
   **Add to queue**.
5. Right-click a queue row to **Resume / Retry**, **Pause**, **Cancel**, **Remove**
   or open **Item settings**. Right-clicking a selected row keeps your multi-row
   selection; right-clicking another row targets that row. Unavailable actions
   are disabled. Use **Open Folder** (folder icon) for the selected destination.
   Click a video's title to open its YouTube page in the default browser.
   Pause an item before changing its settings.
   **Remove** asks for confirmation with an unchecked **Also permanently delete
   downloaded files** option. Leave it unchecked to remove only the list entries;
   check it to permanently delete their media and matching partial files.
6. Clicking **X** hides the window and removes it from the taskbar; downloads
   continue in the system tray. Closing through the taskbar works the same way.
   A brief tray notification explains that the app is still running
   (notification delivery depends on your OS settings).
   Double-click the tray icon to restore the window.
   Right-click it and choose **Shutdown** to exit. The **OK / Cancel** confirmation
   warns that ongoing/upcoming downloads will be cancelled. **Cancel** changes
   nothing; **OK** cancels workers safely and exits, keeping the download list.
   Completed downloads remain until explicitly removed. Shutdown does not delete
   downloaded or partial files.
   **Application > Shutdown** provides the same action if your desktop has no tray;
   on such desktops, **X** keeps the window open rather than hiding an inaccessible app.

## Main controls

| Control | Purpose |
| --- | --- |
| **Add Link** | Green link-icon button. Inspect a YouTube video or expand a playlist, choose videos, quality and destination, then add them to the queue. |
| **Open Folder** | Folder-icon button. Open the selected item's destination in your OS's file manager; disabled without a selection. |
| **Settings** | Gear-icon button. Configure saved global defaults, concurrency and cooldowns. |
| **About & legal** | Header button. Read the disclaimer, responsible-use terms, privacy notice, license and dependency notices offline. |

Playlist inspection produces a selectable list before anything is queued.
Uncheck unwanted videos, adjust individual quality caps, or use **Apply quality
to selected** for a batch change. Entries already identified as unavailable
cannot be selected. Flat playlist metadata does not reveal every restriction:
some errors are discovered only when a download starts.

## Queue and download statuses

The table shows **Video title**, **Status**, **Progress**, **Speed**, **ETA**,
**Max. quality**, **Actual quality**, **Created at** and **Download destination**.
Click a title to open the original YouTube link in your default browser.
Filter by title, status, or both; filtering only changes the visible rows, not
the saved queue or which downloads run.

Select an item to see its URL, destination, output filename, error details and,
when applicable, scheduled retry date below the table. The status bar summarizes
item counts, active transfers, completions, failures, scheduled retries and
combined download speed. Unknown speed/ETA values display `-`.

| Status | Meaning |
| --- | --- |
| **Queued** | Waiting for a concurrency slot and any queue-wide cooldown to finish. |
| **Preparing** | Validating the destination and obtaining download metadata/formats. |
| **Downloading** | Transferring the selected media streams. |
| **Merging** | Combining separate video/audio streams into the final file. |
| **Completed** | Download finished successfully; progress is 100%. The entry stays in history. |
| **Retry scheduled** | Recognized YouTube bot-check failure; automatic retry is waiting. ETA shows its countdown or `Waiting`. |
| **Paused** | Stopped or recovered after an interrupted active download; resume manually. |
| **Cancelled** | Cancelled explicitly or by confirmed shutdown; resume manually if wanted. |
| **Failed** | An error requiring attention and manual retry; see the item's details. Recognized bot-check errors instead become **Retry scheduled**. |

Progress accounts for the selected streams and only reaches 100% after
successful completion, including any required merge. See [Quality options](#quality-options)
for how quality, containers and multi-stream ETA are calculated.

## Right-click actions

Item-management actions live in the table's context menu, not the toolbar.
Right-clicking a selected row preserves the current multi-row selection;
right-clicking an unselected row targets that row. Unavailable actions are
disabled, and an empty area does not open an item menu.

| Action | Purpose and availability |
| --- | --- |
| **Resume / Retry** | Put stopped **Paused**, **Failed**, **Cancelled** or **Retry scheduled** items back into **Queued**. Partial files are reused when possible. Queue-wide cooldowns and concurrency still apply. |
| **Pause** | Stop active work cooperatively, or pause **Queued** / **Retry scheduled** items. Stops an item's scheduled automatic retry without deleting its record or files. |
| **Cancel** | Stop active work or cancel upcoming/scheduled work. Retains the record and media/partial files; it is not a remove operation. |
| **Remove** | Confirm removal of inactive entries from SQLite and the list. Completed entries can be removed here. Files are kept unless **Also permanently delete downloaded files** is checked. |
| **Item settings** | Edit quality and destination for the selected **Paused**, **Failed** or **Cancelled** items. All selected items must be eligible; completed items cannot be edited. |

For multi-selection, resume/pause/cancel/remove act on eligible items and skip
inapplicable ones. Active workers must finish stopping before their items can
be resumed, removed or edited. Pause a queued, active or retry-scheduled item
before opening **Item settings**. Saving item settings resets its displayed
progress and actual quality; it does not start the item automatically.

The **Remove** dialog offers **OK / Cancel**, with permanent file deletion
unchecked by default. Opt-in deletion targets the recorded media and matching
item-specific partial/intermediate files in the current destination, not
directories or unrelated files. Deletion errors retain affected entries so
you can retry. See [Destinations and queue behavior](#destinations-and-queue-behavior)
for shared-file protection, partial deletion and database-failure limitations.

## Settings and their purposes

Open the toolbar's **Settings** button, adjust values and click **Save**.
**Cancel** discards changes. All five settings are saved in SQLite.

| Setting | Initial default / allowed values | Purpose and scope |
| --- | --- | --- |
| **Default download folder** | Your OS's Downloads location, with a home-directory Downloads fallback | Use **Browse...** to choose a writable local or network destination. Sets the destination for new items only; existing items keep their own folders. |
| **Maximum quality** | **1080p Full HD**; **Best available** or a supported resolution cap | Sets the default maximum video height for new items, not an upscale or guaranteed resolution. Existing items keep their own quality caps. |
| **Concurrent downloads** | **2**; **1-8** | Limits simultaneous download workers across the queue. Reducing the value does not interrupt workers already running. Use **1** for sequential downloads and a pause between every successful download. |
| **Pause after download** | **0** (disabled); **0-3600 seconds** | Successful-download cooldown. After a completion, delays new queue starts; running downloads continue. Another completion restarts the wait. Failures do not trigger it. |
| **Failover Cooldown** | **300 seconds / 5 minutes**; **30-86400 seconds** | Bot-check retry delay, independent of the successful-download cooldown. Recognized bot-check failures schedule retries and hold new queue starts. Other errors are not automatically retried. |

**Failover Cooldown** appears directly below **Pause after download**.
Concurrency and both cooldowns are queue-wide controls, not per-item options.
Changes apply to scheduling immediately after saving; lowering concurrency only
affects future starts. Changing failover cooldown recalculates pending retry
deadlines from the latest recorded bot-check failure.

Use **Item settings** from the right-click menu to change existing items'
destinations and quality caps. Its concurrency/cooldown controls are hidden.
Changing those item settings does not change the global defaults or move files
already downloaded to the old destination.

See [Destinations and queue behavior](#destinations-and-queue-behavior) for
successful-download timing, retry prioritization and stopping automatic retries.

## Desktop notifications

Desktop notifications announce new queued items and download status changes,
including completion, failure, pause/cancellation and scheduled retries, even
when the window is hidden in the tray. Click a notification to restore the window.
Progress/countdown updates and restored history do not generate repeated alerts;
shutdown cancellation does not generate a notification for every item.
Delivery depends on desktop support, notification permissions and Do Not Disturb
settings. Notifications show video titles and statuses, not URLs, paths or raw errors.

Failed downloads use an error notification directing you to their in-app details.
Scheduled retries use a warning notification including the retry date/time;
other status changes use informational notifications. Alerts are generated
even for items hidden by the table's filters.

Notifications are enabled automatically when the desktop supports them.
There is currently no app-specific notification toggle: use your OS's
notification settings to mute/control delivery. Your OS can show alerts on the
lock screen or retain them in notification history; see the [Privacy notice](PRIVACY.md).
The separate close-to-tray notification explains that closing **X** does not
stop the app. Confirmed shutdown suppresses per-item cancellation alerts.

## System tray and shutdown

Clicking **X**, or choosing **Close** from the taskbar, hides the window and
removes it from the taskbar without stopping the app or its downloads.
Double-click the tray icon, choose **Restore** from its right-click menu, or
click a desktop notification to bring the window back.

Use the tray's **Shutdown** command or **Application > Shutdown** to exit.
The **OK / Cancel** confirmation warns that ongoing and upcoming downloads
will be cancelled, not that history will be deleted. **Cancel** leaves the
queue running; **OK** cancels active, queued and retry-scheduled work, waits
for workers to stop safely, and preserves the list, settings and media files.
Completed downloads remain listed, and cancelled items can be resumed later.

If the desktop has no usable tray, **X** keeps the window accessible instead
of hiding it. **Application > Shutdown** remains available in that case.

## Queue persistence and recovery

Queue items, progress and defaults are committed transactionally to `state.sqlite3`
in Qt's per-user application-data directory
(`%APPDATA%\YAYD\YetAnotherYoutubeDownloader` on Windows). SQLite is included;
no database installation is needed. Completed downloads stay in the list across
restarts and shutdowns until you select **Remove**. Interrupted active downloads
return as paused after restart; downloads cancelled by **Shutdown** remain
cancelled and can be resumed manually.

The database retains video titles/URLs, item identifiers, per-item quality and
destination, creation dates, status, progress, speed/ETA snapshots, output filename, actual quality,
error details and bot-check/retry timestamps. Normal saves do not remove entries
simply because they are absent from a particular update: only explicit **Remove**
deletes selected records.

Closing **X** or the taskbar's **Close** keeps downloads running in the tray.
Confirmed **Shutdown** cancels active, queued and retry-scheduled items but
preserves the list and settings. Completed history is not cleared on shutdown
or startup. After an abrupt interruption, active items recover as **Paused**;
saved scheduled retries retain their deadlines. The successful-download cooldown
is session-local and resets on restart, unlike persisted bot-retry deadlines.
Stale speed and ETA values are cleared on reload; saved progress is preserved.

SQLite may also create `state.sqlite3-wal` and `state.sqlite3-shm` sidecars.
Before backing up or moving the database, shut down the application so pending
writes are committed and no workers are using the profile. Avoid running
multiple app versions against the same profile at once.

Existing `state.json` data is imported automatically once, with the original
file preserved as a backup. Subsequent starts use SQLite exclusively, so removed
items are not reimported. Invalid saved data is reported, never silently replaced.
Older SQLite databases are upgraded transactionally without clearing history.
Older application builds cannot open the upgraded database; use the updated app
and shut down other instances before upgrading.
Storage errors are reported and can block new download starts; fix database
access, disk-space or permissions problems before continuing. Invalid/corrupt
state is never silently replaced with an empty queue.

## Quality options

**Best available**, **144p**, **240p**, **360p**, **480p**, **720p**, **1080p**,
**1440p (2K / QHD)**, **2160p (4K)** and **4320p (8K)**.

[YouTube's official resolution list](https://support.google.com/youtube/answer/6375112?hl=en)
confirms 240p through 4320p, including its "2K" label for 2560x1440. QHD/1440p
is the more precise label (cinema 2K is not the same resolution). Some videos
also offer 144p; live metadata verification confirmed it, so it is included.
5K and 6K are intentionally not presets: YouTube says it is removing support
for playback between 4K and 8K.

Quality is a **maximum height**, not a promise or an upscale. The app selects the
best video/audio at or below that cap, falling back to a combined stream when
needed. If nothing satisfies the cap, the item fails rather than silently
downloading a higher resolution. Single-video inspection shows the available
heights. Playlist metadata is fetched flat to avoid a slow per-video metadata
request for every entry; actual quality is resolved as each download starts.

Separate video/audio streams are merged losslessly into MKV; already-combined
streams retain their native container. Progress averages the fractions of the
selected streams, stays below 100% during merging, and becomes 100% only after
successful completion. ETA is unavailable until the final stream when multiple
streams are needed; unknown estimates display `-`.

## Destinations and queue behavior

- Absolute local directories and Windows UNC paths such as
  `\\nas\media\YouTube` are supported. On macOS/Linux, use an absolute mounted
  network-share path. The OS must already provide credentials and access.
- The destination is checked for write access when adding and when starting.
  The app never manages network-share credentials.
- Each item retains its own quality/destination; global defaults affect only
  future items. The same video can be added more than once. Output names include
  the video ID and queue-item ID to prevent concurrent items writing the same file.
- **Pause after download** is a saved, queue-wide setting. After each successful
  completion, no new queued downloads start for the configured number of seconds.
  Already-running downloads continue; another completion restarts the pause.
  Set concurrency to 1 for a pause between every download. `0` disables the pause
  (the default). Failed, paused and cancelled items do not trigger it.
  Changing the setting applies immediately; the cooldown timer resets on app restart.
- Pause/cancel are cooperative, including during metadata requests or FFmpeg
  processing; they may wait for the current operation to reach a safe boundary.
  Resume reuses yt-dlp partial files when available.
- **Failover Cooldown** is separate from the successful-download cooldown.
  Only YouTube's recognized **"Sign in to confirm you're not a bot"** failure
  schedules an automatic retry. The item becomes **Retry scheduled**, with a
  countdown in ETA and the retry date in its details. Other failures stay
  **Failed**, including generic HTTP 429 errors, age/private-video restrictions,
  missing formats and network/disk errors; they require manual intervention.
  New queue starts wait during failover cooldown; running downloads continue.
  Further bot failures restart the wait for all scheduled retries. Due retries
  take priority and run one at a time before normal queue scheduling resumes.
  The successful-download cooldown is still honored after successful retries.
  Changing Failover Cooldown recalculates pending deadlines from the latest
  recorded bot failure. Deadlines persist across crashes/restarts; old saved bot
  failures get a fresh cooldown when loaded. Wall-clock changes affect deadlines.
  Bot retries continue at the configured interval until success, a different
  failure, or explicit **Pause**, **Cancel**, **Remove** or **Shutdown**.
  **Resume / Retry** manually overrides a selected item's scheduled wait, unless
  another scheduled retry still holds the queue. This waits and retries; it does
  not solve CAPTCHA or guarantee anonymous access.
- Cancelling an item never deletes downloaded or partial files. **Remove** keeps
  files by default, but can permanently delete the recorded media file and
  item-specific media/partial files in the current destination. It never deletes
  directories or unrelated files. Files shared with unselected downloads and
  ambiguous item identifiers are protected from automatic deletion.
  Active items are skipped. If file deletion
  fails, the affected entry remains so you can retry; some files may already have
  been deleted. File deletion and database removal cannot be one atomic operation:
  a database failure can leave an entry whose files have already been deleted.
  Changing destination/quality leaves any old partial files in their old location.
  A completed file at the same output path is reused, not overwritten.
- An inaccessible share, missing format or other non-bot-check YouTube error
  appears as **Failed** with details below the table. Use **Resume / Retry**
  after fixing the cause.

## Development

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```powershell
uv sync --frozen --extra dev --python 3.12
uv run python -m tools.prepare_runtime
uv run python -m tools.prepare_legal
uv run yayd
```

Source builds require build tools, **not end-user installations**. On Windows,
use an MSYS2 UCRT64 environment with GCC, CMake and make; set `YAYD_BUILD_BASH`
to that environment's `usr\bin\bash.exe` when running from PowerShell.
On macOS/Linux, use the native C compiler, CMake and make.
The CI workflow provisions the Windows build-only toolchain automatically.

The preparation script downloads pinned QuickJS-NG and FFmpeg source archives,
verifies their SHA256 digests against `tools/runtime-lock.json`, and builds
only the required helpers. QuickJS does not include mimalloc or a browser engine.
The installed EJS solver and these bundled helpers run locally; there is no
runtime package download or remote solver execution. `imageio-ffmpeg` is a
development-only fixture generator, and its executable is excluded from app
packages. The legal preparation step collects dependency notices and exact
runtime/Qt sources with reproducible build instructions.

```powershell
uv run ruff check .
uv run ruff format --check .
uv run python -m tools.prepare_runtime
uv run pytest -q
uv run python -m tools.prepare_legal
uv run pyinstaller --noconfirm yayd.spec
uv run python -m tools.package
uv run python -m tools.verify_package
```

On macOS/Linux use your shell's usual path separator for these commands.
Build on the target OS; PyInstaller does not cross-compile. The GitHub Actions
workflow tests and packages all three operating systems and uploads build
artifacts (ZIP on Windows, permission-preserving tar.gz on macOS/Linux).
macOS signing/notarization, Windows signing and installers are not
part of this POC.

Tests exercise URL validation, actual yt-dlp format selection, per-item defaults,
playlist selection, persistence/recovery, queue scheduling/pause/retry, Qt
rendering/title actions, aggregate progress, and real HTTP downloads plus FFmpeg
merging/decoding of self-generated media. They also test first-use acknowledgment,
declining without starting a queue, notice revisions, offline legal navigation,
icon formats and bundled-first runtime discovery with no system tools on PATH.
Real bundled helpers are tested with H.264/AAC, VP9/Opus, AV1/Opus and HEVC/AAC.
The package verifier starts the actual app and runs its helpers without system
tools on PATH. No copyrighted YouTube content is downloaded by the tests.

## Branding

Original AI-assisted project assets are in
[`src/yayd/resources/assets`](src/yayd/resources/assets): the image master,
1024px PNG, multi-size Windows ICO, macOS ICNS, and dark/light PNG wordmarks.
They are covered by MIT to the extent protectable; no rights in third-party
trademarks or independently created similar artwork are claimed.

Regenerate the derived assets with:

```powershell
uv run python -m tools.generate_branding
```

## POC boundaries

Only public, non-DRM YouTube videos/playlists are targeted. No login/cookie
management, private/member-only downloads, DRM handling, subtitles, audio-only
mode or live-stream recording controls are provided. YouTube may impose region,
age, bot or rate restrictions; these are surfaced as errors, not bypassed.
Playlist availability metadata is incomplete, so some unavailable entries can
only be detected when downloading.

## License, legal notices and community

| Document | Purpose |
| --- | --- |
| [LICENSE](LICENSE) | MIT permission grant and standard warranty/liability disclaimer |
| [DISCLAIMER.md](DISCLAIMER.md) | User risk, content rights, royalties, lawful use and liability limitations |
| [TERMS_OF_USE.md](TERMS_OF_USE.md) | Responsible use; does not add restrictions to the MIT License |
| [PRIVACY.md](PRIVACY.md) | Local records, external requests, retention and deletion |
| [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) | Dependency licenses and corresponding Qt/QuickJS/FFmpeg sources |
| [SECURITY.md](SECURITY.md) | Vulnerability reporting and security expectations |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution workflow and licensing |

These documents are included with the app and linked from **About & legal**.
The app records the acknowledged notice revision locally and asks again when
the relevant notices change; it is not proof of content rights or a waiver of
mandatory legal protections. The app sends no project-operated telemetry.

YAYD is not affiliated with or endorsed by YouTube, Google or qBittorrent.
This documentation is not legal advice. Obtain qualified advice when needed;
neither open-source status nor these notices can guarantee immunity from every
claim. For ordinary bugs/requests use
[Issues](https://github.com/ycansener/yetAnotherYoutubeDownloader/issues);
for sensitive reports read the security policy first.
