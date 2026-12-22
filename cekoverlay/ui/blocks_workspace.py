# Espace des blocs de l'onglet Overlay (BlocksWorkspace) : barres, liste des blocs, plan, inspecteur

import copy
import re
import traceback

import shiboken6
from PySide6.QtCore import QEvent, QItemSelectionModel, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QKeySequence, QPainter, QPixmap, QRegion, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QScrollBar,
    QSpinBox,
    QStackedWidget,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.backgrounds import image_pixel_size
from cekoverlay.blocks import (
    BLOCK_ICONS,
    BLOCK_LIMITS,
    BLOCK_TITLE_MAX,
    DEFAULT_BLOCK_STYLE,
    DISPLAY_NAME_MAX,
    DUPLICABLE_BLOCK_TYPES,
    _number_blocks,
    block_family,
    block_slots,
    block_zoom,
    clamp_zoom,
    note_user_height,
    zoom_bounds,
    zoom_layout,
    zoom_origin,
)
from cekoverlay.config import MAX_OVERLAYS, can_manage_overlays, overlay_label, profile_overlays, usb_overlay_ids
from cekoverlay.paths import log_once
from cekoverlay.plan import (
    PLAN_GRID_PX,
    PLAN_GRID_RANGE,
    PLAN_TARGET_MIN,
    arrange_blocks,
    clean_plan,
    clean_pos,
    fit_block_pos,
    settle_blocks_origin,
)
from cekoverlay.texts import PLAN_HELP_KEYS, get_language, tr
from cekoverlay.ui.plan_canvas import PlanCanvas
from cekoverlay.ui.plan_parts import (
    BLOCK_LOCK_COLOR,
    INSPECTOR_CRUMB_STYLE,
    INSPECTOR_MIN_W,
    INSPECTOR_SCROLL_W,
    KEY_REPEAT_APPLY_MS,
    NARROW_SPLIT_DEFAULT,
    OV_MORE_STYLE,
    OVERLAY_CARD_STYLE,
    OVERLAY_COMBO_MIN_CHARS,
    OVERLAY_COUNT_COLOR,
    PLAN_EMPTY_STYLE,
    PLAN_HELP_BTN_STYLE,
    PLAN_HELP_STYLE,
    PLAN_MIN_W,
    PLAN_NARROW_W,
    PLAN_PHOTO_MS,
    PLAN_PHOTO_SOON_MS,
    PLAN_TOAST_MAX_W,
    PLAN_TOAST_MS,
    TOOL_BTN_STYLE,
    TOOL_FIT_OVER_STYLE,
    TOOL_LAYER_STYLE,
    TOOL_SEP_COLOR,
    TYPING_APPLY_MS,
    WS_COLUMNS_GAPS,
    WS_LIST_EYE_W,
    WS_LIST_HIDDEN_COLOR,
    WS_LIST_ICON_W,
    WS_LIST_LOCK_X,
    WS_LIST_MAX_FACTOR,
    WS_LIST_SHOWN_EYE,
    WS_LIST_STYLE,
    WS_LIST_TEXT_PAD,
    WS_SECTION_LINE_COLOR,
    WS_SECTION_STYLE,
    ZOOM_BAR_STYLE,
    ZOOM_REPEAT_DELAY,
    ZOOM_REPEAT_MS,
    GripSplitter,
    host_unit,
    ws_list_width,
)
from cekoverlay.ui.theme import ACTIVE_TEXT_COLOR, INFO_TEXT_COLOR, MENU_STYLE, TEXT_COLOR
from cekoverlay.ui.widgets import (
    PANEL_HALF_W,
    ElideLabel,
    FlowRow,
    NumberSpin,
    ShownToggle,
    WidthGrip,
    draw_padlock,
    eye_icon,
)
from cekoverlay.usb_optional import usb_hooks

# Style copié (« Copier le style ») : gardé pendant la session, d'un overlay et d'un profil à l'autre ;
# None = rien de copié
_STYLE_CLIP = {"block": None}
# Ce que « Coller tout l'aspect » donne en plus du cadre et du fond, par type ; jamais le capteur, le titre, le
# texte, la place, ni les bornes, seuils et genre d'emplacement (liés au capteur), ni la taille d'une jauge (son zoom)
_PANEL_NOT_COPIED = ("key", "hw_name", "key2", "hw_name2", "display", "display2", "title_text", "min", "max",
                     "min2", "max2", "warn", "crit", "slot")
_IMAGE_KEYS = ("image", "image_label", "image_zoom", "image_x", "image_y")   # l'image et son cadrage
OVERLAY_COMBO_OFF_COLOR = "#5E6A80"    # nom de l'overlay quand la liste est grisée (un seul overlay)


def _restore_scroll(area, value: int):
    # Remet la position d'un ascenseur au tour suivant ; l'espace a pu être reconstruit entre-temps (Défaire)
    try:
        area.verticalScrollBar().setValue(value)
    except RuntimeError:
        pass


# Champs X / Y d'un bloc : bien au-delà de tout écran (16 000 px), le plan s'arrête de toute façon à PLAN_MAX cases
PLACE_MAX_PX = 40000


class _TipsOffFilter(QObject):
    # « Bulles d'aide » décochée : écarte les infobulles de l'espace des blocs. Posé sur l'application seulement
    # pendant ce temps : un filtre de l'application voit passer tous ses événements
    def __init__(self, ws):
        super().__init__(ws)
        self._ws = ws

    def eventFilter(self, obj, e):
        if e.type() == QEvent.ToolTip and isinstance(obj, QWidget) \
                and (obj is self._ws or self._ws.isAncestorOf(obj)):
            QToolTip.hideText()
            return True
        return False


REVIEW_BTN_STYLE = ("QPushButton { color: #F5B94A; background: #241C0E; border: 1px solid #6B5020;"
                    " border-radius: 5px; padding: 3px 9px; } QPushButton:hover { background: #2E2412; }"
                    " QPushButton::menu-indicator { width: 0px; }")


class BlocksWorkspace(QWidget):
    # L'espace des blocs (onglet Overlay) : à gauche, une colonne en deux parties : la carte Overlay (overlay
    # affiché, « Gérer ▾ »), puis sous « BLOCS » la liste des blocs (« + Ajouter un bloc »
    # dessous) ; puis la colonne d'outils (Affiché, Ajuster, Verrouiller, Style, Dupliquer, Supprimer, Aligner,
    # Espacer : les blocs choisis), puis le plan (zoom, « Afficher la grille » et « ? » dessous), à droite
    # l'inspecteur : « Fenêtre et fond » quand aucun bloc n'est choisi, sinon le panneau du bloc (onglets), sous un
    # fil d'Ariane « Overlay › bloc ». Une poignée règle la largeur de la colonne de gauche, une autre celle de
    # l'inspecteur. Même historique (Défaire / Refaire) et même application immédiate que le reste des réglages.
    NARROW = 760            # plus étroit, toujours : l'inspecteur passe sous le plan (au-dessus : _narrow_limit)
    PLAN_HELP_KEYS = PLAN_HELP_KEYS     # lignes de l'aide du plan (« ? »), dans l'ordre

    def __init__(self, dlg, panel: QWidget, window_page: QWidget):
        super().__init__()
        self.dlg = dlg
        self._sel = ""                      # bloc principal (celui de l'inspecteur)
        self._multi: list = []              # blocs choisis (le principal en fait partie)
        self._updating = False
        # Parties construites plus bas ou au premier usage : déclarées ici (une faute de frappe lève une erreur)
        self.tool_col = self.blocks_view = self.canvas = self.plan_toast = None
        self._overflow_ids: set = set()
        # Photos des blocs reprises chaque seconde (le plan suit l'overlay en direct : valeurs, horloge) et peu après
        # chaque rafraîchissement (une photo prise pendant que l'overlay reconstruit un bloc, après Défaire, serait
        # fausse jusqu'au clic suivant)
        self._photo_timer = QTimer(self)
        self._photo_timer.setInterval(PLAN_PHOTO_MS)
        self._photo_timer.timeout.connect(self._refresh_images)
        self._photo_soon = QTimer(self)
        self._photo_soon.setSingleShot(True)
        self._photo_soon.setInterval(PLAN_PHOTO_SOON_MS)
        self._photo_soon.timeout.connect(self._refresh_images)
        self._outside_ids: set = set()
        self._refit_view = False            # taille de l'overlay changée : tout le plan revient dans la vue
        self._refresh_n = 0                 # nombre de relectures du plan (une relecture prévue saute si déjà faite)
        self._review_key = None
        self._syncing = False               # on règle nous-mêmes le bloc courant des éditeurs
        self._grip_w0 = None                # largeur de la liste au début d'un geste sur sa poignée
        self._lang = get_language()         # une autre langue : l'espace est recréé avec les réglages
        self._narrow = None
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        self._build_tools(dlg)
        plan_box = self._build_plan_box(dlg)
        self._build_inspector(dlg, panel, window_page)
        list_box = self._build_list()
        # Poignée de la liste : tirer l'élargit (largeur retenue), double-clic = largeur de base
        self.list_grip = WidthGrip()
        self.list_grip.setToolTip(tr("tip_ws_list_grip"))
        self.list_grip.moved.connect(self._on_list_grip_moved)
        self.list_grip.released.connect(self._on_list_grip_released)
        self.list_grip.reset.connect(self._on_list_grip_reset)
        self.plan_area = plan_area = QWidget()
        pa = QHBoxLayout(plan_area)
        pa.setContentsMargins(0, 0, 0, 0)
        pa.setSpacing(2)
        pa.addWidget(list_box)
        pa.addWidget(self.list_grip)
        pa.addWidget(plan_box, 1)

        self.splitter = GripSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(WidthGrip.WIDTH)
        self.splitter.reset_requested.connect(self._reset_split)
        self.splitter.addWidget(plan_area)
        self.splitter.addWidget(self.inspector)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.splitterMoved.connect(self._save_split)
        root.addWidget(self.splitter, 1)

        self._adapt(self.width())
        self._restore_split()
        # _hook_pages : appelé par les réglages, une fois le panneau du bloc construit dans son porte-panneau

    def _build_tools(self, dlg):
        # --- les boutons : « + Ajouter un bloc » (le seul bouton bleu, sous la liste), « ? » (sous le
        # plan), puis ceux de la colonne d'outils (_build_tool_col). Défaire / Refaire restent en bas, dans la barre
        # des réglages ; la taille de l'overlay est dans « Fenêtre et fond »
        self.btn_add = QPushButton("+  " + tr("btn_ws_add"))
        self.btn_add.setObjectName("primaryBtn")
        self.btn_add.setToolTip(tr("tip_ws_add"))
        self.btn_add.setMenu(dlg.block_add_menu)
        # Sous le plan, à droite du zoom : la grille, décochée par défaut (retenue d'une fois sur l'autre)
        self.grid_cb = QCheckBox("▦  " + tr("chk_plan_grid"))
        self.grid_cb.setToolTip(tr("tip_plan_grid"))
        self.grid_cb.setChecked(not dlg._ui_get("grid_off", True))
        self.grid_cb.toggled.connect(self._on_grid_toggled)
        # Son pas, en pixels de l'overlay (retenu) : les blocs s'aimantent à ses lignes
        self.grid_step = QSpinBox()
        self.grid_step.setRange(*PLAN_GRID_RANGE)
        self.grid_step.setSuffix(" px")
        self.grid_step.setToolTip(tr("tip_plan_grid_step"))
        try:
            step = int(dlg._ui_get("grid_px", PLAN_GRID_PX))
        except (TypeError, ValueError):
            step = PLAN_GRID_PX
        self.grid_step.setValue(max(PLAN_GRID_RANGE[0], min(PLAN_GRID_RANGE[1], step)))
        self.grid_step.setEnabled(self.grid_cb.isChecked())
        self.grid_step.valueChanged.connect(self._on_grid_step)
        # Sous le plan, à droite du zoom : X / Y du bloc choisi (sa taille vient de ses poignées sur le plan)
        self.place_box = QFrame()
        self.place_box.setObjectName("zoomBar")
        self.place_box.setStyleSheet(ZOOM_BAR_STYLE)
        pl = QHBoxLayout(self.place_box)
        pl.setContentsMargins(6, 3, 4, 3)
        pl.setSpacing(4)
        spins = []
        for name in ("x", "y"):
            sb = NumberSpin()                   # point ou virgule acceptés
            sb.setDecimals(0)                   # en pixels de l'overlay
            sb.setSingleStep(1.0)
            sb.setRange(0.0, PLACE_MAX_PX)
            sb.setFixedWidth(PANEL_HALF_W)      # une demi-case, comme les nombres des blocs
            sb.valueChanged.connect(dlg._on_block_place_spin)
            pl.addWidget(QLabel(tr("lbl_free_" + name)))
            pl.addWidget(sb)
            spins.append(sb)
        dlg.block_place_spins = spins
        # Colonne d'outils : icône et mot court, le nom complet en infobulle
        # Orange quand le contenu du bloc ne tient plus (_sync_fit_button)
        self.btn_fit_block = self._tool_button(tr("btn_fit_block"), "", lambda: self.fit_block(self._sel))
        self._fit_state = None
        self.bb_lock = self._tool_button("🔒  " + tr("bb_lock"), tr("tip_bb_lock"),
                                         lambda: self.toggle_lock(list(self._multi)))
        # Affiché / Masqué : tous les blocs choisis (le bloc Boutons reste affiché sans icône près de l'horloge)
        self.bb_shown = ShownToggle()
        self.bb_shown.setToolTip(tr("tip_block_enabled"))
        self.bb_shown.toggled.connect(self._on_show_toggled)
        self.bb_style = self._tool_button("🎨  " + tr("bb_style") + "  ▾", tr("tip_bb_style"), self._show_style_menu)
        self.bb_dup = self._tool_button("⧉  " + tr("plan_ctx_duplicate"), "",
                                        lambda: self.duplicate_blocks(list(self._multi)))
        self.bb_delete = self._tool_button("🗑  " + tr("btn_delete"), tr("tip_bb_delete"), self._delete_selection)
        # Premier plan / Arrière-plan : le niveau des blocs choisis (en bleu : celui de tous les blocs choisis)
        self.bb_front = self._tool_button("▲  " + tr("layer_front"), tr("tip_layer_front"),
                                          lambda: self._on_layer_tool("front"))
        self.bb_back = self._tool_button("▼  " + tr("layer_back"), tr("tip_layer_back"),
                                         lambda: self._on_layer_tool("back"))
        for b in (self.bb_front, self.bb_back):
            b.setCheckable(True)
            b.setStyleSheet(TOOL_LAYER_STYLE)
        # Aligner : au moins 2 blocs choisis ; Espacer : au moins 3
        self.bb_align = self._tool_button(tr("bb_align") + "  ▾", tr("tip_bb_align"),
                                          lambda: self._show_arrange_menu(False))
        self.bb_space = self._tool_button(tr("bb_space") + "  ▾", tr("tip_bb_space"),
                                          lambda: self._show_arrange_menu(True))
        # « ? » : ce qu'on peut faire sur le plan, une ligne par geste (petite fenêtre)
        self.btn_plan_help = QToolButton()
        self.btn_plan_help.setText("?")
        self.btn_plan_help.setToolTip(tr("tip_plan_help"))
        self.btn_plan_help.setCursor(Qt.PointingHandCursor)
        self.btn_plan_help.setFixedSize(22, 22)
        self.btn_plan_help.setStyleSheet(PLAN_HELP_BTN_STYLE)
        self.btn_plan_help.clicked.connect(self.show_plan_help)

    def _build_plan_box(self, dlg) -> QWidget:
        # --- le plan
        self.canvas = PlanCanvas()
        self.canvas.selection_changed.connect(self._on_canvas_selection)
        self.canvas.moved_many.connect(self._on_moved_many)
        self.canvas.frame_zoomed.connect(self._on_frame_zoom)
        self.canvas.frame_sized.connect(self._on_frame_size)
        self.canvas.bg_image_changed.connect(self._on_bg_image_dragged)
        self.canvas.fit_requested.connect(self.fit_block)
        self.canvas.context_requested.connect(self._context_menu)
        self.canvas.delete_requested.connect(self._delete_selection)
        self.canvas.duplicate_requested.connect(lambda: self.duplicate_blocks(list(self._multi)))
        self.canvas.lock_requested.connect(lambda: self.toggle_lock(list(self._multi)))
        self.canvas.style_copy_requested.connect(lambda: self.copy_style(self._sel))
        self.canvas.style_paste_requested.connect(lambda: self.paste_style(list(self._multi), False))
        self.canvas.locked_skipped.connect(self.show_lock_toast)
        self._ctx_tips: dict = {}           # infobulle des actions grisées du clic droit (texte → infobulle)
        self.canvas.zoom_changed.connect(self._on_zoom_changed)
        self.canvas.view_changed.connect(lambda: self._on_zoom_changed(self.canvas._zoom))
        plan_box = QWidget()
        pv = QVBoxLayout(plan_box)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(4)
        # La colonne d'outils à gauche du plan, le zoom et la grille sous le plan
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(8)
        pv.addLayout(body, 1)
        self.tool_col = self._build_tool_col()
        body.addWidget(self.tool_col)
        plan_col = QVBoxLayout()
        plan_col.setContentsMargins(0, 0, 0, 0)
        plan_col.setSpacing(6)
        body.addLayout(plan_col, 1)
        # Ascenseurs : seulement quand le plan est zoomé (sinon tout le plan est visible)
        self.vbar = QScrollBar(Qt.Vertical)
        self.hbar = QScrollBar(Qt.Horizontal)
        for bar in (self.vbar, self.hbar):
            bar.hide()
        self.vbar.valueChanged.connect(lambda v: self.canvas.set_pan(y=v))
        self.hbar.valueChanged.connect(lambda v: self.canvas.set_pan(x=v))
        self.canvas.view_changed.connect(self._sync_scrollbars)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        grid.addWidget(self.canvas, 0, 0)
        self.zoom_bar = self._build_zoom_bar()
        self.plan_toast = self._build_plan_toast()
        # Plan sans bloc : l'invitation est dans la liste des blocs (vide), pas sur le plan
        self.empty_box = self._build_empty_box(dlg.block_add_menu)
        self._first_shown = False           # première fois à l'écran : inspecteur au plus étroit, plan cadré
        self.canvas.installEventFilter(self)    # plan cadré sur l'overlay : il le reste quand le plan change de taille
        grid.addWidget(self.vbar, 0, 1)
        grid.addWidget(self.hbar, 1, 0)
        plan_col.addLayout(grid, 1)
        # Sous le plan : le zoom, « Afficher la grille », « 💬 Bulles d'aide » et « ? » ; un plan étroit les met sur
        # deux lignes (serrés sur une seule, « − » / « + » perdraient leur signe et « ? » sortirait du plan)
        under = FlowRow(hspacing=10, vspacing=4)
        self.tips_cb = QCheckBox("💬  " + tr("chk_ws_tips"))
        self.tips_cb.setToolTip(tr("tip_ws_tips"))
        self.tips_cb.setChecked(not dlg._ui_get("tips_off", False))
        self.tips_cb.toggled.connect(self._on_tips_toggled)
        under.add(self.zoom_bar)
        under.add(self.place_box)
        under.add(self.grid_cb, self.grid_step)
        under.add(self.tips_cb, self.btn_plan_help)
        # Affichage du plan (grille et son pas, bulles, aide) : retenu dans l'état de l'interface, rien à appliquer
        for wdg in (self.grid_cb, self.grid_step, self.tips_cb, self.btn_plan_help):
            wdg.setProperty("_cek_live", True)
        self._tips_filter = _TipsOffFilter(self)
        self._sync_tips_filter()
        plan_col.addLayout(under)
        return plan_box

    def _build_inspector(self, dlg, panel: QWidget, window_page: QWidget):
        # --- l'inspecteur : « 🖥 Overlay › » (un bloc choisi : un clic revient à Fenêtre et fond) et le nom du bloc
        # (sur une ligne : un nom trop long finit par « … »), puis ses onglets
        self.inspector = QWidget()
        iv = QVBoxLayout(self.inspector)
        iv.setContentsMargins(0, 0, 0, 0)
        iv.setSpacing(6)
        self.name_label = ElideLabel()
        self.name_label.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {ACTIVE_TEXT_COLOR}; "
                                      "background: transparent;")
        self.crumb_btn = QPushButton("🖥  " + tr("ws_crumb") + "  ›")
        self.crumb_btn.setFlat(True)
        self.crumb_btn.setCursor(Qt.PointingHandCursor)
        self.crumb_btn.setToolTip(tr("tip_ws_crumb"))
        self.crumb_btn.setStyleSheet(INSPECTOR_CRUMB_STYLE)
        self.crumb_btn.clicked.connect(self._show_window_page)
        self.crumb_btn.hide()
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(4)
        head.addWidget(self.crumb_btn)
        head.addWidget(self.name_label, 1)
        iv.addLayout(head)
        self.insp_stack = QStackedWidget()
        self.multi_page = QWidget()
        mv = QVBoxLayout(self.multi_page)
        self.multi_label = QLabel(tr("ws_multi_hint"))
        self.multi_label.setWordWrap(True)
        self.multi_label.setStyleSheet(f"color: {INFO_TEXT_COLOR}; background: transparent;")
        mv.addWidget(self.multi_label)
        mv.addSpacing(6)
        self.multi_buttons = QVBoxLayout()
        mv.addLayout(self.multi_buttons)
        mv.addStretch(1)
        self.panel = panel
        self.window_page = window_page
        self._pages = {
            "window": self.insp_stack.addWidget(dlg._scrollable(window_page)),
            "multi": self.insp_stack.addWidget(self.multi_page),
            "single": self.insp_stack.addWidget(dlg._scrollable(panel)),
        }
        iv.addWidget(self.insp_stack, 1)
        self.inspector.setMinimumWidth(INSPECTOR_MIN_W)
        self.insp_stack.currentChanged.connect(self._fit_pages)

    def _build_list(self) -> QWidget:
        # --- la colonne de gauche : la carte Overlay, puis « BLOCS » et la liste, un bloc par ligne (masqué : en
        # gris ; un nom trop long finit par « … », le nom entier dans l'infobulle). Comme sur le plan : un clic
        # choisit, Ctrl + clic et Maj + clic en choisissent plusieurs, Suppr et Ctrl + D, le clic droit ouvre le même
        # menu (dans le vide : celui du vide du plan) ; « + Ajouter un bloc » dessous
        self.blocks_view = QListWidget()
        self.blocks_view.setObjectName("wsList")
        self.blocks_view.setStyleSheet(WS_LIST_STYLE)
        self.blocks_view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.blocks_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.blocks_view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.blocks_view.itemSelectionChanged.connect(self._on_view_selection)
        self.blocks_view.customContextMenuRequested.connect(self._on_view_menu)
        for keys, slot in ((QKeySequence.Delete, self._delete_selection),
                           (QKeySequence("Ctrl+D"), lambda: self.duplicate_blocks(list(self._multi)))):
            QShortcut(keys, self.blocks_view, slot, context=Qt.WidgetShortcut)
        self._eye_icons = {}                # icônes des lignes (œil, repère du mode du bloc) : _list_icon
        self.blocks_view.setIconSize(QSize(WS_LIST_ICON_W, 16))
        self.blocks_view.viewport().installEventFilter(self)
        # Glisser une ligne la déplace dans la liste
        self.blocks_view.setDragDropMode(QAbstractItemView.InternalMove)
        self.blocks_view.setDefaultDropAction(Qt.MoveAction)
        self.blocks_view.model().rowsMoved.connect(lambda *_a: QTimer.singleShot(0, self._on_view_reordered))
        self._view_updating = False
        list_box = self.list_box = QWidget()
        list_box.setFixedWidth(ws_list_width())
        lv = QVBoxLayout(list_box)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(6)
        self.ov_card = self._build_overlay_card()
        lv.addWidget(self.ov_card)
        lv.addSpacing(8)
        lv.addWidget(self._build_blocks_header())
        list_grid = QGridLayout()
        list_grid.setContentsMargins(0, 0, 0, 0)
        list_grid.addWidget(self.blocks_view, 0, 0)
        list_grid.addWidget(self.empty_box, 0, 0, Qt.AlignTop)
        lv.addLayout(list_grid, 1)
        lv.addWidget(self.btn_add)
        return list_box

    # -- la carte Overlay et l'en-tête des blocs
    def _build_overlay_card(self) -> QFrame:
        # Ce qui agit sur l'overlay lui-même : le titre et le nombre d'overlays, l'overlay affiché, « Gérer ▾ »
        # (la page « Fenêtre et fond » s'ouvre d'un clic dans le vide du plan, de son clic droit ou du fil d'Ariane)
        card = QFrame()
        card.setObjectName("ovCard")
        card.setStyleSheet(OVERLAY_CARD_STYLE)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(8, 7, 8, 8)
        cv.setSpacing(6)
        self.overlay_label = QLabel(tr("ws_section_overlay").upper())
        self.overlay_label.setStyleSheet(WS_SECTION_STYLE)
        self.overlay_combo = QComboBox()
        self.overlay_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.overlay_combo.setMinimumContentsLength(OVERLAY_COMBO_MIN_CHARS)
        self.overlay_combo.setToolTip(tr("tip_overlay_combo"))
        # La liste se déroule sous le champ (sans ce réglage, elle s'ouvre par-dessus lui), tous les overlays visibles ;
        # le nom de l'overlay affiché en jaune, comme dans l'onglet Programmation (grisé s'il n'y a rien à choisir)
        self.overlay_combo.setStyleSheet(f"QComboBox {{ combobox-popup: 0; color: {ACTIVE_TEXT_COLOR}; }}"
                                         f" QComboBox:disabled {{ color: {OVERLAY_COMBO_OFF_COLOR}; }}")
        self.overlay_combo.setMaxVisibleItems(MAX_OVERLAYS)
        self.overlay_combo.activated.connect(self._on_overlay_combo)       # choix de l'utilisateur seulement
        self.overlay_count = QLabel("")
        self.overlay_count.setStyleSheet(f"color: {OVERLAY_COUNT_COLOR};")
        self.overlay_count.setToolTip(tr("tip_overlay_count", n=MAX_OVERLAYS))
        # « Gérer ▾ » : Nouveau, Dupliquer, Renommer, Exporter, Importer, Supprimer l'overlay
        self.btn_ov_more = QToolButton()
        self.btn_ov_more.setText(tr("btn_overlay_manage") + "  ▾")
        self.btn_ov_more.setCursor(Qt.PointingHandCursor)
        self.btn_ov_more.setToolTip(tr("tip_overlay_more"))
        self.btn_ov_more.setPopupMode(QToolButton.InstantPopup)
        self.btn_ov_more.setStyleSheet(OV_MORE_STYLE)
        m = self.ov_menu = QMenu(self.btn_ov_more)
        m.setStyleSheet(MENU_STYLE)
        m.setToolTipsVisible(True)
        self.act_ov_new = m.addAction(tr("btn_overlay_new"))
        self.act_ov_new.setToolTip(tr("tip_overlay_new"))
        self.act_ov_new.triggered.connect(lambda: self.dlg._on_overlay_new())
        self.act_ov_dup = m.addAction(tr("btn_dup_more"))
        self.act_ov_dup.setToolTip(tr("tip_overlay_dup"))
        self.act_ov_dup.triggered.connect(lambda: self.dlg._on_overlay_duplicate())
        self.act_ov_rename = m.addAction(tr("btn_rename_more"))
        self.act_ov_rename.setToolTip(tr("tip_overlay_rename"))
        self.act_ov_rename.triggered.connect(lambda: self.dlg._on_overlay_rename())
        self.act_ov_usb = usb_hooks.add_manage_actions(self, m) if usb_hooks is not None else []
        m.addSeparator()
        self.act_ov_export = m.addAction(tr("btn_overlay_export"))
        self.act_ov_export.setToolTip(tr("tip_overlay_export"))
        self.act_ov_export.triggered.connect(lambda: self.dlg._on_overlay_export())
        self.act_ov_import = m.addAction(tr("btn_overlay_import"))
        self.act_ov_import.setToolTip(tr("tip_overlay_import"))
        self.act_ov_import.triggered.connect(lambda: self.dlg._on_overlay_import())
        m.addSeparator()
        self.act_ov_delete = m.addAction(tr("btn_delete"))
        self.act_ov_delete.triggered.connect(lambda: self.dlg._on_overlay_delete())
        self.btn_ov_more.setMenu(m)
        head = QHBoxLayout()                    # « OVERLAY  2 / 24 »
        head.setContentsMargins(0, 0, 0, 0)
        head.addWidget(self.overlay_label)
        head.addSpacing(8)
        head.addWidget(self.overlay_count)
        head.addStretch(1)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.btn_ov_more)
        row.addStretch(1)
        # « ⚠ N blocs à revoir ▾ » : les blocs trop petits ou qui attendent un capteur ; son menu les liste, un clic
        # choisit le bloc (caché s'il n'y en a pas)
        self.btn_review = QPushButton("")
        self.btn_review.setCursor(Qt.PointingHandCursor)
        self.btn_review.setToolTip(tr("tip_ws_review"))
        self.btn_review.setStyleSheet(REVIEW_BTN_STYLE)
        self.btn_review.hide()
        row3 = QHBoxLayout()
        row3.setContentsMargins(0, 0, 0, 0)
        row3.addWidget(self.btn_review)
        row3.addStretch(1)
        cv.addLayout(head)
        cv.addWidget(self.overlay_combo)
        cv.addLayout(row)
        cv.addLayout(row3)
        return card

    def _build_blocks_header(self) -> QWidget:
        # « BLOCS » et un trait jusqu'au bord : la séparation entre la carte Overlay et la liste des blocs
        head = QWidget()
        h = QHBoxLayout(head)
        h.setContentsMargins(2, 0, 0, 0)
        h.setSpacing(8)
        self.blocks_title = QLabel(tr("ws_section_blocks").upper())
        self.blocks_title.setStyleSheet(WS_SECTION_STYLE)
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Plain)
        line.setStyleSheet(f"color: {WS_SECTION_LINE_COLOR};")
        h.addWidget(self.blocks_title)
        h.addWidget(line, 1)
        return head

    # -- la colonne d'outils
    @staticmethod
    def _tool_button(text: str, tip: str, slot) -> QPushButton:
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setStyleSheet(TOOL_BTN_STYLE)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _c=False: slot())
        return b

    @staticmethod
    def _tool_sep() -> QFrame:
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet(f"color: {TOOL_SEP_COLOR};")
        return sep

    def _build_tool_col(self) -> QWidget:
        # Les gestes des blocs choisis, grisés quand aucun bloc n'est choisi
        col = QWidget()
        lay = QVBoxLayout(col)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        for b in (self.bb_shown, self.btn_fit_block, self.bb_lock):
            lay.addWidget(b)
        lay.addWidget(self._tool_sep())
        for b in (self.bb_style, self.bb_dup, self.bb_delete):
            lay.addWidget(b)
        lay.addWidget(self._tool_sep())
        for b in (self.bb_front, self.bb_back, self.bb_align, self.bb_space):
            lay.addWidget(b)
        lay.addStretch(1)
        return col

    def _fit_tool_col(self):
        # La colonne prend la largeur du plus large de ses boutons, dans tous leurs libellés possibles (une fois dans
        # les réglages : leur police et leur style comptent)
        texts = {self.bb_lock: ("🔒  " + tr("bb_lock"), "🔓  " + tr("bb_unlock")),
                 self.bb_shown: (tr("shown_on"), tr("shown_off")),
                 self.btn_fit_block: (tr("btn_fit_block"), tr("btn_fit_block_over"), tr("btn_fit_default"))}
        w = 0
        for b in self.tool_col.findChildren(QPushButton):
            keep = b.text()
            for t in texts.get(b, (keep,)):
                b.setText(t)
                w = max(w, b.sizeHint().width())
            b.setText(keep)
        if w > 0 and self.tool_col.minimumWidth() != w:
            self.tool_col.setFixedWidth(w)

    def _targets(self) -> tuple:
        # (bloc principal, blocs choisis) ; aucun bloc choisi : (None, [])
        targets = [b for b in (self._block(i) for i in self._multi) if b is not None]
        prim = self._block(self._sel)
        if prim is not None and prim not in targets:
            targets = [prim]
        return (prim, targets) if prim is not None and targets else (None, [])

    def _sync_tools(self):
        # Les gestes des blocs choisis : grisés quand aucun bloc n'est choisi ; Aligner (au moins 2 blocs) et Espacer
        # (au moins 3) seulement quand ils servent
        prim, targets = self._targets()
        has = prim is not None
        n = len(targets)
        self.dlg._sync_place_fields()       # X / Y sous le plan : grisés avec plusieurs blocs choisis
        self.bb_align.setVisible(n >= 2)
        self.bb_space.setVisible(n >= 3)
        for w in (self.bb_lock, self.bb_style, self.bb_dup, self.bb_delete, self.bb_front, self.bb_back):
            w.setEnabled(has)
        # Le niveau en bleu quand tous les blocs choisis l'ont
        for w, code in ((self.bb_front, "front"), (self.bb_back, "back")):
            w.setChecked(has and all((x.get("layer") or "front") == code for x in targets))
        # Affiché / Masqué : l'état du bloc principal ; sans icône près de l'horloge Windows, le bloc Boutons est le
        # seul accès aux réglages : il reste affiché
        always = has and all(x["type"] == "buttons" for x in targets) and not self.dlg._host_has_tray()
        old = self._updating
        self._updating = True
        try:
            self.bb_shown.setChecked(True if always or not has else bool(prim.get("enabled", True)))
        finally:
            self._updating = old
        self.bb_shown.setEnabled(has and not always)
        if has and prim["type"] == "buttons":
            self.dlg._sync_buttons_hover(prim)      # Survol et Coin : seulement pour le bloc masqué
        self.bb_shown.setToolTip(tr("tip_buttons_always") if always else tr("tip_block_enabled"))
        all_locked = has and all(x.get("locked") for x in targets)
        self.bb_lock.setText(("🔓  " + tr("bb_unlock")) if all_locked else ("🔒  " + tr("bb_lock")))
        self.bb_lock.setToolTip(tr("tip_bb_unlock") if all_locked else tr("tip_bb_lock"))
        if not has:
            self.bb_delete.setToolTip(tr("tip_bb_delete"))
            self.bb_dup.setToolTip(tr("tip_bb_duplicate"))
            return
        unlocked = [x for x in targets if not x.get("locked")]
        self.bb_delete.setEnabled(bool(unlocked))
        self.bb_delete.setToolTip(tr("tip_bb_delete") if unlocked else tr("tip_locked_no_delete"))
        ok, full = self._duplicable(targets)
        self.bb_dup.setEnabled(bool(ok))
        self.bb_dup.setToolTip(tr("tip_bb_duplicate") if ok else
                               self._dup_full_tip(full[0]["type"]) if full else tr("tip_bb_no_duplicate"))

    def _arrange_menu_entries(self, space: bool) -> list:
        # [(mode, texte)] du menu Aligner ou Espacer ; None = séparateur
        if space:
            return [("h", tr("space_h")), ("v", tr("space_v"))]
        return [("left", tr("arrange_left")), ("hcenter", tr("arrange_hcenter")), ("right", tr("arrange_right")), None,
                ("top", tr("arrange_top")), ("vcenter", tr("arrange_vcenter")), ("bottom", tr("arrange_bottom")), None,
                ("width", tr("arrange_width")), ("height", tr("arrange_height")), ("size", tr("arrange_size"))]

    def _build_arrange_menu(self, space: bool) -> QMenu:
        # Aligner (sur le bloc de référence : le bloc principal, au trait épais) ou Espacer les blocs choisis ; un
        # choix impossible ou sans effet est grisé, avec la raison en infobulle. Une seule étape d'historique
        ids = [b["id"] for b in (self._block(i) for i in self._multi) if b is not None]
        menu = QMenu(self)
        menu.setStyleSheet(MENU_STYLE)
        menu.setToolTipsVisible(True)
        ref = self._block(self._sel)
        head = menu.addAction(tr("space_head") if space else
                              tr("arrange_head", name=self.dlg._block_short_name(ref) if ref else ""))
        head.setEnabled(False)
        menu.addSeparator()
        why = {"same": tr("tip_arrange_same"), "out": tr("tip_arrange_out"), "locked": tr("tip_arrange_locked"),
               "zoom": tr("tip_arrange_zoom")}
        # « Même taille » (largeur et hauteur à la fois) : un bloc à zoom ne se déforme pas, il ne prendrait que la
        # largeur
        zoomed = any(b is not None and block_family(b) == "A" for b in (self._block(i) for i in ids if i != self._sel))
        for e in self._arrange_menu_entries(space):
            if e is None:
                menu.addSeparator()
                continue
            act = menu.addAction(e[1])
            places, state = arrange_blocks(self._blocks(), ids, e[0], self._sel)
            if e[0] == "size" and zoomed:
                state = "zoom"
            if state == "ok":
                act.triggered.connect(lambda _c=False, p=places: self._on_moved_many(p, arranged=True))
            else:
                act.setEnabled(False)
                act.setToolTip(why.get(state, ""))
        return menu

    def _show_arrange_menu(self, space: bool):
        btn = self.bb_space if space else self.bb_align
        menu = self._build_arrange_menu(space)
        menu.exec(btn.mapToGlobal(QPoint(0, btn.height())))
        menu.deleteLater()

    def _build_empty_box(self, menu: QMenu) -> QFrame:
        box = QFrame()
        box.setObjectName("planEmpty")
        box.setStyleSheet(PLAN_EMPTY_STYLE)
        v = QVBoxLayout(box)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(8)
        lab = QLabel(tr("plan_empty_hint"))
        lab.setAlignment(Qt.AlignCenter)
        lab.setWordWrap(True)
        self.btn_empty_add = QPushButton("+  " + tr("btn_ws_add"))
        self.btn_empty_add.setObjectName("primaryBtn")
        self.btn_empty_add.setMenu(menu)
        v.addWidget(lab)
        v.addWidget(self.btn_empty_add, 0, Qt.AlignHCenter)
        self.btn_empty_add.hide()           # « + Ajouter un bloc » est juste sous la liste
        box.hide()
        return box

    def refresh_overlay_bar(self):
        # Liste des overlays du profil, celui qui est affiché choisi ; boutons possibles ou non
        cfg = self.dlg.config
        usb = usb_overlay_ids(cfg)
        entries = [(oid, overlay_label(name, oid in usb)) for oid, name in profile_overlays(cfg)]
        active = cfg.get("active_overlay", "")
        combo = self.overlay_combo
        combo.blockSignals(True)
        try:
            if [combo.itemData(i) for i in range(combo.count())] != [oid for oid, _n in entries] \
                    or [combo.itemText(i) for i in range(combo.count())] != [n for _oid, n in entries]:
                combo.clear()
                for oid, name in entries:
                    combo.addItem(name, oid)
            combo.setCurrentIndex(max(0, combo.findData(active)))
        finally:
            combo.blockSignals(False)
        n = len(entries)
        self.overlay_count.setText(f"{n} / {MAX_OVERLAYS}")
        manage = can_manage_overlays()
        combo.setEnabled(manage and n > 1)
        self.act_ov_new.setEnabled(manage and n < MAX_OVERLAYS)
        self.act_ov_dup.setEnabled(manage and n < MAX_OVERLAYS)
        for a in self.act_ov_usb:
            a.setEnabled(manage and n < MAX_OVERLAYS)
        self.act_ov_rename.setEnabled(manage)
        self.act_ov_export.setEnabled(manage)
        self.act_ov_import.setEnabled(manage and n < MAX_OVERLAYS)
        self.act_ov_delete.setEnabled(manage and n > 1)
        self.act_ov_delete.setToolTip(tr("tip_overlay_delete") if n > 1 else tr("tip_overlay_delete_last"))
        self.ov_card.setToolTip(tr("tip_overlay_blocked") if not manage
                                else tr("tip_usb_overlay_mark") if active in usb else "")

    def _on_overlay_combo(self, index: int):
        oid = self.overlay_combo.itemData(index)
        if oid and oid != self.dlg.config.get("active_overlay"):
            self.dlg._on_overlay_chosen(oid)

    def _show_window_page(self):
        # « Fenêtre et fond » (fil d'Ariane, clic droit dans le vide du plan) : aucun bloc choisi, l'inspecteur
        # montre la fenêtre et le fond de l'overlay
        self.set_selection([], "")

    def attach_inspector(self, panel: QWidget, window_page: QWidget, menu: QMenu):
        # Réglages reconstruits (Défaire...) : les nouveaux éditeurs prennent la place des anciens dans l'inspecteur
        # (le défilement de chaque page est gardé)
        for key, widget in (("single", panel), ("window", window_page)):
            old = self.insp_stack.widget(self._pages[key])
            bar = old.verticalScrollBar().value() if hasattr(old, "verticalScrollBar") else 0
            new = self.dlg._scrollable(widget)
            self.insp_stack.insertWidget(self._pages[key], new)
            self.insp_stack.removeWidget(old)
            old.deleteLater()
            QTimer.singleShot(0, lambda n=new, v=bar: _restore_scroll(n, v))
        self.panel, self.window_page = panel, window_page
        self.btn_add.setMenu(menu)
        self.btn_empty_add.setMenu(menu)

    def _hook_pages(self):
        # Seule la page affichée compte pour la largeur de l'inspecteur (sinon la plus large de toutes, l'éditeur
        # de jauge, imposerait partout un défilement horizontal)
        self.dlg.block_content_stack.currentChanged.connect(self._fit_pages)
        for sec in self.dlg.block_sections.values():
            sec.toggled.connect(self._fit_pages)        # un autre onglet peut demander plus de largeur
        self._fit_pages()

    def _fit_pages(self, *_a):
        st = self.dlg.block_content_stack
        if st is None:
            return
        st.updateGeometry()        # les pages non affichées sont cachées : elles ne comptent pas (CurrentPageStack)
        # L'inspecteur est au moins aussi large que la page affichée (plus l'ascenseur vertical) : pas d'ascenseur
        # horizontal, la barre entre le plan et l'inspecteur ne descend pas plus bas. Seule la page affichée compte
        idx = self.insp_stack.currentIndex()
        page = (self.window_page if idx == self._pages["window"]
                else self.multi_page if idx == self._pages["multi"] else self.panel)
        need = page.minimumSizeHint().width()
        self.inspector.setMinimumWidth(max(INSPECTOR_MIN_W, need + INSPECTOR_SCROLL_W))

    # -- disposition de l'espace
    def _clamp_list_w(self, w: int) -> int:
        base = ws_list_width()
        top = int(base * WS_LIST_MAX_FACTOR)
        room = self.plan_area.width() - PLAN_MIN_W - self.list_grip.width()
        if room > base:
            top = min(top, room)
        return max(base, min(int(w), top))

    def _apply_list_width(self):
        # Largeur retenue (poignée) ou largeur de base
        saved = self.dlg._ui_get("ws_list_w")
        w = self._clamp_list_w(saved if type(saved) is int else 0)
        if self.list_box.width() != w or self.list_box.minimumWidth() != w:
            self.list_box.setFixedWidth(w)

    def _on_list_grip_moved(self, dx: int):
        if self._grip_w0 is None:
            self._grip_w0 = self.list_box.width()
        self.list_box.setFixedWidth(self._clamp_list_w(self._grip_w0 + dx))

    def _on_list_grip_released(self):
        if self._grip_w0 is not None:
            self._grip_w0 = None
            self.dlg._ui_set("ws_list_w", int(self.list_box.width()))
            self._adapt(self.width())

    def _on_list_grip_reset(self):
        self._grip_w0 = None
        self.dlg._ui_state().pop("ws_list_w", None)
        self._apply_list_width()
        self._adapt(self.width())

    def _reset_split(self):
        # Double-clic sur la poignée de l'inspecteur : il reprend sa largeur la plus petite (le plan, le reste)
        self.dlg._ui_state().pop(self._split_key(), None)
        if self._narrow:
            self.splitter.setSizes([NARROW_SPLIT_DEFAULT, NARROW_SPLIT_DEFAULT])
        else:
            self._default_split()

    def _default_split(self):
        # Inspecteur à sa largeur la plus petite, le plan prend le reste
        total = sum(self.splitter.sizes())
        if total > 0:
            insp = self.inspector.minimumWidth()
            self.splitter.setSizes([max(1, total - insp), insp])

    def _split_key(self) -> str:
        return "split_main" + ("_v" if self._narrow else "")

    def _save_split(self, *_a):
        sizes = [int(v) for v in self.splitter.sizes()]
        if len(sizes) == 2 and min(sizes) > 0:
            self.dlg._ui_set(self._split_key(), sizes)

    def _restore_split(self):
        sizes = self.dlg._ui_get(self._split_key())
        if isinstance(sizes, list) and len(sizes) == 2 and min(sizes) > 0:
            self.splitter.setSizes(sizes)
        elif self._narrow:
            # Première fois en étroit, moitié plan, moitié panneau (sinon Qt ne laisse au panneau qu'une
            # bande de 162 px sur 750 : à peine le nom du bloc et le début de Contenu)
            self.splitter.setSizes([NARROW_SPLIT_DEFAULT, NARROW_SPLIT_DEFAULT])
        else:
            self._default_split()

    def _sync_scrollbars(self):
        # Les ascenseurs reprennent la vue du plan (plage, page, position), sans la renvoyer au plan
        cv = self.canvas
        x0, x1, y0, y1 = cv.pan_bounds(cv._cell)
        # Plan zoomé : la place des ascenseurs reste prise même cachés. Sinon, montrer un ascenseur rétrécit
        # le plan, le défilement repasse sous 1 px, l'ascenseur se cache, et ainsi de suite
        zoomed = cv._zoom > 1.0 + 1e-6
        for bar, low, top, page, pos in ((self.hbar, x0, x1, cv.width(), cv._pan.x()),
                                         (self.vbar, y0, y1, cv.height(), cv._pan.y())):
            pol = bar.sizePolicy()
            if pol.retainSizeWhenHidden() != zoomed:
                pol.setRetainSizeWhenHidden(zoomed)
                bar.setSizePolicy(pol)
            bar.blockSignals(True)
            bar.setRange(int(round(low)), int(round(top)))
            bar.setPageStep(max(1, int(page)))
            bar.setSingleStep(max(1, int(cv._cell)))
            bar.setValue(int(round(pos)))
            bar.blockSignals(False)
            bar.setVisible(top - low >= 1)

    def _build_zoom_bar(self) -> QWidget:
        # − / zoom en taille réelle / +, dans un petit cadre sous le plan (cadrer : clic droit dans le vide du plan)
        bar = QFrame()
        bar.setObjectName("zoomBar")
        bar.setStyleSheet(ZOOM_BAR_STYLE)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(4, 3, 4, 3)
        lay.setSpacing(4)
        self.btn_zoom_out = QPushButton("−")
        self.btn_zoom_out.setToolTip(tr("tip_zoom_out"))
        self.btn_zoom_out.clicked.connect(lambda: self.canvas.zoom_step(-1))
        # Le pourcentage est un bouton : un clic remet la taille réelle (100 %)
        self.zoom_label = QPushButton("100 %")
        self.zoom_label.setToolTip(tr("tip_zoom_pct"))
        self.zoom_label.setMinimumWidth(52)
        self.zoom_label.setCursor(Qt.PointingHandCursor)
        self.zoom_label.clicked.connect(lambda: self.canvas.set_real_percent(100.0))
        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setToolTip(tr("tip_zoom_in"))
        self.btn_zoom_in.clicked.connect(lambda: self.canvas.zoom_step(1))
        for b in (self.btn_zoom_out, self.btn_zoom_in):     # bouton maintenu : le zoom continue
            b.setAutoRepeat(True)
            b.setAutoRepeatDelay(ZOOM_REPEAT_DELAY)
            b.setAutoRepeatInterval(ZOOM_REPEAT_MS)
        for wdg in (self.btn_zoom_out, self.zoom_label, self.btn_zoom_in):
            lay.addWidget(wdg)
            wdg.setProperty("_cek_live", True)      # vue du plan seulement : rien à appliquer à l'overlay
        self.btn_zoom_out.setEnabled(False)
        return bar

    def _on_zoom_changed(self, zoom: float):
        # Zoom affiché en taille réelle (100 % = l'overlay tel qu'il est à l'écran) ; « − » / « + » grisés aux bornes
        lo, hi = self.canvas.zoom_bounds()
        real = self.canvas.real_percent()
        self.zoom_label.setText(f"{int(round(real if real is not None else zoom * 100))} %")
        self.btn_zoom_out.setEnabled(zoom > lo + 0.0001)
        self.btn_zoom_in.setEnabled(zoom < hi - 0.001)

    def _on_grid_toggled(self, on: bool):
        self.dlg._ui_set("grid_off", not on)
        self.grid_step.setEnabled(on)
        self.canvas.set_grid(on)

    def _on_bg_lock(self, on: bool):
        self.dlg._ui_set("bg_locked", bool(on))
        self.canvas.set_bg_locked(on)

    def _on_grid_step(self, px: int):
        self.dlg._ui_set("grid_px", int(px))
        self.canvas.set_grid_step(px)

    def show_plan_help(self):
        # Petite fenêtre sous le « ? » (au-dessus quand la place manque) : une ligne par geste (geste en jaune, effet
        # à côté) ; se ferme au clic dehors
        pop = QFrame(self, Qt.Popup)
        pop.setAttribute(Qt.WA_DeleteOnClose)       # fermée par un clic dehors : détruite
        pop.setObjectName("planHelp")
        pop.setStyleSheet(PLAN_HELP_STYLE)
        g = QGridLayout(pop)
        g.setContentsMargins(12, 10, 12, 10)
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(5)
        title = QLabel(tr("plan_help_title"))
        title.setObjectName("planHelpTitle")
        g.addWidget(title, 0, 0, 1, 2)
        for i, k in enumerate(self.PLAN_HELP_KEYS, start=1):
            gesture, effect = tr("plan_help_" + k).split("|", 1)
            a, b = QLabel(gesture), QLabel(effect)
            a.setObjectName("planHelpKey")
            g.addWidget(a, i, 0)
            g.addWidget(b, i, 1)
        pop.adjustSize()
        at = self.btn_plan_help.mapToGlobal(QPoint(0, self.btn_plan_help.height() + 4))
        scr = QGuiApplication.screenAt(at) or QGuiApplication.primaryScreen()
        if scr is not None:
            av = scr.availableGeometry()
            at.setX(max(av.left(), min(at.x(), av.right() - pop.width())))
            if at.y() + pop.height() > av.bottom():
                at.setY(self.btn_plan_help.mapToGlobal(QPoint(0, 0)).y() - pop.height() - 4)
            at.setY(max(av.top(), min(at.y(), av.bottom() - pop.height())))
        pop.move(at)
        pop.show()
        return pop

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._adapt(e.size().width())
        if getattr(self, "_grip_w0", 0) is None:
            # Largeur retenue de la liste : sa borne dépend de la place du plan, connue une fois la mise en page faite
            QTimer.singleShot(0, self._reapply_list_width)

    def _reapply_list_width(self):
        if shiboken6.isValid(self) and self._grip_w0 is None:
            self._apply_list_width()

    def _adapt(self, w: int):
        # Étroit : l'inspecteur passe sous le plan
        if w <= 0:
            return
        narrow = w < max(self.NARROW, self._narrow_limit())
        if narrow != self._narrow:
            self._narrow = narrow
            self.splitter.setOrientation(Qt.Vertical if narrow else Qt.Horizontal)
            self._restore_split()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._photo_timer.stop()
        self._photo_soon.stop()

    def _narrow_limit(self) -> int:
        # Largeur sous laquelle la liste, la colonne d'outils, le plan et l'inspecteur ne tiennent plus côte à côte
        # (elle suit la largeur de la liste)
        tools = self.tool_col.sizeHint().width() if self.tool_col is not None else 0
        return self.list_box.width() + tools + PLAN_NARROW_W + INSPECTOR_MIN_W + WS_COLUMNS_GAPS

    def showEvent(self, e):
        super().showEvent(e)
        try:
            self.refresh()
        except Exception:
            log_once("Espace des blocs :\n" + traceback.format_exc())
        self._photo_timer.start()
        self._fit_tool_col()
        if not self._first_shown:
            self._first_shown = True
            QTimer.singleShot(0, self._first_view)

    def _first_view(self):
        # Première fois à l'écran (mise en page faite) : l'inspecteur à sa place retenue ou au plus étroit, le plan
        # cadré sur l'overlay (lisible, au lieu de l'écran entier où l'overlay est petit). Tout premier affichage du
        # plan : en taille réelle (100 %), l'overlay tel qu'il est à l'écran, s'il y tient
        try:
            self._restore_split()
            if self.dlg._ui_get("plan_seen", False) or not self.canvas.show_real_size():
                self.canvas.fit_overlay()
            self.dlg._ui_set("plan_seen", True)
        except RuntimeError:
            pass                            # espace déjà reconstruit

    # -- données
    def _blocks(self):
        return self.dlg.config.get("blocks") or []

    def _block(self, bid):
        return next((b for b in self._blocks() if b.get("id") == bid), None) if bid else None

    def _row_of(self, bid) -> int:
        return next((k for k, b in enumerate(self._blocks()) if b.get("id") == bid), -1) if bid else -1

    @staticmethod
    def _note(b: dict) -> str:
        # Pourquoi un bloc n'est pas sur l'overlay : masqué, jauge ou graphique sans capteur, ou vide
        if not b.get("enabled", True):
            return "hidden"
        if b.get("type") in ("gauge", "graph", "linear") and not (b.get(b["type"]) or {}).get("key"):
            return "nosensor"
        return "slots" if block_slots(b) else "empty"

    def refresh(self):
        # Relit les blocs, les images réelles de l'overlay et ce qui déborde
        if self.canvas._drag is not None:
            return                          # pas pendant un glisser
        self._refresh_n += 1
        host = self.dlg._host()
        shown_ids, images, overflow, outside = set(), {}, set(), set()
        if host is not None:
            shown_ids = {b.get("id") for b, _w in host._shown if b.get("pos")}
            for b, w in host._shown:
                if b.get("id") in shown_ids:
                    try:
                        images[b["id"]] = self._snapshot(w)
                    except RuntimeError:
                        pass    # bloc en cours de reconstruction (déjà détruit) : le plan le dessine sans son image
            try:
                overflow = host.block_overflows()
                outside = host.blocks_outside_frame()
            except Exception:
                log_once("Plan : blocs qui débordent :\n" + traceback.format_exc())
                overflow, outside = set(), set()
            try:
                background = host.background_snapshot()
            except Exception:
                log_once("Plan : fond de l'overlay :\n" + traceback.format_exc())
                background = None
        else:
            background = None
        items = []
        for b in self._blocks():
            shown = b.get("id") in shown_ids
            items.append({"id": b.get("id"), "name": self.dlg._block_short_name(b), "pos": b.get("pos"),
                          "zoom": block_family(b) in ("A", "B"), "fits_content": block_family(b) == "A",
                          "zoom_val": block_zoom(b),
                          "width_handle": block_family(b) == "B",
                          "height_handle": b.get("type") == "sensors",
                          "shown": shown, "note": "" if shown else self._note(b),
                          "layer": b.get("layer"), "locked": bool(b.get("locked"))})
        ids = {x["id"] for x in items}
        self._multi = [i for i in self._multi if i in ids]
        if self._sel not in ids:
            self._sel = self._multi[0] if self._multi else ""
        if self._sel and self._sel not in self._multi:
            self._multi = [self._sel]
        plan = clean_plan(self.dlg.config.get("plan"))
        self._updating = True
        try:
            self.sync_frame_fields(plan)
        finally:
            self._updating = False
        self.canvas.frame_editable = not plan["usb"]
        # Zoom permis au coin du cadre : l'aperçu du geste s'arrête où le relâcher s'arrêtera
        self.canvas.frame_zoom_range = zoom_bounds(self._blocks(), self.dlg.config["window"], plan)
        self.canvas.frame_zoom_origin = zoom_origin(self._blocks(), plan, host_unit(host) or 0.0)
        self.canvas.set_data(items, images, self._sel, set(self._multi),
                             screen=self._screen_info(host, plan["target"], plan["fixed"]), background=background,
                             real_unit=self._host_unit(host))
        if self._refit_view and not self.dlg._live_timer.isActive():
            # La nouvelle taille entière dans la vue, sans ancien cadrage décalé ; une seule fois, quand l'overlay l'a
            # prise (pendant la frappe ou les flèches de L × H, la vue ne saute pas à chaque chiffre)
            self._refit_view = False
            self.canvas.fit_all()
        self.canvas.set_grid(self.grid_cb.isChecked())
        self.canvas.set_grid_step(self.grid_step.value())
        self.canvas.set_bg_locked(bool(self.dlg._ui_get("bg_locked", False)))
        self._on_zoom_changed(self.canvas._zoom)     # la taille d'une case change la taille réelle affichée
        self._overflow_ids = set(overflow)
        self._outside_ids = set(outside)
        self._sync_review_btn()
        self.empty_box.setVisible(not items)
        self._refresh_view(items)
        self._load_props()
        self.dlg._sync_place_fields()       # X / Y du bloc choisi suivent le plan
        self._photo_soon.start()

    # -- la liste à gauche du plan
    def _view_rows(self, items) -> list:
        # [(donnée, texte, couleur, infobulle, œil)] : chaque bloc dans l'ordre de la liste ; œil = (affiché,
        # verrouillé)
        rows = []
        for it, b in zip(items, self._blocks()):
            hidden = not b.get("enabled", True)
            text = f"{BLOCK_ICONS.get(b['type'], '')}  {it['name']}"
            n_slots = block_slots(b)
            if n_slots:
                text += "   ⌖" if n_slots == 1 else f"   ⌖ {n_slots}"
            if it["id"] in self._overflow_ids or it["id"] in self._outside_ids:
                text += "   ⚠"                  # trop petit pour son contenu, ou hors du cadre de l'overlay
            locked = bool(b.get("locked"))
            tip = [tr("tip_ws_item_hidden") if hidden else tr("tip_ws_item_shown"),
                   tr("tip_ws_item_locked" if locked else "tip_ws_item_unlocked"), it["name"]]
            rows.append((it["id"], text, WS_LIST_HIDDEN_COLOR if hidden else TEXT_COLOR, tip, (not hidden, locked)))
        return rows

    def _list_icon(self, eye):
        # Icône d'une ligne de la liste : l'œil (affiché / masqué), puis le cadenas ; toutes de même largeur (noms
        # alignés)
        key = repr(eye)
        ic = self._eye_icons.get(key)
        if ic is None:
            shown, locked = eye if isinstance(eye, tuple) else (eye, None)
            pm = QPixmap(WS_LIST_ICON_W * 2, 32)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            if shown is not None:
                eye_icon(shown, WS_LIST_SHOWN_EYE if shown else WS_LIST_HIDDEN_COLOR).paint(p, QRect(0, 0, 32, 32))
            if locked is not None:
                # Cadenas : bleu ciel si le bloc est verrouillé, gris discret sinon (un clic le change)
                draw_padlock(p, QRectF(38, 5, 20, 22), BLOCK_LOCK_COLOR if locked else "#3E4758")
            p.end()
            ic = QIcon(pm)
            self._eye_icons[key] = ic
        return ic

    def _refresh_view(self, items):
        rows = self._view_rows(items)
        lst = self.blocks_view
        self._view_updating = True
        try:
            if lst.count() != len(rows) or any(lst.item(k).data(Qt.UserRole) != r[0] for k, r in enumerate(rows)):
                lst.clear()
                for data, _t, _c, _tip, _eye in rows:
                    it = QListWidgetItem()
                    it.setData(Qt.UserRole, data)
                    lst.addItem(it)
            for k, (_d, text, color, tip, eye) in enumerate(rows):
                it = lst.item(k)
                if it.text() != text:
                    it.setText(text)
                it.setForeground(QColor(color))
                it.setData(Qt.UserRole + 2, tip)
                if it.data(Qt.UserRole + 1) != repr(eye):
                    it.setData(Qt.UserRole + 1, repr(eye))
                    it.setIcon(self._list_icon(eye))
            self._sync_view_row()
            self._apply_list_width()         # largeur retenue : sa borne dépend de la place du plan
        finally:
            self._view_updating = False

    def _sync_view_row(self):
        # Les lignes choisies suivent les blocs choisis, la ligne courante le bloc principal (aucun bloc : aucune)
        lst = self.blocks_view
        rows = {lst.item(k).data(Qt.UserRole): k for k in range(lst.count())}
        want = rows.get(self._sel, -1) if self._sel else -1
        chosen = {rows[i] for i in self._multi if i in rows}
        have = {lst.row(it) for it in lst.selectedItems()}
        if lst.currentRow() == want and have == chosen:
            return
        old = self._view_updating
        self._view_updating = True
        try:
            lst.setCurrentRow(want, QItemSelectionModel.NoUpdate)          # -1 : aucune ligne courante
            lst.clearSelection()
            for k in chosen:
                lst.item(k).setSelected(True)
        finally:
            self._view_updating = old

    def _on_view_selection(self):
        # Lignes choisies à la souris ou au clavier : ces blocs, le principal sur la ligne courante
        if self._view_updating:
            return
        lst = self.blocks_view
        ids = [it.data(Qt.UserRole) for it in lst.selectedItems()]
        if not ids:
            # Plus aucune ligne choisie (Ctrl + clic sur la dernière, clic dans le vide) : aucun bloc, comme un clic
            # dans le vide du plan ; vu un peu après, une ligne glissée passant un instant sans sélection
            QTimer.singleShot(0, self._view_emptied)
            return
        cur = lst.currentItem()
        prim = cur.data(Qt.UserRole) if cur is not None and cur.isSelected() else ids[0]
        self.set_selection(ids, prim)
        self.canvas.ensure_visible(prim)

    def _view_emptied(self):
        try:
            lst = self.blocks_view
            if self._view_updating or lst.selectedItems() or not self._multi:
                return
        except RuntimeError:
            return                              # réglages reconstruits entre-temps
        self.set_selection([], "")

    def eventFilter(self, obj, e):
        # Un clic sur l'œil d'un bloc (à gauche de sa ligne) l'affiche ou le masque sur l'overlay, un clic sur son
        # cadenas le verrouille ou le déverrouille ; le plan change de taille : une vue cadrée sur l'overlay le
        # reste ; dans la liste, une infobulle selon l'endroit de la ligne (_list_tooltip)
        view = self.blocks_view
        if e.type() == QEvent.ToolTip and view is not None and obj is view.viewport():
            return self._list_tooltip(view, e)
        cv = self.canvas
        if obj is cv and e.type() == QEvent.Resize:
            if cv._framed:
                cv.fit_overlay()
            else:
                cv._clamp_pan()                     # plan plus petit que la vue : il reste centré
                cv.update()
                self._on_zoom_changed(cv._zoom)     # la taille réelle affichée suit la taille de la vue
            self._place_plan_toast()
            return False
        view = self.blocks_view
        if view is not None and obj is view.viewport() and e.type() == QEvent.MouseButtonPress \
                and e.button() == Qt.LeftButton:
            pt = e.position().toPoint()
            it = view.itemAt(pt)
            dx = pt.x() - view.visualItemRect(it).left() if it is not None else -1
            if it is not None and dx < WS_LIST_EYE_W:
                if self.toggle_shown(it.data(Qt.UserRole)):
                    return True
            elif it is not None and WS_LIST_LOCK_X[0] <= dx < WS_LIST_LOCK_X[1]:
                bid = it.data(Qt.UserRole)
                if self._block(bid) is not None:
                    self.toggle_lock([bid])
                    return True
        return super().eventFilter(obj, e)

    def _list_tooltip(self, view, e) -> bool:
        text = self._list_tip_text(view, e.pos())
        if text:
            QToolTip.showText(e.globalPos(), text, view.viewport())
        else:
            QToolTip.hideText()
        return True

    @staticmethod
    def _list_tip_text(view, pt) -> str:
        # Infobulle d'une ligne selon l'endroit : l'œil, le cadenas ; sur le nom, seulement s'il est coupé ;
        # ailleurs : aucune
        it = view.itemAt(pt)
        tips = it.data(Qt.UserRole + 2) if it is not None else None
        if not tips:
            return ""
        r = view.visualItemRect(it)
        dx = pt.x() - r.left()
        if dx < WS_LIST_EYE_W:
            return tips[0]
        if dx < WS_LIST_LOCK_X[1]:
            return tips[1]
        room = view.viewport().width() - r.left() - view.iconSize().width() - WS_LIST_TEXT_PAD
        return it.text() if view.fontMetrics().horizontalAdvance(it.text()) > room else ""

    def toggle_shown(self, bid) -> bool:
        # Affiche / masque un bloc depuis la liste ; False s'il n'y a rien à faire (bloc Boutons, seul accès)
        b = self._block(bid) if bid else None
        if b is None or (b["type"] == "buttons" and not self.dlg._host_has_tray()):
            return False
        self._set_enabled([bid], not b.get("enabled", True))
        return True

    def _on_view_menu(self, pt):
        it = self.blocks_view.itemAt(pt)
        data = it.data(Qt.UserRole) if it is not None else None
        if not data:
            self._context_menu("", self.blocks_view.viewport().mapToGlobal(pt))     # le menu du vide du plan
            return
        if data not in self._multi:
            self.set_selection([data], data)
        self._context_menu(data, self.blocks_view.viewport().mapToGlobal(pt), order=True)

    # -- ordre de la liste (ordre de config["blocks"])
    def reorder(self, ids) -> bool:
        # Nouvel ordre des blocs (identifiants ; ceux qui manquent gardent leur rang relatif, à la fin) ;
        # une étape d'historique ; False si rien ne change. Ce qui attend (frappe, curseur) est appliqué d'abord :
        # l'application refait les blocs (places données par l'overlay, bloc de texte allongé…), lus ensuite
        self.dlg._flush_live()
        blocks = self._blocks()
        by = {b.get("id"): b for b in blocks}
        new = [by[i] for i in ids if i in by]
        new += [b for b in blocks if b not in new]
        if [b.get("id") for b in new] == [b.get("id") for b in blocks]:
            return False
        self.dlg.config["blocks"] = new
        self.dlg._refresh_blocks_list(self._row_of(self._sel))
        self.refresh()
        self._apply()
        return True

    def _layer_order(self, ids, layer: str) -> list:
        # Premier plan : devant tous les autres (couche de devant, en fin de liste) ; arrière-plan : derrière tous
        # (couche de derrière, en tête de liste) ; les blocs visés gardent leur ordre entre eux
        blocks = self._blocks()
        moved = [b for b in blocks if b.get("id") in ids]
        rest = [b for b in blocks if b not in moved]
        return rest + moved if layer == "front" else moved + rest

    def _on_layer_tool(self, layer: str):
        # Premier plan / Arrière-plan de la colonne d'outils : tous les blocs choisis (verrouillés compris)
        _prim, targets = self._targets()
        if targets:
            self.send_to_layer([x["id"] for x in targets], layer)
        self._sync_tools()

    def send_to_layer(self, ids, layer: str) -> bool:
        self.dlg._flush_live()
        new = self._layer_order(ids, layer)
        if new == self._blocks() and all(b.get("layer", "front") == layer for b in new if b.get("id") in ids):
            return False
        for b in new:
            if b.get("id") in ids:
                b["layer"] = layer
        self.dlg.config["blocks"] = new
        self.dlg._refresh_blocks_list(self._row_of(self._sel))
        self.refresh()
        self._apply()
        return True

    def _on_view_reordered(self):
        # Une ligne glissée dans la liste : les blocs prennent l'ordre des lignes
        try:
            lst = self.blocks_view
            ids = [lst.item(k).data(Qt.UserRole) for k in range(lst.count())]
        except RuntimeError:
            return                          # espace déjà reconstruit
        ids = [i for i in ids if i]
        if not self.reorder(ids):
            self.refresh()                  # ordre refusé : la liste reprend celui des blocs

    def _load_props(self):
        # L'inspecteur : rien de choisi (une explication), plusieurs blocs (leurs actions communes), ou un bloc
        n = len(self._multi)
        b = self._block(self._sel) if n <= 1 else None
        self._updating = True
        try:
            self._sync_tools()
            self._sync_fit_button(b, n)
            self.crumb_btn.setVisible(n > 1 or b is not None)
            if n > 1:
                self.name_label.setText(tr("plan_n_selected", n=n))
                self._fill_multi_page()
                self.insp_stack.setCurrentIndex(self._pages["multi"])
            elif b is None:
                # Aucun bloc choisi : « Fenêtre et fond »
                self.name_label.setText("🖥  " + tr("ws_window_item"))
                self.insp_stack.setCurrentIndex(self._pages["window"])
            else:
                self.name_label.setText(f"{BLOCK_ICONS.get(b['type'], '')}  {self.dlg._block_short_name(b)}")
                banner = self.dlg.block_hidden_banner
                if banner is not None:
                    banner.setVisible(not b.get("enabled", True))
                self.insp_stack.setCurrentIndex(self._pages["single"])
        finally:
            self._updating = False
        self.dlg._sync_color_previews()     # aperçus des couleurs de texte : sur le fond du bloc choisi

    def _sync_fit_button(self, b, n: int):
        # « ⤢ Ajuster » (le bloc à son contenu) : pour un seul bloc choisi (plusieurs blocs : leurs boutons sont dans le
        # panneau) ; grisé sinon, et pour un bloc masqué ou verrouillé ; orange quand son contenu ne tient pas
        btn = self.btn_fit_block
        single = n <= 1 and b is not None
        locked = single and bool(b.get("locked"))
        btn.setEnabled(single and bool(b.get("enabled", True)) and bool(b.get("pos")) and not locked)
        zoomed = single and block_family(b) == "A"
        over = single and not zoomed and b.get("id") in self._overflow_ids
        state = "default" if zoomed else over
        if state != self._fit_state:
            # Bloc à zoom : « ↺ Zoom 100 % » ; sinon « Ajuster », orange quand le contenu ne tient plus
            self._fit_state = state
            btn.setText(tr("btn_fit_default") if zoomed else tr("btn_fit_block_over") if over else tr("btn_fit_block"))
            btn.setStyleSheet(TOOL_BTN_STYLE + (" " + TOOL_FIT_OVER_STYLE if over else ""))
        btn.setToolTip(tr("tip_locked_no_fit") if locked else tr("tip_fit_default") if zoomed
                       else tr("tip_fit_block_over") if over else tr("tip_fit_block") if single
                       else tr("tip_fit_block_none"))

    def _fill_multi_page(self):
        # Plusieurs blocs : les actions du clic droit, en boutons
        while self.multi_buttons.count():
            it = self.multi_buttons.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        for a in self._ctx_actions(self._sel):
            if a is None:
                continue
            btn = QPushButton(a[0].split("\t")[0])
            if a[1] is None:
                btn.setEnabled(False)
                btn.setToolTip(self._ctx_tips.get(a[0], ""))
            else:
                btn.clicked.connect(lambda _c=False, f=a[1]: f())
            self.multi_buttons.addWidget(btn)

    # -- choix des blocs (le plan, le bloc courant des éditeurs et l'inspecteur restent d'accord)
    def _push_to_list(self):
        lst = self.dlg.blocks_list
        if lst is None:
            return
        row = self._row_of(self._sel)
        if lst.currentRow() == row:
            return
        self._syncing = True
        try:
            lst.setCurrentRow(row)
        finally:
            self._syncing = False

    def follow_current(self):
        # Le bloc courant des éditeurs a changé ailleurs (ajout, Défaire, réouverture) : le plan le montre
        if self._syncing:
            return
        _row, b = self.dlg._current_block()
        bid = b.get("id") if b else ""
        if bid == self._sel:
            return
        self._sel = bid
        self._multi = [bid] if bid else []
        self.canvas.set_selection(self._multi, bid)
        self._sync_view_row()
        self._load_props()

    def _select(self, bid):
        self.set_selection([bid] if bid else [], bid)

    def set_selection(self, ids, primary=""):
        self._multi = [b.get("id") for b in self._blocks() if b.get("id") in set(ids)]
        self._sel = primary if primary in self._multi else (self._multi[0] if self._multi else "")
        self.canvas.set_selection(self._multi, self._sel)
        self._push_to_list()
        self._sync_view_row()
        self._load_props()

    def _on_canvas_selection(self, primary, ids):
        self._multi = list(ids)
        self._sel = primary
        self._push_to_list()
        self._sync_view_row()
        self._load_props()

    def after_add(self, bid):
        # Bloc ajouté : choisi, éclair sarcelle sur le plan, onglet Contenu ouvert
        self.show_block(bid)

    def _build_plan_toast(self) -> QFrame:
        # Message du bas du plan (blocs verrouillés restés en place), quelques secondes
        box = QFrame(self.canvas)
        box.setObjectName("planToast")
        box.setMaximumWidth(PLAN_TOAST_MAX_W)
        h = QHBoxLayout(box)
        h.setContentsMargins(10, 7, 10, 7)
        self.plan_toast_text = QLabel("")
        self.plan_toast_text.setWordWrap(True)
        h.addWidget(self.plan_toast_text, 1)
        self._plan_toast_timer = QTimer(box)
        self._plan_toast_timer.setSingleShot(True)
        self._plan_toast_timer.timeout.connect(box.hide)
        box.hide()
        return box

    def _on_tips_toggled(self, on: bool):
        # « 💬 Bulles d'aide » : décochée, plus d'infobulle dans l'onglet ; recochée, elles reviennent
        self.dlg._ui_set("tips_off", not on)
        self._sync_tips_filter()
        if not on:
            QToolTip.hideText()

    def _sync_tips_filter(self):
        app = QApplication.instance()
        if self.dlg._ui_get("tips_off", False):
            app.installEventFilter(self._tips_filter)
        else:
            app.removeEventFilter(self._tips_filter)

    def _place_plan_toast(self):
        # En bas à gauche du plan, au-dessus de la boîte du zoom ; jamais plus large que le plan
        box = self.plan_toast
        if box is None or not box.isVisible():
            return
        cv = self.canvas
        w = max(120, min(PLAN_TOAST_MAX_W, cv.width() - 16))
        box.setFixedWidth(w)
        box.adjustSize()
        box.move(8, max(0, cv.height() - box.height() - 6))

    def _refresh_images(self):
        # Seules les photos des blocs affichés sont reprises (rien n'est reconstruit) : léger, fait chaque seconde
        try:
            cv = self.canvas
            if cv is None or not self.isVisible() or cv._drag is not None:
                return
            host = self.dlg._host()
            if host is None:
                return
            images = dict(cv._images)
            for b, w in host._shown:
                if b.get("pos") and b.get("id"):
                    try:
                        images[b["id"]] = self._snapshot(w)
                    except RuntimeError:
                        pass    # bloc en cours de reconstruction : l'ancienne photo reste jusqu'à la suivante
            cv._images = images
            cv.update()
        except RuntimeError:
            pass                            # espace déjà reconstruit (Défaire, langue)

    @staticmethod
    def _snapshot(w) -> QPixmap:
        # Image du bloc sur fond transparent, comme sur l'overlay : grab() remplirait le fond avec la couleur de
        # fenêtre du thème (un gris qui n'existe pas sur l'overlay)
        dpr = w.devicePixelRatioF()
        pm = QPixmap(QSize(max(1, round(w.width() * dpr)), max(1, round(w.height() * dpr))))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        w.render(pm, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
        return pm

    def review_blocks(self) -> list:
        # [(id, nom, raison)] des blocs à revoir, dans l'ordre de la liste : trop petits pour leur contenu, ou avec
        # un emplacement à remplir
        out = []
        over = self._overflow_ids
        outside = self._outside_ids
        for b in self._blocks():
            why = []
            if b.get("id") in over:
                why.append(tr("ws_review_small"))
            if b.get("id") in outside:
                why.append(tr("ws_review_outside"))
            if block_slots(b):
                why.append(tr("ws_review_slots"))
            if why:
                out.append((b.get("id"), self.dlg._block_short_name(b), " · ".join(why)))
        return out

    def _sync_review_btn(self):
        # « ⚠ N blocs à revoir ▾ » et son menu, refaits seulement quand la liste change
        probs = self.review_blocks()
        key = repr(probs)
        if key == self._review_key:
            return
        self._review_key = key
        btn = self.btn_review
        old = btn.menu()
        if not probs:
            btn.setMenu(None)
            btn.hide()
        else:
            n = len(probs)
            btn.setText("⚠  " + (tr("ws_review_one") if n == 1 else tr("ws_review_n", n=n)) + "  ▾")
            m = QMenu(btn)
            m.setStyleSheet(MENU_STYLE)
            for bid, name, why in probs:
                act = m.addAction(f"{name}  —  {why}")
                act.triggered.connect(lambda _c=False, i=bid: self.show_block(i))
            btn.setMenu(m)
            btn.show()
        if old is not None:
            old.deleteLater()

    def show_block(self, bid):
        # Bloc à régler (ajouté, ou choisi par le clic droit sur l'overlay) : choisi, éclair sarcelle sur le plan,
        # onglet Contenu ouvert
        if not bid or self._block(bid) is None:
            return
        self.set_selection([bid], bid)
        self.dlg.block_sections["content"].set_open(True)
        self.canvas.flash(bid)
        QTimer.singleShot(150, lambda: self._ensure_visible_later(bid))

    def _ensure_visible_later(self, bid):
        try:
            self.canvas.ensure_visible(bid)
        except RuntimeError:
            pass                            # espace déjà reconstruit

    def _apply(self, delay: int = 0):
        # Le plan est relu après l'application ; s'il l'a déjà été entre-temps (l'application en direct le relit),
        # pas une seconde fois
        self.dlg._schedule_live_apply(delay)
        n = self._refresh_n
        QTimer.singleShot(60, self, lambda: self._refresh_later(n))

    def _refresh_later(self, n: int | None = None):
        try:
            if self.isVisible() and (n is None or self._refresh_n == n):
                self.refresh()
        except RuntimeError:
            pass                            # espace déjà reconstruit (Défaire, langue)

    def _on_moved_many(self, places, arranged: bool = False):
        # Un ou plusieurs blocs déplacés ensemble : une seule étape d'historique. Poignée d'un groupe de blocs :
        # tous grandissent ensemble, le zoom des blocs à zoom suit. Aligner / Même taille (arranged) : un bloc qui
        # suit son contenu (« A ») change de zoom, un bloc de capteurs ou un texte (« B ») de taille seulement
        group_f = self.canvas.group_factor
        size_only = arranged or self.canvas.width_only
        for b in self._blocks():
            if b.get("id") in places:
                new = clean_pos(places[b["id"]])
                old = b.get("pos")
                if group_f:
                    b["zoom"] = clamp_zoom(block_zoom(b) * group_f)
                elif ((block_family(b) == "A" or (block_family(b) == "B" and not size_only))
                      and old and new and new[:2] == old[:2] and old[2] > 0 and old[3] > 0
                        and (abs(new[2] - old[2]) > 1e-6 or abs(new[3] - old[3]) > 1e-6)):
                    # Poignée (ou Maj + flèches) d'un bloc à zoom : son zoom suit ; sa taille viendra de son contenu
                    f = new[2] / old[2] if abs(new[2] - old[2]) > 1e-6 else new[3] / old[3]
                    b["zoom"] = clamp_zoom(block_zoom(b) * f)
                note_user_height(b, new)        # bloc de texte rapetissé exprès : il garde sa hauteur
                b["pos"] = new
        # Flèche maintenue sur le plan : les répétitions font une seule étape d'historique, après la dernière
        self._apply(KEY_REPEAT_APPLY_MS if self.canvas.key_repeat else 0)

    # -- clic droit sur un bloc : masquer / afficher, ajuster, supprimer (tous les blocs choisis)
    def _ctx_actions(self, bid):
        # [(texte, fonction)] du menu ; None = séparateur
        ids = self._multi if bid in self._multi else [bid]
        targets = [b for b in (self._block(i) for i in ids) if b is not None]
        b = self._block(bid)
        if b is None:
            return []
        n = len(targets)
        acts = []
        if b.get("enabled", True):
            can_hide = [x for x in targets if not (x["type"] == "buttons" and not self.dlg._host_has_tray())]
            if can_hide:
                acts.append((tr("plan_ctx_hide") if len(can_hide) == 1 else tr("plan_ctx_hide_n", n=len(can_hide)),
                             lambda: self._set_enabled([x["id"] for x in can_hide], False)))
        else:
            acts.append((tr("plan_ctx_show") if n == 1 else tr("plan_ctx_show_n", n=n),
                         lambda: self._set_enabled([x["id"] for x in targets], True)))
        fit_ids = [x["id"] for x in targets if x.get("enabled", True) and x.get("pos") and not x.get("locked")]
        if fit_ids:
            if all(block_family(self._block(i) or {}) == "A" for i in fit_ids):
                label = tr("btn_fit_default") if len(fit_ids) == 1 else tr("plan_ctx_default_n", n=len(fit_ids))
            else:
                label = tr("plan_ctx_fit") if len(fit_ids) == 1 else tr("plan_ctx_fit_n", n=len(fit_ids))
            acts.append((label, lambda: self.fit_blocks(fit_ids)))
        # Dupliquer : grisé (avec la raison en infobulle) quand la limite du type est atteinte pour tous les blocs
        self._ctx_tips = {}
        dup_ok, dup_full = self._duplicable(targets)
        if dup_ok or dup_full:
            k = len(dup_ok) or len(dup_full)
            text = tr("plan_ctx_duplicate") if k == 1 else tr("plan_ctx_duplicate_n", n=k)
            text += "\t" + tr("key_duplicate")
            if dup_ok:
                acts.append((text, lambda: self.duplicate_blocks([x["id"] for x in dup_ok])))
            else:
                acts.append((text, None))
                self._ctx_tips[text] = self._dup_full_tip(dup_full[0]["type"])
        if targets:
            # Premier plan / arrière-plan : grisés quand les blocs y sont déjà
            tids = [x["id"] for x in targets]
            acts.append(None)
            for layer, key in (("front", "plan_ctx_front"), ("back", "plan_ctx_back")):
                done = self._layer_order(tids, layer) == self._blocks() and all(
                    x.get("layer", "front") == layer for x in targets)
                acts.append((tr(key), None if done else (lambda lay=layer: self.send_to_layer(tids, lay))))
            acts.append(None)
            all_locked = all(x.get("locked") for x in targets)
            lock_text = ((tr("plan_ctx_unlock") if n == 1 else tr("plan_ctx_unlock_n", n=n)) if all_locked else
                         (tr("plan_ctx_lock") if n == 1 else tr("plan_ctx_lock_n", n=n)))
            acts.append((lock_text + "\t" + tr("key_lock"), lambda: self.toggle_lock([x["id"] for x in targets])))
            acts.extend(self._style_actions(bid, [x["id"] for x in targets]))
            acts.append(None)
            unlocked = [x for x in targets if not x.get("locked")]
            text = tr("btn_delete") if len(unlocked) <= 1 else tr("plan_ctx_delete_n", n=len(unlocked))
            if unlocked:
                acts.append((text, lambda: self._delete([x["id"] for x in unlocked])))
            else:
                acts.append((text, None))
                self._ctx_tips[text] = tr("tip_locked_no_delete")
        return acts

    def _style_actions(self, bid, ids) -> list:
        # Copier le style du bloc visé ; coller le cadre et le fond (tout bloc), tout l'aspect (même type)
        clip = _STYLE_CLIP["block"]
        acts = [(tr("style_copy") + "\t" + tr("key_copy_style"), lambda: self.copy_style(bid))]
        frame_text = tr("style_paste_frame") + "\t" + tr("key_paste_frame")
        all_text = tr("style_paste_all")
        if clip is None:
            acts += [(frame_text, None), (all_text, None)]
            self._ctx_tips[frame_text] = self._ctx_tips[all_text] = tr("tip_style_nothing")
            return acts
        acts.append((frame_text, lambda: self.paste_style(ids, False)))
        same = [i for i in ids if (self._block(i) or {}).get("type") == clip["type"]]
        if same:
            acts.append((all_text, lambda: self.paste_style(ids, True)))
        else:
            acts.append((all_text, None))
            self._ctx_tips[all_text] = tr("tip_style_other_type", name=self.dlg._block_short_name(clip))
        return acts

    def _show_style_menu(self):
        menu = QMenu(self)
        menu.setStyleSheet(MENU_STYLE)
        menu.setToolTipsVisible(True)
        self._ctx_tips = {}
        clip = _STYLE_CLIP["block"]
        head = menu.addAction(tr("style_head", name=self.dlg._block_short_name(clip)) if clip
                              else tr("style_head_none"))
        head.setEnabled(False)
        menu.addSeparator()
        for a in self._style_actions(self._sel, list(self._multi)):
            act = menu.addAction(a[0])
            if a[1] is None:
                act.setEnabled(False)
                act.setToolTip(self._ctx_tips.get(a[0], ""))
            else:
                act.triggered.connect(lambda _c=False, f=a[1]: f())
        btn = self.bb_style
        try:
            menu.exec(btn.mapToGlobal(QPoint(0, btn.height())))
        finally:
            menu.deleteLater()

    # -- verrou d'un bloc : ni glissé, ni redimensionné, ni supprimé ; contenu et style réglables, masquer permis
    def toggle_lock(self, ids):
        # Tous verrouillés : on les déverrouille ; sinon on les verrouille tous (une seule étape d'historique)
        self.dlg._flush_live()              # une frappe en attente est une étape à elle
        targets = [b for b in (self._block(i) for i in ids) if b is not None]
        if not targets:
            return
        on = not all(b.get("locked") for b in targets)
        for b in targets:
            if on:
                b["locked"] = True
            else:
                b.pop("locked", None)
        self.dlg._refresh_blocks_list(self._row_of(self._sel))
        self._apply()

    def set_all_locked(self, on: bool):
        for b in self._blocks():
            if on:
                b["locked"] = True
            else:
                b.pop("locked", None)
        self.dlg._refresh_blocks_list(self._row_of(self._sel))
        self._apply()

    def show_lock_toast(self, n: int):
        # Sélection avec des blocs verrouillés : ils sont restés en place (n = 0 : rien n'a bougé)
        self.plan_toast.setStyleSheet(f"QFrame#planToast {{ background-color: #0E2230; border: 1px solid "
                                      f"{BLOCK_LOCK_COLOR}; border-radius: 6px; }} QLabel {{ color: #E0F2FE;"
                                      " background: transparent; }")
        self.plan_toast_text.setText(tr("toast_locked_none") if n == 0 else tr("toast_locked_n", n=n))
        self.plan_toast.show()
        self._place_plan_toast()
        self.plan_toast.raise_()
        self._plan_toast_timer.start(PLAN_TOAST_MS)

    # -- copier / coller le style
    def copy_style(self, bid):
        b = self._block(bid)
        if b is not None:
            _STYLE_CLIP["block"] = copy.deepcopy(b)
            self._sync_tools()

    def paste_style(self, ids, everything: bool):
        # Le cadre et le fond (block["style"]) sur tous les blocs ; « tout l'aspect » : en plus, le style du contenu,
        # entre blocs du même type. Une seule étape d'historique
        src = _STYLE_CLIP["block"]
        if src is None:
            return
        self.dlg._flush_live()
        changed = False
        for b in (self._block(i) for i in ids):
            if b is None:
                continue
            st = copy.deepcopy(src.get("style") or {})
            if "image" in (src.get("type"), b.get("type")):
                # Bloc image : son image est son contenu (ni copiée, ni remplacée)
                for k in _IMAGE_KEYS:
                    st[k] = (b.get("style") or {}).get(k, DEFAULT_BLOCK_STYLE[k])
            b["style"] = st
            if everything and b.get("type") == src.get("type"):
                self._paste_content_look(src, b)
            changed = True
        if changed:
            # Horloge et date : leurs champs relus, sinon l'application en direct remettrait leurs anciens réglages
            for kind in {b.get("type") for b in (self._block(i) for i in ids) if b} & {"clock", "date"}:
                self.dlg._load_dt_editor(kind)
            self.dlg._refresh_blocks_list(self._row_of(self._sel))
            self._apply()

    @staticmethod
    def _paste_content_look(src: dict, b: dict):
        t = b.get("type")
        if t == "sensors":
            # Ligne par ligne : la 1re ligne prend le style de la 1re ligne copiée, la 2e de la 2e… ; les lignes en
            # plus prennent celui de la dernière ligne copiée (un bloc copié sans capteur ne change rien)
            looks = [it.get("style") if isinstance(it.get("style"), dict) else None
                     for it in src.get("items") or [] if it.get("key") != "__spacer__"]
            lines = [it for it in b.get("items") or [] if it.get("key") != "__spacer__"]
            for k, it in enumerate(lines if looks else []):
                st = looks[min(k, len(looks) - 1)]
                if st is None:
                    it.pop("style", None)
                else:
                    it["style"] = dict(st)
            for k in ("rows", "valign"):         # « Lignes » et « Position verticale »
                if k in src:
                    b[k] = src[k]
        elif t in ("gauge", "graph", "linear"):
            s, d = src.get(t) or {}, b.setdefault(t, {})
            for k, v in s.items():
                if k not in _PANEL_NOT_COPIED:
                    d[k] = copy.deepcopy(v)
        elif t == "text":
            s, d = src.get("text") or {}, b.setdefault("text", {})
            for k, v in s.items():
                if k not in ("text", "user_height"):
                    d[k] = v
        elif t in ("clock", "date"):
            b[t] = dict(src.get(t) or {})
            if "align" in src:
                b["align"] = src["align"]
        elif t == "buttons":
            for k in ("vertical", "hover", "corner"):
                if k in src:
                    b[k] = src[k]

    def _build_ctx_menu(self, bid, order: bool = False) -> QMenu:
        # order : menu de la liste, avec « Tout verrouiller » et « Tout déverrouiller »
        menu = QMenu(self)
        menu.setStyleSheet(MENU_STYLE)
        menu.setToolTipsVisible(True)
        # Défaire / Refaire en tête, lancés après la fermeture du menu (Défaire peut refaire la fenêtre des réglages)
        d = self.dlg
        for key, btn, f in (("btn_undo", d.btn_undo, d._undo_click), ("btn_redo", d.btn_redo, d._redo_click)):
            act = menu.addAction(tr(key))
            act.setEnabled(btn is not None and btn.isEnabled())
            act.triggered.connect(lambda _c=False, f=f: QTimer.singleShot(0, f))
        menu.addSeparator()
        acts = self._ctx_actions(bid) if bid else [] if order else self._empty_ctx_actions(menu)
        if order and self._block(bid) is not None:
            acts = acts + [
                None, (tr("ws_lock_all"), lambda: self.set_all_locked(True)),
                (tr("ws_unlock_all"), lambda: self.set_all_locked(False))]
        for a in acts:
            if a is None:
                menu.addSeparator()
            else:
                act = menu.addAction(a[0])
                if a[1] is None:
                    act.setEnabled(False)
                    act.setToolTip(self._ctx_tips.get(a[0], ""))
                else:
                    act.triggered.connect(lambda _c=False, f=a[1]: f())
        if bid and not order and bid in self._multi and len(self._multi) >= 2:
            # Plusieurs blocs choisis : Aligner (et Espacer, à partir de trois), comme dans la colonne d'outils
            menu.addSeparator()
            for space, key in ((False, "bb_align"), (True, "bb_space")):
                if space and len(self._multi) < 3:
                    continue
                sub = self._build_arrange_menu(space)
                sub.setParent(menu, sub.windowFlags())      # détruit avec le menu
                sub.setTitle(tr(key))
                menu.addMenu(sub)
        return menu

    def _empty_ctx_actions(self, menu: QMenu) -> list:
        # Clic droit hors des blocs : ce qui agit sur l'overlay et sur le plan (Fenêtre et fond, ajouter un bloc,
        # cadrer l'overlay ; avec une taille de plan, voir tout le plan)
        menu.addAction("⚙  " + tr("btn_window") + "…").triggered.connect(lambda _c=False: self._show_window_page())
        if self.canvas._bg_image_cells() is not None:
            # Fond verrouillé : un clic ou un rectangle de sélection sur l'image ne la prend plus
            lock = menu.addAction("🔒  " + tr("plan_ctx_bg_lock"))
            lock.setCheckable(True)
            lock.setChecked(self.canvas._bg_locked)
            lock.setToolTip(tr("tip_plan_bg_lock"))
            lock.toggled.connect(self._on_bg_lock)
        menu.addSeparator()
        add = menu.addMenu("+  " + tr("btn_ws_add"))
        add.setStyleSheet(MENU_STYLE)
        for a in self.dlg.block_add_menu.actions():
            add.addAction(a)
        menu.addSeparator()
        return [("⌖  " + tr("btn_fit_overlay"), self.canvas.fit_overlay)] + \
            ([("⤢  " + tr("btn_fit_view"), self.canvas.fit_all)]
             if clean_plan(self.dlg.config.get("plan"))["target"] is not None else [])

    def _context_menu(self, bid, gpos, order: bool = False):
        menu = self._build_ctx_menu(bid, order)
        try:
            if menu.actions():                  # aucune action : pas de menu
                menu.exec(gpos)
        finally:
            menu.deleteLater()              # un menu par clic droit : détruit après usage

    def _set_enabled(self, ids, on: bool):
        # Masquer / afficher sur l'overlay (le contenu du bloc est gardé)
        self.dlg._flush_live()              # une frappe en attente est une étape à elle
        for b in self._blocks():
            if b.get("id") in ids:
                b["enabled"] = bool(on)
        self.dlg._sync_block_checkboxes()       # la liste garde ses lignes : seules les cases changent
        self._apply()

    def _on_show_toggled(self, on):
        # « Affiché » / « Masqué » de la colonne d'outils : tous les blocs choisis (le bloc Boutons reste affiché sans
        # icône près de l'horloge Windows)
        if self._updating:
            return
        _prim, targets = self._targets()
        keep = not self.dlg._host_has_tray()
        ids = [x["id"] for x in targets if bool(x.get("enabled", True)) != bool(on)
               and (on or not (keep and x["type"] == "buttons"))]
        if ids:
            self._set_enabled(ids, on)

    def _delete(self, ids):
        # Supprimer (Défaire le remet)
        locked = {i for i in ids if (self._block(i) or {}).get("locked")}
        ids = {i for i in ids if self._block(i) is not None} - locked
        if not ids:
            if locked:
                self.show_lock_toast(0)
            return
        self.dlg.config["blocks"] = [b for b in self._blocks() if b.get("id") not in ids]
        self._multi = [i for i in self._multi if i not in ids]
        if self._sel in ids:
            self._sel = self._multi[0] if self._multi else ""
        self.canvas.set_selection(self._multi, self._sel)
        self.dlg._refresh_blocks_list(self._row_of(self._sel))
        self._load_props()
        self._apply()
        if locked:
            self.show_lock_toast(len(locked))

    def _delete_selection(self):
        # Touche Suppr sur le plan ou dans la liste
        self._delete(list(self._multi))

    # -- dupliquer (clic droit, Ctrl + D) : blocs de capteurs, jauges, graphiques, jauges linéaires, textes, images
    def _duplicable(self, targets) -> tuple:
        # (blocs qu'on peut dupliquer, blocs refusés parce que la limite de leur type est atteinte)
        room = {t: n - sum(1 for b in self._blocks() if b.get("type") == t) for t, n in BLOCK_LIMITS.items()}
        ok, full = [], []
        for b in targets:
            t = b.get("type")
            if t not in DUPLICABLE_BLOCK_TYPES:
                continue
            if t in room:
                if room[t] <= 0:
                    full.append(b)
                    continue
                room[t] -= 1
            ok.append(b)
        return ok, full

    def _dup_full_tip(self, btype: str) -> str:
        return tr("tip_dup_full_" + btype, n=BLOCK_LIMITS.get(btype, 0))

    def _copy_title(self, title: str, limit: int) -> str:
        # « GPU » → « GPU (copie) », puis « GPU (copie 2) »… : le premier titre libre parmi tous les blocs
        if not title:
            return ""
        word = tr("block_copy_word")
        base = re.sub(r"\s*\(" + re.escape(word) + r"(?:\s+\d+)?\)$", "", title).strip() or title
        taken = set()
        for b in self._blocks():
            taken.add(b.get("title") or "")
            g = b.get(b.get("type")) if b.get("type") in ("gauge", "graph", "linear") else None
            if isinstance(g, dict):
                taken.add((g.get("display") or {}).get("name") or "")
        n = 1
        while True:
            suffix = f" ({word})" if n == 1 else f" ({word} {n})"
            cand = base[:max(1, limit - len(suffix))].rstrip() + suffix
            if cand not in taken:
                return cand
            n += 1

    def duplicate_blocks(self, ids) -> list:
        # Copie de chaque bloc (contenu et style), décalée d'une case vers la droite et le bas, juste après l'original
        # dans la liste ; les copies deviennent la sélection ; une seule étape d'historique. Renvoie les identifiants
        # des copies.
        self.dlg._flush_live()
        wanted = set(ids or [])
        ok, _full = self._duplicable([b for b in self._blocks() if b.get("id") in wanted])
        if not ok:
            return []
        blocks = self.dlg.config["blocks"]
        copies = []
        for b in ok:
            nb = copy.deepcopy(b)
            nb["id"] = ""
            nb.pop("locked", None)          # la copie se pose ailleurs : on veut pouvoir la déplacer
            if nb["type"] == "sensors":
                nb["title"] = self._copy_title(nb.get("title") or "", BLOCK_TITLE_MAX)
            elif nb["type"] in ("gauge", "graph", "linear"):
                disp = (nb.get(nb["type"]) or {}).get("display")
                if isinstance(disp, dict) and disp.get("name"):
                    disp["name"] = self._copy_title(disp["name"], DISPLAY_NAME_MAX)
            if b.get("pos"):
                # La copie, décalée d'une case vers la droite et le bas (elle peut chevaucher)
                p0 = b["pos"]
                nb["pos"] = clean_pos([p0[0] + 1, p0[1] + 1, p0[2], p0[3]])
            # Juste après l'original dans la liste : elle passe devant lui
            at = next(i for i, x in enumerate(blocks) if x is b) + 1
            blocks.insert(at, nb)
            copies.append(nb)
        self.dlg.config["blocks"] = _number_blocks(blocks)
        new_ids = [nb["id"] for nb in copies]
        self.dlg._refresh_blocks_list(self._row_of(new_ids[0]))
        self.set_selection(new_ids, new_ids[0])
        self.canvas.flash(new_ids[0])
        self._apply()
        return new_ids

    @staticmethod
    def _screen_info(host, target, fixed: bool = False):
        # La taille donnée au cadre de l'overlay, avec la taille d'une case sur l'overlay ; cadre qui suit ses blocs
        # ou sans overlay : rien
        unit = BlocksWorkspace._host_unit(host) if target else None
        if not unit:
            return None
        return {"w": int(target[0]), "h": int(target[1]), "unit": unit, "fixed": bool(fixed)}

    @staticmethod
    def _host_unit(host):
        # Taille d'une case sur l'overlay, en pixels (zoom du plan en taille réelle) ; sans overlay : None
        return host_unit(host)

    def sync_frame_fields(self, plan):
        # Champs L × H (la vraie taille de l'overlay) et boutons du cadre ; écran USB : sa taille, rien à régler
        old = self._updating
        self._updating = True
        try:
            self._sync_size_fields(plan["target"], not plan["usb"])
            for b in (self.dlg.btn_frame_blocks, self.dlg.btn_frame_image):
                b.setVisible(not plan["usb"])
            self.dlg.btn_frame_blocks.setEnabled(plan["target"] is not None)
            self.dlg.btn_frame_image.setEnabled(bool(image_pixel_size(getattr(self.dlg, "bg_image", "") or "")))
            warn = getattr(self.dlg, "_update_fixed_warn", None)
            if warn is not None:
                QTimer.singleShot(0, warn)      # ligne rouge à jour à l'ouverture et après Défaire
        finally:
            self._updating = old

    def frame_to_blocks(self):
        # « Cadre aux blocs » : le cadre suit de nouveau ses blocs
        plan = clean_plan(self.dlg.config.get("plan"))
        if plan["usb"] or plan["target"] is None:
            return
        plan.update(target=None)
        self.dlg.config["plan"] = clean_plan(plan)
        shift = settle_blocks_origin(self.dlg.config.get("blocks") or [])     # la même marge aux quatre côtés
        host = self.dlg._host()
        unit = self._host_unit(host)
        if shift is not None and unit:
            # L'image de fond et la fenêtre suivent les blocs : à l'écran, rien ne bouge, seule la marge vide part
            sx, sy = int(round(shift[0] * unit)), int(round(shift[1] * unit))
            d = self.dlg
            d.img_x_slider.setValue(d.img_x_slider.value() - sx)
            d.img_y_slider.setValue(d.img_y_slider.value() - sy)
            host.move(host.x() + sx, host.y() + sy)
            self.dlg._pending_win_shift = (sx, sy)      # Défaire remet la fenêtre où elle était
        self._refit_view = True
        self._apply()

    def frame_to_image(self):
        # « Cadre à l'image de fond » : le cadre prend la taille de l'image (ses pixels × son zoom), posée au coin
        plan = clean_plan(self.dlg.config.get("plan"))
        size = image_pixel_size(getattr(self.dlg, "bg_image", "") or "")
        if plan["usb"] or not size:
            return
        z = self.dlg.img_zoom_slider.value() / 100
        self.dlg.img_x_slider.setValue(0)
        self.dlg.img_y_slider.setValue(0)
        plan.update(target=[int(round(size[0] * z)), int(round(size[1] * z))])
        self.dlg.config["plan"] = clean_plan(plan)
        self._refit_view = True
        self._apply()

    def _sync_size_fields(self, target, editable: bool):
        # Champs L × H : toujours la vraie taille de l'overlay ; y écrire fixe la taille (pas pour l'écran USB). Une
        # taille fixe est montrée telle que demandée : l'overlay la prend un peu plus tard (après la pause de frappe),
        # et sa taille d'avant écrite dans le champ effacerait la frappe ou les flèches en cours. Un champ qui a déjà
        # la valeur n'est pas réécrit (sa frappe en cours est gardée)
        host = self.dlg._host()
        if host is not None and editable and target is None:
            target = [host.width(), host.height()]
        for sp, v in ((self.dlg.plan_w_spin, target[0] if target else None),
                      (self.dlg.plan_h_spin, target[1] if target else None)):
            sp.blockSignals(True)
            try:
                if v is None:
                    # Vide : la valeur sous le minimum affiche le texte spécial (un espace)
                    sp.setSpecialValueText(" ")
                    sp.setMinimum(PLAN_TARGET_MIN - 1)
                    sp.setValue(PLAN_TARGET_MIN - 1)
                else:
                    sp.setSpecialValueText("")
                    sp.setMinimum(PLAN_TARGET_MIN)
                    if sp.value() != int(v):
                        sp.setValue(int(v))
                sp.setEnabled(editable)
            finally:
                sp.blockSignals(False)

    def _on_frame_zoom(self, f: float):
        # Coin du cadre : tout l'overlay zoomé (la même fonction que sur l'overlay du bureau) ; une étape
        d = self.dlg
        d._flush_live()
        plan = clean_plan(d.config.get("plan"))
        if plan["usb"]:
            return
        win = d.config["window"]
        zoom_layout(d.config.get("blocks") or [], plan, win, f, host_unit(d._host()) or 0.0)
        d.config["plan"] = clean_plan(plan)
        self._sync_image_sliders(win)
        self._refit_view = True
        self._apply()

    def _on_frame_size(self, size):
        # Bord du cadre : l'overlay prend cette taille, rien d'autre ne bouge ni ne grandit
        self.dlg._flush_live()              # une frappe en attente est une étape à elle
        plan = clean_plan(self.dlg.config.get("plan"))
        if plan["usb"]:
            return
        plan.update(target=list(size))
        self.dlg.config["plan"] = clean_plan(plan)
        self._apply()

    def _sync_image_sliders(self, win: dict):
        # Curseurs de l'image de fond remis aux valeurs de la config (sans renvoyer de changement)
        d = self.dlg
        for sl, k, dflt in ((d.img_zoom_slider, "bg_image_zoom", 100), (d.img_x_slider, "bg_image_x", 0),
                            (d.img_y_slider, "bg_image_y", 0)):
            sl.blockSignals(True)
            try:
                sl.setValue(int(win.get(k, dflt)))
            finally:
                sl.blockSignals(False)
        d.img_zoom_label.setText(f"{d.img_zoom_slider.value()} %")
        d.img_x_label.setText(f"{d.img_x_slider.value()} px")
        d.img_y_label.setText(f"{d.img_y_slider.value()} px")

    def _on_bg_image_dragged(self, change: dict):
        # Image de fond glissée ou zoomée sur le plan : ses curseurs suivent (ils envoient le changement)
        d = self.dlg
        if "f" in change:
            z = d.img_zoom_slider.value()
            d.img_zoom_slider.setValue(max(d.img_zoom_slider.minimum(),
                                           min(d.img_zoom_slider.maximum(), int(round(z * change["f"])))))
        else:
            d.img_x_slider.setValue(d.img_x_slider.value() + int(round(change["dx"])))
            d.img_y_slider.setValue(d.img_y_slider.value() + int(round(change["dy"])))
        d._schedule_live_apply(0)

    def _on_target_size(self):
        # Champs L × H : le cadre prend cette taille pendant la frappe ; enregistré après une courte pause (une
        # seule étape d'historique pour un nombre tapé)
        if self._updating or not self.dlg.plan_w_spin.isEnabled():
            return
        size = [self.dlg.plan_w_spin.value(), self.dlg.plan_h_spin.value()]
        self.dlg.config["plan"] = clean_plan({"target": size})
        self._refit_view = True
        self._apply(TYPING_APPLY_MS)

    def fit_block(self, bid, apply: bool = True, flush: bool = True):
        # « Ajuster à son contenu » : la taille naturelle du bloc, son coin gardé ; les blocs posés dessous descendent
        host = self.dlg._host()
        if host is None or bid is None:
            return
        # Ce qui attend d'être appliqué part d'abord ; le bloc est relu ensuite (la config du dialogue a pu être
        # recopiée : sinon la nouvelle taille irait dans une ancienne copie et serait perdue)
        if flush:
            self.dlg._flush_live()
        if not (self._block(bid) or {}).get("pos") or (self._block(bid) or {}).get("locked"):
            return
        b0 = self._block(bid)
        if block_family(b0) == "A":
            # « Taille par défaut » d'un bloc à zoom : 100 % ; sa taille vient de son contenu
            b0["zoom"] = 100
            if apply:
                self._apply()
            return
        size = host.fit_block_to_content(bid)
        host._render_content()
        b = self._block(bid)                # relu après la mesure et le dessin de l'overlay, pour la même raison
        if not size or b is None or not b.get("pos"):
            return
        fit_block_pos(self._blocks(), b, size)
        if apply:
            self._apply()

    def fit_blocks(self, ids):
        # Ajuster plusieurs blocs : une seule étape d'historique (ce qui attendait part avant, une seule fois) et une
        # seule mesure pour tous (la taille naturelle d'un bloc ne dépend pas de la place des autres)
        self.dlg._flush_live()
        host = self.dlg._host()
        if host is None:
            return
        todo = []
        for bid in ids:
            b = self._block(bid)
            if not b or not b.get("pos") or b.get("locked"):
                continue
            if block_family(b) == "A":
                b["zoom"] = 100             # taille par défaut d'un bloc à zoom : 100 %
            else:
                todo.append(bid)
        if todo:
            sizes = host.measure_blocks()           # tous les blocs d'une seule mesure
            host._structure_dirty = True
            host._render_content()
            for bid in todo:                # relus après la mesure et le dessin de l'overlay (config recopiée)
                b, size = self._block(bid), sizes.get(bid)
                if size and b is not None and b.get("pos"):
                    fit_block_pos(self._blocks(), b, size)
        self._apply()
