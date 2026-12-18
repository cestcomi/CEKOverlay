# Modèles de jauges dessinés : un dessin par modèle, dans le carré de la jauge. La couleur de la jauge (orange puis
# rouge selon les seuils) et la 2e couleur du modèle ; la valeur dans la couleur de la valeur ; le titre reste celui
# du bloc (dessiné par le panneau, jamais dans le modèle)
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

from cekoverlay.ui.anim import ANIMATED_MODELS
from cekoverlay.ui.model_draw import (
    C,
    along,
    arc,
    ctext,
    glow,
    glow_text,
    hashf,
    hatch,
    line,
    mix,
    noise,
    pen,
    pol,
    poly,
    rrect,
    scanlines,
    sector,
    sq,
    text,
    vu_ctext,
)

GLITCH_PINK = "#FF2A6D"


class GaugeCtx:
    # Ce qu'un modèle dessine : fraction, texte de la valeur et unité, couleurs, instant de l'animation ; bound(f) :
    # la valeur de l'échelle à la fraction f, écrite comme les bornes ; state : angles cumulés du panneau
    def __init__(self, e: dict, item: dict, col: QColor, col2: str, val_col: QColor, t: float, state: dict,
                 bound):
        self.f = max(0.0, min(1.0, float(e.get("fraction") or 0.0)))
        self.text, self.unit, self.value = e.get("text", ""), e.get("unit", ""), e.get("value")
        self.off = bool(e.get("off"))          # source décochée : le texte de la valeur dit « OFF »
        self.col, self.col2, self.val_col = QColor(col), QColor(col2), QColor(val_col)
        self.face = QColor(item.get("face_color") or "#161A22")
        self.t, self._state, self.bound = t, state, bound
        uc = QColor(item.get("unit_color") or "")
        self._ucol = uc if uc.isValid() else None
        # Couleur « Valeur » du bloc : blanche par défaut ; seule une autre couleur, choisie, remplace celle d'un
        # modèle qui a sa propre teinte (chiffre sombre du Réacteur, vert des seuils de l'écran cathodique)
        vc = QColor(item.get("value_color") or "")
        self._vcol = vc if vc.isValid() and vc.name() != "#ffffff" else None

    def ucol(self, default) -> QColor:
        # Couleur de l'unité : celle du bloc, sinon celle du modèle
        return self._ucol if self._ucol is not None else default

    def vcol(self, default) -> QColor:
        # Couleur du chiffre d'un modèle qui a sa propre teinte (lisible sur son dessin) : celle choisie dans le
        # bloc, sinon celle du modèle
        return self._vcol if self._vcol is not None else default

    def label(self) -> str:
        return f"{self.text} {self.unit}".strip()

    def integ(self, key: str, rate: float) -> float:
        # Angle cumulé à une vitesse qui varie (une couronne ne saute pas quand sa vitesse change)
        last_t, acc = self._state.get(key, (self.t, 0.0))
        acc += rate * max(0.0, min(0.5, self.t - last_t))
        self._state[key] = (self.t, acc)
        return acc


def _sq(r: QRectF, k: float = 0.04):
    return sq(r, min(r.width(), r.height()) * k)


def m_neon_tube(p: QPainter, r: QRectF, c: GaugeCtx):
    # Anneau en tube lumineux, cœur blanc ; second tube intérieur qui grésille
    ctr, R = _sq(r, 0.05)
    p.setPen(pen(c.col.darker(420), R * 0.11))
    p.drawPath(arc(ctr, R * 0.86, -135, 135))
    if c.f > 0.01:
        glow(p, arc(ctr, R * 0.86, -135, -135 + 270 * c.f), c.col, R * 0.075, R * 0.20, 1.6, core=C("#FFF2FC"),
             layers=4)
    flick = 0.55 + 0.45 * (hashf(int(c.t * 9), 3) > 0.12)
    glow(p, arc(ctr, R * 0.66, -135, 135), C(c.col2, flick), R * 0.02, R * 0.08, 1.4, layers=3)
    glow_text(p, QPointF(ctr.x(), ctr.y() - R * 0.04), c.text, "Audiowide", R * 0.40, c.val_col, c.col, R * 0.10)
    ctext(p, QPointF(ctr.x(), ctr.y() + R * 0.33), c.unit, "Audiowide", R * 0.17, c.ucol(c.col2))


def m_reactor(p: QPainter, r: QRectF, c: GaugeCtx):
    # Cœur d'énergie qui pulse plus vite quand la valeur monte, couronne de secteurs, arcs qui tournent
    ctr, R = _sq(r)
    n = 14
    for k in range(n):
        a0 = k * 360 / n + 2
        lit = (k + 0.5) / n <= c.f
        p.setPen(pen(C(c.col, 0.9 if lit else 0.18), 1.2))
        p.setBrush(C(c.col, 0.55) if lit else c.col.darker(600))
        p.drawPath(sector(ctr, R * 0.62, R * 0.86, a0, a0 + 360 / n - 4))
    rot = c.integ("rot", 20 + 160 * c.f)
    for k in range(3):
        glow(p, arc(ctr, R * 0.95, rot + k * 120, rot + k * 120 + 50), C(c.col2, 0.9), R * 0.025, R * 0.06)
    pulse = 0.9 + 0.1 * math.sin(c.integ("pulse", 2 + 9 * c.f))
    rg = QRadialGradient(ctr, R * 0.55 * pulse)
    for t, col in ((0.0, C("#FFFFFF")), (0.35, c.col.lighter(170)), (0.6, C(c.col, 0.55)), (1.0, C(c.col, 0.0))):
        rg.setColorAt(t, col)
    p.setPen(Qt.NoPen)
    p.setBrush(rg)
    p.drawEllipse(ctr, R * 0.55 * pulse, R * 0.55 * pulse)
    dark = c.col.darker(500)
    ctext(p, QPointF(ctr.x(), ctr.y() - R * 0.03), c.text, "Orbitron", R * 0.30, c.vcol(dark), True)
    ctext(p, QPointF(ctr.x(), ctr.y() + R * 0.24), c.unit, "Orbitron", R * 0.13, c.ucol(dark), True)


def m_altimeter(p: QPainter, r: QRectF, c: GaugeCtx):
    # Cadran d'avion : graduations blanches, aiguille en flèche, compteur à rouleaux dont le dernier chiffre glisse
    ctr, R = _sq(r)
    p.setPen(pen("#3A3F47", R * 0.06))
    p.setBrush(c.face)
    p.drawEllipse(ctr, R * 0.95, R * 0.95)
    for k in range(51):
        a = -150 + 300 * k / 50
        major = k % 5 == 0
        p.setPen(pen("#FFFFFF", R * (0.028 if major else 0.012), Qt.FlatCap))
        p.drawLine(pol(ctr, R * 0.88, a), pol(ctr, R * (0.74 if major else 0.80), a))
        if k % 10 == 0:
            ctext(p, pol(ctr, R * 0.60, a), c.bound(k / 50), "Saira Condensed", R * 0.15, "#FFFFFF", True)
    v = c.value
    # Compteur entier ; une valeur négative garde son signe (« −05 »)
    digits = (c.text if c.off else (("−" if v < 0 else "") + f"{int(abs(v)):03d}") if isinstance(v, (int, float))
              else "---")
    frac = abs(v) - int(abs(v)) if isinstance(v, (int, float)) else 0.0
    n = len(digits)
    bh = R * 0.26
    bw = min(R * 0.20, R * 0.78 / n)
    x0, y0 = ctr.x() - bw * n / 2, ctr.y() - R * 0.46
    for i, dg in enumerate(digits):
        last = i == n - 1
        cell = QRectF(x0 + i * bw, y0, bw - 1, bh)
        p.setPen(Qt.NoPen)
        p.setBrush(C("#F1EFE6") if last else C("#1B1D21"))
        p.drawRect(cell)
        p.save()
        p.setClipRect(cell)
        col = "#111111" if last else c.vcol(C("#FFFFFF"))
        off = frac * bh if last and dg.isdigit() else 0
        text(p, cell.translated(0, -off), dg, "Saira Condensed", bh * 0.9, col, True)
        if off:
            text(p, cell.translated(0, bh - off), str((int(dg) + 1) % 10), "Saira Condensed", bh * 0.9, col, True)
        p.restore()
    p.setPen(pen("#6B7078", 1))
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(x0, y0, bw * n - 1, bh))
    ctext(p, QPointF(ctr.x(), ctr.y() + R * 0.30), c.unit, "Saira Condensed", R * 0.14, c.ucol(C("#C8CCD2")), True)
    a = -150 + 300 * c.f
    p.setPen(Qt.NoPen)
    p.setBrush(c.col)
    p.drawPath(poly([pol(ctr, R * 0.80, a), pol(ctr, R * 0.07, a + 90), pol(ctr, R * 0.22, a + 180),
                     pol(ctr, R * 0.07, a - 90)]))
    p.setBrush(C("#2A2D33"))
    p.drawEllipse(ctr, R * 0.07, R * 0.07)


def m_glitch(p: QPainter, r: QRectF, c: GaugeCtx):
    # Arc en blocs qui sautent par moments, doubles décalés dans la 2e couleur et en rose, chiffre qui se décale
    ctr, R = _sq(r, 0.05)
    n = 20
    tick = int(c.t * 7)
    for dx, col, al in ((-R * 0.03, c.col2, 0.75), (R * 0.03, C(GLITCH_PINK), 0.75), (0, c.col, 1.0)):
        for k in range(n):
            lit = (k + 0.5) / n <= c.f
            if not lit and dx:
                continue
            jump = (hashf(tick, k) > 0.86) * (hashf(tick, k, 5) - 0.5) * R * 0.22
            a0 = -135 + 270 * k / n + 1.5
            p.setPen(pen(C(col, al) if lit else c.col.darker(500), R * 0.13, Qt.FlatCap))
            p.drawPath(arc(QPointF(ctr.x() + dx, ctr.y()), R * 0.84 + jump, a0, a0 + 270 / n - 3))
    burst = hashf(int(c.t * 3), 9) > 0.72
    for dx, col in ((-R * 0.035, C(c.col2, 0.8)), (R * 0.035, C(GLITCH_PINK, 0.8)), (0, c.val_col)):
        sh = (hashf(tick, 77) - 0.5) * R * 0.12 if burst and dx == 0 else 0
        ctext(p, QPointF(ctr.x() + dx + sh, ctr.y() - R * 0.05), c.text, "Chakra Petch", R * 0.42, col, True)
    ctext(p, QPointF(ctr.x(), ctr.y() + R * 0.30), c.unit, "Chakra Petch", R * 0.15, c.ucol(c.col), True)
    if burst:
        y = ctr.y() - R * 0.3 + hashf(tick, 4) * R * 0.5
        p.fillRect(QRectF(ctr.x() - R * 0.5, y, R * (0.4 + hashf(tick, 6) * 0.6), max(1.0, R * 0.02)),
                   C(c.col2, 0.8))


def m_equalizer(p: QPainter, r: QRectF, c: GaugeCtx):
    # Bâtons lumineux en rond qui dansent jusqu'à la valeur, de la couleur à la 2e couleur
    ctr, R = _sq(r)
    n = 44
    mid = mix(c.col, c.col2, 0.5)
    for k in range(n):
        u = k / n
        lit = u <= c.f
        col = mix(c.col, mid, u * 2) if u < 0.5 else mix(mid, c.col2, (u - 0.5) * 2)
        ln = R * (0.10 + 0.30 * noise(c.t * 4 + k * 1.7, k)) if lit else R * 0.07
        path = line(pol(ctr, R * 0.56, k * 360 / n), pol(ctr, R * 0.56 + ln, k * 360 / n))
        if lit:
            glow(p, path, col, R * 0.045, R * 0.05, 0.9, cap=Qt.FlatCap, layers=3)
        else:
            p.setPen(pen(mid.darker(350), R * 0.045, Qt.FlatCap))
            p.drawPath(path)
    p.setPen(pen(C(mid, 0.5), 1))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(ctr, R * 0.50, R * 0.50)
    glow_text(p, QPointF(ctr.x(), ctr.y() - R * 0.05), c.text, "Audiowide", R * 0.30, c.val_col, c.col, R * 0.08)
    ctext(p, QPointF(ctr.x(), ctr.y() + R * 0.24), c.unit, "Audiowide", R * 0.13, c.ucol(c.col2))


def m_turbine(p: QPainter, r: QRectF, c: GaugeCtx):
    # Pales qui tournent d'autant plus vite que la valeur est haute, arc lumineux autour
    ctr, R = _sq(r)
    p.setPen(pen(C("#1B2A38"), R * 0.05, Qt.FlatCap))
    p.drawPath(arc(ctr, R * 0.95, -135, 135))
    glow(p, arc(ctr, R * 0.95, -135, -135 + 270 * c.f), c.col, R * 0.05, R * 0.08, cap=Qt.FlatCap)
    lg = QLinearGradient(ctr.x() - R, ctr.y() - R, ctr.x() + R, ctr.y() + R)
    for t, col in ((0, "#7C8797"), (0.5, "#1C222B"), (1, "#5A6472")):
        lg.setColorAt(t, C(col))
    p.setPen(QPen(QBrush(lg), R * 0.08))
    p.setBrush(C("#07090D"))
    p.drawEllipse(ctr, R * 0.80, R * 0.80)
    rot = c.integ("spin", 30 + 620 * c.f)
    p.setPen(Qt.NoPen)
    for k in range(11):
        a = rot + k * 360 / 11
        path = QPainterPath(pol(ctr, R * 0.34, a))
        path.quadTo(pol(ctr, R * 0.60, a + 26), pol(ctr, R * 0.74, a + 16))
        path.lineTo(pol(ctr, R * 0.74, a + 34))
        path.quadTo(pol(ctr, R * 0.56, a + 44), pol(ctr, R * 0.34, a + 20))
        path.closeSubpath()
        g = QLinearGradient(pol(ctr, R * 0.34, a), pol(ctr, R * 0.74, a + 30))
        g.setColorAt(0, C("#56687D"))
        g.setColorAt(1, C("#C4D2E2"))
        p.setBrush(g)
        p.drawPath(path)
    rg = QRadialGradient(QPointF(ctr.x() - R * 0.1, ctr.y() - R * 0.1), R * 0.4)
    rg.setColorAt(0, C("#39424F"))
    rg.setColorAt(1, C("#0B0E13"))
    p.setBrush(rg)
    p.setPen(pen(C(c.col, 0.7), max(1.0, R * 0.012)))
    p.drawEllipse(ctr, R * 0.36, R * 0.36)
    ctext(p, QPointF(ctr.x(), ctr.y() - R * 0.03), c.text, "Rajdhani", R * 0.32, c.val_col, True)
    ctext(p, QPointF(ctr.x(), ctr.y() + R * 0.19), c.unit, "Rajdhani", R * 0.14, c.ucol(c.col), True)


def m_armor(p: QPainter, r: QRectF, c: GaugeCtx):
    # Arc de plaques blindées ; les trois dernières dans la 2e couleur, hachurées jaune tant qu'elles sont éteintes
    ctr, R = _sq(r)
    ctr = QPointF(ctr.x(), ctr.y() + r.height() * 0.16)
    R *= 1.10
    n = 12
    for k in range(n):
        a0 = -105 + 210 * k / n + 1.2
        a1 = a0 + 210 / n - 2.4
        path = sector(ctr, R * 0.66, R * 0.92, a0, a1)
        crit = k >= n - 3
        lit = (k + 0.5) / n <= c.f
        p.setPen(pen(C("#0B0D08"), 1))
        p.setBrush((c.col2 if crit else c.col) if lit else C("#262C1C"))
        p.drawPath(path)
        if crit and not lit:
            hatch(p, path, C("#FCEE0A", 0.75), max(4.0, R * 0.07), max(1.5, R * 0.024), 0.9)
        if lit:
            p.setPen(Qt.NoPen)
            p.setBrush(C("#FFFFFF", 0.16))
            p.drawPath(sector(ctr, R * 0.86, R * 0.92, a0, a1))
    p.setPen(pen("#0B0D08", 1))
    p.setBrush(C("#59633F"))
    for a in (-109, 109):
        p.drawEllipse(pol(ctr, R * 0.79, a), R * 0.04, R * 0.04)
    ctext(p, QPointF(ctr.x(), ctr.y() - R * 0.20), c.text, "Saira Stencil One", R * 0.40, c.val_col)
    ctext(p, QPointF(ctr.x(), ctr.y() + R * 0.12), c.unit, "Saira Stencil One", R * 0.14, c.ucol(C("#A3B18A")))


def m_power_reserve(p: QPainter, r: QRectF, c: GaugeCtx):
    # Cadran d'horlogerie : fond guilloché, index dorés, aiguille dauphine
    ctr, R = _sq(r)
    gold = c.col
    p.setPen(pen(gold, R * 0.035))
    p.setBrush(c.face)
    p.drawEllipse(ctr, R * 0.95, R * 0.95)
    p.setBrush(Qt.NoBrush)
    p.save()
    clip = QPainterPath()
    clip.addEllipse(ctr, R * 0.90, R * 0.90)
    p.setClipPath(clip)
    p.setPen(pen(C(gold, 0.10), 0.8))
    for k in range(30):
        p.drawEllipse(pol(ctr, R * 0.42, k * 12), R * 0.46, R * 0.46)
    p.restore()
    pivot = QPointF(ctr.x(), ctr.y() + R * 0.38)
    for k in range(21):
        a = -60 + 6 * k
        major = k % 5 == 0
        p.setPen(pen(gold if major else C(gold, 0.7), R * (0.02 if major else 0.01), Qt.FlatCap))
        p.drawLine(pol(pivot, R * 1.14, a), pol(pivot, R * (1.02 if major else 1.07), a))
        if major:
            ctext(p, pol(pivot, R * 0.90, a), c.bound(k / 20), "Old Standard TT", R * 0.12, C("#E9DFC2"))
    p.setPen(pen(C("#FF3B30", 0.9), R * 0.025, Qt.FlatCap))
    p.drawPath(arc(pivot, R * 1.17, 42, 60))
    a = -60 + 120 * c.f
    hand = poly([pol(pivot, R * 1.08, a), pol(pivot, R * 0.05, a + 90), pol(pivot, R * 0.12, a + 180),
                 pol(pivot, R * 0.05, a - 90)])
    p.setPen(Qt.NoPen)
    p.setBrush(C("#000000", 0.4))
    p.drawPath(hand.translated(1.5, 2))
    lg = QLinearGradient(pol(pivot, R * 0.05, a - 90), pol(pivot, R * 0.05, a + 90))
    lg.setColorAt(0, gold.lighter(150))
    lg.setColorAt(0.5, gold.lighter(150))
    lg.setColorAt(0.51, gold.darker(160))
    lg.setColorAt(1, gold.darker(160))
    p.setBrush(lg)
    p.drawPath(hand)
    p.setBrush(gold)
    p.drawEllipse(pivot, R * 0.035, R * 0.035)
    vu_ctext(p, QPointF(ctr.x(), ctr.y() + R * 0.66), c.text, c.unit, "Old Standard TT", R * 0.19, c.val_col,
             c.ucol(None), True)


def m_crt(p: QPainter, r: QRectF, c: GaugeCtx):
    # Vieux moniteur : barre en blocs, gros chiffre avec un curseur qui clignote, lignes de balayage
    scr = r.adjusted(r.width() * 0.05, r.height() * 0.12, -r.width() * 0.05, -r.height() * 0.12)
    path = rrect(scr, scr.height() * 0.08)
    rg = QRadialGradient(scr.center(), scr.width() * 0.7)
    rg.setColorAt(0, c.col.darker(800))
    rg.setColorAt(1, c.col.darker(2500))
    p.setPen(pen(c.col.darker(400), 2))
    p.setBrush(rg)
    p.drawPath(path)
    p.save()
    p.setClipPath(path)
    col = C(c.col, 0.88 + 0.12 * hashf(int(c.t * 20), 1))
    x, w = scr.left() + scr.width() * 0.07, scr.width() * 0.86
    px = scr.height() * 0.15
    text(p, QRectF(x, scr.top() + scr.height() * 0.06, w, px + 4), "> " + ("TEMP" if c.unit == "°C" else "VAL"),
         "VT323", px, col, align=Qt.AlignLeft | Qt.AlignVCenter)
    n = 18
    bw = w / n
    by = scr.top() + scr.height() * 0.08 + px + 6
    bh = scr.height() * 0.17
    for k in range(n):
        cell = QRectF(x + k * bw + 1, by, bw - 2.5, bh)
        if (k + 0.5) / n <= c.f:
            p.fillRect(cell, col)
        else:
            p.setPen(pen(C(c.col, 0.35), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(cell.adjusted(0.5, 0.5, -0.5, -0.5))
    cursor = "_" if int(c.t * 2) % 2 == 0 else " "
    glow_text(p, QPointF(x, by + bh + scr.height() * 0.27), f"{c.label()}{cursor}", "VT323", scr.height() * 0.40,
              c.vcol(col), c.col, scr.height() * 0.03, False, left=True, unit=c.unit, unit_color=c.ucol(None))
    scanlines(p, scr, 0.30, 3)
    p.restore()


def m_circuit(p: QPainter, r: QRectF, c: GaugeCtx):
    # Puce au centre, pistes qui s'allument une à une, impulsions qui y circulent
    ctr, R = _sq(r)
    chip = QRectF(ctr.x() - R * 0.40, ctr.y() - R * 0.30, R * 0.80, R * 0.60)
    traces = []
    for side in range(4):
        for i in range(4):
            u = (i + 0.5) / 4
            if side == 0:
                a = QPointF(chip.left() + chip.width() * u, chip.top())
                b = QPointF(a.x(), a.y() - R * 0.22)
                e = QPointF(a.x() + (u - 0.5) * R * 0.9, ctr.y() - R * 0.92)
            elif side == 1:
                a = QPointF(chip.right(), chip.top() + chip.height() * u)
                b = QPointF(a.x() + R * 0.18, a.y())
                e = QPointF(ctr.x() + R * 0.95, a.y() + (u - 0.5) * R * 1.1)
            elif side == 2:
                a = QPointF(chip.right() - chip.width() * u, chip.bottom())
                b = QPointF(a.x(), a.y() + R * 0.22)
                e = QPointF(a.x() - (u - 0.5) * R * 0.9, ctr.y() + R * 0.92)
            else:
                a = QPointF(chip.left(), chip.bottom() - chip.height() * u)
                b = QPointF(a.x() - R * 0.18, a.y())
                e = QPointF(ctr.x() - R * 0.95, a.y() - (u - 0.5) * R * 1.1)
            mid = QPointF(e.x(), b.y()) if side in (1, 3) else QPointF(b.x(), e.y())
            traces.append([a, b, b + (mid - b) * 0.55, e])
    n = len(traces)
    dim = c.col.darker(450)
    w = max(1.0, R * 0.016)
    for k, tr_ in enumerate(traces):
        lit = (k + 0.5) / n <= c.f
        path = poly(tr_, False)
        if lit:
            glow(p, path, c.col, w, R * 0.04, layers=3, cap=Qt.FlatCap)
            u = (c.t * 0.8 + k * 0.37) % 1
            p.setPen(Qt.NoPen)
            p.setBrush(C("#FFFFFF"))
            p.drawEllipse(along(tr_, max(0.0, u - 0.01), max(0.01, u), False).currentPosition(), w * 1.2, w * 1.2)
        else:
            p.setPen(pen(dim, w, Qt.FlatCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.setPen(pen(c.col if lit else dim, w))
        p.setBrush(C(c.col, 0.9) if lit else c.col.darker(1200))
        p.drawEllipse(tr_[-1], R * 0.045, R * 0.045)
    p.setPen(pen(c.col, w))
    p.setBrush(c.col.darker(1200))
    p.drawRoundedRect(chip, R * 0.05, R * 0.05)
    text(p, chip.adjusted(0, 0, 0, -chip.height() * 0.28), c.text, "Share Tech Mono", R * 0.30, c.val_col, True)
    text(p, chip.adjusted(0, chip.height() * 0.60, 0, -2), c.unit, "Share Tech Mono", R * 0.13, c.ucol(c.col))


MODEL_GAUGES = {"neon_tube": m_neon_tube, "reactor": m_reactor, "altimeter": m_altimeter, "glitch": m_glitch,
                "equalizer": m_equalizer, "turbine": m_turbine, "armor": m_armor, "power_reserve": m_power_reserve,
                "crt": m_crt, "circuit": m_circuit}


def paint_model_gauge(p: QPainter, style: str, r: QRectF, ctx: GaugeCtx):
    p.save()
    try:
        MODEL_GAUGES[style](p, r, ctx)
    finally:
        p.restore()


# Modèles animés et leur cadence (images par seconde)
ANIMATED_MODELS["gauge"].update({"neon_tube": 10, "reactor": 15, "glitch": 10, "equalizer": 10, "turbine": 15, "crt": 5,
                                 "circuit": 10})
