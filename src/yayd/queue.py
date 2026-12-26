import time

from PySide6.QtCore import QObject, QTimer, Signal

from yayd.backend import DownloadWorker
from yayd.domain import ACTIVE


class Queue(QObject):
    updated = Signal()
    storage_error = Signal(str)

    def __init__(self, store, settings, items, parent=None, worker_factory=DownloadWorker):
        super().__init__(parent)
        self.store, self.settings, self.items = store, settings, items
        self.workers = {}
        self.worker_factory = worker_factory
        self.closing = False
        self.last_completed_at = None
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.pump)
        self.timer.start()

    def save(self):
        try:
            self.store.save(self.settings, self.items)
            return True
        except OSError as exc:
            self.storage_error.emit(str(exc))
            return False

    def add(self, items):
        self.items.extend(items)
        self.save()
        self.updated.emit()

    def pump(self):
        if self.closing:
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
            item.status = "Preparing"
            item.error = ""
            worker = self.worker_factory(item, self)
            self.workers[item.id] = worker
            worker.changed.connect(self.change)
            worker.outcome.connect(self.outcome)
            worker.finished.connect(lambda item_id=item.id: self.finished(item_id))
            worker.start()
            self.save()
            self.updated.emit()

    def change(self, item_id, values):
        item = next((item for item in self.items if item.id == item_id), None)
        if item:
            for key, value in values.items():
                setattr(item, key, value)
            self.updated.emit()

    def outcome(self, item_id, status, error):
        if status == "Completed":
            self.last_completed_at = time.monotonic()
        self.change(
            item_id,
            {"status": status, "error": error, "speed": 0, "eta": None},
        )
        if status == "Completed":
            self.change(item_id, {"percent": 100})
        self.save()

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

    def remove(self, ids):
        self.items[:] = [
            item for item in self.items if item.id not in ids or item.id in self.workers
        ]
        self.save()
        self.updated.emit()

    def cancel_and_clear(self):
        try:
            self.store.save(self.settings, [])
        except OSError as exc:
            self.storage_error.emit(str(exc))
            return False
        self.items.clear()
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
