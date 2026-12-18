# Horloge de l'overlay : texte simple (QLabel), texte stylé (dégradé, contour, minutes en maigre), afficheur à
# 7 segments (LED, ou LCD sur une plaque), horloge à aiguilles, tubes Nixie ou viseur, dessinés par le programme
import math
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QTransform,
)
from PySide6.QtWidgets import QLabel, QStyle, QStyleOption

from cekoverlay.blocks import CLOCK_MODEL_STYLES
from cekoverlay.fonts import trailing_spacing
from cekoverlay.ui.anim import anim_clock, anim_time
from cekoverlay.ui.clock_models import (
    CLOCK_MODEL_DEFAULT_SIZE,
    CLOCK_MODEL_SIZES,
    MODEL_CLOCKS,
    clock_ctx,
    paint_model_clock,
)

# Segments allumés de chaque chiffre : a en haut, puis b, c, d, e, f dans le sens des aiguilles, g au milieu
SEG_DIGITS = {"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg", "6": "acdefg",
              "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g"}
SEG_SLANT = 0.12            # penché : décalage vers la droite par pixel de hauteur
SEG_WIDTH = 0.54            # largeur d'un chiffre, en hauteur de chiffre
DRAWN_STYLES = ("seg7", "analog", "nixie", "scope") + CLOCK_MODEL_STYLES     # styles toujours dessinés


def seg_polygon(seg: str, x: float, y: float, w: float, h: float, t: float) -> QPolygonF:
    # Un segment en hexagone allongé, dans la case (x, y, w, h) d'un chiffre ; t = épaisseur du trait
    g = t * 0.18
    ht = t / 2

    def hor(yc):
        xa, xb = x + ht + g, x + w - ht - g
        return [(xa, yc), (xa + ht, yc - ht), (xb - ht, yc - ht), (xb, yc), (xb - ht, yc + ht), (xa + ht, yc + ht)]

    def ver(xc, ya, yb):
        return [(xc, ya), (xc + ht, ya + ht), (xc + ht, yb - ht), (xc, yb), (xc - ht, yb - ht), (xc - ht, ya + ht)]

    mid = y + h / 2
    shapes = {"a": lambda: hor(y + ht), "g": lambda: hor(mid), "d": lambda: hor(y + h - ht),
              "f": lambda: ver(x + ht, y + ht + g, mid - g), "b": lambda: ver(x + w - ht, y + ht + g, mid - g),
              "e": lambda: ver(x + ht, mid + g, y + h - ht - g), "c": lambda: ver(x + w - ht, mid + g, y + h - ht - g)}
    return QPolygonF([QPointF(px, py) for px, py in shapes[seg]()])


def _pt(c: QPointF, rad: float, deg: float) -> QPointF:
    # Point à rad pixels du centre, deg degrés dans le sens des aiguilles depuis midi
    a = math.radians(deg)
    return QPointF(c.x() + rad * math.sin(a), c.y() - rad * math.cos(a))


def _alpha(c: QColor, a: float) -> QColor:
    out = QColor(c)
    out.setAlphaF(max(0.0, min(1.0, a)))
    return out


def _centered_text(p: QPainter, font: QFont, text: str, center: QPointF, color: QColor):
    # Texte centré sur son dessin réel (chiffres du cadran, guichet de date)
    path = QPainterPath()
    path.addText(QPointF(0, 0), font, text)
    br = path.boundingRect()
    path.translate(center.x() - br.center().x(), center.y() - br.center().y())
    p.fillPath(path, color)


class ClockFace(QLabel):
    # Garde le dessin d'un QLabel tant que l'horloge est un texte simple (même aspect, même taille) ; dessine
    # elle-même le texte stylé, les 7 segments, les aiguilles, les tubes Nixie et le viseur ; les aiguilles et le
    # viseur lisent l'heure donnée par set_time

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._cfg = {}
        self._scale = 1.0
        self._time = None

    def set_time(self, now: datetime | None):
        # Heure des aiguilles, du viseur et du guichet de date (celle du texte affiché). Un dessin (aiguilles,
        # modèle) peut montrer les secondes même quand le texte les cache : redessiné à chaque nouvelle seconde
        prev, self._time = self._time, now
        st = self._cfg.get("style")
        if (now is not None and (prev is None or prev.second != now.second)
                and (st in MODEL_CLOCKS or st in ("analog", "scope"))):
            self.update()

    def _now(self) -> datetime:
        return self._time or datetime.now()

    def set_clock_style(self, cfg: dict, scale: float = 1.0):
        self._cfg = dict(cfg or {})
        self._scale = max(0.1, float(scale))
        anim_clock().follow(self, "clock", self._cfg.get("style", ""))
        self.updateGeometry()
        self.update()

    def clock_style(self) -> dict:
        return dict(self._cfg)

    def is_drawn(self) -> bool:
        # Vrai quand l'horloge est dessinée par cette classe (et non par QLabel)
        c = self._cfg
        return (c.get("style") in DRAWN_STYLES or bool(c.get("color2")) or int(c.get("outline") or 0) > 0
                or bool(c.get("light_minutes")))

    def _seg(self) -> bool:
        return self._cfg.get("style") == "seg7"

    # --- mesures
    def _thin_font(self) -> QFont:
        f = QFont(self.font())
        f.setWeight(QFont.Light if self.font().bold() else QFont.ExtraLight)
        return f

    def _text_parts(self):
        # (heures, reste, largeur) : les heures dans la graisse choisie, le reste (minutes, secondes) en maigre quand
        # « Minutes en maigre » est coché
        f, thin = self.font(), self._thin_font()
        fm, fm_thin = QFontMetricsF(f), QFontMetricsF(thin)
        line = self.text()
        i = line.find(":")
        head, tail = (line[:i], line[i:]) if self._cfg.get("light_minutes") and i > 0 else (line, "")
        return head, tail, fm.horizontalAdvance(head) + fm_thin.horizontalAdvance(tail)

    def _outline_px(self) -> float:
        return int(self._cfg.get("outline") or 0) * self._scale

    @staticmethod
    def _wide_text(text: str, fm: QFontMetricsF) -> str:
        # L'heure à sa plus grande largeur : l'heure sur 2 chiffres (en 12 h, « 9:59 » devient « 10:00 »), « AM » ou
        # « PM », le plus large des deux
        ampm = max(("AM", "PM"), key=fm.horizontalAdvance)
        line = text.replace("AM", ampm).replace("PM", ampm)
        return "0" + line if line[:1].isdigit() and not line[1:2].isdigit() else line

    def _reserve_width(self) -> float:
        # Largeur de l'heure, chaque chiffre remplacé par le plus large de la police : l'horloge ne change pas de
        # taille d'une seconde à l'autre (police aux chiffres de largeurs inégales)
        f, thin = self.font(), self._thin_font()
        fm, fm_thin = QFontMetricsF(f), QFontMetricsF(thin)
        d, d_thin = (max("0123456789", key=x.horizontalAdvance) for x in (fm, fm_thin))
        line = self._wide_text(self.text(), fm)
        i = line.find(":")
        head, tail = (line[:i], line[i:]) if self._cfg.get("light_minutes") and i > 0 else (line, "")
        head = "".join(d if c.isdigit() else c for c in head)
        tail = "".join(d_thin if c.isdigit() else c for c in tail)
        return fm.horizontalAdvance(head) + fm_thin.horizontalAdvance(tail)

    def _text_size(self) -> tuple[float, float]:
        lh = QFontMetricsF(self.font()).height()
        m = self._outline_px() + 1
        extra = lh * 0.15 if self.font().italic() else 0.0
        w = max(self._text_parts()[2], self._reserve_width()) - trailing_spacing(self.font())
        return w + 2 * m + extra, lh + 2 * m

    def _seg_metrics(self):
        # Hauteur d'un chiffre, largeur, épaisseur du trait, écart entre deux cases, marge autour
        f = self.font()
        fm = QFontMetricsF(f)
        h = (fm.capHeight() or fm.ascent() * 0.72) * 1.3
        t = h * (0.14 if f.bold() else 0.10)
        gap = h * 0.16 + (f.letterSpacing() if f.letterSpacingType() == QFont.AbsoluteSpacing else 0.0)
        pad = h * 0.22 if self._cfg.get("seg_plate") else t * 0.6
        return h, h * SEG_WIDTH, t, max(0.0, gap), pad

    def _small_font(self, h: float) -> QFont:
        # Lettres (AM, PM) à côté des chiffres : environ la moitié de leur hauteur
        f = QFont(self.font())
        cap = QFontMetricsF(f).capHeight() or QFontMetricsF(f).ascent() * 0.72
        f.setPointSizeF(max(1.0, f.pointSizeF() * h * 0.48 / max(1.0, cap)))
        return f

    def _cell_width(self, ch: str, h: float, w: float, t: float, small: QFontMetricsF) -> float:
        if ch in SEG_DIGITS:
            return w
        if ch in ":.":
            return t
        if ch == " ":
            return w * 0.4
        return small.horizontalAdvance(ch)

    @staticmethod
    def _gap_after(c: str, nxt: str, gap: float) -> float:
        # Écart entre deux cases ; deux lettres (AM, PM) restent serrées
        both_letters = c.isalpha() and nxt.isalpha()
        return gap * 0.15 if both_letters else gap

    def _line_width(self, line: str, h: float, w: float, t: float, gap: float, small: QFontMetricsF) -> float:
        cells = sum(self._cell_width(c, h, w, t, small) for c in line)
        return cells + sum(self._gap_after(a, b, gap) for a, b in zip(line, line[1:]))

    def _seg_size(self) -> tuple[float, float]:
        h, w, t, gap, pad = self._seg_metrics()
        small = QFontMetricsF(self._small_font(h))
        wide = self._line_width(self._wide_text(self.text(), small), h, w, t, gap, small)   # même largeur à toute heure
        slant = SEG_SLANT * h if self.font().italic() else 0.0
        return wide + slant + 2 * pad, h + 2 * pad

    def sizeHint(self) -> QSize:
        if not self.is_drawn():
            # Texte simple (dessiné par QLabel) : la largeur réservée aussi, l'horloge ne bouge pas d'une seconde à
            # l'autre
            hint = super().sizeHint()
            m = self.contentsMargins()
            w = math.ceil(self._reserve_width()) + m.left() + m.right() + 2 * self.margin()
            return QSize(max(hint.width(), w), hint.height())
        st = self._cfg.get("style")
        if st in MODEL_CLOCKS:
            u = QFontMetricsF(self.font()).height()
            w, h = (x * u for x in CLOCK_MODEL_SIZES.get(st, CLOCK_MODEL_DEFAULT_SIZE))
        elif st == "analog":
            w = h = self._dial_size()
        elif st == "scope":
            w = h = 2 * self._scope_radii()[1] + 2
        elif st == "nixie":
            w, h = self._nixie_size()
        else:
            w, h = self._seg_size() if self._seg() else self._text_size()
        m = self.contentsMargins()
        return QSize(math.ceil(w) + m.left() + m.right(), math.ceil(h) + m.top() + m.bottom())

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # --- dessin
    def paintEvent(self, event):
        if not self.is_drawn():
            super().paintEvent(event)
            return
        p = QPainter(self)
        opt = QStyleOption()
        opt.initFrom(self)
        self.style().drawPrimitive(QStyle.PE_Widget, opt, p, self)      # fond de la feuille de style (aperçu)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.contentsRect())
        st = self._cfg.get("style")
        if st in MODEL_CLOCKS:
            # Instant réel à la fraction de seconde près ; une heure imposée (aperçus, tests) est gardée
            real = datetime.now()
            now = real if abs((real - self._now()).total_seconds()) < 2 else self._now()
            paint_model_clock(p, st, r, clock_ctx(self._cfg, now, self.text(), anim_time(),
                                                  self._cfg.get("date_fmt", "dmy")))
        elif st in ("analog", "nixie", "scope"):
            getattr(self, "_paint_" + st)(p, r)
        elif self._seg():
            self._paint_seg(p, r)
        else:
            self._paint_text(p, r)
        p.end()

    def _color(self) -> QColor:
        c = QColor(self._cfg.get("font_color") or "#FFFFFF")
        return c if c.isValid() else QColor("#FFFFFF")

    def _paint_text(self, p: QPainter, r: QRectF):
        cw, ch = self._text_size()
        m = self._outline_px() + 1
        # Aligné comme le bloc : la place réservée dans le widget, puis l'heure dans sa place réservée
        h_al = self.alignment() & Qt.AlignHorizontal_Mask
        k = 0.0 if h_al == Qt.AlignLeft else 1.0 if h_al == Qt.AlignRight else 0.5
        ox, oy = r.x() + (r.width() - cw) * k, r.y() + (r.height() - ch) / 2
        f, thin = self.font(), self._thin_font()
        fm = QFontMetricsF(f)
        path = QPainterPath()
        head, tail, w = self._text_parts()
        w -= trailing_spacing(f)
        x = ox + m + (cw - 2 * m - w) * k
        base = oy + m + fm.ascent()
        path.addText(QPointF(x, base), f, head)
        if tail:
            path.addText(QPointF(x + fm.horizontalAdvance(head), base), thin, tail)
        if self._outline_px() > 0:
            oc = QColor(self._cfg.get("outline_color") or "#000000")
            pen = QPen(oc if oc.isValid() else QColor("#000000"), self._outline_px() * 2)
            pen.setJoinStyle(Qt.RoundJoin)
            p.strokePath(path, pen)
        c2 = QColor(self._cfg.get("color2") or "")
        if self._cfg.get("color2") and c2.isValid():
            box = path.boundingRect()
            grad = QLinearGradient(0, box.top(), 0, box.bottom())
            grad.setColorAt(0.0, self._color())
            grad.setColorAt(1.0, c2)
            p.fillPath(path, grad)
        else:
            p.fillPath(path, self._color())

    def _paint_seg(self, p: QPainter, r: QRectF):
        h, w, t, gap, pad = self._seg_metrics()
        cw, ch = self._seg_size()
        ox, oy = r.x() + (r.width() - cw) / 2, r.y() + (r.height() - ch) / 2
        plate = QColor(self._cfg.get("seg_plate") or "")
        if self._cfg.get("seg_plate") and plate.isValid():
            p.setPen(Qt.NoPen)
            p.setBrush(plate)
            p.drawRoundedRect(QRectF(ox, oy, cw, ch), h * 0.12, h * 0.12)
        on = self._color()
        off = QColor(on)
        off.setAlphaF(max(0, min(40, int(self._cfg.get("seg_off") or 0))) / 100.0)
        small_font = self._small_font(h)
        small = QFontMetricsF(small_font)
        slant = SEG_SLANT if self.font().italic() else 0.0
        p.setPen(Qt.NoPen)
        line = self.text()
        y = oy + pad
        lw = self._line_width(line, h, w, t, gap, small)
        x = ox + pad + (cw - 2 * pad - slant * h - lw) / 2
        p.save()
        if slant:
            p.setTransform(QTransform(1, 0, -slant, 1, slant * (y + h), 0), True)
        for k, c in enumerate(line):
            cell = self._cell_width(c, h, w, t, small)
            if c in SEG_DIGITS:
                for seg in "abcdefg":
                    lit = seg in SEG_DIGITS[c]
                    if lit or off.alpha() > 0:
                        p.setBrush(on if lit else off)
                        p.drawPolygon(seg_polygon(seg, x, y, w, h, t))
            elif c == ":":
                p.setBrush(on)
                for fy in (0.3, 0.7):
                    p.drawRect(QRectF(x, y + h * fy - t / 2, t, t))
            elif c == ".":
                p.setBrush(on)
                p.drawRect(QRectF(x, y + h - t, t, t))
            elif c != " ":
                path = QPainterPath()
                path.addText(QPointF(x, y + h), small_font, c)
                p.fillPath(path, on)
            x += cell + (self._gap_after(c, line[k + 1], gap) if k + 1 < len(line) else 0.0)
        p.restore()

    # --- horloge à aiguilles : cadran, graduations, chiffres, guichet de date, aiguilles et trotteuse
    def _dial_size(self) -> float:
        return QFontMetricsF(self.font()).height() * 2.3

    def _paint_analog(self, p: QPainter, r: QRectF):
        d = self._dial_size()
        c = r.center()
        rad = d / 2 - 1
        now = self._now()
        on = self._color()
        dim = _alpha(on, 0.55)
        plate = QColor(self._cfg.get("seg_plate") or "")
        p.setPen(Qt.NoPen)
        if self._cfg.get("seg_plate") and plate.isValid():
            p.setBrush(plate)
            p.drawEllipse(c, rad, rad)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(_alpha(on, 0.6), max(1.0, rad * 0.03)))
        p.drawEllipse(c, rad * 0.985, rad * 0.985)
        for i in range(60):
            major = i % 5 == 0
            pen = QPen(on if major else dim, rad * (0.045 if major else 0.016))
            pen.setCapStyle(Qt.FlatCap)
            p.setPen(pen)
            p.drawLine(_pt(c, rad * 0.9, i * 6), _pt(c, rad * (0.74 if major else 0.83), i * 6))
        nums = self._cfg.get("numerals") or "4"
        date_win = bool(self._cfg.get("date_window"))
        if nums != "none":
            f = QFont(self.font())
            f.setPixelSize(max(6, round(rad * (0.24 if nums == "4" else 0.19))))
            for n in range(1, 13):
                if nums == "4" and n % 3:
                    continue
                if n == 3 and date_win:
                    continue
                _centered_text(p, f, str(n), _pt(c, rad * 0.56, n * 30), on)
        if date_win:
            wr = QRectF(0, 0, rad * 0.34, rad * 0.25)
            wr.moveCenter(_pt(c, rad * 0.55, 90))
            p.setPen(QPen(_alpha(on, 0.7), max(1.0, rad * 0.02)))
            face_ok = bool(self._cfg.get("seg_plate")) and plate.isValid()
            p.setBrush(plate.darker(112) if face_ok else _alpha(QColor("#000000"), 0.45))
            p.drawRect(wr)
            f = QFont(self.font())
            f.setPixelSize(max(6, round(rad * 0.17)))
            _centered_text(p, f, str(now.day), wr.center(), on)
        secs = bool(self._cfg.get("show_seconds"))
        minute = now.minute + (now.second / 60 if secs else 0)
        hour = now.hour % 12 + now.minute / 60

        def hand(deg, length, tail, width, color):
            pen = QPen(color, width)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(_pt(c, -tail, deg), _pt(c, length, deg))
        hand(hour * 30, rad * 0.5, rad * 0.08, rad * 0.08, on)
        hand(minute * 6, rad * 0.8, rad * 0.1, rad * 0.05, on)
        p.setPen(Qt.NoPen)
        if secs:
            sc = QColor(self._cfg.get("second_color") or "#FF4040")
            hand(now.second * 6, rad * 0.86, rad * 0.22, max(1.0, rad * 0.018), sc)
            p.setPen(Qt.NoPen)
            p.setBrush(sc)
        else:
            p.setBrush(on)
        p.drawEllipse(c, rad * 0.055, rad * 0.055)

    # --- viseur : anneau des secondes (des minutes sans les secondes), croix, crochets, heure au centre
    def _scope_text(self) -> str:
        core, _sp, suffix = self.text().partition(" ")
        if core.count(":") >= 2:
            core = core.rsplit(":", 1)[0]
        return core + (" " + suffix if suffix else "")

    def _scope_radii(self):
        fm = QFontMetricsF(self.font())
        # Même taille à toute heure : texte à sa plus grande largeur, chaque chiffre le plus large de la police
        d = max("0123456789", key=fm.horizontalAdvance)
        wide = "".join(d if c.isdigit() else c for c in self._wide_text(self._scope_text(), fm))
        tw = max(fm.horizontalAdvance(self._scope_text()), fm.horizontalAdvance(wide))
        cap = fm.capHeight() or fm.ascent() * 0.72
        r_in = math.hypot(tw / 2, cap / 2) * 1.12
        return r_in, r_in / 0.74

    def _paint_scope(self, p: QPainter, r: QRectF):
        r_in, rad = self._scope_radii()
        c = r.center()
        now = self._now()
        on = self._color()
        off = _alpha(on, max(0.06, int(self._cfg.get("seg_off") or 0) / 100.0))
        plate = QColor(self._cfg.get("seg_plate") or "")
        p.setPen(Qt.NoPen)
        if self._cfg.get("seg_plate") and plate.isValid():
            p.setBrush(plate)
            p.drawEllipse(c, rad, rad)
        count = now.second if self._cfg.get("show_seconds") else now.minute
        for i in range(60):
            major = i % 5 == 0
            lit = i <= count
            pen = QPen(on if lit else off, rad * (0.035 if major else 0.022))
            pen.setCapStyle(Qt.FlatCap)
            p.setPen(pen)
            inner = rad * (0.82 if major or i == count else 0.88)
            p.drawLine(_pt(c, rad * 0.98, i * 6), _pt(c, inner, i * 6))
        thin = QPen(_alpha(on, 0.45), max(1.0, rad * 0.012))
        p.setPen(thin)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r_in, r_in)
        for deg in (0, 90, 180, 270):
            p.drawLine(_pt(c, r_in, deg), _pt(c, rad * 0.78, deg))
            p.drawLine(_pt(c, r_in, deg), _pt(c, r_in * 0.86, deg))
        # Crochets aux quatre coins
        half = rad
        ln = rad * 0.22
        p.setPen(QPen(_alpha(on, 0.7), max(1.0, rad * 0.02)))
        for sx in (-1, 1):
            for sy in (-1, 1):
                corner = QPointF(c.x() + sx * half, c.y() + sy * half)
                p.drawLine(corner, QPointF(corner.x() - sx * ln, corner.y()))
                p.drawLine(corner, QPointF(corner.x(), corner.y() - sy * ln))
        path = QPainterPath()
        txt = self._scope_text()
        fm = QFontMetricsF(self.font())
        path.addText(QPointF(c.x() - fm.horizontalAdvance(txt) / 2, c.y() + (fm.capHeight() or fm.ascent() * 0.72) / 2),
                     self.font(), txt)
        p.fillPath(path, on)

    # --- tubes Nixie : un tube de verre par chiffre, chiffre allumé qui brille, chiffres éteints derrière
    def _nixie_metrics(self):
        fm = QFontMetricsF(self.font())
        hd = (fm.capHeight() or fm.ascent() * 0.72) * 1.3
        return hd, hd * 0.8, hd * 1.6, hd * 0.12        # hauteur du chiffre, largeur, hauteur du tube, écart

    def _nixie_font(self, hd: float) -> QFont:
        f = QFont(self.font())
        f.setBold(False)
        f.setWeight(QFont.Light)
        f.setItalic(False)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0)
        cap = QFontMetricsF(f).capHeight() or QFontMetricsF(f).ascent() * 0.72
        f.setPointSizeF(max(1.0, f.pointSizeF() * hd / max(1.0, cap)))
        return f

    def _nixie_cell(self, ch: str, hd: float, tw: float, small: QFontMetricsF) -> float:
        if ch.isdigit():
            return tw
        if ch in ":.":
            return hd * 0.3
        if ch == " ":
            return hd * 0.25
        return small.horizontalAdvance(ch)

    def _nixie_size(self):
        hd, tw, th, gap = self._nixie_metrics()
        small = QFontMetricsF(self._small_font(hd))
        ln = self._wide_text(self.text(), small)           # même largeur à toute heure
        wide = sum(self._nixie_cell(ch, hd, tw, small) for ch in ln) + gap * max(0, len(ln) - 1)
        pad = hd * 0.18
        return wide + 2 * pad, th + 2 * pad

    def _glow_path(self, p: QPainter, path: QPainterPath, on: QColor, hd: float):
        for wid, a in ((hd * 0.2, 0.08), (hd * 0.11, 0.18), (hd * 0.055, 0.45)):
            pen = QPen(_alpha(on, a), wid)
            pen.setJoinStyle(Qt.RoundJoin)
            pen.setCapStyle(Qt.RoundCap)
            p.strokePath(path, pen)
        p.fillPath(path, on.lighter(130))

    def _paint_nixie(self, p: QPainter, r: QRectF):
        hd, tw, th, gap = self._nixie_metrics()
        cw, ch = self._nixie_size()
        ox, oy = r.x() + (r.width() - cw) / 2, r.y() + (r.height() - ch) / 2
        pad = hd * 0.18
        on = self._color()
        ghost = int(self._cfg.get("seg_off") or 0) / 100.0
        plate = QColor(self._cfg.get("seg_plate") or "")
        if self._cfg.get("seg_plate") and plate.isValid():
            p.setPen(Qt.NoPen)
            p.setBrush(plate)
            p.drawRoundedRect(QRectF(ox, oy, cw, ch), hd * 0.1, hd * 0.1)
        font = self._nixie_font(hd)
        small_font = self._small_font(hd)
        small = QFontMetricsF(small_font)
        line = self.text()
        y = oy + pad
        lw = sum(self._nixie_cell(c2, hd, tw, small) for c2 in line) + gap * max(0, len(line) - 1)
        x = ox + (cw - lw) / 2
        for c2 in line:
            cell = self._nixie_cell(c2, hd, tw, small)
            if c2.isdigit():
                self._paint_tube(p, QRectF(x, y, tw, th), c2, font, on, ghost, hd)
            elif c2 in ":.":
                pts = (0.38, 0.62) if c2 == ":" else (0.8,)
                for fy in pts:
                    dot = QPainterPath()
                    dot.addEllipse(QPointF(x + cell / 2, y + th * 0.08 + (th * 0.78) * fy), hd * 0.045, hd * 0.045)
                    self._glow_path(p, dot, on, hd * 0.6)
            elif c2 != " ":
                path = QPainterPath()
                path.addText(QPointF(x, y + th * 0.75), small_font, c2)
                self._glow_path(p, path, on, hd * 0.5)
            x += cell + gap

    def _paint_tube(self, p: QPainter, rect: QRectF, digit: str, font: QFont, on: QColor, ghost: float, hd: float):
        glass = QPainterPath()
        glass.addRoundedRect(rect, rect.width() * 0.42, rect.width() * 0.42)
        grad = QLinearGradient(rect.left(), 0, rect.right(), 0)
        grad.setColorAt(0.0, QColor(255, 225, 190, 34))
        grad.setColorAt(0.25, QColor(30, 18, 10, 150))
        grad.setColorAt(0.75, QColor(30, 18, 10, 150))
        grad.setColorAt(1.0, QColor(255, 225, 190, 34))
        p.fillPath(glass, grad)
        # Maille de l'anode : fine grille devant les chiffres
        p.save()
        p.setClipPath(glass)
        mesh = QPen(QColor(255, 220, 180, 16), max(0.6, hd * 0.012))
        p.setPen(mesh)
        step = hd * 0.1
        k = -rect.height()
        while k < rect.width() + rect.height():
            p.drawLine(QPointF(rect.left() + k, rect.top()), QPointF(rect.left() + k + rect.height(), rect.bottom()))
            p.drawLine(QPointF(rect.left() + k + rect.height(), rect.top()), QPointF(rect.left() + k, rect.bottom()))
            k += step
        p.restore()
        zone = QRectF(rect.left(), rect.top() + rect.height() * 0.06, rect.width(), rect.height() * 0.8)

        def digit_path(dg):
            path = QPainterPath()
            path.addText(QPointF(0, 0), font, dg)
            br = path.boundingRect()
            path.translate(zone.center().x() - br.center().x(), zone.center().y() - br.center().y())
            return path
        if ghost > 0:
            pen = QPen(QColor(150, 140, 130, round(255 * ghost)), max(0.6, hd * 0.018))
            for dg in "0123456789":
                if dg != digit:
                    p.strokePath(digit_path(dg), pen)
        self._glow_path(p, digit_path(digit), on, hd)
        # Socle et reflet
        base = QRectF(rect.left() + rect.width() * 0.06, rect.bottom() - rect.height() * 0.1,
                      rect.width() * 0.88, rect.height() * 0.1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 20, 22, 235))
        p.drawRoundedRect(base, hd * 0.03, hd * 0.03)
        p.setPen(QPen(QColor(255, 255, 255, 50), max(0.6, hd * 0.015)))
        p.drawLine(base.topLeft(), base.topRight())
        p.setPen(QPen(QColor(255, 235, 210, 70), max(0.6, hd * 0.012)))
        p.setBrush(Qt.NoBrush)
        p.drawPath(glass)
        p.setPen(QPen(QColor(255, 255, 255, 40), hd * 0.04, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(rect.left() + rect.width() * 0.16, rect.top() + rect.height() * 0.18),
                   QPointF(rect.left() + rect.width() * 0.16, rect.top() + rect.height() * 0.55))
