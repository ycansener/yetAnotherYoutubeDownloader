import functools
import http.server
import json
import subprocess
import sys
import threading
from pathlib import Path
from unittest.mock import patch

import imageio_ffmpeg
import pytest
import yt_dlp

from yayd.backend import DownloadWorker, base_options, ffmpeg_path, inspect_url
from yayd.domain import Download


def test_playlist_inspection_uses_flat_entries_and_skips_missing():
    playlist = {
        "title": "Playlist",
        "entries": [
            {"id": "one", "title": "One", "url": "one"},
            None,
            {"id": "private", "title": "[Private video]", "url": "private"},
        ],
    }
    with patch("yayd.backend.yt_dlp.YoutubeDL") as downloader:
        downloader.return_value.__enter__.return_value.extract_info.return_value = playlist
        result = inspect_url("https://www.youtube.com/playlist?list=PLtest")
        assert len(result["entries"]) == 2
        assert result["entries"][0]["url"] == "https://www.youtube.com/watch?v=one"
        assert result["entries"][1]["unavailable"]
        assert downloader.call_args.args[0]["extract_flat"] == "in_playlist"


def test_stopped_download_does_not_start_network_request(app, tmp_path):
    item = Download("Stopped", "https://youtu.be/test", str(tmp_path), 720)
    worker = DownloadWorker(item)
    outcomes = []
    worker.outcome.connect(lambda *args: outcomes.append(args))
    worker.stop("Cancelled")
    with patch("yayd.backend.yt_dlp.YoutubeDL") as downloader:
        worker.run()
        downloader.assert_not_called()
    assert outcomes == [(item.id, "Cancelled", "")]


def test_incomplete_package_reports_missing_helper_without_install_instructions(
    monkeypatch, tmp_path
):
    monkeypatch.setattr("yayd.backend.sys._MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr("yayd.backend.sys.frozen", True, raising=False)
    external = tmp_path / "external"
    external.write_bytes(b"external tool")
    monkeypatch.setenv("IMAGEIO_FFMPEG_EXE", str(external))
    monkeypatch.setenv("YAYD_QUICKJS_EXE", str(external))
    assert ffmpeg_path() is None
    with pytest.raises(ValueError, match="Re-extract the complete application"):
        ffmpeg_path(required=True)
    with pytest.raises(ValueError, match="Re-extract the complete application"):
        base_options()


def test_explicit_ffmpeg_path_is_respected_and_validated(monkeypatch, tmp_path):
    monkeypatch.setattr("yayd.backend.sys._MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr("yayd.backend.sys.frozen", False, raising=False)
    executable = tmp_path / "ffmpeg.exe"
    executable.write_bytes(b"test executable")
    monkeypatch.setenv("IMAGEIO_FFMPEG_EXE", str(executable))
    assert ffmpeg_path() == str(executable)
    executable.unlink()
    with pytest.raises(ValueError, match="does not point"):
        ffmpeg_path()


@pytest.mark.parametrize("frozen", [True, False])
def test_bundled_helpers_take_priority_without_system_tools(monkeypatch, tmp_path, frozen):
    monkeypatch.setattr("yayd.backend.sys._MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr("yayd.backend.sys.frozen", frozen, raising=False)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("YAYD_QUICKJS_EXE", "invalid-external-runtime")
    monkeypatch.setenv("IMAGEIO_FFMPEG_EXE", "invalid-external-ffmpeg")
    directory = tmp_path / "yayd" / "bin"
    directory.mkdir(parents=True)
    suffix = ".exe" if sys.platform == "win32" else ""
    for name in ["qjs", "ffmpeg"]:
        (directory / (name + suffix)).write_bytes(b"bundled helper")
    assert base_options()["js_runtimes"] == {"quickjs": {"path": str(directory / ("qjs" + suffix))}}
    assert ffmpeg_path(required=True) == str(directory / ("ffmpeg" + suffix))
    assert base_options()["ffmpeg_location"] == str(directory / ("ffmpeg" + suffix))


def test_explicit_development_quickjs_path_is_respected_and_validated(monkeypatch, tmp_path):
    monkeypatch.setattr("yayd.backend.sys._MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr("yayd.backend.sys.frozen", False, raising=False)
    executable = tmp_path / "qjs.exe"
    executable.write_bytes(b"test executable")
    monkeypatch.setenv("YAYD_QUICKJS_EXE", str(executable))
    assert base_options()["js_runtimes"] == {"quickjs": {"path": str(executable)}}
    executable.unlink()
    with pytest.raises(ValueError, match="does not point"):
        base_options()


def test_real_bundled_quickjs_executes_modern_javascript_without_path(monkeypatch):
    runtime = base_options()["js_runtimes"]["quickjs"]["path"]
    monkeypatch.setenv("PATH", "")
    result = subprocess.run(
        [runtime, "-e", "console.log(JSON.stringify([1,2,3].map(n => n ** 2)))"],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert json.loads(result.stdout) == [1, 4, 9]


@pytest.mark.parametrize(
    "encoder,container,audio_encoder,video_codec,audio_codec,extra",
    [
        ("libvpx-vp9", "webm", "libopus", "vp9", "opus", ["-deadline", "realtime"]),
        ("libaom-av1", "webm", "libopus", "av1", "opus", ["-cpu-used", "8"]),
        (
            "libx265",
            "mp4",
            "aac",
            "hevc",
            "aac",
            ["-x265-params", "pools=1:frame-threads=1:log-level=error"],
        ),
    ],
)
def test_minimal_bundled_ffmpeg_merges_youtube_codecs(
    tmp_path, monkeypatch, encoder, container, audio_encoder, video_codec, audio_codec, extra
):
    generator = imageio_ffmpeg.get_ffmpeg_exe()
    video = tmp_path / ("video." + container)
    audio = tmp_path / ("audio." + ("webm" if audio_codec == "opus" else "m4a"))
    subprocess.run(
        [
            generator,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=128x72:r=5:d=0.4",
            "-c:v",
            encoder,
            "-threads",
            "1",
            *extra,
            str(video),
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    subprocess.run(
        [
            generator,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.4",
            "-c:a",
            audio_encoder,
            str(audio),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    minimal = Path(ffmpeg_path(required=True))
    monkeypatch.setenv("PATH", "")
    output = tmp_path / "merged.mkv"
    subprocess.run(
        [
            str(minimal),
            "-y",
            "-v",
            "error",
            "-i",
            str(video),
            "-i",
            str(audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c",
            "copy",
            str(output),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    probe = subprocess.run(
        [
            str(minimal.with_name("ffprobe" + minimal.suffix)),
            "-v",
            "error",
            "-show_streams",
            "-of",
            "json",
            str(output),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert [stream["codec_name"] for stream in json.loads(probe.stdout)["streams"]] == [
        video_codec,
        audio_codec,
    ]
    subprocess.run(
        [generator, "-v", "error", "-i", str(output), "-f", "null", "-"],
        check=True,
        capture_output=True,
        timeout=30,
    )


def test_progress_accounts_for_both_streams_and_waits_for_merge(app, tmp_path):
    worker = DownloadWorker(Download("Test", "https://youtu.be/test", str(tmp_path), 720))
    worker.stream_count = 2
    updates = []
    worker.changed.connect(lambda _, values: updates.append(values))
    for stream_id, downloaded in [("video", 50), ("video", 100), ("audio", 10), ("audio", 100)]:
        worker.progress(
            {
                "status": "downloading",
                "downloaded_bytes": downloaded,
                "total_bytes": 100,
                "info_dict": {"format_id": stream_id},
                "eta": 2,
            }
        )
    percentages = [update["percent"] for update in updates]
    assert percentages == pytest.approx([25, 50, 55, 99])
    assert updates[0]["eta"] is None
    assert updates[-1]["eta"] == 2


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@pytest.fixture
def local_media(tmp_path):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=320x240:d=1",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-shortest",
            str(tmp_path / "combined.mp4"),
        ],
        check=True,
        capture_output=True,
    )
    for name, args in [
        ("video.mp4", ["-an", "-c:v", "copy"]),
        ("audio.m4a", ["-vn", "-c:a", "copy"]),
    ]:
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(tmp_path / "combined.mp4"),
                *args,
                str(tmp_path / name),
            ],
            check=True,
            capture_output=True,
        )
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(tmp_path))
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", tmp_path
    server.shutdown()
    server.server_close()
    thread.join()


def test_real_download_and_ffmpeg_merge_of_self_generated_media(app, local_media):
    base, directory = local_media
    item = Download("Own test video", "https://youtu.be/own-test", str(directory / "output"), 240)
    worker = DownloadWorker(item)
    outcomes, updates = [], []
    worker.outcome.connect(lambda *args: outcomes.append(args))
    worker.changed.connect(lambda _, values: updates.append(values))
    real_extract = yt_dlp.YoutubeDL.extract_info

    def extract(downloader, url, download=True, **kwargs):
        if url != item.url:
            return real_extract(downloader, url, download=download, **kwargs)
        return downloader.process_ie_result(
            {
                "id": "own-test",
                "title": "Own test video",
                "duration": 1,
                "extractor": "test",
                "webpage_url": item.url,
                "formats": [
                    {
                        "format_id": "audio",
                        "url": f"{base}/audio.m4a",
                        "ext": "m4a",
                        "vcodec": "none",
                        "acodec": "aac",
                    },
                    {
                        "format_id": "video",
                        "url": f"{base}/video.mp4",
                        "ext": "mp4",
                        "height": 240,
                        "width": 320,
                        "vcodec": "h264",
                        "acodec": "none",
                    },
                ],
            },
            download=False,
        )

    with patch.object(yt_dlp.YoutubeDL, "extract_info", extract):
        worker.run()
    assert outcomes == [(item.id, "Completed", "")]
    output = list((directory / "output").glob("*.mkv"))
    assert len(output) == 1
    assert output[0].stat().st_size > 1000
    assert any(update.get("actual_quality") == "240p" for update in updates)
    assert any(update.get("status") == "Merging" for update in updates)
    filename = next(update["filename"] for update in updates if "filename" in update)
    assert str(output[0]) == filename
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", filename, "-f", "null", "-"],
        check=True,
        capture_output=True,
    )
    duplicate = Download(item.title, item.url, item.destination, item.height)
    duplicate_worker = DownloadWorker(duplicate)
    duplicate_outcomes = []
    duplicate_worker.outcome.connect(lambda *args: duplicate_outcomes.append(args))
    with patch.object(yt_dlp.YoutubeDL, "extract_info", extract):
        duplicate_worker.run()
    assert duplicate_outcomes == [(duplicate.id, "Completed", "")]
    assert len(list((directory / "output").glob("*.mkv"))) == 2
