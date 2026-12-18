# Icônes au trait (processeur, carte graphique, mémoire…) dessinées par programme, de la couleur demandée : elles
# restent nettes à toutes les échelles et prennent la couleur du texte qu'elles accompagnent. IconLabel : un texte
# précédé de son icône, à plat ou tourné.
# RotLabel : un texte (plusieurs lignes) qui peut se tourner d'un quart de tour, dans un sens ou dans l'autre.

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QLabel, QMenu, QSizePolicy, QToolButton

from cekoverlay.blocks import ICON_KEYS
from cekoverlay.texts import tr

# Chaque icône est dessinée sur une grille de 24 × 24 ; le trait fait 1,9 de ces unités
_GRID = 24.0
_PEN = 1.9


def _dot(p: QPainter, x: float, y: float, r: float):
    p.save()
    p.setBrush(p.pen().color())
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(x, y), r, r)
    p.restore()


def _lines(p: QPainter, *segs):
    for x1, y1, x2, y2 in segs:
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _poly(p: QPainter, pts, close=False):
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    if close:
        path.closeSubpath()
    p.drawPath(path)


def _cpu(p):
    p.drawRoundedRect(QRectF(6, 6, 12, 12), 1.5, 1.5)
    p.drawRect(QRectF(9.5, 9.5, 5, 5))
    for i in (9, 12, 15):
        _lines(p, (i, 2.5, i, 6), (i, 18, i, 21.5), (2.5, i, 6, i), (18, i, 21.5, i))


def _gpu(p):
    p.drawRoundedRect(QRectF(2, 5.5, 20, 11.5), 1.5, 1.5)
    p.drawEllipse(QPointF(9, 11.25), 3.6, 3.6)
    _dot(p, 9, 11.25, 1.0)
    _lines(p, (15.5, 8.5, 15.5, 14), (18.5, 8.5, 18.5, 14), (7, 17, 7, 20), (7, 20, 16, 20), (16, 20, 16, 17))


def _ram(p):
    p.drawRoundedRect(QRectF(2, 6.5, 20, 9.5), 1, 1)
    for x in (4.5, 10.5, 16.5):
        p.drawRect(QRectF(x, 9, 3, 4.5))
    for x in (5, 8, 11, 14, 17, 20):
        _lines(p, (x - 0.5, 16, x - 0.5, 19))


def _disk(p):
    p.drawRoundedRect(QRectF(3, 3, 18, 18), 2.5, 2.5)
    p.drawEllipse(QPointF(12, 10.5), 4.6, 4.6)
    _dot(p, 12, 10.5, 1.2)
    _lines(p, (6.5, 17.5, 10, 17.5))
    _dot(p, 17, 17.5, 1.1)


def _network(p):
    _lines(p, (8, 20, 8, 4), (16, 4, 16, 20))
    _poly(p, ((4.5, 7.5), (8, 4), (11.5, 7.5)))
    _poly(p, ((12.5, 16.5), (16, 20), (19.5, 16.5)))


def _fan(p):
    p.drawEllipse(QPointF(12, 12), 9.5, 9.5)
    p.drawEllipse(QPointF(12, 12), 2.0, 2.0)

    def pol(r, deg):
        a = math.radians(deg)
        return QPointF(12 + r * math.cos(a), 12 + r * math.sin(a))
    for a in (-90, 30, 150):
        path = QPainterPath(pol(2.3, a))
        path.quadTo(pol(7.5, a - 12), pol(7.6, a + 38))
        path.quadTo(pol(4.6, a + 55), pol(2.3, a + 62))
        p.drawPath(path)


def _temp(p):
    tube = QPainterPath()
    tube.addRoundedRect(QRectF(9.8, 2.5, 4.4, 13.5), 2.2, 2.2)
    bulb = QPainterPath()
    bulb.addEllipse(QPointF(12, 17.6), 3.9, 3.9)
    p.drawPath(tube.united(bulb))
    _lines(p, (12, 8, 12, 16))
    _dot(p, 12, 17.6, 1.7)
    _lines(p, (17, 5.5, 19.5, 5.5), (17, 8.5, 19.5, 8.5), (17, 11.5, 19.5, 11.5))


def _power(p):
    _poly(p, ((13.5, 2), (5, 13.5), (11.5, 13.5), (10.5, 22), (19, 10.5), (12.5, 10.5)), close=True)


def _fps(p):
    p.drawRoundedRect(QRectF(2.5, 4.5, 19, 15), 2, 2)
    _poly(p, ((10, 8.8), (10, 15.2), (15.5, 12)), close=True)
    _lines(p, (2.5, 7.5, 4.5, 7.5), (19.5, 7.5, 21.5, 7.5), (2.5, 16.5, 4.5, 16.5), (19.5, 16.5, 21.5, 16.5))


def _freq(p):
    path = QPainterPath(QPointF(2, 12))
    path.quadTo(QPointF(4.5, 2.5), QPointF(7, 12))
    path.quadTo(QPointF(9.5, 21.5), QPointF(12, 12))
    path.quadTo(QPointF(14.5, 2.5), QPointF(17, 12))
    path.quadTo(QPointF(19.5, 21.5), QPointF(22, 12))
    p.drawPath(path)


def _board(p):
    p.drawRoundedRect(QRectF(3, 3, 18, 18), 1.5, 1.5)
    p.drawRect(QRectF(6, 6, 7, 7))
    _lines(p, (13, 9.5, 18, 9.5), (9.5, 13, 9.5, 18), (15, 13.5, 15, 18), (18, 13.5, 18, 18))
    _dot(p, 6.5, 17.5, 1.1)


def _drop(p):
    path = QPainterPath(QPointF(12, 2.5))
    path.cubicTo(QPointF(9, 7), QPointF(5.5, 10.5), QPointF(5.5, 14.5))
    path.cubicTo(QPointF(5.5, 18.5), QPointF(8.5, 21.5), QPointF(12, 21.5))
    path.cubicTo(QPointF(15.5, 21.5), QPointF(18.5, 18.5), QPointF(18.5, 14.5))
    path.cubicTo(QPointF(18.5, 10.5), QPointF(15, 7), QPointF(12, 2.5))
    p.drawPath(path)
    hl = QPainterPath(QPointF(8.8, 14.5))
    hl.quadTo(QPointF(8.8, 17.6), QPointF(11, 18.4))
    p.drawPath(hl)


def _clock(p):
    p.drawEllipse(QPointF(12, 12), 9.5, 9.5)
    _lines(p, (12, 12, 12, 6.5), (12, 12, 16, 14.5))
    _dot(p, 12, 12, 1.0)


def _volt(p):
    _lines(p, (9, 3, 9, 8), (15, 3, 15, 8), (12, 16.5, 12, 21.5))
    path = QPainterPath(QPointF(6, 8))
    path.lineTo(QPointF(18, 8))
    path.lineTo(QPointF(18, 11.5))
    path.cubicTo(QPointF(18, 14.8), QPointF(15.3, 16.5), QPointF(12, 16.5))
    path.cubicTo(QPointF(8.7, 16.5), QPointF(6, 14.8), QPointF(6, 11.5))
    path.closeSubpath()
    p.drawPath(path)


_DRAW = {"cpu": _cpu, "gpu": _gpu, "ram": _ram, "disk": _disk, "network": _network, "fan": _fan, "temp": _temp,
         "power": _power, "fps": _fps, "freq": _freq, "board": _board, "drop": _drop, "clock": _clock,
         "volt": _volt}


def paint_icon(p: QPainter, key: str, rect: QRectF, color):
    # Icône `key` dessinée au centre de rect (carrée, du côté le plus court), au trait de la couleur donnée
    draw = _DRAW.get(key)
    side = min(rect.width(), rect.height())
    if draw is None or side <= 0:
        return
    s = side / _GRID
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(rect.center() - QPointF(12 * s, 12 * s))
    p.scale(s, s)
    pen = QPen(QColor(color))
    pen.setWidthF(max(_PEN, 1.0 / s))           # jamais plus fin qu'un pixel
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    draw(p)
    p.restore()


_PIX_CACHE: dict = {}


def icon_pixmap(key: str, size: int, color: str) -> QPixmap:
    # Icône en image (listes des réglages) ; gardée pour ne pas la redessiner
    ck = (key, int(size), color)
    pm = _PIX_CACHE.get(ck)
    if pm is None:
        pm = QPixmap(int(size), int(size))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        paint_icon(p, key, QRectF(0, 0, size, size), color)
        p.end()
        _PIX_CACHE[ck] = pm
    return pm


def icon_qicon(key: str, size: int = 18, color: str = "#C8D2E6") -> QIcon:
    return QIcon(icon_pixmap(key, size, color)) if key in ICON_KEYS else QIcon()


def fill_icon_combo(combo):
    # Liste des icônes, « Aucune » d'abord
    combo.addItem(tr("icon_none"), "")
    for k in ICON_KEYS:
        combo.addItem(icon_qicon(k), tr("icon_" + k), k)


class IconButton(QToolButton):
    # Petit bouton qui montre l'icône choisie (« + » sans icône) et ouvre la liste des icônes ; picked(clé)
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._key = ""
        self.setAutoRaise(True)
        self.setPopupMode(QToolButton.InstantPopup)
        self.setFixedSize(26, 22)
        self.setIconSize(QSize(16, 16))
        self.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0; }")
        menu = QMenu(self)
        menu.addAction(tr("icon_none"), lambda: self._pick(""))
        menu.addSeparator()
        for k in ICON_KEYS:
            menu.addAction(icon_qicon(k), tr("icon_" + k), lambda k=k: self._pick(k))
        self.setMenu(menu)
        self.set_key("")

    def key(self) -> str:
        return self._key

    def set_key(self, key: str):
        self._key = key if key in ICON_KEYS else ""
        if self._key:
            self.setIcon(icon_qicon(self._key))
            self.setText("")
        else:
            self.setIcon(QIcon())
            self.setText("+")

    def _pick(self, key: str):
        if key != self._key:
            self.set_key(key)
            self.picked.emit(self._key)


class IconLabel(QLabel):
    # Texte précédé de son icône (de la couleur du texte). Tout est dessiné ici : l'icône suit le texte quel que
    # soit l'alignement, et la taille demandée compte l'icône.
    def __init__(self, text: str = "", icon: str = "", color: str = "#FFFFFF",
                 parent=None, rotated: bool = False, flipped: bool = False):
        super().__init__(text, parent)
        # Tourné : écrit de bas en haut (titre sur le côté d'un bloc), ou de haut en bas s'il est retourné ;
        # l'alignement se lit le long du texte (à gauche = là où il commence)
        self._rot = bool(rotated)
        self._flip = bool(flipped)
        self._icon = icon if icon in ICON_KEYS else ""
        self._color = QColor(color)
        self._alert_color = None        # couleur imposée par l'alerte d'un capteur (None : la sienne)
        self.setStyleSheet(f"color: {color}; background: transparent;")

    def set_alert_color(self, color):
        # Icône et texte d'une autre couleur (rouge, transparent pour l'effacer) ; None : leur couleur
        c = None if color is None else QColor(color)
        if c != self._alert_color:
            self._alert_color = c
            self.update()

    def _metrics(self):
        fm = self.fontMetrics()
        h = fm.height()
        text = self.text()
        tw = fm.horizontalAdvance(text) if text else 0
        isz = int(round(h * 0.86)) if self._icon else 0
        gap = int(round(h * 0.32))
        group = isz + (gap if isz and tw else 0) + tw
        return h, tw, isz, gap, group

    def sizeHint(self) -> QSize:
        h, _tw, isz, _gap, group = self._metrics()
        m = self.contentsMargins()
        if self._rot:
            return QSize(max(h, isz) + m.left() + m.right(), group + m.top() + m.bottom())
        return QSize(group + m.left() + m.right(), max(h, isz) + m.top() + m.bottom())

    def minimumSizeHint(self) -> QSize:
        if self._rot:
            # Tourné, il prend la hauteur que le bloc lui donne (le texte se raccourcit au besoin)
            h = self.sizeHint().width()
            return QSize(h, h)
        return self.sizeHint()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        cr = QRectF(self.contentsRect())
        if self._rot:
            if self._flip:
                p.translate(cr.right() + 1, cr.top())
                p.rotate(90)
            else:
                p.translate(cr.left(), cr.bottom() + 1)
                p.rotate(-90)
            cr = QRectF(0, 0, cr.height(), cr.width())
        self._paint(p, cr)
        p.end()

    def _paint(self, p: QPainter, cr: QRectF):
        h, tw, isz, gap, group = self._metrics()
        text = self.text()
        if self._rot and tw and group > cr.width():
            # Tourné et plus long que le bord du bloc : le texte se raccourcit (…)
            fm = self.fontMetrics()
            text = fm.elidedText(text, Qt.ElideRight, max(0, int(cr.width() - (isz + gap if isz else 0))))
            tw = fm.horizontalAdvance(text)
            group = isz + (gap if isz and tw else 0) + tw
        col = self._color if self._alert_color is None else self._alert_color
        al = self.alignment()
        if al & Qt.AlignHCenter:
            x0 = cr.left() + (cr.width() - group) / 2.0
        elif al & Qt.AlignRight:
            x0 = cr.right() + 1 - group
        else:
            x0 = cr.left()
        cy = cr.top() + cr.height() / 2.0
        if isz:
            paint_icon(p, self._icon, QRectF(x0, cy - isz / 2.0, isz, isz), col)
        if tw:
            tx = x0 + (isz + gap if isz else 0)
            p.setFont(self.font())
            p.setPen(col)
            p.drawText(QRectF(tx, cr.top(), tw + 2, cr.height()), Qt.AlignLeft | Qt.AlignVCenter, text)


class RotLabel(QLabel):
    # Texte (une ou plusieurs lignes) qui peut se tourner d'un quart de tour, lu de bas en haut, ou de haut en bas
    # s'il est retourné : date ou bloc de texte « vertical ». Tourné, sa largeur est la hauteur de ses lignes et sa
    # hauteur la longueur du texte ; l'alignement garde son sens à l'écran (à droite = contre le bord droit,
    # en haut = contre le bord du haut), quel que soit le sens du texte
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._rot = False
        self._flip = False
        self._reserve: tuple = ()           # textes dont la place est gardée (set_reserve)
        self._reserve_cache = None

    def rotated(self) -> bool:
        return self._rot

    def set_rotated(self, on: bool):
        on = bool(on)
        if on != self._rot:
            self._rot = on
            # Tourné, sa hauteur ne dépend plus de sa largeur : elle ne se réduit pas au-dessous du texte
            self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum if on else QSizePolicy.Preferred)
            self.updateGeometry()
            self.update()

    def flipped(self) -> bool:
        return self._flip

    def set_flipped(self, on: bool):
        # Retourné : lu de haut en bas, le haut des lettres vers la droite (même taille)
        on = bool(on)
        if on != self._flip:
            self._flip = on
            self.update()

    def set_reserve(self, texts):
        # Textes que le label peut montrer (la date de chaque jour de l'année) : la place gardée est celle du plus
        # large, pour que le bloc ne change pas de taille d'un jour à l'autre
        texts = tuple(texts or ())
        if texts != self._reserve:
            self._reserve = texts
            self._reserve_cache = None
            self.updateGeometry()

    def _reserve_px(self) -> tuple[int, int]:
        # (largeur de la ligne la plus large, nombre de lignes le plus grand) des textes réservés, pour la police
        texts = self._reserve
        if not texts:
            return 0, 0
        key = self.font().key()
        cache = self._reserve_cache
        if cache and cache[0] == key:
            return cache[1]
        fm = self.fontMetrics()
        val = (max(fm.horizontalAdvance(line) for t in texts for line in t.split("\n")),
               max(t.count("\n") + 1 for t in texts))
        self._reserve_cache = (key, val)
        return val

    def _rot_size(self) -> QSize:
        fm = self.fontMetrics()
        lines = (self.text() or " ").split("\n")
        m = self.contentsMargins()
        rw, rn = self._reserve_px()
        return QSize(fm.lineSpacing() * max(len(lines), rn) + m.left() + m.right(),
                     max(max(fm.horizontalAdvance(x) for x in lines), rw) + 4 + m.top() + m.bottom())

    def _reserved(self, base: QSize) -> QSize:
        rw, _rn = self._reserve_px()
        if not rw:
            return base
        cur = max(self.fontMetrics().horizontalAdvance(x) for x in (self.text() or " ").split("\n"))
        return QSize(max(base.width(), base.width() - cur + rw), base.height())

    def sizeHint(self) -> QSize:
        return self._rot_size() if self._rot else self._reserved(super().sizeHint())

    def minimumSizeHint(self) -> QSize:
        return self._rot_size() if self._rot else self._reserved(super().minimumSizeHint())

    def hasHeightForWidth(self) -> bool:
        return False if self._rot else super().hasHeightForWidth()

    def heightForWidth(self, w: int) -> int:
        return -1 if self._rot else super().heightForWidth(w)

    def paintEvent(self, event):
        if not self._rot:
            super().paintEvent(event)
            return
        self.ensurePolished()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(self.font())
        p.setPen(self.palette().color(self.foregroundRole()))
        cr = self.contentsRect()
        al = self.alignment()
        # Alignement de l'étiquette à plat → dans le repère tourné (x le long du texte, y en travers)
        if self._flip:
            p.translate(cr.right() + 1, cr.top())
            p.rotate(90)
            along = Qt.AlignLeft if al & Qt.AlignTop else (Qt.AlignRight if al & Qt.AlignBottom else Qt.AlignHCenter)
            across = Qt.AlignTop if al & Qt.AlignRight else (Qt.AlignBottom if al & Qt.AlignLeft else Qt.AlignVCenter)
        else:
            p.translate(cr.left(), cr.bottom() + 1)
            p.rotate(-90)
            along = Qt.AlignLeft if al & Qt.AlignBottom else (Qt.AlignRight if al & Qt.AlignTop else Qt.AlignHCenter)
            across = Qt.AlignTop if al & Qt.AlignLeft else (Qt.AlignBottom if al & Qt.AlignRight else Qt.AlignVCenter)
        p.drawText(QRectF(0, 0, cr.height(), cr.width()), along | across, self.text())
        p.end()
