import struct
from unittest.mock import patch

from PySide6.QtCore import QSettings, QTimer, QUrl
from PySide6.QtGui import QIcon, QImage
from PySide6.QtWidgets import QDialog

from yayd.legal import (
    ACKNOWLEDGMENT_KEY,
    DOCUMENTS,
    RESOURCES,
    LegalDialog,
    document_path,
    ensure_acknowledgment,
    legal_revision,
)


def preferences(tmp_path):
    return QSettings(str(tmp_path / "legal.ini"), QSettings.Format.IniFormat)


def test_first_use_requires_checkbox_and_records_only_after_acknowledgment(app, tmp_path):
    settings = preferences(tmp_path)
    dialog = LegalDialog(acknowledge=True)
    assert not dialog.continue_button.isEnabled()
    dialog.accept()
    assert dialog.result() == QDialog.DialogCode.Rejected
    dialog.confirm.setChecked(True)
    assert dialog.continue_button.isEnabled()
    QTimer.singleShot(0, dialog.accept)
    assert ensure_acknowledgment(settings, lambda **_: dialog)
    assert settings.value(ACKNOWLEDGMENT_KEY) == legal_revision()
    with patch("yayd.legal.LegalDialog") as factory:
        assert ensure_acknowledgment(settings, factory)
        factory.assert_not_called()


def test_decline_and_changed_notice_do_not_accept_or_overwrite_saved_revision(app, tmp_path):
    settings = preferences(tmp_path)
    settings.setValue(ACKNOWLEDGMENT_KEY, "previous-notice")
    dialog = LegalDialog(acknowledge=True)
    QTimer.singleShot(0, dialog.reject)
    assert not ensure_acknowledgment(settings, lambda **_: dialog)
    assert settings.value(ACKNOWLEDGMENT_KEY) == "previous-notice"


def test_declining_startup_cannot_create_or_run_a_download_queue(app, monkeypatch):
    import yayd.app

    monkeypatch.setattr("sys.argv", ["yayd"])
    with (
        patch("yayd.app.QApplication", return_value=app),
        patch("yayd.app.ensure_acknowledgment", return_value=False),
        patch("yayd.app.MainWindow") as window,
    ):
        assert yayd.app.main() == 0
        window.assert_not_called()


def test_legal_viewer_reads_canonical_documents_offline_and_restricts_local_links(app, tmp_path):
    dialog = LegalDialog()
    for title, filename in DOCUMENTS.items():
        if filename.startswith("third-party/"):
            continue
        assert document_path(filename).is_file()
        dialog.documents.setCurrentText(title)
        assert not dialog.browser.toPlainText().startswith("Legal document is missing:")
        assert len(dialog.browser.toPlainText()) > 100
    dialog.documents.setCurrentText("README / user guide")
    assert "YouTube's JavaScript challenges" in dialog.browser.toPlainText()
    assert "The packaged app is standalone" in dialog.browser.toPlainText()
    assert "minimal FFmpeg/FFprobe build" in dialog.browser.toPlainText()
    assert "License, legal notices and community" in dialog.browser.toPlainText()
    dialog.follow_link(QUrl("LICENSE"))
    assert dialog.documents.currentText() == "MIT License"
    assert "Permission is hereby granted" in dialog.browser.toPlainText()
    outside = tmp_path / "private.txt"
    outside.write_text("PRIVATE FILE CONTENT", encoding="utf-8")
    dialog.follow_link(QUrl.fromLocalFile(str(outside)))
    assert "PRIVATE FILE CONTENT" not in dialog.browser.toPlainText()
    with patch("yayd.legal.QDesktopServices.openUrl") as opener:
        dialog.follow_link(QUrl("https://github.com/ycansener/yetAnotherYoutubeDownloader"))
        opener.assert_called_once()
        dialog.follow_link(QUrl("javascript:alert(1)"))
        opener.assert_called_once()


def test_dependency_license_named_license_does_not_open_the_projects_mit_license(
    app, monkeypatch, tmp_path
):
    import yayd.legal

    resources = tmp_path / "resources"
    directory = resources / "legal" / "third-party"
    directory.mkdir(parents=True)
    (directory / "INDEX.md").write_text(
        "# Dependencies\n\n[Dependency license](dependency/LICENSE)", encoding="utf-8"
    )
    dependency = directory / "dependency"
    dependency.mkdir()
    (dependency / "LICENSE").write_text("DEPENDENCY COPYRIGHT AND LICENSE", encoding="utf-8")
    monkeypatch.setattr(yayd.legal, "RESOURCES", resources)
    dialog = LegalDialog()
    dialog.documents.setCurrentText("Bundled dependency licenses")
    dialog.follow_link(QUrl("dependency/LICENSE"))
    assert dialog.browser.toPlainText() == "DEPENDENCY COPYRIGHT AND LICENSE"
    dialog.documents.activated.emit(dialog.documents.currentIndex())
    assert "Dependencies" in dialog.browser.toPlainText()


def test_notice_acknowledgment_changes_when_the_actual_legal_documents_change(
    monkeypatch, tmp_path
):
    original = legal_revision()
    modified = tmp_path / "DISCLAIMER.md"
    modified.write_bytes(document_path("DISCLAIMER.md").read_bytes() + b"\nA revised notice.\n")
    real_path = document_path
    monkeypatch.setattr(
        "yayd.legal.document_path",
        lambda name: modified if name == "DISCLAIMER.md" else real_path(name),
    )
    assert legal_revision() != original


def test_desktop_icons_and_logos_load_at_native_sizes(app):
    assets = RESOURCES / "assets"
    icon = QImage(str(assets / "icon.png"))
    assert icon.width() == icon.height() == 1024
    assert icon.hasAlphaChannel()
    assert not QIcon(str(assets / "icon.ico")).pixmap(32, 32).isNull()
    ico = (assets / "icon.ico").read_bytes()
    assert struct.unpack("<HHH", ico[:6]) == (0, 1, 7)
    icns = (assets / "icon.icns").read_bytes()
    assert icns[:4] == b"icns"
    assert struct.unpack(">I", icns[4:8])[0] == len(icns)
    for theme in ["dark", "light"]:
        logo = QImage(str(assets / f"logo-{theme}.png"))
        assert not logo.isNull()
        assert logo.width() > logo.height()
