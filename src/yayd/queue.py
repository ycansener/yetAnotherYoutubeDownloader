import re
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from yayd.backend import DownloadWorker
from yayd.domain import ACTIVE, is_youtube_bot_check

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
        self.retry_probe_id = None
        self.last_retry_update = None
        self.stop_requests = {}
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.pump)
        self.timer.start()

    def storage_failure(self, exc):
        if not self.storage_blocked:
            self.storage_blocked = True
            self.storage_error.emit(str(exc))

    def save(self, settings=None):
        saved_items = self.items
        if settings is not None:
            waiting = [item for item in self.items if item.status == "Retry scheduled"]
            if waiting:
                deadline = (
                    max(item.bot_check_at for item in waiting) + settings.failover_cooldown_seconds
                )
                saved_items = [
                    replace(item, retry_at=deadline) if item.status == "Retry scheduled" else item
                    for item in self.items
                ]
        try:
            self.store.save(settings if settings is not None else self.settings, saved_items)
            for item, saved in zip(self.items, saved_items, strict=True):
                item.retry_at = saved.retry_at
            self.storage_blocked = False
            return True
        except OSError as exc:
            self.storage_failure(exc)
            return False

    def add(self, items):
        try:
            self.store.save(self.settings, self.items + items if self.storage_blocked else items)
            self.storage_blocked = False
        except OSError as exc:
            self.storage_failure(exc)
            return
        self.items.extend(items)
        self.updated.emit()

    def pump(self):
        if self.closing or self.storage_blocked:
            return
        retries = [item for item in self.items if item.status == "Retry scheduled"]
        if self.retry_probe_id is not None:
            if retries:
                self.update_retry_clock(time.time())
            return
        if retries:
            now = time.time()
            if (
                now < max(item.retry_at for item in retries)
                or self.success_wait_seconds() > 0
                or len(self.workers) >= self.settings.concurrent
            ):
                self.update_retry_clock(now)
                return
            item = next((item for item in retries if item.id not in self.workers), None)
            if item is not None:
                self.retry_probe_id = item.id
                if not self.start_download(item):
                    self.retry_probe_id = None
            return
        for item in self.items:
            if len(self.workers) >= self.settings.concurrent:
                break
            if item.status != "Queued" or item.id in self.workers:
                continue
            if self.success_wait_seconds() > 0 or any(
                item.status == "Retry scheduled" for item in self.items
            ):
                break
            if not self.start_download(item):
                break

    def success_wait_seconds(self):
        if self.last_completed_at is None:
            return 0
        return max(0, self.settings.pause_seconds - (time.monotonic() - self.last_completed_at))

    def update_retry_clock(self, now):
        second = int(now)
        if self.last_retry_update != second:
            self.last_retry_update = second
            self.updated.emit()

    def start_download(self, item):
        previous = replace(item)
        item.status, item.error, item.retry_at, item.bot_check_at = "Preparing", "", None, None
        if not self.save_item(item):
            item.status, item.error = previous.status, previous.error
            item.retry_at, item.bot_check_at = previous.retry_at, previous.bot_check_at
            return False
        worker = self.worker_factory(item, self)
        self.workers[item.id] = worker
        worker.changed.connect(self.change)
        worker.outcome.connect(self.outcome)
        worker.finished.connect(lambda item_id=item.id: self.finished(item_id))
        worker.start()
        self.updated.emit()
        return True

    def save_item(self, item):
        if self.storage_blocked:
            return self.save()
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
        item = next((item for item in self.items if item.id == item_id), None)
        if item is None:
            return
        requested = self.stop_requests.pop(item_id, None)
        if requested and status != "Completed":
            status, error = requested, ""
        if status == "Failed" and not self.closing and is_youtube_bot_check(error):
            item.status, item.error, item.speed, item.eta = "Retry scheduled", error, 0, None
            item.bot_check_at = time.time()
            waiting = [entry for entry in self.items if entry.status == "Retry scheduled"]
            deadline = (
                max(entry.bot_check_at for entry in waiting)
                + self.settings.failover_cooldown_seconds
            )
            for entry in waiting:
                entry.retry_at = deadline
            self.save()
            self.updated.emit()
            return
        values = {
            "status": status,
            "error": error,
            "speed": 0,
            "eta": None,
            "retry_at": None,
            "bot_check_at": None,
        }
        if status == "Completed":
            self.last_completed_at = time.monotonic()
            values["percent"] = 100
        self.change(item_id, values)

    def finished(self, item_id):
        worker = self.workers.pop(item_id, None)
        self.stop_requests.pop(item_id, None)
        if self.retry_probe_id == item_id:
            self.retry_probe_id = None
        if worker:
            worker.deleteLater()
        self.updated.emit()

    def pause(self, ids, cancel=False):
        for item in self.items:
            if item.id not in ids:
                continue
            status = "Cancelled" if cancel else "Paused"
            if item.status == "Retry scheduled":
                item.status, item.retry_at, item.bot_check_at = status, None, None
            if item.id in self.workers:
                self.stop_requests[item.id] = status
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
                and item.status in {"Paused", "Failed", "Cancelled", "Retry scheduled"}
            ):
                item.status = "Queued"
                item.error = ""
                item.retry_at = item.bot_check_at = None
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
        except OSError as exc:
            detail = " Some files may already have been deleted." if delete_files else ""
            self.storage_failure(OSError(f"{exc}{detail}"))
            if errors:
                self.removal_error.emit("\n".join(errors))
            return
        self.items[:] = [item for item in self.items if item.id not in removable]
        if self.storage_blocked:
            self.save()
        self.updated.emit()
        if errors:
            self.removal_error.emit(
                "These downloads remain in the list because their files could not be deleted. "
                "Some files may already have been deleted.\n\n" + "\n".join(errors)
            )

    def cancel_and_save(self):
        saved_items = [
            replace(item, status="Cancelled", speed=0, eta=None, retry_at=None, bot_check_at=None)
            if item.status in ACTIVE or item.status in {"Queued", "Retry scheduled"}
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
            item.retry_at, item.bot_check_at = saved.retry_at, saved.bot_check_at
        self.shutdown(cancel=True)
        self.updated.emit()
        return True

    def shutdown(self, cancel=False):
        self.closing = True
        self.timer.stop()
        status = "Cancelled" if cancel else "Paused"
        waiting = [item for item in self.items if item.status == "Retry scheduled"]
        for item in waiting:
            item.status, item.retry_at, item.bot_check_at = status, None, None
        if waiting:
            self.save()
        workers = list(self.workers.items())
        self.stop_requests.update({item_id: status for item_id, _ in workers})
        for _, worker in workers:
            worker.stop(status)
        return not self.workers

    def idle(self):
        return not self.workers and not any(item.status in ACTIVE for item in self.items)
