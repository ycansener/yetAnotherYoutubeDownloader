import os
import sys
import threading
from pathlib import Path

import yt_dlp
from PySide6.QtCore import QThread, Signal

from yayd.domain import Download, format_selector, writable_destination, youtube_url


def runtime_path(name, environment_variable, required=True):
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    bundled = root / "yayd" / "bin" / (name + ".exe" if sys.platform == "win32" else name)
    if bundled.is_file():
        return str(bundled)
    if not getattr(sys, "frozen", False):
        configured = os.environ.get(environment_variable)
        if configured:
            if not Path(configured).is_file():
                raise ValueError(f"{environment_variable} does not point to an executable.")
            return configured
    if not required:
        return None
    if getattr(sys, "frozen", False):
        raise ValueError(
            f"The included {name} helper is missing. Re-extract the complete application "
            "package, including its _internal directory."
        )
    raise ValueError("Prepare the bundled helpers with: python -m tools.prepare_runtime")


def base_options():
    return {
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 20,
        "retries": 3,
        "js_runtimes": {"quickjs": {"path": runtime_path("qjs", "YAYD_QUICKJS_EXE")}},
        "ffmpeg_location": ffmpeg_path(required=bool(getattr(sys, "frozen", False))),
    }


def ffmpeg_path(required=False):
    return runtime_path("ffmpeg", "IMAGEIO_FFMPEG_EXE", required)


def video_entry(info):
    video_id = info.get("id")
    url = info.get("webpage_url") or info.get("url") or ""
    if not url.startswith(("https://", "http://")):
        url = f"https://www.youtube.com/watch?v={video_id or url}"
    return {
        "title": info.get("title") or video_id or "Untitled video",
        "url": youtube_url(url),
        "available": sorted({f["height"] for f in info.get("formats", []) if f.get("height")}),
        "unavailable": info.get("availability") in {"private", "premium_only", "subscriber_only"}
        or info.get("title") in {"[Deleted video]", "[Private video]"},
    }


def inspect_url(url: str):
    url = youtube_url(url)
    options = base_options()
    options.update({"extract_flat": "in_playlist", "ignoreerrors": True, "skip_download": True})
    with yt_dlp.YoutubeDL(options) as downloader:
        info = downloader.extract_info(url, download=False)
    if not info:
        raise ValueError("YouTube did not return a playable video or playlist.")
    if "entries" in info:
        entries = [video_entry(entry) for entry in info["entries"] if entry]
    else:
        entries = [video_entry(info)]
    if not entries:
        raise ValueError("The playlist is empty or its videos are unavailable.")
    return {"title": info.get("title", "YouTube videos"), "entries": entries}


class InspectWorker(QThread):
    result = Signal(object)
    failed = Signal(str)

    def __init__(self, url, parent=None):
        super().__init__(parent)
        self.url = url

    def run(self):
        try:
            self.result.emit(inspect_url(self.url))
        except Exception as exc:
            self.failed.emit(str(exc))


class DownloadStopped(Exception):
    pass


class DownloadWorker(QThread):
    changed = Signal(str, object)
    outcome = Signal(str, str, str)

    def __init__(self, item: Download, parent=None):
        super().__init__(parent)
        self.item = item
        self.stop_event = threading.Event()
        self.stop_status = "Paused"
        self.streams = {}
        self.stream_count = 1

    def stop(self, status="Paused"):
        self.stop_status = status
        self.stop_event.set()

    def check_stop(self):
        if self.stop_event.is_set():
            raise DownloadStopped()

    def progress(self, data):
        self.check_stop()
        if data["status"] == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            downloaded = data.get("downloaded_bytes", 0)
            stream_id = data.get("info_dict", {}).get("format_id", "default")
            self.streams[stream_id] = min(1.0, downloaded / total) if total else 0
            percent = min(99.0, sum(self.streams.values()) / self.stream_count * 100)
            self.changed.emit(
                self.item.id,
                {
                    "status": "Downloading",
                    "percent": percent,
                    "speed": data.get("speed") or 0,
                    "eta": data.get("eta") if len(self.streams) == self.stream_count else None,
                },
            )
        elif data["status"] == "finished":
            stream_id = data.get("info_dict", {}).get("format_id", "default")
            self.streams[stream_id] = 1.0
            complete = len(self.streams) == self.stream_count
            self.changed.emit(
                self.item.id,
                {
                    "status": "Merging" if complete else "Downloading",
                    "speed": 0,
                    "eta": None,
                    "percent": min(99.0, sum(self.streams.values()) / self.stream_count * 100),
                },
            )

    def postprocess(self, data):
        self.check_stop()
        self.changed.emit(self.item.id, {"status": "Merging", "speed": 0, "eta": None})

    def run(self):
        try:
            self.check_stop()
            destination = writable_destination(self.item.destination)
            options = base_options()
            options.update(
                {
                    "format": format_selector(self.item.height),
                    "outtmpl": str(
                        Path(destination)
                        / f"%(title).160B [%(id)s] [%(height)sp] [{self.item.id[:8]}].%(ext)s"
                    ),
                    "merge_output_format": "mkv",
                    "noplaylist": True,
                    "continuedl": True,
                    "overwrites": False,
                    "windowsfilenames": True,
                    "progress_hooks": [self.progress],
                    "postprocessor_hooks": [self.postprocess],
                }
            )
            with yt_dlp.YoutubeDL(options) as downloader:
                info = downloader.extract_info(self.item.url, download=False)
                if not info:
                    raise ValueError("Video unavailable.")
                self.check_stop()
                self.stream_count = max(1, len(info.get("requested_formats", [])))
                if self.stream_count > 1:
                    ffmpeg_path(required=True)
                self.changed.emit(
                    self.item.id,
                    {
                        "title": info.get("title", self.item.title),
                        "actual_quality": f"{info.get('height')}p" if info.get("height") else "",
                    },
                )
                downloader.process_info(info)
                self.check_stop()
                filename = info.get("filepath") or downloader.prepare_filename(info)
                self.changed.emit(self.item.id, {"filename": filename})
            self.outcome.emit(self.item.id, "Completed", "")
        except Exception as exc:
            if self.stop_event.is_set():
                self.outcome.emit(self.item.id, self.stop_status, "")
            else:
                self.outcome.emit(self.item.id, "Failed", str(exc))
