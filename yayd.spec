from pathlib import Path

root = Path(SPECPATH)
analysis = Analysis(
    [str(root / "src" / "yayd" / "app.py")],
    pathex=[str(root / "src")],
    binaries=[],
    datas=[(str(root / "src" / "yayd" / "bin"), "yayd/bin")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtPdf"],
    noarchive=False,
)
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
    )
