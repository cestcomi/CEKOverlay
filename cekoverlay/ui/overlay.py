# Fenêtre de l'overlay

import importlib
import json
import math
import re
import traceback
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QFontMetricsF,
    QGuiApplication,
    QImage,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMainWindow,
    QMenu,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.backgrounds import (
    BG_LAYER_POS_RANGE,
    GifClip,
    bg_framing,
    bg_image_path,
    bg_layer_rect,
    image_pixel_size,
    is_animated_name,
)
from cekoverlay.blocks import (
    BLOCK_SPACER,
    GAUGE_MAX_DIAMETER,
    GAUGE_NATURAL_SIZE,
    GAUGE_NATURAL_WIDTH,
    GRAPH_NATURAL_SIZE,
    IMAGE_BLOCK_SIZE,
    LINEAR_NATURAL_SIZE,
    PANEL_DUO_STYLES,
    SENSOR_FONT_KEYS,
    SINGLE_BLOCK_TYPES,
    block_family,
    block_zoom,
    clean_block_style,
    clean_display,
    clean_text_settings,
    dt_settings,
    forget_user_heights,
    is_slot_key,
    item_keys,
    resolve_display,
    sensor_level,
    tab_text_color,
    title_on_frame,
    zoom_bounds,
    zoom_layout,
)
from cekoverlay.config import (
    SETTINGS_DEFAULT_SIZE,
    SETTINGS_SMALL_SCREEN,
    _clean_settings_size,
    _clean_ui_state,
    autostart_needs_refresh,
    clean_sensors_filter,
    clean_sources_config,
    config_with_overlay,
    is_autostart_enabled,
    list_profiles,
    load_config,
    overlay_label,
    profile_load_blocked,
    profile_overlays,
    save_config,
    save_failed,
    set_autostart,
    set_profile_load_blocked,
    sources_off,
    usb_overlay_ids,
    write_global_config,
)
from cekoverlay.fonts import load_embedded_fonts, styled_font, trailing_spacing
from cekoverlay.paths import _deep_copy, log_once
from cekoverlay.plan import (
    PLAN_FRAME_MARGIN,
    PLAN_MIN_SIZE,
    PLAN_TARGET_MAX,
    PLAN_TARGET_MIN,
    ceil_fine,
    ceil_half,
    clean_plan,
    clean_pos,
    grow_block_by,
    plan_bbox,
    settle_blocks_origin,
)
from cekoverlay.schedule import (
    SCHEDULE_FIRST_MS,
    SCHEDULE_TICK_MS,
    alarm_when_text,
    last_alarm,
    next_alarm,
    seen_not_ahead,
)
from cekoverlay.sources.base import SENSOR_SOURCES, SensorHub, source_name, split_sensor_key
from cekoverlay.sources.hwinfo import HWiNFOSource
from cekoverlay.sources.lhm import LHMSource
from cekoverlay.sources.windows import WindowsSource
from cekoverlay.texts import (
    DATE_FORMAT_DEFAULT,
    format_overlay_date,
    format_overlay_time,
    format_value,
    get_language,
    get_number_format,
    set_language,
    set_number_format,
    tr,
    translate_unit,
)
from cekoverlay.ui.alert_banner import (
    ALERT_MARGIN,
    ALERT_MAX_W,
    ALERT_NARROW_W,
    ALERT_VALUE_OFF_COLOR,
    AlertBadge,
    AlertBanner,
)
from cekoverlay.ui.anim import ANIM_BASE_FPS, anim_clock, anim_time
from cekoverlay.ui.clock_face import ClockFace
from cekoverlay.ui.icons import IconLabel, RotLabel
from cekoverlay.ui.panels import (
    GAUGE_TICK_MS,
    SCALE_MIN,
    SOURCE_OFF,
    SOURCE_OFF_COLOR,
    THRESH_CRIT_COLOR,
    BlockFrame,
    GaugePanel,
    GraphPanel,
    LinearPanel,
    apply_text_glow,
    block_image,
    note_graph_values,
    sensor_block_gutter,
)
from cekoverlay.ui.settings import SYSTEM_TAB_INDEX, settings_pos_on_screen
from cekoverlay.ui.theme import MENU_STYLE, app_tray_icon, tips_paused
from cekoverlay.ui.widgets import GearButton, LockButton, ProfileButton, set_icon_zoom
from cekoverlay.usb_optional import usb_hooks
from cekoverlay.version import APP_DISPLAY_NAME
from cekoverlay.winapi import GlobalHotkey, force_window_visible

# ---------------------------------------------------------------------------
# Overlay principal sans bordure, redimensionnable et adaptatif
# ---------------------------------------------------------------------------


def flush_layouts() -> None:
    # Événements en attente utiles aux mesures, sans les demandes de dessin : un sendPostedEvents complet, appelé
    # pendant que le dessin est coupé (_no_paint), jetterait la demande de dessin de l'overlay (UpdateRequest), qui ne
    # se redessinerait plus (horloge figée). Livrés : les signaux en file d'attente (MetaCall : sans eux, un bloc
    # image ajusté prend deux étapes et une mauvaise taille), puis les styles (PolishRequest) et les mises en page
    # (LayoutRequest)
    for kind in (QEvent.MetaCall, QEvent.PolishRequest, QEvent.LayoutRequest):
        QApplication.sendPostedEvents(None, kind)


PLAN_RETRY_MS = 50              # ajustement demandé pendant la mesure des blocs : refait après elle

# Part de l'overlay qui doit se voir sur les écrans, sinon il est ramené dans un écran
ON_SCREEN_MIN_SHARE = 0.9


class ImageFiller(QWidget):
    # Contenu d'un bloc image : rien à dessiner (l'image est le fond du bloc) ; donne seulement sa taille naturelle
    def __init__(self, unit: float, image: str = "", fit: str = "fill", scale: float = 1.0, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._unit = max(4.0, float(unit))
        self._image = image
        self._fit = fit
        self._scale = max(SCALE_MIN, float(scale))

    def sizeHint(self) -> QSize:
        # Sans image : une zone de IMAGE_BLOCK_SIZE cases, prête à la recevoir ; avec une image : ses proportions.
        # « Centrer (taille d'origine) » : la taille de l'image elle-même, au zoom du bloc
        w = IMAGE_BLOCK_SIZE[0] * self._unit
        h = IMAGE_BLOCK_SIZE[1] * self._unit
        img = block_image(self._image) if self._image else None
        if img is not None and img.width() > 0:
            if self._fit == "center":
                return QSize(max(1, int(round(img.width() * self._scale))),
                             max(1, int(round(img.height() * self._scale))))
            h = max(self._unit, min(12 * self._unit, w * img.height() / img.width()))
        return QSize(int(round(w)), int(round(h)))

    def minimumSizeHint(self) -> QSize:
        return QSize(1, 1)


FRAME_RADIUS = 10                 # coins arrondis du cadre de l'overlay


def frame_shape(w: int, h: int) -> QRectF:
    # Le bord arrondi de l'overlay : son trait passe à un pixel du bord de la fenêtre
    return QRectF(1, 1, max(0, w - 2), max(0, h - 2))


class FrameEdge(QWidget):
    # Bord de l'overlay posé par-dessus les blocs : un bloc qui dépasse du cadre (cadre rentré sur une horloge) est
    # coupé au trait arrondi, sans liseré entre le trait et le bord de la fenêtre ; les clics passent au travers
    def __init__(self, host):
        super().__init__(host)
        self._host = host
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

    def paintEvent(self, event):
        pen = self._host.frame_pen()
        if pen is None:
            return               # fond invisible : ni trait ni coupe, les blocs gardent leurs bords
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = frame_shape(self.width(), self.height())
        outside = QPainterPath()
        outside.addRect(QRectF(self.rect()))
        inner = QPainterPath()
        half = pen.widthF() / 2
        inner.addRoundedRect(r.adjusted(-half, -half, half, half), FRAME_RADIUS + half, FRAME_RADIUS + half)
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.fillPath(outside.subtracted(inner), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, FRAME_RADIUS, FRAME_RADIUS)
        p.end()


SETTINGS_PRELOAD_MS = 1500         # réglages chargés d'avance (import) un peu après le lancement
FALLBACK_FONTS_MS = 1000           # polices de remplacement chargées une seconde après le lancement
FALLBACK_WARM_TEXT = "⚠⚙▾✎⌖●"     # caractères des réglages et du badge absents des polices de l'overlay
ALERT_BLINK_MS = 500              # rythme du clignotement des alertes des capteurs
FIT_MIN_PT = 7.0                  # une ligne de capteur trop large se réduit, jamais sous cette taille


DESK_HISTORY_MAX = 20                # étapes de Défaire des gestes faits sur l'overlay du bureau

_COLOR_KEY_RE = re.compile(r"(^|_)colou?r(_|\d|$)")


def _without_colors(o):
    # Réglages sans leurs couleurs (« color », « unit_color », « color_b »…), à toute profondeur
    if isinstance(o, dict):
        return {k: _without_colors(v) for k, v in o.items() if not _COLOR_KEY_RE.search(str(k))}
    if isinstance(o, list):
        return [_without_colors(v) for v in o]
    return o


class _HostSensors:
    # Capteurs de l'overlay de l'écran USB : ceux que l'overlay du PC vient de lire (les sources ne sont lues qu'une
    # fois)
    def __init__(self, host):
        self._host = host

    def read_sensors(self):
        return self._host.hw_connected, self._host.latest_sensors

    def status(self):
        # État de chaque source, celui du lecteur de l'overlay du PC : sans lui, toute source autre que HWiNFO
        # passerait pour muette
        reader = self._host.reader
        return reader.status() if hasattr(reader, "status") else {"hwinfo": self._host.hw_connected}

    def close(self):
        pass


class CEKOverlayWindow(QMainWindow):
    RESIZE_MARGIN = 10
    _blink_dark = False         # demi-seconde éteinte du clignotement des alertes

    def __init__(self, usb_config: dict | None = None, host=None):
        # usb_config : overlay de l'écran USB (jamais montré sur le PC, dessiné à la demande) avec les capteurs de
        # host ; sans icône, raccourcis, alarmes ni enregistrement : l'overlay du PC s'en charge
        super().__init__()
        self._usb = usb_config is not None
        self.extra_history_keys: set = set()      # capteurs suivis pour l'overlay de l'écran USB
        # État lu avant d'être posé (pendant la construction ou au premier usage) : déclaré ici, une faute de
        # frappe dans un nom lève une erreur au lieu de rendre None
        self._natural_cache = None
        self._no_paint_depth = 0
        self._no_paint_owned = None
        self._settings_dialog = None
        self.alert_banner = None
        self._gauge_views = []
        self._live_sig = None
        self._shown_keys = None
        self._rows_gen = 0                # numéro de la reconstruction des lignes (_live_signature)
        self._text_grow_pending = None
        self._text_grow_queued = None
        self._graph_views = []
        self._unit = None
        self._date_reserve_cache = None
        self._zoom_fitting = None
        self._zoom_fit_sig = None
        self._ensuring_plan = None
        self._plan_pending = None
        self._cell_xy = None
        self.tray = None
        self._settings_last_pos = None
        self._ui_saved = None
        self.gauge_timer = None
        self.clock_timer = None
        self._press_pos = None
        self._home_pos = None           # place choisie quand l'overlay a dû être ramené ailleurs (écran débranché)
        self.hover_bar = None
        load_embedded_fonts()           # avant tout dessin : les réglages peuvent demander une police jointe
        self.config = usb_config if self._usb else load_config()
        self._settle_origin()
        self._loaded_fit = True         # taille enregistrée revue au premier affichage (_fit_loaded_frame)
        set_language(self.config.get("language", "en"))
        set_number_format(self.config.get("number_format"))
        delay = self.config["window"].get("autostart_delay", 5)
        if not self._usb and is_autostart_enabled() and autostart_needs_refresh(delay):
            # Commande remise à jour (exe déplacé, délai) ; jamais quand le démarrage a été désactivé dans le
            # Gestionnaire des tâches
            set_autostart(True, delay)
        # Sources cochées dans l'onglet Système : HWiNFO, Windows (charges, mémoire, disques, réseau, GPU ;
        # pas de températures), LibreHardwareMonitor (son serveur web)
        self._sources: dict = {}            # sources ouvertes, gardées tant qu'elles restent activées
        self._sources_cfg = None
        self.hw_connected = False
        self.latest_sensors: dict[str, dict] = {}
        if self._usb:
            self.reader = _HostSensors(host)
            self.hotkey = self.next_hotkey = None
        else:
            self.reader = SensorHub([])
            self._sync_sources()
            # Raccourci clavier global : masque / affiche l'overlay
            self.hotkey = GlobalHotkey()
            self.hotkey.triggered.connect(self._toggle_visible)
            self.hotkey.register(self.config["window"].get("hotkey", ""))
            # « Overlay suivant » : l'overlay après celui qui est affiché, dans l'ordre de la liste
            self.next_hotkey = GlobalHotkey(GlobalHotkey.NEXT_OVERLAY_ID)
            self.next_hotkey.triggered.connect(self.next_overlay)
            self.next_hotkey.register(self.config["window"].get("next_hotkey", ""))
        self._settings_dialog = None             # fenêtre des réglages (SettingsDialog), chargée au premier usage
        self._measuring = False                  # mesure en cours (blocs construits pour être mesurés)
        self._bg_src_name: str | None = None      # image de fond chargée
        self._bg_src = None
        self._bg_clip = None                      # lecteur du fond animé (GIF)
        self._bg_advance = False                  # l'image suivante du GIF, au prochain dessin
        self._bg_cache = None                     # version mise à l'échelle (recalculée si la taille change)
        self._bg_cache_key = None
        self._bg_canvas = None                    # toile du fond, gardée d'une image du GIF à l'autre

        self._drag_pos: QPoint | None = None
        self._resizing = False
        self._grip_shown = False
        self._gesture = None
        self._gesture_queued = False
        # Gestes faits sur l'overlay du bureau, réglages fermés (glisser, coin, bords) : Défaire / Refaire du clic
        # droit ; vidé dès que l'overlay change autrement (réglages, autre overlay ou profil)
        self._desk_undo, self._desk_redo = [], []
        self._desk_before = None
        self._resize_dir = ""
        self._start_geom: QRect | None = None
        self._start_mouse: QPoint | None = None

        # Rendu : les widgets ne sont reconstruits que si nécessaire (config modifiée). Sinon, on met seulement à
        # jour les textes toutes les secondes.
        self._structure_dirty = True
        self._built = False                 # contenu construit (sinon : à construire au prochain dessin)
        self._rows: list[dict] = []

        if self._usb:
            # Fenêtre de l'écran USB : jamais montrée, même pendant sa construction (sinon un éclair à l'écran)
            self.setAttribute(Qt.WA_DontShowOnScreen, True)
        self._init_window_flags()
        if not self._usb:
            self._setup_tray()   # avant la 1re mise en page : sans icône, le bloc Boutons reste affiché
        self._build_ui()
        # Capteurs lus avant la première mise en page : elle se fait avec les valeurs (sans fausse alerte « HWiNFO
        # non détecté »), une fois, au lieu d'être refaite quand elles arrivent
        self.hw_connected, self.latest_sensors = self.reader.read_sensors()
        self._apply_geometry_and_topmost()
        if not self._usb:
            self._ensure_on_screen()
        self._grow_text_blocks_soon()     # Un bloc de texte qui ne tient pas s'allonge au lancement
        self._refresh_all()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh_all)
        self.timer.start(1000)

        # Jauges : relecture de HWiNFO 4 fois par seconde, seulement si une jauge est affichée
        self.gauge_timer = QTimer(self)
        self.gauge_timer.timeout.connect(self._when_shown(self._gauge_tick))
        # Écran USB : dessiné une fois par seconde (UsbOutput), après la lecture de chaque seconde ; les jauges,
        # l'horloge et le clignotement plus fréquents n'y servent à rien (une alerte y reste allumée)
        if not self._usb:
            self.gauge_timer.start(GAUGE_TICK_MS)

        # Horloge : rafraîchie 4 fois par seconde pour que les secondes ne sautent pas
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._when_shown(self._update_clock))
        if not self._usb:
            self.clock_timer.start(250)
        # Programmation : l'overlay prévu à l'heure dite ; la première vérification rattrape une alarme manquée
        self.schedule_timer = QTimer(self)
        self.schedule_timer.timeout.connect(self._schedule_tick)
        if not self._usb:
            self.schedule_timer.start(SCHEDULE_TICK_MS)
            QTimer.singleShot(SCHEDULE_FIRST_MS, self._schedule_tick)
        # Polices de remplacement (« ⚠ », « ⚙ », « ▾ »… absents des polices de l'overlay) chargées une fois l'overlay
        # dessiné : ni le lancement, ni la première alerte, ni la première ouverture des réglages ne les attendent
        QTimer.singleShot(FALLBACK_FONTS_MS, self._warm_fallback_fonts)
        # Fenêtre des réglages chargée d'avance, une fois l'overlay dessiné : sa première ouverture n'attend pas
        if not self._usb:
            QTimer.singleShot(SETTINGS_PRELOAD_MS, self._preload_settings)

        # Alertes des capteurs : clignotement, une demi-seconde allumée, une demi-seconde éteinte
        self.blink_timer = QTimer(self)
        self.blink_timer.timeout.connect(self._when_shown(self._blink_tick))
        if not self._usb:
            self.blink_timer.start(ALERT_BLINK_MS)

        gui_app = QGuiApplication.instance()
        if gui_app is not None and not self._usb:
            # Écran débranché : on ramène l'overlay sur un écran visible (une méthode : Qt la débranche quand la
            # fenêtre est détruite)
            gui_app.screenRemoved.connect(self._on_screen_removed)
            # Écran rebranché, résolution ou mise à l'échelle changée : l'overlay retrouve sa place s'il le peut
            gui_app.screenAdded.connect(self._on_screen_added)
            for scr in gui_app.screens():
                scr.availableGeometryChanged.connect(self._on_screens_changed)

    def _init_window_flags(self):
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.config["window"].get("topmost", True):
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumSize(PLAN_TARGET_MIN, PLAN_TARGET_MIN)
        self.setMouseTracking(True)

    def _build_ui(self):
        central = QWidget(self)
        central.setMouseTracking(True)
        self.setCentralWidget(central)

        self.main_layout = QVBoxLayout(central)
        # Aucun bord : X / Y d'un bloc comptent depuis le coin de l'overlay, comme l'image de fond
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(6)

        # Blocs permanents : boutons (icônes), horloge, date ; chacun dans son propre cadre
        self.icons_group = QWidget()
        self.icons_group.setMouseTracking(True)
        # QBoxLayout : de gauche à droite (profil, cadenas, roue) ou, à la verticale, de bas en haut
        # (la roue crantée en haut, puis le cadenas, puis le bouton Profils)
        icons_layout = QBoxLayout(QBoxLayout.LeftToRight, self.icons_group)
        self.icons_layout = icons_layout
        icons_layout.setContentsMargins(0, 0, 0, 0)
        icons_layout.setSpacing(4)

        self.profile_btn = ProfileButton()
        self.profile_btn.clicked.connect(self.show_profile_menu)
        icons_layout.addWidget(self.profile_btn)
        self._update_profile_button()

        self.lock_btn = LockButton(bool(self.config["window"].get("locked", False)))
        self.lock_btn.clicked.connect(self.toggle_lock)
        icons_layout.addWidget(self.lock_btn)

        self.gear_btn = GearButton()
        self.gear_btn.clicked.connect(lambda _c=False: self.open_settings())     # le booléen n'est pas un onglet
        icons_layout.addWidget(self.gear_btn)

        self.clock_label = ClockFace("00:00")
        self.clock_label.setMouseTracking(True)

        self.date_label = RotLabel(format_overlay_date(None, self._dt("date")["show_weekday"],
                                                     fmt=self.config.get("date_format", "dmy")))
        self.date_label.setMouseTracking(True)

        # Cadres (fond, bord) des blocs Boutons, Horloge et Date (un seul de chaque, gardés même quand l'overlay n'a pas
        # ce bloc) ; leur contenu est aligné selon le réglage du bloc
        self.buttons_frame = BlockFrame()
        self.buttons_frame.content_layout().addWidget(self.icons_group, 0, Qt.AlignCenter)
        self.clock_frame = BlockFrame()
        self.clock_frame.content_layout().addWidget(self.clock_label, 0, Qt.AlignCenter)
        self.date_frame = BlockFrame()
        self.date_frame.content_layout().addWidget(self.date_label, 0, Qt.AlignCenter)
        # Bloc Boutons masqué avec « au survol » : les icônes passent dans cette petite barre flottante,
        # posée dans un coin par-dessus le contenu (hors mise en page), visible seulement au survol de la souris
        self.hover_bar = QWidget(central)
        self.hover_bar.setObjectName("hoverBar")
        self.hover_bar.setAttribute(Qt.WA_StyledBackground, True)
        self.hover_bar.setStyleSheet(
            "#hoverBar { background-color: rgba(14, 19, 32, 225); border: 1px solid #3A4560; border-radius: 9px; }"
        )
        hb_lay = QHBoxLayout(self.hover_bar)
        hb_lay.setContentsMargins(6, 3, 6, 3)
        self.hover_bar.hide()
        # Alerte des sources (HWiNFO fermé…) : bandeau par-dessus les blocs, puis badge ⚠ une fois écarté
        self.alert_banner = AlertBanner(central)
        self.alert_banner.system_requested.connect(lambda: self.open_settings(SYSTEM_TAB_INDEX))
        self.alert_banner.dismissed.connect(self._dismiss_source_alert)
        self.alert_badge = AlertBadge(central)
        self.alert_badge.clicked.connect(lambda: self.open_settings(SYSTEM_TAB_INDEX))
        self.frame_edge = FrameEdge(self)       # au-dessus de tout le reste (remonté à chaque taille)
        self._alerts_sig = frozenset()          # alertes en cours
        self._alert_dismissed = frozenset()     # alertes déjà écartées (× ou onglet Système) : badge seulement
        self._hover_mode = False
        self._hover_corner = "top_right"
        self._fixed_frames = {"buttons": (self.buttons_frame, self.icons_group),
                              "clock": (self.clock_frame, self.clock_label),
                              "date": (self.date_frame, self.date_label)}
        # Jauges : un bloc par jauge, recréés à chaque reconstruction ({"block", "frame", "panel"})
        self._gauge_views: list[dict] = []
        self._graph_views: list[dict] = []

        # Plan des blocs : chaque bloc est posé à sa place (en cases) ; le conteneur fait exactement la taille du
        # plan, ce qui donne aussi la taille naturelle de tout le contenu
        self.blocks_container = QWidget()
        self.blocks_container.setMouseTracking(True)
        self.main_layout.addWidget(self.blocks_container, 0, Qt.AlignLeft | Qt.AlignTop)
        self.main_layout.addStretch(1)
        self._block_widgets: list[QWidget] = []     # blocs de capteurs (recréés à chaque reconstruction)
        self._block_frames: dict[str, QWidget] = {}  # id du bloc -> widget affiché
        self._shown: list[tuple[dict, QWidget]] = []  # blocs affichés et leur widget, pour les placer

    def _apply_geometry_and_topmost(self):
        win = self.config["window"]
        self.setGeometry(win["x"], win["y"], *self._saved_size())
        self._apply_topmost_flag(win.get("topmost", True))
        anim_clock().set_enabled(win.get("animations", True))

    def _apply_topmost_flag(self, topmost: bool):
        current_pos = self.pos()
        current_size = self.size()
        flags = Qt.FramelessWindowHint | Qt.Tool
        if topmost:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.move(current_pos)
        self.resize(current_size)
        self.show()

    @contextmanager
    def _no_paint(self):
        # Pendant un calcul qui reconstruit le contenu plusieurs fois (mesures, ajustements), l'overlay ne
        # se dessine pas : on ne voit que le résultat final, pas les étapes. Les appels s'emboîtent.
        depth = self._no_paint_depth
        if depth == 0:
            self._no_paint_owned = self.updatesEnabled()
            if self._no_paint_owned:
                self.setUpdatesEnabled(False)
        self._no_paint_depth = depth + 1
        try:
            yield
        finally:
            self._no_paint_depth -= 1
            if self._no_paint_depth == 0 and self._no_paint_owned:
                self._no_paint_owned = False
                self.setUpdatesEnabled(True)
                # Dessin tout de suite (repaint plutôt qu'update) : par sécurité, pour qu'un overlay ne reste
                # jamais figé à l'écran après une suite de reconstructions
                self.repaint()

    def _save(self):
        # Le profil est écrit par l'overlay du PC seulement (celui de l'écran USB n'en est qu'une vue)
        if not self._usb:
            save_config(self.config)

    def _refresh_all(self):
        self.hw_connected, self.latest_sensors = self.reader.read_sensors()
        try:
            if not self._usb:           # l'historique est noté une fois, par l'overlay du PC
                note_graph_values(self.latest_sensors, self._history_keys())
        except Exception:
            log_once("Historique des graphiques :\n" + traceback.format_exc())
        if not self.isVisible():
            return          # masqué : l'historique des graphiques continue, l'affichage reprend à son retour
        self._render_content()
        # Valeurs de cette lecture affichées : le coup suivant de la minuterie des jauges ne les refait pas
        self._live_sig = self._live_signature()

    TEXT_HALIGN = {"left": Qt.AlignLeft, "center": Qt.AlignHCenter, "right": Qt.AlignRight}
    TEXT_VALIGN = {"top": Qt.AlignTop, "middle": Qt.AlignVCenter, "bottom": Qt.AlignBottom}

    def _build_text_label(self, b: dict, scale: float, base_family: str) -> QLabel:
        # Texte d'un bloc de texte (texte brut, jamais interprété) ; police vide = celle des capteurs ; tourné d'un
        # quart de tour s'il est « vertical » (sans retour à la ligne : chaque ligne du texte reste entière)
        t = clean_text_settings(b.get("text"))
        lbl = RotLabel()
        lbl.setTextFormat(Qt.PlainText)
        lbl.setText(t["text"])
        lbl.setFont(styled_font(t["font_family"] or base_family, t["font_size"] * scale, t["bold"],
                                t["letter_spacing"], t["italic"]))
        lbl.setWordWrap(t["wrap"] and not t["rotate"])
        lbl.set_rotated(t["rotate"])
        lbl.set_flipped(t["flip"])
        lbl.setContentsMargins(0, 0, 0 if t["rotate"] else -trailing_spacing(lbl.font()), 0)
        lbl.setAlignment(self.TEXT_HALIGN[t["align"]] | self.TEXT_VALIGN[t["valign"]])
        lbl.setStyleSheet(f"color: {t['color']}; background: transparent;")
        lbl.setMinimumHeight(max(4, int(round(self._unit))))
        lbl.setMouseTracking(True)
        return lbl

    def _displayed_sensor_keys(self) -> set:
        # Capteurs affichés sur l'overlay : blocs de capteurs, jauges, graphiques et jauges linéaires montrés
        keys = set()
        for b in self.config.get("blocks") or []:
            if not b.get("enabled", True):
                continue
            t = b.get("type")
            if t == "sensors":
                keys |= {k for k in item_keys(b) if k != BLOCK_SPACER and not is_slot_key(k)}
            elif t in ("gauge", "graph", "linear"):
                keys.add((b.get(t) or {}).get("key") or "")
                keys.add((b.get(t) or {}).get("key2") or "")
        keys.discard("")
        return keys

    def _sync_sources(self):
        # Répartiteur selon l'onglet Système : une source décochée est fermée, une source cochée est ouverte ;
        # celles qui ne changent pas sont gardées (pas de nouvelle ouverture). Changer le port rouvre LHM.
        # Renvoie True si les sources ont changé
        cfg = clean_sources_config(self.config["window"].get("sources"))
        if cfg == self._sources_cfg:
            return False
        self._sources_cfg = cfg
        makers = {"hwinfo": HWiNFOSource, "win": WindowsSource, "lhm": lambda: LHMSource(cfg["lhm_port"])}
        old = self._sources
        new = {}
        for sid, make in makers.items():
            if not cfg.get(sid):
                continue
            src = old.get(sid)
            if src is None or (sid == "lhm" and getattr(src, "port", None) != cfg["lhm_port"]):
                try:
                    src = make()
                except Exception as e:
                    log_once(f"Source {sid} : {type(e).__name__}: {e}")
                    continue
            new[sid] = src
        for sid, src in old.items():
            if new.get(sid) is not src:
                try:
                    src.close()
                except Exception as e:
                    log_once(f"Fermeture de la source {sid} : {type(e).__name__}: {e}")
        self._sources = new
        self.reader = SensorHub(list(new.values()))
        return True

    def _sensor_alerts(self) -> list[tuple[str, dict]]:
        # Alertes seulement si elles servent : une source cochée dont un capteur est affiché ne répond pas
        # (HWiNFO fermé alors qu'il fournit une température affichée…), ou aucune source ne répond. Une source
        # décochée n'en fait pas partie : ses capteurs affichent « OFF », sans message. Une alerte = (clé du texte,
        # variables) ; la clé « status_short_… » est la forme courte (overlay étroit)
        status = self.reader.status() if hasattr(self.reader, "status") else None
        off = self._sources_off()
        needed = {split_sensor_key(k)[0] for k in self._displayed_sensor_keys()} - off
        if status is None:          # lecteur sans état par source : HWiNFO seul
            status = {"hwinfo": self.hw_connected}
        down = sorted(s for s in needed if not status.get(s))     # cochée mais muette (ou pas ouverte)
        ticked = any(s not in off for s in SENSOR_SOURCES)
        alerts = []
        if "hwinfo" in down or (not self.hw_connected and "hwinfo" in status):
            alerts.append(("status_no_hwinfo", {}))
        if "lhm" in down:
            alerts.append(("status_lhm_down", {}))
        alerts += [("status_source_down", {"name": source_name(s)}) for s in down if s not in ("hwinfo", "lhm")]
        if not alerts and not ticked:
            pass                    # toutes les sources décochées : choix de l'utilisateur, pas de message
        elif not alerts and not self.hw_connected:
            alerts.append(("status_no_source", {}))
        elif not alerts and not self.latest_sensors:
            alerts.append(("status_no_data", {}))
        if save_failed():
            # Réglages non enregistrés (disque plein, dossier protégé…) : dit jusqu'au premier enregistrement réussi
            alerts.append(("status_save_failed", {"err": save_failed()}))
        return alerts

    def _sources_off(self) -> set:
        return sources_off((self.config.get("window") or {}).get("sources"))

    def _settings_on_system_tab(self) -> bool:
        dlg = self._settings_dialog
        try:
            return dlg is not None and dlg.isVisible() and dlg.tabs.currentIndex() == SYSTEM_TAB_INDEX
        except RuntimeError:
            return False

    def _update_source_alert(self):
        # Bandeau tant qu'une alerte n'a pas été écartée ; badge ⚠ pour les alertes écartées ; rien sans alerte.
        # Une nouvelle alerte (autre source tombée) refait paraître le bandeau
        if self.alert_banner is None:
            return
        alerts = self._sensor_alerts()
        sig = frozenset((k, tuple(sorted(kw.items()))) for k, kw in alerts)
        self._alerts_sig = sig
        self._alert_dismissed &= sig            # une alerte finie puis revenue réaffiche le bandeau
        if sig and self._settings_on_system_tab():
            self._alert_dismissed = sig         # l'utilisateur regarde déjà l'onglet Système
        full = [tr(k, **kw) for k, kw in alerts]
        narrow = self.centralWidget().width() < ALERT_NARROW_W
        self.alert_banner.set_lines([(tr(k.replace("status_", "status_short_", 1), **kw) if narrow else txt, txt)
                                     for (k, kw), txt in zip(alerts, full)])
        self.alert_badge.set_alerts(full)
        show_banner = bool(sig - self._alert_dismissed)
        self.alert_banner.setVisible(show_banner)
        self.alert_badge.setVisible(bool(sig) and not show_banner)
        self._place_alert()

    def _dismiss_source_alert(self):
        # × du bandeau, ou onglet Système ouvert : le bandeau se réduit en badge
        self._alert_dismissed = self._alerts_sig
        self._update_source_alert()

    def _place_alert(self):
        # Bandeau en haut, centré, sous l'horloge et la date si elles sont en haut ; badge en bas à gauche.
        # Par-dessus les blocs, hors mise en page : rien ne bouge
        c = self.centralWidget()
        b = self.alert_banner
        if c is None or b is None:
            return
        m = ALERT_MARGIN
        if b.isVisible():
            w = max(60, min(ALERT_MAX_W, c.width() - 2 * m))
            b.setFixedWidth(w)
            h = b.heightForWidth(w) if b.hasHeightForWidth() else -1
            h = max(h, b.minimumSizeHint().height())
            b.setFixedHeight(h)
            y = m
            for fr in (self.clock_frame, self.date_frame):
                try:
                    if fr.isVisible() and c.isAncestorOf(fr):
                        top = fr.mapTo(c, QPoint(0, 0)).y()
                        if top < c.height() / 4:
                            y = max(y, top + fr.height() + m)
                except RuntimeError:
                    pass
            if y + h > c.height() - m:
                y = m                           # pas la place sous l'horloge : tout en haut
            b.move(max(0, (c.width() - w) // 2), y)
            b.raise_()
        badge = self.alert_badge
        if badge.isVisible():
            badge.adjustSize()
            badge.move(m, max(0, c.height() - badge.height() - m))
            badge.raise_()

    def _history_keys(self) -> set:
        # Capteurs dont on garde l'historique : les favoris (un graphique créé ensuite a déjà sa courbe)
        # et ceux des graphiques
        keys = {s["key"] for s in self.config.get("selected_sensors", []) if s.get("enabled", True)}
        keys |= {(b.get("graph") or {}).get(k, "") for b in self.config.get("blocks") or []
                 if b.get("type") == "graph" for k in ("key", "key2")}
        keys |= self.extra_history_keys
        keys.discard("")
        return keys

    def _gauge_tick(self):
        if not self._gauge_views:
            return
        self.hw_connected, self.latest_sensors = self.reader.read_sensors()
        # Rien n'est refait quand aucune valeur affichée ni aucune source n'a changé (HWiNFO renouvelle ses valeurs
        # toutes les 2 s, LibreHardwareMonitor chaque seconde : ≈ 4 relectures sur 5 n'apportent rien)
        sig = self._live_signature()
        if sig == self._live_sig:
            return
        self._live_sig = sig
        self._update_live_values()

    def _on_screen_removed(self, _screen):
        QTimer.singleShot(500, self._ensure_on_screen)

    def _on_screen_added(self, screen):
        screen.availableGeometryChanged.connect(self._on_screens_changed)
        self._on_screens_changed()

    def _on_screens_changed(self, *_args):
        QTimer.singleShot(500, self._return_home)

    def _visible_share(self, rect: QRect) -> float:
        # Part de rect vue sur les écrans (0 à 1)
        seen = 0
        for s in QGuiApplication.screens():
            inter = s.availableGeometry().intersected(rect)
            seen += max(0, inter.width()) * max(0, inter.height())
        return seen / max(1, rect.width() * rect.height())

    def _return_home(self):
        # L'overlay ramené ailleurs revient à la place choisie dès qu'elle est de nouveau vue ; sinon il reste vu
        home = self._home_pos
        if home is not None:
            g = self.frameGeometry()
            rect = QRect(home[0], home[1], g.width(), g.height())
            if self._visible_share(rect) >= ON_SCREEN_MIN_SHARE:
                self._home_pos = None
                self.move(home[0], home[1])
                self._save_geometry()
                return
        self._ensure_on_screen()

    def _shown_key_list(self) -> list:
        # Clés des capteurs affichés, refaites à chaque reconstruction (un numéro qui ne revient jamais : l'adresse
        # d'une liste, elle, peut resservir)
        gen = self._rows_gen
        cache = self._shown_keys
        if cache is None or cache[0] != gen:
            cache = self._shown_keys = (gen, sorted(self._displayed_sensor_keys()))
        return cache[1]

    def _live_signature(self) -> tuple:
        # Valeurs des capteurs affichés et état des sources
        keys = self._shown_key_list()
        live = self.latest_sensors
        status = getattr(self.reader, "status", None)
        return (self._rows_gen, self.hw_connected, tuple(sorted(status().items())) if status else (),
                tuple((live[k].get("value") if k in live else None) for k in keys))

    @staticmethod
    def _preload_settings():
        importlib.import_module("cekoverlay.ui.settings.dialog")

    def _warm_fallback_fonts(self):
        for font in (self.alert_badge.font(), QApplication.font()):
            QFontMetricsF(font).horizontalAdvance(FALLBACK_WARM_TEXT)

    def _fixed_size(self):
        # Taille donnée au cadre de l'overlay (L × H, bords, « Cadre à l'image de fond ») : (largeur, hauteur) de la
        # fenêtre en pixels ; None quand il suit ses blocs
        plan = clean_plan(self.config.get("plan"))
        if not plan["fixed"]:
            return None
        return int(plan["target"][0]), int(plan["target"][1])

    def _saved_size(self) -> tuple[int, int]:
        # Taille de la fenêtre au chargement : la taille choisie du plan (l'image de fond a pu changer depuis), sinon
        # celle enregistrée
        win = self.config["window"]
        return self._fixed_size() or (int(win["width"]), int(win["height"]))

    def _content_hint(self) -> QSize:
        # Taille du contenu, après avoir forcé Qt à recalculer TOUTES les mises en page :
        # juste après une reconstruction, les conteneurs (cadres des blocs, grille) gardent sinon
        # d'anciennes tailles en mémoire et la mesure est fausse de quelques pixels.
        # Seulement les styles et mises en page en attente (flush_layouts : voir pourquoi)
        flush_layouts()
        central = self.centralWidget()
        for lay in central.findChildren(QLayout):
            lay.invalidate()
        central.layout().invalidate()
        for lay in central.findChildren(QLayout):
            lay.activate()
        central.layout().activate()
        return central.sizeHint()

    def _content_overflows(self) -> bool:
        if self._fixed_size():
            return False                  # taille fixe : un bloc qui dépasse est coupé, la fenêtre ne bouge pas
        try:
            hint = self._content_hint()
        except RuntimeError:                  # contenu en cours de reconstruction (déjà détruit)
            return False
        return hint.width() > self.width() + 1 or hint.height() > self.height() + 1

    def _rebuild(self):
        self._rebuild_structure()
        # Valeurs et unités affichées tout de suite : sans elles, la largeur mesurée ensuite serait trop petite
        # et la réduction « pour que tout tienne » croirait à tort que le contenu tient
        try:
            self._update_live_values()
        except Exception:
            log_once("Valeurs après reconstruction :\n" + traceback.format_exc())

    def _place_new_blocks(self):
        # Blocs pas encore placés sur le plan (premier lancement, bloc créé) : placés une fois, puis enregistrés
        if not self._measuring and self._ensure_plan():
            self._save()
            dlg = self._settings_dialog
            if dlg is not None:
                dlg._adopt_host_positions()

    def _render_content(self):
        # Dessin coupé seulement si le contenu va être reconstruit ou les blocs replacés : sinon (le cas de
        # chaque seconde), les valeurs changent et Qt regroupe les dessins, au lieu de redessiner tout l'overlay.
        # Les blocs pas encore placés le sont dans _render_content_now, dessin coupé
        unplaced = any(not b.get("pos") for b in self.config.get("blocks") or [])
        if self._structure_dirty or not self._built or unplaced:
            with self._no_paint():
                self._render_content_now()
        else:
            self._render_content_now()

    def _render_content_now(self):
        self._place_new_blocks()
        if self._structure_dirty or not self._built:
            # Toujours à 100 % : les tailles viennent du zoom et des poignées de chaque bloc (les valeurs sont
            # posées par la reconstruction)
            self._rebuild()
            if self._text_grow_pending and not self._text_grow_queued and not self._measuring and self.isVisible():
                self._text_grow_queued = True
                QTimer.singleShot(0, self._grow_text_blocks_now)
        else:
            self._update_live_values()

    def _gauge_display(self, g: dict, favs: dict | None = None, off: set | None = None):
        # (valeur, unité, titre) d'une jauge, d'un graphique, d'une jauge linéaire (resolve_display). Titre : le nom
        # donné dans ce bloc, sinon celui du favori, sinon celui de la source. favs (favoris par clé) et off (sources
        # décochées) : calculés une fois pour toutes les jauges d'un rafraîchissement
        live = self.latest_sensors.get(g["key"])
        if favs is None:
            favs = self._favorites_by_key()
        r = resolve_display(g, favs.get(g["key"]), live)
        if g.get("key") and split_sensor_key(g["key"])[0] in (self._sources_off() if off is None else off):
            return (SOURCE_OFF, "", r["name"])      # source décochée : « OFF »
        return (live["value"] if live is not None else None, r["unit"] if r["show_unit"] else "", r["name"])

    def _favorites_by_key(self) -> dict:
        return {s.get("key"): s for s in self.config.get("selected_sensors", [])}

    @staticmethod
    def _panel_decimals(g: dict):
        # Décimales d'une jauge, d'un graphique, d'une jauge linéaire : None (Auto) ou 0 à 3
        return clean_display(g.get("display")).get("decimals")

    @staticmethod
    def _panel_show_name(g: dict) -> bool:
        return clean_display(g.get("display")).get("show_name", True)

    def _update_gauge_values(self):
        favs, off = self._favorites_by_key(), self._sources_off()
        for v in self._gauge_views:
            members = [v["block"]["gauge"]]
            vals = [self._gauge_display(g, favs, off) for g in members]
            # Modèle à deux capteurs : la valeur du second capteur suit (key2 n'existe que pour ces modèles)
            g0 = members[0] if members else {}
            if g0.get("key2"):
                vals.append(self._gauge_display(dict(g0, key=g0["key2"], hw_name=g0.get("hw_name2", ""),
                                                     display=g0.get("display2") or {}), favs, off))
            v["panel"].value_decimals = [self._panel_decimals(g) for g in members]
            v["panel"].value_decimals2 = clean_display(g0.get("display2")).get("decimals")
            if v.get("inset") is not None and vals:
                duo = g0.get("style") in PANEL_DUO_STYLES["gauge"]
                self._set_inset_title(v, g0.get("title_text", "") if duo else vals[0][2])
            v["panel"].set_values(vals)
        # Graphiques et jauges linéaires : v["field"] = « graph » ou « linear »
        for v in self._graph_views:
            g = v["block"][v.get("field", "graph")]
            val = self._gauge_display(g, favs, off)
            v["panel"].value_decimals = self._panel_decimals(g)
            v["panel"].value_decimals2 = clean_display(g.get("display2")).get("decimals")
            if v.get("inset") is not None:
                duo = g.get("style") in PANEL_DUO_STYLES[v.get("field", "graph")]
                self._set_inset_title(v, g.get("title_text", "") if duo else val[2])
            v["panel"].set_values(*val)
            if g.get("key2"):                     # modèle à deux capteurs : le second suit
                v["panel"].set_second(*self._gauge_display(dict(g, key=g["key2"], hw_name=g.get("hw_name2", ""),
                                                                display=g.get("display2") or {}), favs, off))

    def _panel_title_style(self, b: dict, field: str, scale: float, family: str):
        # Jauge, graphique, jauge linéaire : titre « Dans le cadre » s'il est demandé ET que le bloc a un
        # cadre (sinon il est dessiné normalement, et le choix est gardé). Renvoie (style du cadre, titre ou None).
        st = self._block_style(b)
        g = b.get(field) or {}
        if not (self._panel_show_name(g) and g.get("title_pos") == "inset" and title_on_frame(
                dict(st, title_mode="inset"))):
            return dict(st, title_mode="above"), None
        text = self._gauge_display(g)[2] or " "
        icon = g.get("title_icon", "")
        lbl = IconLabel(text, icon, g.get("title_color", "#E6EDF7")) if icon else QLabel(text)
        lbl.setMouseTracking(True)
        f = QFont(family)
        f.setBold(True)
        f.setPixelSize(max(8, int(round((13 if field == "gauge" else 11) * scale))))
        lbl.setFont(f)
        lbl.setStyleSheet(f"color: {g.get('title_color', '#E6EDF7')}; background: transparent;")
        return dict(st, title_mode="inset"), lbl

    @staticmethod
    def _set_inset_title(v: dict, text: str):
        lbl = v["inset"]
        text = text or " "
        if lbl.text() != text:
            lbl.setText(text)
            lbl.adjustSize()
            v["frame"].update()

    def _dt(self, kind: str) -> dict:
        # Réglages de l'horloge ou de la date (ceux de leur bloc ; d'origine si l'overlay n'a pas ce bloc)
        return dt_settings(self.config.get("blocks"), kind)

    def _rebuild_structure(self):
        dt_cfg = self._dt("date")
        zd = self._type_zoom("date")
        self.date_label.setFont(styled_font(dt_cfg["font_family"], max(7.0, float(dt_cfg["font_size"]) * zd),
                                            dt_cfg["bold"], dt_cfg["letter_spacing"]))
        trail = 0 if dt_cfg["rotate"] else trailing_spacing(self.date_label.font())   # rien après le dernier caractère
        self.date_label.setContentsMargins(0, 0, -trail, 0)
        self.date_label.set_rotated(dt_cfg["rotate"])
        self.date_label.set_reserve(self._date_reserve())
        self.date_label.set_flipped(dt_cfg["flip"])
        self.date_label.setStyleSheet(f"color: {dt_cfg['font_color']}; background: transparent;")
        apply_text_glow(self.date_label, dt_cfg["glow"], dt_cfg["font_color"], zd, dt_cfg["halo"],
                        dt_cfg["hard_shadow"])

        clk = self._dt("clock")
        zc = self._type_zoom("clock")
        self.clock_label.setFont(styled_font(clk["font_family"], max(8.0, float(clk["font_size"]) * zc),
                                             clk["bold"], clk["letter_spacing"], clk["italic"]))
        self.clock_label.setStyleSheet(f"color: {clk['font_color']}; background: transparent;")
        self.clock_label.set_clock_style(dict(clk, date_fmt=self.config.get("date_format", DATE_FORMAT_DEFAULT)),
                                         zc)
        # Texte simple (dessiné par QLabel) : l'espacement après le dernier chiffre est retiré
        trail = 0 if self.clock_label.is_drawn() else trailing_spacing(self.clock_label.font())
        self.clock_label.setContentsMargins(0, 0, -trail, 0)
        zb = self._type_zoom("buttons")
        for btn in (self.profile_btn, self.lock_btn, self.gear_btn):
            set_icon_zoom(btn, zb)
        self.icons_layout.setSpacing(max(1, int(round(4 * zb))))
        apply_text_glow(self.clock_label, clk["glow"], clk["font_color"], zc, clk["halo"], clk["hard_shadow"])

        base_st = self.config["sensors_style"]
        base_font_family = base_st.get("font_family", "Segoe UI")
        base_size = base_st.get("font_size", 12)
        base_name_color = base_st.get("name_color", "#B8C2D6")
        base_val_color = base_st.get("value_color", "#4EA8DE")
        base_unit_color = base_st.get("unit_color", "#8D99AE")

        self._rows = []
        self._rows_gen += 1
        # Les cadres des boutons, de l'horloge et de la date sont seulement retirés de la vue ; ceux des autres blocs
        # sont détruits puis recréés
        for w in self._block_widgets:
            w.hide()
            w.deleteLater()
        self._block_widgets = []
        self._block_frames = {}
        self._unit = self._unit_px()           # 1 case, en pixels

        sensors_by_key = {
            s["key"]: s for s in self.config["selected_sensors"] if s.get("enabled", True)
        }

        base = {
            "font_family": base_font_family,
            "size": base_size,
            "name_color": base_name_color,
            "val_color": base_val_color,
            "unit_color": base_unit_color,
            "bold_val": base_st.get("bold_values", True),
            "spacing": base_st.get("letter_spacing", 0),
            "glow": base_st.get("glow", 0),
            "halo": base_st.get("halo", False),
            "hard_shadow": base_st.get("hard_shadow", False),
            "unit_size": base_st.get("unit_size", 90),
            "unit_pos": base_st.get("unit_pos", "right"),
        }

        blocks = self.config.get("blocks") or []
        self._gauge_views = []
        self._graph_views = []
        # Les 3 icônes : dans le bloc Boutons (affiché, ou forcé s'il n'y a pas d'icône près de l'horloge
        # Windows), sinon dans la barre flottante du survol (si l'option est cochée), sinon nulle part
        bb = next((b for b in blocks if b["type"] == "buttons"), None)
        # La vue de l'écran USB n'a jamais d'icône : elle suit seulement la case du bloc
        buttons_in_grid = bb is not None and (bb.get("enabled", True)
                                              or (not self._usb and not self.tray_available()))
        self._place_icons(buttons_in_grid, bb)
        shown = []      # (bloc, widget) dans l'ordre, sans les blocs désactivés
        for block_id, b in enumerate(blocks):
            # Échelle du bloc : son zoom (graphique, jauge linéaire, image : ses textes et ses
            # traits ; sa boîte vient de sa place sur le plan)
            sb = block_zoom(b) / 100.0
            if b["type"] in SINGLE_BLOCK_TYPES and (b.get("enabled", True)
                                                   or (b["type"] == "buttons" and buttons_in_grid)):
                # Boutons (affichés malgré tout sans icône de notification : ils portent la roue crantée), horloge, date
                frame, inner = self._fixed_frames[b["type"]]
                frame.apply_style(self._block_style(b), sb)
                al = "center" if b["type"] == "buttons" else b.get("align")     # boutons : la largeur des icônes
                horiz = {"left": Qt.AlignLeft, "right": Qt.AlignRight}.get(al, Qt.AlignHCenter)
                frame.content_layout().setAlignment(inner, horiz | Qt.AlignVCenter)
                if isinstance(inner, QLabel):
                    inner.setAlignment(horiz | Qt.AlignVCenter)     # texte aligné comme le bloc
                shown.append((b, frame))
            elif b["type"] == "gauge":
                if not (b.get("enabled", True) and (b.get("gauge") or {}).get("key")):
                    continue        # jauge décochée ou sans capteur : elle n'est pas affichée
                frame = BlockFrame()
                panel = GaugePanel()
                # La jauge prend toute la largeur du bloc ; centrée en hauteur
                frame.content_layout().addStretch(1)
                frame.content_layout().addWidget(panel)
                frame.content_layout().addStretch(1)
                st, inset = self._panel_title_style(b, "gauge", sb, base_font_family)
                frame.apply_style(st, sb, inset)
                self._block_widgets.append(frame)
                self._gauge_views.append({"block": b, "frame": frame, "panel": panel, "inset": inset,
                                          "scale": sb})
                shown.append((b, frame))
            elif b["type"] in ("graph", "linear"):
                field = b["type"]
                if not (b.get("enabled", True) and (b.get(field) or {}).get("key")):
                    continue        # graphique / jauge linéaire décoché ou sans capteur : pas affiché
                frame = BlockFrame()
                panel = GraphPanel() if field == "graph" else LinearPanel()
                frame.content_layout().addWidget(panel, 1)       # le dessin prend toute la place du bloc
                st, inset = self._panel_title_style(b, field, sb, base_font_family)
                frame.apply_style(st, sb, inset)
                self._block_widgets.append(frame)
                self._graph_views.append({"block": b, "frame": frame, "panel": panel, "field": field, "inset": inset,
                                          "scale": sb})
                shown.append((b, frame))
            elif not b.get("enabled", True):
                continue            # bloc désactivé (case décochée) : son contenu est gardé, il n'est pas affiché
            elif b["type"] == "text":
                # Bloc de texte : texte libre, police et taille qui suivent le zoom du bloc
                frame = BlockFrame()
                frame.content_layout().addWidget(self._build_text_label(b, sb, base_font_family), 1)
                frame.apply_style(self._block_style(b), sb)
                self._block_widgets.append(frame)
                shown.append((b, frame))
            elif b["type"] == "image":
                # Bloc image : son image est l'image de fond de son style (dessinée par BlockFrame) ; sans image,
                # il garde sa place (invisible avec le style par défaut, panneau décoratif avec un cadre ou un fond).
                # Sa taille naturelle (posé sur le plan, « Ajuster au contenu ») suit les proportions de l'image
                frame = BlockFrame()
                bst = b.get("style") or {}
                filler = ImageFiller(self._unit, bst.get("image", ""), bst.get("image_fit", "fill"), sb)
                frame.content_layout().addWidget(filler)
                frame.apply_style(self._block_style(b), sb)
                self._block_widgets.append(frame)
                shown.append((b, frame))
            else:
                items = [it for it in b.get("items", []) if it["key"] == BLOCK_SPACER or it["key"] in sensors_by_key]
                if not any(it["key"] != BLOCK_SPACER for it in items):
                    continue            # bloc sans capteur affiché : il ne prend pas de place
                frame = self._build_block_widget(b, items, sensors_by_key, sb, base, block_id)
                self._block_widgets.append(frame)
                shown.append((b, frame))

        # Profil sans favori : comment commencer (pas sur l'écran USB, qui n'a pas de clic droit)
        if not self._usb and not any(b["type"] == "sensors" for b, _w in shown) and not sensors_by_key:
            lbl = QLabel(tr("no_sensor"))
            lbl.setWordWrap(True)                   # passe à la ligne, posé sous les blocs (_place_blocks)
            lbl.setAlignment(Qt.AlignCenter)
            f = QFont(base_font_family)
            f.setPointSizeF(max(8.0, base_size - 1))
            lbl.setFont(f)
            lbl.setStyleSheet("color: #7E8A9E; background: transparent;")
            self._block_widgets.append(lbl)
            shown.append(({"type": "sensors", "id": "none", "pos": None}, lbl))

        for b, w in shown:
            w.setParent(self.blocks_container)
            w.show()     # un widget créé après l'affichage de la fenêtre reste « caché » sinon
            self._block_frames[b.get("id", "")] = w
        # Boutons, horloge ou date masqués ou absents de l'overlay : leur cadre est retiré de la vue
        on = {b["type"] for b, _w in shown}
        for t, (frame, _inner) in self._fixed_frames.items():
            frame.setVisible(t in on)
        self._shown = shown
        for v in self._gauge_views:
            g = v["block"]["gauge"]
            # Titre dessiné par la jauge : nom montré, et pas dans le cadre du bloc
            g = dict(g, show_title=self._panel_show_name(g) and v.get("inset") is None)
            v["panel"].configure([g], 100, v.get("scale", 1.0), base_font_family, base_unit_color,
                                 160)
            v["panel"].setVisible(True)
        for v in self._graph_views:
            g = v["block"][v.get("field", "graph")]
            g = dict(g, show_title=self._panel_show_name(g) and v.get("inset") is None)
            v["panel"].configure(g, v.get("scale", 1.0), base_font_family, base_unit_color)
        self._place_blocks()
        self._structure_dirty = False
        self._built = True

    # -- plan -------------------------------------------------------------------------------------
    def _unit_px(self) -> float:
        # 1 case = la hauteur d'une ligne de capteur (police des capteurs + espacement entre deux lignes)
        st = self.config.get("sensors_style", {})
        f = QFont(st.get("font_family", "Segoe UI"))
        f.setPointSizeF(max(7.0, float(st.get("font_size", 12))))
        return max(4.0, QFontMetricsF(f).height() + 4)

    def _place_blocks(self):
        # Pose chaque bloc affiché à sa place du plan ; le conteneur prend la taille des blocs (ou la taille fixe)
        u = float(self._unit or self._unit_px())
        # Chaque bloc affiché à sa place du plan ; un bloc masqué laisse sa place vide
        shown = {b["id"]: b["pos"] for b, _w in self._shown if b.get("pos")}
        fixed = self._fixed_size()
        # Places depuis le coin de l'overlay, le même sur le plan et sur le bureau
        places = {k: list(r) for k, r in shown.items()}
        self._places = places
        W, H = plan_bbox(list(places.values()))
        if not fixed:
            # Cadre qui suit ses blocs : la marge de gauche et du haut est dans leurs places, celle de droite et du
            # bas s'ajoute ici (la même aux quatre côtés)
            W, H = W + PLAN_FRAME_MARGIN, H + PLAN_FRAME_MARGIN
        W, H = max(W, PLAN_MIN_SIZE), max(H, PLAN_MIN_SIZE)
        # Message « aucun capteur » : sous les blocs, sur toute leur largeur, passant à la ligne (en haut à gauche,
        # il passerait sous les boutons et sortirait de la fenêtre au premier lancement)
        note = next((w for b, w in self._shown if b.get("id") == "none"), None)

        def note_height(width: int) -> int:
            if note is None:
                return 0
            return max(0, note.heightForWidth(width) if note.hasHeightForWidth() else note.sizeHint().height())

        cw, ch = max(1, int(round(W * u))), max(1, int(round(H * u)))
        m = self.centralWidget().layout().contentsMargins()
        if fixed:
            cw = max(1, fixed[0] - m.left() - m.right())
            ch = max(1, fixed[1] - m.top() - m.bottom())
        note_h = note_height(cw)
        self.blocks_container.setFixedSize(cw, ch + max(0, note_h))
        self._cell_xy = (u, u)        # taille d'une case (px) : pour situer le fond sur le plan des réglages
        for b, w in self._shown:
            p = places.get(b.get("id")) if b.get("pos") else None
            if w is note:
                w.setGeometry(0, ch, cw, max(1, note_h))
                continue
            if not p:
                # Bloc pas encore placé : en haut à gauche, à sa taille
                w.adjustSize()
                w.move(0, 0)
                continue
            px, py = p[0], p[1]
            x0, y0 = int(round(px * u)), int(round(py * u))
            x1, y1 = int(round((px + p[2]) * u)), int(round((py + p[3]) * u))
            w.setGeometry(x0, y0, max(1, x1 - x0), max(1, y1 - y0))
        # Couches : les blocs « derrière » sous les autres, ceux « devant » par-dessus ; entre deux blocs du même côté,
        # le plus bas dans la liste passe devant
        back = [w for b, w in self._shown if b.get("layer") == "back"]
        front = [w for b, w in self._shown if b.get("layer") != "back"]
        for w in back + front:
            w.raise_()
        for v in self._gauge_views:
            fr = v["frame"]
            m = fr.content_layout().contentsMargins()
            v["panel"].set_available_width(max(20, fr.width() - m.left() - m.right()),
                                           max(20, fr.height() - m.top() - m.bottom()))
        if self._rows and not self._measuring:
            # Lignes de capteurs : remises à la largeur de leur bloc tout de suite (une ligne trop large se réduit)
            for b, w in self._shown:
                if b.get("type") == "sensors" and w.layout() is not None:
                    w.layout().activate()
            self._align_value_columns()

    @staticmethod
    def _gauge_natural_width(b: dict) -> int:
        # Largeur naturelle d'un bloc jauge : GAUGE_MAX_DIAMETER × le zoom du bloc, jamais moins
        # que GAUGE_NATURAL_WIDTH × le zoom
        z = block_zoom(b) / 100.0
        return math.ceil(max(GAUGE_NATURAL_WIDTH, GAUGE_MAX_DIAMETER) * z)

    def _type_zoom(self, kind: str) -> float:
        # Zoom (facteur) du bloc Horloge, Date ou Boutons : leur contenu est construit une fois, hors de la boucle
        b = next((x for x in self.config.get("blocks") or [] if x.get("type") == kind), None)
        return block_zoom(b) / 100.0 if b is not None else 1.0

    def _zoom_fit_signature(self) -> str:
        # Ce qui change la taille du contenu des blocs à zoom (leurs réglages, sauf leur place ; le style et les
        # noms des capteurs ; les formats) : rien n'est remesuré tant qu'elle ne change pas
        cfg = self.config
        zb = [b for b in cfg.get("blocks") or [] if block_family(b) == "A"]
        blocks = [{**{k: v for k, v in b.items() if k != "pos"}, "size": (b.get("pos") or [0, 0, 0, 0])[2:]}
                  for b in zb]
        # Seuls les favoris montrés par ces blocs (jauges) comptent : renommer un capteur d'un bloc de capteurs ne
        # remesure rien
        used = {(b.get("gauge") or {}).get(k) for b in zb for k in ("key", "key2")} - {None, ""}
        favs = [s for s in cfg.get("selected_sensors") or [] if s.get("key") in used]
        # La langue n'y est pas : la date se remesure au réglage suivant (en changer ne doit pas déplacer les blocs).
        # Les couleurs non plus : elles ne changent pas la taille, et chaque remesure reconstruit l'overlay deux fois
        return json.dumps(_without_colors([blocks, cfg.get("sensors_style"), favs,
                                           cfg.get("date_format"), cfg.get("hour_format")]),
                          sort_keys=True, default=str)

    def _date_reserve(self) -> list:
        # Date de chaque jour de l'année en cours, au format choisi : le bloc garde la place de la plus large
        d = self._dt("date")
        key = (date.today().year, d["show_weekday"], self.config.get("date_format", "dmy"), get_language())
        cache = self._date_reserve_cache
        if cache and cache[0] == key:
            return cache[1]
        first = date(key[0], 1, 1)
        texts = sorted({format_overlay_date(datetime.combine(first + timedelta(n), time()), key[1], key[2])
                        for n in range(366)})
        self._date_reserve_cache = (key, texts)
        return texts

    @staticmethod
    def _apply_zoom_sizes(todo: list, sizes: dict) -> bool:
        # Donne à chaque bloc à zoom la taille de son contenu, sur place : personne d'autre ne bouge (des blocs
        # peuvent alors se recouvrir, l'utilisateur les replace)
        changed = False
        for b in todo:
            s = sizes.get(b["id"])
            if s:
                new = clean_pos([b["pos"][0], b["pos"][1], s[0], s[1]])
                changed |= new != b["pos"]
                b["pos"] = new
        return changed

    @staticmethod
    def _plan_extent(blocks: list) -> tuple:
        # Bords du plan (gauche, haut, droite, bas) : de tous les blocs posés, et des blocs affichés (l'overlay est
        # recadré sur eux) ; tant qu'ils ne bougent pas, la fenêtre garde sa taille
        out = ()
        for group in ([b for b in blocks if b.get("pos")],
                      [b for b in blocks if b.get("pos") and b.get("enabled", True)]):
            ps = [b["pos"] for b in group]
            out += ((min(p[0] for p in ps), min(p[1] for p in ps), max(p[0] + p[2] for p in ps),
                     max(p[1] + p[3] for p in ps)) if ps else (0.0, 0.0, 0.0, 0.0))
        return out

    def fit_zoom_blocks(self) -> bool:
        # Blocs à zoom (block_family « A ») affichés : leur taille suit leur contenu × leur zoom (le bloc tient sans
        # repère ⚠), sur place : un zoom ne déplace aucun autre bloc.
        # Vrai si des places ont changé (enregistrées, reprises par les réglages)
        if self._measuring or self._zoom_fitting:
            return False
        if not self.isVisible():
            self._text_grow_pending = True      # rejouée au retour de l'overlay à l'écran (showEvent)
            return False
        blocks = self.config.get("blocks") or []
        todo = [b for b in blocks if block_family(b) == "A" and b.get("pos") and b.get("enabled", True)]
        if not todo or self._zoom_fit_signature() == self._zoom_fit_sig:
            if self._structure_dirty or not self._built:
                self._render_content()
            return False
        # La mesure reconstruit les blocs elle-même : pas de reconstruction avant elle
        self._place_new_blocks()
        self._zoom_fitting = True
        changed = False
        fresh = False       # vrai quand l'ajustement de la fenêtre vient de tout reconstruire et poser
        try:
            extent0 = self._plan_extent(blocks)
            changed = self._apply_zoom_sizes(todo, self.measure_blocks())
            self._structure_dirty = True
            extent = self._plan_extent(blocks)
            if changed and not (len(extent) == len(extent0)
                                and all(abs(a - c) < 1e-6 for a, c in zip(extent, extent0))):
                # L'étendue du plan change : la fenêtre la suit (sinon seul le contenu est refait)
                with self._no_paint():
                    self.fit_to_content()
                fresh = not self._structure_dirty
        finally:
            self._zoom_fitting = False
            if not fresh:
                self._structure_dirty = True
        if changed:
            self._save()
            dlg = self._settings_dialog
            if dlg is not None:
                try:
                    dlg._adopt_host_positions()     # le dialogue reprend les places et les zooms
                except RuntimeError:
                    pass
        self._render_content()
        self._zoom_fit_sig = self._zoom_fit_signature()
        return changed

    def measure_blocks(self) -> dict:
        # Taille naturelle de chaque bloc affiché, en cases (au 1/20 de case supérieur), chacun à son zoom
        saved = self._measuring
        self._measuring = True
        out = {}
        try:
            self._rebuild_structure()
            self._update_live_values()
            for v in self._gauge_views:
                v["panel"]._avail_h = None
                v["panel"].set_available_width(math.ceil(self._gauge_natural_width(v["block"])))
            flush_layouts()
            u = self._unit_px()
            for b, w in self._shown:
                if b.get("id") in (None, "none"):
                    continue
                lay = w.layout()
                if lay is not None:
                    lay.invalidate()
                    lay.activate()
                hint = w.sizeHint()
                width = hint.width()
                if b["type"] == "gauge":
                    # La jauge prend la largeur qu'on lui donne : on la mesure à sa largeur naturelle
                    width = max(width, math.ceil(self._gauge_natural_width(b)) + w.horizontal_margins())
                elif b["type"] == "sensors":
                    # Un peu d'air : les valeurs changent de largeur en direct (l'horloge et la date ont déjà la place
                    # de leur texte le plus large : rien de plus, l'alignement les met contre le bord)
                    width += u * 0.4
                # Au 1/20 de case près (une image « Centrer » prend presque exactement sa taille)
                out[b["id"]] = (max(1.0, ceil_fine(width / u)), max(PLAN_MIN_SIZE, ceil_fine(hint.height() / u)))
        finally:
            self._measuring = saved
            self._structure_dirty = True
        return out

    def _ensure_plan(self) -> bool:
        # Blocs sans place sur le plan (bloc qui vient d'être créé, premier lancement) : posés à la taille de
        # leur contenu, sous les autres
        blocks = self.config.get("blocks") or []
        missing = [b for b in blocks if not b.get("pos")]
        if not missing or self._ensuring_plan:
            return False
        if not self.isVisible():
            # Les tailles ne sont justes qu'une fois la fenêtre affichée : on placera ces blocs juste après
            if not self._plan_pending:
                self._plan_pending = True
                QTimer.singleShot(0, self._ensure_plan_later)
            return False
        self._ensuring_plan = True
        try:
            sizes = self.measure_blocks()
            u1 = self._unit_px()
            first_run = len(missing) == len(blocks)
            for b in missing:
                # Bloc pas encore mesurable (graphique sans capteur : non affiché) : sa taille naturelle
                kind, ori = b.get("type"), (b.get("linear") or {}).get("orientation", "horizontal")
                nat = GRAPH_NATURAL_SIZE if kind == "graph" else \
                    LINEAR_NATURAL_SIZE[ori] if kind == "linear" else \
                    GAUGE_NATURAL_SIZE if kind == "gauge" else None
                default = (ceil_half((nat[0] + 12) / u1), ceil_half((nat[1] + 12) / u1)) if nat else \
                    tuple(IMAGE_BLOCK_SIZE) if kind == "image" else (8.0, 2.0)
                w, h = sizes.get(b.get("id")) or default
                _W, H = plan_bbox([x["pos"] for x in blocks if x.get("pos") and x is not b])
                # Cadre qui suit ses blocs : le bloc neuf garde la demi-case de marge des autres
                m = PLAN_FRAME_MARGIN if clean_plan(self.config.get("plan"))["target"] is None else 0.0
                # Premier lancement : un peu d'air entre la date et le titre du bloc de capteurs
                gap = PLAN_FRAME_MARGIN if first_run and H and b.get("type") == "sensors" else 0.0
                b["pos"] = clean_pos([m, max(H + gap, m), w, h])
                if block_family(b) == "A":
                    b.setdefault("zoom", 100)       # nouveau bloc : son contenu à 100 %
            if first_run:
                # Premier lancement : une colonne, à la largeur du bloc le plus large ; un bloc à zoom (horloge, date,
                # boutons) garde la taille de son contenu, au milieu
                width = max(b["pos"][2] for b in blocks)
                for b in blocks:
                    if block_family(b) == "A":
                        x, y, w, h = b["pos"]
                        b["pos"] = clean_pos([x + (width - w) / 2, y, w, h])
                    else:
                        b["pos"][2] = width
        finally:
            self._ensuring_plan = False
        self._structure_dirty = True
        return True

    def _ensure_plan_later(self):
        if self._ensuring_plan:
            # Demande livrée pendant la mesure des blocs (flush_layouts) : ils n'ont pas encore de place, l'overlay
            # prendrait une taille vide ; refaite une fois la mesure finie
            QTimer.singleShot(PLAN_RETRY_MS, self._ensure_plan_later)
            return
        self._plan_pending = False
        if self.isVisible() and any(not b.get("pos") for b in self.config.get("blocks") or []):
            self._structure_dirty = True
            self._render_content()
            self.fit_to_content()
        elif not self.isVisible() and any(not b.get("pos") for b in self.config.get("blocks") or []):
            QTimer.singleShot(200, self._ensure_plan_later)
            self._plan_pending = True

    def _grow_text_blocks_soon(self):
        # Au chargement d'un profil (lancement, changement de profil) : une fois l'overlay affiché et construit
        self._text_grow_pending = True
        if self.isVisible() and not self._text_grow_queued:
            # Déjà affiché (au lancement, la fenêtre paraît avant) : la demande part au prochain tour
            self._text_grow_queued = True
            QTimer.singleShot(0, self._replay_text_grow)

    def _grow_text_blocks_now(self) -> bool:
        # Un bloc de texte qui ne tient plus s'allonge tout seul (au chargement d'un profil, ou quand la
        # police des capteurs qu'il utilise change), comme quand on modifie son texte ; jamais raccourci tout seul ;
        # les blocs posés sous lui descendent. Sauf un bloc rapetissé exprès par
        # l'utilisateur (text["user_height"]) : il garde sa hauteur, avec le coin rouge « déborde »
        self._text_grow_queued = False
        if self._measuring or not self.isVisible():
            # Overlay masqué (raccourci) ou en pleine mesure : la demande reste en attente jusqu'à la prochaine
            # construction de l'overlay affiché ou son retour à l'écran ; aussi quand elle vient d'un changement de
            # police des capteurs (pas seulement du chargement)
            self._text_grow_pending = True
            return False
        self._text_grow_pending = False
        blocks = self.config.get("blocks") or []
        grown = False
        for b in blocks:
            if (b.get("type") == "text" and b.get("enabled", True) and b.get("pos") and block_family(b) != "A"
                    and not (b.get("text") or {}).get("user_height")):
                grown |= grow_block_by(blocks, b, self.text_block_missing_rows(b["id"]))
        if not grown:
            return self.fit_zoom_blocks()       # chargement d'un profil : les blocs à zoom suivent leur contenu
        self._save()
        with self._no_paint():
            self._structure_dirty = True
            self.fit_to_content()
        dlg = self._settings_dialog
        if dlg is not None:
            try:
                dlg._adopt_host_positions()     # le dialogue reprend les nouvelles places
            except RuntimeError:
                pass
        self.fit_zoom_blocks()                  # les blocs à zoom suivent aussi, après les textes
        return True

    def text_block_missing_rows(self, bid: str) -> float:
        # Bloc de texte : cases qui manquent en hauteur pour que tout le texte tienne, à sa largeur actuelle
        # (0 s'il tient) ; sert à l'agrandir tout seul quand on change son texte ou sa police
        for b, w in self._shown:
            if b.get("id") != bid or b.get("type") != "text":
                continue
            need = w.heightForWidth(w.width()) if w.hasHeightForWidth() else w.sizeHint().height()
            unit = float(self._unit or self._unit_px())
            return max(0.0, (need - w.height()) / max(1.0, unit)) if need > w.height() + 2 else 0.0
        return 0.0

    def fit_block_to_content(self, bid: str):
        # « Ajuster ce bloc à son contenu » : sa taille naturelle, à son zoom (le bloc tient alors sans repère ⚠)
        sizes = self.measure_blocks()
        self._structure_dirty = True
        return sizes.get(bid)

    def blocks_outside_frame(self) -> set:
        # Taille fixe : blocs affichés qui dépassent le bord de l'overlay (coupés ; ⚠ dans la liste des blocs)
        ux, uy = self._cell_xy or (0.0, 0.0)
        if not self._fixed_size() or ux <= 0 or uy <= 0:
            return set()
        cw, ch = self.blocks_container.width() / ux, self.blocks_container.height() / uy
        return {b["id"] for b, _w in self._shown
                if b.get("pos") and (b["pos"][0] + b["pos"][2] > cw + 0.01 or b["pos"][1] + b["pos"][3] > ch + 0.01)}

    def block_overflows(self) -> set:
        # Blocs dont le contenu ne tient pas dans leur place (⚠ dans la liste des blocs)
        out = set()
        # Les valeurs des capteurs changent de largeur en direct : une petite marge avant de signaler
        slack = max(2, int(float(self._unit or 16) * 0.5))
        for b, w in self._shown:
            if not b.get("pos") or b.get("id") in (None, "none"):
                continue
            # Un graphique se resserre : il ne déborde que sous sa taille minimale
            hint = w.minimumSizeHint() if b["type"] in ("graph", "linear") else w.sizeHint()
            if b["type"] == "image":
                continue                # une image s'ajuste toujours à son bloc : jamais de débordement
            if b["type"] == "text" and w.hasHeightForWidth():
                # Texte qui revient à la ligne : il déborde seulement si, à la largeur du bloc, il dépasse en bas
                if w.heightForWidth(w.width()) > w.height() + 2:
                    out.add(b["id"])
                continue
            if hint.height() > w.height() + 2 or hint.width() > w.width() + (slack if b["type"] == "sensors" else 2):
                out.add(b["id"])
        return out

    def _place_icons(self, in_grid: bool, bb: dict | None):
        # Range les 3 icônes dans le bloc Boutons ou dans la barre flottante du survol
        self._hover_mode = (not in_grid) and bool((bb or {}).get("hover"))
        self._hover_corner = (bb or {}).get("corner", "top_right")
        self.icons_layout.setDirection(QBoxLayout.BottomToTop if (bb or {}).get("vertical") else QBoxLayout.LeftToRight)
        if in_grid:
            if self.icons_group.parent() is not self.buttons_frame:
                self.buttons_frame.content_layout().addWidget(self.icons_group, 0, Qt.AlignCenter)
            self.hover_bar.hide()
        else:
            if self.icons_group.parent() is not self.hover_bar:
                self.hover_bar.layout().addWidget(self.icons_group)
            if not self._hover_mode:
                self.hover_bar.hide()
        self.icons_group.show()

    def _show_hover_bar(self, show: bool):
        if not self._hover_mode or not show:
            self.hover_bar.hide()
            return
        self.hover_bar.adjustSize()
        c = self.centralWidget()
        m = 6
        x = m if "left" in self._hover_corner else c.width() - self.hover_bar.width() - m
        y = m if "top" in self._hover_corner else c.height() - self.hover_bar.height() - m
        self.hover_bar.move(max(0, x), max(0, y))
        self.hover_bar.show()
        self.hover_bar.raise_()

    def enterEvent(self, event):
        self._show_hover_bar(True)
        self._set_grip_shown(self._resize_mode())
        super().enterEvent(event)

    def leaveEvent(self, event):
        # Petit délai : la souris peut passer un instant hors de la fenêtre en visant une icône du bord
        QTimer.singleShot(250, lambda: self._show_hover_bar(self.geometry().contains(QCursor.pos())))
        if not self._resizing:
            self._set_grip_shown(False)
        super().leaveEvent(event)

    def _set_grip_shown(self, on: bool):
        if on != self._grip_shown:
            self._grip_shown = on
            r = self.rect()
            self.update(QRect(r.right() - 16, r.bottom() - 16, 17, 17))

    def _build_block_widget(self, block: dict, items: list, sensors_by_key: dict, scale: float,
                            base: dict, block_id: int) -> QWidget:
        # Un bloc de capteurs : cadre (fond, bord), titre facultatif, puis ses capteurs et lignes vides
        frame = BlockFrame()
        lay = frame.content_layout()
        lay.setSpacing(max(2, int(round(4 * scale))))
        style = self._block_style(block)
        title = None
        if block.get("show_title") and block.get("title"):
            # Titre en onglet ou sur une pastille sans couleur propre : lisible sur la couleur du cadre
            tab = bool(style.get("border")) and style.get("title_mode") in ("tab", "slant", "pill")
            color = style.get("title_color") or (tab_text_color(style.get("border_color", "")) if tab
                                                 else base["unit_color"])
            if style.get("title_mode") == "side":
                # Titre sur le côté : tourné (de bas en haut, ou de haut en bas), avec son icône
                title = IconLabel(block["title"], style.get("title_icon", ""), color, rotated=True,
                                  flipped=bool(style.get("title_flip")))
            elif style.get("title_icon"):
                title = IconLabel(block["title"], style.get("title_icon", ""), color)
            else:
                title = QLabel(block["title"])
                title.setStyleSheet(f"color: {color}; background: transparent;")
            title.setMouseTracking(True)
            # Police du titre : la sienne, sinon celle des capteurs
            title.setFont(styled_font(style.get("title_font") or base["font_family"],
                                      max(7.0, base["size"] * 0.85 * scale), style.get("title_bold", True),
                                      style.get("title_spacing", 0)))
        side = title is not None and style.get("title_mode") == "side"
        inset = title is not None and title_on_frame(style)
        rows_mode = block.get("rows", "left")
        # Alignement du titre : le sien, ou (auto) celui des lignes (étalées : à gauche, comme les noms)
        title_align = style.get("title_align", "auto")
        if side:
            # Sur le côté : à gauche = en bas, au centre d'office, à droite = en haut, dans les deux sens (le texte
            # retourné commence en haut : ses deux bouts s'échangent)
            ends = {"left": Qt.AlignLeft, "right": Qt.AlignRight}
            if style.get("title_flip"):
                ends = {"left": Qt.AlignRight, "right": Qt.AlignLeft}
            title.setAlignment(ends.get(title_align, Qt.AlignHCenter) | Qt.AlignVCenter)
        elif title_align == "auto":
            title_align = rows_mode
        if title is not None and not inset:
            title.setAlignment({"center": Qt.AlignHCenter, "right": Qt.AlignRight}.get(title_align, Qt.AlignLeft)
                               | Qt.AlignVCenter)
            lay.addWidget(title)
        frame.apply_style(style, scale, title if inset else None, gutter=sensor_block_gutter(scale),
                          title_align=title_align)
        # None = ligne vide du bloc (BLOCK_SPACER), sinon le favori avec, de son placement dans ce bloc, son style
        # propre (« _style », sinon le style par défaut) et son affichage (« _disp » : nom, décimales, unité)
        entries = [None if it["key"] == BLOCK_SPACER
                   else dict(sensors_by_key[it["key"]], _style=it.get("style") or {}, _disp=it.get("display") or {})
                   for it in items]
        # Position verticale des lignes dans la hauteur du bloc : en haut, au milieu, en bas ou réparties
        valign = block.get("valign", "top")
        if valign in ("middle", "bottom") or (valign == "spread" and len(entries) < 2):
            lay.addStretch(1)
        self._fill_column(lay, entries, scale, base, block_id, rows_mode, spread_v=valign == "spread")
        if valign in ("top", "middle") or (valign == "spread" and len(entries) < 2):
            lay.addStretch(1)
        return frame

    def _block_style(self, block: dict) -> dict:
        # Style propre au bloc s'il en a un, sinon le style commun à tous les blocs
        return clean_block_style(block.get("style"))

    def _fill_column(self, layout, items: list, scale: float, base: dict, col_id: int = 0, mode: str = "left",
                     spread_v: bool = False):
        # Lignes groupées (left, center, right) : les valeurs suivent le nom le plus long du bloc, et tout le groupe
        # (nom, valeur, unité en colonnes) se place à gauche, au centre ou à droite ; étalées (spread) : les valeurs
        # sont poussées contre le bord droit du bloc
        grouped = mode != "spread"
        rows = []
        for i, item in enumerate(items):
            if spread_v and i:
                layout.addStretch(1)    # lignes réparties sur toute la hauteur du bloc
            if item is None:            # ligne vide du bloc
                spacer_w = QWidget()
                spacer_w.setMouseTracking(True)
                spacer_w.setFixedHeight(max(8, int(round(base["size"] * scale * 0.9))))
                layout.addWidget(spacer_w)
                spacer_w.show()
                continue
            block_w, row = self._build_sensor_block(item, scale, base, mode)
            row["col"] = col_id
            row["lay"] = layout
            layout.addWidget(block_w)
            # un widget créé après l'affichage de la fenêtre reste « caché » pour la mise en page tant qu'on ne
            # l'affiche pas
            block_w.show()
            self._rows.append(row)
            rows.append(row)
        if grouped and rows:
            if not any(isinstance(r["lbl_name"], IconLabel) or r["lbl_name"].text() for r in rows):
                # Aucun nom ni icône dans le bloc : pas de colonne vide, la valeur commence au bord du bloc
                for r in rows:
                    r["lbl_name"].hide()
                return
            w_name = max(int(r["lbl_name"].sizeHint().width()) for r in rows)
            for r in rows:
                r["lbl_name"].setMinimumWidth(w_name)
                r["name_col"] = True       # colonne des noms commune : remise à sa largeur quand la ligne se réduit

    def _build_sensor_block(self, item: dict, scale: float, base: dict, mode: str = "spread"):
        key = item["key"]
        shown = resolve_display({"key": key, "display": item.get("_disp")}, item, self.latest_sensors.get(key))
        display_name = shown["name"]

        # Style propre au capteur dans ce bloc, sinon le style par défaut de l'overlay
        own = item.get("_style") or {}
        s_font_family = own.get("font_family", base["font_family"])
        raw_size = own.get("font_size", base["size"])
        s_size = max(7.0, float(raw_size) * scale)   # taille fractionnaire : suit le zoom sans paliers
        name_color = own.get("name_color", base["name_color"])
        val_color = own.get("value_color", base["val_color"])
        unit_color = own.get("unit_color", base["unit_color"])
        bold_val = own.get("bold_values", base["bold_val"])
        spacing = own.get("letter_spacing", base["spacing"])
        glow = own.get("glow", base["glow"])
        halo = own.get("halo", base["halo"])
        hard = own.get("hard_shadow", base["hard_shadow"])
        u_size = max(7.0, s_size * own.get("unit_size", base.get("unit_size", 90)) / 100.0)
        unit_pos = own.get("unit_pos", base.get("unit_pos", "right"))
        stacked = unit_pos in ("above", "below")

        block_w = QWidget()
        block_w.setMouseTracking(True)
        block_l = QVBoxLayout(block_w)
        block_l.setContentsMargins(0, 0, 0, 0)
        block_l.setSpacing(max(1, int(round(2 * scale))))

        row_w = QWidget()
        row_w.setMouseTracking(True)
        row_l = QHBoxLayout(row_w)
        row_l.setContentsMargins(0, 0, 0, 0)
        row_l.setSpacing(max(4, int(round(6 * scale))))

        if shown["icon"]:
            # Icône devant le nom, de la couleur du nom
            lbl_name = IconLabel(display_name, shown["icon"], name_color)
        else:
            lbl_name = QLabel(display_name)
            lbl_name.setStyleSheet(f"color: {name_color}; background: transparent;")
        lbl_name.setFont(styled_font(s_font_family, s_size, False, spacing))

        lbl_val = QLabel("—")
        lbl_val.setFont(styled_font(s_font_family, s_size, bool(bold_val), spacing))
        lbl_val.setStyleSheet(f"color: {val_color}; background: transparent;")
        # Largeur du plus grand nombre attendu (selon les décimales) : comptée seulement pour mesurer le bloc, qui
        # garde ainsi la place d'une valeur qui grandit ; affichée, la valeur prend sa vraie largeur
        dec = clean_display(item.get("_disp")).get("decimals")
        ref_txt = "8888" + ("." + "8" * dec if isinstance(dec, int) and dec > 0 else "" if dec == 0 else ".8")
        val_ref = int(lbl_val.fontMetrics().horizontalAdvance(ref_txt))
        # Chiffres alignés à droite dans la colonne des valeurs (les mêmes d'une ligne à l'autre) ; le groupe nom,
        # valeur, unité se place ensuite dans le bloc selon « Lignes »
        lbl_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        lbl_unit = QLabel("")
        lbl_unit.setFont(styled_font(s_font_family, u_size, False, spacing))
        lbl_unit.setStyleSheet(f"color: {unit_color}; background: transparent;")
        lbl_unit.setVisible(False)
        # À droite de la valeur : contre elle, à gauche de sa colonne ; ailleurs, au bord droit, comme les chiffres
        lbl_unit.setAlignment((Qt.AlignLeft if unit_pos == "right" else Qt.AlignRight) | Qt.AlignVCenter)
        for lbl, color in ((lbl_name, name_color), (lbl_val, val_color), (lbl_unit, unit_color)):
            apply_text_glow(lbl, glow, color, scale, halo, hard)

        grouped = mode != "spread"
        if mode in ("center", "right"):
            row_l.addStretch()          # groupe centré ou contre le bord droit
        if shown["show_name"]:
            row_l.addWidget(lbl_name)
        elif grouped or shown["icon"]:
            # Nom caché : sa colonne reste (la valeur reste alignée sur les autres), avec son icône s'il en a une
            lbl_name.setText("")
            row_l.addWidget(lbl_name)
        else:
            lbl_name.hide()                 # valeur seule (nom caché dans ce bloc)
        if not grouped:
            row_l.addStretch()          # valeur contre le bord droit du bloc
        if stacked:
            # Unité au-dessus ou en dessous : valeur et unité l'une sur l'autre, dans la même colonne
            stack = QWidget()
            stack.setMouseTracking(True)
            stack_l = QVBoxLayout(stack)
            stack_l.setContentsMargins(0, 0, 0, 0)
            stack_l.setSpacing(0)
            for lbl in ((lbl_unit, lbl_val) if unit_pos == "above" else (lbl_val, lbl_unit)):
                stack_l.addWidget(lbl)
            row_l.addWidget(stack)
        elif unit_pos == "left":
            row_l.addWidget(lbl_unit)
            row_l.addWidget(lbl_val)
        else:
            row_l.addWidget(lbl_val)
            row_l.addWidget(lbl_unit)
        if mode in ("left", "center"):
            row_l.addStretch()          # la place en trop à droite (ou des deux côtés)
        block_l.addWidget(row_w)

        return block_w, {
            "key": key,
            "item": item,
            "lbl_name": lbl_name,
            "lbl_val": lbl_val,
            "lbl_unit": lbl_unit,
            "val_color": val_color,
            "name_color": name_color,
            "unit_color": unit_color,
            "val_ref": val_ref,
            "col": 0,
            # Polices d'origine : la ligne se réduit à partir d'elles quand elle ne tient pas dans le bloc
            "fonts": (lbl_name.font(), lbl_val.font(), lbl_unit.font()),
            "spacing_px": row_l.spacing(),
            "stacked": stacked,
            "fit": 1.0,
        }

    def _measure_natural_size(self) -> tuple[int, int]:
        # Taille réelle du contenu ; _content_hint() fait les mises en page en attente des widgets qui viennent
        # d'être créés
        self._measuring = True
        try:
            self._rebuild_structure()
            self._update_live_values()
            hint = self._content_hint()
            w, h = max(1, int(hint.width())), max(1, int(hint.height()))
        finally:
            self._measuring = False
            self._structure_dirty = True
        return max(self.minimumWidth(), w), max(self.minimumHeight(), h)

    @staticmethod
    def _plan_footprint(blocks: list):
        # Tous les blocs posés sur le plan : la taille du contenu ne dépend que des bords du plan et de ce qui décide
        # si chaque bloc est affiché (case, capteur) ; couleurs, cadres, polices, taille d'un bloc à l'intérieur du
        # plan n'y changent rien (un contenu trop grand déborde de sa place, sans agrandir l'overlay). Sinon (bloc
        # à poser) : les blocs entiers
        if not blocks or any(not b.get("pos") for b in blocks):
            return blocks
        out = [CEKOverlayWindow._plan_extent(blocks)]
        for b in blocks:
            sub = next((b.get(k) for k in ("gauge", "graph", "linear") if isinstance(b.get(k), dict)), None) or {}
            out.append((b.get("id"), b.get("type"), b.get("enabled", True), sub.get("key"),
                        [it.get("key") for it in b.get("items") or []]))
        return out

    def _natural_key(self) -> str:
        cfg = self.config
        parts = {k: cfg.get(k) for k in ("sensors_style", "date_format", "hour_format")}
        blocks = cfg.get("blocks") or []
        parts["blocks"] = self._plan_footprint(blocks)
        # Favoris : avec le plan, seuls comptent ceux qui sont cochés (ils décident si un bloc est affiché), pas
        # leurs noms ni leurs réglages
        favs = cfg.get("selected_sensors")
        parts["selected_sensors"] = favs if parts["blocks"] is blocks else \
            sorted(str(s.get("key")) for s in favs or [] if s.get("enabled", True))
        parts["plan"] = cfg.get("plan")
        parts["lang"] = get_language()
        parts["nf"] = get_number_format()           # « 3 600.0 » et « 3600.0 » n'ont pas la même largeur
        parts["hw"] = bool(self.latest_sensors)
        return json.dumps(parts, sort_keys=True, default=str)

    def _fresh_natural_size(self) -> tuple[int, int]:
        size = self._measure_natural_size()
        self._natural_cache = (self._natural_key(), size)
        return size

    def _natural_size(self) -> tuple[int, int]:
        # Taille naturelle du contenu, mesurée une seule fois tant que le contenu ne change pas
        cache = self._natural_cache
        if cache and cache[0] == self._natural_key():
            return cache[1]
        return self._fresh_natural_size()

    def _apply_geometry(self, x: int, y: int, w: int, h: int):
        win = self.config["window"]
        win["width"], win["height"] = int(w), int(h)
        # Overlay ramené ailleurs par un écran absent : sa place choisie reste celle enregistrée
        win["x"], win["y"] = self._home_pos if self._home_pos is not None else (int(x), int(y))
        self._resize_and_rebuild(lambda: self.setGeometry(int(x), int(y), int(w), int(h)))
        if self._gesture is None:       # pendant un geste du coin ou d'un bord, enregistré une fois à la fin
            self._save()

    def _resize_and_rebuild(self, resize):
        # Nouvelle taille et contenu reconstruit, une seule fois : marqué à refaire avant de changer la taille, il
        # est reconstruit par resizeEvent si la taille change, sinon ici
        self._structure_dirty = True
        resize()
        if self._structure_dirty:
            self._render_content()
        self.update()

    def fit_to_content(self, size: tuple[int, int] | None = None):
        # size : taille du contenu tout juste mesurée (pas mesurée une seconde fois)
        with self._no_paint():
            return self._fit_to_content_now(size)

    def _fit_to_content_now(self, size: tuple[int, int] | None = None):
        # Ajuste la fenêtre à son contenu : le contenu est construit à 100 % (les tailles viennent du zoom et des
        # poignées de chaque bloc) et mesuré, la fenêtre prend cette taille, même plus grande que son écran (la
        # ligne rouge de « Fenêtre et fond » le dit). Taille fixe : la fenêtre prend celle-ci
        fixed = self._fixed_size()
        if fixed:
            self._apply_geometry(self.x(), self.y(), fixed[0], fixed[1])
        else:
            w, h = size or self._fresh_natural_size()
            self._apply_geometry(self.x(), self.y(), w, h)
            if self._content_overflows():
                self._grow_to_real_content()       # filet de sécurité : rien ne doit être coupé
        self._ensure_on_screen()

    def _grow_to_real_content(self):
        # Le contenu réel peut dépasser sa mesure (valeurs arrivées entre-temps, jauges qui suivent la largeur) : la
        # fenêtre grandit juste assez, en quelques passes, pour que rien ne soit coupé
        try:
            flush_layouts()
            grown = False
            for _ in range(4):
                hint = self._content_hint()
                nw, nh = max(self.width(), int(hint.width())), max(self.height(), int(hint.height()))
                if (nw, nh) == (self.width(), self.height()):
                    break
                self.setGeometry(self.x(), self.y(), nw, nh)
                self._render_content()
                grown = True
            if grown:
                win = self.config["window"]
                win["width"], win["height"] = self.width(), self.height()
                self._save()
        except Exception:
            log_once("Ajustement au contenu réel :\n" + traceback.format_exc())

    def _update_clock(self, now: datetime | None = None):
        # Sans bloc Horloge affiché, rien à refaire (la minuterie tourne 4 fois par seconde)
        if not self.clock_label.isVisible():
            return
        now = now or datetime.now()
        txt = format_overlay_time(
            now,
            self._dt("clock")["show_seconds"],
            self.config.get("hour_format", "24h"),
        )
        self.clock_label.set_time(now)
        if self.clock_label.text() != txt:
            self.clock_label.setText(txt)

    def _is_locked(self) -> bool:
        return bool(self.config["window"].get("locked", False))

    def toggle_lock(self):
        self._set_locked(not self._is_locked())

    def _set_locked(self, locked: bool):
        self.config["window"]["locked"] = bool(locked)
        self._apply_lock_state()
        self._save()
        dlg = self._settings_dialog
        if dlg is not None:
            dlg.set_lock_from_overlay(bool(locked))

    def _apply_lock_state(self):
        locked = self._is_locked()
        self.lock_btn.set_locked(locked)
        if locked:
            # Verrouillé : on abandonne tout déplacement / redimensionnement en cours
            self._resizing = False
            self._drag_pos = None
        self.setCursor(Qt.ArrowCursor)
        self.update()

    def profile_menu_entries(self) -> list[tuple[str, str, bool]]:
        # (fichier, nom, actif) pour chaque profil
        active = self.config.get("active_profile", "")
        return [(p["file"], p["name"], p["file"] == active) for p in list_profiles()]

    def _active_profile_name(self) -> str:
        active = self.config.get("active_profile", "")
        for fname, name, _ in self.profile_menu_entries():
            if fname == active:
                return name
        return active or ""

    def _update_profile_button(self):
        btn = getattr(self, "profile_btn", None)
        if btn is None:
            return
        dialog_open = self._settings_dialog is not None
        btn.setEnabled(not dialog_open)
        if dialog_open:
            btn.setToolTip(tr("tip_profile_disabled"))
        else:
            btn.setToolTip(tr("tip_profile", name=self._active_profile_name()))
        btn.update()

    # -- accès sans le bloc Boutons : clic droit sur l'overlay et icône près de l'horloge Windows ----------
    def tray_available(self) -> bool:
        return self.tray is not None

    def _setup_tray(self):
        self.tray = None
        self._tray_menu = None
        try:
            if not QSystemTrayIcon.isSystemTrayAvailable():
                log_once("Zone de notification indisponible : le bloc Boutons reste affiché")
                return
            self.tray = QSystemTrayIcon(app_tray_icon(), self)
            self.tray.setToolTip(APP_DISPLAY_NAME)
            self._tray_menu = QMenu()
            self._tray_menu.setStyleSheet(MENU_STYLE)
            # Menu rempli à chaque ouverture : état du cadenas, profils et visibilité toujours à jour
            self._tray_menu.aboutToShow.connect(lambda: self._fill_overlay_menu(self._tray_menu, True))
            self.tray.setContextMenu(self._tray_menu)
            self.tray.activated.connect(self._on_tray_activated)
            self.tray.show()
        except Exception:
            self.tray = None
            log_once("Icône de la zone de notification :\n" + traceback.format_exc())

    def _schedule_tick(self):
        # Une alarme passée et pas encore faite (« seen ») affiche son overlay : à l'heure dite, ou au lancement
        # et au réveil si elle a été manquée. Réglages ou question à l'écran : elle attend leur fermeture
        try:
            sched = self.config.get("schedule") or {}
            # Overlays de l'écran du PC seulement : ceux de l'écran USB ont leurs alarmes à part
            ids = {oid for oid, _n in profile_overlays(self.config)} - usb_overlay_ids(self.config)
            now = datetime.now()
            tip = APP_DISPLAY_NAME
            nxt = next_alarm(sched.get("alarms") or [], ids, now) if len(ids) >= 2 else None
            if nxt is not None:
                name = dict(profile_overlays(self.config)).get(nxt[1]["overlay"], "")
                tip += "\n" + tr("tray_next_alarm", name=name, when=alarm_when_text(nxt[0], now))
            if self.tray is not None and self.tray.toolTip() != tip:
                self.tray.setToolTip(tip)
            if len(ids) < 2:
                return
            last = last_alarm(sched.get("alarms") or [], ids, now)
            if last is None:
                return
            when = last[0].isoformat(timespec="minutes")
            seen = seen_not_ahead(sched, now) if isinstance(sched, dict) else ""
            if seen and when <= seen:
                return
            dlg = self._settings_dialog
            if (dlg is not None and dlg.isVisible()) or QApplication.activeModalWidget() is not None:
                return
            if profile_load_blocked():
                return
            sched["seen"] = when
            oid = last[1]["overlay"]
            if oid != self.config.get("active_overlay"):
                self.switch_overlay(oid, by_alarm=True)
            else:
                self._save()
        except Exception:
            log_once("Programmation des overlays :\n" + traceback.format_exc())

    def _on_tray_activated(self, reason):
        # Double-clic sur l'icône : ouvre les réglages (et réaffiche l'overlay s'il était masqué)
        if reason == QSystemTrayIcon.DoubleClick:
            if not self.isVisible():
                self.show()
            self.open_settings()

    def _fill_overlay_menu(self, menu: QMenu, for_tray: bool = False):
        # Même menu pour le clic droit et pour l'icône : réglages et cadenas ; Défaire / Refaire ; profil, overlay et
        # écran USB ; ajuster et masquer ; quitter
        # clear() ne détruit pas les sous-menus : le menu de l'icône, gardé, en accumulerait à chaque ouverture
        for sub in menu.findChildren(QMenu, options=Qt.FindDirectChildrenOnly):
            sub.deleteLater()
        menu.clear()
        act = menu.addAction(tr("menu_settings"))
        act.triggered.connect(lambda: (self.show(), self.open_settings()))
        act = menu.addAction(tr("menu_lock"))
        act.setCheckable(True)
        act.setChecked(self._is_locked())
        act.triggered.connect(lambda on: self._set_locked(bool(on)))
        menu.addSeparator()
        self._add_undo_actions(menu)
        sub = menu.addMenu(tr("menu_profile_sub", name=self._active_profile_name()))
        sub.setStyleSheet(MENU_STYLE)
        dialog_open = self._settings_dialog is not None
        for fname, name, is_active in self.profile_menu_entries():
            pa = sub.addAction(name)
            pa.setCheckable(True)
            pa.setChecked(is_active)
            pa.triggered.connect(lambda _c=False, f=fname: self._switch_profile_from_menu(f))
        sub.setEnabled(not dialog_open and bool(sub.actions()))
        if dialog_open:
            # Infobulle sur la ligne grisée du menu : pourquoi on ne peut pas changer de profil
            menu.setToolTipsVisible(True)
            sub.menuAction().setToolTip(tr("tip_profile_disabled"))
        # Overlays du profil : en afficher un autre, ou l'overlay suivant (raccourci écrit à droite)
        entries = self.overlay_entries()
        osub = menu.addMenu(tr("menu_overlay_sub", name=self.active_overlay_name()))
        osub.setStyleSheet(MENU_STYLE)
        blocked = bool(profile_load_blocked())      # profil tenu au lancement : on ne change pas d'overlay
        osub.setToolTipsVisible(True)
        usb = usb_overlay_ids(self.config)
        for oid, name, is_active in entries:
            oa = osub.addAction(overlay_label(name, oid in usb))
            oa.setCheckable(True)
            oa.setChecked(is_active)
            oa.setEnabled(not blocked)
            if blocked:
                oa.setToolTip(tr("tip_overlay_blocked"))
            oa.triggered.connect(lambda _c=False, o=oid: self.choose_overlay(o))
        osub.addSeparator()
        keys = self.config["window"].get("next_hotkey", "")
        native = QKeySequence.fromString(keys, QKeySequence.PortableText).toString(QKeySequence.NativeText)
        nx = osub.addAction(tr("menu_next_overlay") + (f"\t{native}" if native else ""))
        nx.setEnabled(len(entries) > 1 and not profile_load_blocked())
        nx.triggered.connect(self.next_overlay)
        if usb_hooks is not None:
            usb_hooks.fill_menu(self, menu)        # sous-menu de l'écran USB
        menu.addSeparator()
        if not for_tray:
            act = menu.addAction(tr("menu_fit"))
            act.setEnabled(not self._is_locked() and not self._fixed_size())
            act.triggered.connect(self._fit_from_menu)
        if self.tray_available():
            # Masquer l'overlay : seulement s'il y a l'icône pour le réafficher
            act = menu.addAction(tr("menu_hide") if self.isVisible() else tr("menu_show"))
            act.triggered.connect(self._toggle_visible)
        if for_tray:
            act = menu.addAction(tr("menu_bring_back"))
            act.triggered.connect(self._bring_to_primary)
        menu.addSeparator()
        act = menu.addAction(tr("btn_quit"))
        act.triggered.connect(self._quit_application)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(MENU_STYLE)
        self._fill_overlay_menu(menu, False)
        try:
            menu.exec(event.globalPos())
        finally:
            menu.deleteLater()              # sinon chaque clic droit laisse un menu en mémoire

    def _switch_profile_from_menu(self, fname: str):
        if self._settings_dialog is not None:
            return
        try:
            self.switch_profile(fname)
        except Exception:
            log_once("Échec du changement de profil :\n" + traceback.format_exc())
        self._update_profile_button()

    def _fit_from_menu(self):
        # Réglages ouverts : leurs changements en attente partent d'abord, puis la nouvelle taille devient une étape de
        # l'historique
        dlg = self._settings_dialog
        if dlg is not None:
            dlg._flush_live()
        self.fit_to_content()                      # sans dessin intermédiaire (_no_paint)
        self._save_geometry()
        if dlg is not None:
            dlg._adopt_host_geometry()
            dlg._record_state()

    def _toggle_visible(self):
        self.setVisible(not self.isVisible())
        if self.isVisible():
            self.raise_()

    def _when_shown(self, fn):
        # Minuterie de l'affichage (horloge, jauges, clignotement) : rien à faire tant que l'overlay est masqué
        def tick():
            if self.isVisible():
                fn()
        return tick

    def showEvent(self, e):
        super().showEvent(e)
        if self._loaded_fit:
            QTimer.singleShot(0, self._fit_loaded_frame)
        if not e.spontaneous():
            # De retour à l'écran : l'heure et les jauges tout de suite, sans attendre leur minuterie
            QTimer.singleShot(0, self._catch_up_display)
        # Un bloc de texte attendait de s'allonger pendant que l'overlay était masqué : la demande
        # repart à chaque réaffichage, quel que soit le chemin (raccourci, icône, menu, plan, second lancement)
        if self._text_grow_pending and not self._text_grow_queued:
            self._text_grow_queued = True
            QTimer.singleShot(0, self._replay_text_grow)

    def _catch_up_display(self):
        try:
            self._render_content()
            self._update_clock()
            self._gauge_tick()
        except RuntimeError:
            pass                            # overlay détruit entre-temps

    def _replay_text_grow(self):
        # Contenu à reconstruire (profil changé pendant que l'overlay était masqué…) : la reconstruction relance
        # elle-même la demande une fois les blocs construits ; sinon, elle se fait tout de suite
        self._text_grow_queued = False
        if not self._text_grow_pending:
            return
        if self._structure_dirty or not self._built:
            self._render_content()
        else:
            self._grow_text_blocks_now()

    def _bring_to_primary(self):
        # Overlay perdu (écran éteint ou débranché) : on le ramène en haut à gauche de l'écran principal
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            return
        area = scr.availableGeometry()
        w_, h_ = min(self.width(), area.width()), min(self.height(), area.height())
        self._home_pos = None           # ramené à la main : c'est sa nouvelle place
        self.setGeometry(area.left() + 20, area.top() + 20, w_, h_)
        self.show()
        self.raise_()
        self._save_geometry()

    def show_profile_menu(self):
        if self._settings_dialog is not None:
            return
        entries = self.profile_menu_entries()
        if not entries:
            return
        menu = QMenu(self)
        menu.setStyleSheet(MENU_STYLE)
        chosen = {}
        for fname, name, is_active in entries:
            act = menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(is_active)
            chosen[act] = fname
        act = menu.exec(self.profile_btn.mapToGlobal(QPoint(0, self.profile_btn.height())))
        fname = chosen.get(act) if act is not None else None
        menu.deleteLater()                  # sinon chaque clic sur le bouton de profil laisse un menu en mémoire
        if fname is not None:
            try:
                self.switch_profile(fname)
            except Exception:
                log_once("Échec du changement de profil :\n" + traceback.format_exc())
        self._update_profile_button()

    def refresh_language(self):
        self._update_profile_button()
        self.alert_banner.retranslate()
        self.gear_btn.setToolTip(tr("tip_settings"))
        self.lock_btn.set_locked(self._is_locked())
        self._structure_dirty = True
        self._render_content()
        self.update()

    def _update_live_values(self):
        now = datetime.now()
        txt = format_overlay_date(now, self._dt("date")["show_weekday"], self.config.get("date_format", "dmy"))
        if self.date_label.text() != txt:
            self.date_label.setText(txt)
        self._update_clock(now)

        self._update_source_alert()

        off_sources = self._sources_off()
        for row in self._rows:
            item = row["item"]
            disp = row.get("disp")
            if disp is None:
                disp = row["disp"] = clean_display(item.get("_disp"))
            live = self.latest_sensors.get(row["key"])
            src_off = split_sensor_key(row["key"])[0] in off_sources
            if src_off:
                val_txt = tr("value_off")       # source décochée : « OFF » en rouge éteint, sans unité
            elif live is not None:
                val_txt = format_value(live["value"], disp.get("decimals"))
            else:
                val_txt = "—"
            # Unité de la source, traduite ; cachée dans ce bloc si demandé
            unit_txt = "" if src_off or not disp.get("show_unit", True) \
                else translate_unit(live["unit"] if live else "")

            if row["lbl_val"].text() != val_txt:
                row["lbl_val"].setText(val_txt)
            # « src_off » : source décochée ; « missing » : source muette, capteur disparu (« — » en gris)
            state = "src_off" if src_off else ("missing" if live is None else "live")
            row["off"] = state
            row["level"] = sensor_level(disp, live["value"]) if state == "live" else None
            self._paint_alert(row)
            if row["lbl_unit"].text() != unit_txt:
                row["lbl_unit"].setText(unit_txt)
        self._align_value_columns()
        self._update_gauge_values()

    def _blink_tick(self):
        self._blink_dark = not self._blink_dark
        for row in self._rows:
            if row.get("level") in ("warn", "crit"):
                self._paint_alert(row)

    def _paint_alert(self, row):
        # Couleur de la valeur (source décochée, capteur disparu) et alerte : au-delà de l'avertissement,
        # l'icône, le nom et la valeur clignotent dans leurs couleurs ; au-delà du critique, en rouge. Demi-seconde
        # éteinte : ils s'effacent (transparents), la ligne garde sa place
        state, level = row.get("off"), row.get("level")
        alerting = level in ("warn", "crit")
        dark = alerting and self._blink_dark
        red = THRESH_CRIT_COLOR if level == "crit" else None
        sig = (state, level if alerting else None, dark)
        if row.get("alert_sig") == sig:
            return
        row["alert_sig"] = sig
        color = {"src_off": SOURCE_OFF_COLOR, "missing": ALERT_VALUE_OFF_COLOR}.get(state) \
            or red or row.get("val_color", "#4EA8DE")
        row["lbl_val"].setStyleSheet(f"color: {'transparent' if dark else color}; background: transparent;")
        if not (alerting or row.get("alerted")):
            return          # sans alerte, le nom et l'unité gardent leur style
        row["alerted"] = alerting
        unit_c = row.get("unit_color", "#8D99AE")
        row["lbl_unit"].setStyleSheet(f"color: {'transparent' if dark else unit_c}; background: transparent;")
        name = row["lbl_name"]
        if isinstance(name, IconLabel):
            name.set_alert_color("#00000000" if dark else red)
        else:
            name_c = 'transparent' if dark else (red or row.get("name_color", "#FFFFFF"))
            name.setStyleSheet(f"color: {name_c}; background: transparent;")

    def _align_value_columns(self):
        # Dans chaque colonne : valeurs alignées à droite sur une largeur commune (la plus large affichée ; pour
        # mesurer le bloc, celle du plus grand nombre attendu), unités alignées à gauche sur une largeur commune
        groups: dict[int, list] = {}
        for row in self._rows:
            groups.setdefault(row.get("col", 0), []).append(row)
        for rows in groups.values():
            try:
                w_unit = max(int(r["lbl_unit"].fontMetrics().horizontalAdvance(r["lbl_unit"].text())) for r in rows)
                w_val = max(int(r["lbl_val"].fontMetrics().horizontalAdvance(r["lbl_val"].text())) for r in rows)
                if self._measuring:
                    w_val = max(w_val, max(int(r.get("val_ref", 0)) for r in rows))
            except RuntimeError:                # ligne déjà détruite (reconstruction en cours)
                for r in rows:
                    try:
                        r["lbl_unit"].setVisible(bool(r["lbl_unit"].text()))
                    except RuntimeError:
                        pass                    # celle-ci aussi : la reconstruction la remplace
                continue
            if not self._measuring and self._fit_rows(rows):
                w_unit = max(int(r["lbl_unit"].fontMetrics().horizontalAdvance(r["lbl_unit"].text())) for r in rows)
                w_val = max(int(r["lbl_val"].fontMetrics().horizontalAdvance(r["lbl_val"].text())) for r in rows)
            for r in rows:
                if r["lbl_val"].minimumWidth() != w_val:
                    r["lbl_val"].setMinimumWidth(w_val)
                if r["lbl_unit"].minimumWidth() != w_unit:
                    r["lbl_unit"].setMinimumWidth(w_unit)
                r["lbl_unit"].setVisible(w_unit > 0)

    @staticmethod
    def _fit_rows(rows: list) -> bool:
        # Lignes d'un bloc plus larges que lui (une valeur qui grandit) : nom, valeur et unité se réduisent ensemble,
        # juste assez pour tenir, puis reprennent leur taille quand la place revient. Vrai si les polices ont changé
        lay = rows[0].get("lay")
        if lay is None or "fonts" not in rows[0]:
            return False
        avail = lay.contentsRect().width()
        if avail <= 0:
            return False
        # Largeurs aux polices d'origine : noms (icône comprise), valeurs, unités ; les colonnes sont communes au
        # bloc, la ligne la plus large est donc faite des plus larges de chaque colonne
        w_n = w_v = w_u = 0
        stacked = False
        for r in rows:
            fn, fv, fu = r["fonts"]
            name = r["lbl_name"]
            if name.isVisibleTo(name.parentWidget()):
                fm = QFontMetrics(fn)
                tw = fm.horizontalAdvance(name.text()) if name.text() else 0
                if isinstance(name, IconLabel) and name._icon:
                    h = fm.height()
                    tw += int(round(h * 0.86)) + (int(round(h * 0.32)) if tw else 0)
                w_n = max(w_n, tw)
            w_v = max(w_v, QFontMetrics(fv).horizontalAdvance(r["lbl_val"].text()))
            w_u = max(w_u, QFontMetrics(fu).horizontalAdvance(r["lbl_unit"].text()))
            stacked = stacked or r.get("stacked", False)
        gaps = rows[0]["spacing_px"] * ((1 if w_n else 0) + (0 if stacked or not w_u else 1))
        need = w_n + (max(w_v, w_u) if stacked else w_v + w_u) + gaps + 2
        f = 1.0 if need <= avail else max(0.2, int(avail / need * 50) / 50.0)
        if all(abs(r["fit"] - f) < 1e-6 for r in rows):
            return False
        for r in rows:
            r["fit"] = f
            for lbl, font in zip((r["lbl_name"], r["lbl_val"], r["lbl_unit"]), r["fonts"]):
                ft = QFont(font)
                size = font.pointSizeF()
                # Jamais sous 7 pt (sauf un texte déjà plus petit) : en dessous, illisible ; le bloc déborde alors
                new = max(min(FIT_MIN_PT, size), size * f)
                ft.setPointSizeF(new)
                if font.letterSpacingType() == QFont.AbsoluteSpacing and font.letterSpacing():
                    ft.setLetterSpacing(QFont.AbsoluteSpacing, font.letterSpacing() * new / max(0.1, size))
                lbl.setFont(ft)
        named = [r for r in rows if r.get("name_col")]
        if named:
            w = max(int(r["lbl_name"].sizeHint().width()) for r in named)
            for r in named:
                r["lbl_name"].setMinimumWidth(w)
        return True

    def _position_settings_dialog_beside(self, dlg):
        screen = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        # Écran de l'overlay trop petit (écran USB...) : les réglages s'ouvrent sur le plus grand écran
        on_other_screen = False
        if avail.width() < SETTINGS_SMALL_SCREEN[0] or avail.height() < SETTINGS_SMALL_SCREEN[1]:
            try:
                candidates = list(QGuiApplication.screens())
                primary = QGuiApplication.primaryScreen()
                best = primary if (
                    primary is not None
                    and primary.availableGeometry().width() >= SETTINGS_SMALL_SCREEN[0]
                    and primary.availableGeometry().height() >= SETTINGS_SMALL_SCREEN[1]
                ) else max(
                    candidates,
                    key=lambda sc: sc.availableGeometry().width() * sc.availableGeometry().height(),
                    default=None,
                )
                if best is not None and best != screen:
                    screen = best
                    avail = best.availableGeometry()
                    on_other_screen = True
            except Exception as e:
                # Les réglages s'ouvrent alors sur l'écran de l'overlay, même petit
                log_once(f"Choix de l'écran des réglages : {type(e).__name__}: {e}")

        saved = _clean_settings_size(self.config.get("settings_size"))
        if saved:
            dw, dh = saved
        else:
            dlg.adjustSize()
            dw = max(dlg.width(), SETTINGS_DEFAULT_SIZE[0])
            dh = max(dlg.height(), SETTINGS_DEFAULT_SIZE[1])
        dw = min(dw, avail.width())
        dh = min(dh, avail.height())
        dlg.resize(dw, dh)

        # Rouverte là où on l'a laissée (place gardée en mémoire jusqu'au redémarrage de l'appli),
        # si cette place est encore sur un écran ; sinon à côté de l'overlay
        last = self._settings_last_pos
        if last is not None and settings_pos_on_screen(last, dlg.width(), dlg.height()):
            dlg.move(last)
            return

        if on_other_screen:
            dlg.move(avail.x() + max(0, (avail.width() - dw) // 2),
                     avail.y() + max(0, (avail.height() - dh) // 2))
            return

        gap = 12
        overlay_rect = self.geometry()

        x_right = overlay_rect.right() + gap
        if x_right + dw <= avail.right():
            target_x = x_right
        else:
            x_left = overlay_rect.left() - gap - dw
            if x_left >= avail.left():
                target_x = x_left
            else:
                target_x = max(avail.left(), min(overlay_rect.x(), avail.right() - dw))

        target_y = max(avail.top(), min(overlay_rect.y(), avail.bottom() - dh))
        dlg.move(target_x, target_y)

    def open_settings(self, start_tab: int | None = None):
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            if start_tab is not None:
                self._settings_dialog.tabs.setCurrentIndex(start_tab)
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return

        old = self._settings_dialog
        if old is not None:
            # Une fenêtre des réglages connue mais cachée : débranchée et détruite avant d'en ouvrir une
            # autre (sinon elle reste branchée sur config_changed, inconnue de l'overlay)
            self._settings_dialog = None
            self._drop_settings_dialog(old)
        dlg = None
        try:
            from cekoverlay.ui.settings.dialog import SettingsDialog
            with tips_paused():
                dlg = SettingsDialog(self.config, self.latest_sensors, self)
                self._settings_dialog = dlg
                dlg.config_changed.connect(self._on_config_updated)
                dlg.quit_requested.connect(self._quit_application)
                dlg.finished.connect(self._on_settings_finished)
                self._update_profile_button()
                self._position_settings_dialog_beside(dlg)
                # Fenêtre normale : elle s'ouvre devant (show, raise_, activateWindow et
                # force_window_visible plus bas, même si l'appli a été lancée en arrière-plan au démarrage), mais
                # une autre fenêtre peut passer devant ; seul l'overlay peut rester toujours au-dessus
                if start_tab is None:
                    # Les réglages se rouvrent sur le dernier onglet
                    last = (self.config.get("ui_state") or {}).get("tab")
                    if type(last) is int and 0 <= last < dlg.tabs.count():
                        start_tab = last
                if start_tab is not None:
                    dlg.tabs.setCurrentIndex(start_tab)
                dlg.show()
                dlg.raise_()
                dlg.activateWindow()
                force_window_visible(dlg)
                dlg.update()
        except Exception:
            self._settings_dialog = None
            if dlg is not None:
                self._drop_settings_dialog(dlg)     # à moitié construite : détruite
            self._update_profile_button()
            log_once("Échec d'ouverture des réglages :\n" + traceback.format_exc())

    def _remember_settings_size(self):
        dlg = self._settings_dialog
        if dlg is None:
            return
        size = _clean_settings_size([dlg.width(), dlg.height()])
        # Filtres de l'onglet Capteurs (colonne Favori, sources cachées) : gardés pour la prochaine ouverture
        saved_flt = clean_sensors_filter(self.config.get("sensors_filter"))
        flt = clean_sensors_filter((saved_flt if dlg._sensor_filter is None else dlg._sensor_filter))
        changed = flt != saved_flt
        if size and size != self.config.get("settings_size"):
            self.config["settings_size"] = size
            changed = True
        # Dernier onglet, dernier bloc, séparateurs, fenêtre des blocs
        ui = _clean_ui_state(self.config.get("ui_state"))
        if ui != self._ui_saved:
            self._ui_saved = _deep_copy(ui)
            changed = True
        if changed:
            self.config["sensors_filter"] = flt
            self._sync_geometry_to_config()
            self._save()

    def _drop_settings_dialog(self, dlg):
        # Débranche et détruit une fenêtre des réglages qui n'est plus celle de l'overlay
        for sig, slot in ((dlg.config_changed, self._on_config_updated), (dlg.quit_requested, self._quit_application),
                          (dlg.finished, self._on_settings_finished)):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        from cekoverlay.ui.models_window import close_models_windows
        close_models_windows()              # « Choisir un modèle » appartient aux réglages qui partent
        try:
            dlg.hide()
            dlg.deleteLater()
        except RuntimeError:
            pass                            # déjà détruite

    def _on_settings_finished(self, _code=0):
        # C'est la fenêtre qui se ferme (celle qui envoie le signal) qui est détruite ; si ce n'est pas
        # celle que l'overlay connaît, l'autre reste ouverte et connue
        sender = self.sender()
        from cekoverlay.ui.settings.dialog import SettingsDialog
        if isinstance(sender, SettingsDialog) and sender is not self._settings_dialog:
            self._drop_settings_dialog(sender)
            return
        dlg = self._settings_dialog
        if dlg is not None and not dlg.isMaximized() and not dlg.isMinimized():
            self._settings_last_pos = QPoint(dlg.pos())       # pour la prochaine ouverture
        try:
            self._remember_settings_size()
        except Exception:
            log_once("Taille des réglages non enregistrée :\n" + traceback.format_exc())
        self._settings_dialog = None
        self._update_profile_button()
        QTimer.singleShot(0, self._schedule_tick)       # une alarme arrivée réglages ouverts joue à leur fermeture
        if dlg is not None:
            # La fenêtre fermée est détruite : sinon chaque ouverture en garderait une de plus en mémoire, avec sa
            # minuterie, jusqu'à l'arrêt de l'appli (0,01 s pour ≈ 1050 éléments)
            dlg.deleteLater()

    def _sync_geometry_to_config(self):
        win = self.config["window"]
        # Overlay ramené ailleurs par un écran absent : sa place choisie reste celle enregistrée
        win["x"], win["y"] = self._home_pos if self._home_pos is not None else (self.x(), self.y())
        win["width"] = self.width()
        win["height"] = self.height()

    def _save_geometry(self):
        self._sync_geometry_to_config()
        self._save()

    def _quit_application(self):
        # Plus personne n'est accueilli : un lancement fait pendant l'arrêt démarre son propre overlay au lieu de
        # montrer celui qui s'en va
        server = getattr(self, "_instance_server", None)
        if server is not None:
            server.close()
        try:
            self._remember_settings_size()
        except Exception as e:
            # On quitte quand même : seule la taille des réglages n'est pas retenue
            log_once(f"Taille des réglages non retenue en quittant : {type(e).__name__}: {e}")
        self._save_geometry()
        self.timer.stop()
        for t in (self.gauge_timer, self.clock_timer):
            if t is not None:
                t.stop()                    # sinon un dernier passage pourrait rouvrir les sources pendant l'arrêt
        for hk in (self.hotkey, self.next_hotkey):
            if hk is not None:
                hk.unregister()
        self.reader.close()
        if self.tray is not None:
            self.tray.hide()        # sinon l'icône reste affichée jusqu'au passage de la souris
        QApplication.quit()

    def _on_config_updated(self, new_cfg: dict):
        self._desk_undo.clear()
        self._desk_redo.clear()
        if new_cfg.get("active_overlay", "") != self.config.get("active_overlay", ""):
            # Réglages envoyés pour un autre overlay que celui affiché : jamais écrits sur celui-ci ; les réglages
            # reprennent l'overlay affiché (pas pendant une question à l'écran)
            log_once("Réglages d'un autre overlay ignorés")
            dlg = self._settings_dialog
            if dlg is not None and QApplication.activeModalWidget() is None:
                QTimer.singleShot(0, dlg, dlg._reload_overlay_from_host)
            return
        old_topmost = self.config["window"].get("topmost", True)
        old_layout = self._layout_signature()
        old_font = [self.config.get("sensors_style", {}).get(k) for k in SENSOR_FONT_KEYS]
        # Le profil actif est géré par la fenêtre principale, pas par la copie du dialogue
        new_cfg["active_profile"] = self.config.get("active_profile", "")
        new_cfg["settings_size"] = self.config.get("settings_size")
        new_cfg["ui_state"] = self.config.get("ui_state") if isinstance(self.config.get("ui_state"), dict) else {}
        self.config = new_cfg
        set_language(self.config.get("language", "en"))
        set_number_format(self.config.get("number_format"))
        self.gear_btn.setToolTip(tr("tip_settings"))
        self._apply_lock_state()
        # La config du dialogue contient la position/taille d'il y a quelques minutes :
        # on remet les valeurs réelles de la fenêtre avant de sauvegarder.
        self._sync_geometry_to_config()
        self._save()

        anim_clock().set_enabled(self.config["window"].get("animations", True))
        new_topmost = self.config["window"].get("topmost", True)
        if old_topmost != new_topmost:
            self._apply_topmost_flag(new_topmost)
        hk = self.config["window"].get("hotkey", "")
        if hk != self.hotkey.text:
            self.hotkey.register(hk)
        hk = self.config["window"].get("next_hotkey", "")
        if hk != self.next_hotkey.text:
            self.next_hotkey.register(hk)
        if self._sync_sources():
            # Source cochée ou décochée : lue tout de suite (l'onglet Capteurs suit sans attendre la seconde suivante)
            try:
                self.hw_connected, self.latest_sensors = self.reader.read_sensors()
            except Exception:
                log_once("Lecture après un changement de sources :\n" + traceback.format_exc())

        # Plan changé (place d'un bloc, bloc affiché ou masqué, police des capteurs) : la fenêtre s'ajuste au
        # plan ; un changement de style ou de contenu garde la taille de la fenêtre.
        # Sans dessin intermédiaire, et sans d'abord tout recalculer à l'ancienne taille de la fenêtre
        with self._no_paint():
            self._structure_dirty = True
            self._place_new_blocks()
            dlg = self._settings_dialog
            restoring = bool(dlg is not None and dlg._restoring)
            if self._layout_signature() != old_layout:
                self.fit_to_content()
            elif (restoring or not self.isVisible() or self._measuring or self._zoom_fitting
                  or self._zoom_fit_signature() == self._zoom_fit_sig):
                self._render_content()
            # sinon fit_zoom_blocks, plus bas, mesure les blocs à zoom puis reconstruit : une reconstruction de moins
            if (not restoring
                    and old_font != [self.config.get("sensors_style", {}).get(k) for k in SENSOR_FONT_KEYS]):
                # Police des capteurs changée : un bloc de texte qui l'utilise peut ne plus tenir ; même un
                # bloc rapetissé exprès s'allonge alors s'il ne tient plus (comme quand on modifie son texte), et
                # le dialogue oublie aussi la marque (sinon il la renverrait).
                # Jamais pendant Défaire / Refaire / Tout défaire (l'état rétabli est déjà cohérent :
                # un bloc rapetissé exprès retrouve sa petite hauteur) ; la marque oubliée est enregistrée aussitôt
                if forget_user_heights(self.config.get("blocks")):
                    self._save()
                    if dlg is not None:
                        try:
                            dlg._forget_text_user_heights()
                        except RuntimeError:
                            pass
                self._grow_text_blocks_now()
            if not restoring:
                self.fit_zoom_blocks()
        self.update()

    def _layout_signature(self) -> str:
        # Ce qui change la taille du plan : la place des blocs affichés, et la taille d'une case (police)
        cfg = self.config
        st = cfg.get("sensors_style", {})
        placed = [(b.get("id"), b.get("type"), b.get("enabled", True), b.get("pos"),
                   bool((b.get("gauge") or {}).get("key")) if b.get("type") == "gauge" else None,
                   bool((b.get("graph") or {}).get("key")) if b.get("type") == "graph" else None,
                   bool((b.get("linear") or {}).get("key")) if b.get("type") == "linear" else None,
                   bool(b.get("items")) if b.get("type") == "sensors" else None,
                   bool(b.get("vertical")))         # boutons empilés
                  for b in cfg.get("blocks") or []]
        return json.dumps([placed, st.get("font_family"), st.get("font_size"), self._fixed_size()], default=str)

    def switch_profile(self, fname: str) -> bool:
        # Enregistre le profil actuel, puis charge le profil demandé (capteurs, taille, position...)
        blocked_before = profile_load_blocked()
        if fname == self.config.get("active_profile") and fname != blocked_before:
            return True                 # (profil illisible au lancement : le réactiver le relit)
        self._sync_geometry_to_config()
        self._save()
        previous = _deep_copy(self.config)
        target = _deep_copy(self.config)
        target["active_profile"] = fname
        write_global_config(target)
        new_cfg = load_config()
        if new_cfg.get("active_profile") != fname or profile_load_blocked():
            log_once(f"Changement de profil impossible : {fname}")
            set_profile_load_blocked(blocked_before)
            write_global_config(previous)
            return False
        self.config = new_cfg
        self._show_loaded_config()
        self._schedule_tick()           # une alarme passée du nouveau profil joue tout de suite
        return True

    def show_usb_config(self, cfg: dict):
        # Overlay de l'écran USB : une autre config (changée dans les réglages, autre overlay) prend sa place
        self.config = cfg
        self._show_loaded_config()

    def _settle_origin(self):
        # Le cadre suit ses blocs (target None) : son coin est l'origine du plan ; des blocs posés plus loin (profil
        # où le coin des blocs n'est pas à l'origine) y sont ramenés ensemble, masqués compris (ils gardent leur place)
        if self._usb or clean_plan(self.config.get("plan"))["target"] is not None:
            return
        shift = settle_blocks_origin(self.config.get("blocks") or [])
        if shift is None:
            return
        # Image de fond et fenêtre décalées d'autant : à l'écran, rien ne bouge, seule la marge vide est retirée
        u = self._unit_px()
        sx, sy = round(shift[0] * u), round(shift[1] * u)
        win = self.config["window"]
        _z, ix, iy = bg_framing(win)
        win["bg_image_x"] = max(BG_LAYER_POS_RANGE[0], min(BG_LAYER_POS_RANGE[1], ix - sx))
        win["bg_image_y"] = max(BG_LAYER_POS_RANGE[0], min(BG_LAYER_POS_RANGE[1], iy - sy))
        try:
            win["x"], win["y"] = int(win.get("x", 0)) + sx, int(win.get("y", 0)) + sy
        except (TypeError, ValueError, OverflowError):
            pass

    def _show_loaded_config(self):
        # Autre profil ou autre overlay chargé dans self.config : la fenêtre prend sa place, sa taille et son contenu
        self._desk_undo.clear()
        self._desk_redo.clear()
        self._home_pos = None           # l'overlay chargé a sa propre place
        win = self.config["window"]
        self._settle_origin()
        self.setGeometry(win["x"], win["y"], *self._saved_size())
        self._structure_dirty = True
        self._built = False
        self._grow_text_blocks_soon()
        self._apply_lock_state()
        self._ensure_on_screen()
        self._render_content()
        self.update()
        self._update_profile_button()
        self._loaded_fit = True
        if self.isVisible():
            QTimer.singleShot(0, self._fit_loaded_frame)

    def _fit_loaded_frame(self):
        # Overlay chargé dont le cadre suit ses blocs : la taille enregistrée peut dater d'une autre mise en page
        # (blocs coupés ou trop d'espace) ; la fenêtre reprend la taille de son contenu, seulement si elle diffère
        if not self._loaded_fit:
            return
        if self._ensuring_plan:
            QTimer.singleShot(PLAN_RETRY_MS, self._fit_loaded_frame)    # mesure en cours : voir _ensure_plan_later
            return
        self._loaded_fit = False
        try:
            if self._usb or self._fixed_size() or not self.isVisible():
                return
            size = self._fresh_natural_size()
            if size != (self.width(), self.height()):
                self.fit_to_content(size)
        except RuntimeError:
            pass                            # overlay détruit entre-temps

    # -- overlays du profil : un seul affiché à la fois ----------------------------------------------
    def overlay_entries(self) -> list[tuple[str, str, bool]]:
        # (identifiant, nom, affiché) pour chaque overlay du profil, dans l'ordre
        active = self.config.get("active_overlay", "")
        return [(oid, name, oid == active) for oid, name in profile_overlays(self.config)]

    def active_overlay_name(self) -> str:
        return next((name for _oid, name, on in self.overlay_entries() if on), "")

    def switch_overlay(self, oid: str, by_alarm: bool = False) -> bool:
        # Enregistre l'overlay affiché, puis affiche l'overlay demandé du même profil (blocs, fond, place, taille)
        if oid == self.config.get("active_overlay"):
            return True
        if profile_load_blocked():
            return False                # profil tenu au lancement : rien n'est écrit, on n'en change pas
        sched = self.config.get("schedule")
        if not by_alarm and isinstance(sched, dict) and sched.get("alarms"):
            # Choix à la main : une alarme qui attendait est tenue pour faite ; il tient jusqu'à l'alarme suivante
            sched["seen"] = datetime.now().isoformat(timespec="minutes")
        self._sync_geometry_to_config()
        self._save()
        new_cfg = config_with_overlay(self.config, oid)
        if new_cfg is None:
            log_once(f"Overlay introuvable : {oid}")
            return False
        # Le bloc retenu par les réglages appartient à l'overlay qu'on quitte (mêmes identifiants b1, b2… ailleurs)
        if isinstance(new_cfg.get("ui_state"), dict):
            new_cfg["ui_state"].pop("block", None)
        self.config = new_cfg
        self._save()        # le profil retient l'overlay affiché
        self._show_loaded_config()
        return True

    def next_overlay(self):
        # « Overlay suivant » (raccourci, menus) : l'overlay après celui qui est affiché, dans l'ordre de la liste ;
        # ceux de l'écran USB sont passés (sauf celui qu'on affiche pour le modifier)
        usb = usb_overlay_ids(self.config)
        entries = [e for e in self.overlay_entries() if e[2] or e[0] not in usb]
        if len(entries) < 2:
            return
        idx = next((i for i, e in enumerate(entries) if e[2]), -1)
        self.choose_overlay(entries[(idx + 1) % len(entries)][0])

    def choose_overlay(self, oid: str):
        # Depuis l'overlay (menu, raccourci) : réglages ouverts, ce sont eux qui changent d'overlay (leur contenu suit)
        dlg = self._settings_dialog
        modal = QApplication.activeModalWidget()
        if modal is not None and modal is not dlg:
            return                      # une question est à l'écran : elle attend sa réponse sur cet overlay
        try:
            if dlg is not None:
                dlg.switch_overlay_from_host(oid)
            else:
                self.switch_overlay(oid)
        except Exception:
            log_once("Échec du changement d'overlay :\n" + traceback.format_exc())

    def restore_geometry(self, width: int, height: int, pos=None):
        # Taille (et place) rétablies par Défaire, Tout défaire ou l'annulation des réglages
        win = self.config["window"]
        win["width"] = width
        win["height"] = height
        if pos is not None:
            win["x"], win["y"] = int(pos[0]), int(pos[1])
            self._resize_and_rebuild(lambda: self.setGeometry(int(pos[0]), int(pos[1]), width, height))
        else:
            self._resize_and_rebuild(lambda: self.resize(width, height))
        self._sync_geometry_to_config()         # la taille vraiment prise (bornes de l'écran, taille minimale)
        self._save()

    def _ensure_on_screen(self):
        # Fenêtre hors de tous les écrans (moniteur débranché…) ou en grande partie dehors (profil venu
        # d'un PC aux écrans plus grands, overlay plus grand que l'écran) : ramenée dans l'écran qui en montre le
        # plus, sans changer sa taille (la ligne rouge de « Fenêtre et fond » dit qu'il dépasse). Un overlay à
        # cheval sur deux écrans voisins reste où il est (il est vu en entier)
        screens = QGuiApplication.screens()
        if not screens:
            return
        g = self.frameGeometry()
        seen, best, best_area = 0, None, 0
        for s in screens:
            inter = s.availableGeometry().intersected(g)
            a = max(0, inter.width()) * max(0, inter.height())
            seen += a
            if a > best_area:
                best, best_area = s, a
        if seen >= ON_SCREEN_MIN_SHARE * max(1, g.width() * g.height()):
            return
        area = (best or QGuiApplication.primaryScreen() or screens[0]).availableGeometry()
        w, h = self.width(), self.height()      # sa taille est celle choisie : il est seulement ramené
        if best is None:
            x, y = area.left() + 20, area.top() + 20          # vue nulle part : coin de l'écran principal
        else:
            x, y = self.x(), self.y()
        x = max(area.left(), min(x, area.left() + area.width() - w))
        y = max(area.top(), min(y, area.top() + area.height() - h))
        # La place choisie est gardée (enregistrée telle quelle) : l'overlay y revient quand l'écran revient
        if self._home_pos is None:
            self._home_pos = (self.x(), self.y())
        self.move(x, y)
        self._save_geometry()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self._paint_background(painter)
        if self._grip_shown:
            # Repère du coin (zoom de tout l'overlay), seulement au survol : trois traits
            painter.setPen(QPen(QColor(220, 228, 240, 170), 1.4))
            r = self.rect()
            for k in (5, 9, 13):
                painter.drawLine(QPointF(r.right() - k, r.bottom() - 3), QPointF(r.right() - 3, r.bottom() - k))

    def background_snapshot(self):
        # Le fond de l'overlay (couleur, opacité, image) sans les blocs, et sa place sur le plan des réglages
        # (en cases, depuis le coin des blocs) : {"pix", "rect"} ; None si la fenêtre n'est pas encore posée
        ux, uy = self._cell_xy or (0.0, 0.0)
        if ux <= 0 or uy <= 0 or self.width() < 4 or self.height() < 4:
            return None
        pix = QPixmap(self.size())
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        self._paint_background(painter)
        painter.end()
        tl = self.blocks_container.mapTo(self, QPoint(0, 0))
        out = {"pix": pix, "rect": [-tl.x() / ux, -tl.y() / uy, self.width() / ux, self.height() / uy]}
        layer = self._bg_layer()
        if layer:
            # L'image de fond sur le plan, en cases depuis le coin de l'overlay : pour la glisser et la zoomer
            out["img"] = [layer[0] / ux, layer[1] / uy, layer[2] / ux, layer[3] / uy]
        return out

    def _bg_layer(self):
        # Image de fond posée comme une couche, en pixels depuis le coin de l'overlay : (x, y, l, h) ; None sans image
        win = self.config["window"]
        size = image_pixel_size(win.get("bg_image", "")) if win.get("bg_image") else None
        if not size:
            return None
        zoom, px, py = bg_framing(win)
        return bg_layer_rect(int(size[0]), int(size[1]), zoom, px, py, 1.0)

    def anim_update(self):
        # Coup de la minuterie des animations (fond animé) : l'image suivante du GIF au prochain dessin ; seule la
        # place de l'image est redessinée (les blocs posés ailleurs ne sont pas repeints à chaque image du GIF)
        self._bg_advance = True
        src = self._bg_src
        if src is None:
            self.update()
            return
        dx, dy, dw, dh = bg_layer_rect(src.width(), src.height(), *bg_framing(self.config["window"]), 1.0)
        area = QRect(int(dx) - 1, int(dy) - 1, int(dw) + 3, int(dh) + 3).intersected(self.rect())
        if area.isEmpty():
            self._bg_advance = False        # image hors de la fenêtre : rien à montrer
            return
        self.update(area)

    def _paint_background(self, painter):
        # Couleur de fond (avec son opacité), bordure, puis l'image de fond
        win = self.config["window"]
        try:
            alpha = max(0, min(255, int(win.get("bg_alpha", 195))))
        except (TypeError, ValueError, OverflowError):
            alpha = 195
        bg = QColor(win.get("bg_color", "#12151C"))
        if not bg.isValid():
            bg = QColor("#12151C")
        # Opacité 0 : fond invisible, mais on garde 1/255 (imperceptible) : Windows laisse passer
        # les clics à travers les pixels totalement transparents, on ne pourrait plus déplacer
        # l'overlay ni cliquer dans le vide.
        bg.setAlpha(max(1, alpha))

        rect = frame_shape(self.width(), self.height())
        painter.setBrush(bg)
        border = self.frame_pen()
        painter.setPen(border if border is not None else Qt.NoPen)   # fond invisible : plus de bordure
        painter.drawRoundedRect(rect, FRAME_RADIUS, FRAME_RADIUS)

        # Image de fond : au-dessus de la couleur de fond, sous les capteurs ; posée depuis le coin de la
        # fenêtre (0, 0), comme sur le plan, et coupée au bord arrondi
        pm = self._background_pixmap(self.width(), self.height())
        if pm is not None:
            try:
                img_opacity = max(0, min(100, int(win.get("bg_image_opacity", 100)))) / 100.0
            except (TypeError, ValueError, OverflowError):
                img_opacity = 1.0
            if img_opacity > 0:
                painter.save()
                clip = QPainterPath()
                clip.addRoundedRect(rect, FRAME_RADIUS, FRAME_RADIUS)
                painter.setClipPath(clip)
                painter.setOpacity(img_opacity)
                painter.drawPixmap(0, 0, pm)
                painter.restore()
                if border is not None:           # la bordure reste visible par-dessus l'image
                    painter.setBrush(Qt.NoBrush)
                    painter.setPen(border)
                    painter.drawRoundedRect(rect, FRAME_RADIUS, FRAME_RADIUS)

    def frame_pen(self):
        # Trait du bord de l'overlay (couleur du bord, un peu plus opaque que le fond) ; None quand le fond est
        # invisible (opacité 0)
        win = self.config["window"]
        try:
            alpha = max(0, min(255, int(win.get("bg_alpha", 195))))
        except (TypeError, ValueError, OverflowError):
            alpha = 195
        if alpha == 0:
            return None
        border = QColor(win.get("border_color", "#2A3142"))
        if not border.isValid():
            border = QColor("#2A3142")
        border.setAlpha(min(255, alpha + 30))
        return QPen(border, 1.2)

    def _background_pixmap(self, w: int, h: int):
        # Image déjà ajustée (mode), assombrie, à la taille exacte de la fenêtre ; mise en cache
        win = self.config["window"]
        name = win.get("bg_image", "")
        if not name and self._bg_clip is not None:
            self._bg_clip, self._bg_src_name = None, None
            anim_clock().unregister(self)
        if not name and self._bg_src is not None:
            # Image retirée : sa source et ses copies mises à l'échelle ne gardent plus de mémoire
            self._bg_src = self._bg_cache = self._bg_canvas = self._bg_cache_key = self._bg_src_name = None
        if not name or w < 4 or h < 4:
            return None
        if name != self._bg_src_name:
            self._bg_src_name = name
            self._bg_src = None
            self._bg_clip = None
            self._bg_cache_key = None
            path = bg_image_path(name)
            if path is None:
                log_once(f"Image de fond introuvable : {name}")
            else:
                img = QImage(str(path))
                if img.isNull():
                    log_once(f"Image de fond illisible : {name}")
                else:
                    self._bg_src = img.convertToFormat(QImage.Format_ARGB32_Premultiplied)
                    if is_animated_name(name):
                        self._bg_clip = GifClip(path)
            if self._bg_clip is not None:
                anim_clock().register(self, min(ANIM_BASE_FPS, self._bg_clip.fps))
            else:
                anim_clock().unregister(self)
        if self._bg_src is None:
            return None
        frame = 0
        if self._bg_clip is not None:
            # Le GIF n'avance qu'au rythme de la minuterie des animations (ou à chaque image de l'écran USB) : un
            # dessin demandé par un bloc, une valeur, une jauge animée, ne décode pas une image de plus
            frame, img = self._bg_clip.frame_at(anim_time(), self._bg_advance or self._usb)
            self._bg_advance = False
            if img is not None:
                self._bg_src = img
        fit = "center"          # l'image garde sa propre taille (× son zoom) : jamais réduite à la fenêtre
        try:
            dim = max(0, min(100, int(win.get("bg_image_dim", 0))))
        except (TypeError, ValueError, OverflowError):
            dim = 0
        try:
            dpr = float(self.devicePixelRatioF())
        except Exception:
            dpr = 1.0
        framing = bg_framing(win)
        key = (name, fit, dim, w, h, round(dpr, 3), framing, frame)
        if key != self._bg_cache_key:
            tw, th = max(1, round(w * dpr)), max(1, round(h * dpr))
            sw, sh = self._bg_src.width(), self._bg_src.height()
            dx, dy, dw, dh = bg_layer_rect(sw, sh, *framing, dpr)
            scaled = self._bg_src if (dw, dh) == (sw, sh) else self._bg_src.scaled(
                dw, dh, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            # Toile gardée d'une image du GIF à l'autre (même taille) : pas une allocation de la taille de la
            # fenêtre à chaque image
            canvas = self._bg_canvas
            if canvas is None or canvas.size() != QSize(tw, th):
                canvas = QImage(tw, th, QImage.Format_ARGB32_Premultiplied)
            # Gardée seulement pour un GIF : une image fixe ne se redessine qu'à un changement
            self._bg_canvas = canvas if self._bg_clip is not None else None
            canvas.fill(Qt.transparent)
            p = QPainter(canvas)
            p.drawImage(dx, dy, scaled)
            if dim > 0:      # n'assombrit que les pixels de l'image (les zones transparentes restent telles quelles)
                p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
                p.fillRect(canvas.rect(), QColor(0, 0, 0, round(dim * 255 / 100)))
            p.end()
            pm = QPixmap.fromImage(canvas)
            pm.setDevicePixelRatio(dpr)
            self._bg_cache = pm
            self._bg_cache_key = key
        return self._bg_cache

    def _resize_mode(self) -> bool:
        # Poignées du cadre de l'overlay du bureau (les mêmes que sur le plan) ; pas pour l'écran USB ni le cadenas
        return not (self._usb or self._is_locked() or clean_plan(self.config.get("plan"))["usb"])

    def _detect_resize_edge(self, pos: QPoint) -> str:
        # Le coin en bas à droite zoome tout, les bords droit et bas donnent de la place (comme sur le plan)
        if not self._resize_mode():
            return ""
        m = self.RESIZE_MARGIN
        right, bottom = pos.x() >= self.width() - m, pos.y() >= self.height() - m
        if pos.x() >= self.width() - m - 6 and pos.y() >= self.height() - m - 6:
            return "br"
        return "r" if right else ("b" if bottom else "")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._is_locked():
            self._desk_before = self._desk_state()
            edge = self._detect_resize_edge(event.position().toPoint())
            if edge:
                self._resizing = True
                self._resize_dir = edge
                self._start_geom = self.geometry()
                self._start_mouse = event.globalPosition().toPoint()
                win = self.config["window"]
                plan0 = clean_plan(self.config.get("plan"))
                self._gesture = {"edge": edge, "out": None, "done": None,
                                 "blocks": json.loads(json.dumps(self.config.get("blocks") or [])),
                                 "plan": json.loads(json.dumps(plan0)),
                                 "bg": {k: win[k] for k in ("bg_image_zoom", "bg_image_x", "bg_image_y") if k in win},
                                 # zoom permis : au-delà, la souris qui bouge encore ne refait rien
                                 "range": zoom_bounds(self.config.get("blocks") or [], win, plan0)}
            else:
                self._drag_pos = (
                    event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                )
                self._press_pos = self.pos()        # un simple clic, sans déplacement, n'enregistre rien
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._is_locked():
            self.setCursor(Qt.ArrowCursor)
            super().mouseMoveEvent(event)
            return
        pos = event.position().toPoint()
        if self._resizing and self._start_geom and self._start_mouse:
            delta = event.globalPosition().toPoint() - self._start_mouse
            sw, sh = self._start_geom.width(), self._start_geom.height()
            g = self._gesture
            if g is not None:
                if self._resize_dir == "br":
                    fx, fy = (sw + delta.x()) / max(1, sw), (sh + delta.y()) / max(1, sh)
                    lo, hi = g["range"]
                    g["out"] = round(max(lo, min(hi, fx if abs(fx - 1) >= abs(fy - 1) else fy)), 3)
                else:
                    w = sw + delta.x() if self._resize_dir == "r" else sw
                    h = sh + delta.y() if self._resize_dir == "b" else sh
                    g["out"] = [max(PLAN_TARGET_MIN, min(PLAN_TARGET_MAX, w)),
                                max(PLAN_TARGET_MIN, min(PLAN_TARGET_MAX, h))]
                if not self._gesture_queued:
                    self._gesture_queued = True
                    QTimer.singleShot(16, self._apply_gesture)
        elif self._drag_pos is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        else:
            edge = self._detect_resize_edge(pos)
            # Seuls le coin en bas à droite et les bords droit et bas se tirent (_detect_resize_edge)
            cursor_map = {"r": Qt.SizeHorCursor, "b": Qt.SizeVerCursor, "br": Qt.SizeFDiagCursor}
            self.setCursor(cursor_map.get(edge, Qt.ArrowCursor))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        moved = self._drag_pos is not None and self.pos() != self._press_pos
        if self._resizing:
            try:
                self._apply_gesture()
                self._end_gesture()
            except Exception:
                log_once("Poignée de l'overlay :\n" + traceback.format_exc())
            self._gesture = None
            if not self.geometry().contains(QCursor.pos()):
                self._set_grip_shown(False)
        elif moved:
            self._home_pos = None       # glissé à la main : c'est sa nouvelle place
            self.config["window"]["x"] = self.x()
            self.config["window"]["y"] = self.y()
            self._save()
        self._resizing = False
        self._resize_dir = ""
        self._start_geom = None
        self._start_mouse = None
        self._drag_pos = None
        self._desk_record()
        super().mouseReleaseEvent(event)

    # -- Défaire / Refaire des gestes sur l'overlay du bureau (réglages fermés)
    def _desk_state(self) -> dict:
        win = self.config["window"]
        return json.loads(json.dumps({
            "blocks": self.config.get("blocks") or [], "plan": clean_plan(self.config.get("plan")),
            "bg": {k: win[k] for k in ("bg_image_zoom", "bg_image_x", "bg_image_y") if k in win},
            "pos": [self.x(), self.y()]}))

    def _desk_record(self):
        # Fin d'un geste : l'état d'avant devient une étape (réglages ouverts : c'est leur historique qui compte)
        before, self._desk_before = self._desk_before, None
        if before is None or self._settings_dialog is not None or before == self._desk_state():
            return
        self._desk_undo.append(before)
        del self._desk_undo[:-DESK_HISTORY_MAX]
        self._desk_redo.clear()

    def _desk_step(self, step: int):
        src, dst = (self._desk_undo, self._desk_redo) if step < 0 else (self._desk_redo, self._desk_undo)
        if not src or self._settings_dialog is not None:
            return
        dst.append(self._desk_state())
        st = src.pop()
        win = self.config["window"]
        self.config["blocks"] = st["blocks"]
        self.config["plan"] = clean_plan(st["plan"])
        win.update(st["bg"])
        self.move(*st["pos"])
        with self._no_paint():
            self._structure_dirty = True
            self.fit_to_content()
        self._sync_geometry_to_config()
        self._save()

    def _add_undo_actions(self, menu: QMenu):
        # Défaire / Refaire du menu : ceux des réglages quand ils sont ouverts, sinon ceux des gestes faits
        # sur l'overlay ; lancés après la fermeture du menu (Défaire peut refaire la fenêtre des réglages)
        dlg = self._settings_dialog
        try:
            can = (dlg.btn_undo.isEnabled(), dlg.btn_redo.isEnabled()) if dlg is not None else None
        except RuntimeError:
            dlg, can = None, None
        if dlg is not None:
            todo = (dlg._undo_click, dlg._redo_click)
        else:
            can = (bool(self._desk_undo), bool(self._desk_redo))
            todo = (lambda: self._desk_step(-1), lambda: self._desk_step(1))
        for key, on, f in (("btn_undo", can[0], todo[0]), ("btn_redo", can[1], todo[1])):
            act = menu.addAction(tr(key))
            act.setEnabled(on)
            act.triggered.connect(lambda _c=False, f=f: QTimer.singleShot(0, f))
        menu.addSeparator()

    def _apply_gesture(self):
        # Geste sur le cadre de l'overlay du bureau (au plus une fois par image affichée) : coin = tout zoomer
        # (zoom_layout, la même fonction que sur le plan), bord = la taille de l'overlay ; toujours depuis l'état
        # du début du geste
        self._gesture_queued = False
        g = self._gesture
        if g is None or g.get("out") is None or g.get("done") == g["out"]:
            return
        g["done"] = g["out"]
        if g["edge"] == "br":
            self.config["blocks"] = json.loads(json.dumps(g["blocks"]))
            plan = json.loads(json.dumps(g["plan"]))
            win = self.config["window"]
            win.update(json.loads(json.dumps(g["bg"])))
            zoom_layout(self.config["blocks"], plan, win, g["out"], self._unit_px())
            self.config["plan"] = clean_plan(plan)
        else:
            plan = clean_plan(self.config.get("plan"))
            plan.update(target=list(g["out"]))
            self.config["plan"] = clean_plan(plan)
        with self._no_paint():
            self._structure_dirty = True
            self.fit_to_content()

    def _end_gesture(self):
        # Geste fini : enregistré ; les réglages ouverts le reprennent, en une étape d'historique. Blocs qui suivent
        # leur contenu remesurés après un zoom (comme sur le plan). Un clic sans mouvement ne change rien
        g = self._gesture or {}
        if g.get("done") is None:
            return
        if g.get("edge") == "br":
            self.fit_zoom_blocks()
        self._sync_geometry_to_config()
        self._save()
        dlg = self._settings_dialog
        if dlg is None:
            return
        try:
            dlg.config["plan"] = json.loads(json.dumps(self.config["plan"]))
            for k in ("bg_image_zoom", "bg_image_x", "bg_image_y"):
                if k in self.config["window"]:
                    dlg.config["window"][k] = self.config["window"][k]
            dlg._adopt_host_geometry()
            dlg._adopt_host_positions()
            ws = getattr(dlg, "blocks_ws", None)
            if ws is not None:
                ws._sync_image_sliders(dlg.config["window"])
                ws.refresh()
            dlg._live_sig = dlg._cfg_sig(dlg.config)
            dlg._update_fixed_warn()
            dlg._record_state()
        except RuntimeError:
            pass

    def resizeEvent(self, event):
        self._render_content()
        super().resizeEvent(event)
        edge = getattr(self, "frame_edge", None)
        if edge is not None:
            edge.setGeometry(self.rect())
            edge.raise_()
        if self.hover_bar is not None and self.hover_bar.isVisible():
            self._show_hover_bar(True)      # la barre du survol reste dans son coin
        # La fenêtre des réglages affiche la taille conseillée pour l'image : on la tient à jour
        dlg = self._settings_dialog
        if dlg is not None:
            try:
                if dlg.isVisible():
                    dlg.refresh_image_info()
            except RuntimeError:
                pass   # fenêtre des réglages déjà détruite
