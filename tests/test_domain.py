import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import pytest
import yt_dlp
from PySide6.QtCore import QStandardPaths

from yayd.domain import (
    Download,
    Settings,
    format_selector,
    is_youtube_bot_check,
    writable_destination,
    youtube_url,
)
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


def test_default_destination_uses_system_downloads_folder(tmp_path):
    destination = str(tmp_path / "redirected-downloads")
    with patch("yayd.domain.QStandardPaths.writableLocation", return_value=destination) as location:
        assert Settings().destination == destination
    location.assert_called_once_with(QStandardPaths.StandardLocation.DownloadLocation)


def test_default_destination_falls_back_when_system_location_is_unavailable():
    with patch("yayd.domain.QStandardPaths.writableLocation", return_value=""):
        assert Settings().destination == str(Path.home() / "Downloads")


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
    store.legacy_path.write_text(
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
    assert settings.failover_cooldown_seconds == 300
    assert items == []


@pytest.mark.parametrize("pause", [-1, 3601, 0.5, True])
def test_invalid_saved_pause_is_rejected(tmp_path, pause):
    store = Store(tmp_path)
    with pytest.raises(ValueError, match="Invalid saved download pause"):
        store.save(Settings(str(tmp_path), pause_seconds=pause), [])
    store.legacy_path.write_text(
        json.dumps(
            {
                "settings": asdict(Settings(str(tmp_path), pause_seconds=pause)),
                "downloads": [],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Invalid saved download pause"):
        store.load()


def test_sqlite_history_survives_partial_saves_until_explicit_removal(tmp_path):
    store = Store(tmp_path)
    settings = Settings(str(tmp_path))
    completed = Download(
        "Completed",
        "https://youtu.be/done",
        str(tmp_path),
        2160,
        status="Completed",
        percent=100,
        filename="video.mkv",
        actual_quality="1440p",
    )
    upcoming = Download("Upcoming", "https://youtu.be/next", str(tmp_path), 720)
    store.save(settings, [completed, upcoming])
    upcoming.title = "Updated upcoming"
    store.save(settings, [upcoming])
    store.save(settings, [])
    store.close()
    assert store.path.read_bytes().startswith(b"SQLite format 3\x00")
    assert store.load() == (settings, [completed, upcoming])
    store.remove({completed.id})
    store.save(settings, [upcoming])
    store.close()
    assert store.load() == (settings, [upcoming])
    store.close()


def test_legacy_migration_preserves_history_and_does_not_resurrect_removed_items(tmp_path):
    store = Store(tmp_path)
    settings = Settings(str(tmp_path), 2160, 3, 17)
    completed = Download(
        "Done",
        "https://youtu.be/done",
        str(tmp_path),
        720,
        status="Completed",
        percent=100,
        filename="done.mkv",
        actual_quality="720p",
    )
    active = Download(
        "Active",
        "https://youtu.be/active",
        str(tmp_path),
        1080,
        status="Downloading",
        percent=42,
        speed=1000,
        eta=10,
    )
    legacy = json.dumps(
        {
            "settings": asdict(settings),
            "downloads": [completed.serialize(), active.serialize()],
        }
    )
    store.legacy_path.write_text(legacy, encoding="utf-8")
    loaded, items = store.load()
    assert loaded == settings
    assert items[0] == completed
    assert items[1].id == active.id
    assert (items[1].status, items[1].percent, items[1].speed, items[1].eta) == (
        "Paused",
        42,
        0,
        None,
    )
    store.remove({completed.id, active.id})
    store.close()
    assert store.load() == (settings, [])
    assert store.legacy_path.read_text(encoding="utf-8") == legacy
    store.close()


def test_corrupted_legacy_state_is_preserved_and_can_be_repaired(tmp_path):
    store = Store(tmp_path)
    store.legacy_path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="Saved state is invalid"):
        store.load()
    assert not store.path.exists()
    assert store.legacy_path.read_text() == "{broken"
    store.legacy_path.write_text(
        json.dumps({"settings": asdict(Settings(str(tmp_path))), "downloads": []}),
        encoding="utf-8",
    )
    assert store.load() == (Settings(str(tmp_path)), [])
    store.close()


def test_failed_migration_rolls_back_and_can_be_retried_without_losing_history(tmp_path):
    store = Store(tmp_path)
    item = Download(
        "Done",
        "https://youtu.be/done",
        str(tmp_path),
        None,
        status="Completed",
        percent=100,
    )
    legacy = {
        "settings": asdict(Settings(str(tmp_path))),
        "downloads": [item.serialize()],
    }
    original = json.dumps(legacy)
    store.legacy_path.write_text(original, encoding="utf-8")
    with pytest.raises(ValueError, match="Saved state is invalid"):
        store.load()
    assert store.legacy_path.read_text(encoding="utf-8") == original
    with sqlite3.connect(store.path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 0
        assert not connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    legacy["downloads"][0]["height"] = 720
    store.legacy_path.write_text(json.dumps(legacy), encoding="utf-8")
    assert store.load()[1][0].id == item.id
    store.close()


def test_sqlite_save_rolls_back_settings_and_rows_on_failure(tmp_path):
    store = Store(tmp_path)
    settings = Settings(str(tmp_path), 720, 1, 5)
    original = Download("Original", "https://youtu.be/original", str(tmp_path), 720)
    store.save(settings, [original])
    invalid = Download("Invalid", "https://youtu.be/invalid", str(tmp_path), None)
    with pytest.raises(OSError, match="Could not save the SQLite database"):
        store.save(Settings(str(tmp_path), 2160, 3, 30), [invalid])
    assert store.load() == (settings, [original])
    store.close()


def test_unsupported_database_version_is_not_overwritten(tmp_path):
    store = Store(tmp_path)
    with sqlite3.connect(store.path) as connection:
        connection.execute("PRAGMA user_version = 99")
    with pytest.raises(ValueError, match="Unsupported saved database version"):
        store.load()
    with sqlite3.connect(store.path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 99


def test_progress_is_committed_and_recovery_is_saved_to_the_database(tmp_path):
    store = Store(tmp_path)
    item = Download("Video", "https://youtu.be/video", str(tmp_path), 1080)
    store.save(Settings(str(tmp_path)), [item])
    item.status, item.percent, item.speed, item.eta = "Downloading", 42, 1000, 15
    store.save_item(item)
    with sqlite3.connect(store.path) as connection:
        assert connection.execute(
            "SELECT status, percent, speed, eta FROM downloads WHERE id = ?", (item.id,)
        ).fetchone() == ("Downloading", 42, 1000, 15)
    store.close()
    store.load()
    with sqlite3.connect(store.path) as connection:
        assert connection.execute(
            "SELECT status, percent, speed, eta FROM downloads WHERE id = ?", (item.id,)
        ).fetchone() == ("Paused", 42, 0, None)
    store.close()


@pytest.mark.parametrize(
    "error",
    [
        "ERROR: [youtube] abc_DEF-123: Sign in to confirm you're not a bot. Use cookies.",
        "\x1b[31mERROR:\x1b[0m [youtube] abc: SIGN IN to confirm you\u2019re not a bot.",
        "Sign in to confirm you are not a bot.\nPlease sign in.",
        "ERROR: [youtube] abc: Sign  in\n to confirm you're not a bot.",
    ],
)
def test_recognizes_youtube_bot_verification(error):
    assert is_youtube_bot_check(error)


@pytest.mark.parametrize(
    "error",
    [
        "ERROR: [youtube] abc: Please sign in",
        "ERROR: [youtube] abc: Sign in to confirm your age.",
        "ERROR: [youtube] abc: Private video. Sign in if you've been granted access.",
        "ERROR: HTTP Error 429: Too Many Requests",
        "ERROR: HTTP Error 403: Forbidden",
        "ERROR: No usable JavaScript runtime could be found.",
        "ERROR: Requested format is not available",
        "ERROR: Permission denied: Sign in to confirm you're not a bot.mp4",
        "ERROR: [generic] abc: Sign in to confirm you're not a bot.",
        "Sign in to confirm you're not a botanical expert.",
    ],
)
def test_other_failures_are_not_bot_verification(error):
    assert not is_youtube_bot_check(error)


def test_recognizes_actual_ytdlp_download_error_format():
    with yt_dlp.YoutubeDL({"quiet": True, "no_color": True}) as downloader:
        with pytest.raises(yt_dlp.utils.DownloadError) as failure:
            downloader.report_error("[youtube] abc: Sign in to confirm you're not a bot.")
    assert is_youtube_bot_check(str(failure.value))


@pytest.mark.parametrize("seconds", [0, 29, 86401, 300.5, True])
def test_invalid_failover_cooldown_is_rejected_without_overwriting_state(tmp_path, seconds):
    store = Store(tmp_path)
    invalid = Settings(str(tmp_path), failover_cooldown_seconds=seconds)
    with pytest.raises(ValueError, match="Invalid saved failover cooldown"):
        store.save(invalid, [])
    original = json.dumps({"settings": asdict(invalid), "downloads": []})
    store.legacy_path.write_text(original, encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid saved failover cooldown"):
        store.load()
    assert store.legacy_path.read_text(encoding="utf-8") == original
    assert not store.path.exists()


def test_retry_deadline_and_bot_failure_survive_repeated_restarts(tmp_path):
    store = Store(tmp_path)
    settings = Settings(str(tmp_path), failover_cooldown_seconds=30)
    item = Download(
        "Bot check",
        "https://youtu.be/abc",
        str(tmp_path),
        720,
        status="Retry scheduled",
        percent=42,
        error="ERROR: [youtube] abc: Sign in to confirm you're not a bot.",
        retry_at=130,
        bot_check_at=100,
    )
    store.save(settings, [item])
    for _ in range(2):
        store.close()
        assert store.load() == (settings, [item])
    store.close()


@pytest.mark.parametrize("timestamp", [-1, float("inf"), float("nan"), 1e100, True, "100"])
def test_invalid_retry_timestamp_is_rejected(tmp_path, timestamp):
    item = Download("Invalid", "https://youtu.be/abc", str(tmp_path), 720, retry_at=timestamp)
    store = Store(tmp_path)
    with pytest.raises(ValueError, match="Invalid saved retry timestamp"):
        store.save(Settings(str(tmp_path)), [item])
    assert store.load()[1] == []
    store.close()


@pytest.mark.parametrize(
    "retry_at,bot_check_at,error",
    [
        (None, 100, "Sign in to confirm you're not a bot."),
        (130, None, "Sign in to confirm you're not a bot."),
        (110, 100, "Sign in to confirm you're not a bot."),
        (130, 100, "HTTP Error 429"),
    ],
)
def test_invalid_scheduled_retry_is_not_saved(tmp_path, retry_at, bot_check_at, error):
    item = Download(
        "Invalid",
        "https://youtu.be/abc",
        str(tmp_path),
        720,
        status="Retry scheduled",
        retry_at=retry_at,
        bot_check_at=bot_check_at,
        error=error,
    )
    store = Store(tmp_path)
    with pytest.raises(ValueError, match="Invalid saved bot-check retry"):
        store.save(Settings(str(tmp_path)), [item])
    assert store.load()[1] == []
    store.close()


@pytest.fixture
def v1_store(tmp_path):
    store = Store(tmp_path)
    settings = Settings(str(tmp_path), 2160, 3, 17)
    items = [
        Download(
            "Done",
            "https://youtu.be/done",
            str(tmp_path),
            720,
            status="Completed",
            percent=100,
            filename="done.mkv",
        ),
        Download("Paused", "https://youtu.be/paused", str(tmp_path), 1080, status="Paused"),
    ]
    with sqlite3.connect(store.path) as connection:
        connection.execute(
            "CREATE TABLE settings (id INTEGER PRIMARY KEY, destination TEXT NOT NULL, "
            "height INTEGER NOT NULL, concurrent INTEGER NOT NULL, pause_seconds INTEGER NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE downloads (id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, "
            "destination TEXT NOT NULL, height INTEGER NOT NULL, status TEXT NOT NULL, "
            "percent REAL NOT NULL, speed REAL NOT NULL, eta REAL, created TEXT NOT NULL, "
            "error TEXT NOT NULL, filename TEXT NOT NULL, actual_quality TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO settings VALUES (1, ?, ?, ?, ?)",
            (settings.destination, settings.height, settings.concurrent, settings.pause_seconds),
        )
        connection.executemany(
            "INSERT INTO downloads VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    item.id,
                    item.title,
                    item.url,
                    item.destination,
                    item.height,
                    item.status,
                    item.percent,
                    item.speed,
                    item.eta,
                    item.created,
                    item.error,
                    item.filename,
                    item.actual_quality,
                )
                for item in items
            ],
        )
        connection.execute("PRAGMA user_version = 1")
    return store, settings, items


def test_v1_database_upgrade_preserves_settings_history_and_order(v1_store):
    store, settings, items = v1_store
    assert store.load() == (settings, items)
    with sqlite3.connect(store.path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 2
    store.close()
    assert store.load() == (settings, items)
    store.close()


def test_v1_upgrade_failure_rolls_back_and_can_be_retried(v1_store, monkeypatch):
    store, settings, items = v1_store
    connect = sqlite3.connect

    class FailingConnection(sqlite3.Connection):
        def execute(self, sql, *args, **kwargs):
            if sql == "ALTER TABLE downloads ADD COLUMN bot_check_at REAL":
                raise sqlite3.OperationalError("Simulated migration failure")
            return super().execute(sql, *args, **kwargs)

    monkeypatch.setattr(
        "yayd.storage.sqlite3.connect",
        lambda *args, **kwargs: connect(*args, **kwargs, factory=FailingConnection),
    )
    with pytest.raises(OSError, match="Simulated migration failure"):
        store.load()
    monkeypatch.setattr("yayd.storage.sqlite3.connect", connect)
    with connect(store.path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert "failover_cooldown_seconds" not in {
            row[1] for row in connection.execute("PRAGMA table_info(settings)")
        }
        assert "retry_at" not in {
            row[1] for row in connection.execute("PRAGMA table_info(downloads)")
        }
        assert connection.execute("SELECT id FROM downloads ORDER BY rowid").fetchall() == [
            (item.id,) for item in items
        ]
    assert store.load() == (settings, items)
    store.close()


def test_old_saved_bot_failures_get_one_fresh_persisted_cooldown(v1_store, monkeypatch):
    store, settings, items = v1_store
    monkeypatch.setattr("yayd.storage.time.time", lambda: 100.0)
    bot_error = "ERROR: [youtube] abc: Sign in to confirm you're not a bot."
    with sqlite3.connect(store.path) as connection:
        connection.execute(
            "UPDATE downloads SET status = 'Failed', error = ? WHERE id = ?",
            (bot_error, items[1].id),
        )
    _, restored = store.load()
    assert restored[0] == items[0]
    assert (restored[1].status, restored[1].bot_check_at, restored[1].retry_at) == (
        "Retry scheduled",
        100,
        400,
    )
    store.close()
    monkeypatch.setattr("yayd.storage.time.time", lambda: 350.0)
    assert store.load() == (settings, restored)
    store.close()
