# Modèles d'horloges dessinés : un dessin par modèle, dans le cadre de l'horloge. La couleur de l'horloge et la
# 2e couleur du modèle ; l'heure en 24 h ou 12 h et les secondes suivent les réglages ; la date, quand le modèle en
# écrit une, suit le format des réglages généraux (« Date dans l'horloge »)
import math
from datetime import datetime, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QRadialGradient

from cekoverlay.blocks import CLOCK_MODEL_COLORS
from cekoverlay.texts import format_overlay_date, tr
from cekoverlay.ui.anim import ANIMATED_MODELS
from cekoverlay.ui.model_draw import (
    C,
    arc,
    clamp,
    ctext,
    font,
    glow,
    glow_text,
    hashf,
    line,
    pen,
    pol,
    poly,
    sq,
    text,
)

DOTS = {
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    ":": ("0", "0", "1", "0", "1", "0", "0"),
}


class ClockCtx:
    # Ce qu'un modèle dessine : l'instant (avec sa fraction de seconde), l'heure montrée (24 h ou 12 h), les
    # secondes, la date (vide sans « Date dans l'horloge »), les couleurs, l'instant de l'animation
    def __init__(self, now: datetime, h12: bool, seconds: bool, date: str, col, col2, t: float, rise=6, sets=18):
        self.n = now
        self.h, self.m, self.s = now.hour, now.minute, now.second
        self.fr = now.microsecond / 1e6
        self.h12, self.seconds, self.date = h12, seconds, date
        self.col, self.col2, self.t = C(col), C(col2), t
        self.rise, self.sets = rise, sets

    @property
    def hh(self) -> int:
        return (self.h % 12 or 12) if self.h12 else self.h

    def hm(self, secs: bool | None = None) -> str:
        out = f"{self.hh:02d}:{self.m:02d}"
        return out + (f":{self.s:02d}" if (self.seconds if secs is None else secs) else "")

    def digits(self, secs: bool = True) -> str:
        return f"{self.hh:02d}{self.m:02d}" + (f"{self.s:02d}" if secs else "")


def text_path(s: str, family: str, px: float, c: QPointF, bold=False, align="c") -> QPainterPath:
    # Contour d'un texte centré sur c (« l » : c est son bord gauche, « r » : son bord droit)
    f = font(family, px, bold)
    fm = QFontMetricsF(f)
    w = fm.horizontalAdvance(s)
    x = c.x() - (w / 2 if align == "c" else 0 if align == "l" else w)
    path = QPainterPath()
    path.addText(QPointF(x, c.y() + (fm.ascent() - fm.descent()) / 2), f, s)
    return path


def _brackets(p: QPainter, rect: QRectF, col, k: float, w: float):
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(col, w, Qt.FlatCap, Qt.MiterJoin))
    for sx, sy, q in ((1, 1, rect.topLeft()), (-1, 1, rect.topRight()), (-1, -1, rect.bottomRight()),
                      (1, -1, rect.bottomLeft())):
        p.drawPath(poly([(q.x() + sx * k, q.y()), (q.x(), q.y()), (q.x(), q.y() + sy * k)], False))


def _sword(ctr, length, width, deg, tail=0.0):
    return poly([pol(ctr, length, deg), pol(pol(ctr, length * 0.82, deg), width, deg + 90),
                 pol(pol(ctr, -tail, deg), width * 0.8, deg + 90), pol(pol(ctr, -tail, deg), width * 0.8, deg - 90),
                 pol(pol(ctr, length * 0.82, deg), width, deg - 90)])


def m_neon_sign(p, r, c: ClockCtx):
    # Chiffres en tubes, secondes et soulignement dans la 2e couleur, léger grésillement
    H = r.height()
    flick = 1.0 if hashf(int(c.t * 11), 5) > 0.07 else 0.45
    ctr = QPointF(r.center().x() - (H * 0.14 if c.seconds else 0), r.center().y() - H * 0.06)
    path = text_path(c.hm(False), "Audiowide", H * 0.50, ctr)
    glow(p, path, C(c.col, flick), H * 0.016, H * 0.05, 1.3, core=C(c.col.lighter(170).name(), flick), layers=3)
    b = path.boundingRect()
    right = b.right()
    if c.seconds:
        sec = text_path(f"{c.s:02d}", "Audiowide", H * 0.20, QPointF(b.right() + H * 0.20, b.bottom() - H * 0.10))
        glow(p, sec, c.col2, H * 0.010, H * 0.035, 1.2, core=c.col2.lighter(170), layers=3)
        right = sec.boundingRect().right()
    y = b.bottom() + H * 0.12
    glow(p, line(QPointF(b.left(), y), QPointF(right, y)), c.col2, H * 0.016, H * 0.045, 1.2,
         core=c.col2.lighter(170), layers=3)


def m_dot_matrix(p, r, c: ClockCtx):
    # Chiffres en points lumineux, points éteints visibles ; les deux-points clignotent
    s_txt = c.hm()
    cols = sum(len(DOTS[ch][0]) + 1 for ch in s_txt) - 1
    cell = min(r.width() * 0.94 / cols, r.height() * 0.86 / 7)
    x = r.center().x() - cols * cell / 2
    y0 = r.center().y() - 3.5 * cell
    p.setPen(Qt.NoPen)
    off = c.col.darker(700)
    for ch in s_txt:
        rows = DOTS[ch]
        for j, row in enumerate(rows):
            for i, bit in enumerate(row):
                q = QPointF(x + (i + 0.5) * cell, y0 + (j + 0.5) * cell)
                on = bit == "1" and (ch != ":" or c.fr < 0.5)
                if on:
                    p.setBrush(C(c.col, 0.28))
                    p.drawEllipse(q, cell * 0.62, cell * 0.62)
                p.setBrush(c.col if on else off)
                p.drawEllipse(q, cell * 0.38, cell * 0.38)
        x += (len(rows[0]) + 1) * cell


def _flap(p, rect, new: str, old: str, k: float, col, face):
    # Une palette : le nouveau chiffre ; pendant la bascule, la moitié haute de l'ancien qui se rabat
    lg = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    lg.setColorAt(0, face.lighter(150))
    lg.setColorAt(0.5, face)
    lg.setColorAt(0.5001, face.lighter(120))
    lg.setColorAt(1, face.darker(150))
    p.setPen(Qt.NoPen)
    p.setBrush(lg)
    rad = rect.width() * 0.10
    p.drawRoundedRect(rect, rad, rad)
    drawn = QRectF(rect.left(), rect.top() + rect.height() * 0.07, rect.width(), rect.height())
    text(p, drawn, new, "Teko", rect.height(), col, True)
    mid = rect.center().y()
    if old != new and k < 1.0:
        p.save()
        p.setClipRect(QRectF(rect.left(), rect.top(), rect.width(), rect.height() / 2))
        p.translate(0, mid)
        p.scale(1, max(0.02, 1 - k))
        p.translate(0, -mid)
        p.setBrush(face.lighter(130))
        p.drawRoundedRect(rect, rad, rad)
        text(p, drawn, old, "Teko", rect.height(), col, True)
        p.restore()
    p.setPen(pen("#05060A", max(1.5, rect.height() * 0.025), Qt.FlatCap))
    p.drawLine(QPointF(rect.left(), mid), QPointF(rect.right(), mid))


def m_flaps(p, r, c: ClockCtx):
    # Palettes qui basculent à chaque changement, comme un afficheur de gare
    prev = c.n - timedelta(seconds=1)
    old_ctx = ClockCtx(prev, c.h12, True, "", c.col, c.col2, c.t)
    secs = c.seconds
    new, old = c.digits(secs), old_ctx.digits(secs)
    u = min(r.width() / (5.2 if secs else 4.0), r.height() / 1.45)
    w, hh, sw, sh = 0.80 * u, 1.25 * u, 0.42 * u, 0.64 * u
    total = 4 * w + 2 * 0.07 * u + 0.26 * u + ((0.22 * u + 2 * sw + 0.05 * u) if secs else 0)
    x = r.center().x() - total / 2
    y = r.center().y() - hh / 2
    k = c.fr / 0.30 if c.t else 1.0        # animations coupées : la bascule est finie, jamais figée à mi-course
    for i in range(4):
        _flap(p, QRectF(x, y, w, hh), new[i], old[i], k, c.col, c.col2)
        x += w + (0.26 * u if i == 1 else 0.07 * u)
    if secs:
        x += 0.15 * u
        for i in (4, 5):
            _flap(p, QRectF(x, y + hh - sh, sw, sh), new[i], old[i], k, c.col, c.col2)
            x += sw + 0.05 * u


def m_cockpit_watch(p, r, c: ClockCtx):
    # Cadran noir vissé, gros index blancs, petit cadran des secondes à 6 h
    side = min(r.width(), r.height()) * 0.96
    plate = QRectF(r.center().x() - side / 2, r.center().y() - side / 2, side, side)
    lg = QLinearGradient(plate.topLeft(), plate.bottomRight())
    lg.setColorAt(0, C("#3B4048"))
    lg.setColorAt(1, C("#1A1D22"))
    p.setPen(pen("#0A0B0D", 1))
    p.setBrush(lg)
    p.drawRoundedRect(plate, side * 0.10, side * 0.10)
    for k, (sx, sy) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        q = QPointF(plate.left() + side * (0.085 + 0.83 * sx), plate.top() + side * (0.085 + 0.83 * sy))
        p.setPen(pen("#0A0B0D", 1))
        p.setBrush(C("#8A9099"))
        p.drawEllipse(q, side * 0.035, side * 0.035)
        p.setPen(pen("#22252A", max(1.0, side * 0.01), Qt.FlatCap))
        p.drawLine(pol(q, side * 0.03, 30 + 50 * k), pol(q, side * 0.03, 210 + 50 * k))
    ctr, R = plate.center(), side * 0.44
    p.setPen(pen("#5A6069", side * 0.02))
    p.setBrush(C("#07080A"))
    p.drawEllipse(ctr, R, R)
    for k in range(60):
        major = k % 5 == 0
        p.setPen(pen(c.col, R * (0.045 if major else 0.014), Qt.FlatCap))
        p.drawLine(pol(ctr, R * 0.93, k * 6), pol(ctr, R * (0.78 if major else 0.86), k * 6))
    for txt, a in (("12", 0), ("3", 90), ("9", 270)):
        ctext(p, pol(ctr, R * 0.58, a), txt, "Saira Condensed", R * 0.30, c.col, True)
    p.setPen(Qt.NoPen)
    p.setBrush(c.col2)
    p.drawPath(poly([pol(ctr, R * 0.94, -4), pol(ctr, R * 0.94, 4), pol(ctr, R * 0.80, 0)]))
    sub = QPointF(ctr.x(), ctr.y() + R * 0.46)
    p.setPen(pen("#8A9099", 1))
    p.setBrush(C("#101216"))
    p.drawEllipse(sub, R * 0.26, R * 0.26)
    p.setPen(pen(c.col, 1, Qt.FlatCap))
    for k in range(12):
        p.drawLine(pol(sub, R * 0.24, k * 30), pol(sub, R * 0.19, k * 30))
    p.setPen(pen(c.col2, max(1.0, R * 0.02)))
    p.drawLine(sub, pol(sub, R * 0.22, (c.s + c.fr) * 6))
    p.setPen(pen("#000000", 0.8))
    p.setBrush(c.col)
    p.drawPath(_sword(ctr, R * 0.50, R * 0.06, (c.h % 12 + c.m / 60) * 30, R * 0.10))
    p.drawPath(_sword(ctr, R * 0.82, R * 0.045, (c.m + c.s / 60) * 6, R * 0.10))
    p.setBrush(C("#8A9099"))
    p.drawEllipse(ctr, R * 0.05, R * 0.05)


def m_rings(p, r, c: ClockCtx):
    # Trois anneaux lumineux : secondes, minutes, heures ; l'heure au centre
    ctr, R = sq(r, 2)
    for rad, frac, col in ((0.94, (c.s + c.fr) / 60, c.col2), (0.80, (c.m + c.s / 60) / 60, c.col),
                           (0.66, (c.h % 12 + c.m / 60) / 12, C("#FCEE0A"))):
        p.setPen(pen(C(col, 0.14), R * 0.085, Qt.FlatCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(ctr, R * rad, R * rad)
        if frac > 0.002:
            glow(p, arc(ctr, R * rad, 0, 360 * frac), col, R * 0.07, R * 0.06, 1.1, layers=3)
        p.setPen(Qt.NoPen)
        p.setBrush(C("#FFFFFF"))
        p.drawEllipse(pol(ctr, R * rad, 360 * frac), R * 0.035, R * 0.035)
    glow_text(p, QPointF(ctr.x(), ctr.y() - R * 0.03), c.hm(False), "Orbitron", R * 0.30, "#FFFFFF", c.col2,
              R * 0.04)
    ctext(p, QPointF(ctr.x(), ctr.y() + R * 0.26), f"{c.s:02d}", "Orbitron", R * 0.16, c.col2)


def m_solar_system(p, r, c: ClockCtx):
    # Trois planètes tournent autour d'un soleil : heures, minutes, secondes
    H = r.height()
    k = H / 140
    p.setPen(Qt.NoPen)
    for j in range(30):
        q = QPointF(r.left() + hashf(j, 1) * r.width(), r.top() + hashf(j, 2) * r.height())
        p.setBrush(C("#FFFFFF", 0.15 + 0.4 * hashf(j, 3) * (0.6 + 0.4 * math.sin(c.t * 2 + j))))
        p.drawEllipse(q, 0.8, 0.8)
    R = H / 2 - 4 * k
    ctr = QPointF(r.left() + 6 * k + R, r.center().y())
    rg = QRadialGradient(ctr, R * 0.30)
    for t, col in ((0, C("#FFFFFF")), (0.35, C("#FFE08A")), (0.6, C("#FF9D2E", 0.5)), (1, C("#FF9D2E", 0))):
        rg.setColorAt(t, col)
    p.setBrush(rg)
    p.drawEllipse(ctr, R * 0.30, R * 0.30)
    for rad, ang, size, col, lab in ((0.46, (c.h % 12 + c.m / 60) * 30, 0.085, c.col2, "H"),
                                     (0.72, (c.m + c.s / 60) * 6, 0.065, c.col, "M"),
                                     (0.95, (c.s + c.fr) * 6, 0.035, C("#FFFFFF"), "")):
        p.setPen(pen(C("#FFFFFF", 0.18), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(ctr, R * rad, R * rad)
        q = pol(ctr, R * rad, ang)
        g = QRadialGradient(QPointF(q.x() - R * size * 0.3, q.y() - R * size * 0.3), R * size * 1.4)
        g.setColorAt(0, col.lighter(150))
        g.setColorAt(1, col.darker(250))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(q, R * size, R * size)
        if lab:
            ctext(p, q, lab, "Orbitron", R * size * 1.1, C("#0A0D14"), True)
    x = ctr.x() + R + 12 * k
    glow_text(p, QPointF(x, r.center().y() - (8 * k if c.date or c.seconds else 0)), c.hm(False), "Orbitron",
              H * 0.26, "#FFFFFF", c.col, 4 * k, left=True)
    foot = " · ".join(x_ for x_ in ((f"{c.s:02d} s" if c.seconds else ""), c.date) if x_)
    if foot:
        # Secondes et date sur une ligne : la police se réduit pour tenir jusqu'au bord droit
        room, px = max(1.0, r.right() - x), 10 * k
        wide = QFontMetricsF(font("Orbitron", px)).horizontalAdvance(foot)
        if wide > room:
            px *= room / wide
        text(p, QRectF(x, r.center().y() + H * 0.12, room, 18 * k), foot, "Orbitron", px, c.col,
             align=Qt.AlignLeft | Qt.AlignVCenter)


def m_heading_tape(p, r, c: ClockCtx):
    # Les minutes défilent sous un repère, comme un ruban de cap ; l'heure encadrée au-dessus
    H = r.height()
    k = H / 140
    col = c.col
    cx = r.center().x()
    ty = r.top() + H * 0.70
    ppm = (r.width() - 24 * k) / 34.0
    cur = c.h * 60 + c.m + (c.s + c.fr) / 60
    p.save()
    p.setClipRect(r.adjusted(8 * k, 0, -8 * k, 0))
    p.setPen(pen(col, 1.2 * k, Qt.FlatCap))
    p.drawLine(QPointF(r.left(), ty), QPointF(r.right(), ty))
    first = int(cur) - 18
    for j in range(first, first + 38):
        x = cx + (j - cur) * ppm
        major = j % 5 == 0
        p.setPen(pen(col, (1.4 if major else 1.0) * k, Qt.FlatCap))
        p.drawLine(QPointF(x, ty), QPointF(x, ty - (12 if major else 6) * k))
        if major:
            hh = (j // 60) % 24
            if c.h12:
                hh = hh % 12 or 12
            text(p, QRectF(x - 30 * k, ty + 3 * k, 60 * k, 16 * k), f"{hh:02d}:{j % 60:02d}", "Share Tech Mono",
                 11 * k, C(col, 0.8))
    p.restore()
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawPath(poly([(cx, ty - 14 * k), (cx - 6 * k, ty - 24 * k), (cx + 6 * k, ty - 24 * k)]))
    box = QRectF(cx - r.width() * 0.28, r.top() + 10 * k, r.width() * 0.56, H * 0.36)
    p.setPen(pen(col, 1.5 * k))
    p.setBrush(col.darker(900))
    p.drawRect(box)
    glow_text(p, box.center(), c.hm(), "Share Tech Mono", box.height() * 0.70, "#EFFFF4", col, 3 * k)
    _brackets(p, r.adjusted(4 * k, 4 * k, -4 * k, -4 * k), C(col, 0.7), 10 * k, 1.2 * k)


def m_rollers(p, r, c: ClockCtx):
    # Compteur à tambours : les chiffres roulent vers le haut en changeant ; secondes dans la 2e couleur
    nxt = ClockCtx(c.n + timedelta(seconds=1), c.h12, True, "", c.col, c.col2, c.t)
    secs = c.seconds
    cur, new = c.digits(secs), nxt.digits(secs)
    nd = len(cur)
    u = min(r.width() * 0.86 / (nd * 0.62 + nd * 0.03 + 0.56), r.height() * 0.80)
    w, hh, gap = u * 0.62, u, u * 0.28
    total = nd * w + (nd - 1) * u * 0.03 + (2 if secs else 1) * gap
    x = r.center().x() - total / 2
    y = r.center().y() - hh / 2
    frame = QRectF(x - u * 0.12, y - u * 0.12, total + u * 0.24, hh + u * 0.24)
    lg = QLinearGradient(frame.topLeft(), frame.bottomLeft())
    lg.setColorAt(0, C("#C9CED6"))
    lg.setColorAt(0.5, C("#6B7280"))
    lg.setColorAt(1, C("#A7ADB8"))
    p.setPen(pen("#2A2D33", 1))
    p.setBrush(lg)
    p.drawRoundedRect(frame, u * 0.1, u * 0.1)
    roll = clamp((c.fr - 0.62) / 0.38) if c.t else 0.0     # animations coupées : la seconde actuelle, à l'arrêt
    roll = roll * roll * (3 - 2 * roll)
    for i in range(nd):
        cell = QRectF(x, y, w, hh)
        p.setPen(Qt.NoPen)
        p.setBrush(C("#0B0C0E"))
        p.drawRect(cell)
        p.save()
        p.setClipRect(cell)
        off = roll * hh if cur[i] != new[i] else 0
        col = c.col if i < 4 else c.col2
        text(p, cell.translated(0, -off + hh * 0.05), cur[i], "Saira Condensed", hh * 0.92, col, True)
        if off:
            text(p, cell.translated(0, hh - off + hh * 0.05), new[i], "Saira Condensed", hh * 0.92, col, True)
        sh = QLinearGradient(cell.topLeft(), cell.bottomLeft())
        for t, a in ((0, 0.85), (0.28, 0.0), (0.72, 0.0), (1, 0.85)):
            sh.setColorAt(t, C("#000000", a))
        p.fillRect(cell, sh)
        p.restore()
        x += w + u * 0.03 + (gap if i in (1, 3) else 0)


def m_poster(p, r, c: ClockCtx):
    # Heures pleines, minutes en contour doré, date espacée, trait des secondes
    H = r.height()
    k = H / 140
    cx = r.center().x()
    cy = r.top() + H * (0.40 if c.date else 0.46)
    hp = text_path(f"{c.hh:02d}", "Teko", H * 0.80, QPointF(cx - 7 * k, cy), True, align="r")
    mp = text_path(f"{c.m:02d}", "Teko", H * 0.80, QPointF(cx + 11 * k, cy), False, align="l")
    p.setPen(Qt.NoPen)
    p.setBrush(c.col)
    p.drawPath(hp)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(c.col2, 1.6 * k, join=Qt.MiterJoin))
    p.drawPath(mp)
    p.setPen(pen(C(c.col2, 0.9), 1.2 * k, Qt.FlatCap))
    p.drawLine(QPointF(cx + 2 * k, cy - H * 0.28), QPointF(cx + 2 * k, cy + H * 0.28))
    y = r.bottom() - H * 0.19
    if c.date:
        text(p, QRectF(r.left(), y, r.width(), 16 * k), c.date, "Josefin Sans", 12 * k, C(c.col, 0.85))
    w = r.width() * 0.5
    yl = y + 22 * k if c.date else r.bottom() - H * 0.08
    p.setPen(pen(C(c.col2, 0.25), 2 * k, Qt.FlatCap))
    p.drawLine(QPointF(cx - w / 2, yl), QPointF(cx + w / 2, yl))
    p.setPen(pen(c.col2, 2 * k, Qt.FlatCap))
    p.drawLine(QPointF(cx - w / 2, yl), QPointF(cx - w / 2 + w * (c.s + c.fr) / 60, yl))


def m_day_night(p, r, c: ClockCtx):
    # Le soleil (ou la lune) suit sa course au-dessus de l'horizon, entre le lever et le coucher choisis
    H = r.height()
    k = H / 140
    hour = c.h + c.m / 60 + c.s / 3600
    rise, sets = c.rise, max(c.rise + 1, c.sets)
    day = rise <= hour < sets
    if day:
        u = (hour - rise) / (sets - rise)
    else:
        night = 24 - (sets - rise)
        u = ((hour - sets) % 24) / night
    base_y = r.top() + H * 0.66
    Rr = min(r.width() * 0.42, H * 0.50)
    ctr = QPointF(r.center().x(), base_y)
    dome = QPainterPath()
    dome.moveTo(ctr.x() - Rr, base_y)
    dome.arcTo(QRectF(ctr.x() - Rr, base_y - Rr, 2 * Rr, 2 * Rr), 180, -180)
    dome.closeSubpath()
    lg = QLinearGradient(0, base_y - Rr, 0, base_y)
    if day:
        lg.setColorAt(0, c.col2.darker(160))
        lg.setColorAt(1, c.col2.lighter(150))
    else:
        lg.setColorAt(0, C("#050816"))
        lg.setColorAt(1, C("#1D2756"))
    p.setPen(Qt.NoPen)
    p.setBrush(lg)
    p.drawPath(dome)
    p.save()
    p.setClipPath(dome)
    if not day:
        for j in range(30):
            q = QPointF(ctr.x() - Rr + hashf(j, 1) * 2 * Rr, base_y - hashf(j, 2) * Rr)
            p.setBrush(C("#FFFFFF", 0.3 + 0.6 * hashf(j, 3) * (0.6 + 0.4 * math.sin(c.t * 2 + j))))
            p.drawEllipse(q, 0.9, 0.9)
    q = pol(ctr, Rr * 0.78, -90 + 180 * u)
    dash = pen(C("#FFFFFF", 0.35), 1, Qt.FlatCap)
    dash.setDashPattern([2, 4])
    p.setPen(dash)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(ctr, Rr * 0.78, Rr * 0.78)
    p.setPen(Qt.NoPen)
    if day:
        rg = QRadialGradient(q, Rr * 0.26)
        for t, col in ((0, C("#FFFFFF")), (0.4, c.col), (1, C(c.col, 0))):
            rg.setColorAt(t, col)
        p.setBrush(rg)
        p.drawEllipse(q, Rr * 0.26, Rr * 0.26)
    else:
        p.setBrush(C("#F1F5F9", 0.18))
        p.drawEllipse(q, Rr * 0.17, Rr * 0.17)
        moon = QPainterPath()
        moon.addEllipse(q, Rr * 0.11, Rr * 0.11)
        cut = QPainterPath()
        cut.addEllipse(QPointF(q.x() + Rr * 0.06, q.y() - Rr * 0.03), Rr * 0.10, Rr * 0.10)
        p.setBrush(C("#F1F5F9"))
        p.drawPath(moon.subtracted(cut))
    p.restore()
    p.setPen(pen(C("#F1F5F9", 0.8), 1.4 * k, Qt.FlatCap))
    p.drawLine(QPointF(ctr.x() - Rr - 10 * k, base_y), QPointF(ctr.x() + Rr + 10 * k, base_y))
    mid = (rise + sets) / 2 if day else ((sets + (24 - (sets - rise)) / 2) % 24)
    labs = (rise, mid, sets) if day else (sets, mid, rise)
    for hv, a in zip(labs, (-90, 0, 90)):
        q2 = pol(ctr, Rr + 13 * k, a)
        ctext(p, QPointF(q2.x(), min(q2.y(), base_y - 8 * k)), f"{int(hv) % 24} h", "Josefin Sans", 10 * k,
              C("#F1F5F9", 0.7))
    ctext(p, QPointF(ctr.x(), base_y + H * 0.17), c.hm(), "Josefin Sans", H * 0.22, "#F1F5F9")


def m_mission(p, r, c: ClockCtx):
    # Chrono de mission : étiquette T+, barre de 60 secondes, jour et semaine
    H = r.height()
    k = H / 140
    box = r.adjusted(8 * k, 6 * k, -8 * k, -6 * k)
    _brackets(p, box, c.col, 11 * k, 1.5 * k)
    text(p, QRectF(box.left() + 10 * k, box.top() + 5 * k, box.width() * 0.6, 15 * k), tr("clock_local"),
         "Saira Stencil One", 10 * k, c.col, align=Qt.AlignLeft | Qt.AlignVCenter)
    p.setPen(Qt.NoPen)
    p.setBrush(c.col2 if c.fr < 0.5 else c.col2.darker(300))
    p.drawEllipse(QPointF(box.right() - 14 * k, box.top() + 12 * k), 4 * k, 4 * k)
    tag = QRectF(box.left() + 10 * k, r.center().y() - H * 0.17, H * 0.30, H * 0.26)
    p.setBrush(c.col)
    p.drawRect(tag)
    text(p, tag, "T+", "Saira Stencil One", H * 0.17, c.col.darker(800))
    glow_text(p, QPointF(tag.right() + 10 * k, tag.center().y()), c.hm(), "Share Tech Mono",
              H * (0.30 if c.seconds else 0.36), c.col.lighter(160), c.col, 4 * k, left=True)
    y = box.bottom() - H * 0.24
    w = (box.width() - 20 * k) / 60
    for j in range(60):
        lit = j < c.s or (j == c.s and c.fr > 0.5)
        p.setBrush(c.col if lit else c.col.darker(450))
        p.drawRect(QRectF(box.left() + 10 * k + j * w, y - (4 * k if j % 5 == 0 else 0), max(1.0, w - 1.5),
                          (8 + (4 if j % 5 == 0 else 0)) * k))
    foot = QRectF(box.left() + 10 * k, box.bottom() - 18 * k, box.width() - 20 * k, 14 * k)
    text(p, foot, c.date or f"{tr('clock_day')} {c.n.timetuple().tm_yday:03d}", "Share Tech Mono", 10 * k,
         C(c.col, 0.8), align=Qt.AlignLeft | Qt.AlignVCenter)
    text(p, foot, f"{tr('clock_week')} {c.n.isocalendar()[1]:02d}", "Share Tech Mono", 10 * k, C(c.col, 0.8),
         align=Qt.AlignRight | Qt.AlignVCenter)


MODEL_CLOCKS = {"neon_sign": m_neon_sign, "dot_matrix": m_dot_matrix, "flaps": m_flaps,
                "cockpit_watch": m_cockpit_watch, "rings": m_rings, "solar_system": m_solar_system,
                "heading_tape": m_heading_tape, "rollers": m_rollers, "poster": m_poster, "day_night": m_day_night,
                "mission": m_mission}

# Taille d'une horloge dessinée, en hauteurs de ligne de sa police (largeur, hauteur)
CLOCK_MODEL_SIZES = {"cockpit_watch": (2.5, 2.5), "rings": (2.5, 2.5)}
CLOCK_MODEL_DEFAULT_SIZE = (4.5, 2.3)

# Toutes bougent au moins à chaque seconde (secondes, aiguilles) : la minuterie commune les redessine
ANIMATED_MODELS["clock"].update({"neon_sign": 10, "dot_matrix": 4, "flaps": 15, "cockpit_watch": 5, "rings": 10,
                                 "solar_system": 10, "heading_tape": 5, "rollers": 15, "poster": 5, "day_night": 5,
                                 "mission": 4})


def paint_model_clock(p: QPainter, style: str, r: QRectF, c: ClockCtx):
    p.save()
    try:
        MODEL_CLOCKS[style](p, r, c)
    finally:
        p.restore()


def clock_ctx(cfg: dict, now: datetime, text_now: str, t: float, date_fmt: str) -> ClockCtx:
    # L'instant montré, en 24 h ou 12 h selon le texte de l'horloge (« AM » / « PM »), et la date si demandée
    h12 = "AM" in text_now or "PM" in text_now
    date = format_overlay_date(now, True, date_fmt) if cfg.get("date_in_clock", True) else ""
    c1, c2 = CLOCK_MODEL_COLORS.get(cfg.get("style", ""), ("#FFFFFF", "#FFFFFF"))
    return ClockCtx(now, h12, bool(cfg.get("show_seconds")), date, cfg.get("font_color") or c1,
                    cfg.get("color2") or c2 or c1, t, int(cfg.get("sunrise", 6)), int(cfg.get("sunset", 18)))
