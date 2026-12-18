# Modèles de graphiques dessinés : un dessin par modèle, dans la zone de la courbe (sous l'en-tête que le panneau
# dessine : titre du bloc à gauche, valeur à droite). La couleur du graphique (orange puis rouge selon les seuils),
# la 2e couleur du modèle, l'historique ramené entre 0 et 1 sur l'échelle du graphique
import bisect
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

from cekoverlay.ui.anim import ANIMATED_MODELS
from cekoverlay.ui.model_draw import (
    C,
    font,
    glow,
    hashf,
    hatch,
    line,
    mix,
    pen,
    pol,
    poly,
    rrect,
    scanlines,
    star4,
    text,
)

CRIT_RED = "#FF3B30"


class GraphCtx:
    # Historique du graphique : pts = [(x de 0 à 1 dans la durée affichée, fraction de 0 à 1 sur l'échelle)],
    # du plus ancien au plus récent ; hist(n) le rééchantillonne en n valeurs régulières depuis le premier relevé
    def __init__(self, pts: list, col, col2, val_col, t: float, s: float, bound, real: tuple = ()):
        self.xs = [x for x, _f in pts]
        self.fs = [f for _x, f in pts]
        self.x0 = self.xs[0] if self.xs else 0.0
        self.f = self.fs[-1] if self.fs else 0.0
        self.col, self.col2, self.val_col = QColor(col), QColor(col2), QColor(val_col)
        self.t, self.s, self.bound = t, s, bound
        # Chiffres vrais (dernier relevé, plus haut, plus bas), déjà écrits avec les décimales du favori : les
        # fractions sont bornées à l'échelle et allégées, un chiffre refait à partir d'elles serait faux
        self.now_text, self.max_text, self.min_text = real if len(real) == 3 else ("", "", "")

    def at(self, x: float) -> float:
        # Fraction à l'instant x (interpolée entre deux relevés ; avant le premier : le premier)
        if not self.xs:
            return 0.0
        i = bisect.bisect_left(self.xs, x)
        if i <= 0:
            return self.fs[0]
        if i >= len(self.xs):
            return self.fs[-1]
        x0, x1 = self.xs[i - 1], self.xs[i]
        u = (x - x0) / (x1 - x0) if x1 > x0 else 1.0
        return self.fs[i - 1] + (self.fs[i] - self.fs[i - 1]) * u

    def hist(self, n: int, back: float = 0.0) -> list:
        # n valeurs régulières du premier relevé à maintenant ; back : décalage vers le passé (part de la durée)
        n = max(2, n)
        span = 1.0 - self.x0
        return [self.at(self.x0 + span * (i / (n - 1) - back)) for i in range(n)]

    def past(self, age: float) -> float:
        # Fraction d'il y a age (part de la durée montrée)
        return self.at(1.0 - age * (1.0 - self.x0))


def _pts(vals: list, r: QRectF) -> list:
    n = len(vals)
    return [QPointF(r.left() + r.width() * i / (n - 1), r.bottom() - v * r.height()) for i, v in enumerate(vals)]


def _curve(points: list) -> QPainterPath:
    return poly(points, False)


def _area(points: list, bottom: float) -> QPainterPath:
    path = QPainterPath(QPointF(points[0].x(), bottom))
    for q in points:
        path.lineTo(q)
    path.lineTo(points[-1].x(), bottom)
    path.closeSubpath()
    return path


def _grid(p: QPainter, r: QRectF, col, n: int = 4, alpha: float = 0.18, cols: int = 0):
    p.setPen(pen(C(col, alpha), 1, Qt.FlatCap))
    for k in range(n + 1):
        y = r.top() + r.height() * k / n
        p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
    for k in range(cols + 1 if cols else 0):
        x = r.left() + r.width() * k / cols
        p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))


def m_neon(p: QPainter, r: QRectF, c: GraphCtx):
    # Courbe en tube lumineux, aire en dégradé, point brillant sur la valeur
    _grid(p, r, c.col.darker(130), 4, 0.20, 8)
    pts = _pts(c.hist(70), r)
    lg = QLinearGradient(0, r.top(), 0, r.bottom())
    lg.setColorAt(0, C(c.col, 0.45))
    lg.setColorAt(1, C(c.col, 0.0))
    p.setPen(Qt.NoPen)
    p.setBrush(lg)
    p.drawPath(_area(pts, r.bottom()))
    glow(p, _curve(pts), c.col, 2.0 * c.s, 6 * c.s, 1.2, core=c.col.lighter(170), layers=4)
    p.setPen(Qt.NoPen)
    p.setBrush(C(c.col, 0.35))
    p.drawEllipse(pts[-1], 6 * c.s, 6 * c.s)
    p.setBrush(C("#FFFFFF"))
    p.drawEllipse(pts[-1], 2.6 * c.s, 2.6 * c.s)


def m_oscilloscope(p: QPainter, r: QRectF, c: GraphCtx):
    # Écran au phosphore, réticule gradué, trace lumineuse
    path = rrect(r, 6 * c.s)
    rg = QRadialGradient(r.center(), r.width() * 0.7)
    rg.setColorAt(0, c.col.darker(700))
    rg.setColorAt(1, c.col.darker(1800))
    p.setPen(pen(c.col.darker(450), max(1.0, 1.4 * c.s)))
    p.setBrush(rg)
    p.drawPath(path)
    p.save()
    p.setClipPath(path)
    pr = r.adjusted(6 * c.s, 5 * c.s, -6 * c.s, -5 * c.s)
    _grid(p, pr, c.col, 6, 0.20, 10)
    cx, cy = pr.center().x(), pr.center().y()
    p.setPen(pen(C(c.col, 0.45), 1, Qt.FlatCap))
    p.drawLine(QPointF(cx, pr.top()), QPointF(cx, pr.bottom()))
    p.drawLine(QPointF(pr.left(), cy), QPointF(pr.right(), cy))
    t = 2 * c.s
    for k in range(51):
        x = pr.left() + pr.width() * k / 50
        p.drawLine(QPointF(x, cy - t), QPointF(x, cy + t))
    for k in range(31):
        y = pr.top() + pr.height() * k / 30
        p.drawLine(QPointF(cx - t, y), QPointF(cx + t, y))
    pts = _pts(c.hist(110), pr.adjusted(0, 3 * c.s, 0, -3 * c.s))
    glow(p, _curve(pts), c.col.lighter(140), 1.6 * c.s, 5 * c.s, 1.4, core=C("#EFFFF4"), layers=4)
    p.restore()


def m_monitor(p: QPainter, r: QRectF, c: GraphCtx):
    # La trace s'écrit de gauche à droite et efface l'ancienne ; tête lumineuse
    _grid(p, r, c.col, 4, 0.10, 10)
    sweep = 0.45                                    # part de la durée balayée à chaque passage
    xs = (c.t / 9.0) % 1.0 if c.t else 0.999       # animations coupées : la tête au bout, à droite
    n = 120
    prev = None
    for i in range(n + 1):
        u = i / n
        age = (xs - u) % 1.0
        if age > 0.90:
            prev = None
            continue
        q = QPointF(r.left() + r.width() * u, r.bottom() - c.past(age * sweep) * r.height())
        if prev is not None:
            p.setPen(pen(C(c.col, 0.28 + 0.72 * (1 - age) ** 1.6), 1.8 * c.s))
            p.drawLine(prev, q)
        prev = q
    hq = QPointF(r.left() + r.width() * xs, r.bottom() - c.f * r.height())
    p.setPen(Qt.NoPen)
    for rad, a in ((8, 0.12), (5, 0.3), (2.5, 1.0)):
        p.setBrush(C(c.col.lighter(160), a))
        p.drawEllipse(hq, rad * c.s, rad * c.s)


def m_polar_radar(p: QPainter, r: QRectF, c: GraphCtx):
    # L'historique fait le tour d'un écran radar ; mini et maxi à droite
    R = min(r.height(), r.width() * 0.6) / 2
    ctr = QPointF(r.left() + R + 2 * c.s, r.center().y())
    p.setPen(Qt.NoPen)
    p.setBrush(c.col.darker(900))
    p.drawEllipse(ctr, R, R)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(C(c.col, 0.32), 1))
    for k in (0.33, 0.66, 1.0):
        p.drawEllipse(ctr, R * k, R * k)
    p.setPen(pen(C(c.col, 0.15), 1))
    for a in (0, 45, 90, 135):
        p.drawLine(pol(ctr, R, a), pol(ctr, R, a + 180))
    n = 90
    vals = c.hist(n)
    now = (c.t / 20.0 * 360) % 360
    pts = [pol(ctr, R * (0.12 + 0.86 * v), now - 360 * (1 - i / (n - 1))) for i, v in enumerate(vals)]
    p.setPen(Qt.NoPen)
    p.setBrush(C(c.col, 0.16))
    p.drawPath(poly(pts + [ctr]))
    glow(p, _curve(pts), c.col, 1.4 * c.s, 3 * c.s, layers=3)
    glow(p, line(ctr, pol(ctr, R, now)), c.col.lighter(160), 1.2 * c.s, 3 * c.s, layers=3)
    x = ctr.x() + R + 8 * c.s
    box = QRectF(x, r.top(), r.right() - x, r.height())
    if box.width() > 20 * c.s:
        text(p, box, f"MAX {c.max_text or c.bound(max(vals))}\nMIN {c.min_text or c.bound(min(vals))}",
             "Share Tech Mono", 10 * c.s,
             C(c.col, 0.85), align=Qt.AlignLeft | Qt.AlignVCenter)


def m_equalizer(p: QPainter, r: QRectF, c: GraphCtx):
    # Barres en blocs empilés, de la couleur à la 2e couleur, trait blanc au sommet
    rows = max(5, min(10, int(r.height() / (6 * c.s))))
    cols = max(8, int(r.width() / (9 * c.s)))
    cw, ch = r.width() / cols, r.height() / rows
    vals = c.hist(cols)
    p.setPen(Qt.NoPen)
    for i, v in enumerate(vals):
        lit = max(1, int(round(v * rows)))
        for j in range(rows):
            cell = QRectF(r.left() + i * cw + 1, r.bottom() - (j + 1) * ch + 1, cw - 2.5, ch - 2)
            if j < lit:
                p.setBrush(mix(c.col, c.col2, j / (rows - 1)))
            elif j == lit:
                p.setBrush(C("#FFFFFF", 0.9))
                cell = QRectF(cell.left(), cell.bottom() - 2, cell.width(), 2)
            else:
                p.setBrush(C("#1A2030"))
            p.drawRect(cell)


def m_mirror(p: QPainter, r: QRectF, c: GraphCtx):
    # Onde symétrique de part et d'autre d'un axe central
    n = 90
    vals = c.hist(n)
    mid = r.center().y()
    top = [QPointF(r.left() + r.width() * i / (n - 1), mid - (0.04 + 0.96 * v) * r.height() / 2)
           for i, v in enumerate(vals)]
    bot = [QPointF(q.x(), 2 * mid - q.y()) for q in reversed(top)]
    lg = QLinearGradient(0, r.top(), 0, r.bottom())
    for t, col in ((0, C(c.col, 0.75)), (0.5, C(c.col.darker(200), 0.25)), (1, C(c.col, 0.75))):
        lg.setColorAt(t, col)
    p.setPen(Qt.NoPen)
    p.setBrush(lg)
    p.drawPath(poly(top + bot))
    glow(p, _curve(top), c.col, 1.3 * c.s, 3 * c.s, layers=3)
    glow(p, _curve(bot), c.col, 1.3 * c.s, 3 * c.s, layers=3)
    p.setPen(pen(C("#FFFFFF", 0.5), 1, Qt.FlatCap))
    p.drawLine(QPointF(r.left(), mid), QPointF(r.right(), mid))


def m_terminal(p: QPainter, r: QRectF, c: GraphCtx):
    # Gros pixels, curseur qui clignote au bout de la courbe, lignes de balayage
    px = max(3.0, 5 * c.s)
    cols, rows = max(4, int(r.width() // px)), max(2, int(r.height() // px))
    vals = c.hist(cols)
    p.setPen(Qt.NoPen)
    for i, v in enumerate(vals):
        hq = max(1, int(round(v * rows)))
        x = r.left() + i * px
        p.setBrush(C(c.col, 0.20))
        p.drawRect(QRectF(x, r.bottom() - hq * px, px - 1, hq * px))
        p.setBrush(c.col.lighter(160))
        p.drawRect(QRectF(x, r.bottom() - hq * px, px - 1, px - 1))
    if int(c.t * 2) % 2 == 0:
        hq = max(1, int(round(vals[-1] * rows)))
        p.setBrush(c.col)
        p.drawRect(QRectF(r.left() + cols * px - px, r.bottom() - (hq + 1) * px, px - 1, px - 1))
    scanlines(p, r, 0.28, 3)


def m_hud_tape(p: QPainter, r: QRectF, c: GraphCtx):
    # Trace fine, équerres, échelle graduée à droite, valeur dans un curseur
    s = c.s
    pr = QRectF(r.left(), r.top(), r.width() - 44 * s, r.height())
    k = 8 * s
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(c.col, 1.3 * s, Qt.FlatCap, Qt.MiterJoin))
    for sx, sy, q in ((1, 1, pr.topLeft()), (-1, 1, pr.topRight()), (-1, -1, pr.bottomRight()),
                      (1, -1, pr.bottomLeft())):
        p.drawPath(poly([(q.x() + sx * k, q.y()), (q.x(), q.y()), (q.x(), q.y() + sy * k)], False))
    inner = pr.adjusted(4 * s, 5 * s, -4 * s, -5 * s)
    pts = _pts(c.hist(90), inner)
    glow(p, _curve(pts), c.col, 1.3 * s, 3 * s, layers=3)
    tx = pr.right() + 8 * s
    p.setPen(pen(c.col, 1.1 * s, Qt.FlatCap))
    p.drawLine(QPointF(tx, inner.top()), QPointF(tx, inner.bottom()))
    for i in range(11):
        y = inner.bottom() - inner.height() * i / 10
        p.drawLine(QPointF(tx, y), QPointF(tx + (7 if i % 5 == 0 else 3.5) * s, y))
    y = pts[-1].y()
    dash = pen(C(c.col, 0.6), 1, Qt.FlatCap)
    dash.setDashPattern([3, 3])
    p.setPen(dash)
    p.drawLine(pts[-1], QPointF(tx, y))
    box = poly([(tx + 2 * s, y), (tx + 8 * s, y - 8 * s), (tx + 40 * s, y - 8 * s), (tx + 40 * s, y + 8 * s),
                (tx + 8 * s, y + 8 * s)])
    p.setPen(pen(c.col, 1.2 * s))
    p.setBrush(c.col.darker(900))
    p.drawPath(box)
    # Valeur réelle (décimales du favori) : la police se réduit pour tenir dans la case
    label = c.now_text or c.bound(c.f)
    px = 10.5 * s
    adv = QFontMetricsF(font("Share Tech Mono", px, True)).horizontalAdvance(label)
    if adv > 31 * s:
        px = max(7.0, px * 31 * s / adv)
    text(p, QRectF(tx + 8 * s, y - 8 * s, 32 * s, 16 * s), label, "Share Tech Mono", px, c.val_col, True)


def m_tactical(p: QPainter, r: QRectF, c: GraphCtx):
    # Carte quadrillée à coordonnées, zone haute hachurée, cible sur la valeur
    s = c.s
    p.fillRect(r, C("#11160E"))
    pr = r.adjusted(12 * s, 10 * s, -4 * s, -4 * s)
    khaki = C("#A3B18A")
    step = max(1.0, pr.height() / 4)        # au moins 1 px : un graphique très bas aurait un pas nul
    nx = max(1, int(pr.width() // step))
    for i in range(nx + 1):
        x = pr.left() + i * step
        p.setPen(pen(C(khaki, 0.22), 1, Qt.FlatCap))
        p.drawLine(QPointF(x, pr.top()), QPointF(x, pr.bottom()))
        if x + step / 2 < pr.right():
            text(p, QRectF(x, pr.top() - 10 * s, step, 9 * s), "ABCDEFGHIJKLMNOP"[i % 16], "Share Tech Mono", 8 * s,
                 C(khaki, 0.7))
    for j in range(5):
        y = pr.top() + j * step
        p.setPen(pen(C(khaki, 0.22), 1, Qt.FlatCap))
        p.drawLine(QPointF(pr.left(), y), QPointF(pr.right(), y))
        if j < 4:
            text(p, QRectF(pr.left() - 11 * s, y, 10 * s, step), str(4 - j), "Share Tech Mono", 8 * s, C(khaki, 0.7))
    crit = QRectF(pr.left(), pr.top(), pr.width(), pr.height() * 0.2)
    zone = QPainterPath()
    zone.addRect(crit)
    hatch(p, zone, C(CRIT_RED, 0.30), 8 * s, 2 * s)
    dash = pen(C(CRIT_RED, 0.9), 1.1 * s, Qt.FlatCap)
    dash.setDashPattern([6, 4])
    p.setPen(dash)
    p.drawLine(crit.bottomLeft(), crit.bottomRight())
    pts = _pts(c.hist(60), pr)
    p.setPen(pen(c.col, 1.6 * s))
    p.setBrush(Qt.NoBrush)
    p.drawPath(_curve(pts))
    p.setPen(Qt.NoPen)
    p.setBrush(c.col)
    for q in pts[4:-3:8]:
        p.drawPath(poly([(q.x(), q.y() - 4 * s), (q.x() + 3.5 * s, q.y() + 2.5 * s), (q.x() - 3.5 * s,
                                                                                      q.y() + 2.5 * s)]))
    q = pts[-1]
    k = 6 * s
    p.setPen(pen("#FFFFFF", 1.3 * s, Qt.FlatCap, Qt.MiterJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(poly([(q.x(), q.y() - k), (q.x() + k, q.y()), (q.x(), q.y() + k), (q.x() - k, q.y())]))


def m_hologram(p: QPainter, r: QRectF, c: GraphCtx):
    # Aire en lignes qui scintillent, projetée en biais depuis un socle lumineux
    flick = 0.78 + 0.22 * hashf(int(c.t * 13), 2)
    pr = r.adjusted(14 * c.s, 2 * c.s, -4 * c.s, -6 * c.s)
    p.save()
    p.translate(pr.center())
    p.shear(-0.22, 0)
    p.translate(-pr.center())
    pts = _pts(c.hist(70), pr)
    p.save()
    p.setClipPath(_area(pts, pr.bottom()))
    # Toutes les lignes en un tracé, plus pâles vers le bas (un dégradé au lieu d'une couleur par ligne)
    y = pr.top()
    drift = (c.t * 6) % 3
    rows = QPainterPath()
    while y < pr.bottom():
        rows.moveTo(pr.left(), y + drift)
        rows.lineTo(pr.right(), y + drift)
        y += 3
    fade = QLinearGradient(0, pr.top(), 0, pr.bottom())
    fade.setColorAt(0, C(c.col, 0.75 * flick))
    fade.setColorAt(1, C(c.col, 0.25 * flick))
    p.strokePath(rows, QPen(QBrush(fade), 1.2, Qt.SolidLine, Qt.FlatCap))
    p.restore()
    glow(p, _curve(pts), C(c.col.lighter(150), flick), 1.4 * c.s, 4 * c.s, 1.3, layers=3)
    glow(p, line(pr.bottomLeft(), pr.bottomRight()), C(c.col, 0.9), 1.8 * c.s, 5 * c.s, 1.4, core=C("#FFFFFF"),
         layers=3)
    p.restore()


def m_constellation(p: QPainter, r: QRectF, c: GraphCtx):
    # Étoiles reliées par des traits fins ; la dernière brille
    p.setPen(Qt.NoPen)
    for k in range(30):
        p.setBrush(C("#FFFFFF", 0.15 + 0.35 * hashf(k, 3)))
        p.drawEllipse(QPointF(r.left() + hashf(k, 1) * r.width(), r.top() + hashf(k, 2) * r.height()), 0.8, 0.8)
    pr = r.adjusted(5 * c.s, 5 * c.s, -10 * c.s, -5 * c.s)
    pts = _pts(c.hist(14), pr)
    p.setPen(pen(C(c.col, 0.45), 1))
    p.setBrush(Qt.NoBrush)
    p.drawPath(_curve(pts))
    p.setPen(Qt.NoPen)
    for i, q in enumerate(pts):
        tw = 0.6 + 0.4 * math.sin(c.t * 2.3 + i * 1.9)
        p.setBrush(C("#FFFFFF", 0.5 + 0.5 * tw))
        p.drawPath(star4(q, (2 + 3 * hashf(i, 7)) * (0.8 + 0.4 * tw) * c.s))
    q = pts[-1]
    for rad, a in ((12, 0.10), (8, 0.2)):
        p.setBrush(C(c.col, a))
        p.drawEllipse(q, rad * c.s, rad * c.s)
    p.setBrush(C("#FFFFFF"))
    p.drawPath(star4(q, 8 * c.s))


def m_candles(p: QPainter, r: QRectF, c: GraphCtx):
    # Chandeliers : hausse dans la couleur, baisse dans la 2e couleur, mèches du mini au maxi
    _grid(p, r, "#FFFFFF", 4, 0.07)
    n = max(6, min(24, int(r.width() / (10 * c.s))))
    vals = c.hist(n * 6 + 1)
    cw = r.width() / n

    def Y(v):
        return r.bottom() - v * r.height()

    for j in range(n):
        sm = vals[j * 6:j * 6 + 7]
        o, cl, hi, lo = sm[0], sm[-1], max(sm), min(sm)
        col = c.col if cl >= o else c.col2
        x = r.left() + (j + 0.5) * cw
        p.setPen(pen(col, max(1.0, 1.1 * c.s), Qt.FlatCap))
        p.drawLine(QPointF(x, Y(hi)), QPointF(x, Y(lo)))
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        top, bot = Y(max(o, cl)), Y(min(o, cl))
        p.drawRect(QRectF(x - cw * 0.32, top, cw * 0.64, max(1.5, bot - top)))


def m_relief(p: QPainter, r: QRectF, c: GraphCtx):
    # Les secondes passées s'éloignent en crêtes de plus en plus pâles
    layers = 6
    for k in range(layers - 1, -1, -1):
        u = k / (layers - 1)
        rect = QRectF(r.left() + 12 * c.s * u, r.top() + r.height() * (0.42 - 0.42 * u) - 2,
                      r.width() - 24 * c.s * u, r.height() * 0.58)
        pts = _pts(c.hist(56, k * 0.12), rect)
        p.setPen(Qt.NoPen)
        p.setBrush(C("#0B0F18"))
        p.drawPath(_area(pts, rect.bottom() + r.height()))
        col = mix("#FFFFFF", c.col, u)
        col.setAlphaF(1.0 - 0.72 * u)
        p.setPen(pen(col, (1.8 - 0.9 * u) * c.s))
        p.setBrush(Qt.NoBrush)
        p.drawPath(_curve(pts))


def m_comet(p: QPainter, r: QRectF, c: GraphCtx):
    # Trait qui s'affine vers le passé, tête brillante et poussières
    p.setPen(Qt.NoPen)
    for k in range(20):
        p.setBrush(C("#FFFFFF", 0.12 + 0.3 * hashf(k, 3)))
        p.drawEllipse(QPointF(r.left() + hashf(k, 1) * r.width(), r.top() + hashf(k, 2) * r.height()), 0.8, 0.8)
    pr = r.adjusted(0, 3 * c.s, -12 * c.s, -3 * c.s)
    n = 80
    pts = _pts(c.hist(n), pr)
    for i in range(1, n):
        u = i / (n - 1)
        col = mix(c.col.darker(160), "#FFFFFF", u ** 2)
        col.setAlphaF(0.12 + 0.88 * u ** 1.3)
        p.setPen(pen(col, (0.5 + 2.8 * u ** 2) * c.s))
        p.drawLine(pts[i - 1], pts[i])
    tick = int(c.t * 12)
    p.setPen(Qt.NoPen)
    for j in range(12):
        q = pts[n - 2 - j * 2]
        d = (6 + j * 1.6) * c.s
        p.setBrush(C(c.col.lighter(150), 0.9 - j * 0.06))
        p.drawEllipse(q + QPointF((hashf(j, tick, 1) - 0.5) * d, (hashf(j, tick, 2) - 0.5) * d), 1.0, 1.0)
    q = pts[-1]
    for rad, a in ((12, 0.10), (8, 0.18), (5, 0.35), (2.6, 1.0)):
        p.setBrush(C("#FFFFFF" if rad < 4 else c.col.name(), a))
        p.drawEllipse(q, rad * c.s, rad * c.s)


def m_variometer(p: QPainter, r: QRectF, c: GraphCtx):
    # Barres de montée (couleur) et de descente (2e couleur), flèche de la tendance à droite
    s = c.s
    pr = r.adjusted(0, 0, -30 * s, 0)
    n = max(8, min(34, int(pr.width() / (6 * s))))
    vals = c.hist(n + 1)
    mid = pr.center().y()
    cw = pr.width() / n
    p.setPen(pen(C("#FFFFFF", 0.35), 1, Qt.FlatCap))
    p.drawLine(QPointF(pr.left(), mid), QPointF(pr.right(), mid))
    p.setPen(Qt.NoPen)
    for i in range(n):
        d = max(-1.0, min(1.0, (vals[i + 1] - vals[i]) * 5))
        hgt = abs(d) * pr.height() / 2
        p.setBrush(c.col if d >= 0 else c.col2)
        p.drawRect(QRectF(pr.left() + i * cw + 1, mid - hgt if d >= 0 else mid, cw - 2, max(1.0, hgt)))
    p.setPen(pen(C("#FFFFFF", 0.35), 1.1 * s))
    p.setBrush(Qt.NoBrush)
    p.drawPath(_curve(_pts(c.hist(50), pr)))
    up = c.f >= c.past(0.05)
    x = pr.right() + 6 * s
    p.setPen(Qt.NoPen)
    p.setBrush(c.col if up else c.col2)
    k = 10 * s
    p.drawPath(poly([(x + k, mid - 2 * k), (x + 2 * k, mid - 0.5 * k), (x, mid - 0.5 * k)] if up else
                    [(x + k, mid + 2 * k), (x + 2 * k, mid + 0.5 * k), (x, mid + 0.5 * k)]))


MODEL_GRAPHS = {"neon": m_neon, "oscilloscope": m_oscilloscope, "monitor": m_monitor, "polar_radar": m_polar_radar,
                "equalizer": m_equalizer, "mirror": m_mirror, "terminal": m_terminal, "hud_tape": m_hud_tape,
                "tactical": m_tactical, "hologram": m_hologram, "constellation": m_constellation, "candles": m_candles,
                "relief": m_relief, "comet": m_comet, "variometer": m_variometer}

ANIMATED_MODELS["graph"].update({"monitor": 15, "polar_radar": 15, "terminal": 5, "hologram": 10, "constellation": 10,
                                 "comet": 15})


def paint_model_graph(p: QPainter, style: str, r: QRectF, c: GraphCtx):
    p.save()
    try:
        MODEL_GRAPHS[style](p, r, c)
    finally:
        p.restore()


