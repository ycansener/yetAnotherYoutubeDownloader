# Yet Another YouTube Downloader

A Windows-first, native desktop POC inspired by qBittorrent's download queue.
Built with Python, PySide6 (Qt), yt-dlp and FFmpeg; the same application can be
packaged for Windows, macOS and Linux.

## Try it on Windows

The locally built portable app is:

```text
dist\YetAnotherYoutubeDownloader\YetAnotherYoutubeDownloader.exe
```

Keep the executable and its `_internal` directory together. No Python installation
is needed for the packaged app. This is an unsigned POC, not an installer.

1. Open **Global settings** to choose a default destination, maximum quality and
   concurrent download count (1-8).
2. Click **Add link**, enter a YouTube video or playlist URL, and **Fetch videos**.
3. Check the videos you want. Each row has its own quality selector; use
   **Apply quality to selected** for batch changes. Choose a destination and
   **Add to queue**.
4. Select queue rows to pause, resume/retry, cancel, or open their destination.
   Click a video's title to open its YouTube page in the default browser.
   Pause an item before changing its settings.

The queue displays title, status, completion percentage, speed, ETA, configured
and actual quality, creation time, and destination. Filter by title or status.
Queue items and defaults are saved atomically in Qt's per-user application-data
directory (`%APPDATA%\YAYD\YetAnotherYoutubeDownloader` on Windows). Interrupted
downloads return as paused after restart.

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
- Pause/cancel are cooperative, including during metadata requests or FFmpeg
  processing; they may wait for the current operation to reach a safe boundary.
  Resume reuses yt-dlp partial files when available.
- Removing/cancelling an item **never deletes downloaded or partial files**.
  Changing destination/quality leaves any old partial files in their old location.
  A completed file at the same output path is reused, not overwritten.
- An inaccessible share, missing format or YouTube error appears as **Failed**
  with details below the table. Use **Resume / Retry** after fixing the cause.

## Development

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```powershell
uv sync --frozen --extra dev --python 3.12
uv run python tools\prepare_runtime.py
uv run yayd
```

The preparation script downloads Deno from its official GitHub release and
verifies the release asset's SHA256 digest before extraction. yt-dlp uses this
local runtime and the installed EJS solver for YouTube's JavaScript challenges.
FFmpeg is provided by `imageio-ffmpeg` unless an existing FFmpeg is on PATH.
There is no runtime package download or remote solver execution.

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
uv run pyinstaller --noconfirm yayd.spec
uv run python -m tools.package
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
merging/decoding of self-generated media. No copyrighted YouTube content is
downloaded by the tests.

## POC boundaries

Only public, non-DRM YouTube videos/playlists are targeted. No login/cookie
management, private/member-only downloads, DRM handling, subtitles, audio-only
mode or live-stream recording controls are provided. YouTube may impose region,
age, bot or rate restrictions; these are surfaced as errors, not bypassed.
Playlist availability metadata is incomplete, so some unavailable entries can
only be detected when downloading.

Only download content you own or have permission to download, and comply with
applicable law and YouTube's terms. Dependencies have their own licenses:
[PySide6/Qt](https://doc.qt.io/qtforpython-6/licenses.html),
[yt-dlp](https://github.com/yt-dlp/yt-dlp#license),
[FFmpeg](https://ffmpeg.org/legal.html),
[imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg), and
[Deno](https://github.com/denoland/deno). Review dependency redistribution and
source-offer requirements before publishing signed releases.
