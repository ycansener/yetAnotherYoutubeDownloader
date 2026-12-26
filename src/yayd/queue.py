import re
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from yayd.backend import DownloadWorker
from yayd.domain import ACTIVE

MEDIA_EXTENSIONS = {
    "mkv",
    "mp4",
    "webm",
    "m4a",
    "mka",
    "aac",
    "opus",
    "ogg",
    "mp3",
    "3gp",
    "flv",
    "ts",
}


class Queue(QObject):
    updated = Signal()
    storage_error = Signal(str)
    removal_error = Signal(str)

    def __init__(self, store, settings, items, parent=None, worker_factory=DownloadWorker):
        super().__init__(parent)
        self.store, self.settings, self.items = store, settings, items
        self.workers = {}
        self.worker_factory = worker_factory
        self.closing = False
        self.storage_blocked = False
        self.last_completed_at = None
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.pump)
        self.timer.start()

    def storage_failure(self, exc):
        if not self.storage_blocked:
            self.storage_blocked = True
            self.storage_error.emit(str(exc))

    def save(self, settings=None):
        try:
            self.store.save(settings if settings is not None else self.settings, self.items)
            self.storage_blocked = False
            return True
        except OSError as exc:
            self.storage_failure(exc)
            return False

    def add(self, items):
        try:
            self.store.save(self.settings, items)
            self.storage_blocked = False
        except OSError as exc:
            self.storage_failure(exc)
            return
        self.items.extend(items)
        self.updated.emit()

    def pump(self):
        if self.closing or self.storage_blocked:
            return
        for item in self.items:
            if len(self.workers) >= self.settings.concurrent:
                break
            if item.status != "Queued" or item.id in self.workers:
                continue
            if (
                self.last_completed_at is not None
                and time.monotonic() - self.last_completed_at < self.settings.pause_seconds
            ):
                break
            previous_error = item.error
            item.status = "Preparing"
            item.error = ""
            if not self.save_item(item):
                item.status = "Queued"
                item.error = previous_error
                break
            worker = self.worker_factory(item, self)
            self.workers[item.id] = worker
            worker.changed.connect(self.change)
            worker.outcome.connect(self.outcome)
            worker.finished.connect(lambda item_id=item.id: self.finished(item_id))
            worker.start()
            self.updated.emit()

    def save_item(self, item):
        try:
            self.store.save_item(item)
            self.storage_blocked = False
            return True
        except OSError as exc:
            self.storage_failure(exc)
            return False

    def change(self, item_id, values):
        item = next((item for item in self.items if item.id == item_id), None)
        if item:
            for key, value in values.items():
                setattr(item, key, value)
            self.save_item(item)
            self.updated.emit()

    def outcome(self, item_id, status, error):
        values = {"status": status, "error": error, "speed": 0, "eta": None}
        if status == "Completed":
            self.last_completed_at = time.monotonic()
            values["percent"] = 100
        self.change(item_id, values)

    def finished(self, item_id):
        worker = self.workers.pop(item_id, None)
        if worker:
            worker.deleteLater()
        self.updated.emit()

    def pause(self, ids, cancel=False):
        for item in self.items:
            if item.id not in ids:
                continue
            status = "Cancelled" if cancel else "Paused"
            if item.id in self.workers:
                self.workers[item.id].stop(status)
            elif item.status == "Queued":
                item.status = status
        self.save()
        self.updated.emit()

    def resume(self, ids):
        for item in self.items:
            if (
                item.id in ids
                and item.id not in self.workers
                and item.status in {"Paused", "Failed", "Cancelled"}
            ):
                item.status = "Queued"
                item.error = ""
        self.save()
        self.updated.emit()

    def download_files(self, item, removable):
        destination = Path(item.destination)
        if not destination.is_absolute() or not re.fullmatch(r"[a-fA-F0-9]{32}", item.id):
            raise OSError("Cannot safely identify this download's files.")
        root = destination.resolve()
        files = set()
        if item.filename:
            filename = Path(item.filename)
            if not filename.is_absolute():
                filename = destination / filename
            if (
                filename.parent.resolve() != root
                or filename.suffix.lower()[1:] not in MEDIA_EXTENSIONS
            ):
                raise OSError("The recorded file is not a media file in the current destination.")
            files.add(root / filename.name)
        if any(
            other.id != item.id
            and other.id not in removable
            and other.id[:8].casefold() == item.id[:8].casefold()
            for other in self.items
        ):
            raise OSError("Files share an identifier with another download; delete them manually.")
        pattern = re.compile(
            rf" \[{re.escape(item.id[:8])}\]\.(?:f[\w-]+\.)?(?:temp\.)?"
            rf"(?:{'|'.join(sorted(MEDIA_EXTENSIONS))})(?:\.part(?:-Frag\d+)?)?(?:\.ytdl)?$",
            re.IGNORECASE,
        )
        try:
            for path in root.iterdir():
                if pattern.search(path.name) and not path.is_dir():
                    files.add(path)
        except FileNotFoundError:
            pass
        filenames = {Path(path.name) for path in files}
        for other in self.items:
            if other.id not in removable and other.filename:
                filename = Path(other.filename)
                if not filename.is_absolute():
                    filename = Path(other.destination) / filename
                if (
                    Path(filename.name) in filenames
                    and (filename.parent.resolve() / filename.name) in files
                ):
                    raise OSError("A file is still referenced by another download.")
        return files

    def remove(self, ids, delete_files=False):
        removable = {
            item.id for item in self.items if item.id in ids and item.id not in self.workers
        }
        errors = []
        if delete_files:
            for item in self.items:
                if item.id not in removable:
                    continue
                try:
                    for path in sorted(self.download_files(item, removable)):
                        path.unlink(missing_ok=True)
                except (OSError, ValueError, RuntimeError) as exc:
                    removable.remove(item.id)
                    errors.append(f"{item.title}: {exc}")
        try:
            self.store.remove(removable)
            self.storage_blocked = False
        except OSError as exc:
            detail = " Some files may already have been deleted." if delete_files else ""
            self.storage_failure(OSError(f"{exc}{detail}"))
            if errors:
                self.removal_error.emit("\n".join(errors))
            return
        self.items[:] = [item for item in self.items if item.id not in removable]
        self.updated.emit()
        if errors:
            self.removal_error.emit(
                "These downloads remain in the list because their files could not be deleted. "
                "Some files may already have been deleted.\n\n" + "\n".join(errors)
            )

    def cancel_and_save(self):
        saved_items = [
            replace(item, status="Cancelled", speed=0, eta=None)
            if item.status in ACTIVE or item.status == "Queued"
            else item
            for item in self.items
        ]
        try:
            self.store.save(self.settings, saved_items)
            self.storage_blocked = False
        except OSError as exc:
            self.storage_failure(exc)
            return False
        for item, saved in zip(self.items, saved_items, strict=True):
            item.status, item.speed, item.eta = saved.status, saved.speed, saved.eta
        self.shutdown(cancel=True)
        self.updated.emit()
        return True

    def shutdown(self, cancel=False):
        self.closing = True
        self.timer.stop()
        for worker in list(self.workers.values()):
            worker.stop("Cancelled" if cancel else "Paused")
        return not self.workers

    def idle(self):
        return not self.workers and not any(item.status in ACTIVE for item in self.items)
