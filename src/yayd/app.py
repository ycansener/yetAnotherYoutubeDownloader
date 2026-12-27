import argparse
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import (
    QAbstractTableModel,
    QPointF,
    QRectF,
    QSize,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import QAction, QColor, QDesktopServices, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QSystemTrayIcon,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from yayd.backend import InspectWorker, base_options, ffmpeg_path
from yayd.domain import ACTIVE, QUALITIES, Download, Settings, writable_destination, youtube_url
from yayd.legal import DOCUMENTS, RESOURCES, LegalDialog, document_path, ensure_acknowledgment
from yayd.queue import Queue
from yayd.storage import Store

STYLE = """
QMainWindow, QDialog { background: #141b27; color: #e4eaf3; }
QWidget { font-family: "Segoe UI"; font-size: 12px; }
QLabel, QCheckBox { color: #d4dcea; }
QLabel#heading { font-size: 26px; font-weight: 700; color: #ffffff; }
QLabel#subtitle { color: #91a1b8; font-size: 13px; }
QPushButton { background: #27354a; color: #e4eaf3; border: 1px solid #3a4b63;
  border-radius: 5px; padding: 8px 14px; }
QPushButton:hover { background: #354963; }
QPushButton:disabled { color: #718096; background: #1b2535; }
QPushButton#primary { background: #277acb; border-color: #3999ef; font-weight: 600; }
QPushButton#addLink { background: #1d713f; color: #ffffff;
  border-color: #2da960; font-weight: 600; }
QPushButton#addLink:hover { background: #20864b; }
QPushButton#addLink:disabled { background: #1b2535; border-color: #3a4b63; color: #718096; }
QMenu { background: #192334; color: #e4eaf3; border: 1px solid #34455e; padding: 4px; }
QMenu::item { padding: 8px 22px; }
QMenu::item:selected { background: #244e77; }
QMenu::item:disabled { color: #718096; }
QMenu::separator { height: 1px; background: #34455e; margin: 4px 8px; }
QLineEdit, QComboBox, QSpinBox { background: #1c2738; color: #e4eaf3;
  border: 1px solid #3a4b63; border-radius: 4px; padding: 7px; }
QComboBox QAbstractItemView { background: #1c2738; color: #e4eaf3; }
QTableView { background: #192334; alternate-background-color: #1c283a;
  color: #dce5f2; gridline-color: #2c3b50; border: 1px solid #2c3b50;
  selection-background-color: #244e77; selection-color: #ffffff; }
QHeaderView::section { background: #223047; color: #9fb2cc;
  padding: 9px; border: 0; border-right: 1px solid #34455e; font-weight: 600; }
QTableCornerButton::section { background: #223047; border: 0; }
QProgressBar { background: #243249; border: 0; border-radius: 3px;
  color: #ffffff; text-align: center; min-height: 18px; }
QProgressBar::chunk { background: #328cdc; border-radius: 3px; }
QStatusBar { color: #aab9cd; background: #192334; }
QTextBrowser { background: #192334; color: #dce5f2; border: 1px solid #34455e;
  border-radius: 4px; padding: 10px; }
"""


def toolbar_icon(kind):
    pixmap = QPixmap(48, 48)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor("#ffffff" if kind == "link" else "#e4eaf3")
    if kind == "link":
        painter.setPen(
            QPen(
                color, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
            )
        )
        painter.translate(12, 12)
        painter.rotate(-45)
        painter.drawRoundedRect(QRectF(-10, -4, 12, 8), 4, 4)
        painter.drawRoundedRect(QRectF(-2, -4, 12, 8), 4, 4)
        painter.drawLine(QPointF(-3, 0), QPointF(3, 0))
    else:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for angle in range(0, 360, 45):
            painter.save()
            painter.translate(12, 12)
            painter.rotate(angle)
            painter.drawRoundedRect(QRectF(-2, -11, 4, 6), 1, 1)
            painter.restore()
        painter.drawEllipse(QRectF(5, 5, 14, 14))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.drawEllipse(QRectF(9, 9, 6, 6))
    painter.end()
    return QIcon(pixmap)


def quality_combo(height=1080):
    combo = QComboBox()
    for label, value in QUALITIES:
        combo.addItem(label, value)
    combo.setCurrentIndex(max(0, combo.findData(height)))
    return combo


def bytes_text(value):
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value:.1f} {unit}"
        value /= 1024


def eta_text(value):
    if value is None:
        return "-"
    seconds = max(0, int(value))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:d}:{minutes:02d}:{seconds:02d}"


class DestinationField(QWidget):
    def __init__(self, destination, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.input = QLineEdit(destination)
        self.input.setAccessibleName("Download folder")
        self.input.setPlaceholderText(r"C:\Downloads or \\server\share\Videos")
        browse = QPushButton("Browse...")
        browse.setAccessibleName("Choose download folder")
        browse.clicked.connect(self.browse)
        layout.addWidget(self.input)
        layout.addWidget(browse)

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, "Download destination", self.input.text())
        if path:
            self.input.setText(path)

    def value(self):
        return writable_destination(self.input.text())


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Global settings")
        self.resize(620, 370)
        form = QFormLayout(self)
        self.destination = DestinationField(settings.destination)
        self.quality = quality_combo(settings.height)
        self.concurrent = QSpinBox()
        self.concurrent.setRange(1, 8)
        self.concurrent.setValue(settings.concurrent)
        self.pause_seconds = QSpinBox()
        self.pause_seconds.setRange(0, 3600)
        self.pause_seconds.setSuffix(" seconds")
        self.pause_seconds.setSpecialValueText("Disabled (0 seconds)")
        self.pause_seconds.setValue(settings.pause_seconds)
        self.pause_seconds.setToolTip(
            "Wait before starting new queued downloads after each completed download. "
            "Already-running downloads continue. 0 disables the pause."
        )
        self.failover_cooldown_seconds = QSpinBox()
        self.failover_cooldown_seconds.setRange(30, 86400)
        self.failover_cooldown_seconds.setSuffix(" seconds")
        self.failover_cooldown_seconds.setValue(settings.failover_cooldown_seconds)
        self.failover_cooldown_seconds.setToolTip(
            "Wait before automatically retrying a YouTube 'not a bot' failure. "
            "New queue starts wait too; running downloads continue. Other failures are not retried."
        )
        form.addRow("Default download folder", self.destination)
        form.addRow("Maximum quality", self.quality)
        form.addRow("Concurrent downloads", self.concurrent)
        form.addRow("Pause after download", self.pause_seconds)
        form.addRow("Failover Cooldown", self.failover_cooldown_seconds)
        self.note = QLabel(
            "Use Browse to choose your own default download folder, then Save.\n"
            "Quality and destination defaults apply to new items only. "
            "Concurrency and both cooldowns apply to the whole queue.\n"
            "Best video + audio are merged into MKV. Lower quality is used if needed."
        )
        self.note.setWordWrap(True)
        form.addRow(self.note)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.value = None

    def save(self):
        try:
            self.value = Settings(
                self.destination.value(),
                self.quality.currentData(),
                self.concurrent.value(),
                self.pause_seconds.value(),
                self.failover_cooldown_seconds.value(),
            )
            self.accept()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Invalid settings", str(exc))


class AddDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add video or playlist")
        self.resize(1000, 650)
        self.items = []
        self.entries = []
        self.worker = None
        self.defaults = settings
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://www.youtube.com/watch?v=... or /playlist?list=...")
        self.destination = DestinationField(settings.destination)
        self.quality = quality_combo(settings.height)
        form.addRow("YouTube URL", self.url)
        form.addRow("Download destination", self.destination)
        form.addRow("Default maximum quality", self.quality)
        layout.addLayout(form)
        row = QHBoxLayout()
        self.fetch = QPushButton("Fetch videos")
        self.fetch.setObjectName("primary")
        self.fetch.clicked.connect(self.inspect)
        self.message = QLabel("Fetch first, then select the videos you want to download.")
        self.message.setWordWrap(True)
        row.addWidget(self.fetch)
        row.addWidget(self.message, 1)
        layout.addLayout(row)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.hide()
        layout.addWidget(self.busy)
        selection = QHBoxLayout()
        select_all = QPushButton("Select all")
        select_none = QPushButton("Select none")
        apply = QPushButton("Apply quality to selected")
        select_all.clicked.connect(lambda: self.select(True))
        select_none.clicked.connect(lambda: self.select(False))
        apply.clicked.connect(self.apply_quality)
        selection.addWidget(select_all)
        selection.addWidget(select_none)
        selection.addWidget(apply)
        selection.addStretch()
        layout.addLayout(selection)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Download", "Video title", "Available", "Max. quality"]
        )
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 90)
        self.table.setColumnWidth(2, 200)
        self.table.setColumnWidth(3, 180)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)
        note = QLabel(
            "Playlist qualities are resolved when each download starts; unavailable entries are "
            "disabled when identified. Selection only downloads checked videos.\n"
            "Only download content you own or have permission to download."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Add to queue")
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.buttons.accepted.connect(self.add)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def inspect(self):
        try:
            url = youtube_url(self.url.text())
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid URL", str(exc))
            return
        self.entries = []
        self.table.setRowCount(0)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.fetch.setEnabled(False)
        self.url.setEnabled(False)
        self.busy.show()
        self.message.setText("Reading YouTube metadata. Large playlists may take a little while...")
        self.worker = InspectWorker(url, self)
        self.worker.result.connect(self.populate)
        self.worker.failed.connect(self.failed)
        self.worker.finished.connect(self.inspected)
        self.worker.start()

    def inspected(self):
        self.fetch.setEnabled(True)
        self.url.setEnabled(True)
        self.busy.hide()
        self.worker.deleteLater()
        self.worker = None
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self.entries))

    def failed(self, message):
        self.message.setText("Could not fetch this URL. Check the link and try again.")
        QMessageBox.warning(self, "YouTube error", message)

    def populate(self, result):
        self.entries = result["entries"]
        self.table.setRowCount(len(self.entries))
        for row, entry in enumerate(self.entries):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            check.setCheckState(
                Qt.CheckState.Unchecked if entry["unavailable"] else Qt.CheckState.Checked
            )
            if entry["unavailable"]:
                check.setFlags(Qt.ItemFlag.NoItemFlags)
            self.table.setItem(row, 0, check)
            title = QTableWidgetItem(entry["title"])
            title.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            title.setToolTip(entry["url"])
            self.table.setItem(row, 1, title)
            available = (
                ", ".join(f"{height}p" for height in entry["available"])
                if entry["available"]
                else "Resolved at download"
            )
            if entry["unavailable"]:
                available = "Unavailable"
            cell = QTableWidgetItem(available)
            cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, 2, cell)
            combo = quality_combo(self.quality.currentData())
            combo.setEnabled(not entry["unavailable"])
            self.table.setCellWidget(row, 3, combo)
        self.message.setText(f"{result['title']} - {len(self.entries)} videos found")
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)

    def select(self, selected):
        for row, entry in enumerate(self.entries):
            if not entry["unavailable"]:
                self.table.item(row, 0).setCheckState(
                    Qt.CheckState.Checked if selected else Qt.CheckState.Unchecked
                )

    def apply_quality(self):
        for row in range(len(self.entries)):
            if self.table.item(row, 0).checkState() == Qt.CheckState.Checked:
                combo = self.table.cellWidget(row, 3)
                combo.setCurrentIndex(combo.findData(self.quality.currentData()))

    def add(self):
        if self.worker and self.worker.isRunning():
            return
        try:
            destination = self.destination.value()
            self.items = [
                Download(
                    entry["title"],
                    entry["url"],
                    destination,
                    self.table.cellWidget(row, 3).currentData(),
                )
                for row, entry in enumerate(self.entries)
                if self.table.item(row, 0).checkState() == Qt.CheckState.Checked
                and not entry["unavailable"]
            ]
            if not self.items:
                raise ValueError("Select at least one video.")
            self.accept()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot add downloads", str(exc))

    def reject(self):
        if self.worker and self.worker.isRunning():
            self.message.setText("Please wait for the metadata request to finish before closing.")
            return
        super().reject()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            event.ignore()
            self.reject()
        else:
            super().closeEvent(event)


class DownloadModel(QAbstractTableModel):
    HEADERS = [
        "Video title",
        "Status",
        "Progress",
        "Speed",
        "ETA",
        "Max. quality",
        "Actual quality",
        "Created at",
        "Download destination",
    ]

    def __init__(self, queue):
        super().__init__()
        self.queue = queue
        self.visible = list(queue.items)
        self.filter = "All"
        self.search = ""

    def refresh(self):
        visible = [
            item
            for item in self.queue.items
            if (self.filter == "All" or item.status == self.filter)
            and self.search.lower() in item.title.lower()
        ]
        if [item.id for item in visible] != [item.id for item in self.visible]:
            self.beginResetModel()
            self.visible = visible
            self.endResetModel()
        elif visible:
            self.dataChanged.emit(
                self.index(0, 0), self.index(len(visible) - 1, len(self.HEADERS) - 1)
            )

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.visible)

    def columnCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        item = self.visible[index.row()]
        if role == Qt.ItemDataRole.ToolTipRole:
            return item.error or (
                f"Click title to open {item.url}\n{item.filename or item.destination}"
            )
        if role == Qt.ItemDataRole.ForegroundRole and index.column() == 1:
            return QColor(
                {
                    "Completed": "#5cdba7",
                    "Failed": "#ff8383",
                    "Downloading": "#62b5ff",
                    "Paused": "#e8bd6f",
                    "Retry scheduled": "#e8bd6f",
                }.get(item.status, "#aab9cd")
            )
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        eta = eta_text(item.eta)
        if item.status == "Retry scheduled" and item.retry_at is not None:
            waiting = [entry for entry in self.queue.items if entry.status == "Retry scheduled"]
            delay = max(
                max(entry.retry_at for entry in waiting) - time.time(),
                self.queue.success_wait_seconds(),
            )
            eta = f"Retry in {eta_text(math.ceil(delay))}" if delay > 0 else "Waiting"
        return [
            item.title,
            item.status,
            item.percent,
            f"{bytes_text(item.speed)}/s" if item.speed else "-",
            eta,
            dict((value, label) for label, value in QUALITIES)[item.height],
            item.actual_quality or "-",
            datetime.fromisoformat(item.created).astimezone().strftime("%Y-%m-%d %H:%M"),
            item.destination,
        ][index.column()]


class ProgressDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        rect = option.rect.adjusted(6, 8, -6, -8)
        percent = min(100, max(0, index.data() or 0))
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#263a52"))
        painter.drawRoundedRect(rect, 3, 3)
        filled = rect.adjusted(0, 0, -int(rect.width() * (1 - percent / 100)), 0)
        painter.setBrush(QColor("#328cdc"))
        painter.drawRoundedRect(filled, 3, 3)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{percent:.1f}%")
        painter.restore()


class MainWindow(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.setWindowTitle("Yet Another YouTube Downloader")
        self.setWindowIcon(QIcon(str(RESOURCES / "assets" / "icon.png")))
        self.resize(1440, 800)
        settings, items = store.load()
        self.download_statuses = {item.id: item.status for item in items}
        self.queue = Queue(store, settings, items, self)
        self.queue.storage_error.connect(self.storage_error)
        self.queue.removal_error.connect(
            lambda message: QMessageBox.warning(self, "Could not remove downloaded files", message)
        )
        self.pending_close = False
        self.shutdown_action = QAction("Shutdown", self)
        self.shutdown_action.setMenuRole(QAction.MenuRole.QuitRole)
        self.shutdown_action.triggered.connect(self.request_shutdown)
        self.menuBar().addMenu("Application").addAction(self.shutdown_action)
        self.tray_menu = QMenu(self)
        self.tray_menu.addAction("Restore", self.restore_window)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction(self.shutdown_action)
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("Yet Another YouTube Downloader")
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self.tray_activated)
        self.tray.messageClicked.connect(self.restore_window)
        self.tray.show()
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(22, 20, 22, 14)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setAccessibleName("YAYD - Yet Another YouTube Downloader")
        logo.setPixmap(
            QPixmap(str(RESOURCES / "assets" / "logo-dark.png")).scaledToWidth(
                500, Qt.TransformationMode.SmoothTransformation
            )
        )
        header.addWidget(logo)
        header.addStretch()
        about = QPushButton("About && legal")
        about.clicked.connect(self.about_legal)
        header.addWidget(about)
        layout.addLayout(header)
        toolbar = QHBoxLayout()
        self.add_link_button = QPushButton("Add Link")
        self.add_link_button.setObjectName("addLink")
        self.add_link_button.setIcon(toolbar_icon("link"))
        self.add_link_button.setToolTip("Add a YouTube video or playlist.")
        self.open_folder_button = QPushButton("Open Folder")
        self.open_folder_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_DirOpenIcon)
        )
        self.open_folder_button.setToolTip("Open the selected download's destination.")
        self.settings_button = QPushButton("Settings")
        self.settings_button.setIcon(toolbar_icon("settings"))
        self.settings_button.setToolTip(
            "Global defaults, concurrent downloads, success cooldown and Failover Cooldown."
        )
        for button, callback in [
            (self.add_link_button, self.add_link),
            (self.open_folder_button, self.open_folder),
            (self.settings_button, self.settings),
        ]:
            button.setIconSize(QSize(20, 20))
            button.clicked.connect(callback)
            toolbar.addWidget(button)
        toolbar.addStretch()
        layout.addLayout(toolbar)
        filters = QHBoxLayout()
        self.filter = QComboBox()
        self.filter.addItems(
            [
                "All",
                "Queued",
                "Preparing",
                "Downloading",
                "Merging",
                "Paused",
                "Completed",
                "Failed",
                "Retry scheduled",
                "Cancelled",
            ]
        )
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter by video title...")
        filters.addWidget(self.filter)
        filters.addWidget(self.search, 1)
        layout.addLayout(filters)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableView()
        self.model = DownloadModel(self.queue)
        self.table.setModel(self.model)
        self.table.setItemDelegateForColumn(2, ProgressDelegate(self.table))
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.ExtendedSelection)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.item_context_menu)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.verticalHeader().hide()
        for column, width in enumerate([340, 110, 140, 110, 140, 145, 100, 160, 300]):
            self.table.setColumnWidth(column, width)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.clicked.connect(self.clicked)
        self.table.selectionModel().selectionChanged.connect(self.details)
        splitter.addWidget(self.table)
        self.detail = QLabel(
            "No downloads yet. Add a YouTube video or playlist to get started.\n"
            "Click a video title to open it in your browser. Right-click rows to manage downloads."
        )
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        splitter.addWidget(self.detail)
        splitter.setSizes([560, 100])
        layout.addWidget(splitter, 1)
        footer = QLabel(
            "Public, MIT-licensed open-source software. Use at your own risk. "
            "You are responsible for content rights, royalties and lawful use. "
            "Liability limitations apply only as permitted by law. See About & legal."
        )
        footer.setWordWrap(True)
        layout.addWidget(footer)
        self.queue.updated.connect(self.refresh)
        self.filter.currentTextChanged.connect(self.filter_changed)
        self.search.textChanged.connect(self.filter_changed)
        self.refresh()

    def storage_error(self, message):
        QMessageBox.critical(self, "Could not save the queue", message)

    def about_legal(self):
        LegalDialog(self).exec()

    def selected_ids(self):
        return {
            self.model.visible[index.row()].id
            for index in self.table.selectionModel().selectedRows()
        }

    def refresh(self):
        self.model.refresh()
        counts = {}
        for item in self.queue.items:
            counts[item.status] = counts.get(item.status, 0) + 1
        speed = sum(item.speed for item in self.queue.items)
        self.statusBar().showMessage(
            f"{len(self.queue.items)} items  |  {counts.get('Downloading', 0)} downloading  |  "
            f"{counts.get('Completed', 0)} completed  |  {counts.get('Failed', 0)} failed  |  "
            f"{counts.get('Retry scheduled', 0)} retries scheduled  |  "
            f"{bytes_text(speed)}/s"
        )
        self.details()
        self.notify_download_status_changes()

    def notify_download_status_changes(self):
        changes = [
            (item.status, item.title, item.retry_at)
            for item in self.queue.items
            if self.download_statuses.get(item.id) != item.status
        ]
        self.download_statuses = {item.id: item.status for item in self.queue.items}
        if (
            not changes
            or self.queue.closing
            or not QSystemTrayIcon.isSystemTrayAvailable()
            or not QSystemTrayIcon.supportsMessages()
        ):
            return
        for status, title, retry_at in changes:
            message = " ".join(title.split())[:180] or "Untitled video"
            icon = QSystemTrayIcon.MessageIcon.Information
            if status == "Failed":
                icon = QSystemTrayIcon.MessageIcon.Critical
                message += "\nSee download details for the error."
            elif status == "Retry scheduled":
                icon = QSystemTrayIcon.MessageIcon.Warning
                if retry_at is not None:
                    retry_time = (
                        datetime.fromtimestamp(retry_at, timezone.utc)
                        .astimezone()
                        .strftime("%Y-%m-%d %H:%M:%S %Z")
                    )
                    message += f"\nAutomatic retry scheduled for {retry_time}."
            self.tray.showMessage(f"YAYD - {status}", message, icon, 6000)

    def filter_changed(self, *_):
        self.model.filter = self.filter.currentText()
        self.model.search = self.search.text()
        self.refresh()

    def details(self, *_):
        ids = self.selected_ids()
        self.open_folder_button.setEnabled(bool(ids))
        if not ids:
            self.detail.setText(
                "Add a video or playlist, then manage downloads from the queue.\n"
                "Right-click a row for download actions. Click its title to open the YouTube page."
            )
            return
        item = next(item for item in self.queue.items if item.id in ids)
        self.detail.setText(
            f"{item.title}\n{item.url}\nDestination: {item.destination}\n"
            f"File: {item.filename or '-'}"
            + (f"\nError: {item.error}" if item.error else "")
            + (
                "\nAutomatic retry scheduled for: "
                + datetime.fromtimestamp(item.retry_at, timezone.utc)
                .astimezone()
                .strftime("%Y-%m-%d %H:%M:%S %Z")
                if item.retry_at is not None
                else ""
            )
        )

    def clicked(self, index):
        if index.column() == 0:
            QDesktopServices.openUrl(QUrl(self.model.visible[index.row()].url))

    def add_link(self):
        dialog = AddDialog(self.queue.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.queue.add(dialog.items)

    def settings(self):
        dialog = SettingsDialog(self.queue.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if self.queue.save(dialog.value):
                self.queue.settings = dialog.value
                self.refresh()

    def item_context_menu(self, position):
        index = self.table.indexAt(position)
        if not index.isValid():
            return
        if not self.table.selectionModel().isRowSelected(index.row(), index.parent()):
            self.table.selectRow(index.row())
        ids = frozenset(self.selected_ids())
        items = [item for item in self.queue.items if item.id in ids]
        if not items:
            return
        resumable = any(
            item.id not in self.queue.workers
            and item.status in {"Paused", "Failed", "Cancelled", "Retry scheduled"}
            for item in items
        )
        pausable = any(
            item.status in {"Queued", "Retry scheduled"}
            or (item.status in ACTIVE and item.id in self.queue.workers)
            for item in items
        )
        removable = any(item.id not in self.queue.workers for item in items)
        editable = all(
            item.id not in self.queue.workers and item.status in {"Paused", "Failed", "Cancelled"}
            for item in items
        )
        menu = QMenu(self)
        for label, callback, enabled in [
            ("Resume / Retry", lambda: self.queue.resume(ids), resumable),
            ("Pause", lambda: self.queue.pause(ids), pausable),
            ("Cancel", lambda: self.queue.pause(ids, cancel=True), pausable),
            (None, None, False),
            ("Remove", lambda: self.remove(ids), removable),
            (None, None, False),
            ("Item settings", lambda: self.item_settings(ids), editable),
        ]:
            if label is None:
                menu.addSeparator()
            else:
                action = menu.addAction(label)
                action.setEnabled(enabled)
                action.triggered.connect(callback)
        menu.exec(self.table.viewport().mapToGlobal(position))
        menu.deleteLater()

    def item_settings(self, ids=None):
        ids = self.selected_ids() if ids is None else ids
        items = [item for item in self.queue.items if item.id in ids]
        if not items:
            return
        if any(
            item.id in self.queue.workers or item.status not in {"Paused", "Failed", "Cancelled"}
            for item in items
        ):
            QMessageBox.information(
                self,
                "Item settings",
                "Pause queued or active downloads first. Completed items cannot be edited.",
            )
            return
        dialog = SettingsDialog(Settings(items[0].destination, items[0].height), self)
        dialog.setWindowTitle("Selected item settings")
        dialog.concurrent.hide()
        dialog.layout().labelForField(dialog.concurrent).hide()
        dialog.pause_seconds.hide()
        dialog.layout().labelForField(dialog.pause_seconds).hide()
        dialog.failover_cooldown_seconds.hide()
        dialog.layout().labelForField(dialog.failover_cooldown_seconds).hide()
        dialog.note.setText(
            "Changes apply to the selected items only.\n"
            "Best video + audio are merged into MKV. Lower quality is used if needed."
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for item in items:
                item.destination = dialog.value.destination
                item.height = dialog.value.height
                item.percent = 0
                item.actual_quality = ""
            self.queue.save()
            self.refresh()

    def remove(self, ids=None):
        ids = self.selected_ids() if ids is None else ids
        if not ids:
            return
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Remove downloads")
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText("Remove selected inactive downloads from the list?")
        dialog.setInformativeText(
            "Files are kept unless you select the option below. Deletion is permanent and "
            "includes this download's partial files in its current destination. "
            "Active downloads are skipped; pause them first."
        )
        checkbox = QCheckBox("Also permanently delete downloaded files")
        dialog.setCheckBox(checkbox)
        dialog.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
        dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
        answer = dialog.exec()
        delete_files = checkbox.isChecked()
        dialog.deleteLater()
        if answer == QMessageBox.StandardButton.Ok:
            self.queue.remove(ids, delete_files=delete_files)

    def open_folder(self):
        ids = self.selected_ids()
        item = next((item for item in self.queue.items if item.id in ids), None)
        if item:
            QDesktopServices.openUrl(QUrl.fromLocalFile(item.destination))

    def restore_window(self):
        if self.pending_close:
            return
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def tray_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self.restore_window()

    def request_shutdown(self):
        if self.pending_close:
            return
        if (
            QMessageBox.question(
                self,
                "Shutdown",
                "Ongoing and upcoming downloads will be cancelled.\n\n"
                "Downloaded and partial files will not be deleted.\n\n"
                "Shut down the application?",
                QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            != QMessageBox.StandardButton.Ok
        ):
            return
        self.pending_close = True
        if not self.queue.cancel_and_save():
            self.pending_close = False
            return
        self.setEnabled(False)
        self.statusBar().showMessage("Cancelling downloads safely before shutting down...")
        self.tray.setToolTip("YAYD - cancelling downloads and shutting down...")
        self.close()

    def closeEvent(self, event):
        if self.pending_close and not self.queue.closing:
            event.ignore()
            return
        if not self.pending_close:
            event.ignore()
            if QSystemTrayIcon.isSystemTrayAvailable():
                self.hide()
                self.tray.showMessage(
                    "YAYD is still running",
                    "The app is still running in the system tray. Downloads will continue. "
                    "Double-click the tray icon to restore the window.",
                    QSystemTrayIcon.MessageIcon.Information,
                    4000,
                )
            else:
                self.restore_window()
                QMessageBox.information(
                    self,
                    "System tray unavailable",
                    "This desktop does not provide a system tray. The window will stay open. "
                    "Use Application > Shutdown to exit.",
                )
            return
        if self.queue.workers:
            event.ignore()
            QTimer.singleShot(250, self.close)
            return
        self.tray.hide()
        self.queue.store.close()
        event.accept()
        QApplication.instance().quit()


def main():
    parser = argparse.ArgumentParser(description="Yet Another YouTube Downloader")
    parser.add_argument("--smoke-test", action="store_true", help="Open UI briefly and exit.")
    args = parser.parse_args()
    application = QApplication(sys.argv[:1])
    application.setApplicationName("YetAnotherYoutubeDownloader")
    application.setOrganizationName("YAYD")
    application.setStyle("Fusion")
    application.setStyleSheet(STYLE)
    application.setWindowIcon(QIcon(str(RESOURCES / "assets" / "icon.png")))
    application.setQuitOnLastWindowClosed(False)
    if args.smoke_test:
        from importlib.resources import files

        for script in ["core.min.js", "lib.min.js"]:
            if not files("yt_dlp_ejs.yt.solver").joinpath(script).read_bytes():
                return 1
        base_options()
        ffmpeg_path(required=True)
        try:
            with TemporaryDirectory(prefix="yayd-storage-smoke-") as directory:
                store = Store(Path(directory))
                item = Download(
                    "Storage smoke test",
                    "https://youtu.be/smoke",
                    directory,
                    720,
                    status="Completed",
                    percent=100,
                )
                retry = Download(
                    "Retry smoke test",
                    "https://youtu.be/retry",
                    directory,
                    720,
                    status="Retry scheduled",
                    error="ERROR: [youtube] retry: Sign in to confirm you're not a bot.",
                    bot_check_at=time.time(),
                )
                retry.retry_at = retry.bot_check_at + 300
                try:
                    store.save(Settings(directory), [item, retry])
                    store.close()
                    if store.load() != (Settings(directory), [item, retry]):
                        return 1
                    window = MainWindow(store)
                    try:
                        window.show()
                        application.processEvents()
                        if window.grab().isNull() or any(
                            button.icon().isNull()
                            for button in [
                                window.add_link_button,
                                window.open_folder_button,
                                window.settings_button,
                            ]
                        ):
                            return 1
                        settings = SettingsDialog(window.queue.settings, window)
                        if (
                            settings.failover_cooldown_seconds.value() != 300
                            or "Retry in" not in window.model.index(1, 4).data()
                        ):
                            return 1
                    finally:
                        window.tray.hide()
                        window.hide()
                        window.queue.shutdown()
                        window.deleteLater()
                    store.remove({item.id, retry.id})
                    store.close()
                    if store.load()[1]:
                        return 1
                finally:
                    store.close()
        except (OSError, ValueError):
            return 1
        dialog = LegalDialog(acknowledge=True)
        for title, filename in DOCUMENTS.items():
            try:
                document_path(filename).read_text(encoding="utf-8")
            except (OSError, ValueError):
                return 1
            dialog.show_document(title)
        dialog.show_document("Risk and liability disclaimer")
        if application.windowIcon().pixmap(32, 32).isNull():
            return 1
        QTimer.singleShot(1200, dialog.reject)
        dialog.exec()
        return 0
    try:
        if not ensure_acknowledgment():
            return 0
    except (OSError, ValueError) as exc:
        QMessageBox.critical(None, "Cannot load legal notices", str(exc))
        return 1
    directory = Path(
        QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    )
    try:
        window = MainWindow(Store(directory))
    except (OSError, ValueError) as exc:
        QMessageBox.critical(None, "Cannot load saved queue", str(exc))
        return 1
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
