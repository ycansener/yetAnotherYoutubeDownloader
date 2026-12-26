import json
import math
import sqlite3
import time
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path

from yayd.domain import ACTIVE, QUALITIES, Download, Settings, is_youtube_bot_check

DOWNLOAD_COLUMNS = tuple(field.name for field in fields(Download))
DOWNLOAD_UPSERT = (
    f"INSERT INTO downloads ({', '.join(DOWNLOAD_COLUMNS)}) "
    f"VALUES ({', '.join('?' for _ in DOWNLOAD_COLUMNS)}) "
    "ON CONFLICT(id) DO UPDATE SET "
    + ", ".join(f"{name} = excluded.{name}" for name in DOWNLOAD_COLUMNS if name != "id")
)
SETTINGS_UPSERT = """
INSERT INTO settings (id, destination, height, concurrent, pause_seconds, failover_cooldown_seconds)
VALUES (1, ?, ?, ?, ?, ?)
ON CONFLICT(id) DO UPDATE SET
destination = excluded.destination, height = excluded.height,
concurrent = excluded.concurrent, pause_seconds = excluded.pause_seconds,
failover_cooldown_seconds = excluded.failover_cooldown_seconds
"""
SCHEMA = (
    """CREATE TABLE settings (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        destination TEXT NOT NULL,
        height INTEGER NOT NULL,
        concurrent INTEGER NOT NULL CHECK (concurrent BETWEEN 1 AND 8),
        pause_seconds INTEGER NOT NULL CHECK (pause_seconds BETWEEN 0 AND 3600),
        failover_cooldown_seconds INTEGER NOT NULL
            CHECK (failover_cooldown_seconds BETWEEN 30 AND 86400)
    )""",
    """CREATE TABLE downloads (
        id TEXT PRIMARY KEY NOT NULL,
        title TEXT NOT NULL,
        url TEXT NOT NULL,
        destination TEXT NOT NULL,
        height INTEGER NOT NULL,
        status TEXT NOT NULL,
        percent REAL NOT NULL,
        speed REAL NOT NULL,
        eta REAL,
        created TEXT NOT NULL,
        error TEXT NOT NULL,
        filename TEXT NOT NULL,
        actual_quality TEXT NOT NULL,
        retry_at REAL,
        bot_check_at REAL
    )""",
)


class Store:
    def __init__(self, directory: Path):
        self.path = directory / "state.sqlite3"
        self.legacy_path = directory / "state.json"
        self._connection = None

    @staticmethod
    def validate_settings(settings):
        if settings.height not in {height for _, height in QUALITIES}:
            raise ValueError("Invalid saved quality.")
        if not 1 <= settings.concurrent <= 8:
            raise ValueError("Invalid saved concurrency.")
        if type(settings.pause_seconds) is not int or not 0 <= settings.pause_seconds <= 3600:
            raise ValueError("Invalid saved download pause.")
        if (
            type(settings.failover_cooldown_seconds) is not int
            or not 30 <= settings.failover_cooldown_seconds <= 86400
        ):
            raise ValueError("Invalid saved failover cooldown.")

    @staticmethod
    def validate_retry(item):
        for value in (item.retry_at, item.bot_check_at):
            if value is not None and (
                type(value) not in {int, float} or not math.isfinite(value) or value < 0
            ):
                raise ValueError("Invalid saved retry timestamp.")
            if value is not None:
                try:
                    datetime.fromtimestamp(value, timezone.utc).astimezone()
                except (OverflowError, OSError, ValueError) as exc:
                    raise ValueError("Invalid saved retry timestamp.") from exc
        if item.status == "Retry scheduled" and (
            item.retry_at is None
            or item.bot_check_at is None
            or item.retry_at < item.bot_check_at + 30
            or not is_youtube_bot_check(item.error)
        ):
            raise ValueError("Invalid saved bot-check retry.")

    def legacy_state(self):
        if not self.legacy_path.exists():
            return Settings(), []
        data = json.loads(self.legacy_path.read_text(encoding="utf-8"))
        settings = Settings(**data["settings"])
        self.validate_settings(settings)
        return settings, [Download(**entry) for entry in data["downloads"]]

    @staticmethod
    def write_items(connection, items):
        items = list(items)
        for item in items:
            Store.validate_retry(item)
        connection.executemany(
            DOWNLOAD_UPSERT,
            [tuple(getattr(item, name) for name in DOWNLOAD_COLUMNS) for item in items],
        )

    def connect(self):
        if self._connection is not None:
            return self._connection
        legacy = self.legacy_state() if not self.path.exists() else None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version not in {0, 1, 2}:
                raise ValueError("Unsupported saved database version.")
            if version == 0:
                if connection.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                ).fetchone():
                    raise ValueError("Unrecognized saved database schema.")
                settings, items = legacy if legacy is not None else self.legacy_state()
                connection.execute("BEGIN IMMEDIATE")
                try:
                    for statement in SCHEMA:
                        connection.execute(statement)
                    connection.execute(SETTINGS_UPSERT, tuple(asdict(settings).values()))
                    self.write_items(connection, items)
                    connection.execute("PRAGMA user_version = 2")
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise
            elif version == 1:
                connection.execute("BEGIN IMMEDIATE")
                try:
                    connection.execute(
                        "ALTER TABLE settings ADD COLUMN failover_cooldown_seconds INTEGER "
                        "NOT NULL DEFAULT 300 "
                        "CHECK (failover_cooldown_seconds BETWEEN 30 AND 86400)"
                    )
                    connection.execute("ALTER TABLE downloads ADD COLUMN retry_at REAL")
                    connection.execute("ALTER TABLE downloads ADD COLUMN bot_check_at REAL")
                    connection.execute("PRAGMA user_version = 2")
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = FULL")
        except Exception:
            connection.close()
            raise
        self._connection = connection
        return connection

    def load(self) -> tuple[Settings, list[Download]]:
        try:
            connection = self.connect()
            row = connection.execute("SELECT * FROM settings WHERE id = 1").fetchone()
            if row is None:
                raise ValueError("Missing saved settings.")
            settings = Settings(**{name: row[name] for name in asdict(Settings())})
            self.validate_settings(settings)
            items = [
                Download(**dict(row))
                for row in connection.execute(
                    f"SELECT {', '.join(DOWNLOAD_COLUMNS)} FROM downloads ORDER BY rowid"
                )
            ]
            recovered = []
            restored_bot_failure = False
            for item in items:
                self.validate_retry(item)
                if item.status == "Failed" and is_youtube_bot_check(item.error):
                    item.status = "Retry scheduled"
                    item.bot_check_at = time.time()
                    item.retry_at = item.bot_check_at + settings.failover_cooldown_seconds
                    restored_bot_failure = True
                    recovered.append(item)
                if item.status in ACTIVE or item.speed or item.eta is not None:
                    if item.status in ACTIVE:
                        item.status = "Paused"
                    item.speed = 0
                    item.eta = None
                    recovered.append(item)
            if restored_bot_failure:
                waiting = [item for item in items if item.status == "Retry scheduled"]
                deadline = (
                    max(item.bot_check_at for item in waiting) + settings.failover_cooldown_seconds
                )
                for item in waiting:
                    item.retry_at = deadline
                recovered.extend(waiting)
            if recovered:
                with connection:
                    self.write_items(connection, recovered)
            return settings, items
        except sqlite3.OperationalError as exc:
            raise OSError(f"Could not load the SQLite database: {self.path}: {exc}") from exc
        except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
            raise ValueError(
                f"Saved state is invalid: {exc}. Database: {self.path}; "
                f"legacy backup: {self.legacy_path}. Back it up or repair it before starting."
            ) from exc

    def save(self, settings: Settings, items: list[Download]):
        self.validate_settings(settings)
        try:
            connection = self.connect()
            with connection:
                connection.execute(SETTINGS_UPSERT, tuple(asdict(settings).values()))
                self.write_items(connection, items)
        except sqlite3.Error as exc:
            raise OSError(f"Could not save the SQLite database: {self.path}: {exc}") from exc

    def save_item(self, item: Download):
        try:
            connection = self.connect()
            with connection:
                self.write_items(connection, [item])
        except sqlite3.Error as exc:
            raise OSError(f"Could not save the SQLite database: {self.path}: {exc}") from exc

    def remove(self, ids):
        try:
            connection = self.connect()
            with connection:
                connection.executemany(
                    "DELETE FROM downloads WHERE id = ?", [(id_,) for id_ in ids]
                )
        except sqlite3.Error as exc:
            raise OSError(f"Could not update the SQLite database: {self.path}: {exc}") from exc

    def close(self):
        if self._connection is not None:
            self._connection.close()
            self._connection = None
