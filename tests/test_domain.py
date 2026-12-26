import json
from pathlib import Path

import pytest
import yt_dlp

from yayd.domain import Download, Settings, format_selector, writable_destination, youtube_url
from yayd.storage import Store


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=abc",
        "https://youtu.be/abc",
        "https://www.youtube.com/playlist?list=PLabc",
        "https://m.youtube.com/shorts/abc",
        "https://www.youtube.com/live/abc",
    ],
)
def test_youtube_urls(url):
    assert youtube_url(f"  {url}  ") == url


@pytest.mark.parametrize(
    "url",
    [
        "file:///secret",
        "https://youtube.com.evil.test/watch?v=abc",
        "https://evil.test/?url=youtube.com",
        "https://user:pass@youtube.com/watch?v=abc",
        "https://youtube.com/",
        "https://youtube.com:8080/watch?v=abc",
    ],
)
def test_reject_non_video_urls(url):
    with pytest.raises(ValueError):
        youtube_url(url)


def test_format_caps_select_best_available_without_upscaling():
    formats = [
        {
            "format_id": str(height),
            "url": f"https://example.com/{height}.mp4",
            "height": height,
            "width": height * 16 // 9,
            "vcodec": "h264",
            "acodec": "aac",
            "ext": "mp4",
        }
        for height in [240, 360, 720, 1080, 2160]
    ]
    for cap, expected in [(480, 360), (1080, 1080), (1440, 1080), (0, 2160)]:
        with yt_dlp.YoutubeDL({"quiet": True, "format": format_selector(cap)}) as downloader:
            info = {"id": "test", "title": "test", "formats": formats.copy()}
            selected = downloader.process_ie_result(info, download=False)
            assert selected["height"] == expected
    with yt_dlp.YoutubeDL({"quiet": True, "format": format_selector(240)}) as downloader:
        info = {
            "id": "test",
            "title": "test",
            "extractor": "test",
            "formats": formats[2:].copy(),
        }
        with pytest.raises(yt_dlp.utils.ExtractorError):
            downloader.process_ie_result(info, download=False)


def test_destination_creates_absolute_directory_and_cleans_probe(tmp_path):
    target = tmp_path / "videos"
    assert Path(writable_destination(str(target))) == target
    assert list(target.iterdir()) == []
    with pytest.raises(ValueError):
        writable_destination("relative-folder")
    with pytest.raises(ValueError):
        writable_destination("")


def test_saved_settings_and_downloads_survive_restart(tmp_path):
    store = Store(tmp_path)
    settings = Settings(str(tmp_path), 2160, 3, 15)
    item = Download("Video", "https://youtu.be/abc", str(tmp_path), 720)
    item.status = "Downloading"
    item.speed = 1000
    item.percent = 42
    store.save(settings, [item])
    loaded_settings, items = store.load()
    assert loaded_settings == settings
    assert items[0].status == "Paused"
    assert items[0].percent == 42
    assert items[0].speed == 0
    assert items[0].height == 720
    assert items[0].id == item.id


def test_corrupted_state_is_not_silently_overwritten(tmp_path):
    store = Store(tmp_path)
    store.path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="Saved state is invalid"):
        store.load()
    assert store.path.read_text() == "{broken"


def test_saved_state_without_pause_setting_keeps_legacy_behavior(tmp_path):
    store = Store(tmp_path)
    store.path.write_text(
        json.dumps(
            {
                "settings": {"destination": str(tmp_path), "height": 1080, "concurrent": 2},
                "downloads": [],
            }
        ),
        encoding="utf-8",
    )
    settings, items = store.load()
    assert settings.pause_seconds == 0
    assert items == []


@pytest.mark.parametrize("pause", [-1, 3601, 0.5])
def test_invalid_saved_pause_is_rejected(tmp_path, pause):
    store = Store(tmp_path)
    store.save(Settings(str(tmp_path), pause_seconds=pause), [])
    with pytest.raises(ValueError, match="Saved state is invalid"):
        store.load()
