# Graphiques et jauges linéaires à deux capteurs : un dessin par modèle, dans tout le panneau du bloc. a et b sont
# les deux capteurs (nom, texte de la valeur, couleur, fraction ou points, échelle) ; chacun garde sa couleur (celle
# du bloc pour le premier, celle du second capteur pour l'autre). Les panneaux (panels.py) préparent ces données.
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen

from cekoverlay.ui.model_draw import C as _alpha
from cekoverlay.ui.model_draw import draw_value_unit, pen
from cekoverlay.ui.model_draw import panel_font as _font

TRACK = QColor(255, 255, 255, 36)
GRID = QColor(255, 255, 255, 34)
AXIS = QColor(255, 255, 255, 50)
TUBE_BG = QColor("#0E1320")


def _text(p: QPainter, rect: QRectF, text: str, font: QFont, color, align=Qt.AlignCenter):
    p.setFont(font)
    p.setPen(QColor(color))
    p.drawText(rect, align, QFontMetricsF(font).elidedText(text, Qt.ElideRight, max(1.0, rect.width())))


def _vtext(p: QPainter, rect: QRectF, e: dict, value: str, font: QFont, align):
    # Chiffre d'un capteur suivi de son unité : l'unité de sa couleur « Unités » (sinon celle du chiffre)
    if not value:
        return
    own = e.get("unit_color") or ""
    if not own or not e.get("unit"):
        _text(p, rect, value, font, e["value_color"], align)
        return
    p.setFont(font)
    draw_value_unit(p, rect, int(align), value, e["unit"], QColor(e["value_color"]).name(QColor.HexArgb), own)


def _pen(color, width: float, cap=Qt.RoundCap, style=Qt.SolidLine) -> QPen:
    return pen(color, width, cap, Qt.RoundJoin, style)


# ---------------------------------------------------------------------------
# Graphiques. e["pts"] : [(x de 0 à 1 dans la durée affichée, valeur)] ; e["lo"], e["hi"] : son échelle.
# pairs : [(x, valeur a ou None, valeur b ou None)], les deux capteurs au même instant (empilées, écart, nuage)
# ---------------------------------------------------------------------------

def _pair(p, rect: QRectF, lead: str, value: str, f: QFont, color, e: dict, right: bool):
    # « ● Nom 62 °C » : le repère et le nom dans la couleur du capteur, le chiffre dans sa couleur « Valeur » ;
    # collés à gauche, ou à droite (le chiffre au bord)
    fm = QFontMetricsF(f)
    gap = fm.horizontalAdvance(" ") if lead and value else 0.0
    al = (Qt.AlignRight if right else Qt.AlignLeft) | Qt.AlignVCenter
    if right:
        if value:
            _vtext(p, rect, e, value, f, al)
        if lead:
            _text(p, rect.adjusted(0, 0, -(fm.horizontalAdvance(value) + gap), 0), lead, f, color, al)
    else:
        # Le nom raccourci laisse la place du chiffre, posé juste après lui (jamais sur l'autre capteur)
        room = max(1.0, rect.width() - (fm.horizontalAdvance(value) + gap if value else 0.0))
        lead = fm.elidedText(lead, Qt.ElideRight, room) if lead else ""
        if lead:
            _text(p, rect, lead, f, color, al)
        if value:
            _vtext(p, rect.adjusted(fm.horizontalAdvance(lead) + gap, 0, 0, 0), e, value, f, al)


def _head(p, r, s, family, a, b, show, left="● ", right="● ") -> QRectF:
    # En-tête : capteur 1 à gauche, capteur 2 à droite (repère et nom dans sa couleur, chiffre dans sa couleur
    # « Valeur ») ; renvoie la zone du dessin
    pad = max(2.0, 3 * s)
    head = max(10.0, 15 * s) if show else 0.0
    if show:
        hr = QRectF(r.left() + pad, r.top() + pad, r.width() - 2 * pad, head)
        f = _font(family, 11 * s, True)
        half = QRectF(hr.left(), hr.top(), hr.width() / 2 - 2 * s, hr.height())
        for e, mark, rt in ((a, left, False), (b, right, True)):
            _pair(p, half, (mark + e.get("name", "")).rstrip(), e.get("text", ""), f, e["color"],
                  dict(e, value_color=e.get("value_color") or e["color"]), rt)
            half.moveLeft(hr.center().x() + 2 * s)
    top = r.top() + pad + head + (2 * s if show else 0.0)
    return QRectF(r.left() + pad, top, max(4.0, r.width() - 2 * pad), max(4.0, r.bottom() - pad - top))


def _grid(p, pr, grid: bool):
    if not grid:
        return
    p.setPen(_pen(GRID, 1, Qt.FlatCap, Qt.DotLine))
    for k in (1, 2, 3):
        y = pr.top() + pr.height() * k / 4.0
        p.drawLine(QPointF(pr.left(), y), QPointF(pr.right(), y))
    p.setPen(_pen(AXIS, 1, Qt.FlatCap))
    p.drawLine(pr.bottomLeft(), pr.bottomRight())


def _ys(e: dict, pr: QRectF, lo=None, hi=None) -> list:
    lo = e["lo"] if lo is None else lo
    hi = e["hi"] if hi is None else hi
    span = hi - lo if hi > lo else 1.0
    return [QPointF(pr.left() + x * pr.width(), pr.bottom() - max(0.0, min(1.0, (v - lo) / span)) * pr.height())
            for x, v in e["pts"]]


def _curve(p, pts, color, lw, dot=True):
    if len(pts) < 2:
        return
    path = QPainterPath(pts[0])
    for q in pts[1:]:
        path.lineTo(q)
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(color, lw))
    p.drawPath(path)
    if dot:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(pts[-1], lw * 1.35, lw * 1.35)


def _area(p, pts, base_y, color, alpha):
    if len(pts) < 2:
        return
    path = QPainterPath(QPointF(pts[0].x(), base_y))
    for q in pts:
        path.lineTo(q)
    path.lineTo(pts[-1].x(), base_y)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(_alpha(color, alpha))
    p.drawPath(path)


def _bounds(p, pr, s, family, e, side):
    # Bas et haut de l'échelle d'un capteur, d'un côté du dessin, dans sa couleur
    f = _font(family, 8.5 * s)
    w = 26 * s
    x = pr.left() - w - 2 * s if side == "left" else pr.right() + 2 * s
    al = (Qt.AlignRight if side == "left" else Qt.AlignLeft) | Qt.AlignVCenter
    for k, v in ((0, e["lo"]), (1, e["hi"])):
        y = pr.bottom() - pr.height() * k
        _text(p, QRectF(x, y - 6 * s, w, 12 * s), e["fmt"](v), f, e["color"], al)


def paint_duo_graph(p: QPainter, style: str, r: QRectF, s: float, family: str, unit_color: str, a: dict, b: dict,
                    pairs: list, show_head: bool, grid: bool, waiting: str, waiting_color: str = ""):
    p.setRenderHint(QPainter.Antialiasing)
    lw = max(1.2, 1.8 * s)
    if style == "duo_mirror":
        pr = _head(p, r, s, family, a, b, show_head, "▲ ", "▼ ")
    else:
        pr = _head(p, r, s, family, a, b, show_head)
    if style == "duo_scales":
        pr = pr.adjusted(28 * s, 0, -28 * s, 0)
    if style == "duo_scatter":
        pr = pr.adjusted(16 * s, 0, 0, -14 * s)
    if not a["pts"] and not b["pts"]:
        _text(p, pr, waiting, _font(family, 10 * s), waiting_color or unit_color)
        return
    if style == "duo_lines":
        _grid(p, pr, grid)
        _curve(p, _ys(b, pr), b["color"], lw)
        _curve(p, _ys(a, pr), a["color"], lw)
    elif style == "duo_scales":
        _grid(p, pr, grid)
        _curve(p, _ys(b, pr), b["color"], lw)
        _curve(p, _ys(a, pr), a["color"], lw)
        _bounds(p, pr, s, family, a, "left")
        _bounds(p, pr, s, family, b, "right")
        for e, x in ((a, pr.left()), (b, pr.right())):
            p.setPen(_pen(_alpha(e["color"], 0.6), 1, Qt.FlatCap))
            p.drawLine(QPointF(x, pr.top()), QPointF(x, pr.bottom()))
    elif style == "duo_mirror":
        mid = pr.center().y()
        half = QRectF(pr.left(), pr.top(), pr.width(), pr.height() / 2)
        up = _ys(a, half)
        low = QRectF(pr.left(), mid, pr.width(), pr.height() / 2)
        dn = [QPointF(q.x(), mid + (half.bottom() - q.y())) for q in _ys(b, half)]
        _area(p, up, mid, a["color"], 0.30)
        _area(p, dn, mid, b["color"], 0.30)
        _curve(p, up, a["color"], lw, False)
        _curve(p, dn, b["color"], lw, False)
        p.setPen(_pen(_alpha("#FFFFFF", 0.5), 1, Qt.FlatCap))
        p.drawLine(QPointF(low.left(), mid), QPointF(low.right(), mid))
    elif style == "duo_stack":
        _grid(p, pr, grid)
        both = [(x, va, vb) for x, va, vb in pairs if va is not None and vb is not None]
        hi = max([max(0.0, va) + max(0.0, vb) for _x, va, vb in both] or [1.0]) * 1.1 or 1.0
        low = [QPointF(pr.left() + x * pr.width(), pr.bottom() - max(0.0, va) / hi * pr.height())
               for x, va, _vb in both]
        top = [QPointF(pr.left() + x * pr.width(), pr.bottom() - (max(0.0, va) + max(0.0, vb)) / hi * pr.height())
               for x, va, vb in both]
        if len(both) >= 2:
            band = QPainterPath(top[0])
            for q in top[1:] + list(reversed(low)):
                band.lineTo(q)
            band.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(_alpha(b["color"], 0.45))
            p.drawPath(band)
            _area(p, low, pr.bottom(), a["color"], 0.50)
            _curve(p, low, a["color"], lw, False)
            _curve(p, top, b["color"], lw)
    elif style == "duo_gap":
        _grid(p, pr, grid)
        both = [(x, va, vb) for x, va, vb in pairs if va is not None and vb is not None]
        span = a["hi"] - a["lo"] if a["hi"] > a["lo"] else 1.0

        def Y(v):
            return pr.bottom() - max(0.0, min(1.0, (v - a["lo"]) / span)) * pr.height()

        p.setPen(Qt.NoPen)
        for (x0, a0, b0), (x1, a1, b1) in zip(both, both[1:]):
            above = a0 + a1 >= b0 + b1
            p.setBrush(_alpha(a["color"] if above else b["color"], 0.32))
            path = QPainterPath(QPointF(pr.left() + x0 * pr.width(), Y(a0)))
            path.lineTo(pr.left() + x1 * pr.width(), Y(a1))
            path.lineTo(pr.left() + x1 * pr.width(), Y(b1))
            path.lineTo(pr.left() + x0 * pr.width(), Y(b0))
            path.closeSubpath()
            p.drawPath(path)
        # Écart : les deux courbes sur l'échelle du capteur 1, comme la zone colorée qui les relie
        _curve(p, _ys(b, pr, a["lo"], a["hi"]), b["color"], lw)
        _curve(p, _ys(a, pr), a["color"], lw)
        if both:
            d = both[-1][1] - both[-1][2]
            box = QRectF(pr.center().x() - 34 * s, pr.top() + 2 * s, 68 * s, 16 * s)
            p.setPen(Qt.NoPen)
            p.setBrush(_alpha(TUBE_BG, 0.85))
            p.drawRoundedRect(box, 4 * s, 4 * s)
            _text(p, box, a["gap"](d), _font(family, 10 * s, True), a["color"] if d >= 0 else b["color"])
    elif style == "duo_scatter":
        p.setPen(_pen(AXIS, 1, Qt.FlatCap))
        p.drawLine(pr.bottomLeft(), pr.bottomRight())
        p.drawLine(pr.bottomLeft(), pr.topLeft())
        p.setPen(_pen(GRID, 1, Qt.FlatCap, Qt.DotLine))
        for k in (1, 2, 3):
            x = pr.left() + pr.width() * k / 4.0
            y = pr.top() + pr.height() * k / 4.0
            p.drawLine(QPointF(x, pr.top()), QPointF(x, pr.bottom()))
            p.drawLine(QPointF(pr.left(), y), QPointF(pr.right(), y))
        both = [(va, vb) for _x, va, vb in pairs if va is not None and vb is not None]
        sa = a["hi"] - a["lo"] if a["hi"] > a["lo"] else 1.0
        sb = b["hi"] - b["lo"] if b["hi"] > b["lo"] else 1.0
        pts = [QPointF(pr.left() + max(0.0, min(1.0, (va - a["lo"]) / sa)) * pr.width(),
                       pr.bottom() - max(0.0, min(1.0, (vb - b["lo"]) / sb)) * pr.height()) for va, vb in both]
        n = len(pts)
        for i, q in enumerate(pts):
            u = (i + 1) / n
            if i:
                p.setPen(_pen(_alpha("#FFFFFF", 0.08 + 0.25 * u), 1))
                p.drawLine(pts[i - 1], q)
            p.setPen(Qt.NoPen)
            c = QColor(a["color"])
            c.setAlphaF(0.15 + 0.85 * u)
            p.setBrush(c)
            p.drawEllipse(q, (1.3 + 1.3 * u) * s, (1.3 + 1.3 * u) * s)
        if pts:
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(pts[-1], 3.5 * s, 3.5 * s)
        f = _font(family, 9 * s, True)
        _text(p, QRectF(pr.left(), pr.bottom() + 1 * s, pr.width(), 12 * s), a.get("name", "") + "  →", f,
              a["color"])
        p.save()
        p.translate(pr.left() - 9 * s, pr.center().y())
        p.rotate(-90)
        _text(p, QRectF(-pr.height() / 2, -6 * s, pr.height(), 12 * s), b.get("name", "") + "  →", f, b["color"])
        p.restore()


# ---------------------------------------------------------------------------
# Jauges linéaires. e["f"] : fraction de 0 à 1 ; e["lo_text"], e["hi_text"] : bornes de son échelle
# ---------------------------------------------------------------------------

def _bar(p, rect, f, color, rad):
    p.setPen(Qt.NoPen)
    p.setBrush(TRACK)
    p.drawRoundedRect(rect, rad, rad)
    if f > 0:
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(rect.left(), rect.top(), max(rad * 2, rect.width() * f), rect.height()), rad, rad)


def paint_duo_linear(p: QPainter, style: str, r: QRectF, s: float, family: str, unit_color: str, a: dict, b: dict,
                     show_title: bool, show_value: bool, show_bounds: bool):
    p.setRenderHint(QPainter.Antialiasing)
    pad = max(2.0, 4 * s)
    x0, x1 = r.left() + pad, r.right() - pad
    W = x1 - x0
    fn = _font(family, 10.5 * s, True)
    fv = _font(family, 11.5 * s, True)
    fb = _font(family, 8.5 * s)

    def name(e):
        return e.get("name", "") if show_title else ""

    def val(e):
        return e.get("text", "") if show_value else ""

    if style == "duo_twin":
        row = (r.height() - 2 * pad) / 2
        for i, e in enumerate((a, b)):
            top = r.top() + pad + i * row
            th = max(4.0, min(12 * s, row * 0.36))
            hr = QRectF(x0, top, W, row - th - 3 * s)
            _text(p, hr, name(e), fn, e["color"], Qt.AlignLeft | Qt.AlignVCenter)
            _vtext(p, hr, e, val(e), fv, Qt.AlignRight | Qt.AlignVCenter)
            _bar(p, QRectF(x0, top + row - th - 2 * s, W, th), e["f"], e["color"], th / 2)
    elif style == "duo_mirror":
        cx = r.center().x()
        half = W / 2
        th = max(5.0, min(15 * s, r.height() * 0.22))
        cy = r.bottom() - pad - (12 * s if show_bounds else 0.0) - th / 2
        p.setPen(Qt.NoPen)
        p.setBrush(TRACK)
        p.drawRoundedRect(QRectF(x0, cy - th / 2, W, th), 4 * s, 4 * s)
        p.setBrush(QColor(a["color"]))
        p.drawRoundedRect(QRectF(cx - half * a["f"], cy - th / 2, half * a["f"], th), 4 * s, 4 * s)
        p.setBrush(QColor(b["color"]))
        p.drawRoundedRect(QRectF(cx, cy - th / 2, half * b["f"], th), 4 * s, 4 * s)
        p.fillRect(QRectF(cx - 1, cy - th / 2 - 3 * s, 2, th + 6 * s), QColor("#FFFFFF"))
        hr = QRectF(x0, r.top() + pad, W, cy - th / 2 - 3 * s - r.top() - pad)
        top = QRectF(hr.left(), hr.top(), hr.width(), hr.height() / 2)
        bot = QRectF(hr.left(), hr.center().y(), hr.width(), hr.height() / 2)
        _text(p, top, ("◀ " + name(a)) if name(a) else "", fn, a["color"], Qt.AlignLeft | Qt.AlignVCenter)
        _text(p, top, (name(b) + " ▶") if name(b) else "", fn, b["color"], Qt.AlignRight | Qt.AlignVCenter)
        _vtext(p, bot, a, val(a), fv, Qt.AlignLeft | Qt.AlignVCenter)
        _vtext(p, bot, b, val(b), fv, Qt.AlignRight | Qt.AlignVCenter)
        if show_bounds:
            br = QRectF(x0, cy + th / 2 + 1 * s, W, 11 * s)
            _text(p, br, a["hi_text"], fb, unit_color, Qt.AlignLeft | Qt.AlignVCenter)
            _text(p, br, a["lo_text"], fb, unit_color, Qt.AlignHCenter | Qt.AlignVCenter)
            _text(p, br, b["hi_text"], fb, unit_color, Qt.AlignRight | Qt.AlignVCenter)
    elif style in ("duo_marker", "duo_inner"):
        th = max(6.0, min((22 if style == "duo_inner" else 13) * s, r.height() * 0.30))
        cy = r.bottom() - pad - (12 * s if show_bounds else 0.0) - th / 2
        hr = QRectF(x0, r.top() + pad, W, cy - th / 2 - (12 if style == "duo_marker" else 3) * s - r.top() - pad)
        mark = "▼ " if style == "duo_marker" else "● "
        _pair(p, hr, ("● " + name(a)) if name(a) else "", val(a), fn, a["color"], a, False)
        _pair(p, hr, (mark + name(b)) if name(b) else "", val(b), fn, b["color"], b, True)
        bar = QRectF(x0, cy - th / 2, W, th)
        if style == "duo_marker":
            _bar(p, bar, a["f"], a["color"], th / 2)
            x = bar.left() + bar.width() * b["f"]
            tri = QPainterPath(QPointF(x, bar.top() - 1))
            tri.lineTo(x - 6 * s, bar.top() - 10 * s)
            tri.lineTo(x + 6 * s, bar.top() - 10 * s)
            tri.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(b["color"]))
            p.drawPath(tri)
            p.fillRect(QRectF(x - 1, bar.top() - 2, 2, bar.height() + 4), QColor(b["color"]))
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(TRACK)
            p.drawRoundedRect(bar, 5 * s, 5 * s)
            if b["f"] > 0:
                p.setBrush(_alpha(b["color"], 0.55))
                p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(8 * s, bar.width() * b["f"]), bar.height()),
                                  5 * s, 5 * s)
            inner = th * 0.36
            if a["f"] > 0:
                p.setBrush(QColor(a["color"]))
                p.drawRoundedRect(QRectF(bar.left() + 3 * s, cy - inner / 2,
                                         max(6 * s, (bar.width() - 6 * s) * a["f"]), inner), 3 * s, 3 * s)
        if show_bounds:
            br = QRectF(x0, cy + th / 2 + 1 * s, W, 11 * s)
            _text(p, br, a["lo_text"], fb, unit_color, Qt.AlignLeft | Qt.AlignVCenter)
            _text(p, br, a["hi_text"], fb, unit_color, Qt.AlignRight | Qt.AlignVCenter)
    elif style == "duo_thermos":
        top = r.top() + pad
        bulb = max(5.0, min(10 * s, r.width() * 0.05))
        h = max(10.0, r.height() - 2 * pad - 2 * bulb - 2 * s)
        tw = bulb * 1.1
        for i, e in enumerate((a, b)):
            cx = r.left() + r.width() * (0.30 if i == 0 else 0.70)
            tube = QRectF(cx - tw / 2, top, tw, h)
            p.setPen(_pen(unit_color, max(1.0, 1.2 * s)))
            p.setBrush(TUBE_BG)
            p.drawRoundedRect(tube, tw / 2, tw / 2)
            bc = QPointF(cx, top + h + bulb * 0.7)
            p.drawEllipse(bc, bulb, bulb)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(e["color"]))
            p.drawEllipse(bc, bulb * 0.72, bulb * 0.72)
            lvl = (h - tw) * e["f"]
            p.drawRoundedRect(QRectF(cx - tw * 0.28, top + h - lvl - tw * 0.3, tw * 0.56, lvl + tw * 0.6),
                              tw * 0.28, tw * 0.28)
            side_w = r.width() * 0.30 - tw
            if i == 0:
                side = QRectF(r.left() + pad, top, max(4.0, cx - tw - r.left() - pad), h)
                al = Qt.AlignRight
            else:
                side = QRectF(cx + tw, top, max(4.0, min(side_w, r.right() - pad - cx - tw)), h)
                al = Qt.AlignLeft
            _text(p, QRectF(side.left(), side.top() + h * 0.25, side.width(), 14 * s), name(e), fn, e["color"],
                  al | Qt.AlignVCenter)
            _vtext(p, QRectF(side.left(), side.top() + h * 0.25 + 15 * s, side.width(), 16 * s), e, val(e), fv,
                  al | Qt.AlignVCenter)
