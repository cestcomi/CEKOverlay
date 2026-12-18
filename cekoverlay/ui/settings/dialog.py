# Fenêtre des réglages : partie centrale (construction, application immédiate, Défaire / Refaire, langue,
# OK). Chaque onglet est dans son fichier : tab_*.py et block_editors.py

import json
import traceback

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.backgrounds import bg_framing
from cekoverlay.blocks import block_of_type
from cekoverlay.config import autostart_other_program, set_autostart
from cekoverlay.paths import _deep_copy, log_once
from cekoverlay.plan import clean_plan, fit_block_pos, grow_block_by
from cekoverlay.texts import get_language, load_logo_pixmap, power_icon, set_language, set_number_format, tr
from cekoverlay.ui import overlay as overlay_mod  # circulaire : voir overlay_mod.CEKOverlayWindow
from cekoverlay.ui.settings.base import (
    BLOCKS_TAB_INDEX,
    HISTORY_CLICK_MS,
    HISTORY_MAX,
    PROFILES_TAB_INDEX,
    SYSTEM_TAB_INDEX,
)
from cekoverlay.ui.settings.block_editors import BlockEditorsMixin
from cekoverlay.ui.settings.block_inspector import BlockInspectorMixin
from cekoverlay.ui.settings.overlay_manage import OverlaysMixin
from cekoverlay.ui.settings.tab_blocks import BlocksTabMixin
from cekoverlay.ui.settings.tab_help import HelpTabMixin
from cekoverlay.ui.settings.tab_profiles import ProfilesTabMixin
from cekoverlay.ui.settings.tab_schedule import ScheduleTabMixin
from cekoverlay.ui.settings.tab_sensors import SensorsTabMixin
from cekoverlay.ui.settings.tab_system import SystemTabMixin
from cekoverlay.ui.settings.tab_window import WindowTabMixin
from cekoverlay.ui.theme import PROFILE_PILL_BG, PROFILE_PILL_BORDER, tips_paused
from cekoverlay.ui.widgets import ColorButton, InspectorTabs, align_panel_forms, cap_field_widths
from cekoverlay.usb_optional import usb_hooks
from cekoverlay.version import APP_DISPLAY_NAME, APP_VERSION


def bottom_bar(host: QWidget, left: QWidget | None, right: list) -> QHBoxLayout:
    # Barre du bas des réglages : `left` à gauche, les boutons `right`
    # à droite (None = espace de 16 px). Renvoie la mise en page de droite.
    g = QHBoxLayout(host)
    g.setContentsMargins(0, 0, 0, 0)
    g.setSpacing(8)
    if left is not None:
        g.addWidget(left)
    g.addStretch(1)
    for b in right:
        if b is None:
            g.addSpacing(16)
        else:
            g.addWidget(b)
    return g


class SettingsDialog(SensorsTabMixin, BlocksTabMixin, BlockInspectorMixin, BlockEditorsMixin, WindowTabMixin,
                     ProfilesTabMixin, SystemTabMixin, HelpTabMixin, OverlaysMixin, ScheduleTabMixin, QDialog):
    # Fenêtre des réglages : la partie centrale est ici, chaque onglet dans son fichier (tab_*.py)
    config_changed = Signal(dict)
    quit_requested = Signal()
    guide_new_blocks = True     # un bloc ajouté ouvre ce qu'il faut choisir (les tests l'éteignent hors de sa série)

    def __init__(self, config: dict, available_sensors: dict[str, dict], parent=None):
        super().__init__(parent)
        # Champs et état qui n'existent qu'une fois leur onglet ou leur panneau construit : déclarés ici, une
        # faute de frappe dans un nom lève une erreur au lieu de rendre None
        self._live_pending_delay = None
        self._hotkey_text = None
        self._restore_light_used = False
        self._profiles_cache = {}
        self._items_stale = False
        self._text_font_family = ""
        self._filter_timer = None
        self._blocks_updating = False
        self._next_hotkey_text = None
        self._sensors_auto_w = None
        self.hotkey_status = None
        self.next_hotkey_status = None
        self.sensor_filter_status = None
        self.btn_block_add = None
        self.btn_ok = None
        self.btn_quit = None
        self.btn_undo = None
        self.btn_redo = None
        self.btn_revert = None
        self._profiles_tab = None
        self.blocks_ws_ov_card = None
        self.plan_w_spin = None
        self.plan_h_spin = None
        self.no_source_note = None
        self.sensors_no_source_note = None
        self.bg_window = None
        self.block_bg_window = None
        self._sources_timer = None
        self._sources_late_timer = None
        self._sources_reload_timer = None
        self.source_cbs = None
        self._panel_ctrls = None
        self._local_ui_state = None
        self._sensor_filter = None
        self.block_content_stack = None
        self.block_hidden_banner = None
        self.models_window = None
        self._duo_rows = {}
        self._text_grow_ids = set()
        self._image_fit_ids = set()
        self._panel_loading = None
        self._graph_c2 = None
        self._gauge_rows = None
        self.blocks_list = None
        self._clock_form = None
        self._dt_loading = None
        self.date_preview = None
        self.clock_preview = None
        self._text_loading = None
        self._panel_holder = None
        self._place_updating = False
        self.block_place_spins = None
        self.block_sections = None
        self.items_window = None
        self._items_select = None
        self.block_items_simple = None
        self.block_items_table = None
        self.item_style_box = None
        self.blocks_ws = None
        self._items_store = None
        self.bottom_bar = None
        self._live_paused = None
        self._shown_nf = None
        self._blocks_fav_sig = None
        self._content = None
        self._ws_keep = None
        self.sensors_table = None
        self._live_timer = None
        self._models_block_id = None
        self._ordered_keys = None
        self.active_profile_label = None
        self._sched_time_timer = None
        self._sched_widgets = []
        self._sources_late_pending = None
        self._sources_late_left = 1
        self._sources_late_ticks = 1
        self.sensor_filter_sep = None
        self.btn_clear_filters = None
        self._sensors_extra_w = 0
        self.sensors_side = None
        self.sensors_grip = None
        self.autostart_other_note = None
        self.source_states = None
        self.img_zoom_slider = None
        self.img_info = None
        # Fenêtre Windows classique : Réduire, Agrandir / Niveau inférieur, Fermer
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setWindowFlag(Qt.WindowMinimizeButtonHint, True)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.resize(900, 620)
        self.setMinimumSize(480, 340)
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._content: QWidget | None = None
        self._autostart_state: bool | None = None
        self.config = _deep_copy(config)
        self.available_sensors = available_sensors
        self._ordered_keys: list[str] = []
        self._init_ordered_keys()
        # Application immédiate : chaque changement part vers l'overlay après un court délai
        # (regroupe la frappe et les curseurs en une seule étape d'historique)
        self._live_timer = QTimer(self)
        self._live_timer.setSingleShot(True)
        self._live_timer.timeout.connect(self._live_apply)
        self._live_sig: str | None = None
        self._applied_autostart: tuple | None = None
        self._restoring = False
        self._fields_loading = False         # champs remplis avec le bloc choisi : rien à appliquer
        self._hist: list[dict] = []
        self._hist_idx = -1
        # Guide d'un bloc neuf : étape de l'ajout, que les choix faits dans ses fenêtres complètent (un seul Défaire)
        self._guide_hist: int | None = None
        self._guide_open = 0
        self._guide_bid = None
        self._guide_gen = 0
        # Décalage de la fenêtre de l'overlay fait avec une étape (« Cadre aux blocs ») : la position de la fenêtre
        # n'est pas un réglage, Défaire et Refaire la décalent d'autant
        self._pending_win_shift = None
        self._dropped_shift = (0, 0)              # décalages des étapes retirées en tête de l'historique
        self._hist_from = None
        self._initial_state: dict | None = None
        # Clics rapides sur Défaire / Refaire : l'étape avance à chaque clic, la fenêtre n'est rétablie qu'une fois,
        # quand les clics s'arrêtent
        self._hist_pending = False
        self._hist_timer = QTimer(self)
        self._hist_timer.setSingleShot(True)
        self._hist_timer.timeout.connect(self._apply_pending_history)

        self._apply_modern_theme()
        self._build_ui()
        self._reset_history()
        # Barre du bas (gardée hors du contenu reconstruit) : Entrée dans un champ ne ferme pas les réglages
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
            b.setDefault(False)

        # Raccourcis de l'historique (dans un champ de texte, Ctrl+Z défait d'abord la frappe)
        for seq, slot in ((QKeySequence(QKeySequence.Undo), self._undo_click),
                          (QKeySequence("Ctrl+Y"), self._redo_click), (QKeySequence("Ctrl+Shift+Z"), self._redo_click)):
            QShortcut(seq, self, slot)

    def _apply_modern_theme(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #161A23;
                color: #E6EDF7;
            }
            QTabWidget::pane {
                border: 1px solid #2A3142;
                border-radius: 8px;
                background-color: #1B202C;
            }
            QTabBar::tab {
                background-color: #161A23;
                color: #9AA5B8;
                padding: 9px 18px;
                margin-right: 4px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                border: 1px solid transparent;
            }
            QTabBar::tab:selected {
                background-color: #1B202C;
                color: #FDE68A;
                border-color: #2A3142;
                border-bottom: 2px solid #FDE68A;
                font-weight: bold;
            }
            QTabBar::tab:!selected:hover {
                color: #E6EDF7;
            }
            QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
                background-color: #12151C;
                color: #E6EDF7;
                border: 1px solid #2F384D;
                border-radius: 5px;
                padding: 5px 8px;
            }
            QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
                border-color: #4EA8DE;
            }
            QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {
                background-color: #1B202C;
                color: #555F73;
                border-color: #232A38;
            }
            QPushButton:disabled {
                background-color: #1E2433;
                color: #555F73;
                border-color: #2A3142;
            }
            QPushButton#segBtn {
                border-radius: 0px;
                min-width: 72px;
            }
            QPushButton#segBtn:checked {
                background-color: #1E3A5F;
                border-color: #4EA8DE;
                color: #FFFFFF;
                font-weight: bold;
            }
            QPushButton#segBtn:checked:disabled {
                background-color: #1E2433;
                border-color: #2A3142;
                color: #555F73;
            }
            QLabel:disabled {
                color: #555F73;
            }
            QCheckBox:disabled {
                color: #555F73;
            }
            QPushButton {
                background-color: #252C3D;
                color: #E6EDF7;
                border: 1px solid #384259;
                border-radius: 6px;
                padding: 6px 14px;
            }
            QPushButton:hover {
                background-color: #30394F;
            }
            QPushButton#primaryBtn {
                background-color: #2563EB;
                border-color: #2563EB;
                color: #FFFFFF;
                font-weight: bold;
            }
            QPushButton#primaryBtn:hover {
                background-color: #1D4ED8;
            }
            QPushButton#quitBtn {
                background-color: #B91C1C;
                border-color: #EF4444;
                color: #FFFFFF;
                font-weight: bold;
                padding: 6px 14px;
            }
            QPushButton#quitBtn:hover {
                background-color: #DC2626;
                border-color: #F87171;
            }
            QTextBrowser, QPlainTextEdit {
                background-color: #12151C;
                color: #E6EDF7;
                border: 1px solid #2F384D;
                border-radius: 6px;
                padding: 8px;
            }
            QListWidget {
                background-color: #151922;
                border: 1px solid #2A3142;
                border-radius: 6px;
            }
            QTableWidget {
                background-color: #12151C;
                alternate-background-color: #171B24;
                gridline-color: #252C3D;
                border: 1px solid #2A3142;
                border-radius: 6px;
            }
            QHeaderView::section {
                background-color: #1E2433;
                color: #C7D1E0;
                padding: 6px;
                border: none;
                border-bottom: 1px solid #2E374D;
                font-weight: bold;
            }
        """)

    def _build_header(self) -> QWidget:
        # Bandeau : logo à gauche, nom + version à droite, fine ligne de séparation dessous
        header = QWidget()
        outer = QVBoxLayout(header)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)

        # 3 colonnes de même largeur : la pastille du profil actif reste au centre de la fenêtre
        row = QGridLayout()
        row.setContentsMargins(2, 0, 2, 0)
        for c in range(3):
            row.setColumnStretch(c, 1)

        left = QHBoxLayout()
        pm = load_logo_pixmap(self.devicePixelRatioF())
        if pm is not None:
            logo = QLabel()
            logo.setPixmap(pm)
            logo.setStyleSheet("background: transparent; border: none;")
            left.addWidget(logo)
        left.addStretch()
        row.addLayout(left, 0, 0)

        # Pastille discrète (pas cliquable) : « Profil actif : » + nom en jaune pâle
        self.active_profile_label = QLabel()
        self.active_profile_label.setObjectName("profilePill")
        self.active_profile_label.setTextFormat(Qt.RichText)
        self.active_profile_label.setStyleSheet(
            f"QLabel#profilePill {{ background-color: {PROFILE_PILL_BG}; border: 1px solid {PROFILE_PILL_BORDER};"
            " border-radius: 11px; padding: 3px 14px; }")
        row.addWidget(self.active_profile_label, 0, 1, Qt.AlignCenter)
        self._update_active_profile_label()

        right = QHBoxLayout()
        right.addStretch()
        name_lbl = QLabel(APP_DISPLAY_NAME)
        name_lbl.setStyleSheet("font-size: 15px; font-weight: bold; color: #E6EDF7; background: transparent;")
        ver_lbl = QLabel(f"v{APP_VERSION}")
        ver_lbl.setStyleSheet("font-size: 13px; color: #8D99AE; background: transparent;")
        right.addWidget(name_lbl)
        right.addSpacing(6)
        right.addWidget(ver_lbl)
        row.addLayout(right, 0, 2)
        outer.addLayout(row)

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet("QFrame { background-color: #2F3B52; border: none; }")
        outer.addWidget(sep)
        return header

    def _build_ui(self):
        self.setWindowTitle(tr("dlg_title", name=APP_DISPLAY_NAME))
        self._content = QWidget()
        self._outer.insertWidget(0, self._content, 1)     # la barre du bas, gardée, reste dessous
        root = QVBoxLayout(self._content)
        root.setContentsMargins(14, 14, 14, 0)
        root.setSpacing(10)

        root.addWidget(self._build_header())

        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        # L'onglet Capteurs se construit avant Système : il lit les sources dans la config, pas dans les cases de
        # l'ancien contenu (après Défaire, elles ont encore l'état d'avant)
        self.source_cbs = None
        self.tabs.addTab(self._scrollable(self._build_sensors_tab()), tr("tab_sensors"))
        # Pas de défilement autour de l'espace des blocs : le plan prend la place, l'inspecteur défile seul
        # Les conteneurs sont mis à leur place avant d'être remplis : Qt ne refait pas le style de tout le panneau à
        # chaque étage où on le range (≈ 0,4 s de gagnés à l'ouverture)
        page = QWidget()
        self.tabs.addTab(page, tr("tab_blocks"))
        self._build_blocks_tab(page)
        self.tabs.addTab(self._scrollable(self._build_schedule_tab()), tr("tab_schedule"))
        self.tabs.addTab(self._scrollable(self._build_profiles_tab()), tr("tab_profiles"))
        self.tabs.addTab(self._scrollable(self._build_system_tab()), tr("tab_system"))
        if usb_hooks is not None:                    # écran USB (EXPÉRIMENTAL) : absent sans son dossier
            self.tabs.addTab(self._scrollable(usb_hooks.settings_tab(self)), tr("row_usb_screen"))
        self.tabs.addTab(self._build_help_tab(), tr("tab_help"))
        self.tabs.currentChanged.connect(self._on_tab_changed)

        self._build_bottom_bar()

        self._profiles_tab = self.tabs.widget(PROFILES_TAB_INDEX)
        self._hook_changes(self._content)
        # Les parties de la fenêtre « Capteurs du bloc » attendent dans leur réserve : branchées dès maintenant
        self._hook_changes(self._items_store)
        cap_field_widths(self._content)
        cap_field_widths(self.blocks_ws)
        cap_field_widths(self._items_store)
        # Panneau d'un bloc et fenêtre « Capteurs du bloc » : mêmes colonnes de libellés (pas « Fenêtre et fond » : ses
        # longues cases élargiraient l'inspecteur et serreraient le plan)
        for root in (self.blocks_ws.panel, self._items_store):
            align_panel_forms(root)
        self._update_history_buttons()

    def _build_bottom_bar(self):
        # Barre du bas (Quitter, Défaire, Refaire, Tout défaire, OK) : construite une fois, hors du contenu que
        # Défaire et la langue reconstruisent (elle ne disparaît jamais) ; ses textes suivent la langue
        if self.bottom_bar is not None:
            for btn, text, tip in ((self.btn_quit, "btn_quit", ""), (self.btn_undo, "btn_undo", "tip_undo"),
                                   (self.btn_redo, "btn_redo", "tip_redo"),
                                   (self.btn_revert, "btn_revert_all", "tip_revert_all"),
                                   (self.btn_ok, "btn_ok", "tip_ok_live")):
                btn.setText(tr(text))
                if tip:
                    btn.setToolTip(tr(tip))
            return
        self.btn_quit = QPushButton(tr("btn_quit"))
        self.btn_quit.setObjectName("quitBtn")
        self.btn_quit.setIcon(power_icon())
        self.btn_quit.setIconSize(QSize(15, 15))
        self.btn_quit.setMinimumWidth(120)      # aussi large que « OK »
        self.btn_quit.clicked.connect(self._request_quit)

        # Tout s'applique tout de suite ; l'historique (Défaire / Refaire) permet de revenir
        self.btn_undo = QPushButton(tr("btn_undo"))
        self.btn_undo.setToolTip(tr("tip_undo"))
        self.btn_undo.clicked.connect(self._undo_click)
        self.btn_redo = QPushButton(tr("btn_redo"))
        self.btn_redo.setToolTip(tr("tip_redo"))
        self.btn_redo.clicked.connect(self._redo_click)
        self.btn_revert = QPushButton(tr("btn_revert_all"))
        self.btn_revert.setToolTip(tr("tip_revert_all"))
        self.btn_revert.clicked.connect(self._revert_all)

        self.btn_ok = QPushButton(tr("btn_ok"))
        self.btn_ok.setObjectName("primaryBtn")
        self.btn_ok.setToolTip(tr("tip_ok_live"))
        self.btn_ok.clicked.connect(self._save_and_close)
        self.btn_ok.setMinimumWidth(120)        # aussi large que les autres boutons (son texte est court)

        # Barre du bas : Quitter à gauche, Défaire / Refaire / Tout défaire / OK à droite
        self.bottom_bar = QWidget()
        bottom_bar(self.bottom_bar, self.btn_quit, [self.btn_undo, self.btn_redo, self.btn_revert, None, self.btn_ok])
        self.bottom_bar.layout().setContentsMargins(14, 10, 14, 14)
        self._outer.addWidget(self.bottom_bar)

    def _request_quit(self):
        self._flush_live()
        self.quit_requested.emit()

    # -- application immédiate ----------------------------------------------------------
    def _hook_exclusions(self) -> list:
        # Ce qui ne passe pas par l'application immédiate commune : filtres, boutons d'action, onglet Profils,
        # carte Overlay (choix et gestion des overlays), taille de l'overlay (suivie par l'espace des blocs), aide
        # (sa recherche et son sommaire ne changent aucun réglage)
        names = ("sensor_filter_status", "btn_clear_filters", "btn_block_add",
                 "btn_ok", "btn_quit", "btn_undo", "btn_redo", "btn_revert",
                 "_profiles_tab", "blocks_ws_ov_card",
                 "plan_w_spin", "plan_h_spin", "help_pane")
        return [w for w in (getattr(self, n, None) for n in names) if w is not None]

    def _hook_changes(self, root: QWidget | None):
        # Branche chaque champ sur l'application immédiate (une seule fois par champ)
        if root is None:
            return
        excluded = self._hook_exclusions()
        widgets = [root] + root.findChildren(QWidget)
        for w in widgets:
            # Entrée dans un champ ne doit pas « cliquer » un bouton (ex. : effacer les filtres des capteurs)
            if isinstance(w, QPushButton) and w.autoDefault():
                w.setAutoDefault(False)
                w.setDefault(False)
            # Molette : une liste, une case numérique ou un curseur ne change que si on a cliqué dessus ;
            # sinon la molette fait défiler la page (évite de changer un réglage par mégarde)
            if isinstance(w, (QComboBox, QAbstractSpinBox, QSlider)) and not w.property("_cek_wheel"):
                w.setFocusPolicy(Qt.StrongFocus)
                w.installEventFilter(self)
                w.setProperty("_cek_wheel", True)
            if w.property("_cek_live"):
                continue
            if any(x is w or x.isAncestorOf(w) for x in excluded):
                continue
            if isinstance(w, QLineEdit):
                w.textChanged.connect(lambda *_a: self._schedule_live_apply(300))
            elif isinstance(w, (QSlider, QSpinBox, QDoubleSpinBox)):
                w.valueChanged.connect(lambda *_a: self._schedule_live_apply(300))
            elif isinstance(w, QComboBox):
                w.currentIndexChanged.connect(lambda *_a: self._schedule_live_apply(0))
            elif isinstance(w, (QCheckBox, QRadioButton)):
                w.toggled.connect(lambda *_a: self._schedule_live_apply(0))
            elif isinstance(w, QAbstractButton):
                w.clicked.connect(lambda *_a: self._schedule_live_apply(0))
            else:
                continue
            w.setProperty("_cek_live", True)

    def eventFilter(self, obj, event):
        # Molette sur un champ qui n'a pas le focus : l'événement est refusé (ignore) et passe au parent,
        # qui fait défiler l'onglet ; le réglage ne change pas
        if event.type() == QEvent.Wheel and isinstance(obj, (QComboBox, QAbstractSpinBox, QSlider)) \
                and not obj.hasFocus():
            event.ignore()
            return True
        return super().eventFilter(obj, event)

    def _schedule_live_apply(self, delay: int = 300):
        if self._restoring or self._fields_loading:
            return
        # Frappe et curseurs : chaque mouvement relance l'attente (une seule étape à la fin) ;
        # mais une application immédiate déjà prévue n'est pas repoussée par un délai plus long
        delay = max(0, int(delay))
        pending = delay if self._live_pending_delay is None else self._live_pending_delay
        if self._live_timer.isActive() and pending < delay:
            return
        self._live_pending_delay = delay
        self._live_timer.start(delay)

    def _flush_live(self):
        # Applique tout de suite ce qui attend encore (avant Défaire, OK, fermeture, changement de profil)
        self._apply_pending_history()
        timer = self._sched_time_timer
        if timer is not None and timer.isActive():
            timer.stop()
            self._sched_harvest()           # heure d'une alarme encore en attente
        self._live_timer.stop()
        self._live_apply()

    @staticmethod
    def _cfg_sig(cfg: dict, drop_window=("x", "y", "width", "height")) -> str:
        # Empreinte des réglages, sans ce qui ne vient pas du dialogue (géométrie, profil actif, taille du dialogue)
        c = {k: v for k, v in cfg.items() if k not in ("settings_size", "ui_state", "sensors_filter", "active_profile")}
        c["window"] = {k: v for k, v in (cfg.get("window") or {}).items() if k not in drop_window}
        return json.dumps(c, sort_keys=True, default=str)

    def _apply_autostart(self, auto: tuple):
        # Case « Démarrer avec Windows » et délai. Quand le démarrage lance une autre copie de CEKOverlay,
        # changer seulement le délai (ou le défaire) ne la remplace pas par celle-ci : seule la case le fait
        before = self._applied_autostart
        if before is not None and auto[0] and before[0] and autostart_other_program():
            return
        set_autostart(auto[0], auto[1])
        self._refresh_autostart_note()

    def _live_apply(self):
        if self._restoring or self._content is None or self._live_paused:
            return
        self._apply_pending_history()
        try:
            cfg = self._snapshot_config()
            delay = cfg["window"]["autostart_delay"]
            auto = (bool(self._autostart_state), int(delay))
            if self._applied_autostart is not None and auto != self._applied_autostart:
                self._apply_autostart(auto)
            self._applied_autostart = auto
            sig = self._cfg_sig(cfg)
            if sig != self._live_sig:
                self._live_sig = sig
                self.config_changed.emit(_deep_copy(cfg))
                self._adopt_host_geometry()
                self._adopt_host_positions()    # places données par l'overlay aux nouveaux blocs
                if self._grow_text_blocks() | self._fit_image_blocks():
                    # Un bloc de texte s'est allongé, un bloc image a pris la taille de son image : l'overlay reçoit
                    # les nouvelles places (même étape d'historique)
                    cfg = self._snapshot_config()
                    self._live_sig = self._cfg_sig(cfg)
                    self.config_changed.emit(_deep_copy(cfg))
                    self._adopt_host_geometry()
            self._record_state()
            self._refresh_block_labels()
            self._refresh_plan()        # le plan suit chaque changement (bloc ajouté, masqué, déplacé…)
            self._sync_color_previews()
        except Exception:
            log_once("Application immédiate des réglages :\n" + traceback.format_exc())

    def _grow_text_blocks(self) -> bool:
        # Blocs de texte modifiés : s'ils ne tiennent plus sur l'overlay, ils s'allongent jusqu'à leur hauteur
        # minimale (jamais raccourcis tout seuls ; ceux du dessous descendent)
        ids, self._text_grow_ids = self._text_grow_ids or set(), set()
        host = self._host()
        if not ids or host is None:
            return False
        grown = False
        blocks = self.config.get("blocks") or []
        for b in blocks:
            if b.get("id") in ids and b.get("type") == "text" and b.get("pos"):
                grown |= grow_block_by(blocks, b, host.text_block_missing_rows(b["id"]))
        return grown

    def _fit_image_blocks(self) -> bool:
        # Blocs image passés en « Centrer (taille d'origine) » : ils prennent la taille de leur image (comme
        # « Ajuster au contenu »)
        ids, self._image_fit_ids = self._image_fit_ids or set(), set()
        host = self._host()
        if not ids or host is None:
            return False
        changed = False
        blocks = self.config.get("blocks") or []
        for b in blocks:
            if b.get("id") not in ids or b.get("type") != "image" or not b.get("pos"):
                continue
            size = host.fit_block_to_content(b["id"])
            if not size:
                continue
            old = list(b["pos"])
            fit_block_pos(blocks, b, size)
            changed |= b["pos"] != old
        return changed

    # -- historique (Défaire / Refaire / Tout défaire) -----------------------------------
    def _capture_state(self) -> dict:
        host = self._host()
        if host is not None:
            host._sync_geometry_to_config()
            cfg = _deep_copy(host.config)
        else:
            cfg = _deep_copy(self.config)
        auto = bool(self._autostart_state) if self._autostart_state is not None else None
        # La position seule ne fait pas une étape : déplacer l'overlay à la souris n'est pas un réglage
        key = self._cfg_sig(cfg, ("x", "y")) + f"|{auto}"
        return {"cfg": cfg, "autostart": auto, "key": key}

    def _reset_history(self):
        # À l'ouverture et après un changement de profil : l'historique repart de l'état actuel
        self._live_timer.stop()
        try:
            cfg = self._snapshot_config()
            self._live_sig = self._cfg_sig(cfg)
            self._applied_autostart = (bool(self._autostart_state), int(cfg["window"]["autostart_delay"]))
        except Exception:
            log_once("Historique des réglages :\n" + traceback.format_exc())
        st = self._capture_state()
        self._initial_state = st
        self._hist = [st]
        self._hist_idx = 0
        self._pending_win_shift = None
        self._dropped_shift = (0, 0)
        self._update_history_buttons()

    def _record_state(self):
        if self._restoring or not self._hist:
            return
        st = self._capture_state()
        cur = self._hist[self._hist_idx]
        if st["key"] == cur["key"]:
            # Rien n'a changé : un décalage de fenêtre en attente n'appartient à aucune étape
            self._pending_win_shift = None
            return
        if (self._guide_hist is not None and self._guide_hist == self._hist_idx > 0
                and self._guide_only_block(cur["cfg"], st["cfg"])):
            if "win_shift" in cur:
                st["win_shift"] = cur["win_shift"]
            if self._pending_win_shift:
                # Fondu dans l'ajout du bloc : son décalage s'ajoute à celui de cette étape
                old = st.get("win_shift") or (0, 0)
                st["win_shift"] = (old[0] + self._pending_win_shift[0], old[1] + self._pending_win_shift[1])
            self._pending_win_shift = None
            self._hist[self._hist_idx] = st
            self._update_history_buttons()
            return
        del self._hist[self._hist_idx + 1:]       # un nouveau changement efface ce qui pouvait être refait
        if self._pending_win_shift:
            st["win_shift"] = self._pending_win_shift
        self._pending_win_shift = None
        self._hist.append(st)
        if len(self._hist) > HISTORY_MAX + 1:
            del self._hist[0]
            # La première étape gardée devient le point de départ : son décalage de fenêtre est retenu à part, pour
            # que « Tout défaire » remette encore la fenêtre à sa place d'ouverture
            sx, sy = self._hist[0].get("win_shift", (0, 0))
            self._dropped_shift = (self._dropped_shift[0] + sx, self._dropped_shift[1] + sy)
        self._hist_idx = len(self._hist) - 1
        self._update_history_buttons()

    def _guide_only_block(self, before: dict, after: dict) -> bool:
        # Pendant le guide d'un bloc neuf, seul un changement de ce bloc complète l'étape d'ajout ; tout autre
        # changement (un autre bloc déplacé, un réglage de la fenêtre) est une étape à lui et arrête le guide
        bid = self._guide_bid
        # Un capteur choisi devient un favori ; le bloc qui change de taille pousse ceux posés sous lui et change la
        # taille de l'overlay : ce sont des suites du choix
        mine = [next((b for b in c.get("blocks", []) if b.get("id") == bid), None) for c in (before, after)]
        moved = mine[0] != mine[1]
        others = [{k: ({n: x for n, x in v.items() if not (moved and n in ("width", "height"))}
                       if k == "window" and isinstance(v, dict) else v)
                   for k, v in c.items() if k not in ("blocks", "selected_sensors")} for c in (before, after)]
        rest = [[{k: v for k, v in b.items() if not (moved and k == "pos")}
                 for b in c.get("blocks", []) if b.get("id") != bid] for c in (before, after)]
        if others[0] == others[1] and rest[0] == rest[1]:
            return True
        self._guide_hist = None
        return False

    def _update_history_buttons(self):
        if self.btn_undo is None:
            return
        n = len(self._hist)
        self.btn_undo.setEnabled(self._hist_idx > 0)
        self.btn_redo.setEnabled(0 <= self._hist_idx < n - 1)
        cur = self._hist[self._hist_idx] if 0 <= self._hist_idx < n else None
        init = self._initial_state
        self.btn_revert.setEnabled(bool(cur and init and cur["key"] != init["key"]))

    def _undo_click(self):
        self._step_history(-1)

    def _redo_click(self):
        self._step_history(1)

    def _step_history(self, step: int):
        # Bouton ou raccourci : l'étape avance tout de suite (boutons à jour), le rétablissement attend la fin des
        # clics rapides (un seul pour plusieurs clics)
        if not self._hist_pending:
            self._flush_live()
        self._guide_hist = None
        j = self._hist_idx + step
        if not 0 <= j < len(self._hist):
            return
        if not self._hist_pending:
            self._hist_from = self._hist_idx
        self._hist_idx = j
        self._hist_pending = True
        self._update_history_buttons()
        self._hist_timer.start(HISTORY_CLICK_MS)

    def _apply_pending_history(self):
        # Rétablit l'étape où les clics se sont arrêtés (avant toute autre action : OK, fermeture, changement…)
        if not self._hist_pending:
            return
        self._hist_pending = False
        self._hist_timer.stop()
        self._restore_state(self._hist[self._hist_idx])
        self._shift_host_between(self._hist_from, self._hist_idx)
        self._hist_from = None
        self._sync_current_state()

    def _steps_shift(self, lo: int, hi: int) -> tuple:
        steps = self._hist[lo + 1:hi + 1]
        return (sum(st.get("win_shift", (0, 0))[0] for st in steps),
                sum(st.get("win_shift", (0, 0))[1] for st in steps))

    def _shift_host_between(self, old, new):
        # Fenêtre de l'overlay décalée par les étapes passées entre old et new (« Cadre aux blocs »)
        if old is None or old == new:
            return
        lo, hi, sign = (new, old, -1) if new < old else (old, new, 1)
        dx, dy = self._steps_shift(lo, hi)
        host = self._host()
        if host is not None and (dx or dy):
            host.move(host.x() + sign * dx, host.y() + sign * dy)

    def _sync_current_state(self):
        # L'étape rétablie prend l'état réel de l'overlay (arrondis de taille, réglages nettoyés) :
        # sinon la prochaine application croirait à un nouveau changement et effacerait « Refaire »
        if 0 <= self._hist_idx < len(self._hist):
            st = self._capture_state()
            if "win_shift" in self._hist[self._hist_idx]:
                st["win_shift"] = self._hist[self._hist_idx]["win_shift"]
            self._hist[self._hist_idx] = st
        self._update_history_buttons()

    def _revert_all(self):
        # Retour à l'état d'ouverture du dialogue ; c'est une étape de plus (on peut la défaire)
        self._flush_live()
        init = self._initial_state
        if not init:
            return
        if self._hist[self._hist_idx]["key"] == init["key"]:
            return
        self._guide_hist = None                     # Tout défaire est une étape à part, même pendant le guide
        self._restore_state(init)
        dx, dy = self._steps_shift(0, self._hist_idx)
        dx, dy = dx + self._dropped_shift[0], dy + self._dropped_shift[1]
        host = self._host()
        if host is not None and (dx or dy):
            host.move(host.x() - dx, host.y() - dy)
            self._pending_win_shift = (-dx, -dy)    # l'étape « Tout défaire » se défait avec son décalage
        self._record_state()

    def _restore_state(self, st: dict):
        host = self._host()
        self._live_timer.stop()
        self._restoring = True
        try:
            cfg = _deep_copy(st["cfg"])
            lang = cfg.get("language") or get_language()
            if lang != get_language():
                set_language(lang)
                if host is not None:
                    host.refresh_language()
            set_number_format(cfg.get("number_format"))
            if host is not None:
                host._on_config_updated(_deep_copy(cfg))
                win = cfg["window"]
                # L'overlay reste où il est : aucun réglage ne le déplace
                host.restore_geometry(int(win["width"]), int(win["height"]), (host.x(), host.y()))
                cfg = _deep_copy(host.config)
            auto = st.get("autostart")
            delay = int(cfg["window"].get("autostart_delay", 5))
            if auto is not None and (auto, delay) != self._applied_autostart:
                self._apply_autostart((auto, delay))
                self._applied_autostart = (auto, delay)
            if auto is not None:
                self._autostart_state = auto
            # Le dialogue reprend l'état rétabli (onglet et bloc choisis gardés)
            tab = self.tabs.currentIndex()
            blist = self.blocks_list
            brow = blist.currentRow() if blist is not None else -1
            self._restore_light_used = self._restore_light(_deep_copy(cfg), auto, brow)
            if not self._restore_light_used:
                self.config = cfg
                self._init_ordered_keys()
                self._rebuild_content(tab)
                if brow < self.blocks_list.count():
                    self.blocks_list.setCurrentRow(brow)    # même ligne qu'avant la reconstruction (-1 : aucune)
            self._live_sig = self._cfg_sig(self._snapshot_config())
        except Exception:
            log_once("Défaire / Refaire :\n" + traceback.format_exc())
        finally:
            self._restoring = False
            self._live_timer.stop()
        self._update_history_buttons()
        self._refresh_plan()

    # Clés de la fenêtre qui ne viennent pas des champs du dialogue (l'overlay les donne en suivant le plan)
    _LIGHT_WINDOW_KEYS = ("x", "y", "width", "height")
    # Réglages dont les champs reprennent simplement leur valeur (_push_simple_fields) ; les autres (langue, format des
    # nombres, image de fond, raccourcis, sources, favoris…) reconstruisent la fenêtre
    _PUSH_WINDOW_KEYS = ("topmost", "animations", "locked", "bg_alpha", "bg_color", "bg_image_opacity",
                         "bg_image_zoom", "bg_image_x", "bg_image_y",
                         "bg_image_dim", "autostart_delay")
    _PUSH_KEYS = ("date_format", "hour_format", "sensors_style")

    def _restore_light(self, cfg: dict, auto, brow: int) -> bool:
        # Défaire / Refaire quand seuls les blocs et le plan changent : les champs de la fenêtre gardent leurs
        # valeurs, on recharge la liste des blocs, le plan et le panneau du bloc au lieu de tout reconstruire.
        # Faux (rien de fait qui compte) quand un autre réglage change, ou si un champ ne donne pas l'état rétabli
        old = self.config
        if self.blocks_list is None or self.blocks_ws is None or not old:
            return False
        if auto is not None and auto != self._autostart_state:
            return False
        own = {"blocks", "plan", "window", "settings_size", "ui_state", "sensors_filter", "active_profile",
               *self._PUSH_KEYS}
        if any(old.get(k) != cfg.get(k) for k in (set(old) | set(cfg)) - own):
            return False
        ow, nw = old.get("window") or {}, cfg.get("window") or {}
        free = set(self._LIGHT_WINDOW_KEYS) | set(self._PUSH_WINDOW_KEYS)
        if any(ow.get(k) != nw.get(k) for k in (set(ow) | set(nw)) - free):
            return False
        want = self._cfg_sig(cfg)
        self.config = cfg
        self._init_ordered_keys()
        n = len(cfg.get("blocks") or [])
        self._refresh_blocks_list(brow if brow < n else -1)
        self.blocks_ws.sync_frame_fields(clean_plan(self.config.get("plan")))
        self.blocks_ws.refresh_overlay_bar()
        self._push_simple_fields(cfg)
        # Les champs relus donnent-ils bien l'état rétabli ? Sinon, reconstruction complète
        return self._cfg_sig(self._snapshot_config()) == want

    def _push_simple_fields(self, cfg: dict):
        # Les champs simples reprennent les valeurs rétablies (application immédiate tue : _restoring)
        win = cfg.get("window") or {}
        self.topmost_cb.setChecked(bool(win.get("topmost", True)))
        self.animations_cb.setChecked(bool(win.get("animations", True)))
        self.lock_cb.setChecked(bool(win.get("locked", False)))
        self.alpha_slider.setValue(int(win.get("bg_alpha", self.alpha_slider.value())))
        self.bg_color = win.get("bg_color", "#12151C")
        self.btn_bg_color.set_color(self.bg_color)
        for combo, value in ((self.date_format_combo, cfg.get("date_format", "dmy")),
                             (self.clock_format_combo, cfg.get("hour_format", "24h"))):
            combo.setCurrentIndex(max(0, combo.findData(value)))
        self.img_opacity_slider.setValue(int(win.get("bg_image_opacity", 100)))
        self.img_dim_slider.setValue(int(win.get("bg_image_dim", 0)))
        for sl, v in zip((self.img_zoom_slider, self.img_x_slider, self.img_y_slider), bg_framing(win)):
            sl.setValue(v)
        self.delay_slider.setValue(max(5, min(60, int(win.get("autostart_delay", 5)))))
        for kind in ("clock", "date"):
            if block_of_type(cfg.get("blocks"), kind) is not None:
                self._load_dt_editor(kind)
        self._load_item_style()                 # le style par défaut a pu changer
        self._sync_color_previews()

    def set_lock_from_overlay(self, locked: bool):
        # Le cadenas de l'overlay a été cliqué : on aligne la case et la config du dialogue,
        # sinon un clic sur OK écraserait le choix de l'utilisateur.
        self.config["window"]["locked"] = bool(locked)
        self.lock_cb.setChecked(bool(locked))

    def _on_number_format_changed(self, _index=None):
        # Différé comme la langue : la fenêtre est refaite (champs de nombres, valeurs de l'onglet Capteurs)
        QTimer.singleShot(0, self._apply_number_format_change)

    def _apply_number_format_change(self):
        nf = {"decimal": self.dec_sep_combo.currentData() or "point",
              "thousands": self.th_sep_combo.currentData() or "space"}
        # (comparé au format de construction : l'application en direct a pu régler le format juste avant)
        if nf == self._shown_nf:
            return
        self._snapshot_config()
        set_number_format(nf)
        self._rebuild_content(self.tabs.currentIndex())
        self._schedule_live_apply(0)

    def _on_language_changed(self, _index=None):
        # Différé : on ne détruit pas la liste déroulante pendant son propre signal
        QTimer.singleShot(0, self._apply_language_change)

    @staticmethod
    def _scrollable(widget: QWidget) -> QWidget:
        # Sur un petit écran, l'onglet défile au lieu de déborder de la fenêtre
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }"
        )
        area.setWidget(widget)
        return area

    def _rebuild_content(self, tab_index: int):
        # Rien n'est dessiné pendant la reconstruction : l'ancien contenu reste à l'écran jusqu'au nouveau
        self.setUpdatesEnabled(False)
        try:
            with tips_paused():
                self._rebuild_content_now(tab_index)
        finally:
            self.setUpdatesEnabled(True)

    def _rebuild_content_now(self, tab_index: int):
        from cekoverlay.ui.models_window import close_models_windows
        close_models_windows()          # ses listes de modèles vont être refaites
        ws = self.blocks_ws
        self._ws_keep = None
        if ws is not None and ws._lang == get_language():
            # Même langue : l'espace des blocs est gardé (sorti de l'ancien contenu, remis dans le nouveau)
            ws.setParent(None)
            self._ws_keep = ws
        old = self._content
        self._outer.removeWidget(old)
        old.hide()
        old.setParent(None)
        old.deleteLater()
        self._build_ui()
        self.tabs.setCurrentIndex(tab_index)

    def _reload_from_host(self):
        # Après un changement de profil : on recharge le contenu sans fermer la fenêtre
        host = self._host()
        if host is None:
            return
        self.config = _deep_copy(host.config)
        self.available_sensors = host.latest_sensors
        self._init_ordered_keys()
        self._autostart_state = None
        self._rebuild_content(PROFILES_TAB_INDEX)
        # Nouveau profil : on ne peut pas « défaire » vers les réglages de l'ancien
        self._reset_history()

    def _apply_language_change(self):
        lang = self.lang_combo.currentData()
        if not lang or lang == get_language():
            return
        self._snapshot_config()  # conserve les réglages non validés
        set_language(lang)
        self._rebuild_content(self.tabs.currentIndex())
        parent = self.parent()
        if isinstance(parent, overlay_mod.CEKOverlayWindow):
            parent.refresh_language()

    def reject(self):
        # La croix et Échap ferment en gardant les changements (ils sont déjà appliqués)
        self._flush_live()
        super().accept()

    def _image_owner(self) -> tuple:
        # Profil et overlay affichés : une fenêtre des fonds ouverte pour l'un ne donne pas son choix à un autre
        host = self._host()
        cfg = host.config if host is not None else self.config
        return cfg.get("active_profile"), cfg.get("active_overlay")

    def _close_image_windows(self):
        # Fenêtres des fonds encore ouvertes : fermées d'abord, leur choix s'applique (sinon il serait perdu avec
        # les réglages qui se ferment)
        for k in ("bg_window", "block_bg_window"):
            win = getattr(self, k)
            if win is None:
                continue
            try:
                win.close()
            except RuntimeError:
                pass                        # déjà détruite
            setattr(self, k, None)

    def done(self, r):
        self._close_image_windows()
        self._flush_live()
        # On retient le dernier onglet et le dernier bloc
        try:
            self._ui_set("tab", self.tabs.currentIndex())
            ws = self.blocks_ws
            if ws is not None:
                self._ui_set("block", ws._sel or "")
        except Exception:
            log_once("Réglages retenus :\n" + traceback.format_exc())
        for k in ("_sources_timer", "_sources_late_timer", "_sources_reload_timer"):
            t = getattr(self, k)
            if t is not None:
                t.stop()                    # Plus rien ne tourne dans une fenêtre fermée
        super().done(r)

    # -- ce que les réglages retiennent (dans la config générale, par l'overlay)
    def _ui_state(self) -> dict:
        host = self._host()
        if host is not None:
            st = host.config.get("ui_state")
            if not isinstance(st, dict):
                st = host.config["ui_state"] = {}
            return st
        if self._local_ui_state is None:
            self._local_ui_state = {}
        return self._local_ui_state

    def _ui_get(self, key, default=None):
        return self._ui_state().get(key, default)

    def _ui_set(self, key, value):
        self._ui_state()[key] = value

    def _inspector_tabs(self, state_key: str, pages, parent=None) -> InspectorTabs:
        # Onglets de l'inspecteur ; l'onglet choisi est retenu d'une fois sur l'autre (ui_state)
        tabs = InspectorTabs(pages, str(self._ui_get(state_key, pages[0][0])), parent)
        tabs.chosen.connect(lambda k: self._ui_set(state_key, k))
        return tabs

    # ----- Fenêtre hôte, onglets, couleurs, instantanés de la config -----

    def _host(self):
        parent = self.parent()
        return parent if isinstance(parent, overlay_mod.CEKOverlayWindow) else None

    def _on_tab_changed(self, index: int):
        if index == 0:
            self._refresh_placed_tips()         # des favoris ont pu être placés ou retirés dans l'onglet Overlay
            # Une source a pu être cochée ou décochée dans l'onglet Système : la liste suit ses capteurs
            host = self._host()
            if host is not None and set(host.latest_sensors or {}) != set(self.available_sensors or {}):
                self.available_sensors = host.latest_sensors
                self._populate_sensors_table()
        if index == PROFILES_TAB_INDEX:
            self._refresh_profiles_table(self._selected_profile_file())
        elif index == BLOCKS_TAB_INDEX:
            # Des capteurs ont pu être cochés ou décochés dans l'onglet Capteurs : la liste n'est refaite que dans ce
            # cas (≈ 0,1 à 0,2 s à chaque passage sinon)
            if self._blocks_fav_sig != self._favorites_signature():
                self._refresh_blocks_list()
        elif index == SYSTEM_TAB_INDEX:
            self._refresh_sources_state()
            # L'alerte des sources a été vue : le bandeau de l'overlay se réduit en badge ⚠
            host = self._host()
            if host is not None:
                host._dismiss_source_alert()
        # Un panneau a pu apparaître (style d'un capteur…) : ses champs s'appliquent aussi tout de suite
        if self.btn_ok is not None:
            self._hook_changes(self._content)
            cap_field_widths(self._content)

    def _make_color_btn(self, hex_color: str, kind: str) -> ColorButton:
        # kind : « surface » (pastille) ou « text » (« Abc » sur le fond du bloc, _sync_color_previews)
        btn = ColorButton(hex_color, kind)
        if kind == "text":
            btn.set_backdrop(self._text_backdrop())
        return btn

    def _text_backdrop(self) -> str:
        # Fond sur lequel s'écrivent les textes du bloc choisi : son fond s'il est affiché, sinon celui de l'overlay
        try:
            _row, b = self._current_block()
        except (AttributeError, RuntimeError):
            b = None                        # réglages en construction : pas encore de bloc courant
        st = (b or {}).get("style") or {}
        if st.get("fill") and st.get("fill_color"):
            return st["fill_color"]
        return (self.config.get("window") or {}).get("bg_color") or "#12151C"

    def _sync_color_previews(self):
        # Les aperçus des couleurs de texte suivent le fond du bloc choisi (et celui de l'overlay)
        content = self._content
        if content is None:
            return
        back = self._text_backdrop()
        # Le style du capteur est dans la fenêtre « Capteurs du bloc », ou dans sa réserve tant qu'elle est fermée
        btns = content.findChildren(ColorButton)
        for extra in (self._items_store, self.items_window):
            if extra is not None:
                btns += extra.findChildren(ColorButton)
        for btn in btns:
            if btn.kind() == "text":
                btn.set_backdrop(back)

    # Couleurs de l'horloge choisies par _pick_color : (attribut de la couleur, son bouton)
    _CLOCK_COLORS = {"clock2": ("clock_color2", "btn_clock_color2"),
                     "clock_outline": ("clock_outline_color", "btn_clock_outline"),
                     "clock_plate": ("clock_plate", "btn_clock_plate"),
                     "clock_second": ("clock_second", "btn_clock_second")}

    def _pick_color(self, target: str):
        if target == "date":
            initial = QColor(self.date_color)
        elif target == "clock":
            initial = QColor(self.clock_color)
        elif target in self._CLOCK_COLORS:
            initial = QColor(getattr(self, self._CLOCK_COLORS[target][0]))
        elif target == "bg":
            initial = QColor(self.bg_color)
        else:
            return

        color = QColorDialog.getColor(initial, self, tr("dlg_color"))
        if not color.isValid():
            return
        hx = color.name()
        if target == "date":
            self.date_color = hx
            self.btn_date_color.set_color(hx)
        elif target == "clock":
            self.clock_color = hx
            self.btn_clock_color.set_color(hx)
        elif target in self._CLOCK_COLORS:
            attr, btn = self._CLOCK_COLORS[target]
            setattr(self, attr, hx)
            getattr(self, btn).set_color(hx)
        elif target == "bg":
            self.bg_color = hx
            self.btn_bg_color.set_color(hx)
        self._update_dt_previews()

    def _snapshot_config(self) -> dict:
        # Lit tous les champs de la fenêtre sans effet de bord (n'écrit pas le démarrage auto)
        self._harvest_sensors_from_table()

        date_b = block_of_type(self.config.get("blocks"), "date")
        if date_b is not None:
            date_b["date"] = {
                "font_family": self.date_font_combo.family(),
                "font_size": self.date_size_spin.value(),
                "font_color": self.date_color,
                "bold": self.date_bold_cb.isChecked(),
                "letter_spacing": self.date_spacing_spin.value(),
                "glow": self.date_glow_slider.value(),
                "halo": self.date_halo_cb.isChecked(),
                "hard_shadow": self.date_hard_cb.isChecked(),
                "show_weekday": self.date_weekday_cb.isChecked(),
                "rotate": self.date_rotate_cb.isChecked(),
                "flip": self.date_flip_cb.isChecked(),
            }
        # Formats de la date et de l'heure : réglages généraux, dans l'onglet Système
        self.config["date_format"] = self.date_format_combo.currentData() or "dmy"
        self.config["hour_format"] = self.clock_format_combo.currentData() or "24h"

        clock_b = block_of_type(self.config.get("blocks"), "clock")
        if clock_b is not None:
            clock_b["clock"] = self._clock_fields()

        # Style par défaut des capteurs : écrit dans config["sensors_style"] par « Style par défaut ▾ » du style d'un
        # capteur ; le style d'un capteur dans un bloc est dans son placement (« style »)

        delay_val = max(5, min(60, int(self.delay_slider.value())))
        self.config["window"]["topmost"] = self.topmost_cb.isChecked()
        self.config["window"]["animations"] = self.animations_cb.isChecked()
        self.config["window"]["bg_alpha"] = self.alpha_slider.value()
        self.config["window"]["bg_color"] = self.bg_color
        self.config["window"]["bg_image"] = self.bg_image
        self.config["window"]["bg_image_label"] = self.bg_image_label_text if self.bg_image else ""
        self.config["window"]["bg_image_opacity"] = self.img_opacity_slider.value()
        self.config["window"]["bg_image_dim"] = self.img_dim_slider.value()
        self.config["window"]["bg_image_zoom"] = self.img_zoom_slider.value()
        self.config["window"]["bg_image_x"] = self.img_x_slider.value()
        self.config["window"]["bg_image_y"] = self.img_y_slider.value()
        self.config["window"]["autostart_delay"] = delay_val
        self.config["window"]["locked"] = self.lock_cb.isChecked()
        self.config["window"]["hotkey"] = (self.config["window"].get("hotkey", "")
                                           if self._hotkey_text is None else self._hotkey_text)
        self.config["window"]["next_hotkey"] = (self.config["window"].get("next_hotkey", "")
                                                if self._next_hotkey_text is None else self._next_hotkey_text)
        self.config["window"]["sources"] = self._sources_from_ctrl()
        self.config["language"] = self.lang_combo.currentData() or get_language()
        self.config["number_format"] = {"decimal": self.dec_sep_combo.currentData() or "point",
                                        "thousands": self.th_sep_combo.currentData() or "space"}
        # Blocs : modifiés en direct dans l'onglet Overlay ; on y range les capteurs cochés entre-temps (le tableau
        # des capteurs vient d'être relu, en tête)
        self._sync_blocks(harvested=True)
        self.config["plan"] = clean_plan(self.config.get("plan"))
        self._autostart_state = self.autostart_cb.isChecked()
        return self.config

    def _save_and_close(self):
        self._flush_live()
        self.accept()
