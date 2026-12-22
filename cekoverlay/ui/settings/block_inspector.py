# Panneau du bloc choisi (inspecteur de l'onglet Overlay) : bandeau du bloc masqué, onglets Contenu |
# Cadre et fond, capteurs d'un bloc et leur style

import os

from PySide6.QtCore import QItemSelectionModel, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.backgrounds import (
    BUILTIN_BACKGROUNDS,
    draw_builtin_background,
    import_background_image,
    import_error_key,
    save_background_qimage,
)
from cekoverlay.blocks import (
    ALERT_DEFAULTS,
    BLOCK_ALIGNS,
    BLOCK_IMAGE_LABEL_MAX,
    BLOCK_ROWS,
    BLOCK_SPACER,
    BLOCK_TITLE_ALIGNS,
    BLOCK_TITLE_FRAME_MODES,
    BLOCK_TITLE_MAX,
    BLOCK_TITLE_MODES,
    BUTTON_CORNERS,
    DEFAULT_BLOCK_STYLE,
    DEFAULT_SENSOR_STYLE,
    DISPLAY_NAME_MAX,
    PANEL_TITLE_COLOR,
    SENSOR_VALIGNS,
    SINGLE_BLOCK_TYPES,
    SLOT_KIND_UNITS,
    SLOT_KINDS,
    clean_display,
    clean_sensor_style,
    find_item,
    is_slot_key,
    item_keys,
    item_style,
    new_slot_key,
    resolve_display,
    slot_from_placement,
    slot_kind,
    slot_kind_for_unit,
)
from cekoverlay.config import (
    can_manage_overlays,
    profile_overlays,
    save_config,
    set_style_in_other_overlays,
    sources_off,
)
from cekoverlay.paths import log_once
from cekoverlay.plan import (
    PLAN_MAX,
    clean_pos,
    fit_block_pos,
    grow_block_for_items,
)
from cekoverlay.sources.base import split_sensor_key
from cekoverlay.texts import format_value, tr, translate_unit
from cekoverlay.ui.bg_window import BackgroundWindow, shown_label
from cekoverlay.ui.icons import IconButton, fill_icon_combo
from cekoverlay.ui.panels import BLOCK_IMAGE_DRAW_SIZE, BlockStyleEditor, SensorStyleEditor
from cekoverlay.ui.plan_parts import WS_SECTION_LINE_COLOR, WS_SECTION_STYLE, host_unit, section_heading
from cekoverlay.ui.settings.block_editors import sync_threshold_dir, threshold_dir_label
from cekoverlay.ui.theme import ACTIVE_TEXT_COLOR, INFO_TEXT_STYLE, ITEMS_WINDOW_BTN_STYLE, MENU_STYLE
from cekoverlay.ui.widgets import (
    PANEL_FIELD_W,
    CurrentPageStack,
    ElideLabel,
    FlowRow,
    WrapLabel,
    decimals_combo,
    show_message,
)

# Tableau des capteurs d'un bloc : colonnes, hauteur d'une ligne, lignes montrées sans ascenseur
(ITEM_COL_SENSOR, ITEM_COL_ICON, ITEM_COL_EYE, ITEM_COL_NAME, ITEM_COL_DEC, ITEM_COL_UNIT) = range(6)
# Colonne Capteur : la largeur de ses noms, mais au plus cette part de la place laissée par Déc. et Unité ;
# le reste va au nom dans ce bloc (le champ du nom reste lisible dans un inspecteur étroit)
ITEM_SENSOR_SHARE = 0.4
ITEM_SENSOR_MIN_W = 90
ITEM_DEC_CHARS = 4                  # liste des décimales : « Auto » tient, pas plus large
ITEM_ROW_H = 30
ITEM_ROWS_MIN = 3
ITEM_ROWS_MAX = 8
ITEM_SPACER_COLOR = "#7E8A9E"
# Liste simple des capteurs d'un bloc (panneau) : hauteur d'une ligne, lignes visibles avant l'ascenseur, rythme des
# valeurs ; fenêtre « Capteurs du bloc » : taille à l'ouverture (son bouton : ITEMS_WINDOW_BTN_STYLE du thème)
SIMPLE_ROW_H = 22
SIMPLE_ROWS_MAX = 12
SIMPLE_VALUES_MS = 1000
ITEMS_WINDOW_SIZE = (680, 820)
SLOT_COLOR = "#5FCFB8"              # emplacement à remplir (sarcelle, comme les autres repères des emplacements)
SLOT_BOX_STYLE = (
    "QFrame#slotBox { background-color: #10201D; border: 1px solid #2E6B60; border-radius: 7px; }"
    " QFrame#slotBox QLabel { border: none; background: transparent; }"
)
# Capteur qui a son propre style dans ce bloc : un point de cette couleur devant son nom (liste du bloc)
ITEM_OWN_STYLE_COLOR = "#E0A030"
# Titre de l'alerte et du style du capteur choisi : le style des titres de partie du panneau, avec le nom du capteur
ITEM_PART_TITLE_STYLE = WS_SECTION_STYLE + " background: transparent;"
# Bandeau du panneau d'un bloc masqué sur l'overlay
BLOCK_HIDDEN_BANNER_STYLE = ("background-color: #5A4214; color: #FFD98A; border-radius: 5px; padding: 5px 8px;"
                             " font-weight: bold;")


class ItemsTable(QTableWidget):
    # Tableau Contenu : prévient quand il change de largeur (la colonne Capteur se recalcule) et quand des lignes
    # y sont glissées (le bloc range ses capteurs puis refait le tableau : les champs des lignes ne suivent pas un
    # déplacement fait par Qt)
    resized = Signal()
    rows_dropped = Signal(list, int)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.resized.emit()

    def dropEvent(self, e):
        rows = sorted({i.row() for i in self.selectedIndexes()})
        at = self.indexAt(e.position().toPoint())
        dest = at.row() if at.isValid() else self.rowCount()
        if at.isValid() and e.position().y() > self.visualRect(at).center().y():
            dest += 1                       # lâchée sur la moitié basse d'une ligne : après elle
        e.setDropAction(Qt.IgnoreAction)
        e.accept()
        if rows:
            self.rows_dropped.emit(rows, dest)


def _centered(w: QWidget, stretch: bool = False) -> QWidget:
    # Champ d'une cellule du tableau, centré (ou sur toute la largeur), sans marge qui le ferait déborder
    box = QWidget()
    hl = QHBoxLayout(box)
    hl.setContentsMargins(4, 0, 4, 0)
    if stretch:
        hl.addWidget(w, 1)
    else:
        hl.addStretch(1)
        hl.addWidget(w)
        hl.addStretch(1)
    return box


def _caps(label: QLabel):
    # Titre de partie en capitales, comme CAPTEURS (le texte gardé reste celui de tr())
    f = label.font()
    f.setCapitalization(QFont.AllUppercase)
    label.setFont(f)


def _items_line() -> QFrame:
    # Trait au-dessus d'une partie de la fenêtre « Capteurs du bloc », comme les parties du panneau d'un bloc
    line = QFrame()
    line.setFrameShape(QFrame.HLine)
    line.setFixedHeight(1)
    line.setStyleSheet(f"background-color: {WS_SECTION_LINE_COLOR}; border: none;")
    return line


def _dot_icon(color: str | None) -> QIcon:
    # Petit point coloré (ou rien, de même taille : les noms restent alignés)
    pm = QPixmap(10, 10)
    pm.fill(Qt.transparent)
    if color:
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(1, 1, 8, 8)
        p.end()
    return QIcon(pm)


class BlockInspectorMixin:
    # Méthodes de SettingsDialog (self = la fenêtre des réglages) : le panneau du bloc

    def _build_block_panel(self, tab):
        # Détail du bloc choisi (inspecteur de l'espace des blocs) : un seul panneau, onglets Contenu et
        # Cadre et fond
        self.block_title_edit = QLineEdit()
        self.block_title_edit.setMaxLength(BLOCK_TITLE_MAX)
        self.block_title_edit.textEdited.connect(self._on_block_title_edited)
        self.block_show_title_cb = QCheckBox(tr("cb_block_show_title"))
        self.block_show_title_cb.toggled.connect(self._on_block_show_title)
        self.block_rows_combo = QComboBox()
        for code in BLOCK_ROWS:
            self.block_rows_combo.addItem(tr("rows_" + code), code)
        self.block_rows_combo.setToolTip(tr("tip_block_rows"))
        self.block_rows_combo.currentIndexChanged.connect(self._on_block_rows)
        self.block_valign_combo = QComboBox()
        for code in SENSOR_VALIGNS:
            self.block_valign_combo.addItem(tr("sensor_valign_" + code), code)
        self.block_valign_combo.setToolTip(tr("tip_sensor_valign"))
        self.block_valign_combo.currentIndexChanged.connect(self._on_block_valign)
        self.block_kind_hint = WrapLabel("")
        self.block_kind_hint.setStyleSheet(INFO_TEXT_STYLE)

        self._build_block_items()
        self._build_block_content()
        layout_body = self._build_block_layout()
        # --- Section Cadre et fond : le style du bloc (chaque bloc a le sien)
        self.block_style_editor = BlockStyleEditor()
        self.block_style_editor.changed.connect(self._on_block_style_edited)
        self.block_style_editor.pixel_size = self._current_block_pixel_size   # fonds intégrés à la taille du bloc
        self.block_style_editor.open_image_window = self._open_block_image_window
        # Police du titre d'un bloc de capteurs : dans Contenu, sous le texte du titre
        ed, fs = self.block_style_editor, self._sensors_form
        self._title_show_row.add(ed.title_bold_cb)
        at = fs.getWidgetPosition(self._title_show_w)[0] + 1
        fs.insertRow(at, ed.title_font_label, ed.title_font_combo)
        fs.insertRow(at + 1, "", ed.title_style_holder)

        # Le panneau du bloc choisi : un bandeau quand le bloc est masqué (« Affiché » / « Masqué » est dans la
        # colonne d'outils, comme « Ajuster »), puis les onglets (le dernier choisi est retenu)
        self.block_hidden_banner = QLabel(tr("block_hidden_banner"))
        self.block_hidden_banner.setWordWrap(True)
        self.block_hidden_banner.setStyleSheet(BLOCK_HIDDEN_BANNER_STYLE)
        self.block_hidden_banner.hide()
        self.block_panel = QWidget()
        holder = self._panel_holder
        if holder is not None:
            holder.layout().addWidget(self.block_panel)     # rangé avant d'être rempli (une seule mise en forme)
        cv = QVBoxLayout(self.block_panel)
        cv.setContentsMargins(2, 2, 6, 2)
        cv.setSpacing(8)
        cv.addWidget(self.block_hidden_banner)
        # Onglet Contenu : le contenu du bloc
        content_page = QWidget()
        cpl = QVBoxLayout(content_page)
        cpl.setContentsMargins(0, 0, 0, 0)
        cpl.setSpacing(8)
        cpl.addWidget(self.block_content_stack)
        cpl.addWidget(layout_body)
        cpl.addStretch(1)
        self.block_layout_box = layout_body
        # Onglets Contenu | Cadre et fond (la place est sous le plan, le niveau dans la colonne d'outils)
        self.block_tabs = self._inspector_tabs("block_tab", (("content", tr("sec_content"), content_page),
                                                             ("style", tr("sec_style"), self.block_style_editor)),
                                                parent=self.block_panel)
        self.block_sections = self.block_tabs.handles
        cv.addWidget(self.block_tabs)
        cv.addStretch(1)

    def _build_block_items(self):
        # Capteurs du bloc : Capteur | Icône | Visible | Nom dans ce bloc | Déc. | Unité ; plusieurs lignes choisies
        # (Ctrl, Maj) reçoivent ensemble les décimales et les cases changées sur l'une d'elles ; une ligne se glisse
        # (par la colonne Capteur) pour ranger le bloc
        t = self.block_items_table = ItemsTable(0, 6)
        t.resized.connect(self._fit_item_columns)
        t.rows_dropped.connect(self._on_block_items_dropped)
        t.setHorizontalHeaderLabels([tr("col_sensor"), tr("col_item_icon"), tr("col_item_shown"), tr("col_item_name"),
                                     tr("col_item_dec"), tr("col_item_unit")])
        t.horizontalHeaderItem(ITEM_COL_ICON).setToolTip(tr("tip_item_icon"))
        t.horizontalHeaderItem(ITEM_COL_EYE).setToolTip(tr("tip_item_show_name"))
        t.horizontalHeaderItem(ITEM_COL_NAME).setToolTip(tr("tip_col_item_name"))
        t.horizontalHeaderItem(ITEM_COL_DEC).setToolTip(tr("tip_display_decimals"))
        t.horizontalHeaderItem(ITEM_COL_UNIT).setToolTip(tr("tip_display_unit"))
        t.verticalHeader().setVisible(False)
        t.verticalHeader().setDefaultSectionSize(ITEM_ROW_H)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setDragEnabled(True)
        t.setAcceptDrops(True)
        t.setDragDropMode(QAbstractItemView.InternalMove)
        t.setDropIndicatorShown(True)
        hh = t.horizontalHeader()
        hh.setSectionResizeMode(ITEM_COL_SENSOR, QHeaderView.Interactive)
        hh.setSectionResizeMode(ITEM_COL_ICON, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(ITEM_COL_EYE, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(ITEM_COL_NAME, QHeaderView.Stretch)
        hh.setSectionResizeMode(ITEM_COL_DEC, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(ITEM_COL_UNIT, QHeaderView.ResizeToContents)
        self._item_widgets = {}                     # clé du capteur -> champs de sa ligne
        self._items_filling = False
        self.item_display_hint = WrapLabel(tr("hint_item_display"))
        self.item_display_hint.setStyleSheet(INFO_TEXT_STYLE)
        # Le texte prend juste la hauteur de ses lignes (sinon la place laissée par la fenêtre se met autour de lui)
        self.item_display_hint.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        items_btns = FlowRow()
        self.btn_block_pick = QPushButton(tr("btn_block_pick"))
        # Le booléen de clicked ne doit pas arriver dans anchor (la fenêtre ne s'ouvrirait pas)
        self.btn_block_pick.clicked.connect(lambda _c=False: self._on_block_pick())
        self.btn_block_slot = QPushButton(tr("btn_block_slot"))
        self.btn_block_slot.setToolTip(tr("tip_block_slot"))
        self.btn_block_slot.clicked.connect(self._on_block_slot_add)
        self.btn_block_spacer = QPushButton(tr("btn_add_spacer"))
        self.btn_block_spacer.clicked.connect(self._on_block_spacer_add)
        self.btn_block_item_remove = QPushButton(tr("btn_block_item_remove"))
        self.btn_block_item_remove.clicked.connect(self._on_block_item_remove)
        self.btn_block_item_remove.setToolTip(tr("tip_block_item_remove"))
        items_btns.add(self.btn_block_pick, self.btn_block_slot, self.btn_block_spacer, self.btn_block_item_remove)
        items_box = QVBoxLayout()
        items_box.setContentsMargins(0, 0, 0, 0)
        items_box.setSpacing(6)
        items_box.addWidget(section_heading(tr("sec_sensors"), first=True)[0])
        items_box.addWidget(self.block_items_table)
        items_box.addLayout(items_btns)
        items_box.addWidget(self.item_display_hint)
        self._dot_icons = {True: _dot_icon(ITEM_OWN_STYLE_COLOR), False: _dot_icon(None)}
        t.currentCellChanged.connect(lambda *_a: self._on_item_row_changed())
        t.cellDoubleClicked.connect(lambda r, _c: self._on_item_double(r))
        t.setContextMenuPolicy(Qt.CustomContextMenu)
        t.customContextMenuRequested.connect(self._on_item_ctx_menu)

        # Style du capteur choisi dans ce bloc (le sien, ou le style par défaut de l'overlay)
        self.item_style_box = QFrame()
        isv = QVBoxLayout(self.item_style_box)
        isv.setContentsMargins(0, 0, 0, 0)
        isv.setSpacing(8)
        self.item_style_title = WrapLabel("")
        self.item_style_title.setStyleSheet(ITEM_PART_TITLE_STYLE)
        _caps(self.item_style_title)
        self.item_style_own_cb = QCheckBox(tr("cb_item_style_own"))
        self.item_style_own_cb.setToolTip(tr("tip_item_style_own"))
        self.item_style_own_cb.toggled.connect(self._on_item_style_own)
        self.item_style_editor = SensorStyleEditor()
        self.item_style_editor.changed.connect(self._on_item_style_edited)
        self.btn_item_style_reset = QPushButton(tr("btn_item_style_reset"))
        self.btn_item_style_reset.setToolTip(tr("tip_item_style_reset"))
        # Le libellé porte déjà sa flèche « ▾ » : pas de seconde flèche dessinée par Qt
        self.btn_item_style_reset.setStyleSheet("QPushButton::menu-indicator { image: none; width: 0px; }")
        # « Style par défaut ▾ » : reprendre le style par défaut, faire de ce style le style par défaut (c'est le
        # seul endroit où il se règle), rétablir celui d'origine
        self.item_style_menu = QMenu(self.btn_item_style_reset)
        self.item_style_menu.setStyleSheet(MENU_STYLE)
        self.act_style_follow = self.item_style_menu.addAction(tr("act_style_follow"))
        self.act_style_follow.triggered.connect(self._on_item_style_reset)
        self.act_style_make_default = self.item_style_menu.addAction(tr("act_style_make_default"))
        self.act_style_make_default.triggered.connect(self._on_item_style_make_default)
        self.item_style_menu.addSeparator()
        self.act_style_factory = self.item_style_menu.addAction(tr("act_style_factory"))
        self.act_style_factory.triggered.connect(self._on_style_factory)
        self.btn_item_style_reset.setMenu(self.item_style_menu)
        self.item_style_menu.aboutToShow.connect(self._sync_item_style_menu)   # le style a pu changer depuis
        self.btn_item_style_block = QPushButton(tr("btn_item_style_block"))
        self.btn_item_style_block.setToolTip(tr("tip_item_style_block"))
        self.btn_item_style_block.clicked.connect(self._on_item_style_to_block)
        self.btn_item_style_copy = QPushButton(tr("btn_item_style_copy"))
        self.btn_item_style_copy.clicked.connect(self._on_item_style_copy)
        isv.addWidget(self.item_style_title)
        isv.addWidget(self.item_style_own_cb)
        isv.addWidget(self.item_style_editor)
        ib = FlowRow()
        ib.add(self.btn_item_style_reset, self.btn_item_style_block, self.btn_item_style_copy)
        isv.insertWidget(0, _items_line())
        isv.addLayout(ib)
        # Alerte du capteur choisi dans ce bloc : il clignote au-delà des seuils (en rouge au niveau critique)
        self.item_alert_box = QFrame()
        av = QVBoxLayout(self.item_alert_box)
        av.setContentsMargins(0, 0, 0, 0)
        av.setSpacing(8)
        av.addWidget(_items_line())
        self.item_alert_title = WrapLabel("")
        self.item_alert_title.setStyleSheet(ITEM_PART_TITLE_STYLE)
        _caps(self.item_alert_title)
        self.item_alert_cb = QCheckBox(tr("cb_sensor_alert"))
        self.item_alert_cb.setToolTip(tr("tip_sensor_alert"))
        self.item_warn_spin, self.item_crit_spin = QDoubleSpinBox(), QDoubleSpinBox()
        arow = FlowRow()
        for sp, field, label in ((self.item_warn_spin, "warn", "lbl_warn"),
                                 (self.item_crit_spin, "crit", "lbl_crit")):
            sp.setRange(-1000000.0, 1000000.0)
            sp.setDecimals(1)
            sp.valueChanged.connect(lambda v, f=field: self._on_item_alert(f, v))
            arow.add(QLabel(tr(label)), sp)
        self.item_alert_cb.toggled.connect(lambda on: self._on_item_alert("alert", on))
        av.addWidget(self.item_alert_title)
        self.item_alert_hint = WrapLabel(tr("hint_sensor_alert"))
        self.item_alert_hint.setStyleSheet(INFO_TEXT_STYLE)
        self.item_alert_dir = threshold_dir_label()
        av.addWidget(self.item_alert_cb)
        av.addLayout(arow)
        av.addWidget(self.item_alert_dir)
        av.addWidget(self.item_alert_hint)
        self.block_items_widget = QWidget()
        self.block_items_widget.setLayout(items_box)

        # Emplacement choisi dans le tableau : son genre (unité attendue) et « Choisir le capteur… »
        self.slot_box = QFrame()
        self.slot_box.setObjectName("slotBox")
        self.slot_box.setStyleSheet(SLOT_BOX_STYLE)
        sv = QVBoxLayout(self.slot_box)
        sv.setContentsMargins(10, 8, 10, 8)
        sv.setSpacing(6)
        self.slot_title = QLabel("⌖  " + tr("slot_box_title"))
        self.slot_title.setStyleSheet(f"font-weight: bold; color: {SLOT_COLOR};")
        self.slot_kind_combo = QComboBox()
        for k in SLOT_KINDS:
            self.slot_kind_combo.addItem(self._slot_kind_text(k), k)
        self.slot_kind_combo.setToolTip(tr("tip_slot_kind"))
        self.slot_kind_combo.currentIndexChanged.connect(lambda _i: self._on_slot_kind())
        self._quiet_cell_widget(self.slot_kind_combo)
        self.btn_slot_pick = QPushButton("⌖  " + tr("btn_slot_pick"))
        self.btn_slot_pick.clicked.connect(lambda _c=False: self._on_slot_pick())
        srow = FlowRow()
        srow.add(QLabel(tr("row_slot_kind")))
        srow.add(self.slot_kind_combo)
        srow.add(self.btn_slot_pick)
        self.slot_hint = WrapLabel(tr("hint_slot_box"))
        self.slot_hint.setStyleSheet(INFO_TEXT_STYLE)
        sv.addWidget(self.slot_title)
        sv.addLayout(srow)
        sv.addWidget(self.slot_hint)
        self.slot_box.hide()

    def _build_block_content(self):
        # --- Section Contenu : selon le type du bloc (une page par type)
        self.block_content_stack = CurrentPageStack()      # à la hauteur de la page affichée
        # Bloc de capteurs : titre, puis ses capteurs
        pg_sensors = QWidget()
        fs = QFormLayout(pg_sensors)
        fs.setSpacing(10)
        fs.setRowWrapPolicy(QFormLayout.WrapLongRows)
        # Partie « Titre » : l'afficher, son texte, sa police, sa place, sa couleur, son décor (comme une jauge) ;
        # sa place (au-dessus / dans le cadre / en onglet) est gardée dans style["title_mode"]
        self._panel_section(fs, "sec_title", first=True)
        (_cb, self.block_title_pos_combo, self.block_title_hint, _row, self.block_title_color_btn,
         self.block_title_color_reset) = self._title_row(BLOCK_TITLE_MODES, self.block_show_title_cb,
                                                         on_pick=self._pick_block_title_color,
                                                         on_reset=lambda: self._set_block_title_color(""),
                                                         hint_key="hint_tab_needs_border", parts=True)
        self.block_show_title_cb.toggled.connect(lambda _on: self._sync_block_title_color())
        self.block_title_pos_combo.currentIndexChanged.connect(self._on_block_title_pos)
        # Le texte d'abord, puis « Afficher le titre » et « Gras » sur une ligne ; la police vient dessous (posée,
        # avec Gras, par l'éditeur du style)
        fs.addRow(tr("row_gauge_title_text"), self.block_title_edit)
        self._title_show_row = FlowRow()
        self._title_show_row.add(self.block_show_title_cb)
        self._title_show_w = QWidget()
        self._title_show_w.setLayout(self._title_show_row)
        fs.addRow("", self._title_show_w)
        self._sensors_form = fs
        place = QWidget()
        pv = QVBoxLayout(place)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(4)
        self.block_title_pos_combo.setFixedWidth(PANEL_FIELD_W)
        pv.addWidget(self.block_title_pos_combo)
        pv.addWidget(self.block_title_hint)
        fs.addRow(tr("row_title_place"), place)
        color = FlowRow()
        color.add(self.block_title_color_btn, self.block_title_color_reset)
        color_w = QWidget()
        color_w.setLayout(color)
        fs.addRow(tr("row_one_color"), color_w)
        # Icône devant le titre et alignement du titre (style du bloc), chacun sur sa ligne
        self.block_title_icon_combo = QComboBox()
        fill_icon_combo(self.block_title_icon_combo)
        self.block_title_align_combo = QComboBox()
        for code in BLOCK_TITLE_ALIGNS:
            # « Comme les lignes » est propre au titre ; gauche, centre, droite : les mots communs
            self.block_title_align_combo.addItem(tr("title_align_auto" if code == "auto" else "align_" + code), code)
        for field, label, combo in (("title_icon", "row_title_icon", self.block_title_icon_combo),
                                    ("title_align", "row_block_align", self.block_title_align_combo)):
            fs.addRow(tr(label), combo)
            combo.currentIndexChanged.connect(lambda _i, f=field, c=combo: self._on_block_title_deco(f, c))
            self.block_show_title_cb.toggled.connect(combo.setEnabled)
        # Retourner : le titre sur le côté se lit de haut en bas (seulement pour ce titre)
        self.block_title_flip_cb = QCheckBox(tr("cb_text_flip"))
        self.block_title_flip_cb.setToolTip(tr("tip_title_flip"))
        self.block_title_flip_cb.toggled.connect(self._on_block_title_flip)
        self.block_show_title_cb.toggled.connect(lambda _on: self._sync_block_title_flip())
        self.block_title_pos_combo.currentIndexChanged.connect(lambda _i: self._sync_block_title_flip())
        fs.addRow("", self.block_title_flip_cb)
        # Partie « Capteurs » : les capteurs du bloc
        self._panel_section(fs, "sec_sensors")
        self.block_items_label = QLabel(tr("row_block_sensors"))
        fs.addRow(self.block_items_label, self._build_items_simple())
        self._build_items_window()
        # Jauge
        self.gauge_editor = self._build_panel_editor("gauge")
        # Graphique
        self.graph_editor = self._build_panel_editor("graph")
        # Jauge linéaire
        self.linear_editor = self._build_panel_editor("linear")
        # Boutons : simple explication
        pg_buttons = QWidget()
        fb = QVBoxLayout(pg_buttons)
        self.buttons_hint = QLabel(tr("block_hint_buttons"))
        self.buttons_hint.setWordWrap(True)
        self.buttons_hint.setStyleSheet(INFO_TEXT_STYLE)
        head = QFormLayout()
        self._panel_section(head, "sec_display", first=True)
        fb.addLayout(head)
        fb.addWidget(self.buttons_hint)
        # Affiché sur l'overlay (comme « Affiché » / « Masqué » de la colonne d'outils) ; masqué, les icônes peuvent
        # apparaître au survol de la souris, dans un coin
        self.buttons_shown_cb = QCheckBox(tr("cb_buttons_shown"))
        self.buttons_shown_cb.toggled.connect(self._on_buttons_shown)
        self.buttons_hover_cb = QCheckBox(tr("cb_buttons_hover"))
        self.buttons_hover_cb.setToolTip(tr("tip_buttons_hover"))
        self.buttons_corner_combo = QComboBox()
        for code in BUTTON_CORNERS:
            self.buttons_corner_combo.addItem(tr("corner_" + code), code)
        # Des lignes nommées, comme les autres blocs
        hv = QFormLayout()
        hv.setRowWrapPolicy(QFormLayout.WrapLongRows)
        hv.setSpacing(10)
        hv.addRow(tr("row_buttons_shown"), self.buttons_shown_cb)
        hv.addRow(tr("row_buttons_hover"), self.buttons_hover_cb)
        hv.addRow(tr("lbl_buttons_corner"), self.buttons_corner_combo)
        fb.addSpacing(8)
        fb.addLayout(hv)
        self.buttons_hover_cb.toggled.connect(self._on_buttons_hover)
        self.buttons_corner_combo.currentIndexChanged.connect(self._on_buttons_hover)
        fb.addStretch(1)
        self._content_pages = {
            "sensors": self.block_content_stack.addWidget(pg_sensors),
            "gauge": self.block_content_stack.addWidget(self.gauge_editor),
            "graph": self.block_content_stack.addWidget(self.graph_editor),
            "linear": self.block_content_stack.addWidget(self.linear_editor),
            "clock": self.block_content_stack.addWidget(self._build_clock_editor()),
            "date": self.block_content_stack.addWidget(self._build_date_editor()),
            "buttons": self.block_content_stack.addWidget(pg_buttons),
            "text": self.block_content_stack.addWidget(self._build_text_editor()),
            "image": self.block_content_stack.addWidget(self._build_image_page()),
        }

    def _build_block_layout(self) -> QWidget:
        # La partie MISE EN PAGE (en bas de Contenu) dit comment le contenu se range dans le bloc (lignes,
        # alignement, position verticale, sens) ; chaque type n'y montre que ses lignes
        self.block_align_combo = QComboBox()
        for code in BLOCK_ALIGNS:
            self.block_align_combo.addItem(tr("align_" + code), code)
        self.block_align_combo.currentIndexChanged.connect(self._on_block_align)
        # Boutons : à l'horizontale (défaut) ou à la verticale (empilés)
        self.block_vertical_combo = QComboBox()
        self.block_vertical_combo.addItem(tr("dir_horizontal"), False)
        self.block_vertical_combo.addItem(tr("dir_vertical"), True)
        self.block_vertical_combo.setToolTip(tr("tip_block_vertical"))
        self.block_vertical_combo.currentIndexChanged.connect(self._on_block_vertical)

        # --- Partie MISE EN PAGE, en bas de l'onglet Contenu : lignes / alignement / sens (selon le type du bloc ;
        # cachée pour les blocs qui n'en ont pas)
        layout_body = QWidget()
        self.block_look_form = QFormLayout(layout_body)
        self.block_look_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.block_look_form.setContentsMargins(4, 2, 2, 6)
        self.block_look_form.setSpacing(10)
        self._panel_section(self.block_look_form, "sec_layout")
        self.block_look_form.addRow(tr("row_block_rows"), self.block_rows_combo)
        self.block_look_form.addRow(tr("row_text_valign"), self.block_valign_combo)
        self.block_look_form.addRow(tr("row_block_align"), self.block_align_combo)
        self.block_look_form.addRow(tr("row_block_direction"), self.block_vertical_combo)
        # Texte : alignement, position verticale, sens ; date : sens (champs construits avec leur onglet Contenu)
        self.block_look_form.addRow(tr("row_block_align"), self.text_align_combo)
        self.block_look_form.addRow(tr("row_text_valign"), self.text_valign_combo)
        self.block_look_form.addRow(tr("row_text_rotate"), self.text_rotate_cb)
        self.block_look_form.addRow("", self.text_flip_cb)
        self.block_look_form.addRow(tr("row_text_rotate"), self.date_rotate_cb)
        self.block_look_form.addRow("", self.date_flip_cb)
        self._text_layout_rows = (self.text_align_combo, self.text_valign_combo, self.text_rotate_cb,
                                  self.text_flip_cb)
        self._date_layout_rows = (self.date_rotate_cb, self.date_flip_cb)
        self.block_look_form.addRow("", self.block_kind_hint)
        return layout_body

    def _on_buttons_hover(self, _v=None):
        row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "buttons":
            return
        b["hover"] = self.buttons_hover_cb.isChecked()
        b["corner"] = self.buttons_corner_combo.currentData() or "top_right"
        self._sync_buttons_hover(b)

    def _on_buttons_shown(self, on: bool):
        # La case passe par le geste « Affiché » / « Masqué » de la colonne d'outils (une étape d'historique)
        _row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "buttons" or bool(b.get("enabled", True)) == on:
            return
        self.blocks_ws._set_enabled([b["id"]], on)

    def _sync_buttons_hover(self, b: dict):
        # Survol et Coin ne servent qu'au bloc masqué : grisés tant qu'il est affiché (l'infobulle dit pourquoi) ;
        # sans icône près de l'horloge Windows, le bloc reste affiché (il porte la roue crantée)
        always = not self._host_has_tray()
        old, self._blocks_updating = self._blocks_updating, True
        try:
            self.buttons_shown_cb.setChecked(always or bool(b.get("enabled", True)))
        finally:
            self._blocks_updating = old
        self.buttons_shown_cb.setEnabled(not always)
        self.buttons_shown_cb.setToolTip(tr("tip_buttons_always") if always else tr("tip_buttons_shown"))
        hidden = not b.get("enabled", True)
        self.buttons_hover_cb.setEnabled(hidden)
        self.buttons_corner_combo.setEnabled(hidden and bool(b.get("hover")))
        self.buttons_hover_cb.setToolTip(tr("tip_buttons_hover") if hidden else tr("tip_buttons_hover_shown"))
        self.buttons_corner_combo.setToolTip(tr("tip_buttons_corner") if hidden else tr("tip_buttons_hover_shown"))

    def _on_block_align(self, _i=None):
        row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] not in SINGLE_BLOCK_TYPES:
            return
        b["align"] = self.block_align_combo.currentData() or "center"

    def _on_block_vertical(self, _i=None):
        # Boutons à l'horizontale / à la verticale : le bloc prend tout de suite sa nouvelle taille naturelle (une
        # seule étape d'historique). La mesure se fait sur l'overlay, qui reçoit d'abord le réglage.
        row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "buttons":
            return
        b["vertical"] = bool(self.block_vertical_combo.currentData())
        host = self._host()
        hb = next((x for x in (host.config.get("blocks") or []) if x.get("id") == b.get("id")), None) if host else None
        if hb is None or not b.get("pos"):
            return
        hb["vertical"] = b["vertical"]
        host._structure_dirty = True
        size = host.fit_block_to_content(b["id"])
        host._render_content()
        if size:
            fit_block_pos(self.config.get("blocks") or [], b, size)
        self._refresh_plan()

    @staticmethod
    def _place_unit(host) -> float:
        # La case comptée comme l'overlay pose ses blocs (et comme le plan) ; 0 sans overlay
        return host_unit(host) or 0.0

    def _sync_place_fields(self):
        # X / Y sous le plan suivent le bloc choisi (aussi après un déplacement sur le plan) ; grisés sans bloc
        # choisi, avec plusieurs blocs choisis ou pour un bloc verrouillé (l'infobulle dit pourquoi)
        if self.block_place_spins is None:
            return
        _row, b = self._current_block()
        ws = getattr(self, "blocks_ws", None)
        several = ws is not None and len(ws._multi) > 1
        locked = bool((b or {}).get("locked"))
        on = bool((b or {}).get("pos")) and not locked and not several
        host = self._host()
        u = self._place_unit(host)          # 1 case en pixels de l'overlay
        size = ""
        if b and b.get("pos") and u:
            size = "\n" + tr("free_px", w=int(round(b["pos"][2] * u)), h=int(round(b["pos"][3] * u)))
        old, self._place_updating = self._place_updating, True
        try:
            pos = (b or {}).get("pos") or [0.0, 0.0, 1.0, 1.0]
            for sb, v, side, key in zip(self.block_place_spins, pos, pos[2:], ("tip_free_x", "tip_free_y")):
                px = float(round(v * u)) if u else 0.0
                if u:
                    # Comme sur le plan, le bloc reste dans le plan : sa place va jusqu'au bord, moins sa taille
                    sb.setMaximum(max(px, float(int((PLAN_MAX - side) * u))))
                if abs(sb.value() - px) > 1e-6:
                    blocked = sb.blockSignals(True)     # suit le bloc : rien à appliquer
                    sb.setValue(px)
                    sb.blockSignals(blocked)
                sb.setEnabled(on)
                sb.setToolTip(tr("hint_locked_place") if locked else tr(key) + size)
        finally:
            self._place_updating = old

    def _on_block_place_spin(self, _v=None):
        # Place tapée : le bloc va là, même sur d'autres blocs (personne ne bouge)
        if self._blocks_updating or self._place_updating:
            return
        _row, b = self._current_block()
        if not b or not b.get("pos"):
            return
        host = self._host()
        u = self._place_unit(host)
        if not u:
            return
        # Pixels tapés -> cases ; un champ qu'on n'a pas touché garde sa place exacte
        xy = [p if round(p * u) == sb.value() else sb.value() / u
              for sb, p in zip(self.block_place_spins, b["pos"][:2])]
        pos = clean_pos(xy + list(b["pos"][2:]))
        if pos and pos != b["pos"]:
            b["pos"] = pos
            self._refresh_plan()

    def _on_block_style_edited(self):
        _row, b = self._current_block()
        if self._blocks_updating or b is None:
            return
        old = b.get("style") or {}
        b["style"] = self.block_style_editor.style()
        self._sync_title_inset()
        new = b["style"]
        if (b["type"] == "image" and new.get("image") and new.get("image_fit") == "center"
                and (old.get("image_fit") != "center" or old.get("image") != new.get("image"))):
            # « Centrer (taille d'origine) » : le bloc image prend la taille de son image (même étape d'historique)
            self._image_fit_ids.add(b["id"])
        if b["type"] == "image":                    # le nom du bloc d'image suit le nom de son image
            item = self.blocks_list.item(_row)
            if item is not None and item.text() != self._block_label(b):
                item.setText(self._block_label(b))
            self._sync_image_page(b)

    def _current_block_pixel_size(self):
        # Taille du bloc choisi sur l'overlay (px), pour dessiner un fond intégré à la bonne taille
        _row, b = self._current_block()
        host = self._host()
        frame = (getattr(host, "_block_frames", None) or {}).get((b or {}).get("id", "")) if host else None
        if frame is not None and frame.width() > 4 and frame.height() > 4:
            dpr = frame.devicePixelRatioF() or 1.0
            return int(frame.width() * dpr), int(frame.height() * dpr)
        return None

    def _current_block_image_scale(self) -> float:
        # Pixels de l'écran par pixel d'une image « Taille d'origine » dans le bloc choisi : son zoom × la mise à
        # l'échelle de Windows (comme BlockFrame la dessine)
        _row, b = self._current_block()
        host = self._host()
        frame = (getattr(host, "_block_frames", None) or {}).get((b or {}).get("id", "")) if host else None
        if frame is None:
            return 1.0
        try:
            return float(getattr(frame, "_scale", 1.0)) * (frame.devicePixelRatioF() or 1.0)
        except RuntimeError:
            return 1.0

    def _build_image_page(self) -> QWidget:
        # Page « Contenu » d'un bloc d'image : l'explication et un raccourci vers le choix de l'image (Cadre et fond)
        page = self._hint_page(tr("block_hint_image"))
        lay = page.layout()
        self.image_page_status = ElideLabel()     # « Image : nom » ; un nom trop long finit par « … »
        self.btn_image_page_choose = QPushButton(tr("btn_block_image_choose"))
        self.btn_image_page_choose.clicked.connect(self._choose_block_image)
        row = QHBoxLayout()
        row.addWidget(self.btn_image_page_choose)
        row.addStretch(1)
        lay.insertWidget(1, self.image_page_status)
        lay.insertLayout(2, row)
        head = QFormLayout()
        self._panel_section(head, "sec_image", first=True)
        lay.insertLayout(0, head)
        return page

    def _sync_image_page(self, b):
        st = (b or {}).get("style") or {}
        name = shown_label(st.get("image_label") or "") or tr("block_image_named")
        self.image_page_status.setText(tr("block_image_current", name=name) if st.get("image")
                                       else tr("block_image_none"))

    def _choose_block_image(self):
        # Ouvre l'onglet Cadre et fond, là où se règlent l'image et son cadrage, puis la fenêtre des fonds
        sec = (self.block_sections or {}).get("style")
        if sec is not None:
            sec.set_open(True)
        self._open_block_image_window()

    def _open_block_image_window(self):
        # La fenêtre des fonds de l'overlay, pour le bloc choisi : aperçu aux proportions du bloc ; le choix est
        # appliqué à sa fermeture (OK, la croix, Échap), au bloc choisi à l'ouverture
        _row, b = self._current_block()
        old = self.block_bg_window
        if old is not None:
            try:
                if b is not None and getattr(old, "_cek_block_id", None) == b.get("id"):
                    old.raise_()
                    old.activateWindow()
                    return
                old.close()                     # ouverte pour un autre bloc : son choix va à ce bloc-là
            except RuntimeError:
                pass                            # déjà détruite
            self.block_bg_window = None
        if b is None:
            return
        st = self.block_style_editor.style()
        size = self._current_block_pixel_size() or BLOCK_IMAGE_DRAW_SIZE
        win = BackgroundWindow(self, st.get("image", ""), st.get("image_label", ""), size,
                               st.get("image_fit", "fill"),
                               (st.get("image_zoom", 100), st.get("image_x", 0), st.get("image_y", 0)),
                               title=tr("bg_window_block_title", name=self._block_short_name(b)),
                               img_scale=self._current_block_image_scale())
        win.setAttribute(Qt.WA_DeleteOnClose)
        bid, owner = b["id"], self._image_owner()
        # Le choix ne va à son bloc que dans l'overlay où la fenêtre a été ouverte (les identifiants des blocs se
        # retrouvent d'un overlay à l'autre)
        win.closed_with.connect(lambda choice: owner == self._image_owner()
                                and self._apply_block_image_choice(bid, choice, size))
        win._cek_block_id = bid
        # Détruite plus tard (deleteLater) : n'oublie la fenêtre que si une autre ne l'a pas remplacée
        win.destroyed.connect(lambda *_, w=win: self.block_bg_window is w and setattr(self, "block_bg_window", None))
        self.block_bg_window = win
        win.show_beside(self)

    def _apply_block_image_choice(self, bid: str, choice: tuple, size=None):
        # Le choix va au bloc pour lequel la fenêtre a été ouverte, même si un autre bloc est choisi depuis
        _row, b = self._current_block()
        if b is None or b.get("id") != bid:
            self._apply_image_to_block(bid, choice, size or BLOCK_IMAGE_DRAW_SIZE)
            return
        ed = self.block_style_editor
        if choice[0] == "none":
            ed.set_image("")
        elif choice[0] == "builtin":
            ed.choose_builtin(choice[1])
        elif choice[0] == "file":
            ed.import_image(choice[1])
        # Le choix vient d'une autre fenêtre : aucun champ branché ne l'envoie à l'overlay
        self._schedule_live_apply(0)

    def _apply_image_to_block(self, bid: str, choice: tuple, size):
        # Image choisie pour un bloc qui n'est plus dans l'éditeur : posée directement dans son style
        target = next((x for x in self.config.get("blocks", []) if x.get("id") == bid), None)
        if target is None:
            return                          # bloc supprimé entre-temps
        name, label = "", ""
        if choice[0] == "builtin":
            lb = next((lab for k, lab, _f in BUILTIN_BACKGROUNDS if k == choice[1]), None)
            if lb is None:
                return
            try:
                name = save_background_qimage(draw_builtin_background(choice[1], max(40, int(size[0])),
                                                                       max(20, int(size[1]))))
            except OSError as e:
                log_once(f"Fond intégré d'un bloc non enregistré : {e}")
                return
            label = tr("bg_builtin_label", name=tr(lb))
        elif choice[0] == "file":
            try:
                name = import_background_image(choice[1])
            except (ValueError, OSError) as e:
                log_once(f"Image d'un bloc non copiée : {e}")
                show_message(self, tr("msg_title"), tr(import_error_key(e)))
                return
            label = os.path.basename(choice[1])
        st = target.setdefault("style", {})
        changed = name != st.get("image", "")
        if changed:
            st.update({"image_zoom": 100, "image_x": 0, "image_y": 0})     # une autre image repart au centre
            if target.get("type") == "image" and name and st.get("image_fit") == "center":
                self._image_fit_ids.add(bid)       # bloc image « Taille d'origine » : il prend la taille de l'image
        st["image"] = name
        st["image_label"] = label[:BLOCK_IMAGE_LABEL_MAX] if name else ""
        self._schedule_live_apply(0)

    def _load_block_style_editor(self, b):
        self._blocks_updating = True
        self.block_style_editor.set_style((b or {}).get("style"))
        self.block_style_editor.set_title_font_shown(bool(b) and b["type"] == "sensors")
        self.block_style_editor.setEnabled(b is not None)
        self._blocks_updating = False

    def _refresh_block_items(self, select: int | None = None):
        # Remplit le tableau des capteurs du bloc choisi ; select : ligne à choisir (None = garder la ligne choisie)
        row, b = self._current_block()
        t = self.block_items_table
        if not self._items_window_shown():
            # Fenêtre fermée : le tableau est vidé (rien de périmé n'y reste) et sera rempli à son ouverture ; seule
            # la liste simple du panneau suit
            if t.rowCount():
                self._items_filling = True
                try:
                    t.setRowCount(0)
                finally:
                    self._items_filling = False
            self._item_widgets = {}
            self._items_stale = True
            self._items_select = select
            self._fill_items_simple()
            return
        self._items_stale = False
        cur = t.currentRow() if select is None else select
        # Lignes choisies gardées quand le tableau est rempli à nouveau sans changer de ligne (un style changé
        # sur plusieurs capteurs choisis)
        kept = sorted({ix.row() for ix in t.selectionModel().selectedRows()}) if select is None or select == \
            t.currentRow() else []
        self._items_filling = True
        try:
            t.setRowCount(0)                    # les champs des lignes partent avec elles
            self._item_widgets = {}
            placed = b["items"] if b and b["type"] == "sensors" else []
            entries = self._sensor_entries_by_key()
            live = self.available_sensors if isinstance(self.available_sensors, dict) else {}
            t.setRowCount(len(placed))
            for r, it in enumerate(placed):
                if it["key"] == BLOCK_SPACER:
                    cell = QTableWidgetItem(tr("spacer_cell"))
                    cell.setForeground(QColor(ITEM_SPACER_COLOR))
                    cell.setIcon(self._dot_icons[False])
                    t.setItem(r, ITEM_COL_SENSOR, cell)
                else:
                    self._fill_item_row(r, it, entries.get(it["key"]), live.get(it["key"]))
            # Toutes les lignes visibles jusqu'à ITEM_ROWS_MAX, puis l'ascenseur
            shown = min(ITEM_ROWS_MAX, max(ITEM_ROWS_MIN, len(placed)))
            QTimer.singleShot(0, self._fit_item_columns)      # largeurs des colonnes Déc. et Unité connues
            t.setFixedHeight(t.horizontalHeader().sizeHint().height() + ITEM_ROW_H * shown + 2 * t.frameWidth())
            if placed:
                t.setCurrentCell(max(0, min(len(placed) - 1, cur if cur >= 0 else 0)), ITEM_COL_SENSOR)
                for r in kept:
                    if 0 <= r < len(placed) and r != t.currentRow():
                        t.selectionModel().select(t.model().index(r, 0),
                                                  QItemSelectionModel.Select | QItemSelectionModel.Rows)
        finally:
            self._items_filling = False
        self._load_item_style()
        self._fill_items_simple()

    def _build_items_simple(self) -> QWidget:
        # Capteurs du bloc dans le panneau : une liste simple (nom dans ce bloc, valeur en direct) et le bouton qui
        # ouvre la fenêtre « Capteurs du bloc », où tout se règle ; un double-clic sur la liste l'ouvre aussi
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        t = self.block_items_simple = QTableWidget(0, 2)
        t.setHorizontalHeaderLabels([tr("col_sensor"), tr("col_item_value")])
        t.verticalHeader().setVisible(False)
        t.verticalHeader().setDefaultSectionSize(SIMPLE_ROW_H)
        t.setSelectionMode(QAbstractItemView.NoSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setFocusPolicy(Qt.NoFocus)
        t.setShowGrid(False)
        hh = t.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        t.cellDoubleClicked.connect(lambda _r, _c: self._open_items_window())
        self.btn_items_window = QPushButton(tr("btn_items_window"))
        self.btn_items_window.setToolTip(tr("tip_items_window"))
        self.btn_items_window.setStyleSheet(ITEMS_WINDOW_BTN_STYLE)
        self.btn_items_window.clicked.connect(lambda _c=False: self._open_items_window())
        lay.addWidget(t)
        lay.addWidget(self.btn_items_window)
        # Valeurs en direct : une fois par seconde, seulement quand la liste est à l'écran
        timer = QTimer(t)
        timer.timeout.connect(self._update_items_simple_values)
        timer.start(SIMPLE_VALUES_MS)
        return box

    def _build_items_window(self):
        # Fenêtre « Capteurs du bloc » : le tableau, l'emplacement, l'alerte et le style du capteur choisi. Elle reste
        # ouverte à côté des réglages et suit le bloc choisi. Ses parties attendent dans une réserve jamais affichée :
        # ni mises en forme, ni remplies tant que la fenêtre n'a pas été ouverte (ouverture des réglages et Défaire
        # plus rapides). Réglages reconstruits (Défaire, langue) : l'ancienne fenêtre part avec l'ancien contenu et
        # la nouvelle se rouvre à la même place
        old = self.items_window
        reopen = None
        try:
            if old is not None and old.isVisible():
                reopen = old.geometry()
                old.hide()
        except RuntimeError:
            pass                            # déjà détruite avec l'ancien contenu
        self.items_window = None
        self._items_stale = True
        # La réserve appartient aux réglages : elle part avec eux (sans parent, elle restait en mémoire à chaque
        # ouverture)
        old_store = self._items_store
        store = self._items_store = QWidget(self)
        store.hide()
        lay = QVBoxLayout(store)
        for part in (self.block_items_widget, self.slot_box, self.item_alert_box, self.item_style_box):
            lay.addWidget(part)
        if old_store is not None:
            # L'ancienne réserve garde les parties de l'ancien contenu quand la fenêtre n'a pas été ouverte : elles
            # partent avec elle (les parties en cours viennent d'être reprises)
            try:
                old_store.deleteLater()
            except RuntimeError:
                pass
        if reopen is not None:
            QTimer.singleShot(0, lambda g=reopen: self._open_items_window(geometry=g))

    def _make_items_window(self) -> QWidget:
        # Les conteneurs sont posés avant d'y ranger les parties : chacune n'est mise en forme qu'une fois
        w = QWidget(self.block_panel, Qt.Window)
        w.setWindowTitle(tr("items_window_title", name=""))
        wl = QVBoxLayout(w)
        wl.setContentsMargins(12, 10, 12, 10)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        wl.addWidget(sc)
        inner = QWidget()
        sc.setWidget(inner)
        close_row = QHBoxLayout()
        close_row.addStretch(1)
        self.btn_items_window_close = QPushButton(tr("btn_items_window_close"))
        self.btn_items_window_close.clicked.connect(w.close)
        close_row.addWidget(self.btn_items_window_close)
        wl.addLayout(close_row)
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 6, 0)
        il.setSpacing(12)
        for part in (self.block_items_widget, self.slot_box, self.item_alert_box, self.item_style_box):
            il.addWidget(part)
        il.addStretch(1)
        QShortcut(QKeySequence(Qt.Key_Escape), w, w.close)
        # Défaire / Refaire comme dans les réglages : cette fenêtre est une autre fenêtre, leurs raccourcis n'y vont pas
        for seq, slot in ((QKeySequence(QKeySequence.Undo), self._undo_click),
                          (QKeySequence("Ctrl+Y"), self._redo_click), (QKeySequence("Ctrl+Shift+Z"), self._redo_click)):
            QShortcut(seq, w, slot)
        sup = QShortcut(QKeySequence(QKeySequence.Delete), self.block_items_table, self._on_block_item_remove)
        sup.setContext(Qt.WidgetShortcut)
        w.resize(*ITEMS_WINDOW_SIZE)
        # La réserve, vide, reste jusqu'à la fin des réglages : libérée, PySide croirait encore que les parties sont
        # à elle et les marquerait détruites
        return w

    def _items_window_shown(self) -> bool:
        w = self.items_window
        try:
            return w is not None and w.isVisible()
        except RuntimeError:
            return False

    def _open_items_window(self, *, geometry=None):
        # Ouverte à droite des réglages s'il y a la place, sinon contre le bord droit de leur écran ; le grand
        # tableau est rempli à l'ouverture (pas avant)
        _row, b = self._current_block()
        if not b or b["type"] != "sensors":
            return
        w = self.items_window
        if w is None:
            w = self.items_window = self._make_items_window()
        if geometry is not None:
            w.setGeometry(geometry)
        elif not w.isVisible():
            g = self.frameGeometry()
            scr = (self.screen() or QApplication.primaryScreen()).availableGeometry()
            x = g.right() + 8
            if x + w.width() > scr.right():
                x = max(scr.left(), scr.right() - w.width() - 4)
            w.move(x, max(scr.top(), g.top()))
        w.show()
        if self._items_stale:
            self._refresh_block_items(self._items_select)
        else:
            self._fill_items_simple()
        w.raise_()
        w.activateWindow()

    def _fill_items_simple(self):
        # Liste simple du panneau : un nom par ligne (celui de ce bloc, sinon celui du favori) ; titre de la fenêtre
        t = self.block_items_simple
        if t is None:
            return
        _row, b = self._current_block()
        items = b["items"] if b and b["type"] == "sensors" else []
        t.setRowCount(len(items))
        entries = self._sensor_entries_by_key() if items else {}
        live = self.available_sensors if isinstance(self.available_sensors, dict) else {}
        for r, it in enumerate(items):
            k = it["key"]
            if k == BLOCK_SPACER:
                text = "—  " + tr("spacer_cell")
            else:
                own = (it.get("display") or {}).get("name") or ""
                if is_slot_key(k):
                    text = "⌖  " + (own or tr("slot_unnamed"))
                else:
                    text = own or resolve_display(it, entries.get(k), live.get(k))["default_name"]
            cell = QTableWidgetItem(text)
            if k == BLOCK_SPACER:
                cell.setForeground(QColor(ITEM_SPACER_COLOR))
            t.setItem(r, 0, cell)
        shown = min(SIMPLE_ROWS_MAX, max(1, len(items)))
        t.setFixedHeight(t.horizontalHeader().sizeHint().height() + SIMPLE_ROW_H * shown + 2 * t.frameWidth())
        self._update_items_simple_values(force=True)
        w = self.items_window
        if w is not None:
            if b and b["type"] == "sensors":
                w.setWindowTitle(tr("items_window_title", name=b.get("title") or tr("block_untitled")))
            elif w.isVisible():
                w.hide()                    # un autre genre de bloc choisi : rien à y régler

    def _update_items_simple_values(self, force: bool = False):
        # Valeur de chaque capteur de la liste simple (décimales de ce bloc, unité traduite) ; « — » sans valeur
        t = self.block_items_simple
        try:
            if t is None or not (force or t.isVisible()):
                return
        except RuntimeError:
            return                          # liste détruite avec l'ancien contenu
        _row, b = self._current_block()
        items = b["items"] if b and b["type"] == "sensors" else []
        host = self._host()
        live = (host.latest_sensors if host is not None else self.available_sensors) or {}
        off = sources_off((self.config.get("window") or {}).get("sources"))
        for r, it in enumerate(items[:t.rowCount()]):
            k = it["key"]
            rd = live.get(k) if isinstance(live, dict) else None
            if k == BLOCK_SPACER:
                text = ""
            elif split_sensor_key(k)[0] in off:
                text = tr("value_off")          # source décochée : comme sur l'overlay
            elif not isinstance(rd, dict) or not isinstance(rd.get("value"), (int, float)):
                text = "—"
            else:
                unit = translate_unit(rd.get("unit") or "")
                text = f"{format_value(rd['value'], (it.get('display') or {}).get('decimals'))} {unit}".strip()
            cell = t.item(r, 1)
            if cell is None:
                cell = QTableWidgetItem()
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                t.setItem(r, 1, cell)
            if cell.text() != text:
                cell.setText(text)

    def _on_block_title_edited(self, text: str):
        row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "sensors":
            return
        b["title"] = text.strip()[:BLOCK_TITLE_MAX]
        if text.strip() and not b.get("show_title"):
            b["show_title"] = True
            self._blocks_updating = True
            self.block_show_title_cb.setChecked(True)
            self._blocks_updating = False
        item = self.blocks_list.item(row)
        if item is not None:
            item.setText(self._block_label(b))

    def _on_block_show_title(self, checked: bool):
        _row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "sensors":
            return
        b["show_title"] = bool(checked)

    def _on_block_title_pos(self, _i=None):
        _row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "sensors":
            return
        mode = self.block_title_pos_combo.currentData() or "above"
        b.setdefault("style", dict(DEFAULT_BLOCK_STYLE))["title_mode"] = mode
        self.block_style_editor.set_field("title_mode", mode)

    def _on_block_title_deco(self, field: str, combo: QComboBox):
        # Icône ou alignement du titre d'un bloc de capteurs (style du bloc)
        _row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "sensors":
            return
        value = combo.currentData() or DEFAULT_BLOCK_STYLE[field]
        b.setdefault("style", dict(DEFAULT_BLOCK_STYLE))[field] = value
        self.block_style_editor.set_field(field, value)

    def _on_block_title_flip(self, on: bool):
        _row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "sensors":
            return
        b.setdefault("style", dict(DEFAULT_BLOCK_STYLE))["title_flip"] = bool(on)
        self.block_style_editor.set_field("title_flip", bool(on))

    def _sync_block_title_flip(self):
        # « Retourner » : seulement pour un titre affiché sur le côté
        _row, b = self._current_block()
        on = bool(b) and b["type"] == "sensors" and self.block_show_title_cb.isChecked()
        self.block_title_flip_cb.setEnabled(on and self.block_title_pos_combo.currentData() == "side")

    def _title_row(self, codes, cb: QCheckBox | None = None, on_pick=None, on_reset=None,
                   hint_key: str = "hint_inset_needs_border", parts: bool = False):
        # Ligne « Titre » commune à tous les types de blocs : Afficher le titre, sa place, et la remarque
        # « Dans le cadre » quand le bloc n'a pas de cadre (le choix est gardé, le titre est alors dessiné normalement)
        # + la couleur du titre et « Par défaut » ; renvoie (case, liste, remarque, mise en page, couleur, défaut)
        cb = cb or QCheckBox(tr("cb_block_show_title"))
        combo = QComboBox()
        for code in codes:
            combo.addItem(tr("title_pos_" + code), code)
        color_btn = self._make_color_btn("#E6EDF7", "text")
        color_btn.setToolTip(tr("tip_title_color"))
        reset_btn = QPushButton(tr("btn_title_color_default"))
        reset_btn.setToolTip(tr("tip_title_color_default"))
        if on_pick is not None:
            color_btn.clicked.connect(lambda _c=False: on_pick())
        if on_reset is not None:
            reset_btn.clicked.connect(lambda _c=False: on_reset())
        cb.toggled.connect(combo.setEnabled)
        cb.toggled.connect(color_btn.setEnabled)
        hint = WrapLabel(tr(hint_key))
        hint.setStyleSheet(INFO_TEXT_STYLE)
        hint.hide()
        if parts:
            # Partie « Titre » d'un panneau : chaque morceau sur sa ligne, rangé par l'appelant
            return cb, combo, hint, None, color_btn, reset_btn
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        row = FlowRow()
        row.add(cb)
        row.add(combo)
        row.add(color_btn, reset_btn)
        box.addLayout(row)
        box.addWidget(hint)
        # Dans son propre widget : sa hauteur suit le passage à la ligne de la FlowRow (panneau étroit) ;
        # dans une simple mise en page, la remarque peut être dessinée sur les boutons passés à la ligne
        holder = QWidget()
        holder.setLayout(box)
        return cb, combo, hint, holder, color_btn, reset_btn

    def _show_title_color(self, btn: QPushButton, reset: QPushButton, color: str, is_default: bool, on: bool):
        # Bouton de couleur du titre (couleur réellement utilisée) ; « Par défaut » grisé si elle l'est déjà
        btn.set_color(color)
        btn.setEnabled(on)
        reset.setEnabled(on and not is_default)

    def _sync_block_title_color(self):
        # Couleur du titre d'un bloc de capteurs : style["title_color"], vide = couleur des unités du thème
        _row, b = self._current_block()
        is_sensors = bool(b) and b["type"] == "sensors"
        own = ((b or {}).get("style") or {}).get("title_color", "") if is_sensors else ""
        theme = (self.config.get("sensors_style") or {}).get("unit_color", "#8D99AE")
        self._show_title_color(self.block_title_color_btn, self.block_title_color_reset, own or theme, not own,
                               bool(is_sensors and self.block_show_title_cb.isChecked()))

    def _set_block_title_color(self, color: str):
        _row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "sensors":
            return
        b.setdefault("style", dict(DEFAULT_BLOCK_STYLE))["title_color"] = color
        self.block_style_editor.set_field("title_color", color)
        self._sync_block_title_color()
        self._schedule_live_apply(0)

    def _pick_block_title_color(self):
        _row, b = self._current_block()
        if not b or b["type"] != "sensors":
            return
        cur = ((b.get("style") or {}).get("title_color")
               or (self.config.get("sensors_style") or {}).get("unit_color", "#8D99AE"))
        color = QColorDialog.getColor(QColor(cur), self, tr("dlg_color"))
        if color.isValid():
            self._set_block_title_color(color.name())

    def _pick_panel_title_color(self, kind: str):
        # Couleur du titre d'une jauge, d'un graphique ou d'une jauge linéaire (champ « title_color »)
        self._pick_panel_color(kind, "title_color")
        self._sync_panel_title_color(kind)
        self._schedule_live_apply(0)

    def _reset_panel_title_color(self, kind: str):
        c = self._panel_ctrls[kind]
        c["title_color"] = PANEL_TITLE_COLOR
        c["btn_title_color"].set_color(PANEL_TITLE_COLOR)
        self._on_panel_edited(kind)
        self._sync_panel_title_color(kind)
        self._schedule_live_apply(0)

    def _sync_panel_title_color(self, kind: str):
        c = self._panel_ctrls[kind]
        self._show_title_color(c["btn_title_color"], c["btn_title_color_reset"], c["title_color"],
                               c["title_color"].upper() == PANEL_TITLE_COLOR, c["show_title"].isChecked())
        if "title_icon" in c:
            c["title_icon"].setEnabled(c["show_title"].isChecked())     # titre caché : son icône aussi

    def _sync_title_inset(self):
        # « Dans le cadre » n'est proposé que si le bloc a un cadre (Style) ; sinon grisé, avec la remarque
        _row, b = self._current_block()
        if not b:
            return
        pairs = {"sensors": (self.block_title_pos_combo, self.block_title_hint),
                 **{k: (c["title_pos"], c["title_hint"]) for k, c in self._panel_ctrls.items()}}
        pair = pairs.get(b["type"])
        if pair is None:
            return
        combo, hint = pair
        border = bool((b.get("style") or {}).get("border"))
        for code in BLOCK_TITLE_FRAME_MODES:
            i = combo.findData(code)
            item = combo.model().item(i) if i >= 0 else None
            if item is not None:
                item.setEnabled(border)
        hint.setVisible(not border)

    def _on_block_rows(self, _i=None):
        _row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "sensors":
            return
        b["rows"] = self.block_rows_combo.currentData() or "left"

    def _on_block_valign(self, _i=None):
        _row, b = self._current_block()
        if self._blocks_updating or not b or b["type"] != "sensors":
            return
        b["valign"] = self.block_valign_combo.currentData() or "top"

    def _on_block_pick(self, anchor=None):
        # « + Ajouter un capteur… » : la fenêtre « Choisir un capteur », plusieurs capteurs d'un coup ; ceux déjà
        # dans ce bloc sont grisés ; anchor : où l'ouvrir (le guide d'un bloc neuf l'ouvre sous le panneau)
        _row, b = self._current_block()
        if not b or b["type"] != "sensors":
            return None
        pick = self._sensor_picker(taken=set(item_keys(b)), multi=True)
        pick.picked.connect(self._on_block_picked)
        pick.popup_at(anchor if anchor is not None else self.btn_block_pick)
        return pick

    def _on_block_picked(self, keys: list):
        _row, b = self._current_block()
        if not b or b["type"] != "sensors":
            return
        self._make_favorites(keys)
        added = False
        for key in keys:
            if key and key not in item_keys(b):
                b["items"].append({"key": key})         # il reste aussi dans ses autres blocs
                # Une ligne à la fois : un bloc en liste s'allonge de chacune (il ne passe pas en ligne)
                grow_block_for_items(self.config.get("blocks") or [], b)
                added = True
        if added:
            self._refresh_block_items(len(b["items"]) - 1)
            self._schedule_live_apply(0)

    def _on_block_spacer_add(self):
        _row, b = self._current_block()
        if not b or b["type"] != "sensors":
            return
        at = self.block_items_table.currentRow()
        pos = at + 1 if at >= 0 else len(b["items"])
        b["items"].insert(pos, {"key": BLOCK_SPACER})
        grow_block_for_items(self.config.get("blocks") or [], b)
        self._refresh_block_items(pos)
        self._schedule_live_apply(0)

    def _on_block_item_remove(self):
        # Retirer un capteur d'un bloc : il quitte ce bloc seulement et reste un favori
        _row, b = self._current_block()
        if not b or b["type"] != "sensors":
            return
        t = self.block_items_table
        # Les lignes choisies ; sans aucune, la ligne courante (un Ctrl + clic qui retire une ligne la laisse courante)
        rows = sorted({ix.row() for ix in t.selectionModel().selectedRows()}) or [t.currentRow()]
        rows = [i for i in rows if 0 <= i < len(b["items"])]
        if not rows:
            return
        for i in reversed(rows):                # son style et son affichage dans ce bloc partent avec lui
            b["items"].pop(i)
        self._refresh_block_items(max(0, rows[0] - 1))
        self._schedule_live_apply(0)            # aussi par le clic droit, qui ne passe pas par un bouton branché

    def _on_block_items_dropped(self, rows: list, dest: int):
        # Lignes glissées : elles vont, dans leur ordre, devant la ligne où elles sont lâchées
        _row, b = self._current_block()
        if not b or b["type"] != "sensors":
            return
        items = b["items"]
        rows = [r for r in rows if 0 <= r < len(items)]
        if not rows:
            return
        moved = [items[r] for r in rows]
        rest = [it for i, it in enumerate(items) if i not in rows]
        at = dest - sum(1 for r in rows if r < dest)
        at = max(0, min(at, len(rest)))
        new = rest[:at] + moved + rest[at:]
        if new == items:
            return
        b["items"] = new
        self._refresh_block_items(at)
        self._schedule_live_apply(0)

    def _fill_item_row(self, r: int, it: dict, fav: dict | None, reading: dict | None):
        # Une ligne du tableau : capteur (point = style propre), œil + nom dans ce bloc, décimales, unité
        t = self.block_items_table
        key = it["key"]
        shown = resolve_display(it, fav, reading)
        slot = is_slot_key(key)
        label = tr("slot_cell", kind=self._slot_kind_text(slot_kind(it))) if slot else self._sensor_label(key)
        cell = QTableWidgetItem(label)
        if slot:
            # Emplacement à remplir : en italique sarcelle ; double-clic pour choisir son capteur
            f = cell.font()
            f.setItalic(True)
            cell.setFont(f)
            cell.setForeground(QColor(SLOT_COLOR))
        elif fav is not None and not fav.get("enabled", True):
            cell.setText(f"{label}   {tr('block_item_hidden')}")
            cell.setForeground(QColor(ITEM_SPACER_COLOR))
        own_style = it.get("style") is not None
        cell.setIcon(self._dot_icons[own_style])
        cell.setToolTip(tr("tip_slot_cell") if slot
                        else (f"{label}\n{tr('cb_item_style_own')}" if own_style else label))
        t.setItem(r, ITEM_COL_SENSOR, cell)
        eye = QCheckBox()
        eye.setToolTip(tr("tip_item_show_name"))
        name = QLineEdit()
        name.setMaxLength(DISPLAY_NAME_MAX)
        name.setPlaceholderText(tr("ph_slot_label") if slot else shown["default_name"])
        name.setToolTip(tr("tip_col_item_name"))
        ico = IconButton()
        ico.setToolTip(tr("tip_item_icon"))
        t.setCellWidget(r, ITEM_COL_ICON, _centered(ico))
        t.setCellWidget(r, ITEM_COL_EYE, _centered(eye))
        t.setCellWidget(r, ITEM_COL_NAME, _centered(name, stretch=True))
        dec = decimals_combo()
        dec.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        dec.setMinimumContentsLength(ITEM_DEC_CHARS)
        t.setCellWidget(r, ITEM_COL_DEC, dec)
        unit_text = translate_unit(SLOT_KIND_UNITS[slot_kind(it)]) if slot else shown["unit"]
        unit = QCheckBox(unit_text or tr("unit_none_short"))
        unit.setToolTip(tr("tip_display_unit"))
        ubox = QWidget()
        ul = QHBoxLayout(ubox)
        ul.setContentsMargins(6, 0, 6, 0)
        ul.addWidget(unit)
        t.setCellWidget(r, ITEM_COL_UNIT, ubox)
        for w in (ico, eye, name, dec, unit):
            self._quiet_cell_widget(w)
        self._item_widgets[key] = {"icon": ico, "eye": eye, "name": name, "dec": dec, "unit": unit}
        self._sync_item_widgets(key, it)
        eye.toggled.connect(lambda on, k=key: self._on_item_display(k, "show_name", on))
        name.textEdited.connect(lambda text, k=key: self._on_item_display(k, "name", text))
        dec.currentIndexChanged.connect(lambda _i, k=key, cb=dec: self._on_item_display(k, "decimals",
                                                                                         cb.currentData()))
        unit.toggled.connect(lambda on, k=key: self._on_item_display(k, "show_unit", on))
        ico.picked.connect(lambda icon, k=key: self._on_item_display(k, "icon", icon))

    # -- emplacements
    @staticmethod
    def _slot_kind_text(kind: str) -> str:
        unit = translate_unit(SLOT_KIND_UNITS.get(kind, ""))
        name = tr("slot_kind_" + kind)
        return f"{name} ({unit})" if unit else name

    def _sync_slot_box(self, b, key):
        on = bool(b) and bool(key) and is_slot_key(key)
        self.slot_box.setVisible(on)
        if on:
            self.slot_kind_combo.blockSignals(True)
            self.slot_kind_combo.setCurrentIndex(max(0, self.slot_kind_combo.findData(slot_kind(find_item(b, key)))))
            self.slot_kind_combo.blockSignals(False)

    def _on_block_slot_add(self):
        # « + Emplacement » : une place vide sous la ligne choisie ; on tape son étiquette dans « Nom dans ce bloc »
        _row, b = self._current_block()
        if not b or b["type"] != "sensors":
            return
        at = self.block_items_table.currentRow()
        pos = at + 1 if at >= 0 else len(b["items"])
        key = new_slot_key(item_keys(b))
        b["items"].insert(pos, {"key": key})
        grow_block_for_items(self.config.get("blocks") or [], b)
        self._refresh_block_items(pos)
        w = self._item_widgets.get(key)
        if w:
            w["name"].setFocus()
        self._schedule_live_apply(0)

    def _on_slot_kind(self):
        b, key = self._current_item()
        it = find_item(b, key) if key and is_slot_key(key) else None
        if it is None or self._blocks_updating:
            return
        kind = self.slot_kind_combo.currentData() or "other"
        if kind == "other":
            it.pop("slot", None)
        else:
            it["slot"] = {"kind": kind}
        self._refresh_block_items(self.block_items_table.currentRow())
        self._schedule_live_apply(0)

    def _on_item_double(self, r: int):
        _row, b = self._current_block()
        items = (b or {}).get("items") or []
        if 0 <= r < len(items) and is_slot_key(items[r]["key"]):
            self._on_slot_pick()

    def _on_slot_pick(self):
        # « Choisir le capteur… » d'un emplacement : les capteurs qui lui ressemblent en tête
        b, key = self._current_item()
        it = find_item(b, key) if key and is_slot_key(key) else None
        if it is None:
            return None
        label = (it.get("display") or {}).get("name", "")
        pick = self._sensor_picker(taken=set(item_keys(b)), suggest=self._slot_suggestions(slot_kind(it), label),
                                   for_name=label or tr("slot_unnamed"))
        pick.picked.connect(lambda keys, sk=key: self._on_slot_picked(sk, keys))
        pick.popup_at(self.btn_slot_pick if self.slot_box.isVisible() else self.block_items_table)
        return pick

    def _on_slot_picked(self, slot_key: str, keys: list):
        _row, b = self._current_block()
        it = find_item(b, slot_key) if b and b["type"] == "sensors" else None
        key = next((k for k in keys if k), "")
        if it is None or not key or key in item_keys(b):
            return
        self._make_favorites([key])
        it["key"] = key                         # son style et son nom (l'étiquette) restent
        it.pop("slot", None)
        self._refresh_block_items(b["items"].index(it))
        self._refresh_plan()
        self._schedule_live_apply(0)

    def _on_item_to_slot(self, key: str):
        # « Vider (garder un emplacement) » : le capteur quitte ce bloc, sa place reste avec son nom pour étiquette
        _row, b = self._current_block()
        it = find_item(b, key) if b and b["type"] == "sensors" else None
        if it is None or is_slot_key(key) or key == BLOCK_SPACER:
            return
        live = self.available_sensors if isinstance(self.available_sensors, dict) else {}
        shown = resolve_display(it, self._sensor_entries_by_key().get(key), live.get(key))
        i = b["items"].index(it)
        b["items"][i] = slot_from_placement(it, new_slot_key(item_keys(b)), shown["name"],
                                            slot_kind_for_unit((live.get(key) or {}).get("unit", "")))
        self._refresh_block_items(i)
        self._refresh_plan()
        self._schedule_live_apply(0)

    def _on_item_ctx_menu(self, pos):
        # Clic droit sur une ligne : choisir le capteur d'un emplacement, ou vider une ligne en gardant sa place
        t = self.block_items_table
        r = t.rowAt(pos.y())
        _row, b = self._current_block()
        items = (b or {}).get("items") or []
        if not (0 <= r < len(items)) or items[r]["key"] == BLOCK_SPACER:
            return
        t.setCurrentCell(r, ITEM_COL_SENSOR)
        key = items[r]["key"]
        menu = QMenu(t)
        menu.setStyleSheet(MENU_STYLE)
        if is_slot_key(key):
            menu.addAction("⌖  " + tr("btn_slot_pick"), self._on_slot_pick)
        else:
            menu.addAction("⌖  " + tr("act_item_to_slot"), lambda k=key: self._on_item_to_slot(k))
        menu.addSeparator()
        menu.addAction(tr("btn_block_item_remove"), self._on_block_item_remove)
        menu.exec(t.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def _fit_item_columns(self):
        # Colonne Capteur : ses noms en entier si la place le permet, au plus ITEM_SENSOR_SHARE de la place libre
        t = self.block_items_table
        if t is None:
            return
        try:
            free = t.viewport().width() - sum(t.columnWidth(c) for c in (ITEM_COL_ICON, ITEM_COL_EYE, ITEM_COL_DEC,
                                                                         ITEM_COL_UNIT))
            want = t.sizeHintForColumn(ITEM_COL_SENSOR) + 8
            width = max(ITEM_SENSOR_MIN_W, min(want, int(free * ITEM_SENSOR_SHARE)))
            if t.columnWidth(ITEM_COL_SENSOR) != width:
                t.setColumnWidth(ITEM_COL_SENSOR, width)
        except RuntimeError:
            pass                            # tableau déjà détruit (réglages reconstruits)

    def _quiet_cell_widget(self, w: QWidget):
        # Champ d'une ligne : il applique lui-même ses changements (pas de second branchement par _hook_changes) ;
        # une liste ne change à la molette que si on a cliqué dessus, comme les autres réglages
        w.setProperty("_cek_live", True)
        if isinstance(w, QComboBox) and not w.property("_cek_wheel"):
            w.setFocusPolicy(Qt.StrongFocus)
            w.installEventFilter(self)
            w.setProperty("_cek_wheel", True)

    def _sync_item_widgets(self, key: str, it: dict):
        # Champs d'une ligne d'après son affichage dans ce bloc ; ce qui est propre au bloc en jaune pâle
        w = self._item_widgets.get(key)
        if not w:
            return
        disp = clean_display(it.get("display"))
        for x in w.values():
            x.blockSignals(True)
        try:
            show_name = disp.get("show_name", True)
            w["eye"].setChecked(show_name)
            if w["name"].text().strip() != disp.get("name", ""):
                w["name"].setText(disp.get("name", ""))
            w["name"].setEnabled(show_name)
            w["name"].setStyleSheet(f"color: {ACTIVE_TEXT_COLOR};" if disp.get("name") else "")
            w["dec"].setCurrentIndex(max(0, w["dec"].findData(disp.get("decimals"))))
            w["dec"].setStyleSheet(f"color: {ACTIVE_TEXT_COLOR};" if "decimals" in disp else "")
            w["unit"].setChecked(disp.get("show_unit", True))
            w["icon"].set_key(disp.get("icon", ""))
        finally:
            for x in w.values():
                x.blockSignals(False)

    def _selected_item_keys(self, b: dict) -> list:
        # Capteurs des lignes choisies (sans les lignes vides), dans l'ordre du bloc
        rows = sorted({i.row() for i in self.block_items_table.selectionModel().selectedRows()})
        items = (b or {}).get("items") or []
        return [items[r]["key"] for r in rows if 0 <= r < len(items) and items[r]["key"] != BLOCK_SPACER]

    def _on_item_display(self, key: str, field: str, value):
        # Un champ d'une ligne a changé : le nom vaut pour cette ligne ; les cases et les décimales, pour toutes
        # les lignes choisies si la sienne en fait partie
        if self._blocks_updating or self._items_filling:
            return
        _row, b = self._current_block()
        if not b or b["type"] != "sensors":
            return
        keys = [key]
        if field != "name":
            chosen = self._selected_item_keys(b)
            if key in chosen:
                keys = chosen
        for k in keys:
            it = find_item(b, k)
            if it is None:
                continue
            d = dict(it.get("display") or {})
            if field == "decimals" and value is None:
                d.pop("decimals", None)
            else:
                d[field] = value
            d = clean_display(d)
            if d:
                it["display"] = d
            else:
                it.pop("display", None)
            self._sync_item_widgets(k, it)
        if field == "name":
            self._fill_items_simple()       # la liste simple montre le nom tapé
        self._schedule_live_apply(300 if field in ("name", "warn", "crit") else 0)

    def _on_item_row_changed(self):
        if not self._items_filling:
            self._load_item_style()

    def _current_item(self):
        # (bloc de capteurs, clé du capteur choisi dans son tableau) ; clé None : aucun capteur (ligne vide, rien)
        _row, b = self._current_block()
        if not b or b["type"] != "sensors":
            return None, None
        i = self.block_items_table.currentRow()
        key = b["items"][i]["key"] if 0 <= i < len(b["items"]) else None
        return b, (None if key == BLOCK_SPACER else key)

    def _default_sensor_style(self) -> dict:
        return clean_sensor_style(self.config.get("sensors_style"))

    def _other_blocks_with(self, b: dict, key: str) -> list:
        return [ob for ob in self.config.get("blocks") or []
                if ob is not b and ob.get("type") == "sensors" and key in item_keys(ob)]

    def _load_item_style(self):
        # Le panneau « Style de … dans ce bloc » montre le capteur choisi dans la liste du bloc. Champs remplis
        # (style, alerte) : rien n'a changé, rien à appliquer à l'overlay
        if self.item_style_box is None:
            return
        loading, self._fields_loading = self._fields_loading, True
        try:
            self._fill_item_style()
        finally:
            self._fields_loading = loading

    def _fill_item_style(self):
        b, key = self._current_item()
        own = item_style(b, key) if key else None
        self._sync_slot_box(b, key)
        self._blocks_updating = True
        try:
            if key and is_slot_key(key):
                name = ((find_item(b, key) or {}).get("display") or {}).get("name") or tr("slot_unnamed")
                self.item_style_title.setText(tr("item_style_title", name="⌖ " + name))
            elif key:
                self.item_style_title.setText(tr("item_style_title", name=self._sensor_label(key)))
            else:
                self.item_style_title.setText(tr("item_style_none"))
            self.item_style_own_cb.setChecked(own is not None)
            self.item_style_editor.set_style(own if own is not None else self._default_sensor_style())
        finally:
            self._blocks_updating = False
        self._load_item_alert(b, key)
        others = self._other_blocks_with(b, key) if key else []
        self.item_style_own_cb.setEnabled(bool(key))
        self.item_style_editor.setEnabled(own is not None)
        self._sync_item_style_menu()
        self.btn_item_style_reset.setEnabled(bool(key))
        self.btn_item_style_block.setEnabled(bool(key))
        self.btn_item_style_copy.setEnabled(bool(others))
        self.btn_item_style_copy.setToolTip(
            tr("tip_item_style_copy", blocks=", ".join(ob.get("title") or tr("block_untitled") for ob in others))
            if others else tr("tip_item_style_copy_none"))

    def _load_item_alert(self, b, key):
        # Le cadre « Alerte de … dans ce bloc » montre le capteur choisi
        d = clean_display((find_item(b, key) or {}).get("display")) if key else {}
        self._blocks_updating = True
        try:
            self.item_alert_title.setText(tr("item_alert_title", name=self._sensor_label(key)) if key
                                          else tr("item_alert_none"))
            self.item_alert_cb.setChecked(bool(d.get("alert")))
            self.item_warn_spin.setValue(d.get("warn", ALERT_DEFAULTS["warn"]))
            self.item_crit_spin.setValue(d.get("crit", ALERT_DEFAULTS["crit"]))
        finally:
            self._blocks_updating = False
        self._sync_alert_dir()
        for wdg in (self.item_alert_cb, self.item_warn_spin, self.item_crit_spin):
            wdg.setEnabled(bool(key))

    def _sync_alert_dir(self):
        sync_threshold_dir(self.item_alert_dir, self.item_warn_spin.value(), self.item_crit_spin.value())

    def _on_item_alert(self, field: str, value):
        # Case ou seuil de l'alerte : pour toutes les lignes choisies (comme les décimales)
        self._sync_alert_dir()
        _b, key = self._current_item()
        if key:
            self._on_item_display(key, field, value)

    def _set_item_style(self, b: dict, key: str, st):
        # st None : le capteur reprend le style par défaut dans ce bloc
        it = find_item(b, key)
        if it is None:
            return
        if st is None:
            it.pop("style", None)
        else:
            it["style"] = clean_sensor_style(st)

    def _after_item_style(self):
        i = self.block_items_table.currentRow()
        self._refresh_block_items(i)
        self._schedule_live_apply(0)

    def _style_targets(self, b: dict, key: str) -> list:
        # Capteurs que touche le style : toutes les lignes choisies (Ctrl + clic, Maj + clic) si celle du capteur en
        # fait partie, sinon lui seul
        chosen = self._selected_item_keys(b)
        return chosen if key in chosen else [key]

    def _on_item_style_own(self, on: bool):
        if self._blocks_updating:
            return
        b, key = self._current_item()
        if not key:
            return
        # Coché : le capteur part du style par défaut, qu'on change ensuite ; décoché : retour au style par défaut
        for k in self._style_targets(b, key):
            if on and item_style(b, k) is not None:
                continue            # un capteur choisi qui a déjà son style le garde
            self._set_item_style(b, k, self._default_sensor_style() if on else None)
        self._after_item_style()

    def _on_item_style_edited(self):
        if self._blocks_updating:
            return
        b, key = self._current_item()
        old = item_style(b, key) if key else None
        if old is None:
            return
        new = self.item_style_editor.style()
        # Seul ce qui vient de changer passe aux autres capteurs choisis : chacun garde le reste de son style
        changed = {k: v for k, v in clean_sensor_style(new).items() if clean_sensor_style(old).get(k) != v}
        for k in self._style_targets(b, key):
            if k == key:
                self._set_item_style(b, k, new)
            elif changed:
                self._set_item_style(b, k, dict(item_style(b, k) or self._default_sensor_style(), **changed))
        grow_block_for_items(self.config.get("blocks") or [], b)       # unité passée au-dessus ou en dessous
        self._mark_own_styles(b)
        self._schedule_live_apply(300)

    def _mark_own_styles(self, b: dict):
        # Point « style propre » des lignes du tableau remis à jour sans refaire le tableau
        t = self.block_items_table
        for r, it in enumerate(b.get("items") or []):
            cell = t.item(r, ITEM_COL_SENSOR) if r < t.rowCount() else None
            if cell is not None and it.get("key") != BLOCK_SPACER:
                cell.setIcon(self._dot_icons[it.get("style") is not None])

    def _on_item_style_reset(self):
        b, key = self._current_item()
        if key:
            for k in self._style_targets(b, key):
                self._set_item_style(b, k, None)
            self._after_item_style()

    def _sync_item_style_menu(self):
        # Actions permises de « Style par défaut ▾ », selon le style du capteur choisi (à l'ouverture du menu aussi)
        b, key = self._current_item()
        own = item_style(b, key) if key else None
        dflt = self._default_sensor_style()
        self.act_style_follow.setEnabled(own is not None)
        self.act_style_make_default.setEnabled(own is not None and clean_sensor_style(own) != dflt)
        self.act_style_factory.setEnabled(dflt != clean_sensor_style(dict(DEFAULT_SENSOR_STYLE)))

    def _count_default_followers(self) -> int:
        # Capteurs placés sans style perso (ils suivent le style par défaut), dans tous les blocs
        return sum(1 for ob in self.config.get("blocks") or [] if ob.get("type") == "sensors"
                   for it in ob.get("items", []) if it["key"] != BLOCK_SPACER and "style" not in it)

    def _confirm_default_style(self) -> tuple[bool, bool]:
        # Changer le style par défaut touche tous les capteurs sans style perso, dans tous les blocs : on le dit.
        # (accepté, aussi dans les autres overlays) ; la case est grisée tant que le profil n'a qu'un overlay
        box = QMessageBox(self)
        box.setWindowTitle(tr("confirm_style_default_title"))
        box.setText(tr("confirm_style_default", n=self._count_default_followers()))
        box.setIcon(QMessageBox.Question)
        others = QCheckBox(tr("cb_style_all_overlays"))
        several = len(profile_overlays(self.config)) > 1 and can_manage_overlays()
        others.setEnabled(several)
        others.setToolTip(tr("tip_style_all_overlays") if several else tr("tip_style_all_overlays_one"))
        box.setCheckBox(others)
        ok_btn = box.addButton(tr("btn_style_default_ok"), QMessageBox.AcceptRole)
        box.addButton(tr("btn_cancel"), QMessageBox.RejectRole)
        box.exec()
        accepted = box.clickedButton() is ok_btn
        also = accepted and several and others.isChecked()
        box.deleteLater()
        return accepted, also

    def _change_default_style(self, st: dict) -> bool:
        accepted, also = self._confirm_default_style()
        if not accepted:
            return False
        self.config["sensors_style"] = clean_sensor_style(st)
        if also and set_style_in_other_overlays(self.config, self.config["sensors_style"]):
            host = self._host()
            if host is not None:
                save_config(host.config)        # les autres overlays sont écrits tout de suite
        return True

    def _on_item_style_make_default(self):
        # Le style de ce capteur devient le style par défaut ; lui et les autres lignes choisies le suivent, sans
        # style à eux
        b, key = self._current_item()
        own = item_style(b, key) if key else None
        if own is None or not self._change_default_style(own):
            return
        for k in self._style_targets(b, key):
            self._set_item_style(b, k, None)
        self._after_item_style()

    def _on_style_factory(self):
        # Le style par défaut des capteurs revient à celui de CEKOverlay (DEFAULT_SENSOR_STYLE)
        if self._change_default_style(dict(DEFAULT_SENSOR_STYLE)):
            self._after_item_style()

    def _on_item_style_to_block(self):
        # Tous les capteurs du bloc prennent le style de celui-ci (le sien, ou le style par défaut)
        b, key = self._current_item()
        if not key:
            return
        st = item_style(b, key)
        for k in item_keys(b):
            if k != BLOCK_SPACER:
                self._set_item_style(b, k, st)
        self._after_item_style()

    def _on_item_style_copy(self):
        # Ce capteur prend le même style dans les autres blocs où il est placé
        b, key = self._current_item()
        if not key:
            return
        st = item_style(b, key)
        for ob in self._other_blocks_with(b, key):
            self._set_item_style(ob, key, st)
        self._after_item_style()
