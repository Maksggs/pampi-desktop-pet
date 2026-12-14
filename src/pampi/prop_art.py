"""Small scene props drawn independently of the 256px character sprites."""
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor

from .props import Kind, Status


INK = QColor("#561831")
PINK = QColor("#f898b0")
ROSE = QColor("#e17c96")
CREAM = QColor("#faede6")
PAPER = QColor("#efd4d2")


def ground_box(kind: Kind, x: float, floor: int) -> QRect:
    if kind is Kind.FOOTPRINT:
        return QRect(round(x) - 7, floor + 3, 14, 12)
    w, h = (24, 16) if kind is Kind.NOTE else (16, 16)
    return QRect(round(x) - w // 2, floor - h + 1, w, h)


def prop_box(item, pet_box: QRect, floor: int, now: int, *, mouth=(83, 132)) -> QRect:
    landing = ground_box(item.kind, item.x, floor)
    if item.status is not Status.CARRIED:
        return landing
    # Mouth attachment is scaled with the exact frame being drawn.
    mouth_x = pet_box.x() + mouth[0] * pet_box.width() / 256
    mouth_y = pet_box.y() + mouth[1] * pet_box.height() / 256
    progress = item.handoff_fraction(now)
    # Ease to the same box used at the moment ownership becomes on-ground.
    y_from = mouth_y - landing.height() * 0.2
    left = mouth_x - landing.width() / 2
    move = progress * progress * (3 - 2 * progress)
    return QRect(round(left + (landing.x() - left) * move),
                 round(y_from + (landing.y() - y_from) * progress * progress),
                 landing.width(), landing.height())


def retrieve_note_box(item, pet_box: QRect, floor: int, elapsed: int) -> tuple[QRect, float]:
    """Non-interactive picture of a removed letter moving back to the fox."""
    box = ground_box(item.kind, item.x, floor)
    ratio = max(0.0, min(1.0, (elapsed - 260) / 130))
    toward = ratio * ratio * (3 - 2 * ratio)
    mouth_x = pet_box.x() + 83 * pet_box.width() / 256 - box.width() / 2
    mouth_y = pet_box.y() + 132 * pet_box.height() / 256 - box.height() * 0.2
    x = round(box.x() + (mouth_x - box.x()) * toward)
    y = round(box.y() + (mouth_y - box.y()) * toward)
    opacity = min(1.0, max(0.0, (520 - elapsed) / 130))
    return QRect(x, y, box.width(), box.height()), opacity


def paint_prop(painter, item, box: QRect, now: int) -> None:
    painter.save()
    try:
        if item.kind is Kind.FOOTPRINT:
            painter.setOpacity(min(1.0, max(0.0, (item.expires - now) / 650)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ROSE if item.status is Status.OPEN else PINK)
            x, y = box.topLeft().toTuple()
            painter.drawEllipse(x + 4, y + 5, 7, 5)
            for dx, dy in ((1, 3), (4, 1), (8, 1), (11, 3)):
                painter.drawEllipse(x + dx, y + dy, 3, 3)
        elif item.kind is Kind.NOTE:
            painter.setPen(INK)
            painter.setBrush(CREAM if item.status is Status.OPEN else PAPER)
            paper = box.adjusted(0, 0, -1, -1)
            painter.drawRoundedRect(paper, 2, 2)
            x, y = paper.topLeft().toTuple()
            if item.status is Status.OPEN:
                for dy in (4, 7, 10):
                    painter.drawLine(x + 4, y + dy, paper.right() - 4, y + dy)
            else:
                painter.drawLine(x + 1, y + 2, paper.center().x(), y + 8)
                painter.drawLine(paper.center().x(), y + 8, paper.right() - 1, y + 2)
                painter.fillRect(paper.center().x() - 1, y + 7, 4, 3, ROSE)
        else:
            painter.setPen(INK)
            painter.setBrush(PINK)
            painter.drawEllipse(box.adjusted(0, 0, -1, -1))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(CREAM)
            painter.drawEllipse(box.x() + 3, box.y() + 3, 5, 3)
    finally:
        painter.restore()

def paint_covering_paw(painter, box: QRect, paw_x: int, floor: int) -> None:
    """A brief foreground paw, attached to the seated paw's position."""
    x = box.center().x()
    if abs(x - paw_x) > 12:
        return
    painter.save()
    try:
        painter.setPen(INK)
        painter.setBrush(CREAM)
        painter.drawRoundedRect(QRect(min(paw_x, x) - 5, floor - 4,
                                      abs(x - paw_x) + 10, 15), 5, 5)
    finally:
        painter.restore()
