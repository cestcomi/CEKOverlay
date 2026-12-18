# Outils de dessin des modèles (jauges, graphiques, horloges, cadres) : traits lumineux, arcs en degrés d'horloge,
# textes centrés, bruit et hasard stables (le même instant redonne le même dessin)
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap


def C(name, a: float | None = None) -> QColor:
    c = QColor(name)
    if a is not None:
        c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def mix(a, b, t: float) -> QColor:
    a, b = QColor(a), QColor(b)
    t = max(0.0, min(1.0, t))
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t), int(a.alpha() + (b.alpha() - a.alpha()) * t))


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def noise(t: float, seed: float) -> float:
    # Valeur lisse entre 0 et 1 : somme de sinusoïdes
    s = seed * 12.9898
    v = (math.sin(t * 0.31 + s) + 0.6 * math.sin(t * 0.83 + s * 1.7) + 0.35 * math.sin(t * 1.9 + s * 2.3)
         + 0.18 * math.sin(t * 4.3 + s * 3.1))
    return clamp(0.5 + v / 3.6)


def hashf(*xs) -> float:
    # Nombre entre 0 et 1, toujours le même pour les mêmes entrées
    h = 2166136261
    for x in xs:
        h ^= int(x * 7919) & 0xFFFFFFFF
        h = (h * 16777619) & 0xFFFFFFFF
    h ^= h >> 15
    h = (h * 2246822519) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 3266489917) & 0xFFFFFFFF
    h ^= h >> 16
    return h / 4294967296.0


def pol(c: QPointF, r: float, deg: float) -> QPointF:
    # Point à r du centre, deg degrés dans le sens des aiguilles depuis midi
    a = math.radians(deg)
    return QPointF(c.x() + r * math.sin(a), c.y() - r * math.cos(a))


def arc(c: QPointF, r: float, a0: float, a1: float) -> QPainterPath:
    # Arc de a0 à a1, en degrés d'horloge (0 = midi, sens des aiguilles)
    rect = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
    path = QPainterPath()
    path.arcMoveTo(rect, 90 - a0)
    path.arcTo(rect, 90 - a0, -(a1 - a0))
    return path


def sector(c: QPointF, r0: float, r1: float, a0: float, a1: float) -> QPainterPath:
    # Portion d'anneau entre deux rayons et deux angles d'horloge
    path = QPainterPath()
    ro = QRectF(c.x() - r1, c.y() - r1, 2 * r1, 2 * r1)
    ri = QRectF(c.x() - r0, c.y() - r0, 2 * r0, 2 * r0)
    path.arcMoveTo(ro, 90 - a0)
    path.arcTo(ro, 90 - a0, -(a1 - a0))
    path.arcTo(ri, 90 - a1, (a1 - a0))
    path.closeSubpath()
    return path


def pen(color, w: float = 1.0, cap=Qt.RoundCap, join=Qt.RoundJoin, style=Qt.SolidLine) -> QPen:
    q = QPen(color if isinstance(color, (QColor, QBrush)) else QColor(color), w)
    q.setCapStyle(cap)
    q.setJoinStyle(join)
    q.setStyle(style)
    return q


def glow(p: QPainter, path: QPainterPath, color, w: float, spread: float = 8.0, strength: float = 1.0,
         core=None, cap=Qt.RoundCap, layers: int = 6):
    # Trait lumineux : le même trait plusieurs fois, de plus en plus large et pâle, puis le trait, puis son cœur
    col = QColor(color)
    p.setBrush(Qt.NoBrush)
    for i in range(layers, 0, -1):
        g = QColor(col)
        g.setAlphaF(clamp(0.085 * strength * col.alphaF()))
        p.setPen(pen(g, w + 2.0 * spread * i / layers, cap))
        p.drawPath(path)
    p.setPen(pen(col, w, cap))
    p.drawPath(path)
    if core is not None:
        p.setPen(pen(core, max(0.8, w * 0.42), cap))
        p.drawPath(path)


def line(a: QPointF, b: QPointF) -> QPainterPath:
    path = QPainterPath(a)
    path.lineTo(b)
    return path


def poly(points, closed=True) -> QPainterPath:
    pts = [q if isinstance(q, QPointF) else QPointF(*q) for q in points]
    path = QPainterPath(pts[0])
    for q in pts[1:]:
        path.lineTo(q)
    if closed:
        path.closeSubpath()
    return path


def along(points, f0: float, f1: float, closed=True) -> QPainterPath:
    # Morceau d'une ligne brisée, de la fraction f0 à la fraction f1 de sa longueur ; sur une ligne fermée, un
    # morceau qui passe 1 continue depuis le début (une traînée qui fait le tour ne se coupe pas)
    if closed and f1 > 1.0 and f0 < 1.0:
        path = along(points, f0, 1.0, True)
        path.addPath(along(points, 0.0, min(f0, f1 - 1.0), True))
        return path
    pts = [q if isinstance(q, QPointF) else QPointF(*q) for q in points]
    if closed:
        pts = pts + [pts[0]]
    segs = [(pts[i], pts[i + 1], math.hypot(pts[i + 1].x() - pts[i].x(), pts[i + 1].y() - pts[i].y()))
            for i in range(len(pts) - 1)]
    total = sum(s[2] for s in segs) or 1.0
    path = QPainterPath()
    d0, d1, run, started = f0 * total, f1 * total, 0.0, False
    for a, b, ln in segs:
        if ln <= 0:
            continue
        lo, hi = max(d0, run), min(d1, run + ln)
        if hi > lo:
            pa = a + (b - a) * ((lo - run) / ln)
            pb = a + (b - a) * ((hi - run) / ln)
            if not started:
                path.moveTo(pa)
                started = True
            path.lineTo(pb)
        run += ln
    return path


def font(family: str, px: float, bold=False, spacing: float = 0.0) -> QFont:
    f = QFont(family)
    f.setPixelSize(max(6, int(round(px))))
    f.setBold(bold)
    if spacing:
        f.setLetterSpacing(QFont.PercentageSpacing, 100 + spacing)
    return f


def panel_font(family: str, px: float, bold: bool = False) -> QFont:
    # Police des jauges, graphiques et jauges linéaires : en pixels (7 au moins), arrondie au plus proche
    f = QFont(family)
    f.setBold(bold)
    f.setPixelSize(max(7, int(round(px))))
    return f


def text(p: QPainter, rect: QRectF, s: str, family: str, px: float, color, bold=False, align=Qt.AlignCenter,
         spacing: float = 0.0):
    p.setFont(font(family, px, bold, spacing))
    p.setPen(color if isinstance(color, QColor) else QColor(color))
    p.drawText(rect, int(align) | int(Qt.TextDontClip), s)


def ctext(p: QPainter, c: QPointF, s: str, family: str, px: float, color, bold=False, spacing=0.0):
    # Texte centré sur un point
    text(p, QRectF(c.x() - 400, c.y() - px, 800, 2 * px), s, family, px, color, bold, Qt.AlignCenter, spacing)


def draw_value_unit(p: QPainter, rect: QRectF, align, text: str, unit: str, value_color: str, unit_color: str | None):
    # Valeur suivie de son unité, la police du peintre : l'unité de sa propre couleur quand le bloc en a une (sinon tout
    # le texte de la couleur de la valeur)
    vc = QColor(value_color)
    uc = QColor(unit_color or "")
    if not unit or not uc.isValid() or not text.endswith(unit):
        p.setPen(vc)
        p.drawText(rect, align, text)
        return
    fm = QFontMetricsF(p.font())
    head = text[:-len(unit)]
    wh, wu = fm.horizontalAdvance(head), fm.horizontalAdvance(unit)
    if align & Qt.AlignRight:
        x = rect.right() - wh - wu
    elif align & Qt.AlignHCenter:
        x = rect.center().x() - (wh + wu) / 2
    else:
        x = rect.left()
    p.setPen(vc)
    p.drawText(QRectF(x, rect.top(), wh, rect.height()), Qt.AlignLeft | Qt.AlignVCenter, head)
    p.setPen(uc)
    p.drawText(QRectF(x + wh, rect.top(), wu + 1, rect.height()), Qt.AlignLeft | Qt.AlignVCenter, unit)


def vu_text(p: QPainter, rect: QRectF, value: str, unit: str, family: str, px: float, vcol, ucol, bold=False,
            align=Qt.AlignCenter):
    # « valeur unité » dans la zone, l'unité de sa couleur (ucol vide : tout de la couleur de la valeur)
    p.setFont(font(family, px, bold))
    vc = vcol.name(QColor.HexArgb) if isinstance(vcol, QColor) else vcol
    uc = ucol.name(QColor.HexArgb) if isinstance(ucol, QColor) else ucol
    draw_value_unit(p, rect, align, f"{value} {unit}".strip(), unit, vc, uc)


def vu_ctext(p: QPainter, c: QPointF, value: str, unit: str, family: str, px: float, vcol, ucol, bold=False):
    # La même, centrée sur un point
    vu_text(p, QRectF(c.x() - 400, c.y() - px, 800, 2 * px), value, unit, family, px, vcol, ucol, bold)


def glow_text(p: QPainter, c: QPointF, s: str, family: str, px: float, color, halo=None, spread: float = 6.0,
              bold=True, layers: int = 3, left: bool = False,
              unit: str = "", unit_color=None):
    # Texte plein, centré sur c (left : c est son bord gauche), avec un halo de couleur
    f = font(family, px, bold)
    fm = QFontMetricsF(f)
    path = QPainterPath()
    x = c.x() if left else c.x() - fm.horizontalAdvance(s) / 2
    path.addText(QPointF(x, c.y() + (fm.ascent() - fm.descent()) / 2), f, s)
    h = QColor(halo or color)
    p.setBrush(Qt.NoBrush)
    for i in range(layers, 0, -1):
        g = QColor(h)
        g.setAlphaF(0.12)
        p.setPen(pen(g, 2.0 * spread * i / layers))
        p.drawPath(path)
    p.setPen(Qt.NoPen)
    uc = QColor(unit_color or "")
    k = s.rfind(unit) if unit and uc.isValid() else -1
    if k < 0:
        p.setBrush(QColor(color))
        p.drawPath(path)
    else:
        # L'unité de sa propre couleur : le texte rempli en trois morceaux (avant, unité, après)
        base_y = c.y() + (fm.ascent() - fm.descent()) / 2
        for piece, start, col in ((s[:k], 0, color), (unit, k, uc), (s[k + len(unit):], k + len(unit), color)):
            if piece:
                sub = QPainterPath()
                sub.addText(QPointF(x + fm.horizontalAdvance(s[:start]), base_y), f, piece)
                p.setBrush(QColor(col))
                p.drawPath(sub)
    p.setBrush(Qt.NoBrush)


def sq(r: QRectF, pad: float = 6.0):
    # Centre et rayon du plus grand cercle dans la zone
    return r.center(), min(r.width(), r.height()) / 2.0 - pad


def rrect(r: QRectF, rad: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    return path


_SCAN_TILES: dict[tuple, QPixmap] = {}


def scanlines(p: QPainter, rect: QRectF, alpha: float = 0.22, step: float = 3.0, color="#000000"):
    # Lignes de balayage d'un vieil écran : un motif d'une ligne posé en une fois (une ligne tracée à la fois coûte
    # plusieurs millisecondes sur un grand dessin animé)
    n = max(1, int(round(step)))
    key = (n, color, round(alpha, 3))
    tile = _SCAN_TILES.get(key)
    if tile is None:
        tile = QPixmap(16, n)
        tile.fill(Qt.transparent)
        tp = QPainter(tile)
        tp.fillRect(0, 0, 16, 1, C(color, alpha))
        tp.end()
        if len(_SCAN_TILES) > 32:
            _SCAN_TILES.clear()
        _SCAN_TILES[key] = tile
    p.save()
    p.setBrushOrigin(QPointF(rect.left(), rect.top()))
    p.fillRect(rect, QBrush(tile))
    p.restore()


def hatch(p: QPainter, clip: QPainterPath, color, step: float = 8.0, w: float = 3.0, slant: float = 1.0):
    # Hachures en biais dans une forme
    b = clip.boundingRect()
    p.save()
    p.setClipPath(clip, Qt.IntersectClip)
    p.setPen(pen(color, w, Qt.FlatCap))
    x = b.left() - b.height() * abs(slant) - step
    while x < b.right() + step:
        p.drawLine(QPointF(x, b.bottom()), QPointF(x + b.height() * slant, b.top()))
        x += step
    p.restore()


def star4(c: QPointF, r: float, thin: float = 0.22) -> QPainterPath:
    # Étoile à quatre branches
    return poly([pol(c, r if k % 2 == 0 else r * thin, k * 45) for k in range(8)])
