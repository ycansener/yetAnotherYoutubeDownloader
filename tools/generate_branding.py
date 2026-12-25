"""Create deterministic desktop-icon formats and wordmarks from the image master."""

import argparse
import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication

ASSETS = Path(__file__).resolve().parents[1] / "src" / "yayd" / "resources" / "assets"


def png_data(image):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError("Could not encode the icon.")
    return bytes(data)


def scaled(image, size):
    return image.scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("master", nargs="?", type=Path, default=ASSETS / "icon-master.png")
    args = parser.parse_args()
    application = QApplication.instance() or QApplication([])
    master = QImage(str(args.master))
    if master.isNull():
        raise RuntimeError("Cannot read the generated icon master.")
    ASSETS.mkdir(parents=True, exist_ok=True)
    master.save(str(ASSETS / "icon-master.png"))
    rgba = master.convertToFormat(QImage.Format.Format_RGBA8888)
    alpha = bytes(rgba.constBits())[3::4]
    points = [index for index, value in enumerate(alpha) if value > 24]
    if not points:
        raise RuntimeError("The icon master is transparent.")
    width = rgba.width()
    xs = [index % width for index in points]
    ys = [index // width for index in points]
    margin = 28
    bounds = QRect(
        max(0, min(xs) - margin),
        max(0, min(ys) - margin),
        max(xs) - min(xs) + 1 + margin * 2,
        max(ys) - min(ys) + 1 + margin * 2,
    ).intersected(master.rect())
    cropped = master.copy(bounds)
    side = max(cropped.width(), cropped.height())
    square = QImage(side, side, QImage.Format.Format_ARGB32)
    square.fill(Qt.GlobalColor.transparent)
    painter = QPainter(square)
    painter.drawImage((side - cropped.width()) // 2, (side - cropped.height()) // 2, cropped)
    painter.end()
    icon = scaled(square, 1024)
    icon.save(str(ASSETS / "icon.png"))
    sizes = [16, 24, 32, 48, 64, 128, 256]
    payloads = [png_data(scaled(icon, size)) for size in sizes]
    offset = 6 + 16 * len(sizes)
    directory = bytearray(struct.pack("<HHH", 0, 1, len(sizes)))
    for size, payload in zip(sizes, payloads, strict=True):
        directory.extend(
            struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(payload), offset)
        )
        offset += len(payload)
    (ASSETS / "icon.ico").write_bytes(bytes(directory) + b"".join(payloads))
    chunks = []
    for kind, size in [
        (b"icp4", 16),
        (b"icp5", 32),
        (b"icp6", 64),
        (b"ic07", 128),
        (b"ic08", 256),
        (b"ic09", 512),
        (b"ic10", 1024),
    ]:
        payload = png_data(scaled(icon, size))
        chunks.append(kind + struct.pack(">I", len(payload) + 8) + payload)
    payload = b"".join(chunks)
    (ASSETS / "icon.icns").write_bytes(b"icns" + struct.pack(">I", len(payload) + 8) + payload)
    for theme, foreground, subtitle in [
        ("dark", "#f4f8ff", "#9fb2cc"),
        ("light", "#15243b", "#4b637d"),
    ]:
        logo = QImage(1500, 330, QImage.Format.Format_ARGB32)
        logo.fill(Qt.GlobalColor.transparent)
        painter = QPainter(logo)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawImage(0, 10, scaled(icon, 310))
        painter.setPen(QColor(foreground))
        painter.setFont(QFont("Segoe UI", 96, QFont.Weight.Bold))
        painter.drawText(355, 185, "YAYD")
        painter.setPen(QColor(subtitle))
        painter.setFont(QFont("Segoe UI", 31))
        painter.drawText(360, 267, "Yet Another YouTube Downloader")
        painter.end()
        logo.save(str(ASSETS / f"logo-{theme}.png"))
    print(f"Generated icon and wordmarks at {ASSETS}")
    del application


if __name__ == "__main__":
    main()
