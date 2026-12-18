# Pièces communes du plan et de l'espace des blocs : couleurs, styles et tailles, poignée du séparateur

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QFrame, QLabel, QSplitter, QSplitterHandle, QVBoxLayout, QWidget

from cekoverlay.texts import tr

# Zoom par les boutons − / + (facteur par clic : un peu plus fin qu'un cran de molette, WHEEL_ZOOM_STEP) ;
# un bouton maintenu continue de zoomer (après ZOOM_REPEAT_DELAY ms, toutes les ZOOM_REPEAT_MS ms)
ZOOM_STEP = 1.10
WHEEL_ZOOM_STEP = 1.15
REAL_ZOOM_RANGE = (0.25, 4.0)           # zoom du plan permis, en taille réelle de l'overlay (25 % à 400 %)
TYPING_APPLY_MS = 300                   # champs L × H de l'overlay : pause avant d'enregistrer
KEY_REPEAT_APPLY_MS = 300               # flèche maintenue sur le plan : appliquée après la dernière répétition
ZOOM_REPEAT_DELAY = 350
ZOOM_REPEAT_MS = 70
# Plus petite case du plan entier (px) : un écran 1920 px tient même dans un plan étroit (la liste est à gauche)
PLAN_MIN_CELL = 3.0
PLAN_DRAG_MIN_PX = 3                    # glisser plus court (px à l'écran) : un clic, rien ne bouge
PLAN_GRID_MIN_STEP = 4.0                # écart minimal entre deux lignes de la grille (px)
# Cadre de l'écran sur le plan quand l'overlay le dépasse
PLAN_SCREEN_OVER_COLOR = "#F87171"
# Cadre d'un bloc survolé sur le plan (un bloc choisi a ses équerres jaunes)
PLAN_BLOCK_COLOR = "#7F8EAA"
# Cadenas d'un bloc verrouillé : bleu ciel (l'ambre est au cadenas de la fenêtre)
BLOCK_LOCK_COLOR = "#7DD3FC"
# Message du bas du plan (blocs verrouillés qui n'ont pas bougé) : affiché quelques secondes
PLAN_TOAST_MS = 7000
PLAN_TOAST_MAX_W = 360
ZOOM_BAR_STYLE = (
    "QFrame#zoomBar { background-color: #1B2130; border: 1px solid #39435A; border-radius: 6px; }"
    " QFrame#zoomBar QPushButton { padding: 2px 8px; min-width: 0px; }"
    " QFrame#zoomBar QLabel { color: #E6EDF7; background: transparent; }"
)
# Colonne d'outils, à gauche du plan : la forme des boutons des réglages, icône et libellé centrés ; seul l'état
# change la couleur (Affiché : vert, ShownToggle ; Ajuster quand le contenu dépasse : orange)
TOOL_BTN_STYLE = "QPushButton { padding: 4px 8px; min-width: 0px; }"
# Premier plan / Arrière-plan : le niveau des blocs choisis en bleu
TOOL_LAYER_STYLE = (TOOL_BTN_STYLE + " QPushButton:checked { background-color: #1E3A5F; color: #DBEAFE;"
                    " border: 1px solid #60A5FA; }")
TOOL_FIT_OVER_STYLE = ("QPushButton { background-color: rgba(245, 158, 11, 0.16); color: #F59E0B;"
                       " border: 1px solid #F59E0B; }"
                       " QPushButton:hover { background-color: rgba(245, 158, 11, 0.30); }")
TOOL_SEP_COLOR = "#2F3B52"              # traits entre les groupes de la colonne d'outils
# Plan sans bloc : une invitation au centre du plan
PLAN_EMPTY_STYLE = ("QFrame#planEmpty { background-color: #1B2130; border: 1px solid #39435A; border-radius: 8px; }"
                    " QFrame#planEmpty QLabel { color: #C9D2E3; background: transparent; font-size: 14px; }")
PLAN_HELP_BTN_STYLE = (
    "QToolButton { background-color: #252C3D; color: #FFC857; border: 1px solid #384259; border-radius: 11px;"
    " font-weight: bold; } QToolButton:hover { background-color: #30394F; }"
)
PLAN_HELP_STYLE = (
    "QFrame#planHelp { background-color: #1F2533; border: 1px solid #39435A; border-radius: 8px; }"
    " QFrame#planHelp QLabel { color: #E6EDF7; background: transparent; }"
    " QFrame#planHelp QLabel#planHelpKey { color: #FFC857; font-weight: bold; }"
    " QFrame#planHelp QLabel#planHelpTitle { color: #FFC857; font-weight: bold; font-size: 13px; }"
)
# Liste de l'espace des blocs (à gauche du plan)
WS_LIST_W = 165                           # un nom plus long finit par « … » (poignée : plus large)
WS_LIST_BASE_PT = 9.0                     # police de Windows par défaut (Segoe UI 9 pt) : liste à WS_LIST_W


def ws_list_width() -> int:
    # Largeur de la liste, agrandie avec un texte agrandi dans Windows (« Fenêtre et f… » à 150 %)
    pt = QGuiApplication.font().pointSizeF()
    return int(round(WS_LIST_W * max(1.0, pt / WS_LIST_BASE_PT))) if pt > 0 else WS_LIST_W


WS_LIST_MAX_FACTOR = 2.4                # liste au plus 2,4 fois sa largeur de base (poignée)
# Photos des blocs sur le plan : reprises chaque seconde, et peu après un rafraîchissement (overlay reconstruit)
PLAN_PHOTO_MS = 1000
PLAN_PHOTO_SOON_MS = 150
PLAN_NARROW_W = 220                     # plan plus étroit (liste, outils et inspecteur à côté) : l'inspecteur
                                        # passe sous le plan
WS_COLUMNS_GAPS = 48                    # poignées et marges entre les colonnes de l'espace des blocs
PLAN_MIN_W = 320                        # le plan garde au moins cette largeur quand on élargit la liste
NARROW_SPLIT_DEFAULT = 1000               # étroit, sans partage retenu : plan et panneau à parts égales
WS_LIST_STYLE = (
    "QListWidget#wsList { background-color: #151922; border: 1px solid #2A3142; border-radius: 6px; padding: 2px; }"
    " QListWidget#wsList::item { padding: 5px 6px; border-radius: 4px; }"
    " QListWidget#wsList::item:selected { background-color: #1E3A5F; }"
    " QListWidget#wsList::item:hover:!selected { background-color: #1E2433; }"
)
WS_LIST_HIDDEN_COLOR = "#8A94A6"        # bloc masqué sur l'overlay
WS_LIST_SHOWN_EYE = "#3FBF6A"           # œil de la liste : bloc affiché (vert) / masqué (gris)
WS_LIST_EYE_W = 24                      # un clic dans cette largeur, à gauche d'une ligne, affiche / masque le bloc
WS_LIST_ICON_W = 32                     # icône d'une ligne : l'œil, puis le cadenas
WS_LIST_TEXT_PAD = 36                   # marges d'une ligne autour de son nom (nom plus large : coupé, infobulle)
WS_LIST_LOCK_X = (24, 42)               # un clic entre ces deux abscisses d'une ligne verrouille / déverrouille
INSPECTOR_MIN_W = 380                   # largeur minimale de l'inspecteur (à droite du plan), la même pour tous
                                        # les blocs : les lignes trop larges passent à la ligne
INSPECTOR_SCROLL_W = 22                 # place de l'ascenseur vertical de l'inspecteur

# Colonne de gauche : la carte Overlay en haut, puis « BLOCS » et un trait au-dessus de la liste des blocs
OVERLAY_CARD_STYLE = ("QFrame#ovCard { background-color: #161B26; border: 1px solid #2A3142; border-radius: 7px; }"
                      " QFrame#ovCard QLabel { background: transparent; border: none; }")
WS_SECTION_STYLE = ("color: #8B97AB; font-weight: bold; font-size: 11px; letter-spacing: 1px; "
                    "background: transparent; border: none;")
WS_SECTION_LINE_COLOR = "#3B4A66"


def host_unit(host) -> float | None:
    # Taille d'une case sur l'overlay, en pixels : celle de sa dernière construction (comme il pose ses blocs) ;
    # sans overlay, ou taille pas encore connue : None
    if host is None:
        return None
    try:
        return float(host._unit or host._unit_px())
    except (RuntimeError, TypeError, ValueError):   # overlay détruit, taille de case pas encore connue
        return None


def section_heading(text: str, first: bool = False) -> tuple:
    # Titre d'une partie, le même partout (onglets des réglages, panneau d'un bloc, fenêtre des fonds) : en capitales,
    # gris, sous un trait sauf la première partie ; renvoie (la ligne entière, son titre)
    box = QWidget()
    col = QVBoxLayout(box)
    col.setContentsMargins(0, 0 if first else 8, 0, 0)
    col.setSpacing(6)
    if not first:
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFixedHeight(1)
        line.setStyleSheet(f"background-color: {WS_SECTION_LINE_COLOR}; border: none;")
        col.addWidget(line)
    lab = QLabel(text.rstrip(" :").upper())
    lab.setStyleSheet(WS_SECTION_STYLE)
    col.addWidget(lab)
    return box, lab


# Fil d'Ariane de l'inspecteur (« 🖥 Overlay › ») : un lien, du bleu de l'appli, à la taille du nom du bloc
INSPECTOR_CRUMB_STYLE = ("QPushButton { border: none; background: transparent; color: #7CC4FA; font-size: 15px;"
                         " padding: 0px; min-width: 0px; } QPushButton:hover { text-decoration: underline; }")
# « Gérer ▾ » de la carte Overlay (Nouveau, Dupliquer, Renommer, Supprimer…) : bleu de l'appli, large, pour se voir
OV_MORE_STYLE = ("QToolButton { color: #FFFFFF; background: #1E3A5F; border: 1px solid #4EA8DE; border-radius: 4px; "
                 "padding: 4px 18px; font-weight: bold; min-width: 90px; } "
                 "QToolButton:hover { background: #26507F; border-color: #7CC4FA; } "
                 "QToolButton::menu-indicator { image: none; width: 0; }")
OVERLAY_COUNT_COLOR = "#7E8A9E"
OVERLAY_COMBO_MIN_CHARS = 6               # liste des overlays étroite comme la colonne : un nom long est coupé


class _GripHandle(QSplitterHandle):
    # Poignée du séparateur : trait et trois points comme WidthGrip ; double-clic = largeur de départ des réglages
    def __init__(self, orientation, parent):
        super().__init__(orientation, parent)
        self._hover = False

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        lit = self._hover or self.splitter().property("dragging") is True
        painter.setPen(QPen(QColor("#7CC4FA" if lit else "#3A4356"), 2 if lit else 1))
        w, h = self.width(), self.height()
        horizontal = self.orientation() == Qt.Horizontal
        if horizontal:
            painter.drawLine(QPointF(w / 2, 2), QPointF(w / 2, h - 2))
        else:
            painter.drawLine(QPointF(2, h / 2), QPointF(w - 2, h / 2))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#E6EDF7" if lit else "#8D99AE"))
        for d in (-8, 0, 8):
            c = QPointF(w / 2, h / 2 + d) if horizontal else QPointF(w / 2 + d, h / 2)
            painter.drawEllipse(c, 2.2, 2.2)

    def mousePressEvent(self, event):
        self.splitter().setProperty("dragging", True)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.splitter().setProperty("dragging", False)
        self.update()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.splitter().reset_requested.emit()
        super().mouseDoubleClickEvent(event)


class GripSplitter(QSplitter):
    # Séparateur dont la poignée se dessine comme celle de la liste (_GripHandle)
    reset_requested = Signal()

    def createHandle(self):
        handle = _GripHandle(self.orientation(), self)
        handle.setToolTip(tr("tip_ws_insp_grip"))
        return handle
