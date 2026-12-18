# Fenêtre « Choisir un modèle » d'une jauge, d'un graphique, d'une jauge linéaire, d'une horloge ou d'un cadre :
# chaque modèle en vignette,
# dessinée avec les réglages du bloc. Les vignettes sont des images figées ; seule celle que survole la souris
# bouge (un modèle animé), pour que la fenêtre ne coûte rien. Un clic choisit le modèle et ferme la fenêtre.
import math
import time
from collections import deque
from datetime import datetime

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import QApplication, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from cekoverlay.blocks import (
    CLOCK_MODEL_COLORS,
    FRAME_MODEL_COLORS,
    GAUGE_DUO_STYLES,
    PANEL_DUO_STYLES,
    clean_block_style,
    clean_clock_settings,
    models_in_order,
)
from cekoverlay.fonts import styled_font
from cekoverlay.texts import format_overlay_time, tr
from cekoverlay.ui.anim import ANIMATED_MODELS, anim_clock
from cekoverlay.ui.clock_face import ClockFace
from cekoverlay.ui.panels import GRAPH_HISTORY, BlockFrame, GaugePanel, GraphPanel, LinearPanel
from cekoverlay.ui.theme import ACTIVE_TEXT_COLOR, INFO_TEXT_COLOR, INFO_TEXT_PT
from cekoverlay.ui.widgets import show_window_beside

MODELS_COLUMNS = 5
MODELS_TILE = {"gauge": QSize(132, 132), "graph": QSize(170, 96), "linear": QSize(170, 70),
               "clock": QSize(186, 96), "frame": QSize(170, 104)}
MODELS_CLOCK_TIME = datetime(2026, 1, 1, 10, 9, 36)     # heure figée des vignettes d'horloge
MODELS_NAME_H = 22                      # hauteur du nom sous la vignette
MODELS_SAMPLE = 63.0                    # valeur montrée par les vignettes
MODELS_SAMPLE2 = 41.0                   # valeur du second capteur (modèles à deux capteurs)
# Capteurs fictifs des vignettes : préfixés par une source connue (le nettoyage des réglages garde la clé), mais
# aucune source ne les lit
MODELS_SAMPLE_KEY = "win:exemple1"
MODELS_SAMPLE_KEY2 = "win:exemple2"
MODELS_SAMPLE_SPAN = 60                 # durée de la courbe d'exemple d'un graphique sans historique, en s
MODELS_BADGE = "#F59E0B"                # repère « 2 » d'un modèle à deux capteurs
TILE_LINE = "#2A3142"
TILE_LINE_HOVER = "#5E6A80"
TILE_BG = "#10131A"
TILE_BG_HOVER = "#161A23"
TILE_TEXT = "#E6EDF7"


def _sample_clock(item: dict, code: str) -> QWidget:
    # Horloge du bloc avec le modèle de la vignette ; un modèle dessiné prend ses couleurs
    c1, c2 = CLOCK_MODEL_COLORS.get(code, ("", ""))
    cfg = clean_clock_settings(dict(item or {}, style=code))
    if c1:
        cfg.update(font_color=c1, color2=c2)
    face = ClockFace("")
    face.setFont(styled_font(cfg["font_family"], 22.0, cfg["bold"]))
    face.setStyleSheet(f"color: {cfg['font_color']}; background: transparent;")
    face.setAlignment(Qt.AlignCenter)
    face.set_clock_style(dict(cfg, date_fmt="dmy"), 0.6)
    face.set_time(MODELS_CLOCK_TIME)
    face.setText(format_overlay_time(MODELS_CLOCK_TIME, cfg["show_seconds"], "24h"))
    return face


def _sample_frame(item: dict, code: str) -> QWidget:
    # Bloc de capteurs d'exemple dans le cadre de la vignette ; un cadre dessiné prend ses couleurs, cadre allumé
    st = clean_block_style(dict(item or {}, shape=code, border=True))
    if code in FRAME_MODEL_COLORS:
        st["border_color"], st["border_color2"] = FRAME_MODEL_COLORS[code]
    frame = BlockFrame()
    lay = frame.content_layout()
    lay.setSpacing(1)
    for name, val in (("CPU", "62 °C"), ("GPU", "45 %")):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        for txt, col, bold in ((name, "#B8C2D6", False), (val, "#4EA8DE", True)):
            lbl = QLabel(txt)
            lbl.setFont(styled_font("Segoe UI", 8.0, bold))
            lbl.setStyleSheet(f"color: {col}; background: transparent;")
            h.addWidget(lbl)
            if not bold:
                h.addStretch(1)
        lay.addWidget(row)
    frame.apply_style(dict(st, title_mode="above"), 0.6)
    return frame


def _sample_panel(kind: str, item: dict, code: str, size: QSize) -> QWidget:
    # Panneau du bloc, avec le modèle de la vignette, à la taille de la vignette
    if kind in ("clock", "frame"):
        panel = _sample_clock(item, code) if kind == "clock" else _sample_frame(item, code)
        panel.resize(size)
        anim_clock().unregister(panel)
        return panel
    g = dict(item or {}, style=code, show_title=False)
    if kind in ("gauge", "linear"):
        # Capteurs fictifs : les valeurs d'exemple ne vont pas dans le minimum et le maximum vus des vrais capteurs
        # (l'échelle automatique de la jauge en serait faussée) ; échelle du bloc
        g.update(key=MODELS_SAMPLE_KEY, auto_range=False, auto_range2=False)
    if kind == "gauge":
        panel = GaugePanel()
        values = [(MODELS_SAMPLE, "", "")]
        if code in GAUGE_DUO_STYLES:
            g["key2"] = MODELS_SAMPLE_KEY2
            values.append((MODELS_SAMPLE2, values[0][1], ""))
        panel.configure([g], 100, 0.55, "Segoe UI", "#8D99AE", size.width())
        panel.set_values(values)
    else:
        duo = code in PANEL_DUO_STYLES.get(kind, ())
        if kind == "graph" and not GRAPH_HISTORY.get(g.get("key", "")):
            g["key"] = MODELS_SAMPLE_KEY        # graphique encore sans historique : courbe d'exemple
            _sample_curve()
        if duo:
            g["key2"] = MODELS_SAMPLE_KEY2 if kind == "linear" else (g.get("key2") or MODELS_SAMPLE_KEY2)
            if kind == "graph" and g["key2"] == MODELS_SAMPLE_KEY2:
                _sample_history(g.get("key", ""))
        panel = GraphPanel() if kind == "graph" else LinearPanel()
        panel.configure(g, 0.8, "Segoe UI", "#8D99AE")
        panel.set_values(MODELS_SAMPLE, "", "")
        if duo:
            panel.set_second(MODELS_SAMPLE2, "", "")
    panel.resize(size)
    # Le panneau d'une vignette ne s'inscrit pas à la minuterie : seule la vignette survolée bouge (ModelTile)
    anim_clock().unregister(panel)
    return panel


def _sample_curve():
    # Courbe d'exemple des vignettes d'un graphique encore sans historique, sur la dernière minute
    now = time.monotonic()
    GRAPH_HISTORY[MODELS_SAMPLE_KEY] = deque(
        (now - MODELS_SAMPLE_SPAN + t, 50.0 + 22.0 * math.sin(t / 7.0) + 8.0 * math.sin(t / 2.3))
        for t in range(MODELS_SAMPLE_SPAN + 1))


def _sample_history(key: str):
    # Courbe du second capteur fictif des vignettes : tirée de celle du capteur du bloc, aux mêmes instants (les
    # modèles qui comparent les deux capteurs, empilées, écart, nuage, les veulent relevés ensemble)
    GRAPH_HISTORY[MODELS_SAMPLE_KEY2] = deque((t, v * 0.6 + 8.0 * math.sin(t / 5.0) + 8.0)
                                              for t, v in GRAPH_HISTORY.get(key, ()))


class ModelTile(QWidget):
    clicked = Signal(str)

    def __init__(self, kind: str, code: str, name: str, item: dict, current: bool, parent=None):
        super().__init__(parent)
        self.kind, self.code, self.current = kind, code, current
        self._size = MODELS_TILE[kind]
        self.setFixedSize(self._size.width(), self._size.height() + MODELS_NAME_H)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)      # au clavier : Tab et flèches, Entrée ou Espace choisit
        self.setToolTip(name)
        # Modèle à deux capteurs : le nom sans « · 2 capteurs » (repère « 2 » au bout du nom), pour qu'il tienne
        self.duo = code in PANEL_DUO_STYLES.get(kind, ())
        self._name = name.split(" · ")[0] if self.duo else name
        self.panel = _sample_panel(kind, item, code, self._size)
        self._hover = False
        self._still = self._render()

    def _render(self) -> QPixmap:
        dpr = self.devicePixelRatioF() or 1.0
        pm = QPixmap(int(self._size.width() * dpr), int(self._size.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        q = QPainter(pm)
        self.panel.render(q, QPoint(0, 0))
        q.end()
        return pm

    def animated(self) -> bool:
        return self.code in ANIMATED_MODELS.get(self.kind, {})

    def enterEvent(self, e):
        self._hover = True
        if self.animated():
            anim_clock().register(self, ANIMATED_MODELS[self.kind][self.code])
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        anim_clock().unregister(self)
        self._still = self._render()             # l'image figée reprend où le mouvement s'est arrêté
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.code)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit(self.code)
            return
        step = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(k)
        win = self.window()
        if step and isinstance(win, ModelsWindow):
            win.move_focus(self, *step)
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        lit = self._hover or self.hasFocus()
        p.setPen(QColor(ACTIVE_TEXT_COLOR if self.current else (TILE_LINE_HOVER if lit else TILE_LINE)))
        p.setBrush(QColor(TILE_BG_HOVER if lit else TILE_BG))
        p.drawRoundedRect(box, 6, 6)
        if self.hasFocus():
            # Vignette du clavier : un second trait, visible même sur le modèle en cours
            p.setPen(QColor(TILE_LINE_HOVER))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(2, 2, -2, -2), 5, 5)
        if self._hover and self.animated():
            self.panel.render(p, QPoint(0, 0))
        else:
            p.drawPixmap(0, 0, self._still)
        f = QFont(self.font())
        f.setPixelSize(12)
        f.setBold(self.current)
        p.setFont(f)
        p.setPen(QColor(ACTIVE_TEXT_COLOR if self.current else TILE_TEXT))
        room = self.width() - (44 if self.duo else 8)        # le repère « 2 » à droite du nom
        p.drawText(QRect((self.width() - room) // 2, self._size.height(), room, MODELS_NAME_H - 2), Qt.AlignCenter,
                   p.fontMetrics().elidedText(self._name, Qt.ElideRight, room))
        if self.duo:
            # Sur la ligne du nom : il ne cache rien du dessin
            badge = QRectF(self.width() - 20, self._size.height() + (MODELS_NAME_H - 16) / 2 - 1, 16, 16)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(MODELS_BADGE))
            p.drawEllipse(badge)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(TILE_BG))
            p.drawText(badge, Qt.AlignCenter, "2")
        p.end()


class ModelsWindow(QWidget):
    # kind : "gauge", "graph" ou "linear" ; codes et prefix : les modèles et le début de leur clé de texte
    chosen = Signal(str)

    def __init__(self, parent, kind: str, codes, prefix: str, item: dict, current: str):
        super().__init__(parent, Qt.Window)
        self.setWindowTitle(tr("models_window_title"))
        self.setAttribute(Qt.WA_DeleteOnClose)
        root = QVBoxLayout(self)
        hint = QLabel(tr("models_window_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {INFO_TEXT_COLOR}; font-size: {INFO_TEXT_PT}pt;")
        root.addWidget(hint)
        host = QWidget()
        grid = QGridLayout(host)
        grid.setSpacing(10)
        self.tiles = []
        for i, code in enumerate(models_in_order(codes, prefix)):
            t = ModelTile(kind, code, tr(prefix + code), item, code == current)
            t.clicked.connect(self._pick)
            grid.addWidget(t, i // MODELS_COLUMNS, i % MODELS_COLUMNS)
            self.tiles.append(t)
        grid.setRowStretch(grid.rowCount(), 1)
        sc = self._scroll = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(host)
        root.addWidget(sc, 1)
        size = MODELS_TILE[kind]
        rows = min(3, (len(self.tiles) + MODELS_COLUMNS - 1) // MODELS_COLUMNS)
        self.resize(MODELS_COLUMNS * (size.width() + 10) + 60, rows * (size.height() + MODELS_NAME_H + 10) + 110)
        QShortcut(QKeySequence(Qt.Key_Escape), self, self.close)

    def showEvent(self, e):
        super().showEvent(e)
        # À l'ouverture, le clavier est sur le modèle en cours
        start = next((t for t in self.tiles if t.current), self.tiles[0] if self.tiles else None)
        if start is not None:
            start.setFocus(Qt.OtherFocusReason)

    def move_focus(self, tile, dx: int, dy: int):
        # Flèches : la vignette voisine dans la grille, rendue visible
        i = self.tiles.index(tile) + dx + dy * MODELS_COLUMNS
        if 0 <= i < len(self.tiles):
            self.tiles[i].setFocus(Qt.OtherFocusReason)
            self._scroll.ensureWidgetVisible(self.tiles[i])

    def show_beside(self, w: QWidget):
        show_window_beside(self, w)

    def _pick(self, code: str):
        self.chosen.emit(code)
        self.close()


def close_models_windows():
    # Ferme les fenêtres « Choisir un modèle » ouvertes : le bloc pour lequel elles ont été ouvertes n'est plus
    # celui des réglages (autre bloc choisi, réglages reconstruits)
    for win in QApplication.topLevelWidgets():
        if isinstance(win, ModelsWindow) and win.isVisible():
            win.close()


def open_models_window(owner: QWidget, kind: str, codes, prefix: str, item: dict, combo, anchor: QWidget,
                       guard=None):
    # Une seule fenêtre à la fois (gardée sur owner) ; le modèle cliqué est choisi dans la liste combo, seulement si
    # guard() dit que le bloc de l'ouverture est toujours celui des réglages
    old = owner.models_window
    if old is not None:
        try:
            old.close()
        except RuntimeError:
            pass
    win = ModelsWindow(owner, kind, codes, prefix, item, combo.currentData() or codes[0])

    def pick(code: str):
        if guard is not None and not guard():
            return
        try:
            combo.setCurrentIndex(max(0, combo.findData(code)))
        except RuntimeError:
            pass                        # liste refaite entre-temps : rien à choisir
    win.chosen.connect(pick)
    owner.models_window = win
    win.show_beside(anchor)
    return win
