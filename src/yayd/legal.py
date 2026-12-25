import hashlib
import os
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPalette, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMessageBox,
    QTextBrowser,
    QVBoxLayout,
)

REPOSITORY = "https://github.com/ycansener/yetAnotherYoutubeDownloader"
RESOURCES = Path(__file__).resolve().parent / "resources"
DOCUMENTS = {
    "Risk and liability disclaimer": "DISCLAIMER.md",
    "Responsible use terms": "TERMS_OF_USE.md",
    "MIT License": "LICENSE",
    "Privacy notice": "PRIVACY.md",
    "Third-party notices": "THIRD_PARTY_NOTICES.md",
    "README / user guide": "README.md",
    "Security policy": "SECURITY.md",
    "Contributing": "CONTRIBUTING.md",
    "Bundled dependency licenses": "third-party/INDEX.md",
}
RISK_SUMMARY = (
    "YAYD is public, MIT-licensed open-source software, provided AS IS without warranty. "
    "Use it at your own risk.\n\n"
    "You are responsible for your downloads and subsequent use of content, including obtaining "
    "necessary permissions and complying with copyright, neighboring rights, royalties, "
    "privacy, other applicable laws and service terms. Public availability is not permission. "
    "Unauthorized use may lead to civil liability or criminal penalties under applicable law.\n\n"
    "The project does not authorize illegal use. To the maximum extent permitted by applicable "
    "law, its authors, copyright holders, maintainers, contributors and distributors disclaim "
    "warranties and liability for claims, losses or damages arising from the software or its "
    "use. Nothing excludes liability or rights that cannot lawfully be excluded or limited."
)
ACKNOWLEDGMENT_KEY = "legal/acknowledgedRevision"


def document_path(filename):
    relative = Path(filename)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Invalid document path.")
    bundled = RESOURCES / "legal" / relative
    if bundled.is_file():
        return bundled
    # Editable/source installations use the repository's canonical documents.
    source = Path(__file__).resolve().parents[2] / relative
    if source.is_file() and filename in DOCUMENTS.values():
        return source
    raise FileNotFoundError(f"Legal document is missing: {filename}")


def legal_revision():
    digest = hashlib.sha256(RISK_SUMMARY.encode("utf-8"))
    for name in [
        "DISCLAIMER.md",
        "TERMS_OF_USE.md",
        "PRIVACY.md",
        "LICENSE",
        "THIRD_PARTY_NOTICES.md",
    ]:
        digest.update(document_path(name).read_bytes())
    return digest.hexdigest()


class LegalDialog(QDialog):
    def __init__(self, parent=None, acknowledge=False):
        super().__init__(parent)
        self.acknowledge = acknowledge
        self.setWindowTitle(
            "Before you start - rights and risks" if acknowledge else "About & legal"
        )
        self.setWindowIcon(QIcon(str(RESOURCES / "assets" / "icon.png")))
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Link, QColor("#76bfff"))
        palette.setColor(QPalette.ColorRole.LinkVisited, QColor("#9cc8ff"))
        self.setPalette(palette)
        self.resize(900, 800)
        layout = QVBoxLayout(self)
        logo = QLabel()
        logo.setAccessibleName("YAYD - Yet Another YouTube Downloader")
        logo.setPixmap(
            QPixmap(str(RESOURCES / "assets" / "logo-dark.png")).scaledToWidth(
                440, Qt.TransformationMode.SmoothTransformation
            )
        )
        layout.addWidget(logo)
        about = QLabel(
            f'Public open-source POC - MIT License | <a href="{REPOSITORY}">Project & source</a>'
        )
        about.linkActivated.connect(lambda _: QDesktopServices.openUrl(QUrl(REPOSITORY)))
        layout.addWidget(about)
        summary = QLabel(RISK_SUMMARY)
        summary.setWordWrap(True)
        summary.setTextFormat(Qt.TextFormat.PlainText)
        summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(summary)
        self.documents = QComboBox()
        self.documents.addItems(DOCUMENTS)
        layout.addWidget(self.documents)
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.setOpenExternalLinks(False)
        self.browser.anchorClicked.connect(self.follow_link)
        layout.addWidget(self.browser, 1)
        self.documents.currentTextChanged.connect(self.show_document)
        self.documents.activated.connect(lambda _: self.show_document(self.documents.currentText()))
        self.show_document(self.documents.currentText())
        self.confirm = None
        if acknowledge:
            self.confirm = QCheckBox(
                "I understand the risks and my responsibility to use the app lawfully."
            )
            layout.addWidget(self.confirm)
            buttons = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
            )
            self.continue_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
            self.continue_button.setText("Acknowledge and continue")
            self.continue_button.setEnabled(False)
            buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Exit")
            self.confirm.toggled.connect(self.continue_button.setEnabled)
            buttons.accepted.connect(self.accept)
        else:
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def show_document(self, title):
        try:
            path = document_path(DOCUMENTS[title])
            content = path.read_text(encoding="utf-8")
            if path.name == "README.md" and content.startswith("<picture>"):
                # Qt's Markdown parser does not support GitHub's theme-aware picture header.
                content = content.partition("</picture>")[2].lstrip()
            self.browser.setMarkdown(content)
            self.browser.document().setBaseUrl(QUrl.fromLocalFile(str(path.parent) + os.sep))
        except (OSError, ValueError) as exc:
            self.browser.setPlainText(str(exc))

    def follow_link(self, url):
        if url.scheme() in {"https", "http"}:
            QDesktopServices.openUrl(url)
            return
        if url.scheme() not in {"", "file"}:
            return
        resolved = self.browser.document().baseUrl().resolved(url)
        target = Path(resolved.toLocalFile()).resolve()
        for title, filename in DOCUMENTS.items():
            try:
                canonical = document_path(filename).resolve()
            except FileNotFoundError:
                continue
            if target == canonical:
                if self.documents.currentText() == title:
                    self.show_document(title)
                else:
                    self.documents.setCurrentText(title)
                return
        # Only license files inside the bundled legal directory may be opened locally.
        legal_root = (RESOURCES / "legal").resolve()
        if target.is_relative_to(legal_root) and target.is_file():
            self.browser.setPlainText(target.read_text(encoding="utf-8", errors="replace"))
            self.browser.document().setBaseUrl(QUrl.fromLocalFile(str(target.parent) + os.sep))

    def accept(self):
        if self.acknowledge and not self.confirm.isChecked():
            return
        super().accept()


def ensure_acknowledgment(preferences=None, dialog_factory=LegalDialog):
    preferences = preferences if preferences is not None else QSettings()
    revision = legal_revision()
    if preferences.value(ACKNOWLEDGMENT_KEY) == revision:
        return True
    dialog = dialog_factory(acknowledge=True)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return False
    preferences.setValue(ACKNOWLEDGMENT_KEY, revision)
    preferences.sync()
    if preferences.status() != QSettings.Status.NoError:
        QMessageBox.critical(
            None, "Cannot save acknowledgment", "Check your user settings permissions."
        )
        return False
    return True
