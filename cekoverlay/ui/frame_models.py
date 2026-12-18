# Cadres dessinés : un dessin par forme, autour du bloc (rect : le rectangle du cadre). La couleur du cadre et la
# 2e couleur du modèle ; le contenu du bloc reste le sien. Quatre formes ont une place pour le titre (languette,
# bandeau, barre de titre, étiquette) : elles la dessinent autour du titre du bloc (c.title)
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QConicalGradient,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QTransform,
)

from cekoverlay.blocks import FRAME_MODEL_COLORS
from cekoverlay.ui.anim import ANIMATED_MODELS
from cekoverlay.ui.model_draw import C, along, glow, hashf, hatch, pen, pol, poly, rrect, scanlines

GLITCH_PINK = "#FF2A6D"
HOLO_LIGHT = "#D6F1FF"


class FrameCtx:
    def __init__(self, col, col2, s: float, t: float, title: QRectF | None):
        self.col, self.col2, self.s, self.t, self.title = C(col), C(col2), s, t, title


def cut_rect(r: QRectF, k: float, corners=(True, True, True, True)) -> list:
    # Points d'un rectangle à coins coupés (haut gauche, haut droit, bas droit, bas gauche)
    x0, y0, x1, y1 = r.left(), r.top(), r.right(), r.bottom()
    pts = []
    pts += [(x0, y0 + k), (x0 + k, y0)] if corners[0] else [(x0, y0)]
    pts += [(x1 - k, y0), (x1, y0 + k)] if corners[1] else [(x1, y0)]
    pts += [(x1, y1 - k), (x1 - k, y1)] if corners[2] else [(x1, y1)]
    pts += [(x0 + k, y1), (x0, y1 - k)] if corners[3] else [(x0, y1)]
    return [QPointF(*q) for q in pts]


def _hexagon(q, rad, rot=0.0):
    return poly([pol(q, rad, rot + k * 60) for k in range(6)])


def f_neon_sign(p, R, c):
    # Double tube lumineux : la couleur dehors, la 2e couleur dedans, qui grésille
    k = c.s
    glow(p, rrect(R, 14 * k), c.col, 2.6 * k, 9 * k, 1.3, core=c.col.lighter(180), layers=3)
    flick = 1.0 if hashf(int(c.t * 10), 4) > 0.10 else 0.35
    glow(p, rrect(R.adjusted(7 * k, 7 * k, -7 * k, -7 * k), 9 * k), C(c.col2, flick), 1.4 * k, 5 * k, 1.1, layers=2)


def f_circuit(p, R, c):
    # Pistes et pastilles qui sortent du cadre, impulsions qui circulent
    k = c.s
    col = c.col
    L, T, Rg, B, cy = R.left(), R.top(), R.right(), R.bottom(), R.center().y()
    p.setPen(pen(col, 1.4 * k, Qt.FlatCap, Qt.MiterJoin))
    p.setBrush(C(col, 0.04))
    p.drawPath(poly(cut_rect(R, 9 * k)))
    w = R.width()
    traces = [[(L + 0.12 * w, T), (L + 0.12 * w + 8 * k, T - 9 * k), (L + 0.36 * w, T - 9 * k)],
              [(Rg - 0.30 * w, T), (Rg - 0.30 * w + 8 * k, T - 9 * k), (Rg - 0.08 * w, T - 9 * k)],
              [(L + 0.24 * w, B), (L + 0.24 * w - 8 * k, B + 9 * k), (L + 0.05 * w, B + 9 * k)],
              [(Rg - 0.14 * w, B), (Rg - 0.14 * w - 8 * k, B + 9 * k), (Rg - 0.40 * w, B + 9 * k)],
              [(L, cy - 14 * k), (L - 10 * k, cy - 4 * k), (L - 10 * k, cy + 26 * k)],
              [(Rg, cy + 14 * k), (Rg + 10 * k, cy + 4 * k), (Rg + 10 * k, cy - 28 * k)]]
    for j, tr_ in enumerate(traces):
        pts = [QPointF(*q) for q in tr_]
        glow(p, poly(pts, False), col, 1.3 * k, 3 * k, 0.9, cap=Qt.FlatCap, layers=2)
        p.setPen(pen(col, 1.3 * k))
        p.setBrush(C("#06140F"))
        p.drawEllipse(pts[-1], 3.2 * k, 3.2 * k)
        u = (c.t * 0.7 + j * 0.29) % 1.6
        if u < 1:
            p.setPen(Qt.NoPen)
            p.setBrush(C("#FFFFFF"))
            p.drawEllipse(along(pts, 0, max(0.01, u), False).currentPosition(), 2 * k, 2 * k)
    for q in cut_rect(R, 9 * k)[::2]:
        p.fillRect(QRectF(q.x() - 2 * k, q.y() - 2 * k, 4 * k, 4 * k), col)


def f_fighter_hud(p, R, c):
    # Équerres de coin, graduations en haut et en bas, chevrons sur les côtés, repère au milieu du haut
    k = c.s
    col = c.col
    for sx, sy, q in ((1, 1, R.topLeft()), (-1, 1, R.topRight()), (-1, -1, R.bottomRight()), (1, -1, R.bottomLeft())):
        glow(p, poly([(q.x() + sx * 26 * k, q.y()), (q.x(), q.y()), (q.x(), q.y() + sy * 20 * k)], False), col,
             1.8 * k, 3 * k, cap=Qt.FlatCap, layers=2)
    x, j = R.left() + 34 * k, 0
    p.setPen(pen(C(col, 0.85), 1.1 * k, Qt.FlatCap))
    while x < R.right() - 33 * k:
        ln = (7 if j % 5 == 0 else 3.5) * k
        p.drawLine(QPointF(x, R.top()), QPointF(x, R.top() + ln))
        p.drawLine(QPointF(x, R.bottom()), QPointF(x, R.bottom() - ln))
        x += 7 * k
        j += 1
    cy = R.center().y()
    p.setBrush(Qt.NoBrush)
    for sx, x0 in ((1, R.left()), (-1, R.right())):
        p.setPen(pen(col, 1.6 * k, Qt.FlatCap, Qt.MiterJoin))
        p.drawPath(poly([(x0 + sx * 7 * k, cy - 9 * k), (x0, cy), (x0 + sx * 7 * k, cy + 9 * k)], False))
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    cx = R.center().x()
    p.drawPath(poly([(cx - 6 * k, R.top() - 7 * k), (cx + 6 * k, R.top() - 7 * k), (cx, R.top() + k)]))


def f_hazard(p, R, c):
    # Bandes hachurées en haut et en bas, sur un fond sombre ; côtés sombres
    k = c.s
    p.fillRect(R, C("#15140B", 0.92))
    for band in (QRectF(R.left(), R.top(), R.width(), 9 * k), QRectF(R.left(), R.bottom() - 9 * k, R.width(), 9 * k)):
        path = QPainterPath()
        path.addRect(band)
        p.fillRect(band, c.col)
        hatch(p, path, C("#111111"), 14 * k, 6 * k, 1.0)
    p.setPen(pen(c.col.darker(200), 2 * k, Qt.FlatCap))
    p.drawLine(R.topLeft(), R.bottomLeft())
    p.drawLine(R.topRight(), R.bottomRight())


def f_armor_plate(p, R, c):
    # Plaque à pans coupés, biseau clair et sombre, boulons à six pans
    k = c.s
    pts = cut_rect(R, 13 * k)
    base = c.col
    lg = QLinearGradient(R.topLeft(), R.bottomLeft())
    lg.setColorAt(0, base)
    lg.setColorAt(1, base.darker(190))
    p.setPen(Qt.NoPen)
    p.setBrush(lg)
    p.drawPath(poly(pts))
    for a, b in zip(pts, pts[1:] + pts[:1]):
        dx, dy = b.x() - a.x(), b.y() - a.y()
        light = (dy < 0) or (dx > 0 and abs(dy) < abs(dx) + 0.1 and a.y() < R.center().y())
        p.setPen(pen(base.lighter(170) if light else base.darker(450), 2.4 * k, Qt.SquareCap))
        p.drawLine(a, b)
    inner = poly(cut_rect(R.adjusted(7 * k, 7 * k, -7 * k, -7 * k), 9 * k))
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(base.darker(400), 1.2 * k))
    p.drawPath(inner)
    p.setPen(pen(C(base.lighter(150), 0.6), k))
    p.drawPath(inner.translated(k, k))
    for q in ((R.left() + 18 * k, R.top() + 15 * k), (R.right() - 18 * k, R.top() + 15 * k),
              (R.right() - 18 * k, R.bottom() - 15 * k), (R.left() + 18 * k, R.bottom() - 15 * k)):
        q = QPointF(*q)
        p.setPen(pen(base.darker(450), k))
        p.setBrush(base.lighter(140))
        p.drawPath(_hexagon(q, 5.5 * k, 30))
        p.setBrush(base.darker(160))
        p.drawEllipse(q, 2 * k, 2 * k)


def _notches_pts(R: QRectF, k: float, title: QRectF | None) -> list:
    L, T, Rg, B = R.left(), R.top(), R.right(), R.bottom()
    tab_r = (title.right() + 12 * k) if title is not None else L + 80 * k
    tab_h = (title.bottom() - T + 4 * k) if title is not None else 19 * k
    return [QPointF(*q) for q in ((L, T + 10 * k), (L + 10 * k, T), (tab_r, T), (tab_r + tab_h * 0.85, T + tab_h),
                                  (Rg, T + tab_h), (Rg, B - 20 * k), (Rg - 20 * k, B), (L, B))]


def f_notches(p, R, c):
    # Languette de titre en haut à gauche, grand pan coupé en bas à droite, traits d'accent
    k = c.s
    col = c.col
    L, T, Rg, B = R.left(), R.top(), R.right(), R.bottom()
    pts = _notches_pts(R, k, c.title)
    p.setPen(Qt.NoPen)
    p.setBrush(C(col, 0.06))
    p.drawPath(poly(pts))
    glow(p, poly(pts), col, 1.5 * k, 4 * k, 1.0, cap=Qt.FlatCap, layers=2)
    p.setPen(pen(col, 4 * k, Qt.FlatCap))
    p.drawLine(QPointF(L + 12 * k, T - 5 * k), QPointF(L + 80 * k, T - 5 * k))
    for j in range(3):
        p.setPen(pen(C(col, 0.9 - 0.25 * j), 2 * k, Qt.FlatCap))
        p.drawLine(QPointF(Rg - (30 + j * 8) * k, B - 4 * k), QPointF(Rg - (4 + j * 8) * k, B - 30 * k))
    p.fillRect(QRectF(L + 10 * k, B + 4 * k, 46 * k, 3 * k), col)
    p.fillRect(QRectF(L + 60 * k, B + 4 * k, 10 * k, 3 * k), C(col, 0.5))


def _hexagonal_pts(R: QRectF, k: float) -> list:
    q = min(R.height() * 0.30, 40 * k)
    L, T, Rg, B, cy = R.left(), R.top(), R.right(), R.bottom(), R.center().y()
    return [QPointF(*v) for v in ((L + q, T), (Rg - q, T), (Rg, cy), (Rg - q, B), (L + q, B), (L, cy))]


def f_hexagonal(p, R, c):
    # Côtés en pointe, trait en dégradé des deux couleurs, filet intérieur, flèches sur les côtés
    k = c.s
    q = min(R.height() * 0.30, 40 * k)
    L, T, Rg, B, cy = R.left(), R.top(), R.right(), R.bottom(), R.center().y()
    pts = _hexagonal_pts(R, k)
    lg = QLinearGradient(R.topLeft(), R.bottomRight())
    lg.setColorAt(0, c.col)
    lg.setColorAt(1, c.col2)
    p.setPen(Qt.NoPen)
    p.setBrush(C(c.col, 0.05))
    p.drawPath(poly(pts))
    p.setBrush(Qt.NoBrush)
    for w, a in ((9, 0.10), (5, 0.18)):
        p.setOpacity(a)
        p.setPen(QPen(QBrush(lg), w * k))
        p.drawPath(poly(pts))
    p.setOpacity(1.0)
    p.setPen(QPen(QBrush(lg), 2.0 * k))
    p.drawPath(poly(pts))
    d = 6 * k
    inner = [QPointF(*v) for v in ((L + q + d * 0.6, T + d), (Rg - q - d * 0.6, T + d), (Rg - d * 1.3, cy),
                                   (Rg - q - d * 0.6, B - d), (L + q + d * 0.6, B - d), (L + d * 1.3, cy))]
    p.setPen(pen(C(c.col, 0.35), k))
    p.drawPath(poly(inner))
    p.setPen(Qt.NoPen)
    p.setBrush(c.col)
    p.drawPath(poly([(L - 9 * k, cy), (L - 3 * k, cy - 5 * k), (L - 3 * k, cy + 5 * k)]))
    p.setBrush(c.col2)
    p.drawPath(poly([(Rg + 9 * k, cy), (Rg + 3 * k, cy - 5 * k), (Rg + 3 * k, cy + 5 * k)]))


def f_sweep(p, R, c):
    # Deux traits lumineux font le tour du cadre
    k = c.s
    pts = cut_rect(R, 11 * k)
    p.setPen(pen(C(c.col, 0.28), 1.2 * k))
    p.setBrush(C(c.col, 0.03))
    p.drawPath(poly(pts))
    for base, col in (((c.t * 0.22) % 1.0, c.col), ((c.t * 0.22 + 0.5) % 1.0, c.col2)):
        for j in range(7):
            f0 = (base + 1.0 - 0.03 * j - 0.03) % 1.0
            p.setPen(pen(C(col, 1.0 - j * 0.14), (2.6 - j * 0.25) * k, Qt.FlatCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(along(pts, f0, f0 + 0.03))
        tip = along(pts, base, base + 0.001).currentPosition()
        p.setPen(Qt.NoPen)
        for rad, a in ((9, 0.14), (5, 0.3), (2.4, 1.0)):
            p.setBrush(C("#FFFFFF" if rad < 3 else col, a))
            p.drawEllipse(tip, rad * k, rad * k)


def f_glitch(p, R, c):
    # Cadre dont des tronçons sautent, doublé de la 2e couleur et de rose ; barres d'accent
    k = c.s
    tick = int(c.t * 5)

    def frame(dx, dy, col, w):
        p.setPen(pen(col, w, Qt.SquareCap, Qt.MiterJoin))
        n = 6
        for edge, (y, sgn) in enumerate(((R.top(), -1), (R.bottom(), 1))):
            for j in range(n):
                x0 = R.left() + R.width() * j / n
                x1 = R.left() + R.width() * (j + 1) / n
                jump = hashf(tick, edge, j) > 0.72
                oy = sgn * (3 + 4 * hashf(tick, edge, j, 2)) * k if jump else 0
                ox = (hashf(tick, edge, j, 3) - 0.5) * 10 * k if jump else 0
                p.drawLine(QPointF(x0 + ox + dx, y + oy + dy), QPointF(x1 + ox + dx, y + oy + dy))
        p.drawLine(QPointF(R.left() + dx, R.top() + dy), QPointF(R.left() + dx, R.bottom() + dy))
        p.drawLine(QPointF(R.right() + dx, R.top() + dy), QPointF(R.right() + dx, R.bottom() + dy))

    frame(-3 * k, k, C(c.col2, 0.7), 2 * k)
    frame(3 * k, -k, C(GLITCH_PINK, 0.7), 2 * k)
    frame(0, 0, c.col, 2 * k)
    p.fillRect(QRectF(R.left(), R.top() - 6 * k, 34 * k, 4 * k), c.col)
    p.fillRect(QRectF(R.right() - 50 * k, R.bottom() + 3 * k, 50 * k, 4 * k), c.col)
    p.fillRect(QRectF(R.right() - 66 * k, R.bottom() + 3 * k, 10 * k, 4 * k), c.col2)


def f_hologram(p, R, c):
    # Fond rayé qui scintille, bords lumineux en haut et en bas seulement
    k = c.s
    flick = 0.75 + 0.25 * hashf(int(c.t * 12), 6)
    lg = QLinearGradient(R.topLeft(), R.bottomLeft())
    lg.setColorAt(0, C(c.col, 0.20 * flick))
    lg.setColorAt(1, C(c.col, 0.05 * flick))
    p.fillRect(R, lg)
    step = max(2.0, 3 * k)
    # Rayures posées en motif (scanlines) : tracées une à une, elles coûtent plusieurs millisecondes sur un grand bloc
    step = max(2, round(step))
    y0 = R.top() + (c.t * 7 * k) % step
    p.save()
    p.setClipRect(R)
    scanlines(p, QRectF(R.left(), y0 - step, R.width(), R.height() + step), 0.13, step, c.col.name())
    p.restore()
    for yy in (R.top(), R.bottom()):
        for w, a in ((9, 0.10), (5, 0.22), (1.8, 1.0)):
            g = QLinearGradient(R.left(), 0, R.right(), 0)
            g.setColorAt(0, C(c.col, 0))
            g.setColorAt(0.2, C(HOLO_LIGHT if w < 2 else c.col, a * flick))
            g.setColorAt(0.8, C(HOLO_LIGHT if w < 2 else c.col, a * flick))
            g.setColorAt(1, C(c.col, 0))
            p.setPen(QPen(QBrush(g), w * k, Qt.SolidLine, Qt.FlatCap))
            p.drawLine(QPointF(R.left(), yy), QPointF(R.right(), yy))
    p.setPen(pen(C(HOLO_LIGHT, flick), 1.6 * k, Qt.FlatCap))
    for x in (R.left(), R.right()):
        for yy, sgn in ((R.top(), 1), (R.bottom(), -1)):
            p.drawLine(QPointF(x, yy), QPointF(x, yy + sgn * 10 * k))


def f_gangway(p, R, c):
    # Panneau de coque : bandes de la couleur du cadre, voyants, fentes d'aération, écran encastré
    k = c.s
    path = poly(cut_rect(R, 10 * k, (True, False, True, False)))
    lg = QLinearGradient(R.topLeft(), R.bottomLeft())
    lg.setColorAt(0, C("#303844"))
    lg.setColorAt(1, C("#171B22"))
    p.setPen(pen("#66707E", 1.5 * k))
    p.setBrush(lg)
    p.drawPath(path)
    p.setPen(pen(C("#FFFFFF", 0.18), k, Qt.FlatCap))
    p.drawLine(QPointF(R.left() + 12 * k, R.top() + 1.5 * k), QPointF(R.right() - 2 * k, R.top() + 1.5 * k))
    inner = R.adjusted(9 * k, 22 * k, -9 * k, -9 * k)
    p.setBrush(C("#0E1218", 0.75))
    p.setPen(pen("#0A0D12", k))
    p.drawRoundedRect(inner, 3 * k, 3 * k)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(C("#4A5462"), k))
    p.drawRoundedRect(inner.adjusted(-k, -k, k, k), 4 * k, 4 * k)
    p.setPen(Qt.NoPen)
    for j in range(2):
        x = R.left() + (16 + j * 13) * k
        p.setBrush(c.col)
        p.drawPath(poly([(x, R.top() + 17 * k), (x + 8 * k, R.top() + 6 * k), (x + 16 * k, R.top() + 6 * k),
                         (x + 8 * k, R.top() + 17 * k)]))
    for j, (col, on) in enumerate((("#39FF88", True), ("#FFB000", int(c.t * 2) % 2 == 0), ("#FF3B30", False))):
        q = QPointF(R.right() - (14 + j * 12) * k, R.top() + 12 * k)
        if on:
            p.setBrush(C(col, 0.3))
            p.drawEllipse(q, 5.5 * k, 5.5 * k)
        p.setBrush(C(col) if on else C(col).darker(400))
        p.drawEllipse(q, 3 * k, 3 * k)
    p.setBrush(C("#07090C"))
    for j in range(5):
        p.drawRoundedRect(QRectF(R.right() - (20 + j * 7) * k, R.bottom() - 6.5 * k, 4 * k, 4 * k), k, k)


def f_art_deco(p, R, c):
    # Double filet doré, éventails et gradins dans les coins, losanges en haut et en bas
    k = c.s
    gold = c.col
    p.fillRect(R, C("#0E0B05", 0.55))
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(gold, 2 * k, Qt.SquareCap, Qt.MiterJoin))
    p.drawRect(R)
    p.setPen(pen(gold, k, Qt.SquareCap, Qt.MiterJoin))
    p.drawRect(R.adjusted(5 * k, 5 * k, -5 * k, -5 * k))
    for sx, sy, q in ((1, 1, R.topLeft()), (-1, 1, R.topRight()), (-1, -1, R.bottomRight()), (1, -1, R.bottomLeft())):
        p.setPen(pen(C(gold, 0.9), 1.1 * k, Qt.FlatCap))
        for j in range(5):
            a = math.radians(90 * j / 4)
            p.drawLine(QPointF(q.x() + sx * 5 * k, q.y() + sy * 5 * k),
                       QPointF(q.x() + sx * (5 + 22 * math.cos(a)) * k, q.y() + sy * (5 + 22 * math.sin(a)) * k))
        p.setPen(pen(gold, k, Qt.SquareCap, Qt.MiterJoin))
        for step in (12, 18):
            p.drawPath(poly([(q.x() + sx * (5 + step) * k, q.y() + sy * 5 * k),
                             (q.x() + sx * (5 + step) * k, q.y() + sy * (5 + step) * k),
                             (q.x() + sx * 5 * k, q.y() + sy * (5 + step) * k)], False))
    cx = R.center().x()
    for yy in (R.top(), R.bottom()):
        p.setPen(Qt.NoPen)
        p.setBrush(C("#0A0D14"))
        p.drawPath(poly([(cx - 12 * k, yy), (cx, yy - 7 * k), (cx + 12 * k, yy), (cx, yy + 7 * k)]))
        p.setBrush(gold)
        p.drawPath(poly([(cx - 8 * k, yy), (cx, yy - 5 * k), (cx + 8 * k, yy), (cx, yy + 5 * k)]))


def f_scrolls(p, R, c):
    # Filet fin interrompu, volutes dans les coins, fleuron en haut et en bas
    k = c.s
    col = c.col
    a = 20.0 * k
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(col, 1.1 * k, Qt.FlatCap))
    p.drawLine(QPointF(R.left() + a, R.top()), QPointF(R.right() - a, R.top()))
    p.drawLine(QPointF(R.left() + a, R.bottom()), QPointF(R.right() - a, R.bottom()))
    p.drawLine(QPointF(R.left(), R.top() + a), QPointF(R.left(), R.bottom() - a))
    p.drawLine(QPointF(R.right(), R.top() + a), QPointF(R.right(), R.bottom() - a))
    curl = QPainterPath(QPointF(a, 0))
    curl.cubicTo(a * 0.25, 0, 0, a * 0.25, 0, a)
    curl.moveTo(a, 0)
    curl.cubicTo(a, a * 0.70, a * 0.30, a * 0.80, a * 0.32, a * 0.44)
    curl.cubicTo(a * 0.34, a * 0.18, a * 0.66, a * 0.22, a * 0.60, a * 0.42)
    curl.moveTo(0, a)
    curl.cubicTo(a * 0.70, a, a * 0.80, a * 0.30, a * 0.44, a * 0.32)
    curl.moveTo(a, 0)
    curl.cubicTo(a * 1.3, -a * 0.28, a * 1.6, a * 0.25, a * 1.9, 0)
    curl.moveTo(0, a)
    curl.cubicTo(-a * 0.28, a * 1.3, a * 0.25, a * 1.6, 0, a * 1.9)
    p.setPen(pen(col, 1.3 * k))
    for sx, sy, q in ((1, 1, R.topLeft()), (-1, 1, R.topRight()), (-1, -1, R.bottomRight()), (1, -1, R.bottomLeft())):
        p.drawPath(QTransform().translate(q.x(), q.y()).scale(sx, sy).map(curl))
    cx = R.center().x()
    for yy in (R.top(), R.bottom()):
        p.setPen(Qt.NoPen)
        p.setBrush(C("#0A0D14"))
        p.drawRect(QRectF(cx - 16 * k, yy - 3 * k, 32 * k, 6 * k))
        p.setBrush(col)
        p.drawPath(poly([(cx - 5 * k, yy), (cx, yy - 4 * k), (cx + 5 * k, yy), (cx, yy + 4 * k)]))
        p.drawEllipse(QPointF(cx - 11 * k, yy), 1.6 * k, 1.6 * k)
        p.drawEllipse(QPointF(cx + 11 * k, yy), 1.6 * k, 1.6 * k)


def f_glass(p, R, c):
    # Vitre dépolie : ombre douce, reflet en haut, bord clair
    k = c.s
    rad = 14 * k
    path = rrect(R, rad)
    p.setPen(Qt.NoPen)
    for j in range(4):
        p.setBrush(C("#000000", 0.05))
        p.drawPath(rrect(R.adjusted(-j * k, (4 - j) * k, j * k, (4 + j * 1.5) * k), rad + j * k))
    lg = QLinearGradient(R.topLeft(), R.bottomLeft())
    lg.setColorAt(0, C(c.col, 0.24))
    lg.setColorAt(1, C(c.col, 0.07))
    p.setBrush(lg)
    p.drawPath(path)
    p.save()
    p.setClipPath(path)
    hl = QLinearGradient(R.topLeft(), QPointF(R.left(), R.top() + R.height() * 0.5))
    hl.setColorAt(0, C("#FFFFFF", 0.20))
    hl.setColorAt(1, C("#FFFFFF", 0.0))
    p.setBrush(hl)
    p.drawEllipse(QRectF(R.left() - R.width() * 0.2, R.top() - R.height() * 0.55, R.width() * 1.4, R.height()))
    p.restore()
    bg = QLinearGradient(R.topLeft(), R.bottomLeft())
    bg.setColorAt(0, C(c.col, 0.80))
    bg.setColorAt(1, C(c.col, 0.15))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QBrush(bg), 1.3 * k))
    p.drawPath(path)


def f_tactical(p, R, c):
    # Bandeau de titre en flèche, croix de repérage aux coins, graduations sur le côté droit
    k = c.s
    col = c.col
    p.setPen(pen(C(col, 0.85), 1.2 * k, Qt.SquareCap, Qt.MiterJoin))
    p.setBrush(C(col, 0.04))
    p.drawRect(R)
    L, T = R.left(), R.top()
    end = (c.title.right() + 10 * k) if c.title is not None else L + 60 * k
    h = (c.title.bottom() - T + 4 * k) if c.title is not None else 20 * k
    p.setPen(Qt.NoPen)
    p.setBrush(C(col, 0.30))
    banner = poly([(L, T), (end, T), (end + h * 0.6, T + h / 2), (end, T + h), (L, T + h)])
    p.drawPath(banner)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(col, 1.2 * k, Qt.SquareCap, Qt.MiterJoin))
    p.drawPath(banner)
    p.setPen(pen(col, 1.3 * k, Qt.FlatCap))
    for q in (R.topRight(), R.bottomRight(), R.bottomLeft()):
        sx = -1 if q.x() < R.center().x() else 1
        sy = -1 if q.y() < R.center().y() else 1
        m = QPointF(q.x() + sx * 9 * k, q.y() + sy * 9 * k)
        p.drawLine(QPointF(m.x() - 5 * k, m.y()), QPointF(m.x() + 5 * k, m.y()))
        p.drawLine(QPointF(m.x(), m.y() - 5 * k), QPointF(m.x(), m.y() + 5 * k))
    y = T + h + 10 * k
    p.setPen(pen(C(col, 0.7), k, Qt.FlatCap))
    while y < R.bottom() - 4 * k:
        p.drawLine(QPointF(R.right(), y), QPointF(R.right() - 5 * k, y))
        y += 9 * k


def f_aurora(p, R, c):
    # Trait dont le dégradé des couleurs tourne lentement
    k = c.s
    path = rrect(R, 14 * k)
    cols = (c.col, C("#B36BFF"), c.col2, C("#39FF88"), c.col)

    def grad(alpha):
        cg = QConicalGradient(R.center(), (c.t * 70) % 360)
        for t, col in zip((0, 0.25, 0.5, 0.75, 1), cols):
            cg.setColorAt(t, C(col, alpha))
        return QBrush(cg)

    p.setBrush(Qt.NoBrush)
    for w, a in ((14, 0.07), (8, 0.12)):
        p.setPen(QPen(grad(a), w * k))
        p.drawPath(path)
    p.setPen(QPen(grad(1.0), 2.4 * k))
    p.drawPath(path)


def f_console(p, R, c):
    # Fenêtre de console : barre de titre (le titre du bloc y est), trois cases, invite qui clignote
    k = c.s
    col = c.col
    p.fillRect(R, C(col.darker(1100), 0.85))
    bar_h = (c.title.bottom() - R.top() + 3 * k) if c.title is not None else 19 * k
    bar = QRectF(R.left(), R.top(), R.width(), bar_h)
    p.fillRect(bar, C(col, 0.20))
    p.setPen(pen(col, 1.2 * k, Qt.SquareCap, Qt.MiterJoin))
    p.setBrush(Qt.NoBrush)
    p.drawRect(R)
    p.drawLine(bar.bottomLeft(), bar.bottomRight())
    for j in range(3):
        p.drawRect(QRectF(R.right() - (14 + j * 12) * k, R.top() + (bar_h - 7 * k) / 2, 7 * k, 7 * k))
    if int(c.t * 2) % 2 == 0:
        p.fillRect(QRectF(R.left() + 8 * k, R.bottom() - 7 * k, 8 * k, 2 * k), col)
    scanlines(p, R, 0.18, max(2, int(round(3 * k))))


def f_dashboard(p, R, c):
    # Plaque noire vissée, écran encastré en creux, étiquette gravée autour du titre
    k = c.s
    lg = QLinearGradient(R.topLeft(), R.bottomRight())
    lg.setColorAt(0, C("#353941"))
    lg.setColorAt(1, C("#121418"))
    p.setPen(pen("#000000", 1.2 * k))
    p.setBrush(lg)
    p.drawRoundedRect(R, 11 * k, 11 * k)
    p.setPen(pen(C("#FFFFFF", 0.14), k))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(R.adjusted(1.5 * k, 1.5 * k, -1.5 * k, -1.5 * k), 10 * k, 10 * k)
    for j, q in enumerate(((R.left() + 12 * k, R.top() + 12 * k), (R.right() - 12 * k, R.top() + 12 * k),
                           (R.right() - 12 * k, R.bottom() - 12 * k), (R.left() + 12 * k, R.bottom() - 12 * k))):
        q = QPointF(*q)
        rg = QRadialGradient(QPointF(q.x() - 1.5 * k, q.y() - 1.5 * k), 7 * k)
        rg.setColorAt(0, C("#C4CAD2"))
        rg.setColorAt(1, C("#555B64"))
        p.setPen(pen("#08090B", k))
        p.setBrush(rg)
        p.drawEllipse(q, 5 * k, 5 * k)
        p.setPen(pen("#1B1E23", 1.6 * k, Qt.FlatCap))
        p.drawLine(pol(q, 4 * k, 25 + 65 * j), pol(q, 4 * k, 205 + 65 * j))
        p.drawLine(pol(q, 4 * k, 115 + 65 * j), pol(q, 4 * k, 295 + 65 * j))
    top = (c.title.bottom() + 5 * k) if c.title is not None else R.top() + 24 * k
    bez = QRectF(R.left() + 22 * k, top, R.width() - 44 * k, R.bottom() - 12 * k - top)
    if bez.height() > 4 * k:
        p.setPen(Qt.NoPen)
        p.setBrush(C("#FFFFFF", 0.22))
        p.drawRoundedRect(bez.adjusted(-k, -k, 2.5 * k, 2.5 * k), 7 * k, 7 * k)
        p.setBrush(C("#000000", 0.9))
        p.drawRoundedRect(bez.adjusted(-2.5 * k, -2.5 * k, k, k), 7 * k, 7 * k)
        p.setBrush(C("#07080A"))
        p.drawRoundedRect(bez, 6 * k, 6 * k)
    if c.title is not None:
        lab = c.title.adjusted(-8 * k, -2 * k, 8 * k, 2 * k)
        p.setPen(pen(c.col, k))
        p.setBrush(C("#0A0B0D"))
        p.drawRect(lab)


def f_airlock(p, R, c):
    # Octogone épais en métal, quatre verrous à voyant qui pulse
    k = c.s
    outer = poly(cut_rect(R, 18 * k))
    inner = poly(cut_rect(R.adjusted(8 * k, 8 * k, -8 * k, -8 * k), 13 * k))
    lg = QLinearGradient(R.topLeft(), R.bottomLeft())
    lg.setColorAt(0, C("#6E7887"))
    lg.setColorAt(0.5, C("#39414D"))
    lg.setColorAt(1, C("#545D6B"))
    p.setPen(pen("#0C0F14", 1.2 * k))
    p.setBrush(lg)
    p.drawPath(outer.subtracted(inner))
    p.setBrush(C("#0B1118", 0.85))
    p.setPen(Qt.NoPen)
    p.drawPath(inner)
    glow(p, inner, C(c.col, 0.75), 1.2 * k, 4 * k, 1.0, layers=2)
    cx, cy = R.center().x(), R.center().y()
    for j, (q, horiz) in enumerate(((QPointF(cx, R.top() + 4 * k), True), (QPointF(R.right() - 4 * k, cy), False),
                                    (QPointF(cx, R.bottom() - 4 * k), True), (QPointF(R.left() + 4 * k, cy), False))):
        w, h = ((34, 13) if horiz else (13, 34))
        cl = QRectF(q.x() - w * k / 2, q.y() - h * k / 2, w * k, h * k)
        p.setPen(pen("#0C0F14", 1.2 * k))
        p.setBrush(C("#454E5B"))
        p.drawRoundedRect(cl, 2.5 * k, 2.5 * k)
        a = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(c.t * 2.4 + j * 1.57))
        led = QRectF(q.x() - (8 if horiz else 2) * k, q.y() - (2 if horiz else 8) * k, (16 if horiz else 4) * k,
                     (4 if horiz else 16) * k)
        p.setPen(Qt.NoPen)
        p.setBrush(C(c.col, 0.3 * a))
        p.drawRoundedRect(led.adjusted(-2 * k, -2 * k, 2 * k, 2 * k), 3 * k, 3 * k)
        p.setBrush(C(c.col.lighter(170), a))
        p.drawRoundedRect(led, 1.5 * k, 1.5 * k)


_carbon: dict = {}


def _carbon_brush(k: float) -> QBrush:
    # Motif de fibre de carbone tressée, propre au modèle (pas un réglage de fond)
    n = max(4, int(round(4 * k)))
    if n not in _carbon:
        pm = QPixmap(2 * n, 2 * n)
        pm.fill(C("#15171B"))
        q = QPainter(pm)
        for x, y, horiz in ((0, 0, True), (n, n, True), (n, 0, False), (0, n, False)):
            g = QLinearGradient(x, y, x + (n if horiz else 0), y + (0 if horiz else n))
            g.setColorAt(0, C("#3A3E47" if horiz else "#262930"))
            g.setColorAt(1, C("#1C1E23" if horiz else "#101114"))
            q.fillRect(x, y, n, n, g)
        q.end()
        _carbon[n] = QBrush(pm)
    return _carbon[n]


def f_carbon(p, R, c):
    # Fond en fibre de carbone, liseré de la couleur du cadre, deux pans coupés, onglet d'accent
    k = c.s
    path = poly(cut_rect(R, 14 * k, (True, False, True, False)))
    p.setPen(Qt.NoPen)
    p.setBrush(_carbon_brush(k))
    p.drawPath(path)
    gl = QLinearGradient(R.topLeft(), R.bottomRight())
    gl.setColorAt(0, C("#FFFFFF", 0.13))
    gl.setColorAt(0.5, C("#FFFFFF", 0.0))
    gl.setColorAt(1, C("#000000", 0.35))
    p.setBrush(gl)
    p.drawPath(path)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen("#050506", 3.5 * k, Qt.SquareCap, Qt.MiterJoin))
    p.drawPath(path)
    glow(p, path, c.col, 1.5 * k, 3 * k, 0.9, cap=Qt.SquareCap, layers=2)
    p.setPen(Qt.NoPen)
    p.setBrush(c.col)
    x, y = R.right() - 70 * k, R.top() + 6 * k
    p.drawPath(poly([(x, y), (x + 52 * k, y), (x + 47 * k, y + 5 * k), (x + 5 * k, y + 5 * k)]))


MODEL_FRAMES = {"neon_sign": f_neon_sign, "circuit": f_circuit, "fighter_hud": f_fighter_hud, "hazard": f_hazard,
                "armor_plate": f_armor_plate, "notches": f_notches, "hexagonal": f_hexagonal, "sweep": f_sweep,
                "glitch": f_glitch, "hologram": f_hologram, "gangway": f_gangway, "art_deco": f_art_deco,
                "scrolls": f_scrolls, "glass": f_glass, "tactical": f_tactical, "aurora": f_aurora,
                "console": f_console, "dashboard": f_dashboard, "airlock": f_airlock, "carbon": f_carbon}

# Place gardée pour le dessin, à l'échelle 1 : à l'intérieur (gauche, haut, droite, bas), en plus de la marge
# ordinaire du cadre, et dehors (ce qui dépasse du cadre : pistes, flèches, barres, lueurs)
FRAME_MODEL_PAD = {"neon_sign": (10, 8, 10, 8), "circuit": (8, 6, 8, 6), "fighter_hud": (12, 8, 12, 8),
                   "hazard": (6, 10, 6, 10), "armor_plate": (20, 8, 20, 8), "notches": (8, 4, 24, 12),
                   "hexagonal": (24, 6, 24, 6), "sweep": (8, 4, 8, 4), "glitch": (8, 6, 8, 6),
                   "hologram": (8, 6, 8, 6), "gangway": (8, 22, 8, 10), "art_deco": (26, 12, 26, 12),
                   "scrolls": (14, 8, 14, 8), "glass": (10, 6, 10, 6), "tactical": (8, 6, 12, 6),
                   "aurora": (10, 6, 10, 6), "console": (8, 6, 8, 10), "dashboard": (20, 8, 20, 12),
                   "airlock": (16, 12, 16, 12), "carbon": (12, 10, 12, 6)}
FRAME_MODEL_OUT = {"neon_sign": 10, "circuit": 20, "fighter_hud": 8, "notches": 8, "hexagonal": 10, "sweep": 9,
                   "glitch": 10, "hologram": 5, "glass": 8, "aurora": 8, "airlock": 5, "carbon": 4, "tactical": 15,
                   "art_deco": 8, "scrolls": 5}

# Titre posé à sa place (quatre formes) : écart depuis le bord gauche du cadre, à l'échelle 1
FRAME_TITLE_X = {"notches": 14, "tactical": 8, "console": 8, "dashboard": 28}

# Formes qui bougent (cadence en images par seconde)
ANIMATED_MODELS["frame"].update({"neon_sign": 10, "circuit": 15, "sweep": 15, "glitch": 10, "hologram": 10,
                                 "aurora": 15, "console": 2, "gangway": 2, "airlock": 10})


def frame_model_colors(style: dict) -> tuple:
    c1, c2 = FRAME_MODEL_COLORS[style.get("shape", "")]
    return style.get("border_color") or c1, style.get("border_color2") or c2 or c1


# Forme du fond et de l'image du bloc sous chaque cadre dessiné : celle que trace le cadre (les autres : le rectangle)
_ROUNDED = {"neon_sign": 14, "glass": 14, "aurora": 14, "dashboard": 11}
_CUT = {"circuit": (9, None), "armor_plate": (13, None), "sweep": (11, None), "airlock": (18, None),
        "gangway": (10, (True, False, True, False)), "carbon": (14, (True, False, True, False))}


def frame_model_outline(shape: str, rect: QRectF, s: float, title: QRectF | None) -> QPainterPath:
    if shape in _ROUNDED:
        return rrect(rect, _ROUNDED[shape] * s)
    if shape in _CUT:
        size, corners = _CUT[shape]
        return poly(cut_rect(rect, size * s, corners or (True, True, True, True)))
    if shape == "hexagonal":
        return poly(_hexagonal_pts(rect, s))
    if shape == "notches":
        return poly(_notches_pts(rect, s, title))
    path = QPainterPath()
    path.addRect(rect)
    return path


def paint_model_frame(p: QPainter, shape: str, rect: QRectF, c: FrameCtx):
    p.save()
    try:
        MODEL_FRAMES[shape](p, rect, c)
    finally:
        p.restore()
