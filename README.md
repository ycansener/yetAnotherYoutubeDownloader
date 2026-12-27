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
- Concurrent downloads, pause/resume/retry/cancel, filtering and saved queue recovery.
- Close-to-tray background operation, tray restore and confirmed shutdown.
- First-use risk acknowledgment before the queue starts, and an **About & legal**
  viewer containing bundled legal documents and dependency notices offline.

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

The queue displays title, status, completion percentage, speed, ETA, configured
and actual quality, creation time, and destination. Filter by title or status.
Desktop notifications announce new queued items and download status changes,
including completion, failure, pause/cancellation and scheduled retries, even
when the window is hidden in the tray. Click a notification to restore the window.
Progress/countdown updates and restored history do not generate repeated alerts;
shutdown cancellation does not generate a notification for every item.
Delivery depends on desktop support, notification permissions and Do Not Disturb
settings. Notifications show video titles and statuses, not URLs, paths or raw errors.
Queue items, progress and defaults are committed transactionally to `state.sqlite3`
in Qt's per-user application-data directory
(`%APPDATA%\YAYD\YetAnotherYoutubeDownloader` on Windows). SQLite is included;
no database installation is needed. Completed downloads stay in the list across
restarts and shutdowns until you select **Remove**. Interrupted active downloads
return as paused after restart; downloads cancelled by **Shutdown** remain
cancelled and can be resumed manually.

Existing `state.json` data is imported automatically once, with the original
file preserved as a backup. Subsequent starts use SQLite exclusively, so removed
items are not reimported. Invalid saved data is reported, never silently replaced.
Older SQLite databases are upgraded transactionally without clearing history.
Older application builds cannot open the upgraded database; use the updated app
and shut down other instances before upgrading.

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
  directories or unrelated files. Active items are skipped. If file deletion
  fails, the affected entry remains so you can retry; some files may already have
  been deleted. File deletion and database removal cannot be one atomic operation:
  a database failure can leave an entry whose files have already been deleted.
  Changing destination/quality leaves any old partial files in their old location.
  A completed file at the same output path is reused, not overwritten.
- An inaccessible share, missing format or YouTube error appears as **Failed**
  with details below the table. Use **Resume / Retry** after fixing the cause.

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
