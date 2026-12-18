# Jauges à deux capteurs : un dessin par modèle, dans le cadre du dessin de la jauge. e1 et e2 sont les entrées des deux
# capteurs (fraction, texte, unité, titre, couleur, couleur des chiffres) ; chaque capteur garde sa couleur (couleur de
# la jauge, puis couleur du second capteur) et ses chiffres leur couleur « Valeur »
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath

from cekoverlay.ui.anim import ANIMATED_MODELS
from cekoverlay.ui.model_draw import arc as _arc
from cekoverlay.ui.model_draw import ctext, font, text, vu_ctext, vu_text
from cekoverlay.ui.model_draw import pen as _pen
from cekoverlay.ui.model_draw import pol as _pol

TRACK = QColor(255, 255, 255, 36)
DIAL_BG = QColor("#0E1320")
TICK = QColor("#8D99AE")


def _font(family: str, px: float, bold=True) -> QFont:
    return font(family, px, bold)        # gras par défaut : les valeurs des deux capteurs


def _text(p: QPainter, rect: QRectF, s: str, family: str, px: float, color, bold=True, align=Qt.AlignCenter):
    text(p, rect, s, family, px, color, bold, align)


def _ctext(p: QPainter, c: QPointF, s: str, family: str, px: float, color, bold=True):
    ctext(p, c, s, family, px, color, bold)


def _vu(p: QPainter, rect: QRectF, e: dict, family: str, px: float, color):
    # Valeur et unité d'un capteur : l'unité de sa couleur « Unités » (sinon celle des chiffres)
    vu_text(p, rect, e["text"], e["unit"], family, px, color, e.get("unit_color") or "", True)


def _vu_c(p: QPainter, c: QPointF, e: dict, family: str, px: float, color):
    vu_ctext(p, c, e["text"], e["unit"], family, px, color, e.get("unit_color") or "", True)


def _vc(e: dict, default) -> str:
    # Couleur des chiffres d'un capteur : sa couleur « Valeur » (donnée par la jauge)
    return e.get("value_color") or default


def _frac(e: dict) -> float:
    return max(0.004, min(1.0, float(e.get("fraction") or 0.0)))


def _legend(p: QPainter, rect: QRectF, e1: dict, e2: dict, family: str, px: float):
    # « ● GPU 62 °C   ● CPU 48 % » : le repère et le nom dans la couleur du capteur, le chiffre dans sa couleur
    # « Valeur »
    parts = [[("● " + (f"{e['title']} " if e.get("title") else ""), e["color"]),
              (e["text"] + (" " if e["unit"] else ""), _vc(e, e["color"])),
              (e["unit"], e.get("unit_color") or _vc(e, e["color"]))] for e in (e1, e2)]

    def width(size):
        fm = QFontMetricsF(_font(family, size))
        return sum(fm.horizontalAdvance(t) for part in parts for t, _c in part) + fm.horizontalAdvance("   ")
    # Titres longs : la légende est réduite pour tenir dans la largeur de la jauge
    total = width(px)
    if total > rect.width() > 0:
        px = max(1.0, px * rect.width() / total)
        total = width(px)
    if total > rect.width() > 0:
        # Police au plus petit et toujours trop large : les noms sont raccourcis (« … »), les chiffres restent
        fm = QFontMetricsF(_font(family, px))
        named = [part for part in parts if len(part[0][0]) > 2]
        over = (total - rect.width()) / max(1, len(named)) + 1        # l'excès partagé entre les noms présents
        for part in parts:
            name = part[0][0]
            if len(name) > 2:
                cut = fm.elidedText(name[2:].rstrip(), Qt.ElideRight,
                                    max(0.0, fm.horizontalAdvance(name[2:]) - over))
                part[0] = ("● " + (cut + " " if cut else ""), part[0][1])
        total = width(px)
    fm = QFontMetricsF(_font(family, px))
    sep = fm.horizontalAdvance("   ")
    x = rect.center().x() - total / 2
    for part in parts:
        for t, col in part:
            _text(p, QRectF(x, rect.top(), total + 10, rect.height()), t, family, px, col, True,
                  Qt.AlignLeft | Qt.AlignVCenter)
            x += fm.horizontalAdvance(t)
        x += sep


def _needle(p: QPainter, ctr: QPointF, length: float, deg: float, col, w: float):
    p.setPen(_pen(col, w))
    p.drawLine(ctr, _pol(ctr, length, deg))


def _half_dial(p: QPainter, r: QRectF, n_ticks: int):
    R = min(r.width() / 2 - r.width() * 0.06, r.height() * 0.62)
    ctr = QPointF(r.center().x(), r.top() + r.height() * 0.06 + R)
    p.setPen(_pen(TRACK, max(2.0, R * 0.045), Qt.FlatCap))
    p.setBrush(Qt.NoBrush)
    p.drawPath(_arc(ctr, R, -90, 90))
    for k in range(n_ticks):
        a = -90 + 180 * k / (n_ticks - 1)
        p.setPen(_pen(TICK, max(1.0, R * 0.018), Qt.FlatCap))
        p.drawLine(_pol(ctr, R * 0.84, a), _pol(ctr, R * 0.97, a))
    return ctr, R


def duo_needles(p, r, e1, e2, family):
    # Deux aiguilles sur un même cadran (même échelle)
    ctr, R = _half_dial(p, r, 9)
    _needle(p, ctr, R * 0.86, -90 + 180 * _frac(e1), e1["color"], max(2.0, R * 0.04))
    _needle(p, ctr, R * 0.70, -90 + 180 * _frac(e2), e2["color"], max(2.0, R * 0.04))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(ctr, R * 0.05, R * 0.05)
    _legend(p, QRectF(r.left(), ctr.y() + R * 0.08, r.width(), R * 0.24), e1, e2, family, R * 0.13)


def duo_rings(p, r, e1, e2, family):
    # Anneau extérieur et anneau intérieur ; les deux valeurs au centre
    ctr, R = r.center(), r.width() / 2 * 0.94
    for rad, e in ((0.90, e1), (0.68, e2)):
        p.setPen(_pen(TRACK, R * 0.11))
        p.setBrush(Qt.NoBrush)
        p.drawPath(_arc(ctr, R * rad, -135, 135))
        p.setPen(_pen(e["color"], R * 0.11))
        p.drawPath(_arc(ctr, R * rad, -135, -135 + 270 * _frac(e)))
    _vu_c(p, QPointF(ctr.x(), ctr.y() - R * 0.16), e1, family, R * 0.20, _vc(e1, e1["color"]))
    _vu_c(p, QPointF(ctr.x(), ctr.y() + R * 0.14), e2, family, R * 0.20, _vc(e2, e2["color"]))


def duo_face(p, r, e1, e2, family):
    # Face à face : un demi-cadran à gauche (capteur 1), un à droite (capteur 2)
    ctr, R = r.center(), r.width() / 2 * 0.92
    for a0, sgn, e in ((200, 1, e1), (160, -1, e2)):
        p.setPen(_pen(TRACK, R * 0.12, Qt.FlatCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(_arc(ctr, R * 0.90, a0, a0 + sgn * 140))
        p.setPen(_pen(e["color"], R * 0.12, Qt.FlatCap))
        p.drawPath(_arc(ctr, R * 0.90, a0, a0 + sgn * 140 * _frac(e)))
    p.setPen(_pen(QColor(255, 255, 255, 50), 1))
    p.drawLine(QPointF(ctr.x(), ctr.y() - R * 0.55), QPointF(ctr.x(), ctr.y() + R * 0.55))
    for sx, e in ((-1, e1), (1, e2)):
        rect = QRectF(ctr.x() + (-R * 0.70 if sx < 0 else R * 0.06), ctr.y() - R * 0.24, R * 0.64, R * 0.34)
        _text(p, rect, e["text"], family, R * 0.28, _vc(e, "#FFFFFF"))
        _text(p, rect.translated(0, R * 0.30), e["unit"], family, R * 0.13, e.get("unit_color") or TICK, False)
        if e.get("title"):
            _text(p, rect.translated(0, -R * 0.28), e["title"], family, R * 0.13, e["color"])


def duo_updown(p, r, e1, e2, family):
    # Haut et bas : un arc en haut (capteur 1), un arc en bas (capteur 2), chaque valeur dans sa moitié
    ctr, R = r.center(), r.width() / 2 * 0.92
    p.setBrush(Qt.NoBrush)
    for a0, a1, e in ((-80, 80, e1), (260, 100, e2)):
        p.setPen(_pen(TRACK, R * 0.11, Qt.FlatCap))
        p.drawPath(_arc(ctr, R * 0.90, a0, a1))
        p.setPen(_pen(e["color"], R * 0.11, Qt.FlatCap))
        p.drawPath(_arc(ctr, R * 0.90, a0, a0 + (a1 - a0) * _frac(e)))
    p.setPen(_pen(QColor(255, 255, 255, 50), 1))
    p.drawLine(QPointF(ctr.x() - R * 0.6, ctr.y()), QPointF(ctr.x() + R * 0.6, ctr.y()))
    _vu_c(p, QPointF(ctr.x(), ctr.y() - R * 0.30), e1, family, R * 0.24, _vc(e1, "#FFFFFF"))
    _vu_c(p, QPointF(ctr.x(), ctr.y() + R * 0.28), e2, family, R * 0.24, _vc(e2, "#FFFFFF"))
    if e1.get("title"):
        _ctext(p, QPointF(ctr.x(), ctr.y() - R * 0.58), e1["title"], family, R * 0.13, e1["color"])
    if e2.get("title"):
        _ctext(p, QPointF(ctr.x(), ctr.y() + R * 0.56), e2["title"], family, R * 0.13, e2["color"])


def duo_counter(p, r, e1, e2, family):
    # Aiguille et compteur : l'aiguille montre le capteur 1, le compteur du cadran le capteur 2
    ctr, R = _half_dial(p, r, 9)
    _needle(p, ctr, R * 0.86, -90 + 180 * _frac(e1), e1["color"], max(2.0, R * 0.04))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(ctr, R * 0.05, R * 0.05)
    box = QRectF(ctr.x() - R * 0.36, ctr.y() - R * 0.52, R * 0.72, R * 0.30)
    p.setPen(_pen(e2["color"], max(1.0, R * 0.015)))
    p.setBrush(DIAL_BG)
    p.drawRoundedRect(box, R * 0.04, R * 0.04)
    _vu(p, box, e2, family, R * 0.17, _vc(e2, e2["color"]))
    _vu(p, QRectF(r.left(), ctr.y() + R * 0.08, r.width(), R * 0.24), e1, family, R * 0.17,
          _vc(e1, e1["color"]))


def duo_level(p, r, e1, e2, family, t: float = 0.0):
    # Niveau et anneau : le liquide montre le capteur 1, l'anneau autour le capteur 2
    ctr, R = r.center(), r.width() / 2 * 0.94
    p.setPen(_pen(TRACK, R * 0.08))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(ctr, R * 0.93, R * 0.93)
    p.setPen(_pen(e2["color"], R * 0.08))
    p.drawPath(_arc(ctr, R * 0.93, 0, 360 * _frac(e2)))
    disc = QPainterPath()
    disc.addEllipse(ctr, R * 0.78, R * 0.78)
    p.setPen(Qt.NoPen)
    p.setBrush(DIAL_BG)
    p.drawPath(disc)
    p.save()
    p.setClipPath(disc)
    lvl = ctr.y() + R * 0.78 - 2 * R * 0.78 * _frac(e1)
    wave = QPainterPath(QPointF(ctr.x() - R, ctr.y() + R))
    for k in range(41):
        x = ctr.x() - R + 2 * R * k / 40
        wave.lineTo(x, lvl + math.sin(k * 0.5 + t * 3) * R * 0.035)
    wave.lineTo(ctr.x() + R, ctr.y() + R)
    col = QColor(e1["color"])
    col.setAlphaF(0.85)
    p.setBrush(col)
    p.drawPath(wave)
    p.restore()
    _vu_c(p, QPointF(ctr.x(), ctr.y() - R * 0.12), e1, family, R * 0.24, _vc(e1, "#FFFFFF"))
    _vu_c(p, QPointF(ctr.x(), ctr.y() + R * 0.20), e2, family, R * 0.16, _vc(e2, e2["color"]))


def duo_cross(p, r, e1, e2, family):
    # Aiguilles croisées : chacune part d'un coin du bas, sur sa propre échelle
    leg_h = r.height() * 0.16
    base = r.bottom() - leg_h - r.height() * 0.04
    rad = (base - r.top()) * 0.92
    left, right = r.center().x() - rad * 0.62, r.center().x() + rad * 0.62
    for pivot, a0, sgn, e in ((QPointF(left, base), 80, -1, e1), (QPointF(right, base), 280, 1, e2)):
        p.setPen(_pen(TRACK, max(2.0, rad * 0.025), Qt.FlatCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(_arc(pivot, rad, a0, a0 + sgn * 78))
        for k in range(5):
            a = a0 + sgn * 78 * k / 4
            p.setPen(_pen(e["color"], max(1.0, rad * 0.012), Qt.FlatCap))
            p.drawLine(_pol(pivot, rad * 0.93, a), _pol(pivot, rad * 1.05, a))
        _needle(p, pivot, rad * 0.96, a0 + sgn * 78 * _frac(e), e["color"], max(2.0, rad * 0.025))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(e["color"]))
        p.drawEllipse(pivot, rad * 0.04, rad * 0.04)
    _legend(p, QRectF(r.left(), r.bottom() - leg_h, r.width(), leg_h), e1, e2, family, r.height() * 0.07)


DUO_GAUGES = {"duo_needles": duo_needles, "duo_rings": duo_rings, "duo_face": duo_face, "duo_updown": duo_updown,
              "duo_counter": duo_counter, "duo_level": duo_level, "duo_cross": duo_cross}


def paint_duo_gauge(p: QPainter, style: str, r: QRectF, e1: dict, e2: dict | None, family: str, t: float = 0.0):
    # Sans second capteur choisi : le second capteur est dessiné vide, en gris
    e2 = e2 or {"fraction": 0.0, "text": "—", "unit": "", "title": "", "color": "#5E6A80"}
    fn = DUO_GAUGES[style]
    if style == "duo_level":
        fn(p, r, e1, e2, family, t)
    else:
        fn(p, r, e1, e2, family)


# Niveau et anneau : le liquide ondule (modèle animé, 10 images par seconde)
ANIMATED_MODELS["gauge"]["duo_level"] = 10
