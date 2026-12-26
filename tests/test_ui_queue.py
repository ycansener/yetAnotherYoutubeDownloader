import sqlite3
from unittest.mock import Mock, patch

import pytest
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QDialog, QMessageBox, QSystemTrayIcon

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
    window.tray.hide()
    window.hide()
    window.queue.shutdown()
    window.queue.store.close()
    window.deleteLater()


@pytest.fixture
def tray_window(app, tmp_path, monkeypatch):
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr("yayd.app.QTimer.singleShot", lambda *_: None)
    quit_app = Mock()
    monkeypatch.setattr(app, "quit", quit_app)
    previous_quit_policy = app.quitOnLastWindowClosed()
    app.setQuitOnLastWindowClosed(False)
    items = [
        Download("Active", "https://youtu.be/active", str(tmp_path), 720, status="Paused"),
        Download("Upcoming", "https://youtu.be/upcoming", str(tmp_path), 720, status="Paused"),
        Download("History", "https://youtu.be/history", str(tmp_path), 720, status="Completed"),
    ]
    store = Store(tmp_path)
    store.save(Settings(str(tmp_path), 1080, 1, 17), items)
    window = MainWindow(store)
    window.queue.timer.stop()
    window.queue.worker_factory = FakeWorker
    for item in window.queue.items[:2]:
        item.status = "Queued"
    window.queue.pump()
    window.show()
    app.processEvents()
    yield window, quit_app
    window.tray.hide()
    window.hide()
    window.queue.shutdown()
    window.queue.store.close()
    window.deleteLater()
    app.setQuitOnLastWindowClosed(previous_quit_policy)


@pytest.mark.parametrize("close_action", ["window", "taskbar"])
def test_window_close_hides_to_tray_notifies_and_keeps_downloads_running(
    app, tray_window, close_action
):
    window, quit_app = tray_window
    worker = next(iter(window.queue.workers.values()))
    ids = [item.id for item in window.queue.items]
    with patch.object(window.tray, "showMessage") as notification:
        if close_action == "window":
            window.close()
        else:
            event = QCloseEvent()
            app.sendEvent(window, event)
            assert not event.isAccepted()
        assert not window.isVisible()
        assert window.tray.isVisible()
        assert worker.stopped is None
        assert [item.id for item in window.queue.items] == ids
        assert not window.queue.closing
        assert not window.pending_close
        quit_app.assert_not_called()
        notification.assert_called_once()
        assert "still running" in notification.call_args.args[1]
        assert notification.call_args.args[3] == 4000


@pytest.mark.parametrize(
    "reason,restored",
    [
        (QSystemTrayIcon.ActivationReason.DoubleClick, True),
        (QSystemTrayIcon.ActivationReason.Trigger, True),
        (QSystemTrayIcon.ActivationReason.Context, False),
    ],
)
def test_tray_activation_restores_without_shutting_down(tray_window, reason, restored):
    window, quit_app = tray_window
    window.hide()
    window.tray.activated.emit(reason)
    assert window.isVisible() == restored
    assert not window.queue.closing
    quit_app.assert_not_called()


def test_cancel_shutdown_leaves_the_queue_and_workers_unchanged(tray_window):
    window, quit_app = tray_window
    ids = [item.id for item in window.queue.items]
    worker = next(iter(window.queue.workers.values()))
    assert window.tray.contextMenu().actions()[-1] == window.shutdown_action
    with patch(
        "yayd.app.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel
    ) as ask:
        window.shutdown_action.trigger()
    assert "Ongoing and upcoming downloads will be cancelled" in ask.call_args.args[2]
    assert ask.call_args.args[-2] == (
        QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel
    )
    assert ask.call_args.args[-1] == QMessageBox.StandardButton.Cancel
    assert [item.id for item in window.queue.items] == ids
    assert worker.stopped is None
    assert not window.pending_close
    assert not window.queue.closing
    quit_app.assert_not_called()


def test_confirmed_shutdown_cancels_retains_history_and_waits_for_workers(tray_window, tmp_path):
    window, quit_app = tray_window
    worker = next(iter(window.queue.workers.values()))
    media = tmp_path / "download.part"
    media.write_bytes(b"keep this partial download")
    with patch("yayd.app.QMessageBox.question", return_value=QMessageBox.StandardButton.Ok):
        window.shutdown_action.trigger()
    assert worker.stopped == "Cancelled"
    assert window.pending_close
    assert window.queue.closing
    assert [item.status for item in window.queue.items] == ["Cancelled", "Cancelled", "Completed"]
    assert window.queue.store.load() == (window.queue.settings, window.queue.items)
    assert media.read_bytes() == b"keep this partial download"
    quit_app.assert_not_called()
    worker.finish("Cancelled")
    window.close()
    assert not window.tray.isVisible()
    assert window.queue.store.load() == (window.queue.settings, window.queue.items)
    quit_app.assert_called_once()


def test_shutdown_is_aborted_when_the_retained_queue_cannot_be_saved(tray_window):
    window, quit_app = tray_window
    ids = [item.id for item in window.queue.items]
    worker = next(iter(window.queue.workers.values()))

    def close_during_error(*_):
        worker.finish("Completed")
        window.close()

    with (
        patch("yayd.app.QMessageBox.question", return_value=QMessageBox.StandardButton.Ok),
        patch("yayd.app.QMessageBox.critical", side_effect=close_during_error) as error,
        patch.object(window.queue.store, "save", side_effect=[OSError("Disk unavailable"), None]),
    ):
        window.request_shutdown()
    error.assert_called_once()
    assert [item.id for item in window.queue.items] == ids
    assert worker.stopped is None
    assert not window.pending_close
    assert not window.queue.closing
    assert window.isVisible()
    quit_app.assert_not_called()


def test_no_tray_keeps_window_accessible_with_shutdown_menu(tray_window, monkeypatch):
    window, quit_app = tray_window
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    with patch("yayd.app.QMessageBox.information") as information:
        window.close()
    assert window.isVisible()
    assert not window.queue.closing
    information.assert_called_once()
    assert "Application > Shutdown" in information.call_args.args[2]
    quit_app.assert_not_called()


def test_retained_shutdown_handles_workers_finishing_during_cancellation(app, tmp_path):
    class ImmediateStopWorker(FakeWorker):
        def stop(self, status="Paused"):
            super().stop(status)
            self.finish(status)

    items = [Download(f"Video {i}", f"https://youtu.be/{i}", str(tmp_path), 720) for i in range(2)]
    queue = Queue(
        Store(tmp_path),
        Settings(str(tmp_path), concurrent=2),
        items,
        worker_factory=ImmediateStopWorker,
    )
    queue.timer.stop()
    queue.pump()
    assert queue.cancel_and_save()
    assert not queue.workers
    assert [item.status for item in queue.items] == ["Cancelled", "Cancelled"]
    assert queue.store.load() == (queue.settings, queue.items)
    queue.store.close()


def test_queue_commits_progress_completion_and_explicit_removal(app, tmp_path):
    store = Store(tmp_path)
    queue = Queue(store, Settings(str(tmp_path)), [], worker_factory=FakeWorker)
    queue.timer.stop()
    item = Download("Video", "https://youtu.be/video", str(tmp_path), 720)
    queue.add([item])
    queue.pump()
    worker = queue.workers[item.id]
    worker.changed.emit(item.id, {"status": "Downloading", "percent": 42, "speed": 1000, "eta": 15})
    with sqlite3.connect(store.path) as connection:
        assert connection.execute(
            "SELECT status, percent, speed, eta FROM downloads WHERE id = ?", (item.id,)
        ).fetchone() == ("Downloading", 42, 1000, 15)
    worker.finish("Completed")
    assert store.load()[1] == [item]
    queue.remove({item.id})
    assert queue.items == []
    store.close()
    assert store.load()[1] == []
    queue.shutdown()
    store.close()


def test_completed_download_is_visible_after_shutdown_and_restart_until_removed(
    app,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(app, "quit", Mock())
    previous_policy = app.quitOnLastWindowClosed()
    app.setQuitOnLastWindowClosed(False)
    store = Store(tmp_path)
    item = Download(
        "Completed video",
        "https://youtu.be/done",
        str(tmp_path),
        720,
        status="Completed",
        percent=100,
        filename="done.mkv",
        actual_quality="720p",
    )
    store.save(Settings(str(tmp_path)), [item])
    windows = []
    try:
        first = MainWindow(store)
        windows.append(first)
        first.queue.timer.stop()
        first.show()
        with patch("yayd.app.QMessageBox.question", return_value=QMessageBox.StandardButton.Ok):
            first.request_shutdown()
        second = MainWindow(Store(tmp_path))
        windows.append(second)
        second.queue.timer.stop()
        second.show()
        app.processEvents()
        assert second.model.rowCount() == 1
        assert second.model.index(0, 0).data() == item.title
        assert second.model.index(0, 1).data() == "Completed"
        assert second.model.index(0, 2).data() == 100
        assert second.queue.items == [item]
        second.table.selectRow(0)
        with patch("yayd.app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            second.remove()
        assert second.model.rowCount() == 0
        second.queue.store.close()
        assert second.queue.store.load()[1] == []
    finally:
        for window in windows:
            window.tray.hide()
            window.hide()
            window.queue.shutdown()
            window.queue.store.close()
            window.deleteLater()
        app.setQuitOnLastWindowClosed(previous_policy)


def test_failed_add_or_remove_does_not_change_the_visible_list(app, tmp_path):
    store = Store(tmp_path)
    completed = Download(
        "Done",
        "https://youtu.be/done",
        str(tmp_path),
        720,
        status="Completed",
        percent=100,
    )
    store.save(Settings(str(tmp_path)), [completed])
    queue = Queue(store, Settings(str(tmp_path)), [completed], worker_factory=FakeWorker)
    queue.timer.stop()
    with patch.object(store, "save", side_effect=OSError("Disk unavailable")):
        queue.add([Download("New", "https://youtu.be/new", str(tmp_path), 720)])
    assert queue.items == [completed]
    with patch.object(store, "remove", side_effect=OSError("Disk unavailable")):
        queue.remove({completed.id})
    assert queue.items == [completed]
    assert store.load()[1] == [completed]
    queue.shutdown()
    store.close()


def test_failed_preparation_blocks_scheduling_until_a_successful_save(app, tmp_path):
    store = Store(tmp_path)
    items = [Download(f"Video {i}", f"https://youtu.be/{i}", str(tmp_path), 720) for i in range(2)]
    queue = Queue(store, Settings(str(tmp_path)), [], worker_factory=FakeWorker)
    queue.timer.stop()
    queue.add(items)
    errors = []
    queue.storage_error.connect(errors.append)
    with patch.object(store, "save_item", side_effect=OSError("Database locked")):
        queue.pump()
        queue.pump()
    assert not queue.workers
    assert all(item.status == "Queued" for item in items)
    assert errors == ["Database locked"]
    assert queue.save()
    queue.pump()
    assert len(queue.workers) == 2
    queue.shutdown()
    store.close()
