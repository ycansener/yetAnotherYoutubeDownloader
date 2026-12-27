import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from PySide6.QtCore import QItemSelectionModel, QObject, Qt, Signal
from PySide6.QtGui import QCloseEvent, QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
)

from yayd.app import STYLE, AddDialog, MainWindow, SettingsDialog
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


@contextmanager
def context_menu_exec(callback):
    def create_menu(parent):
        menu = QMenu(parent)
        menu.exec = lambda position: callback(menu, position)
        return menu

    with patch("yayd.app.QMenu", side_effect=create_menu) as factory:
        yield factory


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
    dialog.failover_cooldown_seconds.setValue(600)
    dialog.save()
    assert dialog.value.height == 2160
    assert item.height == 1080
    assert settings.height == 1080
    assert dialog.value.pause_seconds == 17
    assert settings.pause_seconds == 0
    assert dialog.value.failover_cooldown_seconds == 600
    assert settings.failover_cooldown_seconds == 300


def test_settings_folder_picker_saves_default_for_new_items(tray_window, tmp_path):
    window, _ = tray_window
    original = window.queue.settings.destination
    existing_destinations = [item.destination for item in window.queue.items]
    destination = str(tmp_path / "chosen-downloads")
    dialog = SettingsDialog(window.queue.settings, window)
    browse = dialog.destination.findChild(QPushButton)
    assert browse.accessibleName() == "Choose download folder"
    with patch("yayd.app.QFileDialog.getExistingDirectory", return_value=destination) as picker:
        browse.click()
    picker.assert_called_once_with(dialog.destination, "Download destination", original)
    assert window.queue.settings.destination == original
    with (
        patch("yayd.app.SettingsDialog", return_value=dialog),
        patch.object(dialog, "exec", side_effect=lambda: (dialog.save(), dialog.result())[1]),
    ):
        window.settings_button.click()
    assert window.queue.settings.destination == destination
    assert window.queue.store.load()[0].destination == destination
    assert AddDialog(window.queue.settings).destination.input.text() == destination
    assert [item.destination for item in window.queue.items] == existing_destinations
    assert Path(destination).is_dir()


def test_cancelled_settings_folder_picker_preserves_default(app, tmp_path):
    settings = Settings(str(tmp_path))
    dialog = SettingsDialog(settings)
    with patch("yayd.app.QFileDialog.getExistingDirectory", return_value=""):
        dialog.destination.findChild(QPushButton).click()
    assert dialog.destination.input.text() == settings.destination
    dialog.reject()
    assert dialog.value is None
    assert settings.destination == str(tmp_path)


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
    assert dialog.failover_cooldown_seconds.isHidden()
    assert dialog.layout().labelForField(dialog.failover_cooldown_seconds).isHidden()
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
    monkeypatch.setattr(QSystemTrayIcon, "supportsMessages", lambda: True)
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
    "status",
    ["Queued", "Preparing", "Downloading", "Merging", "Completed", "Failed", "Paused", "Cancelled"],
)
def test_download_status_changes_notify_once_even_when_hidden(tray_window, status):
    window, _ = tray_window
    first = window.queue.items[0]
    window.queue.change(first.id, {"status": "Paused" if status == "Preparing" else "Preparing"})
    window.hide()
    with patch.object(window.tray, "showMessage") as notification:
        window.queue.change(first.id, {"status": status, "error": "secret URL/path details"})
        window.queue.change(first.id, {"percent": 42, "speed": 1000, "status": status})
        window.refresh()
    notification.assert_called_once()
    heading, message, icon, duration = notification.call_args.args
    assert heading == f"YAYD - {status}"
    assert first.title in message
    assert first.url not in message
    assert first.destination not in message
    assert "secret" not in message
    assert icon == (
        QSystemTrayIcon.MessageIcon.Critical
        if status == "Failed"
        else QSystemTrayIcon.MessageIcon.Information
    )
    assert duration == 6000
    assert not window.isVisible()


def test_bot_retry_notification_shows_time_without_countdown_spam(tray_window):
    window, _ = tray_window
    first = window.queue.items[0]
    with patch.object(window.tray, "showMessage") as notification:
        window.queue.workers[first.id].finish(
            "Failed",
            "ERROR: [youtube] abc: Sign in to confirm you're not a bot.",
        )
        window.queue.pump()
        window.refresh()
    notification.assert_called_once()
    heading, message, icon, _ = notification.call_args.args
    assert heading == "YAYD - Retry scheduled"
    assert first.title in message
    assert "Automatic retry scheduled for" in message
    assert "Sign in" not in message
    assert icon == QSystemTrayIcon.MessageIcon.Warning


def test_new_items_notify_but_removing_history_does_not(tray_window):
    window, _ = tray_window
    extra = Download("New video", "https://youtu.be/new", window.queue.settings.destination, 720)
    with patch.object(window.tray, "showMessage") as notification:
        window.queue.add([extra])
        notification.assert_called_once()
        assert notification.call_args.args[:2] == ("YAYD - Queued", "New video")
        window.queue.remove({extra.id})
        window.refresh()
        notification.assert_called_once()
    assert extra.id not in window.download_statuses


def test_restored_history_does_not_notify(app, tmp_path, monkeypatch):
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr(QSystemTrayIcon, "supportsMessages", lambda: True)
    store = Store(tmp_path)
    store.save(
        Settings(str(tmp_path)),
        [
            Download(
                "History",
                "https://youtu.be/history",
                str(tmp_path),
                720,
                status="Completed",
                percent=100,
            ),
        ],
    )
    with patch.object(QSystemTrayIcon, "showMessage") as notification:
        window = MainWindow(store)
        window.queue.timer.stop()
        window.refresh()
        notification.assert_not_called()
    window.tray.hide()
    window.queue.shutdown()
    window.queue.store.close()
    window.deleteLater()


@pytest.mark.parametrize("unsupported", ["tray", "messages"])
def test_unsupported_desktops_skip_notifications_without_replaying_them(
    tray_window, monkeypatch, unsupported
):
    window, _ = tray_window
    capability = "isSystemTrayAvailable" if unsupported == "tray" else "supportsMessages"
    monkeypatch.setattr(QSystemTrayIcon, capability, lambda: False)
    with patch.object(window.tray, "showMessage") as notification:
        window.queue.workers[window.queue.items[0].id].finish("Completed")
        monkeypatch.setattr(QSystemTrayIcon, capability, lambda: True)
        window.refresh()
        notification.assert_not_called()


def test_shutdown_cancellation_does_not_flood_notifications(tray_window):
    window, _ = tray_window
    with (
        patch("yayd.app.QMessageBox.question", return_value=QMessageBox.StandardButton.Ok),
        patch.object(window.tray, "showMessage") as notification,
    ):
        window.request_shutdown()
        for worker in list(window.queue.workers.values()):
            worker.finish("Cancelled")
        notification.assert_not_called()


def test_notification_click_restores_window(tray_window):
    window, _ = tray_window
    window.hide()
    window.tray.messageClicked.emit()
    assert window.isVisible()
    assert not window.queue.closing


def test_notification_reentrant_refresh_does_not_repeat_alert(tray_window):
    window, _ = tray_window
    with patch.object(
        window.tray, "showMessage", side_effect=lambda *_: window.refresh()
    ) as notice:
        window.queue.workers[window.queue.items[0].id].finish("Completed")
    notice.assert_called_once()


def test_filtered_download_completion_still_notifies(tray_window):
    window, _ = tray_window
    window.search.setText("no matching downloads")
    assert window.model.rowCount() == 0
    with patch.object(window.tray, "showMessage") as notification:
        window.queue.workers[window.queue.items[0].id].finish("Completed")
    notification.assert_called_once()
    assert notification.call_args.args[0] == "YAYD - Completed"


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
    assert "cleared" not in ask.call_args.args[2].lower()
    assert "list will" not in ask.call_args.args[2].lower()
    assert ask.call_args.args[-2] == (
        QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel
    )
    assert ask.call_args.args[-1] == QMessageBox.StandardButton.Cancel
    assert [item.id for item in window.queue.items] == ids
    assert worker.stopped is None
    assert not window.pending_close
    assert not window.queue.closing
    quit_app.assert_not_called()


def test_toolbar_has_only_primary_actions_with_rendered_icons(tray_window):
    window, _ = tray_window
    window.setStyleSheet(STYLE)
    buttons = window.centralWidget().findChildren(
        QPushButton,
        options=Qt.FindChildOption.FindDirectChildrenOnly,
    )
    assert {button.text() for button in buttons} == {
        "About && legal",
        "Add Link",
        "Open Folder",
        "Settings",
    }
    assert window.add_link_button.objectName() == "addLink"
    color = window.add_link_button.grab().toImage().pixelColor(8, 8)
    assert color.green() > max(color.red(), color.blue())
    for button in [window.add_link_button, window.open_folder_button, window.settings_button]:
        image = button.icon().pixmap(button.iconSize()).toImage()
        assert not image.isNull()
        assert any(
            image.pixelColor(x, y).alpha()
            for x in range(image.width())
            for y in range(image.height())
        )
    assert not window.open_folder_button.isEnabled()
    window.table.selectRow(2)
    assert window.open_folder_button.isEnabled()


@pytest.mark.parametrize(
    "row,enabled",
    [
        (0, {"Pause", "Cancel"}),
        (1, {"Pause", "Cancel", "Remove"}),
        (2, {"Remove"}),
    ],
)
def test_right_click_targets_clicked_row_and_disables_inapplicable_actions(
    tray_window,
    row,
    enabled,
):
    window, _ = tray_window
    window.table.selectRow((row + 1) % 3)
    target = window.queue.items[row].id
    point = window.table.visualRect(window.model.index(row, 0)).center()
    seen = []

    def inspect_menu(menu, position):
        actions = {action.text(): action for action in menu.actions() if not action.isSeparator()}
        assert set(actions) == {"Resume / Retry", "Pause", "Cancel", "Remove", "Item settings"}
        assert {name for name, action in actions.items() if action.isEnabled()} == enabled
        assert window.selected_ids() == {target}
        assert position == window.table.viewport().mapToGlobal(point)
        seen.append(menu)

    with context_menu_exec(inspect_menu):
        QApplication.sendEvent(
            window.table.viewport(),
            QContextMenuEvent(
                QContextMenuEvent.Reason.Mouse,
                point,
                window.table.viewport().mapToGlobal(point),
            ),
        )
    assert len(seen) == 1


def test_context_menu_keeps_multi_selection_and_action_targets_during_list_refresh(tray_window):
    window, _ = tray_window
    window.table.selectRow(1)
    window.table.selectionModel().select(
        window.model.index(2, 0),
        QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
    )
    ids = {window.queue.items[1].id, window.queue.items[2].id}
    point = window.table.visualRect(window.model.index(1, 0)).center()

    def choose_remove(menu, _):
        assert window.selected_ids() == ids
        extra = Download(
            "New",
            "https://youtu.be/new",
            window.queue.settings.destination,
            720,
            status="Paused",
        )
        window.queue.add([extra])
        assert not window.selected_ids()
        next(action for action in menu.actions() if action.text() == "Remove").trigger()

    with (
        context_menu_exec(choose_remove),
        patch.object(window, "remove") as remove,
        patch("yayd.app.QDesktopServices.openUrl") as browser,
    ):
        QTest.mouseClick(window.table.viewport(), Qt.MouseButton.RightButton, pos=point)
        if not remove.called:
            assert window.selected_ids() == ids
            QApplication.sendEvent(
                window.table.viewport(),
                QContextMenuEvent(
                    QContextMenuEvent.Reason.Mouse,
                    point,
                    window.table.viewport().mapToGlobal(point),
                ),
            )
    browser.assert_not_called()
    remove.assert_called_once_with(frozenset(ids))


def test_context_menu_uses_filtered_rows_not_queue_positions(tray_window):
    window, _ = tray_window
    target = window.queue.items[2].id
    window.search.setText("History")
    point = window.table.visualRect(window.model.index(0, 0)).center()

    def choose_remove(menu, _):
        next(action for action in menu.actions() if action.text() == "Remove").trigger()

    with context_menu_exec(choose_remove), patch.object(window, "remove") as remove:
        window.table.customContextMenuRequested.emit(point)
    remove.assert_called_once_with(frozenset({target}))


def test_right_click_empty_space_does_not_open_item_menu(tray_window):
    window, _ = tray_window
    point = window.table.viewport().rect().bottomRight()
    assert not window.table.indexAt(point).isValid()
    with context_menu_exec(lambda *_: None) as menu:
        window.table.customContextMenuRequested.emit(point)
    menu.assert_not_called()


@pytest.mark.parametrize("action", ["Resume / Retry", "Remove", "Item settings"])
def test_paused_context_actions_dispatch_to_the_selected_download(tray_window, action):
    window, _ = tray_window
    target = window.queue.items[1].id
    window.queue.pause({target})
    point = window.table.visualRect(window.model.index(1, 0)).center()

    def choose_action(menu, _):
        actions = {item.text(): item for item in menu.actions() if not item.isSeparator()}
        assert {name for name, item in actions.items() if item.isEnabled()} == {
            "Resume / Retry",
            "Remove",
            "Item settings",
        }
        actions[action].trigger()

    with (
        context_menu_exec(choose_action),
        patch.object(window.queue, "resume") as resume,
        patch.object(window, "remove") as remove,
        patch.object(window, "item_settings") as settings,
    ):
        window.table.customContextMenuRequested.emit(point)
    handler = {"Resume / Retry": resume, "Remove": remove, "Item settings": settings}[action]
    handler.assert_called_once_with(frozenset({target}))


@pytest.mark.parametrize("action,cancel", [("Pause", False), ("Cancel", True)])
def test_active_context_actions_dispatch_to_the_right_clicked_download(tray_window, action, cancel):
    window, _ = tray_window
    target = window.queue.items[0].id
    point = window.table.visualRect(window.model.index(0, 0)).center()

    def choose_action(menu, _):
        next(item for item in menu.actions() if item.text() == action).trigger()

    with context_menu_exec(choose_action), patch.object(window.queue, "pause") as pause:
        window.table.customContextMenuRequested.emit(point)
    if cancel:
        pause.assert_called_once_with(frozenset({target}), cancel=True)
    else:
        pause.assert_called_once_with(frozenset({target}))


def test_settings_toolbar_opens_global_settings_and_cooldown(tray_window):
    window, _ = tray_window
    dialog = SettingsDialog(window.queue.settings, window)
    with (
        patch("yayd.app.SettingsDialog", return_value=dialog) as settings,
        patch.object(dialog, "exec", return_value=QDialog.DialogCode.Rejected),
    ):
        window.settings_button.click()
    settings.assert_called_once_with(window.queue.settings, window)
    assert not dialog.pause_seconds.isHidden()
    assert dialog.pause_seconds.value() == 17
    assert not dialog.failover_cooldown_seconds.isHidden()
    assert dialog.failover_cooldown_seconds.value() == 300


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
        with patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok):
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


@pytest.mark.parametrize(
    "delete_files,answer",
    [
        (False, QMessageBox.StandardButton.Ok),
        (True, QMessageBox.StandardButton.Ok),
        (True, QMessageBox.StandardButton.Cancel),
    ],
)
def test_remove_confirmation_keeps_files_by_default_and_can_cancel(
    tray_window,
    delete_files,
    answer,
):
    window, _ = tray_window
    window.table.selectRow(2)
    selected = window.queue.items[2].id

    def confirm(dialog):
        assert not dialog.checkBox().isChecked()
        assert dialog.defaultButton() == dialog.button(QMessageBox.StandardButton.Cancel)
        assert "permanently delete" in dialog.checkBox().text()
        dialog.checkBox().setChecked(delete_files)
        return answer

    with patch.object(QMessageBox, "exec", confirm), patch.object(window.queue, "remove") as remove:
        window.remove()
    if answer == QMessageBox.StandardButton.Ok:
        remove.assert_called_once_with({selected}, delete_files=delete_files)
    else:
        remove.assert_not_called()


@pytest.fixture
def removal_queue(app, tmp_path):
    queue = Queue(Store(tmp_path), Settings(str(tmp_path)), [], worker_factory=FakeWorker)
    queue.timer.stop()
    yield queue
    queue.shutdown()
    queue.store.close()
    queue.deleteLater()


@pytest.mark.parametrize("delete_files", [False, True])
@pytest.mark.parametrize("status", ["Completed", "Paused"])
def test_remove_only_deletes_selected_media_and_partials_when_requested(
    removal_queue,
    tmp_path,
    delete_files,
    status,
):
    queue = removal_queue
    item = Download("Video", "https://youtu.be/video", str(tmp_path), 720, status=status)
    prefix = f"Video [video] [720p] [{item.id[:8]}]"
    paths = [
        tmp_path / "recorded.mkv",
        tmp_path / f"{prefix}.f137.mp4.part",
        tmp_path / f"{prefix}.f140.m4a.ytdl",
        tmp_path / f"{prefix}.webm.part-Frag1",
        tmp_path / f"{prefix}.temp.mkv",
    ]
    if status == "Completed":
        item.filename = str(paths[0])
    else:
        paths[0] = tmp_path / f"{prefix}.mkv"
    for path in paths:
        path.write_bytes(b"download content")
    unrelated = [
        tmp_path / "notes.txt",
        tmp_path / f"{prefix}.mkv.notes.txt",
        tmp_path / "Other [other] [720p] [00000000].mkv",
    ]
    for path in unrelated:
        path.write_bytes(b"keep")
    folder = tmp_path / f"{prefix}.mp4"
    folder.mkdir()
    nested = folder / f"{prefix}.mp4.part"
    nested.write_bytes(b"keep nested content")
    queue.add([item])
    queue.remove({item.id}, delete_files=delete_files)
    assert all(path.exists() == (not delete_files) for path in paths)
    assert all(path.read_bytes() == b"keep" for path in unrelated)
    assert nested.read_bytes() == b"keep nested content"
    assert queue.items == []
    assert queue.store.load()[1] == []


def test_remove_with_file_deletion_skips_active_downloads(removal_queue, tmp_path):
    queue = removal_queue
    completed = Download("Done", "https://youtu.be/done", str(tmp_path), 720, status="Completed")
    active = Download("Active", "https://youtu.be/active", str(tmp_path), 720)
    for item in [completed, active]:
        item.filename = str(tmp_path / f"{item.title}.mkv")
        Path(item.filename).write_bytes(b"media")
    queue.add([completed, active])
    queue.pump()
    queue.remove({completed.id, active.id}, delete_files=True)
    assert queue.items == [active]
    assert active.id in queue.workers
    assert Path(active.filename).read_bytes() == b"media"
    assert not Path(completed.filename).exists()


def test_failed_file_deletion_retains_entry_and_reports_error(
    removal_queue,
    tmp_path,
    monkeypatch,
):
    queue = removal_queue
    path = tmp_path / "video.mkv"
    path.write_bytes(b"media")
    item = Download(
        "Video",
        "https://youtu.be/video",
        str(tmp_path),
        720,
        status="Completed",
        filename=str(path),
    )
    queue.add([item])
    errors = []
    queue.removal_error.connect(errors.append)
    original_unlink = Path.unlink

    def fail_unlink(target, *args, **kwargs):
        if target == path:
            raise PermissionError("File is in use")
        return original_unlink(target, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_unlink)
    queue.remove({item.id}, delete_files=True)
    assert queue.items == [item]
    assert queue.store.load()[1] == [item]
    assert path.read_bytes() == b"media"
    assert len(errors) == 1
    assert "File is in use" in errors[0]
    assert not queue.storage_blocked


def test_database_failure_after_file_deletion_keeps_entry_and_reports_partial_result(
    removal_queue,
    tmp_path,
):
    queue = removal_queue
    path = tmp_path / "video.mkv"
    path.write_bytes(b"media")
    item = Download(
        "Video",
        "https://youtu.be/video",
        str(tmp_path),
        720,
        status="Completed",
        filename=str(path),
    )
    queue.add([item])
    errors = []
    queue.storage_error.connect(errors.append)
    with patch.object(queue.store, "remove", side_effect=OSError("Database unavailable")):
        queue.remove({item.id}, delete_files=True)
    assert not path.exists()
    assert queue.items == [item]
    assert queue.store.load()[1] == [item]
    assert "files may already have been deleted" in errors[0]


def test_batch_removal_keeps_failed_items_and_removes_successful_ones(
    removal_queue,
    tmp_path,
    monkeypatch,
):
    queue = removal_queue
    items = [
        Download(
            title,
            f"https://youtu.be/{title}",
            str(tmp_path),
            720,
            status="Completed",
            filename=str(tmp_path / f"{title}.mkv"),
        )
        for title in ["Done", "Locked"]
    ]
    for item in items:
        Path(item.filename).write_bytes(b"media")
    queue.add(items)
    errors = []
    queue.removal_error.connect(errors.append)
    original_unlink = Path.unlink

    def fail_locked(target, *args, **kwargs):
        if target == Path(items[1].filename):
            raise PermissionError("File is locked")
        return original_unlink(target, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_locked)
    queue.remove({item.id for item in items}, delete_files=True)
    assert queue.items == [items[1]]
    assert queue.store.load()[1] == [items[1]]
    assert not Path(items[0].filename).exists()
    assert Path(items[1].filename).read_bytes() == b"media"
    assert len(errors) == 1


def test_file_deletion_unlinks_symlink_without_deleting_its_target(removal_queue, tmp_path):
    queue = removal_queue
    destination = tmp_path / "downloads"
    destination.mkdir()
    outside = tmp_path / "outside.mkv"
    outside.write_bytes(b"keep")
    link = destination / "video.mkv"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("Creating symbolic links requires platform permissions.")
    item = Download(
        "Video",
        "https://youtu.be/video",
        str(destination),
        720,
        status="Completed",
        filename=str(link),
    )
    queue.add([item])
    queue.remove({item.id}, delete_files=True)
    assert not link.is_symlink()
    assert outside.read_bytes() == b"keep"
    assert queue.items == []
    assert queue.store.load()[1] == []


@pytest.mark.parametrize("outside", [False, True])
def test_file_deletion_never_removes_directories_or_files_outside_destination(
    removal_queue,
    tmp_path,
    outside,
):
    queue = removal_queue
    destination = tmp_path / "downloads"
    destination.mkdir()
    if outside:
        path = tmp_path / "outside.mkv"
        path.write_bytes(b"keep")
    else:
        path = destination / "directory.mkv"
        path.mkdir()
        (path / "content.txt").write_bytes(b"keep")
    item = Download(
        "Video",
        "https://youtu.be/video",
        str(destination),
        720,
        status="Completed",
        filename=str(path),
    )
    queue.add([item])
    errors = []
    queue.removal_error.connect(errors.append)
    queue.remove({item.id}, delete_files=True)
    assert path.exists()
    assert queue.items == [item]
    assert queue.store.load()[1] == [item]
    assert len(errors) == 1


@pytest.mark.parametrize("same_identifier", [False, True])
def test_file_deletion_preserves_files_owned_by_unselected_downloads(
    removal_queue,
    tmp_path,
    same_identifier,
):
    queue = removal_queue
    first = Download(
        "First",
        "https://youtu.be/first",
        str(tmp_path),
        720,
        id="abcdef12" + "a" * 24,
        status="Completed",
    )
    second = Download(
        "Second",
        "https://youtu.be/second",
        str(tmp_path),
        720,
        id=("ABCDEF12" if same_identifier else "87654321") + "b" * 24,
        status="Completed",
    )
    first.filename = str(tmp_path / "First [first] [720p] [abcdef12].mkv")
    second.filename = (
        str(tmp_path / "Second [second] [720p] [ABCDEF12].mkv")
        if same_identifier
        else first.filename
    )
    if not same_identifier:
        alias = tmp_path / "alias"
        alias.mkdir()
        name = Path(first.filename).name
        second.filename = str(alias / ".." / (name.swapcase() if os.name == "nt" else name))
    for item in [first, second]:
        Path(item.filename).write_bytes(b"keep")
    queue.add([first, second])
    errors = []
    queue.removal_error.connect(errors.append)
    queue.remove({first.id}, delete_files=True)
    assert queue.items == [first, second]
    assert all(Path(item.filename).read_bytes() == b"keep" for item in queue.items)
    assert len(errors) == 1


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


BOT_ERROR = "ERROR: [youtube] abc: Sign in to confirm you're not a bot. Use cookies."


@pytest.fixture
def retry_queue(app, tmp_path, monkeypatch):
    clock = {"now": 100.0}
    monkeypatch.setattr("yayd.queue.time.time", lambda: clock["now"])
    monkeypatch.setattr("yayd.queue.time.monotonic", lambda: clock["now"])
    items = [Download(f"Video {i}", f"https://youtu.be/{i}", str(tmp_path), 720) for i in range(3)]
    settings = Settings(str(tmp_path), concurrent=2, failover_cooldown_seconds=30)
    store = Store(tmp_path)
    store.save(settings, items)
    queue = Queue(store, settings, items, worker_factory=FakeWorker)
    queue.timer.stop()
    yield queue, items, clock
    queue.shutdown(cancel=True)
    store.close()


def test_bot_failure_waits_then_retries_before_fresh_downloads(retry_queue):
    queue, items, clock = retry_queue
    queue.pump()
    worker = queue.workers[items[0].id]
    healthy = queue.workers[items[1].id]
    worker.changed.emit(items[0].id, {"percent": 42, "speed": 1000, "eta": 10})
    worker.finish("Failed", BOT_ERROR)
    assert (items[0].status, items[0].percent, items[0].speed, items[0].eta) == (
        "Retry scheduled",
        42,
        0,
        None,
    )
    assert items[0].bot_check_at == 100
    assert items[0].retry_at == 130
    assert items[0].error == BOT_ERROR
    assert healthy.stopped is None
    clock["now"] = 129.99
    queue.pump()
    assert items[0].status == "Retry scheduled"
    assert items[2].status == "Queued"
    healthy.finish("Completed")
    clock["now"] = 130
    queue.pump()
    assert items[0].status == "Preparing"
    assert items[0].retry_at is items[0].bot_check_at is None
    assert list(queue.workers) == [items[0].id]
    queue.pump()
    assert items[2].status == "Queued"
    queue.workers[items[0].id].finish("Completed")
    queue.pump()
    assert items[2].status == "Preparing"


@pytest.mark.parametrize(
    "error",
    [
        "ERROR: HTTP Error 429: Too Many Requests",
        "Sign in to confirm your age.",
        "Network unavailable",
        "No usable JavaScript runtime could be found.",
    ],
)
def test_non_bot_failures_stay_failed_and_do_not_trigger_failover(retry_queue, error):
    queue, items, _ = retry_queue
    queue.settings.pause_seconds = 60
    queue.pump()
    queue.workers[items[0].id].finish("Failed", error)
    queue.pump()
    assert items[0].status == "Failed"
    assert items[0].error == error
    assert items[0].retry_at is items[0].bot_check_at is None
    assert items[2].status == "Preparing"
    assert queue.last_completed_at is None


def test_further_bot_failures_extend_all_pending_deadlines_atomically(retry_queue):
    queue, items, clock = retry_queue
    queue.pump()
    queue.workers[items[0].id].finish("Failed", BOT_ERROR)
    clock["now"] = 110
    queue.workers[items[1].id].finish("Failed", BOT_ERROR)
    assert [item.retry_at for item in items[:2]] == [140, 140]
    assert [item.bot_check_at for item in items[:2]] == [100, 110]
    assert queue.store.load()[1] == items
    clock["now"] = 139.99
    queue.pump()
    assert not queue.workers
    clock["now"] = 140
    queue.pump()
    assert list(queue.workers) == [items[0].id]
    assert items[1].status == "Retry scheduled"
    assert items[2].status == "Queued"
    queue.workers[items[0].id].finish("Failed", BOT_ERROR)
    assert [item.retry_at for item in items[:2]] == [170, 170]
    assert queue.store.load()[1] == items
    clock["now"] = 169.99
    queue.pump()
    assert not queue.workers


def test_recovery_probes_run_one_at_a_time_and_honor_success_cooldown(retry_queue):
    queue, items, clock = retry_queue
    queue.settings.pause_seconds = 10
    queue.pump()
    for worker in list(queue.workers.values()):
        worker.finish("Failed", BOT_ERROR)
    clock["now"] = 130
    queue.pump()
    queue.pump()
    assert list(queue.workers) == [items[0].id]
    queue.workers[items[0].id].finish("Completed")
    queue.pump()
    assert not queue.workers
    assert items[1].retry_at == 130
    clock["now"] = 139.99
    queue.pump()
    assert not queue.workers
    clock["now"] = 140
    queue.pump()
    assert list(queue.workers) == [items[1].id]
    assert items[2].status == "Queued"
    queue.workers[items[1].id].finish("Completed")
    queue.pump()
    assert items[2].status == "Queued"
    clock["now"] = 150
    queue.pump()
    assert items[2].status == "Preparing"


def test_successful_running_download_can_delay_a_due_bot_retry(retry_queue):
    queue, items, clock = retry_queue
    queue.settings.pause_seconds = 60
    queue.pump()
    queue.workers[items[0].id].finish("Failed", BOT_ERROR)
    clock["now"] = 110
    queue.workers[items[1].id].finish("Completed")
    clock["now"] = 130
    queue.pump()
    assert items[0].status == "Retry scheduled"
    clock["now"] = 169.99
    queue.pump()
    assert not queue.workers
    clock["now"] = 170
    queue.pump()
    assert list(queue.workers) == [items[0].id]


def test_retry_failing_differently_stops_automatic_retries(retry_queue):
    queue, items, clock = retry_queue
    queue.settings.concurrent = 1
    queue.pump()
    queue.workers[items[0].id].finish("Failed", BOT_ERROR)
    clock["now"] = 130
    queue.pump()
    queue.workers[items[0].id].finish("Failed", "Network unavailable")
    queue.pump()
    assert items[0].status == "Failed"
    assert items[0].retry_at is items[0].bot_check_at is None
    assert items[1].status == "Preparing"


@pytest.mark.parametrize("previous,new,deadline", [(30, 60, 170), (60, 30, 140)])
def test_settings_change_recalculates_from_latest_bot_failure(retry_queue, previous, new, deadline):
    queue, items, clock = retry_queue
    queue.settings.failover_cooldown_seconds = previous
    queue.pump()
    queue.workers[items[0].id].finish("Failed", BOT_ERROR)
    clock["now"] = 110
    queue.workers[items[1].id].finish("Failed", BOT_ERROR)
    clock["now"] = 120
    candidate = Settings(queue.settings.destination, failover_cooldown_seconds=new)
    assert queue.save(candidate)
    queue.settings = candidate
    assert [item.retry_at for item in items[:2]] == [deadline, deadline]
    assert queue.store.load() == (candidate, items)
    clock["now"] = deadline - 0.01
    queue.pump()
    assert not queue.workers
    clock["now"] = deadline
    queue.pump()
    assert list(queue.workers) == [items[0].id]


def test_settings_save_failure_preserves_existing_retry_deadlines(retry_queue):
    queue, items, clock = retry_queue
    queue.pump()
    for worker in list(queue.workers.values()):
        worker.finish("Failed", BOT_ERROR)
    original = queue.settings
    with patch.object(queue.store, "save", side_effect=OSError("Database locked")):
        assert not queue.save(Settings(original.destination, failover_cooldown_seconds=60))
    assert queue.settings is original
    assert [item.retry_at for item in items[:2]] == [130, 130]
    assert queue.store.load() == (original, items)
    clock["now"] = 200
    queue.pump()
    assert not queue.workers
    assert queue.save()
    queue.pump()
    assert list(queue.workers) == [items[0].id]


def test_failover_persistence_failure_blocks_new_starts_until_saved(retry_queue):
    queue, items, clock = retry_queue
    queue.pump()
    with patch.object(queue.store, "save", side_effect=OSError("Database locked")):
        queue.workers[items[0].id].finish("Failed", BOT_ERROR)
    assert queue.storage_blocked
    assert items[0].status == "Retry scheduled"
    clock["now"] = 200
    queue.pump()
    assert items[2].status == "Queued"
    assert queue.save()
    queue.pump()
    assert items[0].status == "Preparing"
    assert items[2].status == "Queued"


def test_retry_start_persistence_failure_restores_scheduled_state(retry_queue):
    queue, items, clock = retry_queue
    queue.pump()
    queue.workers[items[0].id].finish("Failed", BOT_ERROR)
    clock["now"] = 130
    with patch.object(queue.store, "save_item", side_effect=OSError("Database locked")):
        queue.pump()
    assert (items[0].status, items[0].retry_at, items[0].bot_check_at, items[0].error) == (
        "Retry scheduled",
        130,
        100,
        BOT_ERROR,
    )
    assert queue.retry_probe_id is None
    assert items[0].id not in queue.workers
    assert queue.save()
    queue.pump()
    assert items[0].status == "Preparing"


@pytest.mark.parametrize("action", ["progress", "add", "remove"])
def test_other_writes_commit_unsaved_retries_before_unblocking(retry_queue, action):
    queue, items, clock = retry_queue
    first, healthy, upcoming = items
    queue.pump()
    with patch.object(queue.store, "save", side_effect=OSError("Database locked")):
        queue.workers[first.id].finish("Failed", BOT_ERROR)
    assert queue.storage_blocked
    if action == "progress":
        queue.workers[healthy.id].changed.emit(healthy.id, {"percent": 42})
    elif action == "add":
        queue.add(
            [Download("Extra", "https://youtu.be/extra", healthy.destination, 720, status="Paused")]
        )
    else:
        queue.remove({upcoming.id})
    assert not queue.storage_blocked
    with sqlite3.connect(queue.store.path) as connection:
        assert connection.execute(
            "SELECT status, retry_at, bot_check_at FROM downloads WHERE id = ?",
            (first.id,),
        ).fetchone() == ("Retry scheduled", 130, 100)
    clock["now"] = 130
    queue.pump()
    assert first.status == "Preparing"


@pytest.mark.parametrize("operation", ["pause", "cancel", "resume", "remove", "shutdown"])
def test_manual_actions_stop_scheduled_retries(retry_queue, operation):
    queue, items, clock = retry_queue
    first, _, upcoming = items
    queue.pump()
    queue.workers[first.id].finish("Failed", BOT_ERROR)
    if operation == "pause":
        queue.pause({first.id})
    elif operation == "cancel":
        queue.pause({first.id}, cancel=True)
    elif operation == "resume":
        queue.resume({first.id})
    elif operation == "remove":
        queue.remove({first.id})
    else:
        assert queue.cancel_and_save()
    if operation != "remove":
        assert first.retry_at is first.bot_check_at is None
        assert (
            first.status
            == {
                "pause": "Paused",
                "cancel": "Cancelled",
                "resume": "Queued",
                "shutdown": "Cancelled",
            }[operation]
        )
    else:
        assert first not in queue.items
        with sqlite3.connect(queue.store.path) as connection:
            assert not connection.execute(
                "SELECT id FROM downloads WHERE id = ?",
                (first.id,),
            ).fetchall()
    queue.pump()
    if operation == "resume":
        assert first.status == "Preparing"
    elif operation == "shutdown":
        assert upcoming.status == "Cancelled"
    else:
        assert upcoming.status == "Preparing"
    clock["now"] = 200
    queue.pump()
    if operation != "remove":
        assert first.status != "Retry scheduled"


@pytest.mark.parametrize("cancel", [False, True])
def test_pause_request_wins_over_late_bot_failure(retry_queue, cancel):
    queue, items, _ = retry_queue
    queue.pump()
    worker = queue.workers[items[0].id]
    queue.pause({items[0].id}, cancel=cancel)
    worker.changed.emit(items[0].id, {"status": "Downloading", "percent": 42})
    worker.finish("Failed", BOT_ERROR)
    assert items[0].status == ("Cancelled" if cancel else "Paused")
    assert items[0].retry_at is items[0].bot_check_at is None


def test_shutdown_prevents_late_bot_failures_from_rescheduling(retry_queue):
    queue, items, _ = retry_queue
    queue.pump()
    workers = list(queue.workers.values())
    assert queue.cancel_and_save()
    for worker in workers:
        worker.finish("Failed", BOT_ERROR)
    assert not queue.workers
    assert all(item.status == "Cancelled" for item in items)
    assert all(item.retry_at is item.bot_check_at is None for item in items)
    assert queue.store.load() == (queue.settings, items)


def test_retry_survives_restart_without_resetting_its_deadline(retry_queue):
    queue, items, clock = retry_queue
    queue.settings.concurrent = 1
    queue.pump()
    queue.workers[items[0].id].finish("Failed", BOT_ERROR)
    queue.store.close()
    store = Store(queue.store.path.parent)
    settings, restored = store.load()
    restarted = Queue(store, settings, restored, worker_factory=FakeWorker)
    restarted.timer.stop()
    clock["now"] = 129.99
    restarted.pump()
    assert not restarted.workers
    assert restored[0].retry_at == 130
    clock["now"] = 130
    restarted.pump()
    assert list(restarted.workers) == [restored[0].id]
    restarted.shutdown(cancel=True)
    store.close()


def test_synchronous_bot_failure_and_reentrant_pump_hold_the_queue(retry_queue):
    queue, items, clock = retry_queue
    starts = []

    class ImmediateBotWorker(FakeWorker):
        def start(self):
            super().start()
            starts.append(self.item.id)
            if self.item.id == items[0].id:
                self.finish("Failed", BOT_ERROR)

    queue.worker_factory = ImmediateBotWorker
    queue.updated.connect(queue.pump)
    queue.pump()
    assert starts == [items[0].id]
    assert items[0].retry_at == 130
    assert all(item.status == "Queued" for item in items[1:])
    clock["now"] = 130
    queue.pump()
    assert starts == [items[0].id, items[0].id]
    assert items[0].retry_at == 160
    assert all(item.status == "Queued" for item in items[1:])


def test_retry_countdown_updates_once_per_second_even_during_a_probe(retry_queue):
    queue, items, clock = retry_queue
    queue.pump()
    for worker in list(queue.workers.values()):
        worker.finish("Failed", BOT_ERROR)
    clock["now"] = 130
    queue.pump()
    candidate = Settings(queue.settings.destination, failover_cooldown_seconds=60)
    assert queue.save(candidate)
    queue.settings = candidate
    updates = Mock()
    queue.updated.connect(updates)
    queue.updated.connect(queue.pump)
    clock["now"] = 131
    queue.pump()
    queue.pump()
    updates.assert_called_once()
    assert items[1].retry_at == 160
    assert list(queue.workers) == [items[0].id]


def test_retry_status_countdown_details_and_filter_are_visible(tray_window, monkeypatch):
    window, _ = tray_window
    clock = {"now": 100.0}
    monkeypatch.setattr("yayd.queue.time.time", lambda: clock["now"])
    first = window.queue.items[0]
    window.queue.workers[first.id].finish("Failed", BOT_ERROR)
    window.table.selectRow(0)
    assert window.model.index(0, 1).data() == "Retry scheduled"
    assert window.model.index(0, 4).data() == "Retry in 0:05:00"
    assert "Automatic retry scheduled for:" in window.detail.text()
    assert "1 retries scheduled" in window.statusBar().currentMessage()
    clock["now"] = 101
    window.queue.pump()
    assert window.model.index(0, 4).data() == "Retry in 0:04:59"
    window.filter.setCurrentText("Retry scheduled")
    assert window.model.rowCount() == 1
    assert window.model.index(0, 0).data() == first.title


@pytest.mark.parametrize("action", ["Resume / Retry", "Pause", "Cancel", "Remove"])
def test_scheduled_retry_context_menu_actions_are_enabled(tray_window, action):
    window, _ = tray_window
    first = window.queue.items[0]
    window.queue.workers[first.id].finish("Failed", BOT_ERROR)
    point = window.table.visualRect(window.model.index(0, 0)).center()

    def inspect_menu(menu, _):
        actions = {item.text(): item for item in menu.actions() if not item.isSeparator()}
        assert actions[action].isEnabled()
        assert not actions["Item settings"].isEnabled()

    with context_menu_exec(inspect_menu):
        window.table.customContextMenuRequested.emit(point)
