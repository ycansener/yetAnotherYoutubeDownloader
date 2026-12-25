from pathlib import Path
import re
import sys
from PyInstaller.utils.hooks import collect_submodules

root = Path(SPECPATH)
documents = [
    "LICENSE", "README.md", "DISCLAIMER.md", "TERMS_OF_USE.md", "PRIVACY.md",
    "THIRD_PARTY_NOTICES.md", "SECURITY.md", "CONTRIBUTING.md",
]
resources = root / "src" / "yayd" / "resources"
runtime = root / "src" / "yayd" / "bin"
suffix = ".exe" if sys.platform == "win32" else ""
helpers = [runtime / (name + suffix) for name in ["qjs", "ffmpeg", "ffprobe"]]
if not all(path.is_file() for path in helpers) or not (runtime / "runtime.json").is_file():
    raise RuntimeError("Run python -m tools.prepare_runtime before building the app.")
analysis = Analysis(
    [str(root / "src" / "yayd" / "app.py")],
    pathex=[str(root / "src")],
    binaries=[(str(path), "yayd/bin") for path in helpers],
    datas=[
        (str(resources), "yayd/resources"),
        (str(runtime / "runtime.json"), "yayd/bin"),
        *[(str(root / name), "yayd/resources/legal") for name in documents],
    ],
    hiddenimports=collect_submodules("yt_dlp_ejs"),
    hookspath=[str(root / "tools" / "hooks")],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtPdf"],
    noarchive=False,
)
# Qt's automatic plugin discovery includes unused GPL-only PDF/virtual-keyboard modules.
unused_qt = re.compile(r"qt(?:6)?(?:pdf|virtualkeyboard|qml|quick)|qpdf", re.IGNORECASE)
analysis.binaries = [entry for entry in analysis.binaries if not unused_qt.search(entry[0])]
analysis.datas = [entry for entry in analysis.datas if not unused_qt.search(entry[0])]
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="YetAnotherYoutubeDownloader",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(resources / "assets" / ("icon.icns" if sys.platform == "darwin" else "icon.ico")),
)
collection = COLLECT(
    exe, analysis.binaries, analysis.datas,
    strip=False, upx=False, name="YetAnotherYoutubeDownloader",
)
if __import__("sys").platform == "darwin":
    app = BUNDLE(
        collection,
        name="YetAnotherYoutubeDownloader.app",
        bundle_identifier="com.yayd.downloader",
        icon=str(resources / "assets" / "icon.icns"),
    )
