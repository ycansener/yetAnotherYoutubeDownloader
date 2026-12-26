import json
import sqlite3
from dataclasses import asdict, fields
from pathlib import Path

from yayd.domain import ACTIVE, QUALITIES, Download, Settings

DOWNLOAD_COLUMNS = tuple(field.name for field in fields(Download))
DOWNLOAD_UPSERT = (
    f"INSERT INTO downloads ({', '.join(DOWNLOAD_COLUMNS)}) "
    f"VALUES ({', '.join('?' for _ in DOWNLOAD_COLUMNS)}) "
    "ON CONFLICT(id) DO UPDATE SET "
    + ", ".join(f"{name} = excluded.{name}" for name in DOWNLOAD_COLUMNS if name != "id")
)
SETTINGS_UPSERT = """
INSERT INTO settings (id, destination, height, concurrent, pause_seconds)
VALUES (1, ?, ?, ?, ?)
ON CONFLICT(id) DO UPDATE SET
destination = excluded.destination, height = excluded.height,
concurrent = excluded.concurrent, pause_seconds = excluded.pause_seconds
"""
SCHEMA = (
    """CREATE TABLE settings (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        destination TEXT NOT NULL,
        height INTEGER NOT NULL,
        concurrent INTEGER NOT NULL CHECK (concurrent BETWEEN 1 AND 8),
        pause_seconds INTEGER NOT NULL CHECK (pause_seconds BETWEEN 0 AND 3600)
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
        actual_quality TEXT NOT NULL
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

    def legacy_state(self):
        if not self.legacy_path.exists():
            return Settings(), []
        data = json.loads(self.legacy_path.read_text(encoding="utf-8"))
        settings = Settings(**data["settings"])
        self.validate_settings(settings)
        return settings, [Download(**entry) for entry in data["downloads"]]

    @staticmethod
    def write_items(connection, items):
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
            if version not in {0, 1}:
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
                    connection.execute("PRAGMA user_version = 1")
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
            for item in items:
                if item.status in ACTIVE or item.speed or item.eta is not None:
                    if item.status in ACTIVE:
                        item.status = "Paused"
                    item.speed = 0
                    item.eta = None
                    recovered.append(item)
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
