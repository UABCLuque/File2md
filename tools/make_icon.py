r"""Draw the app icon and save it as assets/app.ico (plus a PNG preview).

Run from the project folder:  .\.venv\Scripts\python.exe tools\make_icon.py
"""

import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath, QPen

SIZES = [16, 24, 32, 48, 64, 128, 256]
ASSETS = Path(__file__).resolve().parent.parent / "assets"


def draw(size: int) -> QImage:
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)

    # Blue rounded square
    margin = size * 0.04
    rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    path = QPainterPath()
    path.addRoundedRect(rect, size * 0.18, size * 0.18)
    p.fillPath(path, QColor("#1f5fae"))

    # "M" on the left and a down arrow on the right: the Markdown mark
    p.setPen(QColor("white"))
    font = QFont("Segoe UI", 1, QFont.Black)
    font.setPixelSize(int(size * 0.55))
    p.setFont(font)
    p.drawText(QRectF(rect.x(), rect.y(), rect.width() * 0.62, rect.height()), Qt.AlignCenter, "M")

    pen = QPen(QColor("white"), max(1.5, size * 0.085), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    cx = rect.x() + rect.width() * 0.76
    top, bottom = rect.y() + rect.height() * 0.30, rect.y() + rect.height() * 0.70
    head = rect.width() * 0.12
    p.drawLine(cx, top, cx, bottom)
    p.drawLine(cx - head, bottom - head, cx, bottom)
    p.drawLine(cx + head, bottom - head, cx, bottom)
    p.end()
    return image


def save_ico(images: list[QImage], path: Path) -> None:
    """Write a multi-size .ico (PNG-compressed entries, supported since Windows Vista)."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    pngs = []
    for img in images:
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        pngs.append(bytes(data))

    header = (0).to_bytes(2, "little") + (1).to_bytes(2, "little") + len(images).to_bytes(2, "little")
    entries, offset = b"", 6 + 16 * len(images)
    for img, png in zip(images, pngs):
        dim = img.width() if img.width() < 256 else 0  # 0 means 256
        entries += bytes([dim, dim, 0, 0]) + (1).to_bytes(2, "little") + (32).to_bytes(2, "little")
        entries += len(png).to_bytes(4, "little") + offset.to_bytes(4, "little")
        offset += len(png)
    path.write_bytes(header + entries + b"".join(pngs))


def main() -> int:
    app = QGuiApplication(sys.argv)  # noqa: F841 (needed for fonts)
    ASSETS.mkdir(exist_ok=True)
    images = [draw(s) for s in SIZES]
    save_ico(images, ASSETS / "app.ico")
    images[-1].save(str(ASSETS / "app.png"))
    print("Saved", ASSETS / "app.ico")
    return 0


if __name__ == "__main__":
    sys.exit(main())
