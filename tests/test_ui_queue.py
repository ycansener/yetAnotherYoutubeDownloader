from unittest.mock import patch

import pytest
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QDialog

from yayd.app import AddDialog, MainWindow, SettingsDialog
from yayd.domain import Download, Settings
from yayd.queue import Queue
from yayd.storage import Store


class FakeWorker(QObject):
    changed = Signal(str, object)
    outcome = Signal(str, str, str)
    finished = Signal()

    def __init__(self, item, parent=None):
        super().__init__(parent)
        self.item = item
        self.started = False
        self.stopped = None

    def start(self):
        self.started = True

    def stop(self, status="Paused"):
        self.stopped = status

    def finish(self, status, error=""):
        self.outcome.emit(self.item.id, status, error)
        self.finished.emit()


def test_queue_concurrency_pause_retry_and_remove(app, tmp_path):
    items = [Download(f"Video {i}", f"https://youtu.be/{i}", str(tmp_path), 720) for i in range(3)]
    queue = Queue(
        Store(tmp_path), Settings(str(tmp_path), 1080, 2), items, worker_factory=FakeWorker
    )
    queue.timer.stop()
    queue.pump()
    assert len(queue.workers) == 2
    assert items[2].status == "Queued"
    first = queue.workers[items[0].id]
    queue.pause({items[0].id})
    assert first.stopped == "Paused"
    queue.resume({items[0].id})
    assert items[0].status == "Preparing"
    first.finish("Paused")
    assert items[0].status == "Paused"
    queue.pump()
    assert items[2].status == "Preparing"
    queue.workers[items[1].id].finish("Failed", "Network unavailable")
    assert items[1].error == "Network unavailable"
    queue.resume({items[1].id})
    assert items[1].status == "Queued"
    removed, active = items[0], items[2]
    queue.remove({removed.id, active.id})
    assert removed not in queue.items
    assert active in queue.items
    queue.workers[active.id].finish("Completed")
    assert active.percent == 100
    queue.shutdown()


@pytest.mark.parametrize("pause_seconds", [0, 30])
def test_queue_waits_after_completion_and_resumes_at_deadline(
    app, tmp_path, monkeypatch, pause_seconds
):
    clock = {"now": 100.0}
    monkeypatch.setattr("yayd.queue.time.monotonic", lambda: clock["now"])
    items = [Download(f"Video {i}", f"https://youtu.be/{i}", str(tmp_path), 720) for i in range(2)]
    queue = Queue(
        Store(tmp_path),
        Settings(str(tmp_path), 1080, 1, pause_seconds),
        items,
        worker_factory=FakeWorker,
    )
    queue.timer.stop()
    queue.pump()
    queue.workers[items[0].id].finish("Completed")
    queue.pump()
    if pause_seconds:
        assert items[1].status == "Queued"
        clock["now"] = 129.99
        queue.pump()
        assert items[1].status == "Queued"
        clock["now"] = 130.0
        queue.pump()
    assert items[1].status == "Preparing"
    queue.shutdown()


def test_queue_pause_does_not_stop_active_items_and_restarts_on_each_completion(
    app, tmp_path, monkeypatch
):
    clock = {"now": 100.0}
    monkeypatch.setattr("yayd.queue.time.monotonic", lambda: clock["now"])
    items = [Download(f"Video {i}", f"https://youtu.be/{i}", str(tmp_path), 720) for i in range(4)]
    queue = Queue(
        Store(tmp_path),
        Settings(str(tmp_path), 1080, 2, 30),
        items,
        worker_factory=FakeWorker,
    )
    queue.timer.stop()
    queue.pump()
    second = queue.workers[items[1].id]
    queue.workers[items[0].id].finish("Completed")
    clock["now"] = 110
    queue.pump()
    assert second.stopped is None
    assert len(queue.workers) == 1
    second.finish("Completed")
    clock["now"] = 139.99
    queue.pump()
    assert all(item.status == "Queued" for item in items[2:])
    clock["now"] = 140
    queue.pump()
    assert len(queue.workers) == 2
    queue.shutdown()


@pytest.mark.parametrize("status", ["Failed", "Paused", "Cancelled"])
def test_unsuccessful_downloads_do_not_trigger_pause(app, tmp_path, status):
    items = [Download(f"Video {i}", f"https://youtu.be/{i}", str(tmp_path), 720) for i in range(2)]
    queue = Queue(
        Store(tmp_path),
        Settings(str(tmp_path), 1080, 1, 30),
        items,
        worker_factory=FakeWorker,
    )
    queue.timer.stop()
    queue.pump()
    queue.workers[items[0].id].finish(status)
    queue.pump()
    assert items[1].status == "Preparing"
    queue.shutdown()


def test_disabling_pause_releases_waiting_downloads(app, tmp_path, monkeypatch):
    monkeypatch.setattr("yayd.queue.time.monotonic", lambda: 100.0)
    items = [Download(f"Video {i}", f"https://youtu.be/{i}", str(tmp_path), 720) for i in range(2)]
    queue = Queue(
        Store(tmp_path),
        Settings(str(tmp_path), 1080, 1, 30),
        items,
        worker_factory=FakeWorker,
    )
    queue.timer.stop()
    queue.pump()
    queue.workers[items[0].id].finish("Completed")
    queue.pump()
    assert items[1].status == "Queued"
    queue.settings = Settings(str(tmp_path), 1080, 1, 0)
    queue.pump()
    assert items[1].status == "Preparing"
    queue.shutdown()


def test_completion_during_scheduling_blocks_the_next_start(app, tmp_path):
    class ImmediateWorker(FakeWorker):
        def start(self):
            super().start()
            self.finish("Completed")

    items = [Download(f"Video {i}", f"https://youtu.be/{i}", str(tmp_path), 720) for i in range(2)]
    queue = Queue(
        Store(tmp_path),
        Settings(str(tmp_path), 1080, 2, 30),
        items,
        worker_factory=ImmediateWorker,
    )
    queue.timer.stop()
    queue.updated.connect(
        lambda: (
            queue.pump() if items[0].status == "Completed" and items[1].status == "Queued" else None
        )
    )
    queue.pump()
    assert items[0].status == "Completed"
    assert items[1].status == "Queued"
    queue.shutdown()


def test_playlist_selection_per_video_quality_and_unavailable_entries(app, tmp_path):
    settings = Settings(str(tmp_path), 1080)
    dialog = AddDialog(settings)
    dialog.populate(
        {
            "title": "Test playlist",
            "entries": [
                {
                    "title": f"Video {i}",
                    "url": f"https://youtu.be/{i}",
                    "available": [360, 720] if i == 0 else [],
                    "unavailable": i == 2,
                }
                for i in range(3)
            ],
        }
    )
    dialog.table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
    combo = dialog.table.cellWidget(0, 3)
    combo.setCurrentIndex(combo.findData(720))
    dialog.add()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert len(dialog.items) == 1
    assert dialog.items[0].title == "Video 0"
    assert dialog.items[0].height == 720
    assert dialog.items[0].destination == str(tmp_path)
    assert settings.height == 1080
    dialog.select(True)
    assert dialog.table.item(2, 0).checkState() == Qt.CheckState.Unchecked


def test_global_settings_do_not_mutate_existing_items(app, tmp_path):
    settings = Settings(str(tmp_path), 1080)
    item = Download("Test", "https://youtu.be/test", str(tmp_path), settings.height)
    dialog = SettingsDialog(settings)
    dialog.quality.setCurrentIndex(dialog.quality.findData(2160))
    dialog.pause_seconds.setValue(17)
    dialog.save()
    assert dialog.value.height == 2160
    assert item.height == 1080
    assert settings.height == 1080
    assert dialog.value.pause_seconds == 17
    assert settings.pause_seconds == 0


def test_native_window_progress_filter_and_title_action(app, tmp_path):
    store = Store(tmp_path)
    item = Download("My video", "https://youtu.be/test", str(tmp_path), 1080)
    item.status = "Paused"
    item.percent = 34.5
    store.save(Settings(str(tmp_path)), [item])
    window = MainWindow(store)
    window.queue.timer.stop()
    window.show()
    app.processEvents()
    assert window.model.rowCount() == 1
    assert window.model.index(0, 2).data() == 34.5
    assert not window.grab().isNull()
    window.table.selectRow(0)
    with patch("yayd.app.QDesktopServices.openUrl") as open_url:
        window.clicked(window.model.index(0, 0))
        assert open_url.call_args.args[0].toString() == item.url
    dialog = SettingsDialog(window.queue.settings, window)
    with (
        patch("yayd.app.SettingsDialog", return_value=dialog),
        patch.object(dialog, "exec", return_value=QDialog.DialogCode.Rejected),
    ):
        window.item_settings()
    assert dialog.pause_seconds.isHidden()
    assert dialog.layout().labelForField(dialog.pause_seconds).isHidden()
    window.search.setText("absent")
    assert window.model.rowCount() == 0
    window.search.setText("")
    window.filter.setCurrentText("Completed")
    assert window.model.rowCount() == 0
    window.filter.setCurrentText("All")
    assert window.model.rowCount() == 1
    window.close()
