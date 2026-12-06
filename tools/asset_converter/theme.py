"""Native Qt styling and artwork for the asset converter."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF


def image_artwork(size):
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(2)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 64, size / 64)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#daeee3"))
    painter.drawRoundedRect(QRectF(1, 1, 62, 62), 18, 18)
    pen = QPen(QColor("#256948"), 2.5)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(QColor("#f7fcf9"))
    painter.drawRoundedRect(QRectF(14, 18, 36, 29), 4, 4)
    painter.drawPolyline(QPolygonF([QPointF(15, 40), QPointF(25, 31),
                                   QPointF(32, 38), QPointF(38, 33), QPointF(49, 43)]))
    painter.setBrush(QColor("#86c7a7"))
    painter.drawEllipse(QPointF(39, 26), 2.5, 2.5)
    painter.end()
    return pixmap


STYLES = """
QWidget { color: #22332e; }
QWidget#window { background: #f3f6f4; }
QFrame#card { background: #ffffff; border: 1px solid #d7e0db; border-radius: 12px; }
QLabel { background: transparent; }
QLabel#title { font-size: 23px; font-weight: 700; }
QLabel#section { font-size: 17px; font-weight: 700; }
QLabel#field { font-weight: 600; }
QLabel#muted { color: #53695e; }
QLabel#queueStatus { color: #718579; font-size: 12px; }
QLabel#queueStatus[state="success"] { color: #17754e; }
QLabel#queueStatus[state="error"] { color: #ba443a; }
QPushButton {
    background: #ffffff; border: 1px solid #c6d3ca; border-radius: 6px; padding: 6px 14px;
}
QPushButton:hover { background: #eff6f1; border-color: #86a994; }
QPushButton:pressed { background: #e2efe6; }
QPushButton:focus { border-color: #147655; }
QPushButton:disabled { color: #798780; background: #edf1ee; border-color: #dbe3dd; }
QPushButton#step { padding: 4px 0; font-size: 16px; }
QFrame#switch { background: #e4ebe6; border-radius: 8px; }
QPushButton#mode { background: transparent; border: 1px solid transparent; color: #4c6256; }
QPushButton#mode:checked { background: #ffffff; border-color: #c6d4ca; color: #115b41; font-weight: 600; }
QPushButton#mode:focus { border-color: #41856b; }
QPushButton#export, QPushButton#add {
    background: #17654e; border-color: #17654e; color: white; font-weight: 600;
}
QPushButton#export:hover, QPushButton#add:hover { background: #104f3d; }
QPushButton#export:focus, QPushButton#add:focus { border: 2px solid #74b995; }
QPushButton#export:disabled { background: #dbe4dd; border-color: #dbe4dd; color: #56695e; }
QPushButton#link { color: #206349; background: transparent; border: 1px solid transparent; padding: 5px 9px; }
QPushButton#link:hover, QPushButton#link:focus { background: #eff6f1; border-color: #c7dacf; }
QPushButton#link:disabled { color: #88968d; }
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {
    background: #fcfdfc; border: 1px solid #bdcdc2; border-radius: 6px; padding: 6px 10px;
    selection-background-color: #246e52; selection-color: white;
}
QComboBox QAbstractItemView { background: white; selection-background-color: #e1f0e6; selection-color: #194e37; }
QComboBox::drop-down { border: 0; width: 26px; }
QComboBox::down-arrow { width: 0; height: 0; }
QSpinBox::up-button, QSpinBox::down-button { width: 0; height: 0; border: 0; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QListWidget:focus { border-color: #28825c; }
QLineEdit[invalid="true"] { border: 1px solid #c95043; background: #fff7f5; }
QFrame#drop { background: #f4f9f5; border: 1px dashed #9cb8a6; border-radius: 9px; }
QFrame#drop[hovering="true"] { background: #e1f2e6; border: 2px dashed #26805a; }
QListWidget { background: #ffffff; border: 1px solid #d4dfd6; border-radius: 6px; outline: 0; }
QListWidget::item { border-bottom: 1px solid #eaf0eb; }
QListWidget::item:selected { background: #dceee2; color: #164d35; }
QListWidget::item:hover:!selected { background: #f1f7f2; }
QLabel#sample { background: #f1f6f2; border-radius: 6px; padding: 0px 10px; }
QProgressBar { border: 0; background: #dde7df; border-radius: 2px; max-height: 4px; }
QProgressBar::chunk { background: #26805a; border-radius: 2px; }
"""
