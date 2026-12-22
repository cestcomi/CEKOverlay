# Plan des blocs (PlanCanvas) : les blocs à leur place, souris, clavier, zoom, grille à montrer ou cacher

import math
import time

from PySide6.QtCore import QEvent, QLineF, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from cekoverlay.blocks import BLOCK_ZOOM_RANGE
from cekoverlay.plan import (
    PLAN_FINE_STEP,
    PLAN_GRID_PX,
    PLAN_GRID_RANGE,
    clean_pos,
    next_grid,
    plan_bbox,
    snap_grid,
    snap_px,
)
from cekoverlay.texts import tr
from cekoverlay.ui.plan_parts import (
    PLAN_BLOCK_COLOR,
    PLAN_DRAG_MIN_PX,
    PLAN_GRID_MIN_STEP,
    PLAN_MIN_CELL,
    REAL_ZOOM_RANGE,
    WHEEL_ZOOM_STEP,
    ZOOM_STEP,
)
from cekoverlay.ui.theme import ACTIVE_TEXT_COLOR, INFO_TEXT_COLOR, OVERLAY_ZONE_BORDER, OVERLAY_ZONE_FILL

PLAN_SLOT_COLOR = "#5FCFB8"        # emplacements à remplir


class PlanCanvas(QWidget):
    # Le plan éditable : les blocs à leur place, sur une grille au pas en pixels de l'overlay.
    # Glisser = déplacer (tous les blocs choisis), coin en bas à droite = redimensionner, Échap = annuler le glisser.
    # Un bloc se pose où on le lâche, même par-dessus d'autres blocs (derrière ou devant eux) : sur les lignes de la
    # grille montrée, sinon au pixel (Alt + glisser, Alt + flèches : au pixel). Sélection : clic, Ctrl + clic
    # (ajouter / retirer), rectangle tracé depuis une zone vide, Ctrl + A. Flèches = ligne suivante de la grille,
    # sinon un pixel (Maj + flèches = taille d'un bloc seul). Double-clic = ajuster le bloc à son contenu. Le bloc
    # principal d'une sélection multiple (trait épais) sert de référence à « Aligner ».
    MAX_ZOOM = 12.0
    selection_changed = Signal(str, list)
    moved_many = Signal(dict)
    frame_zoomed = Signal(float)           # coin du cadre de l'overlay : tout l'overlay zoomé de ce facteur
    frame_sized = Signal(list)             # bord du cadre : nouvelle taille de l'overlay [largeur, hauteur] px
    bg_image_changed = Signal(dict)        # image de fond glissée {"dx", "dy"} (pixels) ou zoomée {"f"}
    fit_requested = Signal(str)
    context_requested = Signal(str, QPoint)
    delete_requested = Signal()            # touche Suppr
    duplicate_requested = Signal()         # Ctrl + D
    lock_requested = Signal()              # Ctrl + L : verrouiller / déverrouiller les blocs choisis
    style_copy_requested = Signal()        # Ctrl + Maj + C : copier le style du bloc principal
    style_paste_requested = Signal()       # Ctrl + Maj + V : coller le cadre et le fond
    locked_skipped = Signal(int)           # blocs verrouillés de la sélection restés en place
    zoom_changed = Signal(float)           # zoom du plan (1.0 = tout le plan visible)
    view_changed = Signal()                # défilement ou zoom : les ascenseurs suivent
    HANDLE = 10

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(320, 260)
        self.key_repeat = False             # vrai pendant le déplacement d'une flèche maintenue (répétition)
        self.group_factor = None            # poignée d'un groupe relâchée : facteur de taille de tous les blocs
        self.width_only = False             # trait d'un bord relâché : la taille seule, pas le zoom
        self.frame_zoom_range = (0.1, 10.0)  # zoom permis au coin du cadre (donné par l'espace des blocs)
        self.frame_zoom_origin = (0.0, 0.0)  # point fixe de ce zoom, en cases (zoom_origin)
        self._items: list[dict] = []        # {id, name, pos, shown}
        self._images: dict = {}
        # Écran dessiné à sa vraie taille : {"w", "h" (pixels), "unit" (pixels d'une case),
        # "chosen" (écran cible choisi) ou non (écran actuel de l'overlay), "name"} ; None = rien à dessiner
        self._screen = None
        self._real_unit = None              # taille d'une case sur l'overlay (pixels) : zoom en taille réelle
        # Fond de l'overlay (couleur, image) : {"pix": QPixmap, "rect": [x, y, l, h] en cases} ; None = la zone
        # de l'overlay est dessinée en simple teinte
        self._background = None
        self._bg_chosen = False             # image de fond choisie sur le plan (glisser, poignée de zoom)
        self._bg_locked = False             # fond verrouillé : un clic dessus ne le prend pas (choisir des blocs)
        self.frame_editable = True          # poignées du cadre de l'overlay (pas pour l'écran USB)
        self._sel = ""                      # bloc principal (panneau de droite)
        self._selection: set = set()        # blocs choisis
        self._drag = None
        self._cell = 20.0
        # Ctrl + molette = zoom (la molette fait alors défiler) ; « Annuler le zoom » revient à 1
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self._framed = False                # vue cadrée sur l'overlay : elle le reste quand le plan change de taille
        # Taille réelle demandée (clic sur le %) : gardée quand le plan change de taille (les ascenseurs prennent
        # leur place juste après le zoom), jusqu'au prochain zoom ou défilement
        self._pct_hold = None
        self._grid_on = True                # grille du plan (case « Afficher la grille ») : les blocs s'y aimantent
        self._grid_px = PLAN_GRID_PX        # son pas, en pixels de l'overlay
        self._hover = ""                    # bloc sous la souris : son contour se montre
        self._view_sig = None               # dernière vue signalée aux ascenseurs
        # Bloc qui vient d'être ajouté : éclair sarcelle qui s'efface
        self._flash = None
        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(40)
        self._flash_timer.timeout.connect(self.update)

    def set_data(self, items, images, sel, selection=None, screen=None, background=None,
                 real_unit=None):
        if self._drag is not None:
            return                          # pas de rafraîchissement au milieu d'un glisser
        self._background = background if background and background.get("pix") is not None else None
        self._items = [dict(x, pos=list(x["pos"])) for x in items if x.get("pos")]
        self._images = images
        self._screen = screen if screen and screen.get("unit", 0) > 0 and screen.get("w") and screen.get("h") else None
        self._real_unit = real_unit if real_unit and real_unit > 0 else None
        ids = {x["id"] for x in self._items}
        self._sel = sel if sel in ids else ""
        self._selection = {i for i in (selection if selection is not None else {sel}) if i in ids}
        if self._sel and self._sel not in self._selection:
            self._selection.add(self._sel)
        if self._selection or self._bg_image_cells() is None:
            self._bg_chosen = False
        self.update()

    def _bg_image_cells(self):
        # L'image de fond sur le plan, en cases depuis le coin de l'overlay : [x, y, l, h] ; None sans image
        bgd = self._background
        if bgd is None or not bgd.get("img"):
            return None
        bx, by = bgd["rect"][0], bgd["rect"][1]
        ix, iy, iw, ih = bgd["img"]
        return [bx + ix, by + iy, iw, ih]

    def set_bg_locked(self, on: bool):
        self._bg_locked = bool(on)
        if on and self._bg_chosen:
            self._bg_chosen = False
        self.update()

    def set_grid(self, on: bool):
        self._grid_on = bool(on)
        self.update()

    def set_grid_step(self, px: int):
        self._grid_px = max(PLAN_GRID_RANGE[0], min(PLAN_GRID_RANGE[1], int(px)))
        self.update()

    def _grid_step_px(self) -> float:
        # Pas des lignes dessinées, en pixels de l'overlay : plan très réduit, une ligne sur deux, sur quatre… (le
        # bloc se pose sur les lignes que l'on voit)
        px, u, cell = float(self._grid_px), self.real_unit(), self._cell
        if u and cell:
            while cell * px / u < PLAN_GRID_MIN_STEP:
                px *= 2
        return px

    def _snapper(self, fine: bool):
        # Grille montrée : sur ses lignes ; sinon (ou Alt) : au pixel de l'overlay
        u = self.real_unit()
        if self._grid_on and not fine:
            g = self._grid_step_px()
            return lambda v: snap_grid(v, u, g)
        return lambda v: snap_px(v, u)

    def set_real_percent(self, pct: float = 100.0):
        # Zoom en taille réelle (100 % = les blocs aussi grands que sur l'overlay), l'overlay au centre de la vue
        u, fit = self.real_unit(), self._fit()[0]
        if u and fit > 0:
            self.set_zoom(pct / 100.0 * u / fit, on_overlay=True)
            self._pct_hold = pct

    def show_real_size(self) -> bool:
        # L'overlay en taille réelle (100 %), au centre de la vue, s'il y tient entier ; faux sinon (rien ne change)
        u, bb = self.real_unit(), self.overlay_bbox()
        if not u or bb is None:
            return False
        ow, oh = bb[2] - bb[0], bb[3] - bb[1]
        if ow <= 0 or oh <= 0 or (ow + 1) * u > self.width() - 16 or (oh + 1) * u > self._view_h() - 16:
            return False
        self.set_real_percent(100.0)
        return True

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._pct_hold is not None:
            QTimer.singleShot(0, self._keep_real_percent)

    def _keep_real_percent(self):
        pct, now = self._pct_hold, self.real_percent()
        if pct is not None and now is not None and abs(now - pct) > 0.05:
            self.set_real_percent(pct)

    def _set_hover(self, bid: str):
        if bid != self._hover:
            self._hover = bid
            self.update()

    def leaveEvent(self, e):
        self._set_hover("")
        super().leaveEvent(e)

    def _draw_cells_pixmap(self, p: QPainter, pix, rect, o: QPointF, cell: float):
        # Image posée sur le plan (rect en cases) : seule la partie visible est mise à l'échelle
        x, y, w, h = rect
        t = QRectF(o.x() + x * cell, o.y() + y * cell, w * cell, h * cell)
        vis = t.intersected(QRectF(self.rect()))
        if vis.isEmpty() or t.width() <= 0 or t.height() <= 0:
            return
        sx, sy = pix.width() / t.width(), pix.height() / t.height()
        p.drawPixmap(vis, pix, QRectF((vis.left() - t.left()) * sx, (vis.top() - t.top()) * sy,
                                      vis.width() * sx, vis.height() * sy))

    def set_selection(self, ids, primary=""):
        self._selection = set(ids)
        self._sel = primary if primary in self._selection else (next(iter(self._selection)) if self._selection else "")
        self.update()

    def _emit_selection(self):
        order = [x["id"] for x in self._items if x["id"] in self._selection]
        self.selection_changed.emit(self._sel, order)

    # -- géométrie
    def _fit(self):
        # Taille d'une case pour que tout le plan tienne : les blocs et la fenêtre de l'overlay
        W, H = plan_bbox([x["pos"] for x in self._items])
        W, H = max(W, 4.0), max(H, 4.0)
        fw, fh = self.screen_cells()
        aw = max(W, fw or 0) + 3
        ah = max(H, fh or 0) + 3
        bgd = self._background
        if bgd is not None:
            # La fenêtre de l'overlay (taille libre agrandie, marges de la taille fixe) entre aussi dans la vue
            r = bgd["rect"]
            aw, ah = max(aw, r[0] + r[2] + 3), max(ah, r[1] + r[3] + 3)
        cell = max(PLAN_MIN_CELL, min((self.width() - 16) / aw, (self.height() - 16) / ah))
        return cell, (fw, fh), (W, H), (aw, ah)

    def screen_cells(self):
        # L'écran en cases (largeur, hauteur), ou (None, None)
        s = self._screen
        if not s:
            return None, None
        return s["w"] / s["unit"], s["h"] / s["unit"]

    def is_fixed(self) -> bool:
        # L'overlay a-t-il une taille fixe ?
        return bool((self._screen or {}).get("fixed"))

    def frame_cells(self):
        # Cadre de l'overlay, en cases depuis le coin du plan : (x, y, largeur, hauteur). En taille fixe,
        # la fenêtre de l'overlay elle-même (marges comprises), telle que la donne son fond
        fw, fh = self.screen_cells()
        bgd = self._background
        if self.is_fixed() and bgd is not None:
            return tuple(bgd["rect"])
        return 0.0, 0.0, fw, fh

    def zoom_bounds(self):
        # Zoom permis : de 25 % à 400 % de la taille réelle, en gardant toujours « tout le plan » (zoom 1) entre les
        # deux ; sans overlay : de tout le plan à MAX_ZOOM
        u = self.real_unit()
        fit = self._fit()[0]
        if not u or fit <= 0:
            return 1.0, self.MAX_ZOOM
        lo, hi = REAL_ZOOM_RANGE
        return min(1.0, lo * u / fit), max(1.0, min(self.MAX_ZOOM, hi * u / fit))

    def _clamp_zoom(self, z: float) -> float:
        lo, hi = self.zoom_bounds()
        return max(lo, min(hi, float(z)))

    def real_percent(self):
        # Taille sur le plan par rapport à la taille réelle de l'overlay (100 = même taille), ou None
        u = self.real_unit()
        if not u:
            return None
        return self._fit()[0] * self._zoom / u * 100.0

    def real_unit(self):
        # Taille réelle d'une case sur l'overlay (pixels), ou None
        return (self._screen or {}).get("unit") or self._real_unit

    def zoom_step(self, n: int):
        # Boutons − / + : un pas de zoom, l'overlay reste au centre de la vue
        self.set_zoom(self._zoom * (ZOOM_STEP ** n), on_overlay=True)

    def overlay_bbox(self, window: bool = True):
        # Encombrement de l'overlay, tel qu'il est dessiné (en cases) : sa fenêtre (sauf window=False) et ses blocs
        # affichés, même ceux qui en dépassent ; (x0, y0, x1, y1) ou None
        on = [x["pos"] for x in self._items if x["shown"]]
        if window and self._background is not None:
            on.append(self._background["rect"])
        if not on:
            return None
        return (min(r[0] for r in on), min(r[1] for r in on),
                max(r[0] + r[2] for r in on), max(r[1] + r[3] for r in on))

    def _view_h(self) -> float:
        # Hauteur utile de la vue (le zoom est sous le plan : rien ne la couvre)
        return max(1.0, float(self.height()))

    def _overlay_center_pan(self, cell: float):
        # Défilement qui met l'overlay au milieu de la vue utile : (x, y), ou None sans overlay
        bb = self.overlay_bbox()
        if bb is None:
            return None
        x0, y0, x1, y1 = bb
        return (8 + (x0 + x1) / 2 * cell - self.width() / 2, 8 + (y0 + y1) / 2 * cell - self._view_h() / 2)

    def _center_on_overlay(self, cell: float, only_if_fits: bool = False):
        # Fait défiler la vue pour que l'overlay soit au milieu (only_if_fits : seulement dans le sens où il
        # tient entier dans la vue)
        bb = self.overlay_bbox()
        if bb is None:
            return
        x0, y0, x1, y1 = bb
        cx, cy = self._overlay_center_pan(cell)
        px, py = self._pan.x(), self._pan.y()
        if not only_if_fits or (x1 - x0) * cell + 16 <= self.width():
            px = cx
        if not only_if_fits or (y1 - y0) * cell + 16 <= self._view_h():
            py = cy
        self._pan = QPointF(px, py)
        self._clamp_pan(cell)

    def set_zoom(self, zoom: float, center: QPointF | None = None, on_overlay: bool = False):
        # Zoom : le point au centre de la vue (ou center) reste en place ; on_overlay : l'overlay au centre
        self._framed = False
        self._pct_hold = None
        pt = center if center is not None else QPointF(self.width() / 2, self.height() / 2)
        c2 = self._zoom_around(zoom, pt)
        if c2 and on_overlay:
            self._center_on_overlay(c2)
        lo = self.zoom_bounds()[0]
        if lo < 1.0 and self._zoom <= lo + 1e-9:
            # Dézoomé au plus : il le reste quand la vue change de taille (ascenseurs qui se cachent…)
            self._pct_hold = REAL_ZOOM_RANGE[0] * 100.0
        self.update()
        self.zoom_changed.emit(self._zoom)

    def _zoom_around(self, zoom: float, pt: QPointF) -> float | None:
        # Zoom dont le point pt de la vue reste en place ; renvoie la taille d'une case quand la vue défile
        # (zoom au-delà de 100 %), sinon None
        o, c = self._origin(), self._cell
        px, py = (pt.x() - o.x()) / c, (pt.y() - o.y()) / c
        self._zoom = self._clamp_zoom(zoom)
        if self._zoom <= 1.0:
            self._pan = QPointF(0.0, 0.0)
            self._clamp_pan(self._fit()[0] * self._zoom)
            return None
        c2 = self._fit()[0] * self._zoom
        self._pan = QPointF(8 + px * c2 - pt.x(), 8 + py * c2 - pt.y())
        self._clamp_pan(c2)
        return c2

    def fit_overlay(self):
        # « Cadrer l'overlay » (et à l'ouverture du plan) : zoom sur tout l'overlay, sa fenêtre entière et ses blocs
        # affichés, même ceux qui en dépassent ; la vue reste cadrée quand le plan change de taille, jusqu'à ce qu'on
        # zoome ou fasse défiler soi-même
        bb = self.overlay_bbox()
        ow, oh = (bb[2] - bb[0], bb[3] - bb[1]) if bb is not None else (0.0, 0.0)
        if ow <= 0 or oh <= 0:
            self.fit_all()
            self._framed = True
            return
        fit = self._fit()[0]
        cell = min((self.width() - 16) / (ow + 1), (self._view_h() - 16) / (oh + 1))
        self._zoom = self._clamp_zoom(cell / max(0.1, fit))
        self._pan = QPointF(0.0, 0.0)
        self._framed = True                 # avant le centrage : sans zoom, la vue cadrée peut dépasser le plan
        self._pct_hold = None
        self._center_on_overlay(fit * self._zoom)
        self.update()
        self.zoom_changed.emit(self._zoom)

    def _area(self):
        cell, f, wh, _a = self._fit()
        return cell * self._zoom, f, wh

    def _origin(self) -> QPointF:
        return QPointF(8.0 - self._pan.x(), 8.0 - self._pan.y())

    def pan_range(self, cell=None) -> tuple:
        # Défilement possible (en pixels) au zoom actuel : 0 sans zoom, tout le plan étant visible
        fit, _f, _wh, (aw, ah) = self._fit()
        c = cell or fit * self._zoom
        return max(0.0, aw * c + 16 - self.width()), max(0.0, ah * c + 16 - self.height())

    def pan_bounds(self, cell=None) -> tuple:
        # Défilement permis (x0, x1, y0, y1) : dans le plan, ou juste assez au-delà de ses bords pour mettre
        # l'overlay au milieu de la vue (overlay collé au bord de l'écran ; vue cadrée sans zoom, en « Taille
        # libre », quand le plan n'est guère plus grand que l'overlay)
        mx, my = self.pan_range(cell)
        x0, x1, y0, y1 = 0.0, mx, 0.0, my
        if self._zoom < 1.0:
            fit, _f, _wh, (aw, ah) = self._fit()
            c0 = cell or fit * self._zoom
            sx, sy = aw * c0 + 16 - self.width(), ah * c0 + 16 - self.height()
            if sx < 0:
                x0 = x1 = sx / 2
            if sy < 0:
                y0 = y1 = sy / 2
            return x0, x1, y0, y1
        centred = self._zoom > 1.0 or self._framed
        c = self._overlay_center_pan(cell or self._fit()[0] * self._zoom) if centred else None
        if c is not None:
            x0, x1 = min(x0, c[0]), max(x1, c[0])
            y0, y1 = min(y0, c[1]), max(y1, c[1])
        return x0, x1, y0, y1

    def _clamp_pan(self, cell=None):
        x0, x1, y0, y1 = self.pan_bounds(cell)
        self._pan = QPointF(min(max(x0, self._pan.x()), x1), min(max(y0, self._pan.y()), y1))

    def set_pan(self, x=None, y=None):
        # Défilement demandé par un ascenseur (pixels)
        self._framed = False
        self._pct_hold = None
        self._pan = QPointF(self._pan.x() if x is None else float(x), self._pan.y() if y is None else float(y))
        self._clamp_pan()
        self.update()

    def _report_view(self):
        # Signale un changement de vue (défilement, zoom, taille) une seule fois
        sig = (round(self._pan.x()), round(self._pan.y()), *(round(v) for v in self.pan_bounds(self._cell)),
               self.width(), self.height())
        if sig != self._view_sig:
            self._view_sig = sig
            self.view_changed.emit()

    def fit_all(self):
        # « Voir tout le plan » : plus de zoom, tout le plan dans la vue
        self._framed = False
        self._pct_hold = None
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self.update()
        self.zoom_changed.emit(self._zoom)

    def ensure_visible(self, bid: str):
        # Zoomé : fait défiler le plan jusqu'au bloc (sans zoom, tout le plan est toujours visible)
        if self._zoom <= 1.0:
            return
        it = next((i for i in self._items if i["id"] == bid), None)
        if it is None:
            return
        r = self._rect(it["pos"])
        if self.rect().contains(r.toRect()):
            return
        c = r.center()
        self._pan = QPointF(self._pan.x() + c.x() - self.width() / 2, self._pan.y() + c.y() - self.height() / 2)
        self._clamp_pan(self._cell)
        self.update()

    def flash(self, bid: str):
        self._flash = {"id": bid, "t": time.monotonic()}
        self._flash_timer.start()
        self.update()

    def wheelEvent(self, e):
        z0, p0 = self._zoom, QPointF(self._pan)
        try:
            self._wheel(e)
        finally:
            # Le plan n'est plus recadré tout seul que si la molette a vraiment changé la vue
            if self._zoom != z0 or self._pan != p0:
                self._framed = False

    def _wheel(self, e):
        steps = e.angleDelta().y() / 120.0
        if e.modifiers() & Qt.ControlModifier:
            # Zoom autour de la souris : le point sous la souris reste en place
            c2 = self._zoom_around(self._zoom * (WHEEL_ZOOM_STEP ** steps), e.position())
            if c2:
                # L'overlay tient entier dans la vue (dans un sens) : il y est recentré
                self._center_on_overlay(c2, only_if_fits=True)
            self.update()
            self.zoom_changed.emit(self._zoom)
            e.accept()
            return
        if self._zoom > 1.0:
            d = e.angleDelta()
            if e.modifiers() & Qt.ShiftModifier:
                self._pan = QPointF(self._pan.x() - d.y() * 0.6, self._pan.y())
            else:
                self._pan = QPointF(self._pan.x() - d.x() * 0.6, self._pan.y() - d.y() * 0.6)
            self._clamp_pan(self._cell)
            self.update()
            e.accept()
            return
        super().wheelEvent(e)

    def _rect(self, pos):
        c = self._cell
        o = self._origin()
        return QRectF(o.x() + pos[0] * c, o.y() + pos[1] * c, pos[2] * c, pos[3] * c)

    def _draw_order(self) -> list:
        # Ordre de dessin : les blocs « derrière », puis ceux « devant » ; de chaque côté, l'ordre de la liste (le
        # plus bas passe devant)
        back = [x for x in self._items if x.get("layer") == "back"]
        return back + [x for x in self._items if x.get("layer") != "back"]

    def _handle_rect(self, r) -> QRectF:
        # Poignée de taille : un carré juste à l'extérieur du coin en bas à droite du bloc
        return QRectF(r.right() + 2, r.bottom() + 2, self.HANDLE, self.HANDLE)

    def _width_handle_rect(self, r) -> QRectF:
        # Poignée de largeur (capteurs étalés, texte qui revient à la ligne) : un trait au milieu du bord droit
        return QRectF(r.right() + 2, r.center().y() - self.HANDLE, self.HANDLE * 0.6, self.HANDLE * 2)

    def _height_handle_rect(self, r) -> QRectF:
        # Poignée de hauteur (cadre de l'overlay, bloc de capteurs) : un trait au milieu du bord du bas
        return QRectF(r.center().x() - self.HANDLE, r.bottom() + 2, self.HANDLE * 2, self.HANDLE * 0.6)

    @staticmethod
    def _brackets(p, r, color, width: float):
        # 4 équerres posées à l'extérieur du bloc : son contenu reste entièrement visible
        g = 3 + width / 2
        q = r.adjusted(-g, -g, g, g)
        arm = max(6.0, min(16.0, q.width() / 3, q.height() / 3))
        p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.SquareCap))
        p.setBrush(Qt.NoBrush)
        for cx, cy, sx, sy in ((q.left(), q.top(), 1, 1), (q.right(), q.top(), -1, 1),
                               (q.left(), q.bottom(), 1, -1), (q.right(), q.bottom(), -1, -1)):
            p.drawLine(QPointF(cx, cy), QPointF(cx + sx * arm, cy))
            p.drawLine(QPointF(cx, cy), QPointF(cx, cy + sy * arm))

    def _frame_rect(self):
        # Le cadre de l'overlay (sa fenêtre, d'après son fond), avec ses poignées : le coin zoome tout, les bords
        # droit et bas donnent de la place ; les mêmes que sur l'overlay du bureau. Seulement quand aucun bloc ni
        # l'image ne sont choisis (leurs poignées peuvent être au même coin)
        bgd = self._background
        if (not self.frame_editable or bgd is None or not self._real_unit or self._selection
                or self._bg_chosen):
            return None
        return self._rect(bgd["rect"])

    def _group_items(self) -> list:
        # Blocs choisis qui grandissent ensemble par la poignée du groupe (affichés, pas verrouillés)
        if len(self._selection) < 2:
            return []
        return [i for i in self._items if i["id"] in self._selection and i["shown"] and not i.get("locked")]

    def _group_rect(self):
        # Rectangle qui entoure les blocs choisis (None : moins de deux blocs)
        items = self._group_items()
        if len(items) < 2:
            return None
        r = self._rect(items[0]["pos"])
        for i in items[1:]:
            r = r.united(self._rect(i["pos"]))
        return r

    def _hit(self, pt, hidden: bool = False):
        # Bloc sous la souris, celui du dessus (et sur sa poignée de taille ?). hidden : aussi les blocs masqués.
        # La poignée est hors du bloc : elle se teste d'abord (bloc seul choisi, pas verrouillé ; plusieurs blocs
        # choisis : la poignée de leur groupe)
        ic = self._bg_image_cells() if self._bg_chosen else None
        if ic is not None and self._handle_rect(self._rect(ic)).adjusted(-3, -3, 3, 3).contains(pt):
            return None, "bgzoom"
        fr = self._frame_rect()
        if fr is not None:
            for kind, hr in (("fzoom", self._handle_rect(fr)), ("fright", self._width_handle_rect(fr)),
                             ("fbottom", self._height_handle_rect(fr))):
                if hr.adjusted(-3, -3, 3, 3).contains(pt):
                    return None, kind
        g = self._group_rect()
        if g is not None and self._handle_rect(g.adjusted(-6, -6, 6, 6)).adjusted(-3, -3, 3, 3).contains(pt):
            return self._group_items()[0], "group"
        if len(self._selection) == 1:
            x = next((i for i in self._items if i["id"] in self._selection and i["shown"]), None)
            if (x is not None and not x.get("locked")
                    and self._handle_rect(self._rect(x["pos"])).adjusted(-3, -3, 3, 3).contains(pt)):
                return x, True
            if (x is not None and not x.get("locked") and x.get("width_handle")
                    and self._width_handle_rect(self._rect(x["pos"])).adjusted(-3, -3, 3, 3).contains(pt)):
                return x, "width"
            if (x is not None and not x.get("locked") and x.get("height_handle")
                    and self._height_handle_rect(self._rect(x["pos"])).adjusted(-3, -3, 3, 3).contains(pt)):
                return x, "height"
        for x in reversed(self._draw_order()):
            if not x["shown"]:
                continue
            r = self._rect(x["pos"])
            if r.contains(pt):
                return x, False
        if hidden:
            for x in reversed(self._items):
                if not x["shown"] and self._rect(x["pos"]).contains(pt):
                    return x, False
        return None, False

    # -- dessin
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#0D1017"))
        cell, (fw, fh), (W, H) = self._area()
        self._cell = cell
        QTimer.singleShot(0, self._report_view_safe)
        o = self._origin()
        if self._grid_on:
            u = self.real_unit()
            # Pas déjà doublé par _grid_step_px quand le plan est réduit ; sans taille de case connue : une demi-case,
            # doublée de même
            step = cell * self._grid_step_px() / u if u else cell / 2
            while not u and step < PLAN_GRID_MIN_STEP:
                step *= 2
            # Deux traits (une ligne sur deux plus claire), dessinés d'un coup et sans lissage : un pas fin donne des
            # centaines de lignes, et les tracer une à une avec lissage coûte plus du double
            i0, j0 = math.floor(-o.x() / step), math.floor(-o.y() / step)
            lines = ([], [])
            for i in range(i0, i0 + int(self.width() / step) + 3):
                x = o.x() + i * step
                lines[i % 2].append(QLineF(x, 0, x, self.height()))
            for j in range(j0, j0 + int(self.height() / step) + 3):
                y = o.y() + j * step
                lines[j % 2].append(QLineF(0, y, self.width(), y))
            p.setRenderHint(QPainter.Antialiasing, False)
            for k, col in ((0, "#1E2533"), (1, "#151B26")):
                p.setPen(QPen(QColor(col), 1))
                p.drawLines(lines[k])
            p.setRenderHint(QPainter.Antialiasing, True)
        f = p.font()
        f.setPixelSize(11)
        p.setFont(f)
        if fw:
            # La taille de la fenêtre de l'overlay, en tirets (un bloc qui en dépasse est marqué en rouge)
            s = self._screen
            col = QColor(INFO_TEXT_COLOR)
            p.setPen(QPen(col, 1.5, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            fx, fy, fcw, fch = self.frame_cells()
            frame = QRectF(o.x() + fx * cell, o.y() + fy * cell, fcw * cell, fch * cell)
            p.drawRect(frame)
            p.setPen(col)
            label = tr("plan_screen_target", w=s["w"], h=s["h"])
            # En bas à droite du cadre (les blocs commencent en haut à gauche) ; jamais hors de la vue à gauche
            tw = p.fontMetrics().horizontalAdvance(label)
            p.drawText(QPointF(max(frame.left() + 6, frame.right() - tw - 6), frame.bottom() - 6), label)
        # Zone occupée par l'overlay : le cadre des blocs affichés, avec le fond de l'overlay (couleur, image)
        # tel qu'il est, sinon une teinte plus claire ; trait fin
        bb = self.overlay_bbox(window=False)
        fixed = self.is_fixed() and fw is not None
        if fixed:
            fx, fy, fcw, fch = self.frame_cells()
            bb = (fx, fy, fx + fcw, fy + fch)        # taille fixe : l'overlay est le cadre, pas les blocs
        if bb is not None:
            x0, y0, x1, y1 = bb
            zone = QRectF(o.x() + x0 * cell, o.y() + y0 * cell, (x1 - x0) * cell, (y1 - y0) * cell)
            bgd = self._background
            if bgd is not None:
                # Le fond est situé depuis le coin de l'overlay : le coin des blocs affichés, ou en taille fixe le
                # coin du plan
                bx, by, bw, bh = bgd["rect"]
                ox0, oy0 = 0.0, 0.0      # le coin de l'overlay est l'origine du plan
                self._draw_cells_pixmap(p, bgd["pix"], [ox0 + bx, oy0 + by, bw, bh], o, cell)
            else:
                p.fillRect(zone, QColor(OVERLAY_ZONE_FILL))
            if self._grid_on:
                p.setPen(QPen(QColor(OVERLAY_ZONE_BORDER), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRect(zone.adjusted(-0.5, -0.5, 0.5, 0.5))
                p.setPen(QColor(OVERLAY_ZONE_BORDER))
                p.drawText(QRectF(zone.left(), zone.bottom() + 2, zone.width(), 14), Qt.AlignRight | Qt.AlignTop,
                           tr("plan_overlay_zone"))
        single = len(self._selection) == 1
        for x in self._items:
            if not x["shown"]:
                # Bloc masqué : en pointillés, sans image ; sa place se referme sur l'overlay
                r = self._rect(x["pos"])
                chosen = x["id"] in self._selection
                p.setPen(QPen(QColor(ACTIVE_TEXT_COLOR if chosen else "#4A5568"), 1.5 if chosen else 1, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(r.adjusted(1, 1, -1, -1))
                p.setPen(QColor(ACTIVE_TEXT_COLOR if chosen else "#5E6A80"))
                p.drawText(r.adjusted(5, 3, -4, -2), Qt.AlignLeft | Qt.AlignTop, x["name"])
                # Pourquoi il n'est pas sur l'overlay : masqué, sans capteur (on invite à en choisir un), vide
                note = x.get("note", "")
                tag = tr("plan_tag_" + note) if note in ("hidden", "nosensor", "empty", "slots") else ""
                if tag:
                    p.setPen(QColor(PLAN_SLOT_COLOR if note in ("nosensor", "slots")
                                    else ("#8D99AE" if chosen else "#5E6A80")))
                    p.drawText(r.adjusted(5, 17, -4, -2), Qt.AlignLeft | Qt.AlignTop, tag)
        for x in self._draw_order():
            if not x["shown"]:
                continue
            r = self._rect(x["pos"])
            img = self._images.get(x["id"])
            if img is not None and not img.isNull():
                p.drawPixmap(r.toRect(), img)
            else:
                p.fillRect(r, QColor("#1B202C"))
                p.setPen(QColor("#B8C2D6"))
                p.drawText(r.adjusted(4, 2, -4, -2), Qt.AlignLeft | Qt.AlignTop, x["name"])
            # Rien n'est posé sur le bloc (le plan est un vrai aperçu) : choisi ou survolé, 4 équerres hors du
            # bloc ; le bloc principal d'« Aligner » (plusieurs blocs choisis) a des équerres plus épaisses. Les
            # alertes (trop petit, emplacements, verrou) sont dans la liste des blocs
            chosen = x["id"] in self._selection
            if chosen:
                self._brackets(p, r, ACTIVE_TEXT_COLOR, 3.5 if (not single and x["id"] == self._sel) else 2)
            elif x["id"] == self._hover:
                self._brackets(p, r, PLAN_BLOCK_COLOR, 1.5)
            if chosen and single and not x.get("locked"):
                p.fillRect(self._handle_rect(r), QColor(ACTIVE_TEXT_COLOR))
                if x.get("width_handle"):
                    p.fillRect(self._width_handle_rect(r), QColor(ACTIVE_TEXT_COLOR))
                if x.get("height_handle"):
                    p.fillRect(self._height_handle_rect(r), QColor(ACTIVE_TEXT_COLOR))
        ic = self._bg_image_cells() if self._bg_chosen else None
        if ic is not None:
            # Image de fond choisie : 4 équerres et sa poignée de zoom ; pendant un glisser, sa nouvelle place
            r = self._rect(ic)
            d = self._drag
            if d is not None and d.get("kind") in ("bgmove", "bgzoom"):
                r = self._bg_drag_rect(d, r)
                p.setPen(QPen(QColor(ACTIVE_TEXT_COLOR), 1, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(r)
            self._brackets(p, r, ACTIVE_TEXT_COLOR, 2)
            p.fillRect(self._handle_rect(r), QColor(ACTIVE_TEXT_COLOR))
        fr = self._frame_rect()
        if fr is not None:
            # Cadre de l'overlay : son bord en tirets, le coin (zoom de tout) et les bords droit et bas (place)
            p.setPen(QPen(QColor("#8D99AE"), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(fr)
            for hr in (self._handle_rect(fr), self._width_handle_rect(fr), self._height_handle_rect(fr)):
                p.fillRect(hr, QColor("#8D99AE"))
        g = self._group_rect()
        if g is not None:
            # Plusieurs blocs choisis : un cadre fin autour d'eux et une seule poignée, qui les agrandit ensemble
            p.setPen(QPen(QColor(ACTIVE_TEXT_COLOR), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(g.adjusted(-6, -6, 6, 6))
            p.fillRect(self._handle_rect(g.adjusted(-6, -6, 6, 6)), QColor(ACTIVE_TEXT_COLOR))
        fl = self._flash
        if fl is not None:
            # Bloc ajouté : un voile sarcelle qui s'efface en un peu plus d'une seconde
            age = time.monotonic() - fl["t"]
            if age >= 1.4:
                self._flash = None
                self._flash_timer.stop()
            else:
                it = next((i for i in self._items if i["id"] == fl["id"]), None)
                if it is not None:
                    r = self._rect(it["pos"])
                    a = int(170 * (1.0 - age / 1.4))
                    p.fillRect(r, QColor(95, 207, 184, a // 2))
                    p.setPen(QPen(QColor(95, 207, 184, max(60, a)), 3))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 3, 3)
        d = self._drag
        if d is not None and d["kind"] == "band":
            # Rectangle de sélection
            band = QRectF(d["start"], d["last"]).normalized()
            p.fillRect(band, QColor(253, 230, 138, 30))
            p.setPen(QPen(QColor(ACTIVE_TEXT_COLOR), 1, Qt.DashLine))
            p.drawRect(band)
        p.end()

    def _report_view_safe(self):
        try:
            self._report_view()
        except RuntimeError:
            pass                            # plan déjà détruit

    # -- souris
    def mousePressEvent(self, e):
        if e.button() == Qt.MiddleButton and self._zoom > 1.0 and self._drag is None:
            # Bouton du milieu : faire glisser la vue du plan zoomé (pas pendant un autre glisser)
            self._framed = False
            self._drag = {"kind": "pan", "start": e.position(), "pan": QPointF(self._pan)}
            self.setCursor(Qt.ClosedHandCursor)
            return
        if e.button() != Qt.LeftButton:
            return
        pt = e.position()
        x, handle = self._hit(pt, hidden=True)
        ctrl = bool(e.modifiers() & Qt.ControlModifier)
        self.setFocus()
        if handle in ("fzoom", "fright", "fbottom"):
            # Cadre de l'overlay : dessiné tout de suite (blocs et fond étirés), posé au relâcher
            self._drag = {"kind": handle, "start": pt, "last": pt, "bg": self._background,
                          "orig": {i["id"]: list(i["pos"]) for i in self._items}}
            return
        if handle == "bgzoom":
            self._drag = {"kind": "bgzoom", "start": pt, "last": pt}
            return
        ic = self._bg_image_cells()
        if x is None and not ctrl and not self._bg_locked and ic is not None and self._rect(ic).contains(pt):
            # Image de fond sous la souris (pas de bloc) : elle se choisit et se glisse, comme un bloc
            self._bg_chosen = True
            if self._selection:
                self._selection, self._sel = set(), ""
                self._emit_selection()
            self._drag = {"kind": "bgmove", "start": pt, "last": pt}
            self.update()
            return
        if x is not None:
            self._bg_chosen = False
        if x is not None and not x["shown"] and not ctrl:
            # Bloc masqué ou sans capteur : il se choisit (pour le régler) mais ne se déplace pas
            self._selection, self._sel = {x["id"]}, x["id"]
            self._emit_selection()
            self.update()
            return
        if x is None:
            # Zone vide : rectangle de sélection (Ctrl : ajouté à la sélection actuelle)
            self._drag = {"kind": "band", "start": pt, "last": pt, "base": set(self._selection) if ctrl else set()}
            return
        if ctrl:
            # Ctrl + clic : ajouter ou retirer ce bloc de la sélection
            if x["id"] in self._selection:
                self._selection.discard(x["id"])
                if self._sel == x["id"]:
                    self._sel = next(iter(self._selection), "")
            else:
                self._selection.add(x["id"])
                self._sel = x["id"]
            self._emit_selection()
            self.update()
            return
        if x.get("locked"):
            # Bloc verrouillé : il se choisit, mais ne bouge pas ; glisser depuis lui trace un rectangle de sélection
            if x["id"] not in self._selection:
                self._selection = {x["id"]}
            self._sel = x["id"]
            self._drag = {"kind": "band", "start": pt, "last": pt, "base": set(), "keep": True}
            self._emit_selection()
            self.update()
            return
        if handle == "group":
            items = self._group_items()
            g, o, c = self._group_rect(), self._origin(), self._cell
            self._drag = {"kind": "group", "ids": [i["id"] for i in items], "start": pt,
                          "orig": {i["id"]: list(i["pos"]) for i in items},
                          "box": [(g.left() - o.x()) / c, (g.top() - o.y()) / c, g.width() / c, g.height() / c],
                          "f": 1.0}
            self.update()
            return
        if x["id"] in self._selection and len(self._selection) > 1 and not handle:
            ids = [i["id"] for i in self._items if i["id"] in self._selection and i["shown"] and not i.get("locked")]
            self._sel = x["id"]
        else:
            ids = [x["id"]]
            self._selection, self._sel = {x["id"]}, x["id"]
        kind = (handle if handle in ("width", "height") else "resize") if (handle and len(ids) == 1) else "move"
        self._drag = {"kind": kind, "ids": ids, "start": pt,
                      "orig": {i["id"]: list(i["pos"]) for i in self._items if i["id"] in ids}}
        self._emit_selection()
        self.update()

    def mouseMoveEvent(self, e):
        d = self._drag
        if d is None:
            x, handle = self._hit(e.position())
            self._set_hover(x["id"] if x is not None else "")
            if x is not None and x.get("locked"):
                self.setCursor(Qt.ArrowCursor)
                return
            if handle in ("width", "height"):
                self.setCursor(Qt.SizeHorCursor if handle == "width" else Qt.SizeVerCursor)
                return
            if handle in ("fzoom", "bgzoom"):
                self.setCursor(Qt.SizeFDiagCursor)
                return
            if handle in ("fright", "fbottom"):
                self.setCursor(Qt.SizeHorCursor if handle == "fright" else Qt.SizeVerCursor)
                return
            self.setCursor(Qt.SizeFDiagCursor if (handle == "group" or (handle and len(self._selection) <= 1))
                           else (Qt.OpenHandCursor if x else Qt.ArrowCursor))
            return
        if d["kind"] == "pan":
            delta = e.position() - d["start"]
            self.set_pan(d["pan"].x() - delta.x(), d["pan"].y() - delta.y())
            return
        d["last"] = e.position()
        if d["kind"] in ("bgmove", "bgzoom"):
            self.setCursor(Qt.ClosedHandCursor if d["kind"] == "bgmove" else Qt.SizeFDiagCursor)
            self.update()
            return
        if d["kind"] in ("fzoom", "fright", "fbottom"):
            self._frame_preview(d)
            return
        if d["kind"] == "band":
            band = QRectF(d["start"], d["last"]).normalized()
            before = (self._sel, set(self._selection))
            # Seulement les blocs affichés (comme Ctrl + A) : Suppr ne prend pas un bloc masqué sans qu'on le voie
            self._selection = set(d["base"]) | {x["id"] for x in self._items
                                                if x["shown"] and self._rect(x["pos"]).intersects(band)}
            if self._sel not in self._selection:
                self._sel = next((x["id"] for x in self._items if x["id"] in self._selection), "")
            if (self._sel, self._selection) != before:
                # La liste et le panneau suivent pendant le tracé, seulement quand la sélection change : le panneau
                # refait ses boutons à chaque envoi
                self._emit_selection()
            self.update()
            return
        d["fine"] = bool(e.modifiers() & Qt.AltModifier)     # Alt : au pixel
        self._drag_to()

    def _drag_to(self):
        # Place des blocs glissés : posés là où on les lâche, même sur d'autres blocs ; leur coin (le coin du groupe)
        # se pose sur la grille montrée, sinon au pixel (Alt : au pixel)
        d = self._drag
        pt = d.get("last", d["start"])
        dx = (pt.x() - d["start"].x()) / self._cell
        dy = (pt.y() - d["start"].y()) / self._cell
        items = {i["id"]: i for i in self._items}
        if (pt - d["start"]).manhattanLength() <= PLAN_DRAG_MIN_PX:
            # Un clic qui tremble ne bouge rien (ni aimant à la grille, ni étape d'historique)
            for k, o in d["orig"].items():
                items[k]["pos"] = list(o)
            self.update()
            return
        snap = self._snapper(bool(d.get("fine")))
        if d["kind"] == "group":
            # Poignée du groupe : tous les blocs grandissent ensemble, sans se déformer, depuis le coin du groupe
            gx, gy, gw, gh = d["box"]
            fx, fy = (gw + dx) / max(0.1, gw), (gh + dy) / max(0.1, gh)
            f = max(0.1, fx if abs(fx - 1) >= abs(fy - 1) else fy)
            d["f"] = f
            for k, o in d["orig"].items():
                items[k]["pos"] = clean_pos([gx + (o[0] - gx) * f, gy + (o[1] - gy) * f, o[2] * f, o[3] * f])
            self.setCursor(Qt.SizeFDiagCursor)
            self.update()
            return
        if d["kind"] == "width":
            # Bord droit : la largeur seule, la hauteur suit le contenu
            bid = d["ids"][0]
            o = d["orig"][bid]
            items[bid]["pos"] = clean_pos([o[0], o[1], snap(o[0] + o[2] + dx) - o[0], o[3]])
            self.setCursor(Qt.SizeHorCursor)
            self.update()
            return
        if d["kind"] == "height":
            # Bord du bas (bloc de capteurs) : la hauteur seule, ses lignes se placent dedans
            bid = d["ids"][0]
            o = d["orig"][bid]
            items[bid]["pos"] = clean_pos([o[0], o[1], o[2], snap(o[1] + o[3] + dy) - o[1]])
            self.setCursor(Qt.SizeVerCursor)
            self.update()
            return
        if d["kind"] == "resize":
            bid = d["ids"][0]
            o = d["orig"][bid]
            if items[bid].get("zoom") and o[2] > 0 and o[3] > 0:
                # Bloc à zoom : la poignée l'agrandit ou le réduit sans le déformer (son zoom suit)
                fx, fy = (o[2] + dx) / o[2], (o[3] + dy) / o[3]
                f = max(0.05, fx if abs(fx - 1) >= abs(fy - 1) else fy)
                items[bid]["pos"] = clean_pos([o[0], o[1], o[2] * f, o[3] * f])
            else:
                items[bid]["pos"] = clean_pos([o[0], o[1], snap(o[0] + o[2] + dx) - o[0],
                                               snap(o[1] + o[3] + dy) - o[1]])
        else:
            ox = min(o[0] for o in d["orig"].values())
            oy = min(o[1] for o in d["orig"].values())
            ddx = max(-ox, snap(ox + dx) - ox)      # le groupe ne sort pas du plan
            ddy = max(-oy, snap(oy + dy) - oy)
            for k, o in d["orig"].items():
                items[k]["pos"] = clean_pos([o[0] + ddx, o[1] + ddy, o[2], o[3]])
        self.setCursor(Qt.SizeFDiagCursor if d["kind"] == "resize" else Qt.ClosedHandCursor)
        self.update()

    def _frame_preview(self, d):
        # Pendant un geste sur le cadre : coin = blocs, fond et cadre étirés ensemble depuis le coin de l'overlay ;
        # bord = le cadre seul. d["out"] : facteur (coin) ou taille en cases (bord), posé au relâcher
        bg = d["bg"]
        if bg is None:
            return
        bx, by, bw, bh = bg["rect"]
        dx = (d["last"].x() - d["start"].x()) / self._cell
        dy = (d["last"].y() - d["start"].y()) / self._cell
        if d["kind"] == "fzoom":
            fx, fy = (bw + dx) / max(0.1, bw), (bh + dy) / max(0.1, bh)
            lo, hi = self.frame_zoom_range
            f = min(hi, max(lo, 0.1, fx if abs(fx - 1) >= abs(fy - 1) else fy))
            d["out"] = f
            # Même point fixe que le zoom appliqué au relâcher (zoom_layout) : rien ne saute
            mx, my = self.frame_zoom_origin
            for i in self._items:
                o = d["orig"].get(i["id"])
                if o:
                    i["pos"] = [mx + (o[0] - mx) * f, my + (o[1] - my) * f, o[2] * f, o[3] * f]
            img = bg.get("img")
            self._background = dict(bg, rect=[mx + (bx - mx) * f, my + (by - my) * f, bw * f, bh * f],
                                    img=[mx + (img[0] - mx) * f, my + (img[1] - my) * f, img[2] * f, img[3] * f]
                                    if img else img)
            self.setCursor(Qt.SizeFDiagCursor)
        else:
            nw = max(2.0, bw + dx) if d["kind"] == "fright" else bw
            nh = max(2.0, bh + dy) if d["kind"] == "fbottom" else bh
            d["out"] = [nw, nh]
            self._background = dict(bg, rect=[bx, by, nw, nh])
        self.update()

    @staticmethod
    def _bg_zoom_factor(d, r: QRectF) -> float:
        dx, dy = d["last"].x() - d["start"].x(), d["last"].y() - d["start"].y()
        fx, fy = (r.width() + dx) / max(1.0, r.width()), (r.height() + dy) / max(1.0, r.height())
        return max(0.05, fx if abs(fx - 1) >= abs(fy - 1) else fy)

    def _bg_drag_rect(self, d, r: QRectF) -> QRectF:
        # Place de l'image pendant son glisser : déplacée, ou agrandie depuis son coin en haut à gauche
        if d["kind"] == "bgmove":
            return r.translated(d["last"] - d["start"])
        f = self._bg_zoom_factor(d, r)
        return QRectF(r.left(), r.top(), r.width() * f, r.height() * f)

    def _bg_drag_result(self, d):
        ic = self._bg_image_cells()
        if ic is None:
            return None
        if d["kind"] == "bgmove":
            dx, dy = d["last"].x() - d["start"].x(), d["last"].y() - d["start"].y()
            if abs(dx) + abs(dy) < 3:
                return None
            k = self._real_unit / self._cell            # pixels du plan → pixels de l'overlay
            return {"dx": dx * k, "dy": dy * k}
        return {"f": self._bg_zoom_factor(d, self._rect(ic))}

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MiddleButton and self._drag is not None and self._drag["kind"] == "pan":
            self._drag = None
            self.setCursor(Qt.ArrowCursor)
            return
        if e.button() != Qt.LeftButton or (self._drag is not None and self._drag["kind"] == "pan"):
            return
        d, self._drag = self._drag, None
        if d is None:
            return
        if d["kind"] in ("bgmove", "bgzoom"):
            self.setCursor(Qt.ArrowCursor)
            out = self._bg_drag_result(d)
            if out and self._real_unit:
                self.bg_image_changed.emit(out)
            self.update()
            return
        if d["kind"] in ("fzoom", "fright", "fbottom"):
            self.setCursor(Qt.ArrowCursor)
            out = d.get("out")
            for i in self._items:                    # l'overlay redonnera les vraies places
                if i["id"] in d["orig"]:
                    i["pos"] = list(d["orig"][i["id"]])
            self._background = d["bg"]
            self.update()
            if out is not None and self._real_unit:
                if d["kind"] == "fzoom":
                    self.frame_zoomed.emit(out)
                else:
                    self.frame_sized.emit([int(round(out[0] * self._real_unit)), int(round(out[1] * self._real_unit))])
            return
        if d["kind"] == "band":
            moved = (d["last"] - d["start"]).manhattanLength() > PLAN_DRAG_MIN_PX
            self._bg_chosen = False
            if not moved and not d["base"] and not d.get("keep"):
                self._selection, self._sel = set(), ""     # clic dans le vide : plus rien de choisi
            self._emit_selection()
            self.update()
            return
        items = {i["id"]: i for i in self._items}
        if all(items[k]["pos"] == o for k, o in d["orig"].items()):
            self.update()
            return
        self.group_factor = d.get("f") if d["kind"] == "group" else None
        self.width_only = d["kind"] in ("width", "height")       # un bord : la taille seule, pas le zoom
        self._commit_group(d["ids"])
        self.group_factor = None
        self.width_only = False
        self._report_locked()

    def _report_locked(self):
        # Blocs verrouillés de la sélection, restés en place pendant que les autres bougeaient
        n = sum(1 for i in self._items if i["id"] in self._selection and i.get("locked") and i["shown"])
        if n:
            self.locked_skipped.emit(n)

    def mouseDoubleClickEvent(self, e):
        # Double-clic = « Ajuster », sauf un bloc qui suit déjà son contenu (« A ») : rien à ajuster
        x, _h = self._hit(e.position())
        if x is not None and not x.get("fits_content"):
            self.fit_requested.emit(x["id"])

    def contextMenuEvent(self, e):
        # Clic droit : menu du bloc (ou des blocs choisis, si le bloc en fait partie) ; ailleurs, menu du plan
        if self._drag is not None:
            return
        x, _h = self._hit(QPointF(e.pos()), hidden=True)
        if x is None:
            self.context_requested.emit("", e.globalPos())
            return
        if x["id"] not in self._selection:
            self._selection, self._sel = {x["id"]}, x["id"]
            self._emit_selection()
            self.update()
        self.context_requested.emit(x["id"], e.globalPos())

    # -- clavier
    def event(self, e):
        # Tab / Maj + Tab : bloc suivant / précédent (de haut en bas, puis de gauche à droite) ; après le dernier
        # (avant le premier) ou sans bloc, Tab passe au champ suivant de la fenêtre
        if e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Tab, Qt.Key_Backtab) and self._drag is None \
                and not (e.modifiers() & Qt.ControlModifier):
            order = [x["id"] for x in sorted(self._items, key=lambda x: (x["pos"][1], x["pos"][0]))]
            back = e.key() == Qt.Key_Backtab or bool(e.modifiers() & Qt.ShiftModifier)
            if self._sel in order:
                k = order.index(self._sel) + (-1 if back else 1)
            else:
                k = len(order) - 1 if back else 0
            if not 0 <= k < len(order):
                return super().event(e)
            self._sel = order[k]
            self._selection = {self._sel}
            self._emit_selection()
            self.ensure_visible(self._sel)
            self.update()
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        d = self._drag
        if e.key() == Qt.Key_Delete and d is None:
            self.delete_requested.emit()
            return
        if e.key() == Qt.Key_D and e.modifiers() & Qt.ControlModifier and d is None:
            self.duplicate_requested.emit()
            return
        ctrl_only = e.modifiers() & Qt.ControlModifier and not e.modifiers() & (Qt.AltModifier | Qt.ShiftModifier)
        if e.key() == Qt.Key_L and ctrl_only and d is None:
            self.lock_requested.emit()
            return
        ctrl_shift = (e.modifiers() & Qt.ControlModifier and e.modifiers() & Qt.ShiftModifier
                      and not e.modifiers() & Qt.AltModifier)
        if e.key() == Qt.Key_C and ctrl_shift and d is None:
            self.style_copy_requested.emit()
            return
        if e.key() == Qt.Key_V and ctrl_shift and d is None:
            self.style_paste_requested.emit()
            return
        if e.key() == Qt.Key_Escape and d is not None:
            # Échap pendant un glisser : les blocs reviennent, rien ne change
            for i in self._items:
                if i["id"] in d.get("orig", {}):
                    i["pos"] = list(d["orig"][i["id"]])
            if d.get("bg") is not None:
                self._background = d["bg"]          # cadre tiré : il reprend sa taille
            self._drag = None
            self.setCursor(Qt.ArrowCursor)
            if d["kind"] == "band":
                # La sélection d'avant le rectangle revient, et l'espace des blocs le sait (sinon Suppr viserait
                # les blocs du rectangle)
                self._selection = set(d["base"])
                if self._sel not in self._selection:
                    self._sel = next((x["id"] for x in self._items if x["id"] in self._selection), "")
                self._emit_selection()
            self.update()
            return
        if e.key() == Qt.Key_A and e.modifiers() & Qt.ControlModifier:
            self._selection = {x["id"] for x in self._items if x["shown"]}
            if self._sel not in self._selection:
                self._sel = next((x["id"] for x in self._items if x["id"] in self._selection), "")
            self._emit_selection()
            self.update()
            return
        moves = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
        chosen = [i for i in self._items if i["id"] in self._selection and i["shown"] and not i.get("locked")]
        if e.key() in moves and d is None and not chosen:
            if any(i["id"] in self._selection and i.get("locked") for i in self._items):
                self.locked_skipped.emit(0)     # rien ne bouge : le message dit pourquoi
            return
        if not chosen or e.key() not in moves or d is not None:
            return super().keyPressEvent(e)
        # Flèches : jusqu'à la ligne suivante de la grille montrée, sinon d'un pixel ; Alt : d'un pixel
        fine = bool(e.modifiers() & Qt.AltModifier)
        u = self.real_unit()
        kx, ky = moves[e.key()]
        to_grid = self._grid_on and not fine and u

        def step(v: float, k: int) -> float:
            # Écart pour aller de v à sa place suivante dans le sens k (0 : ne bouge pas)
            if not k:
                return 0.0
            if to_grid:
                return next_grid(v, u, self._grid_step_px(), k) - v
            # Jusqu'au pixel suivant (une grille d'un pixel) : les arrondis des places ne s'additionnent pas
            return next_grid(v, u, 1, k) - v if u else k * PLAN_FINE_STEP
        if e.modifiers() & Qt.ShiftModifier:
            if len(chosen) != 1:
                return                      # la taille ne se change qu'un bloc à la fois
            p0 = chosen[0]["pos"]
            z = chosen[0].get("zoom_val") or 0
            if chosen[0].get("zoom") and z and p0[2] > 0:
                # Bloc à zoom : → / ↓ agrandissent, ← / ↑ réduisent, de 5 % (Alt : 1 %) de zoom, sans déformer
                dz = (1 if fine else 5) * (1 if (kx + ky) > 0 else -1)
                z2 = max(BLOCK_ZOOM_RANGE[0], min(BLOCK_ZOOM_RANGE[1], z + dz))
                if z2 == z:
                    return
                f = z2 / z
                chosen[0]["pos"] = [p0[0], p0[1], p0[2] * f, p0[3] * f]
            else:
                # Le bord droit ou bas va à sa place suivante
                dx, dy = step(p0[0] + p0[2], kx), step(p0[1] + p0[3], ky)
                chosen[0]["pos"] = clean_pos([p0[0], p0[1], p0[2] + dx, p0[3] + dy])
        else:
            # Le coin du groupe va à sa place suivante, tous les blocs du même écart
            ox, oy = min(i["pos"][0] for i in chosen), min(i["pos"][1] for i in chosen)
            dx, dy = step(ox, kx), step(oy, ky)
            if ox + dx < -1e-6 or oy + dy < -1e-6:
                return                      # le groupe ne sort pas du plan
            for i in chosen:
                p0 = i["pos"]
                i["pos"] = clean_pos([p0[0] + dx, p0[1] + dy, p0[2], p0[3]])
        self.key_repeat = e.isAutoRepeat()
        self._commit_group([i["id"] for i in chosen])
        self.key_repeat = False
        if not e.modifiers() & Qt.ShiftModifier:
            self._report_locked()

    # -- validation
    def _commit_group(self, ids):
        # Pose les blocs là où ils sont (même sur d'autres blocs)
        ids = set(ids)
        chosen = [i for i in self._items if i["id"] in ids]
        self.update()
        self.moved_many.emit({i["id"]: list(i["pos"]) for i in chosen})
