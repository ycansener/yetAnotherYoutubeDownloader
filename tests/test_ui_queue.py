from unittest.mock import patch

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
    dialog.save()
    assert dialog.value.height == 2160
    assert item.height == 1080
    assert settings.height == 1080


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
    window.search.setText("absent")
    assert window.model.rowCount() == 0
    window.search.setText("")
    window.filter.setCurrentText("Completed")
    assert window.model.rowCount() == 0
    window.filter.setCurrentText("All")
    assert window.model.rowCount() == 1
    window.close()
