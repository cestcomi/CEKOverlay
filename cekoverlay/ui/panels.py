# Dessin des blocs : cadre, jauges, graphiques, jauges linéaires

import math
import os
import time
from collections import deque

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontInfo,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRegion,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.backgrounds import (
    BG_FITS,
    BG_POS_RANGE,
    BG_THUMB_SIZE,
    BG_ZOOM_RANGE,
    BUILTIN_BACKGROUNDS,
    GifClip,
    bg_image_draw_rect,
    bg_image_path,
    draw_builtin_background,
    image_thumb,
    import_background_image,
    import_error_key,
    is_animated_name,
    save_background_qimage,
)
from cekoverlay.blocks import (
    BLOCK_BORDER_WIDTH,
    BLOCK_IMAGE_LABEL_MAX,
    BLOCK_LINES,
    BLOCK_RADIUS,
    BLOCK_SHAPES,
    DEFAULT_BLOCK_STYLE,
    DEFAULT_SENSOR_STYLE,
    FRAME_MODEL_COLORS,
    GAUGE_BODY_RATIO,
    GAUGE_DUO_COLOR,
    GAUGE_MAX_DIAMETER,
    GAUGE_MIN_DIAMETER,
    GAUGE_MODEL_COLORS,
    GAUGE_SIZE_MIN,
    GAUGE_THICKNESS,
    GLOW_RANGE,
    GRAPH_DUO_STYLES,
    GRAPH_HISTORY_S,
    GRAPH_MODEL_COLORS,
    GRAPH_NATURAL_SIZE,
    LINEAR_DUO_STYLES,
    LINEAR_NATURAL_SIZE,
    SENSOR_FONT_SIZE_RANGE,
    SENSOR_UNIT_POSITIONS,
    SENSOR_UNIT_SIZE_RANGE,
    clean_block_style,
    clean_graph_settings,
    clean_linear_settings,
    clean_sensor_style,
    default_graph_settings,
    default_linear_settings,
    models_in_order,
    tab_text_color,
    threshold_level,
    threshold_spans,
    thresholds_fall,
    title_on_frame,
)
from cekoverlay.paths import log_once
from cekoverlay.texts import format_number, format_thousands, format_value, tr
from cekoverlay.ui.anim import ANIM_BASE_FPS, ANIMATED_MODELS, anim_clock, anim_time
from cekoverlay.ui.bg_window import shown_label
from cekoverlay.ui.duo_gauges import DUO_GAUGES, paint_duo_gauge
from cekoverlay.ui.duo_panels import paint_duo_graph, paint_duo_linear
from cekoverlay.ui.frame_models import (
    FRAME_MODEL_OUT,
    FRAME_MODEL_PAD,
    FRAME_TITLE_X,
    MODEL_FRAMES,
    FrameCtx,
    frame_model_colors,
    frame_model_outline,
    paint_model_frame,
)
from cekoverlay.ui.gauge_models import MODEL_GAUGES, GaugeCtx, paint_model_gauge
from cekoverlay.ui.graph_models import MODEL_GRAPHS, GraphCtx, paint_model_graph
from cekoverlay.ui.icons import paint_icon
from cekoverlay.ui.model_draw import draw_value_unit, panel_font
from cekoverlay.ui.plan_parts import section_heading
from cekoverlay.ui.theme import ITEMS_WINDOW_BTN_STYLE
from cekoverlay.ui.widgets import (
    IMG_POS_LABEL_W,
    PANEL_FIELD_W,
    ColorButton,
    ElideLabel,
    FlowRow,
    FontCombo,
    ModelButton,
    image_pos_text,
    show_message,
    slider_row,
    spacing_spin,
)

# Images de fond des blocs, lues une fois : nom du fichier -> QImage (None : introuvable ou illisible)
_BLOCK_IMAGES: dict = {}
_BLOCK_IMAGES_MAX = 32
_BLOCK_IMAGES_MAX_BYTES = 128 * 1024 * 1024    # une image de 2000 × 2000 décodée pèse 16 Mo


BORDER_COLOR = DEFAULT_BLOCK_STYLE["border_color"]   # bord d'un bloc sans couleur choisie


def block_image(name: str):
    # L'image de fond d'un bloc (dossier des images, comme le fond de l'overlay), ou None
    if not name:
        return None
    if name in _BLOCK_IMAGES:
        _BLOCK_IMAGES[name] = _BLOCK_IMAGES.pop(name)     # la plus récemment servie passe en dernier
    else:
        while len(_BLOCK_IMAGES) >= _BLOCK_IMAGES_MAX:
            # Plein : seule la moins récemment servie part (vider tout le cache le viderait à chaque dessin
            # avec plus de 32 images)
            _BLOCK_IMAGES.pop(next(iter(_BLOCK_IMAGES)))
        img = None
        path = bg_image_path(name)
        if path is None:
            log_once(f"Image d'un bloc introuvable : {name}")
        else:
            q = QImage(str(path))
            if q.isNull():
                log_once(f"Image d'un bloc illisible : {name}")
            else:
                img = q.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        _BLOCK_IMAGES[name] = img
        # Trop lourd : les moins récemment servies partent (la nouvelle reste)
        while len(_BLOCK_IMAGES) > 1 and sum(x.sizeInBytes() for x in _BLOCK_IMAGES.values()
                                             if x is not None) > _BLOCK_IMAGES_MAX_BYTES:
            _BLOCK_IMAGES.pop(next(iter(_BLOCK_IMAGES)))
    return _BLOCK_IMAGES[name]

# ---------------------------------------------------------------------------
# Jauges circulaires
# ---------------------------------------------------------------------------


SCALE_MIN = 0.25    # plus petite échelle d'un contenu : le plus petit zoom d'un bloc (25 %)
GAUGE_TICK_MS = 250     # les jauges (et les valeurs) sont relues 4 fois par seconde quand une jauge est affichée
THRESH_WARN_COLOR = "#F59E0B"
THRESH_CRIT_COLOR = "#EF4444"
# « OFF » d'un capteur dont la source est décochée (rouge éteint : ce n'est pas une alerte)
SOURCE_OFF_COLOR = "#E06C68"


class _SourceOff:
    # Valeur d'un capteur dont la source est décochée (onglet Système ou Capteurs) : affichée « OFF »
    __slots__ = ()

    def __repr__(self):
        return "SOURCE_OFF"


SOURCE_OFF = _SourceOff()


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    # Couleur à la fraction t de a vers b (segments et lames en dégradé)
    t = max(0.0, min(1.0, t))
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t))


def duo_title_head(p: QPainter, rect: QRectF, g: dict, s: float, font: QFont) -> QRectF:
    # Graphique ou jauge linéaire à deux capteurs : le titre du bloc (texte du titre) au-dessus du dessin, comme un
    # modèle à un capteur ; renvoie la place laissée au dessin
    text = g.get("title_text", "") if g.get("show_title") else ""
    if not text:
        return rect
    pad, head = max(2.0, 3 * s), max(10.0, 15 * s)
    draw_titled(p, QRectF(rect.left() + pad, rect.top() + pad, rect.width() - 2 * pad, head), text, font,
                g.get("title_color", "#E6EDF7"), g.get("title_icon", ""), Qt.AlignLeft | Qt.AlignVCenter)
    return rect.adjusted(0, pad + head, 0, 0)


def draw_titled(p: QPainter, rect: QRectF, text: str, font: QFont, color, icon: str, align=Qt.AlignCenter):
    # Titre d'une jauge, d'un graphique ou d'une linéaire, avec son icône devant (même couleur)
    p.setFont(font)
    fm = p.fontMetrics()
    color = QColor(color)
    if not icon:
        p.setPen(color)
        p.drawText(rect, align, fm.elidedText(text, Qt.ElideRight, int(rect.width())))
        return
    side = fm.height() * 0.95
    gap = side * 0.3
    t = fm.elidedText(text, Qt.ElideRight, int(max(1.0, rect.width() - side - gap)))
    total = side + gap + fm.horizontalAdvance(t)
    if align & Qt.AlignHCenter:
        x0 = rect.x() + (rect.width() - total) / 2
    elif align & Qt.AlignRight:
        x0 = rect.right() - total
    else:
        x0 = rect.x()
    paint_icon(p, icon, QRectF(x0, rect.center().y() - side / 2, side, side), color)
    p.setPen(color)
    p.drawText(QRectF(x0 + side + gap, rect.y(), total, rect.height()), Qt.AlignLeft | Qt.AlignVCenter, t)


def gauge_fraction(value, vmin, vmax) -> float:
    # Position de la valeur entre min et max, bornée à 0..1 (0 si la valeur est inconnue)
    try:
        span = float(vmax) - float(vmin)
        f = (float(value) - float(vmin)) / span if span > 0 else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if f != f:  # NaN
        return 0.0
    return max(0.0, min(1.0, f))


def gauge_color(item: dict, value) -> str:
    # Couleur de la jauge, ou orange / rouge si « couleur selon seuil » est activé
    base = item.get("color", "#FF0000")
    if item.get("thresh") and value is not None:
        try:
            level = threshold_level(float(value), float(item.get("warn", 70.0)), float(item.get("crit", 90.0)))
        except (TypeError, ValueError, OverflowError):
            return base
        if level == "crit":
            return THRESH_CRIT_COLOR
        if level == "warn":
            return THRESH_WARN_COLOR
    return base


def segment_color(item: dict, lo: float, hi: float, k: int, n: int, value) -> str:
    # Segment allumé avec « Couleur selon seuil » : quand plus haut = pire, la couleur de sa place sur l'échelle
    # (vu-mètre, rouge en haut) ; quand plus bas = pire, tous de la couleur de la valeur (le bas, toujours allumé,
    # serait toujours rouge)
    if thresholds_fall(item.get("warn", 70.0), item.get("crit", 90.0)):
        return gauge_color(item, value)
    return gauge_color(item, lo + (k + 1) / n * (hi - lo))


def threshold_fracs(item: dict, lo: float, hi: float) -> tuple:
    # Zones avertissement (orange) et critique (rouge) d'un cadran, en fractions de l'échelle, dans le sens des seuils
    (wa, wb), (ca, cb) = threshold_spans(item.get("warn", 70.0), item.get("crit", 90.0), lo, hi)
    return ((gauge_fraction(wa, lo, hi), gauge_fraction(wb, lo, hi), THRESH_WARN_COLOR),
            (gauge_fraction(ca, lo, hi), gauge_fraction(cb, lo, hi), THRESH_CRIT_COLOR))


def format_gauge_value(value, decimals=None) -> str:
    # decimals : celles du favori ; None = automatique (aucune dès 10, une en dessous, aucune dès 1000)
    if value is SOURCE_OFF:
        return tr("value_off")
    if value is None:
        return "—"
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return "—"
    if decimals is not None:
        return format_value(v, decimals)
    if abs(v) >= 1000:
        return format_thousands(v)
    return format_number(v, 0 if abs(v) >= 10 else 1)


def format_scale_bound(value) -> str:
    # Borne d'une échelle (min / max) : un nombre entier s'écrit sans décimale (« 0 », pas « 0.0 »)
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return format_gauge_value(value)
    if math.isfinite(v) and v == int(v) and abs(v) < 10:
        return str(int(v))
    return format_gauge_value(v)


def gauge_metrics(avail_w: float, size_pct: int, scale: float = 1.0) -> dict:
    # Diamètre de la jauge (une par bloc) et sa hauteur.
    # 100 % = GAUGE_MAX_DIAMETER (moins si la largeur ne le permet pas), moins quand le bloc est
    # trop bas (set_available_width) ; jamais plus large que la place donnée.
    scale = max(0.5, float(scale))
    gap = max(8, int(round(14 * scale)))
    title_h = max(16, int(round(20 * scale)))
    pad = 4
    avail = max(1, int(avail_w))
    d_max = min(avail, GAUGE_MAX_DIAMETER * scale)
    size = max(GAUGE_SIZE_MIN, min(100, int(size_pct)))
    d = max(GAUGE_MIN_DIAMETER, int(round(d_max * size / 100.0)))
    d = min(d, avail)
    return {"d": d, "gap": gap, "title_h": title_h, "pad": pad, "height": int(pad * 2 + d + title_h)}


def gauge_cell_height(item: dict, d: float, title_h: float) -> int:
    # Hauteur d'une jauge : son dessin (selon le modèle) plus son titre s'il est affiché
    body = int(round(d * GAUGE_BODY_RATIO.get(item.get("style", "arc"), 1.0)))
    return body + (int(title_h) if item.get("show_title", True) else 0)


def gauge_cells(width: float, items: list, m: dict) -> tuple[list[tuple[float, float, float, float]], int]:
    # (x, y, largeur, hauteur) de la jauge (centrée) et la hauteur totale, selon son modèle et son titre
    d, gap, title_h, pad = m["d"], m["gap"], m["title_h"], m["pad"]
    n = len(items)
    cells, y = [], float(pad)
    for it in items:
        row_h = gauge_cell_height(it, d, title_h)
        cells.append(((width - d) / 2.0, y, float(d), float(row_h)))
        y += row_h + gap
    total = int(round(y - (gap if n else 0) + pad))
    return cells, total


# Minimum et maximum vus depuis le lancement, par capteur (modèle « chiffre seul ») ; gardés quand
# l'overlay se reconstruit
GAUGE_SEEN: dict[str, tuple[float, float]] = {}


def note_gauge_value(key: str, value) -> tuple[float, float] | None:
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return GAUGE_SEEN.get(key)
    if not key or not math.isfinite(v):
        return GAUGE_SEEN.get(key)
    lo, hi = GAUGE_SEEN.get(key, (v, v))
    GAUGE_SEEN[key] = (min(lo, v), max(hi, v))
    return GAUGE_SEEN[key]


# Historique des valeurs par capteur, depuis le lancement : [(instant time.monotonic(), valeur)], au plus
# GRAPH_HISTORY_S secondes. Rempli une fois par seconde (lecture de HWiNFO) pour les favoris et les capteurs
# des graphiques ; gardé quand l'overlay se reconstruit.
GRAPH_HISTORY: dict[str, deque] = {}


def note_graph_values(sensors: dict, keys, now: float | None = None):
    now = time.monotonic() if now is None else float(now)
    keys = list(keys)
    for k in keys:
        live = (sensors or {}).get(k)
        if not k or live is None:
            continue
        try:
            v = float(live["value"])
        except (KeyError, TypeError, ValueError):
            continue
        if not math.isfinite(v):
            continue
        dq = GRAPH_HISTORY.setdefault(k, deque())
        dq.append((now, v))
        while dq and now - dq[0][0] > GRAPH_HISTORY_S + 2:
            dq.popleft()
    # Capteur qui n'est plus suivi (retiré des favoris ou des graphiques) : son historique est
    # oublié une fois périmé, au lieu de rester en mémoire jusqu'à la fermeture
    tracked = set(keys)
    for k in [k for k, dq in GRAPH_HISTORY.items() if k not in tracked]:
        dq = GRAPH_HISTORY[k]
        if not dq or now - dq[-1][0] > GRAPH_HISTORY_S + 2:
            del GRAPH_HISTORY[k]


def graph_range(g: dict, values: list) -> tuple[float, float]:
    # Bas et haut de l'échelle : min / max fixés, ou automatiques (valeurs affichées, avec 10 % de marge ;
    # une échelle automatique ne descend pas sous 0 si toutes les valeurs sont positives)
    if not g.get("auto_range", True):
        lo, hi = float(g.get("min", 0.0)), float(g.get("max", 100.0))
        return (lo, hi) if hi > lo else (lo, lo + 1.0)
    if not values:
        return 0.0, 1.0
    lo, hi = min(values), max(values)
    pad = (hi - lo) * 0.1 if hi > lo else max(1.0, abs(hi) * 0.1)
    low = lo - pad
    if lo >= 0 > low:
        low = 0.0
    return low, hi + pad


def _nice_up(v: float) -> float:
    # Valeur « ronde » juste au-dessus de v (1, 1,5, 2, 2,5, 3, 4, 5, 6, 8 × 10^n) : 212 → 250, 63 → 80
    if v <= 0:
        return 0.0
    e = 10.0 ** math.floor(math.log10(v))
    for m in (1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0):
        if m * e >= v - 1e-9:
            return m * e
    return 10.0 * e


def value_range(g: dict, seen) -> tuple[float, float]:
    # Échelle d'une jauge ou d'une jauge linéaire : min / max fixés, ou automatique = de 0 (ou d'une
    # valeur ronde sous le plus bas vu, s'il est négatif) à une valeur ronde au-dessus du plus haut vu depuis le
    # lancement. Tant qu'aucune valeur n'est lue, les min / max fixés servent.
    lo, hi = float(g.get("min", 0.0)), float(g.get("max", 100.0))
    if g.get("auto_range") and seen:
        s_lo, s_hi = float(seen[0]), float(seen[1])
        lo = 0.0 if s_lo >= 0 else -_nice_up(-s_lo)
        hi = _nice_up(s_hi) if s_hi > 0 else 0.0
    return (lo, hi) if hi > lo else (lo, lo + 1.0)


def seen_union(a, b):
    # Plus bas et plus haut vus de deux capteurs réunis (« Même échelle » d'un modèle à deux capteurs)
    if not a or not b:
        return a or b
    return (min(a[0], b[0]), max(a[1], b[1]))


def graph_color(g: dict, value) -> str:
    # Couleur de la courbe pour cette valeur : celle du graphique, ou orange / rouge selon les seuils
    return gauge_color(dict(g, thresh=bool(g.get("thresh")) or g.get("style") == "thresholds"), value)


def graph_value_color(g: dict, value) -> str:
    # Couleur du chiffre : la couleur choisie pour la valeur, sauf au-delà d'un seuil (orange / rouge)
    c = graph_color(g, value)
    return g.get("value_color", "#FFFFFF") if c == g.get("color") else c


# px à un zoom de 100 % : écart garanti entre un bloc de capteurs et son voisin de droite
SENSOR_BLOCK_GUTTER = 8


def sensor_block_gutter(scale: float) -> int:
    return max(3, int(round(SENSOR_BLOCK_GUTTER * scale)))


class BlockFrame(QWidget):
    # Conteneur d'un bloc : dessine son fond (couleur + opacité) et son cadre (épaisseur, coins arrondis).
    # Titre « incrusté » : il est posé sur le bord du haut, et le cadre est interrompu derrière lui
    # (rien n'est peint par-dessus : ça fonctionne aussi sur un fond transparent ou une image).
    # Titre « en onglet » : sur une languette de la couleur du cadre, accrochée sous le bord du haut (droite ou en
    # biais) ; « sur une pastille » : sur une pastille arrondie de la couleur du cadre, posée sur le bord du haut.
    # Renforts de coin, rivets, barre d'accent à gauche : dessinés par-dessus le cadre et le fond.
    # Forme du cadre (arrondi, coins coupés, crochets, filets), double trait, dégradés ; la lueur du cadre et
    # l'ombre portée se dessinent dans une marge autour du cadre, à l'intérieur du bloc (un widget ne peint pas
    # hors de lui-même).
    GLOW_LAYERS = 10                    # traits superposés qui font la lueur (de plus en plus larges)
    SHADOW_LAYERS = 5

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._style = dict(DEFAULT_BLOCK_STYLE)
        self._scale = 1.0
        self._bw = 0
        self._pad = 0
        self._radius = 0.0
        self._top0 = 0.0
        self._gap2 = 0                  # double trait : écart entre les deux traits (0 = un seul trait)
        self._glow_px = 0               # largeur de la lueur du cadre
        self._shadow = (0, 0)           # ombre portée : décalage, flou
        self._out = (0, 0, 0, 0)        # marge autour du cadre (gauche, haut, droite, bas) : lueur, ombre
        self._model = ""                # cadre dessiné (sa forme), sinon vide
        self._slot = False              # titre posé à sa place dans un cadre dessiné
        self._title: QLabel | None = None
        self._inset = False
        self._tab = False               # titre en onglet : sur une languette de la couleur du cadre, sous le bord
        self._tab_pad = (0, 0)
        self._slant = False             # onglet en biais (plus large en haut)
        self._pill = False              # titre sur une pastille posée sur le bord du haut
        self._side = 0                  # titre sur le côté : largeur du titre tourné, le long du bord gauche
        self._accent = 0                # largeur de la barre d'accent à gauche (0 = aucune)
        self._title_align = "left"      # titre incrusté : à gauche, au centre ou à droite du bord du haut
        self._img_key = None            # image de fond déjà ajustée à la taille du bloc (cache)
        self._img_pix = None
        self._img_clip = None           # (nom, lecteur) de l'image de fond animée (GIF)
        self._img_advance = False       # l'image suivante du GIF, au prochain dessin

    def content_layout(self) -> QVBoxLayout:
        return self._lay

    def is_active(self) -> bool:
        return bool(self._style.get("border") or self._style.get("fill") or self.has_image())

    def has_image(self) -> bool:
        return bool(self._style.get("image")) and int(self._style.get("image_opacity", 100)) > 0

    def horizontal_margins(self) -> int:
        m = self._lay.contentsMargins()
        return int(m.left()) + int(m.right())

    def apply_style(self, style: dict, scale: float, inset_title: QLabel | None = None, gutter: int = 0,
                    title_align: str = "left"):
        # gutter : marge à droite d'un bloc sans cadre ni fond (bloc de capteurs), pour que son dernier texte
        # (l'unité) ne touche jamais le bloc voisin ; un bloc avec cadre ou fond a déjà sa marge intérieure
        self._style = dict(style)
        self._scale = scale
        self._follow_frame()
        if is_animated_name(style.get("image")) and int(style.get("image_opacity", 100)) > 0:
            # Image de fond animée (GIF) : redessinée à la cadence du GIF, sans dépasser celle des animations ; un GIF
            # introuvable ou d'une seule image ne fait rien redessiner
            self._gif_clip(style["image"])
            clip = self._img_clip[1] if self._img_clip is not None else None
            if clip is not None and len(clip.times) > 1:
                # Cadre animé et GIF : la plus rapide des deux cadences (le cadre ne ralentit pas au pas du GIF)
                st = self._style
                frame_fps = ANIMATED_MODELS.get("frame", {}).get(st.get("shape", "") if st.get("border") else "") or 0
                anim_clock().register(self, max(frame_fps, min(ANIM_BASE_FPS, clip.fps)))
        else:
            self._img_clip = None               # le lecteur du GIF garde le fichier ouvert : il part avec lui
        active = self.is_active()
        border = bool(style.get("border"))
        # Cadre dessiné : épaisseur, double trait et lueur ne s'appliquent pas (ni au dessin, ni aux marges)
        drawn = border and style.get("shape") in MODEL_FRAMES
        width = 1 if drawn else style.get("border_width", 1)
        self._bw = max(1, int(round(width * scale))) if border else 0
        self._pad = max(2, int(round(6 * scale))) if active else 0
        self._radius = max(0.0, float(style.get("radius", 0)) * scale)
        self._gap2 = (self._bw + max(2, int(round(3 * scale)))) if border and style.get("double") and not drawn else 0
        glow = int(style.get("glow", 0) or 0) if border and not drawn else 0
        self._glow_px = int(round((2 + 10 * glow / 100.0) * scale)) if glow > 0 else 0
        shadow = bool(style.get("shadow")) and (border or bool(style.get("fill")))
        self._shadow = (max(1, int(round(3 * scale))), max(2, int(round(6 * scale)))) if shadow else (0, 0)
        g, (dx, blur) = self._glow_px, self._shadow
        self._out = (max(g, blur - dx), max(g, blur - dx), max(g, dx + blur), max(g, dx + blur)) if (g or shadow) \
            else (0, 0, 0, 0)
        # Cadre dessiné : son dessin à la place du trait ; il garde sa place dedans et ce qui dépasse dehors
        self._model = style.get("shape", "") if border and style.get("shape") in MODEL_FRAMES else ""
        if self._model:
            o = int(round(FRAME_MODEL_OUT.get(self._model, 0) * scale))
            self._out = tuple(max(v, o) for v in self._out)
        self._slot = False
        ml, mt, mr, mb = self._out
        self._title = None
        self._inset = False
        self._tab = False
        self._slant = False
        self._pill = False
        self._side = 0
        self._accent = max(3, int(round(4 * scale))) if active and style.get("accent") else 0
        self._title_align = title_align if title_align in ("center", "right") else "left"
        self._top0 = 0.0
        self.setMinimumWidth(0)
        side = self._pad + self._bw + self._gap2
        top = side
        side_room = 0
        if inset_title is not None and style.get("title_mode") == "side":
            # Titre sur le côté (avec ou sans cadre) : tourné, le long du bord gauche ; le contenu commence après
            # lui et le trait qui l'en sépare
            self._title = inset_title
            inset_title.setParent(self)
            self._side = inset_title.sizeHint().width()
            side_room = self._side + self._side_gap()
            inset_title.show()
        elif inset_title is not None and self._model and title_on_frame(style):
            # Cadre dessiné qui a une place pour le titre (languette, bandeau, barre, étiquette) : il l'y pose
            self._slot = True
            self._title = inset_title
            inset_title.setParent(self)
            inset_title.adjustSize()
            top = inset_title.sizeHint().height() + max(2, int(round(6 * scale)))
            inset_title.show()
        elif inset_title is not None and not self._model and title_on_frame(style):
            # Titre posé sur le bord du haut (ou sur son onglet, sa pastille), hors de la mise en page
            self._inset = True
            self._tab = style.get("title_mode") in ("tab", "slant")
            self._slant = style.get("title_mode") == "slant"
            self._pill = style.get("title_mode") == "pill"
            self._title = inset_title
            inset_title.setParent(self)
            inset_title.adjustSize()
            th = inset_title.sizeHint().height()
            if self._tab:
                # Onglet en biais : plus de place sur les côtés, pour les pans inclinés
                self._tab_pad = (max(4, int(round((16 if self._slant else 9) * scale))), max(1, int(round(2 * scale))))
                top = self._bw + th + 2 * self._tab_pad[1] + max(1, int(round(self._pad * 0.6))) + self._gap2
            elif self._pill:
                # Pastille : centrée sur le trait du haut, un peu plus haute que le titre
                self._tab_pad = (max(4, int(round(9 * scale))), max(1, int(round(2 * scale))))
                self._top0 = self._tab_pad[1] + th / 2.0
                top = th + 2 * self._tab_pad[1] + max(1, int(round(self._pad * 0.5))) + self._gap2
            else:
                self._top0 = th / 2.0
                top = th + max(1, int(round(self._pad * 0.5))) + self._gap2
            self.setMinimumWidth(inset_title.sizeHint().width() + 2 * (self._title_x() + side) + ml + mr)
            inset_title.show()
        # Rivets : le contenu s'écarte des coins ; barre d'accent : le contenu commence après elle
        riv = self.rivet_room(scale) if border and style.get("rivets") and not self._model else 0
        acc = self._accent + int(round(4 * scale)) if self._accent else 0
        pl, pt, pr, pb = (int(round(v * scale)) for v in FRAME_MODEL_PAD.get(self._model, (0, 0, 0, 0)))
        self._lay.setContentsMargins(ml + side + riv + acc + side_room + pl, mt + top + pt,
                                     mr + side + riv + pr + (0 if active else max(0, int(gutter))),
                                     mb + side + riv + pb)
        self._place_title()
        self.update()

    @staticmethod
    def rivet_room(scale: float) -> int:
        # Place que les rivets prennent dans les coins (le contenu s'en écarte d'autant)
        return int(round(2 * max(1.6, 2.2 * scale) + 4 * scale))

    def _reinforce_len(self) -> float:
        # Longueur des branches d'un renfort de coin
        return max(10 * self._scale, self._radius + 9 * self._scale)

    def _title_x(self) -> int:
        tab = self._tab_pad[0] if (self._tab or self._pill) else 0
        if self._style.get("reinforce") and self._bw and not self._model:
            tab += int(round(self._reinforce_len()))        # le titre commence après le renfort du coin
        return int(round(self._bw + max(self._radius, 6 * self._scale) + 2 * self._scale)) + tab

    def _side_gap(self) -> int:
        # Titre sur le côté : écart entre lui et le contenu (le trait de séparation est au milieu)
        return max(4, int(round(8 * self._scale)))

    def _place_title(self):
        if self._title is not None and self._side:
            ml, _mt, _mr, _mb = self._out
            m = self._lay.contentsMargins()
            x = m.left() - self._side - self._side_gap()
            self._title.setGeometry(int(x), int(m.top()), int(self._side),
                                    max(self._side, self.height() - m.top() - m.bottom()))
            self._title.raise_()
            return
        if self._title is not None and self._slot:
            ml, mt, _mr, _mb = self._out
            x = ml + self._bw + int(round(FRAME_TITLE_X.get(self._model, 10) * self._scale))
            self._title.move(x, mt + self._bw + max(1, int(round(3 * self._scale))))
            self._title.raise_()
            return
        if self._title is not None:
            ml, mt, mr, _mb = self._out
            x = ml + self._title_x()
            free = self.width() - mr - self._title.width() - self._title_x()
            if self._title_align == "center":
                x = max(x, (self.width() - self._title.width()) // 2)
            elif self._title_align == "right":
                x = max(x, free)
            self._title.move(x, mt + ((self._bw + self._tab_pad[1]) if self._tab else
                                      (self._tab_pad[1] if self._pill else 0)))
            self._title.raise_()

    def _frame_rect(self) -> QRectF:
        # Rectangle du trait du cadre (au milieu du trait), dans la marge de la lueur et de l'ombre
        ml, mt, mr, mb = self._out
        half = self._bw / 2.0
        return QRectF(ml + half, mt + self._top0 + half, self.width() - ml - mr - self._bw,
                      self.height() - mt - mb - self._top0 - self._bw)

    def _outline(self, rect: QRectF, size: float) -> QPainterPath:
        # Contour fermé du bloc (fond, image, ombre) selon sa forme ; size : arrondi ou taille des coins coupés
        shape = self._style.get("shape", "round")
        path = QPainterPath()
        c = max(0.0, min(size, rect.width() / 2.0, rect.height() / 2.0))
        if shape == "round":
            path.addRoundedRect(rect, c, c)
        elif shape == "cut" and c > 0:
            tl, tr_, br, bl = self._style.get("corners") or [True] * 4
            le, to, ri, bo = rect.left(), rect.top(), rect.right(), rect.bottom()
            pts = ([(le, to + c), (le + c, to)] if tl else [(le, to)]) \
                + ([(ri - c, to), (ri, to + c)] if tr_ else [(ri, to)]) \
                + ([(ri, bo - c), (ri - c, bo)] if br else [(ri, bo)]) \
                + ([(le + c, bo), (le, bo - c)] if bl else [(le, bo)])
            path.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
            path.closeSubpath()
        elif shape == "steps" and c > 0:
            # Coins en gradins : deux marches par coin choisi
            tl, tr_, br, bl = self._style.get("corners") or [True] * 4
            le, to, ri, bo = rect.left(), rect.top(), rect.right(), rect.bottom()
            h = c / 2.0
            pts = ([(le, to + c), (le + h, to + c), (le + h, to + h), (le + c, to + h), (le + c, to)] if tl
                   else [(le, to)]) \
                + ([(ri - c, to), (ri - c, to + h), (ri - h, to + h), (ri - h, to + c), (ri, to + c)] if tr_
                   else [(ri, to)]) \
                + ([(ri, bo - c), (ri - h, bo - c), (ri - h, bo - h), (ri - c, bo - h), (ri - c, bo)] if br
                   else [(ri, bo)]) \
                + ([(le + c, bo), (le + c, bo - h), (le + h, bo - h), (le + h, bo - c), (le, bo - c)] if bl
                   else [(le, bo)])
            path.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
            path.closeSubpath()
        elif self._model:
            # Cadre dessiné : le fond, l'image et l'ombre prennent la forme qu'il trace (hexagone, coins coupés…)
            title = QRectF(self._title.geometry()) if self._slot and self._title is not None else None
            return frame_model_outline(self._model, rect, self._scale, title)
        else:
            path.addRect(rect)
        return path

    def _stroke(self, rect: QRectF, size: float) -> QPainterPath:
        # Ce que trace le cadre : le contour, ou seulement les crochets des coins, ou seulement les filets choisis
        shape = self._style.get("shape", "round")
        if shape in ("round", "cut", "steps"):
            return self._outline(rect, size)
        path = QPainterPath()
        le, to, ri, bo = rect.left(), rect.top(), rect.right(), rect.bottom()
        if shape == "brackets":
            a = max(0.0, min(max(size, 4 * self._scale) * 2, rect.width() / 2.0, rect.height() / 2.0))
            for x, y, sx, sy in ((le, to, 1, 1), (ri, to, -1, 1), (ri, bo, -1, -1), (le, bo, 1, -1)):
                path.moveTo(x + sx * a, y)
                path.lineTo(x, y)
                path.lineTo(x, y + sy * a)
        else:
            top, right, bottom, left = self._style.get("sides") or [True, False, True, False]
            for on, (x1, y1, x2, y2) in ((top, (le, to, ri, to)), (right, (ri, to, ri, bo)),
                                         (bottom, (le, bo, ri, bo)), (left, (le, to, le, bo))):
                if on:
                    path.moveTo(x1, y1)
                    path.lineTo(x2, y2)
        return path

    def _border_pen(self, rect: QRectF, width: float, color: QColor | None = None) -> QPen:
        st = self._style
        if color is None and st.get("border_color2"):
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor(st.get("border_color", BORDER_COLOR)))
            grad.setColorAt(1.0, QColor(st["border_color2"]))
            pen = QPen(grad, width)
        else:
            pen = QPen(color if color is not None else QColor(st.get("border_color", BORDER_COLOR)), width)
        pen.setCapStyle(Qt.FlatCap if st.get("shape") == "lines" else Qt.SquareCap)
        pen.setJoinStyle(Qt.MiterJoin if st.get("shape") in ("cut", "steps", "brackets") else Qt.RoundJoin)
        if st.get("line") == "dash":
            # Tirets : longueurs en épaisseurs du trait
            pen.setCapStyle(Qt.FlatCap)
            pen.setDashPattern([5.0, 3.0])
        elif st.get("line") == "dot":
            # Pointillés : des points ronds (un tiret presque nul aux bouts arrondis)
            pen.setCapStyle(Qt.RoundCap)
            pen.setDashPattern([0.01, 2.6])
        return pen

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_title()

    def _paint_side_line(self, painter: QPainter):
        # Titre sur le côté : un trait fin, de la couleur du cadre, le sépare du contenu (même sans cadre)
        if not self._side or self._title is None:
            return
        g = self._title.geometry()
        painter.setPen(QPen(QColor(self._style.get("border_color", BORDER_COLOR)), max(1.0, self._scale)))
        xx = g.right() + 1 + self._side_gap() / 2.0
        painter.drawLine(QPointF(xx, g.top() + 2), QPointF(xx, g.bottom() - 1))

    def paintEvent(self, event):
        if not self.is_active():
            if self._side:
                p = QPainter(self)
                p.setRenderHint(QPainter.Antialiasing)
                self._paint_side_line(p)
                p.end()
            return
        st = self._style
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self._frame_rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return
        rad = self._radius
        outline = self._outline(rect, rad)
        if self._shadow[1] > 0:
            # Ombre portée : sous le bloc, décalée vers le bas à droite, floue ; jamais sous le bloc lui-même
            # (un fond transparent la laisserait voir)
            dx, blur = self._shadow
            painter.save()
            around = QPainterPath()
            around.addRect(QRectF(self.rect()))
            painter.setClipPath(around.subtracted(outline))
            moved = outline.translated(dx, dx)
            painter.setBrush(Qt.NoBrush)
            for i in range(self.SHADOW_LAYERS):
                painter.setPen(QPen(QColor(0, 0, 0, 30), 2.0 * blur * (i + 1) / self.SHADOW_LAYERS))
                painter.drawPath(moved)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, 120))
            painter.drawPath(moved)
            painter.restore()
        if st.get("fill"):
            alpha = int(round(255 * max(0, min(100, int(st.get("fill_opacity", 55)))) / 100.0))
            c = QColor(st.get("fill_color", "#0E1320"))
            c.setAlpha(alpha)
            painter.setPen(Qt.NoPen)
            if st.get("fill_color2"):
                grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                c2 = QColor(st["fill_color2"])
                c2.setAlpha(alpha)
                grad.setColorAt(0.0, c)
                grad.setColorAt(1.0, c2)
                painter.setBrush(grad)
            else:
                painter.setBrush(c)
            painter.drawPath(outline)
        if self.has_image():
            # Image de fond : au-dessus de la couleur de fond, sous le contenu et le cadre, dans la forme du bloc
            pm = self._image_pixmap(rect)
            if pm is not None:
                painter.save()
                painter.setClipPath(outline)
                painter.setOpacity(max(0, min(100, int(st.get("image_opacity", 100)))) / 100.0)
                painter.drawPixmap(rect.topLeft(), pm)
                painter.restore()
        if self._model:
            c1, c2 = frame_model_colors(st)
            title = QRectF(self._title.geometry()) if self._slot and self._title is not None else None
            paint_model_frame(painter, self._model, rect, FrameCtx(c1, c2, self._scale, anim_time(), title))
        elif st.get("border") and self._bw > 0:
            if self._inset and self._title is not None and not self._tab:
                # Interruption du cadre derrière le titre
                gap = self._title.geometry().adjusted(-int(round(4 * self._scale)), 0, int(round(4 * self._scale)), 0)
                region = QRegion(self.rect()).subtracted(QRegion(gap))
                painter.setClipRegion(region)
            stroke = self._stroke(rect, rad)
            painter.setBrush(Qt.NoBrush)
            if self._glow_px > 0:
                # Lueur : le même trait, plusieurs fois, de plus en plus large et pâle
                gc = QColor(st.get("glow_color") or st.get("border_color", BORDER_COLOR))
                strength = max(0, min(100, int(st.get("glow", 0)))) / 100.0
                gc.setAlpha(int(round(255 * (0.04 + 0.06 * strength))))
                for i in range(self.GLOW_LAYERS):
                    w = self._bw + 2.0 * self._glow_px * (i + 1) / self.GLOW_LAYERS
                    pen = self._border_pen(rect, w, gc)
                    pen.setJoinStyle(Qt.RoundJoin)
                    pen.setCapStyle(Qt.RoundCap)
                    painter.setPen(pen)
                    painter.drawPath(stroke)
            painter.setPen(self._border_pen(rect, float(self._bw)))
            painter.drawPath(stroke)
            if self._gap2 > 0:
                # Double trait : un second trait, plus fin, à l'intérieur du premier
                d = float(self._gap2)
                inner = rect.adjusted(d, d, -d, -d)
                if inner.width() > 0 and inner.height() > 0:
                    k = 0.41 if st.get("shape") in ("cut", "steps") else 1.0
                    painter.setPen(self._border_pen(inner, max(1.0, self._bw / 2.0)))
                    painter.drawPath(self._stroke(inner, max(0.0, rad - d * k)))
            if st.get("reinforce"):
                self._paint_reinforce(painter, rect)       # garde l'interruption derrière le titre
            painter.setClipping(False)
            if self._tab and self._title is not None and self._slant:
                # Onglet en biais : accroché au bord du haut, plus large en haut, côtés penchés
                g = self._title.geometry()
                px, py = self._tab_pad
                y0 = float(self._out[1])
                bot = g.bottom() + 1 + py
                s = (bot - y0) * 0.75
                left, right = g.left() - px + s, g.right() + 1 + px - s
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(st.get("border_color", BORDER_COLOR)))
                painter.drawPolygon(QPolygonF([QPointF(left - s, y0), QPointF(right + s, y0), QPointF(right, bot),
                                               QPointF(left, bot)]))
            elif self._tab and self._title is not None:
                # Onglet : accroché au bord du haut, coins du bas arrondis, de la couleur du cadre
                g = self._title.geometry()
                px, py = self._tab_pad
                y0 = float(self._out[1])
                tab = QRectF(g.left() - px, y0, g.width() + 2 * px, g.bottom() + 1 + py - y0)
                tr_ = min(tab.height() / 2.0, max(2.0, 5 * self._scale))
                path = QPainterPath()
                path.addRoundedRect(tab, tr_, tr_)
                square = QPainterPath()
                square.addRect(QRectF(tab.left(), y0, tab.width(), tab.height() / 2.0))
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(st.get("border_color", BORDER_COLOR)))
                painter.drawPath(path.united(square))
            if self._pill and self._title is not None:
                # Pastille : arrondie, de la couleur du cadre, sur le trait du haut
                px, py = self._tab_pad
                cap = QRectF(self._title.geometry()).adjusted(-px, -py, px, py)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(st.get("border_color", BORDER_COLOR)))
                painter.drawRoundedRect(cap, cap.height() / 2.0, cap.height() / 2.0)
            if st.get("rivets"):
                self._paint_rivets(painter, rect, rad)
        self._paint_side_line(painter)
        if self._accent:
            # Barre d'accent : à gauche, à l'intérieur du cadre, dans la forme du bloc
            s = self._scale
            gap = max(2.0, 3 * s)
            w = float(self._accent)
            bar = QRectF(rect.left() + self._bw / 2.0 + gap, rect.top() + self._bw / 2.0 + gap + rad * 0.4, w,
                         rect.height() - self._bw - 2 * gap - rad * 0.8)
            if bar.height() > 0:
                painter.setClipPath(outline)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(st["accent"]))
                painter.drawRoundedRect(bar, w / 2.0, w / 2.0)
                painter.setClipping(False)

    def _trim_color(self) -> QColor:
        # Renforts et rivets : la couleur du cadre, éclaircie
        return QColor(self._style.get("border_color", BORDER_COLOR)).lighter(175)

    def _paint_reinforce(self, painter: QPainter, rect: QRectF):
        # Renforts de coin : une équerre plus épaisse et plus claire sur chaque coin du cadre
        a = min(self._reinforce_len(), rect.width() / 2.0, rect.height() / 2.0)
        pen = QPen(self._trim_color(), self._bw + max(2.0, 2.5 * self._scale))
        pen.setCapStyle(Qt.FlatCap)
        pen.setJoinStyle(Qt.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        le, to, ri, bo = rect.left(), rect.top(), rect.right(), rect.bottom()
        for x, y, sx, sy in ((le, to, 1, 1), (ri, to, -1, 1), (ri, bo, -1, -1), (le, bo, 1, -1)):
            path = QPainterPath()
            path.moveTo(x + sx * a, y)
            path.lineTo(x, y)
            path.lineTo(x, y + sy * a)
            painter.drawPath(path)

    def _paint_rivets(self, painter: QPainter, rect: QRectF, rad: float):
        # Rivets : un point clair, cerclé de sombre, dans chaque coin, à l'intérieur du cadre
        s = self._scale
        d = self._bw + max(4.0, 5 * s) + rad * 0.3
        r = max(1.6, 2.2 * s)
        painter.setPen(QPen(QColor(self._style.get("border_color", BORDER_COLOR)).darker(160), max(0.8, 0.8 * s)))
        painter.setBrush(self._trim_color())
        for x, y in ((rect.left() + d, rect.top() + d), (rect.right() - d, rect.top() + d),
                     (rect.right() - d, rect.bottom() - d), (rect.left() + d, rect.bottom() - d)):
            painter.drawEllipse(QPointF(x, y), r, r)

    def anim_update(self):
        # Coup de la minuterie des animations : cadre animé et image suivante du GIF de fond
        self._img_advance = True
        self.update()
        if self._img_clip is not None and len(self._img_clip[1].times) < 2:
            self._follow_frame()            # GIF arrêté (image illisible) : seul le cadre animé reste inscrit

    def _follow_frame(self):
        # Inscrit le bloc à la minuterie si son cadre est animé, l'en retire sinon
        st = self._style
        anim_clock().follow(self, "frame", st.get("shape", "") if st.get("border") else "")

    def _img_clip_always(self) -> bool:
        # Bloc d'une fenêtre jamais montrée (écran USB) : dessiné à chaque image envoyée, sans minuterie
        try:
            return self.window().testAttribute(Qt.WA_DontShowOnScreen)
        except RuntimeError:
            return False

    def _gif_clip(self, name: str):
        # Lecteur du GIF de l'image du bloc : gardé tant que l'image ne change pas (il reprendrait au début sinon)
        if self._img_clip is None or self._img_clip[0] != name:
            path = bg_image_path(name)
            self._img_clip = (name, GifClip(path)) if path is not None else None

    def _image_pixmap(self, rect: QRectF):
        # L'image du bloc ajustée (mode), assombrie, à la taille du bloc ; refaite seulement quand elle change
        st = self._style
        src = block_image(st.get("image", ""))
        if src is None:
            return None
        frame = 0
        if is_animated_name(st.get("image")):
            self._gif_clip(st["image"])
            if self._img_clip is not None:
                # Il n'avance qu'au rythme de la minuterie des animations (voir anim_update)
                frame, img = self._img_clip[1].frame_at(anim_time(), self._img_advance or self._img_clip_always())
                self._img_advance = False
                src = img or src
        dpr = float(self.devicePixelRatioF())
        dim = max(0, min(100, int(st.get("image_dim", 0))))
        fit = st.get("image_fit", "fill")
        framing = (int(st.get("image_zoom", 100)), int(st.get("image_x", 0)), int(st.get("image_y", 0)))
        key = (st.get("image"), fit, dim, framing, round(rect.width(), 1), round(rect.height(), 1), round(dpr, 3),
               round(self._scale, 4), frame)
        if key != self._img_key:
            tw, th = max(1, round(rect.width() * dpr)), max(1, round(rect.height() * dpr))
            sw, sh = src.width(), src.height()
            if fit == "center":
                # « Taille d'origine » : la taille de l'image à 100 %, qui suit le zoom du bloc
                # comme tout le reste du bloc
                sw, sh = max(1, round(sw * self._scale * dpr)), max(1, round(sh * self._scale * dpr))
            dx, dy, dw, dh = bg_image_draw_rect(sw, sh, tw, th, fit, *framing)
            canvas = QImage(tw, th, QImage.Format_ARGB32_Premultiplied)
            canvas.fill(Qt.transparent)
            p = QPainter(canvas)
            part = _visible_part(src, dx, dy, dw, dh, tw, th)
            if part is not None:
                p.drawImage(part[0], part[1], part[2])
            if dim > 0:      # n'assombrit que les pixels de l'image (un PNG détouré reste détouré)
                p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
                p.fillRect(canvas.rect(), QColor(0, 0, 0, round(dim * 255 / 100)))
            p.end()
            pm = QPixmap.fromImage(canvas)
            pm.setDevicePixelRatio(dpr)
            self._img_pix, self._img_key = pm, key
        return self._img_pix


def _visible_part(src: QImage, dx: int, dy: int, dw: int, dh: int, tw: int, th: int):
    # Image src posée en (dx, dy) à la taille dw × dh sur une toile tw × th : rend (x, y, image) de sa seule partie
    # visible, mise à la bonne taille (None si rien ne se voit). Zoomée à 400 % sur un grand bloc, l'image entière
    # mise à l'échelle pèserait plus de 100 Mo, refaite à chaque cran du zoom ou d'une position
    if (dw, dh) == (src.width(), src.height()):
        return dx, dy, src
    if dw * dh <= 2 * tw * th:
        # Peu de débordement : mettre l'image entière à l'échelle est aussi rapide que d'en découper un morceau
        return dx, dy, src.scaled(dw, dh, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    fx, fy = src.width() / dw, src.height() / dh            # pixels de l'image par pixel de la toile
    vx0, vy0, vx1, vy1 = max(0, dx), max(0, dy), min(tw, dx + dw), min(th, dy + dh)
    if vx1 <= vx0 or vy1 <= vy0:
        return None
    sx0 = max(0, math.floor((vx0 - dx) * fx))
    sy0 = max(0, math.floor((vy0 - dy) * fy))
    sx1 = min(src.width(), math.ceil((vx1 - dx) * fx))
    sy1 = min(src.height(), math.ceil((vy1 - dy) * fy))
    x0, y0 = dx + round(sx0 / fx), dy + round(sy0 / fy)     # place de ce morceau sur la toile
    pw, ph = max(1, dx + round(sx1 / fx) - x0), max(1, dy + round(sy1 / fy) - y0)
    part = src.copy(sx0, sy0, max(1, sx1 - sx0), max(1, sy1 - sy0))
    return x0, y0, part.scaled(pw, ph, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def glow_slider_row():
    # Curseur de la lueur d'un texte (0 à 100 %) et son pourcentage, sur une ligne
    slider = QSlider(Qt.Horizontal)
    slider.setRange(*GLOW_RANGE)
    label = QLabel("0 %")
    slider.valueChanged.connect(lambda v: label.setText(f"{v} %"))
    return slider, slider_row(slider, label)


def apply_text_glow(label: QWidget, glow: int, color: str, scale: float, halo: bool = False,
                    hard: bool = False) -> None:
    # Lueur d'un texte (0 : aucune) : une ombre floue sans décalage, de la couleur du texte (halo : sombre). Ombre
    # dure (elle remplace la lueur) : un double du texte, foncé, décalé en bas à droite selon la taille du texte,
    # sans flou. Qt les refait à chaque dessin du texte, ce qui reste léger pour quelques dizaines de textes
    from PySide6.QtWidgets import QGraphicsDropShadowEffect
    if hard:
        eff = label.graphicsEffect()
        if not isinstance(eff, QGraphicsDropShadowEffect):
            eff = QGraphicsDropShadowEffect(label)
            label.setGraphicsEffect(eff)
        d = max(1.0, round(QFontInfo(label.font()).pixelSize() * HARD_SHADOW_RATIO, 1))
        eff.setOffset(d, d)
        eff.setBlurRadius(0)
        eff.setColor(QColor(color).darker(330))
        return
    glow = max(0, min(100, int(glow or 0)))
    if glow <= 0:
        if label.graphicsEffect() is not None:
            label.setGraphicsEffect(None)
        return
    eff = label.graphicsEffect()
    if not isinstance(eff, QGraphicsDropShadowEffect):
        eff = QGraphicsDropShadowEffect(label)
        label.setGraphicsEffect(eff)
    eff.setOffset(0, 0)
    eff.setBlurRadius(max(2.0, (4 + 20 * glow / 100.0) * scale))
    c = QColor("#000000" if halo else color)
    c.setAlpha(int(round(255 * (0.55 + 0.45 * glow / 100.0))))
    eff.setColor(c)


HARD_SHADOW_RATIO = 0.07       # décalage de l'ombre dure, en part de la taille du texte


def hard_shadow_checkbox(slider: QSlider, halo_cb: QCheckBox) -> QCheckBox:
    # Case « Ombre dure » d'un texte : elle remplace la lueur, dont le curseur et le halo sont grisés tant qu'elle
    # est cochée
    cb = QCheckBox(tr("cb_text_hard_shadow"))
    cb.setToolTip(tr("tip_text_hard_shadow"))

    def sync(on: bool):
        slider.setEnabled(not on)
        halo_cb.setEnabled(not on)
    cb.toggled.connect(sync)
    return cb


def halo_checkbox(slider: QSlider) -> QCheckBox:
    # Case « Halo sombre » de la lueur d'un texte ; cochée avec une lueur à 0, la lueur passe à 50 % (sinon rien
    # ne se verrait)
    cb = QCheckBox(tr("cb_text_halo"))
    cb.setToolTip(tr("tip_text_halo"))
    cb.toggled.connect(lambda on: slider.setValue(50) if on and slider.value() == 0 else None)
    return cb


ACCENT_DEFAULT_COLOR = "#4EA8DE"      # barre d'accent d'un bloc, quand on la coche
# Image de fond d'un bloc : vignette de l'image choisie, taille de dessin par défaut (px)
BLOCK_IMAGE_DRAW_SIZE = (400, 200)
BLOCK_IMAGE_THUMB_STYLE = "background: #0B0E14; border: 1px solid #2F3B52;"


def panel_section(form: QFormLayout, key: str, first: bool = False):
    # Titre d'une partie d'un panneau de bloc ; renvoie (la ligne entière, son titre)
    box, lab = section_heading(tr(key), first)
    form.addRow(box)
    return box, lab


class _RefreshOnEnable:
    # Éditeur de style grisé ou rendu actif : ses aperçus de couleur suivent (estompés quand il est grisé)
    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.EnabledChange:
            self._refresh()


class BlockStyleEditor(_RefreshOnEnable, QWidget):
    # Réglages d'un style de bloc : cadre (couleur, épaisseur, arrondi), fond (couleur, opacité), police du titre
    # (blocs de capteurs), image de fond
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.models_window = None            # fenêtre « Choisir un modèle » ouverte
        self._st = dict(DEFAULT_BLOCK_STYLE)
        self._loading = False
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setSpacing(8)

        self.border_cb = QCheckBox(tr("cb_block_border"))
        self.border_color_btn = ColorButton(kind="surface")
        self.border_color_btn.clicked.connect(lambda: self._pick("border_color"))
        # Dégradé : seconde couleur du cadre (ou du fond), vide = couleur unie
        self.border_grad_cb = QCheckBox(tr("cb_gradient"))
        self.border_color2_btn = ColorButton(kind="surface")
        self.border_color2_btn.clicked.connect(lambda: self._pick("border_color2"))
        b_row = QHBoxLayout()
        b_row.addWidget(self.border_color_btn)
        b_row.addSpacing(10)
        b_row.addWidget(self.border_grad_cb)
        b_row.addWidget(self.border_color2_btn)
        b_row.addStretch()

        # Forme du cadre, et ses coins coupés (forme « coins coupés ») ou ses filets (forme « filets »)
        self.shape_combo = QComboBox()
        for code in models_in_order(BLOCK_SHAPES, "shape_"):
            self.shape_combo.addItem(tr("shape_" + code), code)
        self.flag_btns = []
        for _i in range(4):
            fb = QToolButton()
            fb.setCheckable(True)
            fb.setFixedSize(26, 24)
            fb.setStyleSheet("QToolButton { border: 1px solid #2F3B52; border-radius: 3px; background: #161B26; "
                             "color: #8B97AB; } QToolButton:checked { border-color: #4EA8DE; color: #E6EDF7; "
                             "background: #1E3550; }")
            fb.toggled.connect(self._on_flag)
            self.flag_btns.append(fb)
        # Les 4 petits boutons sous la forme : la case de la forme garde la largeur des autres cases
        self.flags_row = QWidget()
        sh_row = QHBoxLayout(self.flags_row)
        sh_row.setContentsMargins(0, 0, 0, 0)
        for fb in self.flag_btns:
            sh_row.addWidget(fb)
        sh_row.addStretch()
        self.line_combo = QComboBox()
        for code in BLOCK_LINES:
            self.line_combo.addItem(tr("line_" + code), code)
        self.line_combo.setFixedWidth(PANEL_FIELD_W)        # une case, comme les autres listes (hors formulaire)
        line_row = QHBoxLayout()
        line_row.addWidget(self.line_combo)
        line_row.addStretch()

        # Effets du cadre : double trait, ombre portée ; lueur (et sa couleur, vide = celle du cadre)
        self.double_cb = QCheckBox(tr("cb_double_border"))
        self.shadow_cb = QCheckBox(tr("cb_shadow"))
        fx_row = QHBoxLayout()
        fx_row.addWidget(self.double_cb)
        fx_row.addSpacing(12)
        fx_row.addWidget(self.shadow_cb)
        fx_row.addStretch()
        self.glow_slider = QSlider(Qt.Horizontal)
        self.glow_slider.setRange(*GLOW_RANGE)
        self.glow_label = QLabel()
        self.glow_color_btn = ColorButton(kind="surface")
        self.glow_color_btn.setToolTip(tr("tip_glow_color"))
        self.glow_color_btn.clicked.connect(lambda: self._pick("glow_color"))
        g_row = slider_row(self.glow_slider, self.glow_label)
        g_row.insertWidget(2, self.glow_color_btn)
        # Détails du cadre : renforts de coin, rivets, barre d'accent à gauche (et sa couleur)
        self.reinforce_cb = QCheckBox(tr("cb_reinforce"))
        self.reinforce_cb.setToolTip(tr("tip_reinforce"))
        self.rivets_cb = QCheckBox(tr("cb_rivets"))
        self.rivets_cb.setToolTip(tr("tip_rivets"))
        self.accent_cb = QCheckBox(tr("cb_accent"))
        self.accent_cb.setToolTip(tr("tip_accent"))
        self.accent_color_btn = ColorButton(kind="surface")
        self.accent_color_btn.setToolTip(tr("tip_accent"))
        self.accent_color_btn.clicked.connect(lambda: self._pick("accent"))
        trims_row = FlowRow()
        trims_row.add(self.reinforce_cb)
        trims_row.add(self.rivets_cb)
        trims_row.add(self.accent_cb, self.accent_color_btn)

        self.width_spin = QSpinBox()
        self.width_spin.setRange(*BLOCK_BORDER_WIDTH)
        self.width_spin.setSuffix(" px")
        self.radius_slider = QSlider(Qt.Horizontal)
        self.radius_slider.setRange(*BLOCK_RADIUS)
        self.radius_label = QLabel()
        r_row = slider_row(self.radius_slider, self.radius_label)

        self.fill_cb = QCheckBox(tr("cb_block_fill"))
        self.fill_color_btn = ColorButton(kind="surface")
        self.fill_color_btn.clicked.connect(lambda: self._pick("fill_color"))
        self.fill_grad_cb = QCheckBox(tr("cb_gradient"))
        self.fill_color2_btn = ColorButton(kind="surface")
        self.fill_color2_btn.clicked.connect(lambda: self._pick("fill_color2"))
        f_row = QHBoxLayout()
        f_row.addWidget(self.fill_color_btn)
        f_row.addSpacing(10)
        f_row.addWidget(self.fill_grad_cb)
        f_row.addWidget(self.fill_color2_btn)
        f_row.addStretch()

        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(0, 100)
        self.opacity_label = QLabel()
        o_row = slider_row(self.opacity_slider, self.opacity_label)

        # Trois parties, comme l'onglet Contenu : Cadre, Fond, Image
        panel_section(form, "sec_frame", first=True)
        form.addRow("", self.border_cb)
        form.addRow(tr("row_one_color"), b_row)
        self.shape_models_btn = ModelButton(self.shape_combo, self._open_shape_models)
        form.addRow(tr("row_block_shape"), self.shape_models_btn)
        form.addRow("", self.flags_row)
        self._style_form = form
        form.addRow(tr("row_block_border_width"), self.width_spin)
        form.addRow(tr("row_block_line"), line_row)
        form.addRow(tr("row_block_radius"), r_row)
        form.addRow(tr("row_block_effects"), fx_row)
        form.addRow(tr("row_glow_short"), g_row)
        form.addRow(tr("row_details_short"), trims_row)
        panel_section(form, "sec_fill")
        form.addRow("", self.fill_cb)
        form.addRow(tr("row_one_color"), f_row)
        form.addRow(tr("row_opacity_short"), o_row)

        # Police du titre (vide = celle des capteurs), gras, espacement des lettres : seuls les blocs de capteurs
        # ont un titre de bloc (set_title_font_shown). Les réglages posent ces champs dans l'onglet Contenu, sous le
        # titre ; ils écrivent toujours dans ce style
        self.title_font_combo = FontCombo(default_label=tr("font_default_sensors"))
        self.title_bold_cb = QCheckBox(tr("cb_text_bold"))
        self.title_spacing_spin = spacing_spin()
        # Espacement des lettres du titre : passe à la ligne dans un panneau étroit (largeur minimale gardée)
        t_row = FlowRow()
        t_row.add(QLabel(tr("lbl_letter_spacing")), self.title_spacing_spin)
        self.title_font_label = QLabel(tr("row_title_font"))
        self.title_style_holder = QWidget()
        self.title_style_holder.setLayout(t_row)
        t_row.setContentsMargins(0, 0, 0, 0)
        self.title_font_combo.currentFontChanged.connect(self._on_edit)
        self.title_bold_cb.toggled.connect(self._on_edit)
        self.title_spacing_spin.valueChanged.connect(self._on_edit)

        # Image de fond du bloc, comme celle de l'overlay : vignette, nom, « Choisir une image… » (la fenêtre des
        # fonds, ouverte par les réglages : open_image_window) et « Retirer » ; puis ajustement, zoom, positions,
        # « Recentrer », opacité, assombrissement. Un fond intégré est dessiné à la taille du bloc
        self.pixel_size = lambda: BLOCK_IMAGE_DRAW_SIZE      # taille du bloc sur l'overlay (donnée par les réglages)
        self.open_image_window = None
        self.img_thumb = QLabel()
        self.img_thumb.setFixedSize(BG_THUMB_SIZE.width() + 2, BG_THUMB_SIZE.height() + 2)
        self.img_thumb.setStyleSheet(BLOCK_IMAGE_THUMB_STYLE)
        self.img_name_label = ElideLabel()        # un nom trop long finit par « … » (nom entier en infobulle)
        self.btn_img_choose = QPushButton(tr("btn_bg_window"))
        self.btn_img_choose.setStyleSheet(ITEMS_WINDOW_BTN_STYLE)
        self.btn_img_choose.setToolTip(tr("tip_bg_window"))
        self.btn_img_choose.clicked.connect(self._on_choose_image)
        self.btn_img_remove = QPushButton(tr("btn_img_remove"))
        self.btn_img_remove.setToolTip(tr("tip_img_remove"))
        self.btn_img_remove.clicked.connect(self._remove_image)
        img_btns = QHBoxLayout()
        img_btns.addWidget(self.btn_img_choose)
        img_btns.addWidget(self.btn_img_remove)
        img_btns.addStretch()
        # Vignette et nom sur une ligne, boutons sur la suivante : le panneau garde sa largeur minimale
        img_box = QHBoxLayout()
        img_box.addWidget(self.img_thumb)
        img_box.addWidget(self.img_name_label, 1)
        self.img_fit_combo = QComboBox()
        for code in BG_FITS:
            self.img_fit_combo.addItem(tr("fit_" + code), code)
        self.img_opacity_slider = QSlider(Qt.Horizontal)
        self.img_opacity_slider.setRange(0, 100)
        self.img_opacity_label = QLabel()
        io_row = slider_row(self.img_opacity_slider, self.img_opacity_label)
        self.img_dim_slider = QSlider(Qt.Horizontal)
        self.img_dim_slider.setRange(0, 100)
        self.img_dim_label = QLabel()
        id_row = slider_row(self.img_dim_slider, self.img_dim_label)
        # Cadrage, après l'ajustement : zoom, positions horizontale et verticale, « Recentrer »
        self.img_zoom_slider = QSlider(Qt.Horizontal)
        self.img_zoom_slider.setRange(*BG_ZOOM_RANGE)
        self.img_zoom_label = QLabel()
        self.img_x_slider = QSlider(Qt.Horizontal)
        self.img_y_slider = QSlider(Qt.Horizontal)
        self.img_x_label, self.img_y_label = QLabel(), QLabel()
        for sl in (self.img_x_slider, self.img_y_slider):
            sl.setRange(*BG_POS_RANGE)
        for lab in (self.img_x_label, self.img_y_label):
            lab.setMinimumWidth(IMG_POS_LABEL_W)
        self.btn_img_recenter = QPushButton(tr("btn_block_img_recenter"))     # image d'un bloc : 0 = au centre
        self.btn_img_recenter.setToolTip(tr("tip_block_img_recenter"))
        self.btn_img_recenter.clicked.connect(self.recenter_image)
        recenter_row = QHBoxLayout()
        recenter_row.addWidget(self.btn_img_recenter)
        recenter_row.addStretch(1)
        panel_section(form, "sec_image")
        form.addRow(tr("row_preview"), img_box)
        form.addRow("", img_btns)
        form.addRow(tr("row_fit_short"), self.img_fit_combo)
        form.addRow(tr("row_zoom_short"), slider_row(self.img_zoom_slider, self.img_zoom_label))
        form.addRow(tr("row_img_x"), slider_row(self.img_x_slider, self.img_x_label))
        form.addRow(tr("row_img_y"), slider_row(self.img_y_slider, self.img_y_label))
        form.addRow("", recenter_row)
        form.addRow(tr("row_opacity_short"), io_row)
        form.addRow(tr("row_dim_short"), id_row)
        self.img_fit_combo.currentIndexChanged.connect(self._on_edit)
        self.img_opacity_slider.valueChanged.connect(self._on_edit)
        self.img_dim_slider.valueChanged.connect(self._on_edit)
        for sl in (self.img_zoom_slider, self.img_x_slider, self.img_y_slider):
            sl.valueChanged.connect(self._on_edit)

        for sig in (self.border_cb.toggled, self.fill_cb.toggled, self.double_cb.toggled, self.shadow_cb.toggled,
                    self.reinforce_cb.toggled, self.rivets_cb.toggled):
            sig.connect(self._on_edit)
        self.accent_cb.toggled.connect(self._on_accent)
        for sig in (self.width_spin.valueChanged, self.radius_slider.valueChanged,
                    self.opacity_slider.valueChanged, self.glow_slider.valueChanged,
                    self.shape_combo.currentIndexChanged, self.line_combo.currentIndexChanged):
            sig.connect(self._on_edit)
        self.border_grad_cb.toggled.connect(lambda on: self._on_gradient("border_color2", "border_color", on))
        self.fill_grad_cb.toggled.connect(lambda on: self._on_gradient("fill_color2", "fill_color", on))
        self.set_style(DEFAULT_BLOCK_STYLE)

    def set_field(self, key: str, value):
        # Un champ réglé ailleurs (titre d'un bloc de capteurs) : retenu ici, le prochain réglage de Style le garde
        self._st[key] = value

    def set_style(self, st: dict):
        self._st = clean_block_style(st)
        self._loading = True
        self.border_cb.setChecked(self._st["border"])
        self.width_spin.setValue(self._st["border_width"])
        self.radius_slider.setValue(self._st["radius"])
        self.shape_combo.setCurrentIndex(max(0, self.shape_combo.findData(self._st["shape"])))
        self.line_combo.setCurrentIndex(max(0, self.line_combo.findData(self._st["line"])))
        self.double_cb.setChecked(self._st["double"])
        self.shadow_cb.setChecked(self._st["shadow"])
        self.reinforce_cb.setChecked(self._st["reinforce"])
        self.rivets_cb.setChecked(self._st["rivets"])
        self.accent_cb.setChecked(bool(self._st["accent"]))
        self.glow_slider.setValue(self._st["glow"])
        self.border_grad_cb.setChecked(bool(self._st["border_color2"]))
        self.fill_grad_cb.setChecked(bool(self._st["fill_color2"]))
        self.fill_cb.setChecked(self._st["fill"])
        self.opacity_slider.setValue(self._st["fill_opacity"])
        self.img_fit_combo.setCurrentIndex(max(0, self.img_fit_combo.findData(self._st["image_fit"])))
        self.img_opacity_slider.setValue(self._st["image_opacity"])
        self.img_dim_slider.setValue(self._st["image_dim"])
        self.img_zoom_slider.setValue(self._st["image_zoom"])
        self.img_x_slider.setValue(self._st["image_x"])
        self.img_y_slider.setValue(self._st["image_y"])
        self.title_font_combo.set_family(self._st["title_font"])
        self.title_bold_cb.setChecked(self._st["title_bold"])
        self.title_spacing_spin.setValue(self._st["title_spacing"])
        self._loading = False
        self._refresh()

    def style(self) -> dict:
        return dict(self._st)

    def _open_shape_models(self):
        from cekoverlay.ui.models_window import open_models_window
        dlg = self.window()
        current = getattr(dlg, "_current_block", None)
        bid = (current()[1] or {}).get("id") if current is not None else None

        def same_block() -> bool:
            return current is None or (current()[1] or {}).get("id") == bid
        open_models_window(self, "frame", BLOCK_SHAPES, "shape_", self._st, self.shape_combo, dlg, same_block)

    def _flags_key(self) -> str:
        # Les 4 petits boutons : les coins coupés, ou les côtés des filets
        return "sides" if self._st.get("shape") == "lines" else "corners"

    def _on_flag(self, *_a):
        if self._loading:
            return
        flags = [fb.isChecked() for fb in self.flag_btns]
        if not any(flags):          # au moins un coin ou un côté
            self._refresh()
            return
        self._st[self._flags_key()] = flags
        self._refresh()
        self.changed.emit()

    def _on_accent(self, on: bool):
        # Barre d'accent cochée : bleu d'origine (réglable ensuite) ; décochée : plus de barre
        if self._loading:
            return
        self._st["accent"] = (self._st.get("accent") or ACCENT_DEFAULT_COLOR) if on else ""
        self._refresh()
        self.changed.emit()

    def _on_gradient(self, key: str, base_key: str, on: bool):
        # Dégradé coché : seconde couleur proposée (la première, éclaircie ou assombrie), réglable ensuite
        if self._loading:
            return
        if on and not self._st.get(key):
            c = QColor(self._st[base_key])
            self._st[key] = (c.darker(250) if c.lightness() > 110 else c.lighter(250)).name()
        elif not on:
            self._st[key] = ""
        self._refresh()
        self.changed.emit()

    def _refresh(self):
        st = self._st
        for btn, key in ((self.border_color_btn, "border_color"), (self.fill_color_btn, "fill_color")):
            btn.set_color(st[key])
        self.border_color2_btn.set_color(st["border_color2"] or st["border_color"])
        self.fill_color2_btn.set_color(st["fill_color2"] or st["fill_color"])
        self.glow_color_btn.set_color(st["glow_color"] or st["border_color"])
        self.radius_label.setText(f"{st['radius']} px")
        self.opacity_label.setText(f"{st['fill_opacity']} %")
        self.glow_label.setText(f"{st['glow']} %")
        on = self.isEnabled()
        # Cadre dessiné : son dessin remplace le trait ; épaisseur, trait, double trait, lueur, renforts et rivets
        # n'ont pas d'effet et sont grisés
        drawn = st["shape"] in MODEL_FRAMES
        line = on and st["border"] and not drawn
        # Cadre ou fond éteint : sa couleur est estompée, mais se prépare quand même
        self.border_color_btn.set_dimmed(not st["border"])
        self.width_spin.setEnabled(line)
        self.line_combo.setEnabled(line)
        self.radius_slider.setEnabled(on and (st["border"] or st["fill"]) and st["shape"] != "lines")
        self.fill_color_btn.set_dimmed(not st["fill"])
        self.opacity_slider.setEnabled(on and st["fill"])
        self.border_grad_cb.setEnabled(on and st["border"])
        self.border_color2_btn.setVisible(bool(st["border_color2"]))
        self.border_color2_btn.set_dimmed(not st["border"])
        self.fill_grad_cb.setEnabled(on and st["fill"])
        self.fill_color2_btn.setVisible(bool(st["fill_color2"]))
        self.fill_color2_btn.set_dimmed(not st["fill"])
        self.shape_combo.setEnabled(on and (st["border"] or st["fill"]))
        self.double_cb.setEnabled(line)
        self.shadow_cb.setEnabled(on and (st["border"] or st["fill"]))
        self.glow_slider.setEnabled(line)
        self.glow_color_btn.set_dimmed(not (line and st["glow"]))
        self.reinforce_cb.setEnabled(line)
        self.rivets_cb.setEnabled(line)
        self.accent_cb.setEnabled(on and (st["border"] or st["fill"]))
        self.accent_color_btn.setVisible(bool(st["accent"]))
        if st["accent"]:
            self.accent_color_btn.set_color(st["accent"])
        self.accent_color_btn.set_dimmed(not (st["border"] or st["fill"]))
        # Coins coupés : ◤ ◥ ◢ ◣ ; filets : haut, droite, bas, gauche
        shape = st["shape"]
        flags = st["sides"] if shape == "lines" else st["corners"]
        glyphs = ("▔", "▕", "▁", "▏") if shape == "lines" else ("◤", "◥", "◢", "◣")
        tips = ("tip_side_top", "tip_side_right", "tip_side_bottom", "tip_side_left") if shape == "lines" else \
            ("tip_corner_tl", "tip_corner_tr", "tip_corner_br", "tip_corner_bl")
        was = self._loading
        self._loading = True
        # La ligne des 4 boutons n'existe que pour les formes qui s'en servent : pas de vide sous « Forme »
        self._style_form.setRowVisible(self.flags_row, shape in ("cut", "steps", "lines"))
        for fb, flag, glyph, tip in zip(self.flag_btns, flags, glyphs, tips):
            fb.setText(glyph)
            fb.setToolTip(tr(tip))
            fb.setChecked(bool(flag))
            fb.setEnabled(on and (st["border"] or st["fill"]))
        self._loading = was
        has = bool(st.get("image"))
        self.img_name_label.setText(shown_label(st.get("image_label") or "") or tr("block_image_named") if has
                                    else tr("block_image_none"))
        self.btn_img_remove.setEnabled(on and has)
        for wdg in (self.img_fit_combo, self.img_opacity_slider, self.img_dim_slider, self.img_zoom_slider,
                    self.img_x_slider, self.img_y_slider, self.btn_img_recenter):
            wdg.setEnabled(on and has)
        self.img_opacity_label.setText(f"{st['image_opacity']} %")
        self.img_dim_label.setText(f"{st['image_dim']} %")
        self.img_zoom_label.setText(f"{st['image_zoom']} %")
        self.img_x_label.setText(image_pos_text(st["image_x"], ("img_pos_left", "img_pos_right")))
        self.img_y_label.setText(image_pos_text(st["image_y"], ("img_pos_top", "img_pos_bottom")))
        self.img_thumb.setPixmap(image_thumb(bg_image_path(st["image"])) if has else QPixmap())

    def _on_edit(self, *_a):
        if self._loading:
            return
        shape = self.shape_combo.currentData() or "round"
        if shape != self._st.get("shape") and shape in FRAME_MODEL_COLORS:
            # Cadre dessiné choisi : il pose sa couleur et sa 2e couleur (modifiables ensuite), cadre allumé
            c1, c2 = FRAME_MODEL_COLORS[shape]
            self._st["border_color"], self._st["border_color2"] = c1, c2
            self._loading = True
            self.border_cb.setChecked(True)
            self.border_grad_cb.setChecked(bool(c2))
            self._loading = False
        self._st.update({
            "border": self.border_cb.isChecked(),
            "border_width": self.width_spin.value(),
            "radius": self.radius_slider.value(),
            "shape": self.shape_combo.currentData() or "round",
            "line": self.line_combo.currentData() or "solid",
            "double": self.double_cb.isChecked(),
            "shadow": self.shadow_cb.isChecked(),
            "reinforce": self.reinforce_cb.isChecked(),
            "rivets": self.rivets_cb.isChecked(),
            "glow": self.glow_slider.value(),
            "fill": self.fill_cb.isChecked(),
            "fill_opacity": self.opacity_slider.value(),
            "image_fit": self.img_fit_combo.currentData() or "fill",
            "image_opacity": self.img_opacity_slider.value(),
            "image_dim": self.img_dim_slider.value(),
            "image_zoom": self.img_zoom_slider.value(),
            "image_x": self.img_x_slider.value(),
            "image_y": self.img_y_slider.value(),
            "title_font": self.title_font_combo.family(),
            "title_bold": self.title_bold_cb.isChecked(),
            "title_spacing": self.title_spacing_spin.value(),
        })
        self._refresh()
        self.changed.emit()

    def set_title_font_shown(self, shown: bool):
        for w in (self.title_font_label, self.title_font_combo, self.title_style_holder):
            w.setVisible(shown)

    def set_image(self, name: str, label: str = ""):
        # Image de fond choisie (déjà copiée dans le dossier des images) ; "" : plus d'image. Une autre image
        # repart à 100 %, au centre, comme le fond de l'overlay
        if (name or "") != self._st.get("image", ""):
            self._st.update({"image_zoom": 100, "image_x": 0, "image_y": 0})
            was, self._loading = self._loading, True
            self.img_zoom_slider.setValue(100)
            self.img_x_slider.setValue(0)
            self.img_y_slider.setValue(0)
            self._loading = was
        self._st["image"] = name or ""
        self._st["image_label"] = (label or "")[:BLOCK_IMAGE_LABEL_MAX] if name else ""
        self._refresh()
        self.changed.emit()

    def _on_choose_image(self):
        # La fenêtre des fonds (comme pour l'overlay), sinon le choix d'un fichier
        if callable(self.open_image_window):
            self.open_image_window()
        else:
            self.choose_image()

    def recenter_image(self):
        # Zoom 100 %, image au centre (une seule modification)
        self._st.update({"image_zoom": 100, "image_x": 0, "image_y": 0})
        was, self._loading = self._loading, True
        self.img_zoom_slider.setValue(100)
        self.img_x_slider.setValue(0)
        self.img_y_slider.setValue(0)
        self._loading = was
        self._refresh()
        self.changed.emit()

    def choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("img_dialog_title"), "", tr("img_filter"))
        if path:
            self.import_image(path)

    def import_image(self, path: str):
        # Image prise sur le PC, copiée dans le dossier des images
        try:
            name = import_background_image(path)
        except (ValueError, OSError) as e:
            log_once(f"Image d'un bloc non copiée : {e}")
            show_message(self, tr("msg_title"), tr(import_error_key(e)))
            return
        self.set_image(name, os.path.basename(path))

    def choose_builtin(self, key: str):
        # Fond intégré dessiné à la taille du bloc sur l'overlay, puis enregistré comme une image choisie
        label = next((lb for k, lb, _f in BUILTIN_BACKGROUNDS if k == key), None)
        if label is None:
            return
        w, h = self.pixel_size() or BLOCK_IMAGE_DRAW_SIZE
        try:
            name = save_background_qimage(draw_builtin_background(key, max(40, int(w)), max(20, int(h))))
        except OSError as e:
            log_once(f"Fond intégré d'un bloc non enregistré : {e}")
            return
        self.set_image(name, tr("bg_builtin_label", name=tr(label)))

    def _remove_image(self):
        self.set_image("")

    def _pick(self, key: str):
        # Seconde couleur ou couleur de la lueur pas encore choisie : on part de la couleur du cadre ou du fond
        start = self._st[key] or self._st["fill_color" if key == "fill_color2" else "border_color"]
        col = QColorDialog.getColor(QColor(start), self, tr("dlg_color"))
        if col.isValid():
            self._st[key] = col.name()
            self._refresh()
            self.changed.emit()


class SensorStyleEditor(_RefreshOnEnable, QWidget):
    # Style d'un capteur : police, taille, valeur en gras, espacement des lettres, couleurs du nom, de la valeur et
    # de l'unité.
    # Sert au style d'un capteur dans un bloc (et, par « Style par défaut ▾ », au style par défaut de l'overlay)
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._st = dict(DEFAULT_SENSOR_STYLE)
        self._loading = False
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setSpacing(8)
        self.font_combo = FontCombo()
        self.size_spin = QSpinBox()
        self.size_spin.setRange(*SENSOR_FONT_SIZE_RANGE)
        self.size_spin.setSuffix(" pt")
        self.bold_cb = QCheckBox(tr("cb_bold_value"))
        self.spacing_spin = spacing_spin()
        size_row = QHBoxLayout()
        size_row.addWidget(self.size_spin)
        size_row.addSpacing(12)
        size_row.addWidget(self.bold_cb)
        size_row.addStretch()
        spacing_row = QHBoxLayout()
        spacing_row.addWidget(self.spacing_spin)
        spacing_row.addStretch()
        # Taille de l'unité, en % de celle de la valeur
        self.unit_size_spin = QSpinBox()
        self.unit_size_spin.setRange(*SENSOR_UNIT_SIZE_RANGE)
        self.unit_size_spin.setSingleStep(5)
        self.unit_size_spin.setSuffix(" %")
        self.unit_size_spin.setToolTip(tr("tip_unit_size"))
        unit_size_row = QHBoxLayout()
        unit_size_row.addWidget(self.unit_size_spin)
        unit_size_row.addStretch()
        # Place de l'unité : à droite ou à gauche de la valeur, au-dessus ou en dessous
        self.unit_pos_combo = QComboBox()
        names = {"right": tr("unit_pos_right"), "left": tr("unit_pos_left"), "above": tr("unit_pos_above"),
                 "below": tr("unit_pos_below")}
        for code in SENSOR_UNIT_POSITIONS:
            self.unit_pos_combo.addItem(names[code], code)
        self.unit_pos_combo.setToolTip(tr("tip_unit_pos"))
        unit_pos_row = QHBoxLayout()
        unit_pos_row.addWidget(self.unit_pos_combo)
        unit_pos_row.addStretch()
        self.color_btns = {}
        form.addRow(tr("lbl_font"), self.font_combo)
        form.addRow(tr("row_text_size"), size_row)
        form.addRow(tr("row_unit_size"), unit_size_row)
        form.addRow(tr("row_unit_pos"), unit_pos_row)
        form.addRow(tr("lbl_letter_spacing"), spacing_row)
        for key, label in (("name_color", "lbl_name_color"), ("value_color", "lbl_value_color"),
                           ("unit_color", "lbl_unit_color")):
            btn = ColorButton(kind="text")
            btn.clicked.connect(lambda _c=False, k=key: self._pick(k))
            self.color_btns[key] = btn
            row = QHBoxLayout()
            row.addWidget(btn)
            row.addStretch()
            form.addRow(tr(label), row)
        # Lueur du texte : chaque partie (nom, valeur, unité) luit de sa couleur
        self.glow_slider, glow_row = glow_slider_row()
        self.halo_cb = halo_checkbox(self.glow_slider)
        glow_row.addWidget(self.halo_cb)
        form.addRow(tr("row_text_glow"), glow_row)
        self.hard_cb = hard_shadow_checkbox(self.glow_slider, self.halo_cb)
        form.addRow(tr("row_text_shadow"), self.hard_cb)
        self.font_combo.currentFontChanged.connect(self._on_edit)
        self.size_spin.valueChanged.connect(self._on_edit)
        self.unit_size_spin.valueChanged.connect(self._on_edit)
        self.unit_pos_combo.currentIndexChanged.connect(self._on_edit)
        self.bold_cb.toggled.connect(self._on_edit)
        self.spacing_spin.valueChanged.connect(self._on_edit)
        self.glow_slider.valueChanged.connect(self._on_edit)
        self.halo_cb.toggled.connect(self._on_edit)
        self.hard_cb.toggled.connect(self._on_edit)
        self.set_style(DEFAULT_SENSOR_STYLE)

    def set_style(self, st: dict):
        self._st = clean_sensor_style(st)
        self._loading = True
        self.font_combo.set_family(self._st["font_family"])
        self.size_spin.setValue(int(self._st["font_size"]))
        self.unit_size_spin.setValue(int(self._st["unit_size"]))
        self.unit_pos_combo.setCurrentIndex(max(0, self.unit_pos_combo.findData(self._st["unit_pos"])))
        self.bold_cb.setChecked(bool(self._st["bold_values"]))
        self.spacing_spin.setValue(int(self._st["letter_spacing"]))
        self.glow_slider.setValue(int(self._st["glow"]))
        self.halo_cb.setChecked(bool(self._st["halo"]))
        self.hard_cb.setChecked(bool(self._st["hard_shadow"]))
        self._loading = False
        self._refresh()

    def style(self) -> dict:
        return dict(self._st)

    def _refresh(self):
        for key, btn in self.color_btns.items():
            btn.set_color(self._st[key])

    def _on_edit(self, *_a):
        if self._loading:
            return
        self._st.update({
            "font_family": self.font_combo.family(),
            "font_size": self.size_spin.value(),
            "unit_size": self.unit_size_spin.value(),
            "unit_pos": self.unit_pos_combo.currentData() or "right",
            "bold_values": self.bold_cb.isChecked(),
            "letter_spacing": self.spacing_spin.value(),
            "glow": self.glow_slider.value(),
            "halo": self.halo_cb.isChecked(),
            "hard_shadow": self.hard_cb.isChecked(),
        })
        self.changed.emit()

    def _pick(self, key: str):
        col = QColorDialog.getColor(QColor(self._st[key]), self, tr("dlg_color"))
        if col.isValid():
            self._st[key] = col.name()
            self._refresh()
            self.changed.emit()


LIQUID_WAVE_SPEED = 2.2         # vague du modèle « niveau » : avance de la phase par seconde (radians)
ANIMATED_MODELS["gauge"]["liquid"] = 5     # la vague du liquide ondule doucement


class GaugePanel(QWidget):
    # Dessine la jauge du bloc selon son modèle : anneau, cadran, éventail, barre, chiffre, pinceau,
    # niveau, ruban, ou un modèle à deux capteurs ; valeur, unité et titre (avec son icône)
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.value_decimals = None          # décimales de chaque jauge, posées par l'overlay
        self.value_decimals2 = None         # décimales du second capteur
        self._avail_h = None                # hauteur disponible, posée par l'overlay (None : libre)
        self._model_state: dict = {}        # état des modèles dessinés d'une image à l'autre
        self._entries: list[dict] = []
        self._entry2: dict | None = None         # second capteur d'un modèle à deux capteurs
        self._shown = None                       # ce qui a été demandé au dernier dessin
        self._items: list[dict] = []
        self._size = 100
        self._scale = 1.0
        self._font_family = "Segoe UI"
        self._unit_color = "#8D99AE"
        self._avail = 300
        self._metrics = gauge_metrics(300, 100, 1.0)
        self.setMinimumWidth(GAUGE_MIN_DIAMETER)

    def configure(self, items, size_pct, scale, font_family, unit_color, avail_w):
        self._items = list(items)
        self._size = size_pct
        self._scale = scale
        self._font_family = font_family
        self._unit_color = unit_color
        self.set_available_width(avail_w)
        self.set_values([(None, "", "") for _ in self._items])
        # Modèle animé : la jauge suit la minuterie commune
        anim_clock().follow(self, "gauge", self._items[0].get("style", "") if self._items else "")

    def set_available_width(self, avail_w, avail_h=None):
        # Place disponible dans le bloc : la jauge prend toute la largeur (selon sa taille en %), mais rétrécit
        # si le bloc n'est pas assez haut pour elle
        self._avail = max(1, int(avail_w))
        if avail_h is not None:
            self._avail_h = max(1, int(avail_h))
        if not self._items:
            return
        size = self._size
        for _ in range(4):
            self._metrics = gauge_metrics(self._avail, size, self._scale)
            # Hauteur réelle selon le modèle de chaque jauge et son titre (affiché ou non)
            _cells, h = gauge_cells(self._avail, self._items, self._metrics)
            limit = self._avail_h
            if not limit or h <= limit or size <= GAUGE_SIZE_MIN:
                break
            fixed = h - self._metrics["d"] * GAUGE_BODY_RATIO.get(self._items[0].get("style", "arc"), 1.0)
            ratio = max(0.05, (limit - fixed) / max(1.0, h - fixed))
            size = max(GAUGE_SIZE_MIN, int(size * min(0.98, ratio)))
        self._metrics["height"] = h
        # On compare la hauteur IMPOSÉE (pas la hauteur actuelle) : un panneau tout neuf peut avoir par hasard
        # la bonne hauteur sans qu'elle soit fixée, et la mise en page lui en donnerait alors une autre
        if self.minimumHeight() != h or self.maximumHeight() != h:
            self.setFixedHeight(h)
        self.update()

    def set_values(self, values):
        # values : liste de (valeur ou None, unité, titre), dans l'ordre des jauges actives
        entries = []
        decs = list(self.value_decimals or [])
        for i, (item, (val, unit, title)) in enumerate(zip(self._items, values)):
            off = val is SOURCE_OFF                   # source décochée : « OFF », sans unité, jauge vide
            num = None if off else val
            seen = note_gauge_value(item.get("key", ""), num)
            lo, hi = value_range(item, seen)          # échelle fixée ou automatique
            entries.append({
                "item": item, "value": num, "unit": "" if off else unit, "title": title,
                "fraction": gauge_fraction(num, lo, hi) if num is not None else 0.0,
                "color": SOURCE_OFF_COLOR if off else gauge_color(item, num),
                "text": format_gauge_value(val, decs[i] if i < len(decs) else None), "off": off,
                "seen": seen, "lo": lo, "hi": hi, "decimals": decs[i] if i < len(decs) else None,
                "value_color": SOURCE_OFF_COLOR if off else item.get("value_color", "#FFFFFF"),
            })
        self._entries = entries
        # Second capteur d'un modèle à deux capteurs : sa couleur, son échelle (celle du capteur 1 par défaut)
        self._entry2 = None
        # Les seuils du bloc valent pour le capteur 1 seulement
        if entries and self._items[0].get("style") in DUO_GAUGES and len(values) > 1 and self._items[0].get("key2"):
            item = self._items[0]
            val, unit, title = values[1]
            off = val is SOURCE_OFF
            num = None if off else val
            it2 = dict(item, key=item["key2"], color=item.get("color_b", GAUGE_DUO_COLOR), thresh=False)
            if not item.get("same_scale", True):
                it2.update(auto_range=item.get("auto_range2", True), min=item.get("min2", 0.0),
                           max=item.get("max2", 100.0))
            seen = note_gauge_value(it2["key"], num)
            if item.get("same_scale", True):
                e0 = entries[0]
                if item.get("auto_range"):
                    # Même échelle, automatique : elle tient les deux capteurs
                    e0["lo"], e0["hi"] = value_range(item, seen_union(e0["seen"], seen))
                    if e0["value"] is not None:
                        e0["fraction"] = gauge_fraction(e0["value"], e0["lo"], e0["hi"])
                lo, hi = e0["lo"], e0["hi"]
            else:
                lo, hi = value_range(it2, seen)
            self._entry2 = {"item": it2, "value": num, "unit": "" if off else unit, "title": title,
                            "fraction": gauge_fraction(num, lo, hi) if num is not None else 0.0,
                            "color": SOURCE_OFF_COLOR if off else it2["color"],
                            "text": format_gauge_value(val, self.value_decimals2), "off": off, "lo": lo, "hi": hi,
                            "value_color": SOURCE_OFF_COLOR if off
                            else (item.get("value_color2") or "#FFFFFF")}
        # Redessinée seulement si ce qu'elle montre change (relue chaque seconde, ses valeurs changent moins souvent)
        shown = (entries, self._entry2)
        if shown != self._shown:
            self._shown = shown
            self.update()

    def sizeHint(self):
        return QSize(self.minimumWidth(), self._metrics["height"])

    def cells(self) -> list:
        # (x, y, largeur, hauteur) de chaque jauge dans le panneau (sert aussi aux tests)
        return gauge_cells(self.width(), self._items, self._metrics)[0]

    # -- dessin ---------------------------------------------------------------------------
    def _font(self, px: float, bold: bool = False) -> QFont:
        return panel_font(self._font_family, px, bold)

    @staticmethod
    def _qcolor(name: str, fallback: str = "#FF0000") -> QColor:
        c = QColor(name)
        return c if c.isValid() else QColor(fallback)

    def _arc(self, p: QPainter, rect: QRectF, start_deg: float, span_deg: float, color: QColor, width: float,
             cap=Qt.RoundCap):
        pen = QPen(color, width)
        pen.setCapStyle(cap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawArc(rect, int(round(start_deg * 16)), int(round(span_deg * 16)))

    def _label_text(self, p: QPainter, rect: QRectF, e: dict, px: float, color, bold=False, align=Qt.AlignCenter):
        # Valeur et unité sur une ligne ; l'unité de sa couleur quand le bloc en a une (sinon celle de la valeur)
        label = f"{e['text']} {e['unit']}".strip()
        own = (e.get("item") or {}).get("unit_color") or ""
        if not own or not e["unit"] or e.get("off"):
            self._text(p, rect, label, px, color, bold, align)
            return
        p.setFont(self._font(px, bold))
        draw_value_unit(p, rect, align, label, e["unit"], color, own)

    def _text(self, p: QPainter, rect: QRectF, text: str, px: float, color, bold=False, align=Qt.AlignCenter):
        if not text:
            return
        p.setFont(self._font(px, bold))
        p.setPen(color if isinstance(color, QColor) else self._qcolor(color, "#FFFFFF"))
        p.drawText(rect, align, p.fontMetrics().elidedText(text, Qt.ElideRight, int(rect.width())))

    # --- anneau des jauges : piste, valeur (pleine ou en segments), dégradé le long de l'anneau, graduations
    def _ring(self, p: QPainter, ring: QRectF, start: float, span: float, e: dict, col: QColor, pw: float,
              track: QColor, unit_col: QColor, cap=Qt.RoundCap):
        item, f = e["item"], e["fraction"]
        w = abs(span)
        c2 = QColor(item.get("color2") or "")
        grad = bool(item.get("color2")) and c2.isValid() and not e.get("off")
        brush = None
        if grad:
            # Dégradé conique : la couleur de la jauge au départ, la seconde couleur au bout de l'anneau
            cg = QConicalGradient(ring.center(), start + span)
            cg.setColorAt(0.0, c2)
            cg.setColorAt(min(1.0, w / 360.0), col)
            if w < 360:
                cg.setColorAt(1.0, col)
            brush = QBrush(cg)
        if item.get("segments"):
            n = max(6, int(round(w / 10)))
            step = w / n
            gap = min(3.0, step * 0.3)
            lo, hi = e["lo"], e["hi"]
            for k in range(n):
                lit = (k + 0.5) / n <= f
                a0 = start - k * step if span < 0 else start + k * step
                seg_span = -(step - gap) if span < 0 else (step - gap)
                if not lit:
                    color = track
                elif item.get("thresh") and not e.get("off"):
                    # Avec « Couleur selon seuil », chaque segment prend la couleur de sa propre place
                    color = QColor(segment_color(item, lo, hi, k, n, e["value"]))
                elif grad:
                    color = _mix(col, c2, k / max(1, n - 1))
                else:
                    color = col
                self._arc(p, ring, a0, seg_span, color, pw, Qt.FlatCap)
        else:
            self._arc(p, ring, start, span, track, pw, cap)
            if f > 0:
                if brush is not None:
                    pen = QPen(brush, pw)
                    pen.setCapStyle(cap)
                    p.setPen(pen)
                    p.setBrush(Qt.NoBrush)
                    p.drawArc(ring, int(round(start * 16)), int(round(span * f * 16)))
                else:
                    self._arc(p, ring, start, span * f, col, pw, cap)
        if item.get("ticks"):
            cx, cy = ring.center().x(), ring.center().y()
            r_out = ring.width() / 2 - pw / 2 - max(1.0, pw * 0.25)
            n = 20
            for k in range(n + (0 if w >= 360 else 1)):
                a = math.radians(start + span * k / n)
                major = k % 2 == 0
                ln = pw * (0.6 if major else 0.32)
                p.setPen(QPen(unit_col, max(1.0, pw * (0.12 if major else 0.07))))
                p.drawLine(QPointF(cx + math.cos(a) * r_out, cy - math.sin(a) * r_out),
                           QPointF(cx + math.cos(a) * (r_out - ln), cy - math.sin(a) * (r_out - ln)))

    def _paint_dial(self, p: QPainter, x: float, by: float, d: float, e: dict, col: QColor, val_col: QColor):
        # Cadran plein : lunette, fond de couleur, zones orange et rouge, graduations chiffrées, aiguille
        item, f = e["item"], e["fraction"]
        cx, cy, rad = x + d / 2.0, by + d / 2.0, d / 2.0 - 1
        bez = max(2.0, d * 0.045)
        lg = QLinearGradient(x, by, x + d, by + d)
        for t, name in ((0.0, "#D9DEE6"), (0.45, "#5B616C"), (0.7, "#E8EBF0"), (1.0, "#3A3F47")):
            lg.setColorAt(t, QColor(name))
        p.setPen(Qt.NoPen)
        p.setBrush(lg)
        p.drawEllipse(QPointF(cx, cy), rad, rad)
        face = self._qcolor(item.get("face_color", "#161A22"), "#161A22")
        p.setBrush(face)
        p.drawEllipse(QPointF(cx, cy), rad - bez, rad - bez)
        light = face.lightness() > 140
        ink = QColor("#1E2329") if light else QColor("#D8DEE8")
        rs = rad - bez - d * 0.03
        lo, hi = e["lo"], e["hi"]
        if item.get("red_zone"):
            zw = max(2.0, d * 0.045)
            zr = QRectF(cx - rs + zw / 2, cy - rs + zw / 2, 2 * rs - zw, 2 * rs - zw)
            for a, b, zone in threshold_fracs(item, lo, hi):
                self._arc(p, zr, 225 - 270 * a, -270 * (b - a), QColor(zone), zw, Qt.FlatCap)
        for k in range(41):
            ang = math.radians(225 - 270 * k / 40)
            major = k % 4 == 0
            ln = d * (0.075 if major else 0.04)
            p.setPen(QPen(ink, max(1.0, d * (0.014 if major else 0.007))))
            p.drawLine(QPointF(cx + math.cos(ang) * rs, cy - math.sin(ang) * rs),
                       QPointF(cx + math.cos(ang) * (rs - ln), cy - math.sin(ang) * (rs - ln)))
            if k % 8 == 0:
                rn = rs - d * 0.155
                self._text(p, QRectF(cx + math.cos(ang) * rn - d * 0.1, cy - math.sin(ang) * rn - d * 0.05,
                                     d * 0.2, d * 0.1), format_scale_bound(lo + (hi - lo) * k / 40), d * 0.075, ink)
        self._label_text(p, QRectF(x, by + d * 0.70, d, d * 0.13), e, d * 0.095, ink if light else val_col, True)
        ang = math.radians(225 - 270 * f)
        ux, uy = math.cos(ang), -math.sin(ang)
        px_, py_ = -uy, ux
        tip, tail, half = rs * 0.92, rs * 0.16, max(1.2, d * 0.018)
        needle = QPolygonF([QPointF(cx + ux * tip, cy + uy * tip),
                            QPointF(cx + px_ * half, cy + py_ * half),
                            QPointF(cx - ux * tail, cy - uy * tail),
                            QPointF(cx - px_ * half, cy - py_ * half)])
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawPolygon(needle)
        p.setBrush(QColor("#2A2F36") if not light else QColor("#3A3F47"))
        p.drawEllipse(QPointF(cx, cy), d * 0.055, d * 0.055)
        p.setBrush(col)
        p.drawEllipse(QPointF(cx, cy), d * 0.022, d * 0.022)

    def _paint_fan(self, p: QPainter, x: float, by: float, d: float, e: dict, col: QColor, val_col: QColor,
                   track: QColor):
        # Éventail : un demi-disque de lames qui s'allument de gauche à droite
        item, f = e["item"], e["fraction"]
        cx, cy = x + d / 2.0, by + d / 2.0
        r1, r0 = d / 2.0 - 1, d * 0.16
        n, gap = 18, 2.2
        step = 180.0 / n
        c2 = QColor(item.get("color2") or "")
        grad = bool(item.get("color2")) and c2.isValid()
        lo, hi = e["lo"], e["hi"]
        outer = QRectF(cx - r1, cy - r1, 2 * r1, 2 * r1)
        inner = QRectF(cx - r0, cy - r0, 2 * r0, 2 * r0)
        p.setPen(Qt.NoPen)
        for k in range(n):
            a0 = 180 - k * step - gap / 2
            sweep = -(step - gap)
            path = QPainterPath()
            path.arcMoveTo(outer, a0)
            path.arcTo(outer, a0, sweep)
            path.arcTo(inner, a0 + sweep, -sweep)
            path.closeSubpath()
            lit = (k + 0.5) / n <= f
            if not lit:
                color = track
            elif item.get("thresh") and not e.get("off"):
                color = QColor(segment_color(item, lo, hi, k, n, e["value"]))
            elif grad:
                color = _mix(col, c2, k / (n - 1))
            else:
                color = col
            p.setBrush(color)
            p.drawPath(path)
        self._label_text(p, QRectF(x, by + d * 0.52, d, d * 0.2), e, d * 0.15, val_col, True)

    def _paint_bar_plus(self, p: QPainter, bar: QRectF, e: dict, col: QColor, track: QColor):
        # Barre de la jauge en segments ou en dégradé (sinon la barre pleine d'origine)
        item, f = e["item"], e["fraction"]
        c2 = QColor(item.get("color2") or "")
        grad = bool(item.get("color2")) and c2.isValid()
        bh = bar.height()
        p.setPen(Qt.NoPen)
        if item.get("segments"):
            n, gap = 20, max(1.0, bar.width() * 0.012)
            sw = bar.width() / n
            lo, hi = e["lo"], e["hi"]
            for k in range(n):
                lit = (k + 0.5) / n <= f
                if not lit:
                    color = track
                elif item.get("thresh") and not e.get("off"):
                    color = QColor(segment_color(item, lo, hi, k, n, e["value"]))
                elif grad:
                    color = _mix(col, c2, k / (n - 1))
                else:
                    color = col
                p.setBrush(color)
                p.drawRoundedRect(QRectF(bar.x() + k * sw, bar.y(), sw - gap, bh), bh * 0.2, bh * 0.2)
            return
        p.setBrush(track)
        p.drawRoundedRect(bar, bh / 2, bh / 2)
        if f > 0:
            if grad:
                lg = QLinearGradient(bar.left(), 0, bar.right(), 0)
                lg.setColorAt(0.0, col)
                lg.setColorAt(1.0, c2)
                p.setBrush(lg)
            else:
                p.setBrush(col)
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(bh, bar.width() * f), bh), bh / 2, bh / 2)

    def paintEvent(self, event):
        m = self._metrics
        if not self._entries:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        d, gap, title_h = m["d"], m["gap"], m["title_h"]
        track_col = QColor(255, 255, 255, 36)
        for (x, y, w, h), e in zip(self.cells(), self._entries):
            item = e["item"]
            style = item.get("style", "arc")
            # Modèle à deux capteurs : le titre du bloc est indépendant du nom du capteur 1 (écrit dans le dessin)
            head = item.get("title_text", "") if style in DUO_GAUGES else e["title"]
            show_title = bool(item.get("show_title", True)) and bool(head)
            own_h = gauge_cell_height(item, d, title_h)
            y += (h - own_h) / 2.0                       # centré dans la hauteur de sa ligne
            body_h = d * GAUGE_BODY_RATIO.get(style, 1.0)
            above = show_title and item.get("title_pos") in ("above", "inset")     # sans cadre : au-dessus
            by = y + (title_h if above else 0)
            if show_title:
                ty = y if above else by + body_h
                draw_titled(painter, QRectF(x - gap / 2.0, ty, d + gap, title_h), head,
                            self._font(max(9, min(18, round(d * 0.12))), True), item.get("title_color", "#E6EDF7"),
                            item.get("title_icon", ""))
            col = self._qcolor(e["color"])
            val_col = self._qcolor(item.get("value_color", "#FFFFFF"), "#FFFFFF")
            if e.get("off"):
                val_col = col
            # Couleur des unités (et des bornes, repères) : celle du bloc, sinon celle du style par défaut des capteurs
            unit_col = self._qcolor(item.get("unit_color") or self._unit_color, "#8D99AE")
            f = e["fraction"]
            thick = GAUGE_THICKNESS.get(item.get("thickness", "normal"), 1.0)
            if style == "dial":
                self._paint_dial(painter, x, by, d, e, col, val_col)
            elif style == "fan":
                self._paint_fan(painter, x, by, d, e, col, val_col, track_col)
            elif style == "arc":
                pw = max(3.0, d * 0.11 * thick)
                ring = QRectF(x + pw / 2, by + pw / 2, d - pw, d - pw)
                self._ring(painter, ring, 225, -270, e, col, pw, track_col, unit_col)
                self._text(painter, QRectF(x, by + d * 0.26, d, d * 0.30), e["text"], d * 0.27, val_col, True)
                self._text(painter, QRectF(x, by + d * 0.55, d, d * 0.16), e["unit"], d * 0.12, unit_col,
                           align=Qt.AlignHCenter | Qt.AlignTop)
            elif style == "ring":
                pw = max(3.0, d * 0.09 * thick)
                ring = QRectF(x + pw / 2, by + pw / 2, d - pw, d - pw)
                self._ring(painter, ring, 90, -360, e, col, pw, track_col, unit_col)
                self._text(painter, QRectF(x, by + d * 0.30, d, d * 0.30), e["text"], d * 0.25, val_col, True)
                self._text(painter, QRectF(x, by + d * 0.58, d, d * 0.14), e["unit"], d * 0.11, unit_col,
                           align=Qt.AlignHCenter | Qt.AlignTop)
            elif style == "half":
                pw = max(3.0, d * 0.11 * thick)
                ring = QRectF(x + pw / 2, by + pw / 2, d - pw, d - pw)
                self._ring(painter, ring, 180, -180, e, col, pw, track_col, unit_col)
                self._text(painter, QRectF(x, by + d * 0.24, d, d * 0.26), e["text"], d * 0.23, val_col, True)
                self._text(painter, QRectF(x, by + d * 0.52, d, d * 0.13), e["unit"], d * 0.11, unit_col,
                           align=Qt.AlignHCenter | Qt.AlignTop)
            elif style == "needle":
                pw = max(2.0, d * 0.03)
                ring = QRectF(x + d * 0.06, by + d * 0.06, d * 0.88, d * 0.88)
                cx, cy, r = x + d / 2.0, by + d / 2.0, d * 0.44
                self._arc(painter, ring, 180, -180, track_col, pw, Qt.FlatCap)
                if item.get("thresh"):
                    # Zones avertissement (orange) et critique (rouge) sur le cadran
                    zw = max(3.0, d * 0.05)
                    for a, b, zone in threshold_fracs(item, e["lo"], e["hi"]):
                        self._arc(painter, ring, 180 - 180 * a, -180 * (b - a), QColor(zone), zw, Qt.FlatCap)
                tick_pen = QPen(unit_col, max(1.0, d * 0.015))
                painter.setPen(tick_pen)
                for k in range(5):
                    a = math.radians(180 - 45 * k)
                    painter.drawLine(QPointF(cx + math.cos(a) * r * 0.80, cy - math.sin(a) * r * 0.80),
                                     QPointF(cx + math.cos(a) * r * 0.95, cy - math.sin(a) * r * 0.95))
                a = math.radians(180 - 180 * f)
                needle = QPen(col, max(2.0, d * 0.03))
                needle.setCapStyle(Qt.RoundCap)
                painter.setPen(needle)
                painter.drawLine(QPointF(cx, cy), QPointF(cx + math.cos(a) * r * 0.85, cy - math.sin(a) * r * 0.85))
                painter.setPen(Qt.NoPen)
                painter.setBrush(val_col)
                painter.drawEllipse(QPointF(cx, cy), d * 0.035, d * 0.035)
                self._label_text(painter, QRectF(x, by + d * 0.56, d, d * 0.14), e, d * 0.11, val_col, True)
            elif style == "brush":
                self._paint_brush(painter, x, by, d, e, col, track_col, thick)
                self._text(painter, QRectF(x, by + d * 0.26, d, d * 0.30), e["text"], d * 0.27, val_col, True)
                self._text(painter, QRectF(x, by + d * 0.55, d, d * 0.16), e["unit"], d * 0.12, unit_col,
                           align=Qt.AlignHCenter | Qt.AlignTop)
            elif style == "liquid":
                self._paint_liquid(painter, x, by, d, e, col, val_col, unit_col)
            elif style == "tape":
                self._paint_tape(painter, x, by, d, e, col, val_col, unit_col)
            elif style == "bar":
                self._label_text(painter, QRectF(x, by, d, d * 0.15), e, d * 0.12, val_col, True,
                           align=Qt.AlignRight | Qt.AlignVCenter)
                bh = max(5.0, d * 0.07 * thick)
                bar = QRectF(x, by + d * 0.18, d, bh)
                self._paint_bar_plus(painter, bar, e, col, track_col)
                if item.get("show_bounds"):
                    small = d * 0.085
                    self._text(painter, QRectF(x, by + d * 0.27, d / 2, d * 0.11), format_scale_bound(e["lo"]),
                               small, unit_col, align=Qt.AlignLeft | Qt.AlignVCenter)
                    self._text(painter, QRectF(x + d / 2, by + d * 0.27, d / 2, d * 0.11), format_scale_bound(e["hi"]),
                               small, unit_col, align=Qt.AlignRight | Qt.AlignVCenter)
            elif style in DUO_GAUGES:
                # Couleur des unités sur des copies : les entrées gardées (_shown) restent comparables d'une lecture
                # à l'autre (sinon la jauge serait redessinée à chaque lecture)
                e2 = (dict(self._entry2, unit_color=item.get("unit_color2", ""))
                      if self._entry2 is not None else None)
                e1 = dict(e, unit_color=item.get("unit_color", ""))
                paint_duo_gauge(painter, style, QRectF(x, by, d, body_h), e1, e2, self._font_family, anim_time())
            elif style in MODEL_GAUGES:
                lo, hi = e["lo"], e["hi"]
                ctx = GaugeCtx(e, item, col, item.get("color2") or GAUGE_MODEL_COLORS[style][1] or col.name(),
                               val_col, anim_time(), self._model_state,
                               lambda fr, lo=lo, hi=hi: format_scale_bound(lo + fr * (hi - lo)))
                paint_model_gauge(painter, style, QRectF(x, by, d, body_h), ctx)
            else:   # "digital" : le chiffre seul, dans la couleur de la jauge (orange / rouge selon les seuils)
                self._text(painter, QRectF(x, by + d * 0.02, d, d * 0.32), e["text"], d * 0.28, col, True)
                self._text(painter, QRectF(x, by + d * 0.34, d, d * 0.12), e["unit"], d * 0.10, unit_col)
                seen = e.get("seen")
                if seen and item.get("show_bounds"):     # case « Min / max » (décimales du favori)
                    dec = e.get("decimals")
                    txt = (f"{tr('gauge_seen_min')} {format_gauge_value(seen[0], dec)} · "
                           f"{tr('gauge_seen_max')} {format_gauge_value(seen[1], dec)}")
                    self._text(painter, QRectF(x - gap / 2.0, by + d * 0.47, d + gap, d * 0.12), txt, d * 0.075,
                               unit_col)
            if item.get("show_bounds") and style in ("arc", "half", "needle", "ring", "brush"):
                self._draw_bounds(painter, style, x, by, d, e["lo"], e["hi"], unit_col)
        painter.end()

    # --- pinceau, niveau, ruban
    def _paint_brush(self, p, x, by, d, e, col, track, thick):
        # Pinceau : un arc de 270° peint d'un trait qui s'épaissit puis s'effile, avec quelques poils
        f = e["fraction"]
        pw = max(4.0, d * 0.13 * thick)
        cx, cy, R = x + d / 2.0, by + d / 2.0, (d - pw) / 2.0

        def stroke(frac, color, alpha, width, dr=0.0, cut=0.0):
            n = max(2, int(270 * frac / 2.5))
            c = QColor(color)
            c.setAlpha(alpha)
            for k in range(n):
                t0, t1 = k / n, (k + 1) / n
                if t1 > 1 - cut:
                    break
                a0 = math.radians(225 - 270 * frac * t0)
                a1 = math.radians(225 - 270 * frac * t1)
                tm = (t0 + t1) / 2
                w = width * (0.55 + 0.45 * math.sin(math.pi * min(1.0, tm * 1.25 + 0.1)))
                if tm > 0.8:
                    w *= max(0.25, 1 - (tm - 0.8) / 0.2 * 0.75)
                pen = QPen(c, max(0.8, w))
                pen.setCapStyle(Qt.RoundCap)
                p.setPen(pen)
                r = R + dr
                p.drawLine(QPointF(cx + math.cos(a0) * r, cy - math.sin(a0) * r),
                           QPointF(cx + math.cos(a1) * r, cy - math.sin(a1) * r))
        self._arc(p, QRectF(cx - R, cy - R, 2 * R, 2 * R), 225, -270, track, pw * 0.75)
        if f > 0:
            stroke(f, col, 235, pw)
            for dr, cut, a in ((pw * 0.42, 0.06, 150), (-pw * 0.40, 0.12, 140), (pw * 0.18, 0.02, 90),
                               (-pw * 0.2, 0.0, 80)):
                stroke(f, col.lighter(130), a, pw * 0.13, dr, cut)

    def _paint_liquid(self, p, x, by, d, e, col, val_col, unit_col):
        # Niveau : un cercle qui se remplit d'un liquide de la couleur de la jauge, surface en vague (elle ondule avec
        # la minuterie des animations)
        f = e["fraction"]
        cx, cy, R = x + d / 2.0, by + d / 2.0, d / 2.0 - max(2.0, d * 0.03)
        circle = QPainterPath()
        circle.addEllipse(QPointF(cx, cy), R, R)
        p.setPen(QPen(col, max(1.5, d * 0.025)))
        p.setBrush(QColor(255, 255, 255, 14))
        p.drawPath(circle)
        inner = QPainterPath()
        inner.addEllipse(QPointF(cx, cy), R * 0.9, R * 0.9)
        level = cy + R * 0.9 - 2 * R * 0.9 * f
        ph = anim_time() * LIQUID_WAVE_SPEED          # figée quand les animations sont coupées
        p.save()
        p.setClipPath(inner)
        p.setPen(Qt.NoPen)
        for amp, shift, alpha in ((d * 0.03, 1.7, 90), (d * 0.025, 0.0, 215)):
            wave = QPainterPath()
            wave.moveTo(cx - R, by + d)
            steps = 40
            for k in range(steps + 1):
                xx = cx - R + 2 * R * k / steps
                wave.lineTo(xx, level + amp * math.sin(ph + shift + k / steps * 2 * math.pi * 1.5))
            wave.lineTo(cx + R, by + d)
            wave.closeSubpath()
            c = QColor(col)
            c.setAlpha(alpha)
            p.setBrush(c)
            p.drawPath(wave)
        p.restore()
        # Texte en deux couleurs : la sienne au-dessus du liquide, une couleur lisible sur le liquide en dessous
        under = QColor(tab_text_color(col.name()))
        above_r = QRectF(x, by, d, max(0.0, level - by))
        below_r = QRectF(x, level, d, by + d - level)
        for clip, c_val, c_unit in ((above_r, val_col, unit_col), (below_r, under, under)):
            p.save()
            p.setClipRect(clip)
            self._text(p, QRectF(x, by + d * 0.30, d, d * 0.30), e["text"], d * 0.26, c_val, True)
            self._text(p, QRectF(x, by + d * 0.58, d, d * 0.14), e["unit"], d * 0.11, c_unit,
                       align=Qt.AlignHCenter | Qt.AlignTop)
            p.restore()

    def _paint_tape(self, p, x, by, d, e, col, val_col, unit_col):
        # Ruban : une échelle graduée qui défile ; la valeur reste sous le repère fixe du milieu
        v = e["value"] if e["value"] is not None else e["lo"]
        lo, hi = e["lo"], e["hi"]
        v = max(lo, min(hi, v))
        self._label_text(p, QRectF(x, by, d, d * 0.16), e, d * 0.13, val_col, True)
        win = QRectF(x, by + d * 0.20, d, d * 0.28)
        span = max(1e-6, (hi - lo) * 0.4)
        raw = span / 8
        mag = 10 ** math.floor(math.log10(raw))
        step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
        # Le ruban est dessiné à part, puis ses bords sont estompés (transparents) : il s'efface vers les côtés
        # sur n'importe quel fond
        dpr = p.device().devicePixelRatioF() if p.device() is not None else 1.0
        img = QImage(max(1, int(math.ceil(win.width() * dpr))), max(1, int(math.ceil(win.height() * dpr))),
                     QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(0)
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        q.translate(-win.left(), -win.top())
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(255, 255, 255, 18))
        q.drawRoundedRect(win, d * 0.04, d * 0.04)
        cxp = win.center().x()
        t = math.floor((v - span / 2) / step) * step
        k0 = int(round(t / step))
        while t <= v + span / 2 + step:
            xx = cxp + (t - v) / span * d
            major = k0 % 2 == 0
            q.setPen(QPen(unit_col, max(1.0, d * (0.012 if major else 0.008))))
            h = win.height() * (0.38 if major else 0.2)
            q.drawLine(QPointF(xx, win.bottom()), QPointF(xx, win.bottom() - h))
            if major and lo - step / 2 <= t <= hi + step / 2:
                self._text(q, QRectF(xx - d * 0.2, win.top() + win.height() * 0.06, d * 0.4, win.height() * 0.42),
                           format_scale_bound(t), d * 0.085, unit_col)
            t += step
            k0 += 1
        fade = QLinearGradient(win.left(), 0, win.right(), 0)
        fade.setColorAt(0.0, QColor(0, 0, 0, 0))
        fade.setColorAt(0.2, QColor(0, 0, 0, 255))
        fade.setColorAt(0.8, QColor(0, 0, 0, 255))
        fade.setColorAt(1.0, QColor(0, 0, 0, 0))
        q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        q.fillRect(win, fade)
        q.end()
        p.drawImage(win.topLeft(), img)
        pen = QPen(col, max(2.0, d * 0.02))
        p.setPen(pen)
        p.drawLine(QPointF(cxp, win.top() - d * 0.02), QPointF(cxp, win.bottom()))
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        tri = d * 0.045
        p.drawPolygon(QPolygonF([QPointF(cxp - tri, win.top() - tri * 1.2), QPointF(cxp + tri, win.top() - tri * 1.2),
                                 QPointF(cxp, win.top() + tri * 0.3)]))

    def _draw_bounds(self, p, style, x, by, d, lo, hi, color):
        # Bas et haut de l'échelle, près des extrémités du cadran (l'anneau, fermé, les écrit sous l'unité)
        lo_t, hi_t, px = format_scale_bound(lo), format_scale_bound(hi), d * 0.085
        if style == "ring":
            self._text(p, QRectF(x, by + d * 0.71, d, d * 0.10), f"{lo_t} – {hi_t}", px, color)
            return
        if style in ("arc", "brush"):
            y, inset = by + d * 0.84, d * 0.10       # entre les deux bouts de l'arc, en bas
        else:
            y, inset = by + d * 0.51, 0.0             # demi-cercle, aiguille : sous les deux bouts
        w = d * (0.36 if style in ("arc", "brush") else 0.28)     # la valeur est écrite au milieu
        self._text(p, QRectF(x + inset, y, w, d * 0.11), lo_t, px, color, align=Qt.AlignLeft | Qt.AlignTop)
        self._text(p, QRectF(x + d - inset - w, y, w, d * 0.11), hi_t, px, color, align=Qt.AlignRight | Qt.AlignTop)


GRAPH_PX_BUCKET = 4         # pixels par tranche de temps du graphique : un trait plus fin ne se verrait pas
GRAPH_MIN_BUCKETS = 30


def thin_points(pts: list, buckets: int) -> list:
    # Historique ramené à la largeur du graphique : par tranche de temps, son plus bas et son plus haut relevé (dans
    # leur ordre), pour garder les pointes ; le dernier relevé reste. Le dessin d'un modèle coûte selon le nombre de
    # points : 600 secondes de relevés sur un graphique de 640 px en dessinaient 600
    if len(pts) <= 2 * buckets or buckets < 1:
        return pts
    t0, t1 = pts[0][0], pts[-1][0]
    span = (t1 - t0) or 1.0
    out, cur, lo, hi = [], -1, None, None
    for pt in pts[:-1]:
        b = min(buckets - 1, int((pt[0] - t0) / span * buckets))
        if b != cur:
            if lo is not None:
                out.extend((lo, hi) if lo is not hi and lo[0] < hi[0] else (hi, lo) if lo is not hi else (lo,))
            cur, lo, hi = b, pt, pt
        else:
            if pt[1] < lo[1]:
                lo = pt
            if pt[1] > hi[1]:
                hi = pt
    if lo is not None:
        out.extend((lo, hi) if lo is not hi and lo[0] < hi[0] else (hi, lo) if lo is not hi else (lo,))
    out.append(pts[-1])
    return out


class _ValueMixin:
    # Texte et couleur de la valeur d'un graphique ou d'une jauge linéaire (« OFF » quand la source est décochée)
    def _value_text(self) -> str:
        if self._value is SOURCE_OFF:
            return tr("value_off")
        return f"{format_gauge_value(self._value, self.value_decimals)} {self._unit}".strip()

    def _value_color(self) -> str:
        return SOURCE_OFF_COLOR if self._value is SOURCE_OFF else graph_value_color(self._g, self._value)


class GraphPanel(_ValueMixin, QWidget):
    # Dessine un graphique : en-tête (titre à gauche, valeur actuelle à droite), puis la courbe des
    # dernières secondes selon le modèle ; prend toute la place de son bloc.
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.value_decimals = None          # décimales, posées par l'overlay
        self.value_decimals2 = None         # décimales du second capteur
        self._g = default_graph_settings()
        self._scale = 1.0
        self._font_family = "Segoe UI"
        self._unit_color = "#8D99AE"
        self._value = None
        self._unit = ""
        self._title = ""
        self._now: float | None = None          # instant imposé (tests, captures) ; sinon l'heure actuelle
        self._second: tuple | None = None       # second capteur d'un modèle à deux capteurs : (valeur, unité, nom)
        self.setMinimumSize(30, 20)

    def configure(self, g: dict, scale: float, font_family: str, unit_color: str):
        self._g = clean_graph_settings(g, g.get("color", "#4EA8DE"))
        # Titre dessiné ou non : donné par l'overlay (nom montré, et pas dans le cadre du bloc)
        self._g["show_title"] = bool(g.get("show_title", True))
        self._scale = max(SCALE_MIN, float(scale))
        self._font_family = font_family
        self._unit_color = unit_color
        anim_clock().follow(self, "graph", self._g.get("style", ""))
        self.updateGeometry()
        self.update()

    def set_values(self, value, unit: str, title: str):
        self._value, self._unit, self._title = value, unit or "", title or ""
        self.update()

    def set_second(self, value, unit: str, title: str):
        self._second = (value, unit or "", title or "")
        self.update()

    def sizeHint(self):
        return QSize(int(round(GRAPH_NATURAL_SIZE[0] * self._scale)), int(round(GRAPH_NATURAL_SIZE[1] * self._scale)))

    def minimumSizeHint(self):
        # Le bloc peut être plus petit que la taille naturelle : la courbe se resserre
        return QSize(int(round(60 * self._scale)), int(round(30 * self._scale)))

    def points(self, key: str | None = None, thin: bool = True) -> list:
        # (instant, valeur) des dernières secondes affichées, du capteur du graphique (ou de celui donné) ; allégés à
        # la largeur du graphique, sauf thin=False
        now = self._now if self._now is not None else time.monotonic()
        dur = self._g.get("duration", 60)
        key = self._g.get("key", "") if key is None else key
        pts = [(t, v) for t, v in GRAPH_HISTORY.get(key, ()) if 0 <= now - t <= dur]
        if not thin:
            return pts
        return thin_points(pts, max(GRAPH_MIN_BUCKETS, int(self.width() * self.devicePixelRatioF()) // GRAPH_PX_BUCKET))

    def _paint_duo(self, p: QPainter):
        # Modèle à deux capteurs : chaque capteur sa courbe et sa couleur ; échelle commune, ou la sienne
        g, s = self._g, self._scale
        v2, u2, t2 = self._second or (None, "", "")
        off1, off2 = self._value is SOURCE_OFF, v2 is SOURCE_OFF
        p1 = [] if off1 else self.points()
        p2 = [] if off2 or not g.get("key2") else self.points(g["key2"])
        vals1, vals2 = [v for _t, v in p1], [v for _t, v in p2]
        if g.get("same_scale", True):
            lo1, hi1 = graph_range(g, vals1 + vals2)
            lo2, hi2 = lo1, hi1
        else:
            lo1, hi1 = graph_range(g, vals1)
            lo2, hi2 = graph_range(dict(g, auto_range=g.get("auto_range2", True), min=g.get("min2", 0.0),
                                        max=g.get("max2", 100.0)), vals2)
        now = self._now if self._now is not None else time.monotonic()
        dur = float(g["duration"])
        dec = self.value_decimals

        def x(t):
            return max(0.0, min(1.0, 1.0 - (now - t) / dur))

        def text(v, u):
            return tr("value_off") if v is SOURCE_OFF else f"{format_gauge_value(v, dec)} {u}".strip()

        def text2(v, u):
            return tr("value_off") if v is SOURCE_OFF else f"{format_gauge_value(v, self.value_decimals2)} {u}".strip()

        def gap(d):
            return tr("graph_duo_gap", v=("+" if d >= 0 else "−") + format_gauge_value(abs(d), dec))

        a = {"name": self._title if g["show_title"] else "", "text": text(self._value, self._unit) if g["show_value"]
             else "", "color": SOURCE_OFF_COLOR if off1 else g["color"], "pts": [(x(t), v) for t, v in p1],
             "lo": lo1, "hi": hi1, "fmt": format_scale_bound, "gap": gap,
             "value_color": SOURCE_OFF_COLOR if off1 else self._value_color(),
             "unit": "" if off1 else self._unit, "unit_color": g.get("unit_color") or ""}
        b = {"name": t2 if g["show_title"] else "",
             "text": text2(v2, u2) if g["show_value"] else "",
             "color": SOURCE_OFF_COLOR if off2 else g.get("color_b", GAUGE_DUO_COLOR),
             "pts": [(x(t), v) for t, v in p2], "lo": lo2, "hi": hi2, "fmt": format_scale_bound,
             "value_color": SOURCE_OFF_COLOR if off2 else (g.get("value_color2") or "#FFFFFF"),
             "unit": "" if off2 else u2, "unit_color": g.get("unit_color2") or ""}
        # Relevés au même instant (une lecture par seconde) : le second capteur est cherché dans son historique entier,
        # l'allègement de chaque courbe ne gardant pas les mêmes instants
        second = dict(self.points(g["key2"], thin=False)) if p2 else {}
        pairs = [(x(t), v, second.get(t)) for t, v in p1]
        show_head = bool(a["name"] or a["text"] or b["name"] or b["text"])
        r = duo_title_head(p, QRectF(self.rect()), g, s, self._font(11 * s, True))
        # Source décochée : « OFF » au lieu d'un graphique vide ou de « En attente » ; les modèles qui mettent les
        # deux capteurs ensemble (empilées, écart, nuage) n'ont rien à dessiner dès qu'un des deux manque
        waiting, waiting_col = tr("graph_waiting"), ""
        if (off1 and off2) or ((off1 or off2) and g["style"] in ("duo_stack", "duo_gap", "duo_scatter")):
            a["pts"], b["pts"], pairs, waiting, waiting_col = [], [], [], tr("value_off"), SOURCE_OFF_COLOR
        paint_duo_graph(p, g["style"], r, s, self._font_family, self._unit_color, a, b, pairs,
                        show_head, g["grid"], waiting, waiting_col)

    def _font(self, px: float, bold: bool = False) -> QFont:
        return panel_font(self._font_family, px, bold)

    def plot_rect(self) -> QRectF:
        # Zone de la courbe (sous l'en-tête ; avec « Minimal », la valeur prend la droite)
        g, s = self._g, self._scale
        pad = max(2.0, 3 * s)
        head = (g["show_title"] and bool(self._title)) or (g["show_value"] and g["style"] != "minimal")
        top = pad + (max(10.0, 15 * s) if head else 0.0)
        right = self.width() - pad
        if g["style"] == "minimal" and g["show_value"]:
            p_font = self._font(14 * s, True)
            right -= QFontMetricsF(p_font).horizontalAdvance(self._value_text()) + 6 * s
        return QRectF(pad, top, max(4.0, right - pad), max(4.0, self.height() - pad - top))

    def paintEvent(self, event):
        g, s = self._g, self._scale
        style = g["style"]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if style in GRAPH_DUO_STYLES:
            self._paint_duo(p)
            p.end()
            return
        pad = max(2.0, 3 * s)
        own_unit = self._g.get("unit_color") or self._unit_color
        unit_col = QColor(own_unit) if QColor(own_unit).isValid() else QColor("#8D99AE")
        # En-tête : titre à gauche, valeur actuelle à droite
        head_h = max(10.0, 15 * s)
        if g["show_title"] and self._title:
            w = self.width() * (0.62 if g["show_value"] and style != "minimal" else 1.0) - pad * 2
            draw_titled(p, QRectF(pad, pad, w, head_h), self._title, self._font(11 * s, True), g["title_color"],
                        g.get("title_icon", ""), Qt.AlignLeft | Qt.AlignVCenter)
        if g["show_value"] and style != "minimal":
            p.setFont(self._font(12 * s, True))
            draw_value_unit(p, QRectF(pad, pad, self.width() - pad * 2, head_h), Qt.AlignRight | Qt.AlignVCenter,
                            self._value_text(), self._unit, self._value_color(), self._g.get("unit_color"))
        r = self.plot_rect()
        # source décochée : plus de courbe, « OFF » au milieu
        pts = [] if self._value is SOURCE_OFF else self.points()
        vals = [v for _t, v in pts]
        lo, hi = graph_range(g, vals)
        span = hi - lo if hi > lo else 1.0
        dur = float(g["duration"])
        now = self._now if self._now is not None else time.monotonic()

        def X(t):
            return r.right() - (now - t) / dur * r.width()

        def Y(v):
            return r.bottom() - max(0.0, min(1.0, (v - lo) / span)) * r.height()

        # Grille : cadre du bas et 3 lignes pointillées ; bas et haut de l'échelle : case « Min / max »
        if style in MODEL_GRAPHS:
            if not pts:
                p.setFont(self._font(10 * s))
                off = self._value is SOURCE_OFF
                p.setPen(QColor(SOURCE_OFF_COLOR) if off else unit_col)
                p.drawText(r, Qt.AlignCenter, tr("value_off") if off else tr("graph_waiting"))
            else:
                # Dessin du modèle : historique ramené entre 0 et 1 sur l'échelle, couleur selon le dernier relevé
                fr = [(max(0.0, min(1.0, 1.0 - (now - t) / dur)), max(0.0, min(1.0, (v - lo) / span)))
                      for t, v in pts]
                ctx = GraphCtx(fr, graph_color(g, vals[-1]), g.get("color2") or GRAPH_MODEL_COLORS[style][1]
                               or g["color"], self._value_color(), anim_time(), s,
                               lambda f, lo=lo, span=span: format_scale_bound(lo + f * span),
                               tuple(format_gauge_value(v, self.value_decimals)
                                     for v in (vals[-1], max(vals), min(vals))))
                paint_model_graph(p, style, r, ctx)
            p.end()
            return
        if g["grid"] and style != "minimal":
            pen = QPen(QColor(255, 255, 255, 34), 1)
            pen.setStyle(Qt.DotLine)
            p.setPen(pen)
            for k in (1, 2, 3):
                y = r.top() + r.height() * k / 4.0
                p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QPen(QColor(255, 255, 255, 50), 1))
            p.drawLine(QPointF(r.left(), r.bottom()), QPointF(r.right(), r.bottom()))
        if g.get("show_bounds", True) and style != "minimal":
            if r.height() >= 26 * s:
                p.setFont(self._font(8.5 * s))
                p.setPen(unit_col)
                p.drawText(QRectF(r.left() + 2, r.top(), r.width(), 12 * s), Qt.AlignLeft | Qt.AlignTop,
                           format_scale_bound(hi))
                p.drawText(QRectF(r.left() + 2, r.bottom() - 12 * s, r.width(), 12 * s),
                           Qt.AlignLeft | Qt.AlignBottom, format_scale_bound(lo))
        # Seuils : lignes tiretées orange et rouge
        if style == "thresholds":
            for val, c in ((g["warn"], THRESH_WARN_COLOR), (g["crit"], THRESH_CRIT_COLOR)):
                if lo <= val <= hi:
                    pen = QPen(QColor(c), max(1.0, s))
                    pen.setStyle(Qt.DashLine)
                    p.setPen(pen)
                    p.drawLine(QPointF(r.left(), Y(val)), QPointF(r.right(), Y(val)))
        if g["marker"] and style != "minimal" and lo <= g["marker_value"] <= hi:
            # Repère : trait fin tireté de la couleur du titre, sa valeur écrite au bout, à droite
            my = Y(g["marker_value"])
            mc = QColor(g["title_color"])
            mc.setAlpha(170)
            pen = QPen(mc, max(1.0, 1.1 * s))
            pen.setDashPattern([5, 3])
            p.setPen(pen)
            p.drawLine(QPointF(r.left(), my), QPointF(r.right(), my))
            p.setFont(self._font(8.5 * s, True))
            p.setPen(mc)
            p.drawText(QRectF(r.left(), my - 13 * s, r.width() - 2, 12 * s), Qt.AlignRight | Qt.AlignBottom,
                       format_scale_bound(g["marker_value"]))
        if not pts:
            p.setFont(self._font(10 * s))
            off = self._value is SOURCE_OFF
            p.setPen(QColor(SOURCE_OFF_COLOR) if off else unit_col)
            p.drawText(r, Qt.AlignCenter, tr("value_off") if off else tr("graph_waiting"))
            p.end()
            return
        base = QColor(g["color"])
        by_thresh = g["thresh"] or style == "thresholds"
        lw = max(1.2, (1.4 if style == "minimal" else 2.0) * s)
        if style == "bars":
            n = max(6, int(r.width() / max(3.0, 5 * s)))
            bw = r.width() / n
            buckets = [None] * n
            for t, v in pts:
                i = min(n - 1, max(0, int((X(t) - r.left()) / bw)))
                buckets[i] = v if buckets[i] is None else max(buckets[i], v)
            p.setPen(Qt.NoPen)
            for i, v in enumerate(buckets):
                if v is None:
                    continue
                p.setBrush(QColor(graph_color(g, v)) if by_thresh else base)
                y = Y(v)
                p.drawRect(QRectF(r.left() + i * bw + 0.5, y, max(1.0, bw - 1.5), max(1.0, r.bottom() - y)))
        else:
            xy = [(X(t), Y(v), v) for t, v in pts]
            if style == "step":
                path_pts = []
                for i, (x, y, v) in enumerate(xy):
                    if i:
                        path_pts.append((x, xy[i - 1][1], xy[i - 1][2]))
                    path_pts.append((x, y, v))
                xy = path_pts
            if style == "area":
                path = QPainterPath(QPointF(xy[0][0], r.bottom()))
                for x, y, _v in xy:
                    path.lineTo(x, y)
                path.lineTo(xy[-1][0], r.bottom())
                path.closeSubpath()
                fill = QColor(base)
                fill.setAlpha(70)
                p.setPen(Qt.NoPen)
                p.setBrush(fill)
                p.drawPath(path)
            p.setBrush(Qt.NoBrush)
            if by_thresh:
                # Chaque segment prend la couleur de la valeur qu'il atteint
                for (x0, y0, _v0), (x1, y1, v1) in zip(xy, xy[1:]):
                    pen = QPen(QColor(graph_color(g, v1)), lw)
                    pen.setCapStyle(Qt.RoundCap)
                    p.setPen(pen)
                    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
            else:
                path = QPainterPath(QPointF(xy[0][0], xy[0][1]))
                for x, y, _v in xy[1:]:
                    path.lineTo(x, y)
                pen = QPen(base, lw)
                pen.setJoinStyle(Qt.RoundJoin)
                p.setPen(pen)
                p.drawPath(path)
            # Point sur la dernière valeur
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(graph_color(g, xy[-1][2])) if by_thresh else base)
            p.drawEllipse(QPointF(xy[-1][0], xy[-1][1]), max(2.0, 2.6 * s), max(2.0, 2.6 * s))
        # Minimal : la valeur actuelle à droite de la courbe
        if style == "minimal" and g["show_value"]:
            p.setFont(self._font(14 * s, True))
            draw_value_unit(p, QRectF(r.right() + 4 * s, r.top(), self.width() - r.right() - 4 * s - pad, r.height()),
                            Qt.AlignRight | Qt.AlignVCenter, self._value_text(), self._unit, self._value_color(),
                            self._g.get("unit_color"))
        p.end()


class LinearPanel(_ValueMixin, QWidget):
    # Dessine une jauge linéaire, horizontale ou verticale. Horizontale : titre à gauche et valeur à
    # droite au-dessus de la barre, bornes dessous. Verticale : titre en haut, valeur en bas, bornes à droite.
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.value_decimals = None          # décimales, posées par l'overlay
        self.value_decimals2 = None         # décimales du second capteur
        self._seen2 = None                  # minimum et maximum vus du second capteur
        self._g = default_linear_settings()
        self._scale = 1.0
        self._font_family = "Segoe UI"
        self._unit_color = "#8D99AE"
        self._value = None
        self._unit = ""
        self._title = ""
        self._seen = None
        self._second: tuple | None = None       # second capteur d'un modèle à deux capteurs : (valeur, unité, nom)
        self._seen2 = None
        self.setMinimumSize(20, 20)

    def configure(self, g: dict, scale: float, font_family: str, unit_color: str):
        self._g = clean_linear_settings(g, (g or {}).get("color", "#4EA8DE"))
        # Titre dessiné ou non : donné par l'overlay (nom montré, et pas dans le cadre du bloc)
        self._g["show_title"] = bool((g or {}).get("show_title", True))
        self._scale = max(SCALE_MIN, float(scale))
        self._font_family = font_family
        self._unit_color = unit_color
        anim_clock().follow(self, "linear", self._g.get("style", ""))
        self.updateGeometry()
        self.update()

    def set_values(self, value, unit: str, title: str):
        before = (self._value, self._unit, self._title, self._seen)
        self._value, self._unit, self._title = value, unit or "", title or ""
        self._seen = note_gauge_value(self._g.get("key", ""), None if value is SOURCE_OFF else value)
        if (self._value, self._unit, self._title, self._seen) != before:
            self.update()                   # relue chaque seconde : redessinée seulement quand elle change

    def set_second(self, value, unit: str, title: str):
        before = (self._second, self._seen2)
        self._second = (value, unit or "", title or "")
        self._seen2 = note_gauge_value(self._g.get("key2", ""), None if value is SOURCE_OFF else value)
        if (self._second, self._seen2) != before:
            self.update()               # relue chaque seconde : redessinée seulement quand elle change

    def _paint_duo(self, p: QPainter):
        # Modèle à deux capteurs : chaque capteur sa barre (ou son repère) et sa couleur ; les seuils valent pour le
        # capteur 1
        g, s = self._g, self._scale
        v2, u2, t2 = self._second or (None, "", "")
        off1, off2 = self._value is SOURCE_OFF, v2 is SOURCE_OFF
        lo1, hi1 = self.scale_range()
        if g.get("same_scale", True):
            lo2, hi2 = lo1, hi1
        else:
            lo2, hi2 = value_range(dict(g, auto_range=g.get("auto_range2", True), min=g.get("min2", 0.0),
                                        max=g.get("max2", 100.0)), self._seen2)
        text2 = tr("value_off") if off2 else f"{format_gauge_value(v2, self.value_decimals2)} {u2}".strip()
        a = {"name": self._title, "text": self._value_text(), "f": self.fraction(),
             "color": SOURCE_OFF_COLOR if off1 else graph_color(g, self._value), "value_color": self._value_color(),
             "lo_text": format_scale_bound(lo1), "hi_text": format_scale_bound(hi1),
             "unit": "" if off1 else self._unit, "unit_color": g.get("unit_color") or ""}
        b = {"name": t2, "text": text2, "f": gauge_fraction(v2, lo2, hi2) if v2 not in (None, SOURCE_OFF) else 0.0,
             "color": SOURCE_OFF_COLOR if off2 else g.get("color_b", GAUGE_DUO_COLOR),
             "value_color": SOURCE_OFF_COLOR if off2 else (g.get("value_color2") or "#FFFFFF"),
             "lo_text": format_scale_bound(lo2), "hi_text": format_scale_bound(hi2),
             "unit": "" if off2 else u2, "unit_color": g.get("unit_color2") or ""}
        own_unit = self._g.get("unit_color") or self._unit_color
        unit_col = own_unit if QColor(own_unit).isValid() else "#8D99AE"
        r = duo_title_head(p, QRectF(self.rect()), g, s, self._font(11 * s, True))
        paint_duo_linear(p, g["style"], r, s, self._font_family, unit_col, a, b, g["show_title"],
                         g["show_value"], g["show_bounds"])

    def scale_range(self) -> tuple[float, float]:
        # Échelle fixée ou automatique (plus haut vu depuis le lancement, arrondi) ; modèle à deux capteurs à la
        # même échelle : automatique, elle tient les deux capteurs
        seen = self._seen
        if self._g.get("style") in LINEAR_DUO_STYLES and self._g.get("same_scale", True) and self._g.get("key2"):
            seen = seen_union(seen, self._seen2)
        return value_range(self._g, seen)

    def sizeHint(self):
        w, h = LINEAR_NATURAL_SIZE[self._g["orientation"]]
        return QSize(int(round(w * self._scale)), int(round(h * self._scale)))

    def minimumSizeHint(self):
        if self._g["orientation"] == "vertical":
            return QSize(int(round(30 * self._scale)), int(round(70 * self._scale)))
        return QSize(int(round(70 * self._scale)), int(round(26 * self._scale)))

    def _font(self, px: float, bold: bool = False) -> QFont:
        return panel_font(self._font_family, px, bold)

    def fraction(self) -> float:
        lo, hi = self.scale_range()
        return gauge_fraction(self._value, lo, hi) if self._value not in (None, SOURCE_OFF) else 0.0

    def axis(self):
        # Axe de la jauge : (orientation, début, fin, centre, épaisseur) en pixels. Horizontale : de gauche à
        # droite ; verticale : de bas en haut (début = bas).
        g, s = self._g, self._scale
        W, H = float(self.width()), float(self.height())
        pad = max(2.0, 3 * s)
        head = max(10.0, 15 * s)
        small = max(8.0, 11 * s)
        style = g["style"]
        if g["orientation"] == "vertical":
            top = pad + (head if g["show_title"] and self._title else 0.0)
            bottom = H - pad - (head if g["show_value"] else 0.0)
            bound = format_scale_bound(self.scale_range()[1])
            right_lbl = (QFontMetricsF(self._font(8.5 * s)).horizontalAdvance(bound) + 4 * s) \
                if g["show_bounds"] else 0.0
            cx = (W - right_lbl) / 2.0
            t = max(4.0, min(14 * s, (W - right_lbl) * 0.32))
            ext = t * (0.9 if style == "ruler" else 0.6)
            start = t * 1.1 if style == "thermo" else ext       # le réservoir du thermomètre, en bas
            return "v", bottom - start, top + ext, cx, t
        top = pad + (head if (g["show_title"] and self._title) or g["show_value"] else 0.0)
        bottom = H - pad - (small if g["show_bounds"] else 0.0)
        t = max(4.0, min(14 * s, (bottom - top) * (0.45 if style == "ruler" else 0.7)))
        cy = (top + bottom) / 2.0
        ext = t * 0.6
        start = t * 0.9 if style == "thermo" else ext           # le réservoir du thermomètre, à gauche
        return "h", pad + start, W - pad - ext, cy, t

    def paintEvent(self, event):
        g, s = self._g, self._scale
        style = g["style"]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if style in LINEAR_DUO_STYLES:
            self._paint_duo(p)
            p.end()
            return
        W, H = float(self.width()), float(self.height())
        pad = max(2.0, 3 * s)
        head = max(10.0, 15 * s)
        own_unit = self._g.get("unit_color") or self._unit_color
        unit_col = QColor(own_unit) if QColor(own_unit).isValid() else QColor("#8D99AE")
        track = QColor(255, 255, 255, 36)
        base = QColor(g["color"])
        off = self._value is SOURCE_OFF                   # source décochée : jauge vide, repère gris
        cur = QColor(track) if off else QColor(graph_color(g, self._value))   # orange / rouge si la case est cochée
        f = self.fraction()
        ori, a0, a1, c, t = self.axis()
        L = a1 - a0

        def pt(a, o=0.0):
            # Point à la fraction a de l'axe, décalé de o pixels en travers
            return QPointF(a0 + a * L, c + o) if ori == "h" else QPointF(c + o, a0 + a * L)

        def rect(a, b, o, th):
            # Rectangle de la fraction a à b de l'axe, d'épaisseur th, décalé de o en travers
            if ori == "h":
                return QRectF(a0 + a * L, c + o, (b - a) * L, th)
            return QRectF(c + o, a0 + b * L, th, (a - b) * L if L < 0 else (b - a) * L).normalized()

        # Textes : titre, valeur, bornes
        if g["show_title"] and self._title:
            tf, ti = self._font(11 * s, True), g.get("title_icon", "")
            if ori == "h":
                w = W * (0.62 if g["show_value"] else 1.0) - pad * 2
                draw_titled(p, QRectF(pad, pad, w, head), self._title, tf, g["title_color"], ti,
                            Qt.AlignLeft | Qt.AlignVCenter)
            else:
                draw_titled(p, QRectF(pad, pad, W - pad * 2, head), self._title, tf, g["title_color"], ti)
        if g["show_value"]:
            p.setFont(self._font(12 * s, True))
            vr, va = ((QRectF(pad, pad, W - pad * 2, head), Qt.AlignRight | Qt.AlignVCenter) if ori == "h"
                      else (QRectF(0, H - pad - head, W, head), Qt.AlignCenter))
            draw_value_unit(p, vr, va, self._value_text(), self._unit, self._value_color(), self._g.get("unit_color"))
        if g["show_bounds"]:
            p.setFont(self._font(8.5 * s))
            p.setPen(unit_col)
            lo_t, hi_t = (format_scale_bound(v) for v in self.scale_range())
            if ori == "h":
                y = H - pad - max(8.0, 11 * s)
                p.drawText(QRectF(pad, y, W / 2, max(8.0, 11 * s)), Qt.AlignLeft | Qt.AlignVCenter, lo_t)
                p.drawText(QRectF(W / 2, y, W / 2 - pad, max(8.0, 11 * s)), Qt.AlignRight | Qt.AlignVCenter, hi_t)
            else:
                x = c + t * (1.5 if style == "ruler" else 0.6) + 3 * s      # à droite des graduations de la règle
                hh = max(8.0, 11 * s)
                p.drawText(QRectF(x, a1 - hh / 2, W - x, hh), Qt.AlignLeft | Qt.AlignVCenter, hi_t)
                p.drawText(QRectF(x, a0 - hh / 2, W - x, hh), Qt.AlignLeft | Qt.AlignVCenter, lo_t)

        p.setPen(Qt.NoPen)
        if style in ("bar", "gradient"):
            r = rect(0, 1, -t / 2, t)
            p.setBrush(track)
            p.drawRoundedRect(r, t / 2, t / 2)
            if f > 0:
                fr = rect(0, max(f, t / max(1.0, abs(L))), -t / 2, t)
                if style == "gradient":
                    # Votre couleur au début, puis orange, puis rouge en bout de jauge
                    grad = QLinearGradient(pt(0), pt(1))
                    grad.setColorAt(0.0, base)
                    grad.setColorAt(0.7, QColor(THRESH_WARN_COLOR))
                    grad.setColorAt(1.0, QColor(THRESH_CRIT_COLOR))
                    p.setBrush(grad)
                else:
                    p.setBrush(cur)
                p.drawRoundedRect(fr, t / 2, t / 2)
        elif style == "segments":
            n = max(6, min(30, int(abs(L) / max(6.0, 9 * s))))
            gap = max(1.0, 2 * s) / max(1.0, abs(L))
            th = t * 1.2
            for k in range(n):
                on = (k + 1) / n <= f + 1e-9
                if on:
                    # Avec « Couleur selon seuil », chaque segment prend la couleur de sa propre valeur
                    lo, hi = self.scale_range()
                    p.setBrush(QColor(segment_color(g, lo, hi, k, n, self._value)) if g["thresh"] else base)
                else:
                    p.setBrush(track)
                p.drawRoundedRect(rect(k / n, (k + 1) / n - gap, -th / 2, th), 1.5 * s, 1.5 * s)
        elif style == "thermo":
            r_b = t * 0.85
            ab = (r_b * 1.4) / max(1.0, abs(L))             # place du réservoir, au début de l'axe
            tw = t * 0.6
            p.setBrush(track)
            p.drawRoundedRect(rect(ab * 0.5, 1, -tw / 2, tw), tw / 2, tw / 2)
            if f > 0:
                p.setBrush(cur)
                p.drawRoundedRect(rect(ab * 0.5, ab * 0.5 + (1 - ab * 0.5) * f, -tw / 2, tw), tw / 2, tw / 2)
            p.setBrush(cur if self._value is not None and not off else track)
            p.drawEllipse(pt(0), r_b, r_b)
        elif style == "ruler":
            th = max(2.0, t * 0.35)
            p.setBrush(track)
            p.drawRoundedRect(rect(0, 1, -th / 2, th), th / 2, th / 2)
            if f > 0:
                p.setBrush(cur)
                p.drawRoundedRect(rect(0, f, -th / 2, th), th / 2, th / 2)
            p.setPen(QPen(unit_col, max(1.0, s)))
            for k in range(11):
                o2 = t * (1.25 if k % 5 == 0 else 0.85)
                p.drawLine(pt(k / 10, th / 2 + t * 0.15), pt(k / 10, th / 2 + o2))
            # Curseur triangulaire de l'autre côté, pointé sur la valeur
            d = t * 0.45 / max(1.0, abs(L))
            tri = QPainterPath(pt(f, -th / 2 - 1))
            tri.lineTo(pt(f - d, -th / 2 - t * 0.9))
            tri.lineTo(pt(f + d, -th / 2 - t * 0.9))
            tri.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(cur)
            p.drawPath(tri)
        else:   # « slim » : trait fin et point sur la valeur
            th = max(2.0, 2 * s)
            p.setBrush(track)
            p.drawRect(rect(0, 1, -th / 2, th))
            p.setBrush(cur)
            if f > 0:
                p.drawRect(rect(0, f, -th / 2, th))
            p.drawEllipse(pt(f), t * 0.5, t * 0.5)
        p.end()
