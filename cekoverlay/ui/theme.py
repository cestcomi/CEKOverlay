# Thème sombre, couleurs et feuilles de style communes

import base64
import ctypes
import textwrap
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QLibraryInfo, QObject, QPointF, Qt, QTranslator
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QMenu,
    QProxyStyle,
    QStyle,
    QStyleFactory,
    QTabBar,
    QToolTip,
    QWidget,
)

from cekoverlay.assets import TRAY_ICON_PNG_BASE64
from cekoverlay.paths import log_once
from cekoverlay.texts import on_language_change

# Menus de l'overlay (clic droit, icône de la zone de notification, profils)
MENU_STYLE = (
    "QMenu{background:#1B202C;color:#E6EDF7;border:1px solid #2A3142;padding:4px;}"
    "QMenu::item{padding:5px 18px;}"
    "QMenu::item:selected{background:#263B5E;}"
    "QMenu::item:disabled{color:#5E6A80;}"
    "QMenu::separator{height:1px;background:#2A3142;margin:4px 8px;}"
)


def app_tray_icon() -> QIcon:
    # Icône de l'appli (zone de notification) : l'image de TRAY_ICON_PNG_BASE64, sinon un « C » rouge dessiné
    pix = QPixmap()
    try:
        if TRAY_ICON_PNG_BASE64:
            pix.loadFromData(base64.b64decode(TRAY_ICON_PNG_BASE64), "PNG")
    except Exception:
        pix = QPixmap()
    if pix.isNull():
        pix = QPixmap(64, 64)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FF0000"))
        p.drawRect(0, 0, 16, 64)
        p.drawRect(19, 0, 45, 16)
        p.drawRect(16, 46, 48, 18)
        p.end()
    return QIcon(pix)


# Texte de l'onglet et du bloc actifs dans les réglages (jaune pâle : on voit où l'on est)
ACTIVE_TEXT_COLOR = "#FDE68A"
# Pastille « Profil actif » au centre du bandeau des réglages
PROFILE_PILL_BG = "#1E2433"
PROFILE_PILL_BORDER = "#2F3B52"
# État du raccourci masquer / afficher (onglet Système)
HOTKEY_OK_COLOR = "#22C55E"
HOTKEY_BAD_COLOR = "#F87171"
HOTKEY_TEXT_MAX_W = 560         # largeur maximale de la phrase sous le champ du raccourci
# Colonne « Placé » de l'onglet Capteurs : le bleu de l'appli (choix de l'utilisateur)
PLACED_TEXT_COLOR = "#7CC4FA"
# Textes d'information des réglages (aides, explications) : assez clairs pour être
# lisibles, mais d'une autre couleur que le blanc des réglages eux-mêmes (cases, listes...)
INFO_TEXT_COLOR = "#5FCFB8"            # sarcelle (choix de l'utilisateur)
INFO_TEXT_PT = 10                      # un peu plus grands que le texte des réglages (9 pt)
INFO_TEXT_STYLE = f"color: {INFO_TEXT_COLOR}; font-size: {INFO_TEXT_PT}pt; background: transparent;"
# Avertissements (orange) : « Ajuster » quand le contenu d'un bloc dépasse, notes de l'onglet Système
FIT_OVER_COLOR = "#F59E0B"
# Zone de l'overlay sur le plan : fond un peu plus clair que le plan, trait fin gris-bleu
OVERLAY_ZONE_FILL = "#462D4670"          # #AARRGGBB : voile translucide, la grille reste visible
OVERLAY_ZONE_BORDER = "#6B7A99"


# ---------------------------------------------------------------------------
# Thème de l'appli : toujours sombre, quel que soit le thème de Windows. Sans cela, Windows 10 en thème
# clair (ou Windows 11 en clair) donne du texte noir à tout ce que les feuilles de style ne colorent pas.
# ---------------------------------------------------------------------------
APP_STYLE = "Fusion"
DARK_PALETTE = {
    "Window": "#161A23", "WindowText": "#E6EDF7", "Base": "#12151C", "AlternateBase": "#171B24",
    "Text": "#E6EDF7", "Button": "#252C3D", "ButtonText": "#E6EDF7", "BrightText": "#FFFFFF",
    "Highlight": "#2563EB", "HighlightedText": "#FFFFFF", "ToolTipBase": "#1E2433", "ToolTipText": "#E6EDF7",
    "PlaceholderText": "#8A94A6", "Link": "#4EA8DE", "LinkVisited": "#A78BFA",
    "Light": "#384259", "Midlight": "#2F384D", "Mid": "#232A38", "Dark": "#10131A", "Shadow": "#07090D",
}
DARK_DISABLED_TEXT = "#555F73"
TEXT_COLOR = "#E6EDF7"                 # texte clair des listes et des réglages
MUTED_TEXT_COLOR = "#7D8AA3"           # texte en retrait : source éteinte ou en attente, filtre inactif
DWMWA_USE_IMMERSIVE_DARK_MODE = 20        # barre de titre sombre (Windows 10 20H1 et plus, Windows 11)


def dark_palette() -> QPalette:
    pal = QPalette()
    for role, color in DARK_PALETTE.items():
        pal.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    for role in ("WindowText", "Text", "ButtonText"):
        pal.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor(DARK_DISABLED_TEXT))
    return pal


def set_dark_title_bar(widget) -> bool:
    # Barre de titre Windows en sombre pour une fenêtre (sans effet sur les versions qui ne le gèrent pas)
    try:
        hwnd = int(widget.winId())
        on = ctypes.c_int(1)
        return ctypes.windll.dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(on), ctypes.sizeof(on)) == 0
    except Exception:
        return False


DARK_TITLE_PROP = "cekDarkTitle"          # marque posée sur une fenêtre qui a déjà sa barre de titre sombre


def dark_title_for_window(window):
    # Fenêtre qui devient active (réglages, blocs, messages, choix de couleur...) : barre de titre sombre,
    # une seule fois par fenêtre. Un signal plutôt qu'un filtre d'événements de plus (le seul filtre sur toute
    # l'appli, TipWrapper, ne regarde que les infobulles et se met en pause pendant les gros calculs).
    # La marque est posée sur la fenêtre elle-même, pas dans un ensemble de numéros de fenêtres (winId) : Windows
    # les réutilise, une nouvelle fenêtre qui reprendrait le numéro d'une ancienne serait sautée
    if window is None:
        return
    try:
        if window.property(DARK_TITLE_PROP):
            return
        window.setProperty(DARK_TITLE_PROP, True)
    except RuntimeError:                    # fenêtre déjà détruite
        return
    set_dark_title_bar(window)


TIP_WRAP_CHARS = 64                     # une ligne d'infobulle : au plus ce nombre de caractères


def wrap_tip(text) -> str:
    # Infobulle coupée entre deux mots (jamais à un trait d'union) ; "" si elle tient sur une ligne ou si c'est du
    # texte riche (Qt le met en page lui-même)
    if not isinstance(text, str) or len(text) <= TIP_WRAP_CHARS or text.lstrip().startswith("<"):
        return ""
    wrapped = "\n".join(textwrap.fill(line, TIP_WRAP_CHARS, break_on_hyphens=False) for line in text.split("\n"))
    return wrapped if wrapped != text else ""


class TipWrapper(QObject):
    # Qt ne coupe jamais une infobulle en texte simple : un filtre pour toute l'appli la renvoie à la ligne
    # (boutons, lignes des listes et des tableaux, onglets, menus)
    def eventFilter(self, obj, e):
        if e.type() == QEvent.ToolTip and isinstance(obj, QWidget):
            wrapped = wrap_tip(self._tip(obj, e.pos()))
            if wrapped:
                QToolTip.showText(e.globalPos(), wrapped, obj)
                return True
        return False

    @staticmethod
    def _tip(w: QWidget, pos) -> str:
        # L'infobulle que Qt montrerait à cet endroit du widget
        if isinstance(w, QMenu):
            a = w.actionAt(pos)
            return a.toolTip() if a is not None and w.toolTipsVisible() and a.toolTip() != a.text() else ""
        if isinstance(w, QTabBar):
            return w.tabToolTip(w.tabAt(pos))
        view = w.parent()
        if isinstance(view, QAbstractItemView) and w is view.viewport():
            idx = view.indexAt(pos)
            return idx.data(Qt.ToolTipRole) if idx.isValid() else ""
        return w.toolTip()


@contextmanager
def tips_paused():
    # Pendant une construction (réglages, overlay), aucune infobulle ne peut paraître : le filtre des infobulles, qui
    # voit passer en Python chaque événement de l'appli (≈ 54 000 à l'ouverture des réglages, ≈ 0,25 s), est retiré
    # le temps de la construction. Les constructions imbriquées ne le remettent qu'à la fin de la plus extérieure
    app = QApplication.instance()
    tip = getattr(app, "_cek_tip_wrapper", None) if app is not None else None
    if tip is None:
        yield
        return
    depth = getattr(app, "_cek_tips_paused", 0)
    app._cek_tips_paused = depth + 1
    if depth == 0:
        app.removeEventFilter(tip)
    try:
        yield
    finally:
        app._cek_tips_paused = depth
        if depth == 0:
            app.installEventFilter(tip)


SPIN_ARROW_COLOR = "#B8C2D4"
SPIN_ARROW_OFF_COLOR = "#3A4356"
SPIN_ARROW_HALF = 3.5           # demi-largeur des flèches des champs numériques (px)


class SpinArrowStyle(QProxyStyle):
    # Fusion, avec des flèches claires sur les boutons des champs numériques : la feuille de style des réglages
    # habille ces champs, et Fusion n'y dessine plus de flèches visibles
    def drawPrimitive(self, pe, opt, p, w=None):
        if pe in (QStyle.PE_IndicatorSpinUp, QStyle.PE_IndicatorSpinDown):
            r = opt.rect
            c = QColor(SPIN_ARROW_COLOR if opt.state & QStyle.State_Enabled else SPIN_ARROW_OFF_COLOR)
            s = SPIN_ARROW_HALF
            cx, cy = r.center().x() + 0.5, r.center().y() + 0.5
            k = 1 if pe == QStyle.PE_IndicatorSpinUp else -1
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawPolygon(QPolygonF([QPointF(cx - s, cy + k * s / 2), QPointF(cx + s, cy + k * s / 2),
                                     QPointF(cx, cy - k * s / 2)]))
            p.restore()
            return
        super().drawPrimitive(pe, opt, p, w)


def apply_app_theme(app: QApplication):
    # Style Fusion (le seul qui respecte entièrement la palette) + palette sombre + barres de titre sombres ;
    # infobulles longues renvoyées à la ligne
    if not isinstance(app.style(), SpinArrowStyle):
        app._cek_style = SpinArrowStyle(QStyleFactory.create(APP_STYLE))     # gardé : Qt ne le garde pas seul
        app.setStyle(app._cek_style)
    app.setPalette(dark_palette())
    if not getattr(app, "_cek_title_hooked", False):
        app._cek_title_hooked = True
        app.focusWindowChanged.connect(dark_title_for_window)
        app._cek_tip_wrapper = TipWrapper(app)
        app.installEventFilter(app._cek_tip_wrapper)


# Bouton qui ouvre une fenêtre de choix (« Capteurs du bloc », « Image de fond », « Voir les modèles… ») :
# orange à texte sombre
ITEMS_WINDOW_BTN_STYLE = (
    "QPushButton { font-weight: bold; padding: 7px 12px; color: #1A1005; background-color: #F97316;"
    " border: 1px solid #F97316; border-radius: 4px; }"
    " QPushButton:hover { background-color: #FB8A3C; border-color: #FB8A3C; }"
    " QPushButton:disabled { color: #6B4A2E; background-color: #4A3420; border-color: #4A3420; }"
)


# Fenêtres et textes que Qt écrit lui-même (choix d'une couleur, menu du clic droit des champs, noms des touches) :
# en français avec sa traduction jointe à l'exe (qtbase_fr.qm), en anglais sinon
_QT_TRANSLATION = {"lang": "en", "translator": None}


def qt_translation_dirs() -> list[str]:
    import PySide6
    return [QLibraryInfo.path(QLibraryInfo.TranslationsPath),
            str(Path(PySide6.__file__).resolve().parent / "translations")]


def install_qt_translation(lang: str) -> bool:
    app = QCoreApplication.instance()
    if app is None or lang == _QT_TRANSLATION["lang"]:
        return _QT_TRANSLATION["translator"] is not None
    _QT_TRANSLATION["lang"] = lang
    old = _QT_TRANSLATION["translator"]
    if old is not None:
        app.removeTranslator(old)
        _QT_TRANSLATION["translator"] = None
    if lang != "fr":
        return False
    tr_qt = QTranslator(app)
    for folder in qt_translation_dirs():
        if tr_qt.load("qtbase_fr", folder):
            app.installTranslator(tr_qt)
            _QT_TRANSLATION["translator"] = tr_qt
            return True
    log_once("Traduction de Qt (qtbase_fr.qm) introuvable : les fenêtres de Qt restent en anglais")
    return False


on_language_change(install_qt_translation)
