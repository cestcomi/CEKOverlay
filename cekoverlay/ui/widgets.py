# Petits éléments d'interface : boutons, étiquettes, tableau des capteurs, boîtes de dialogue

import math

from PySide6.QtCore import QEvent, QMimeData, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDrag,
    QFont,
    QFontDatabase,
    QIcon,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QKeySequenceEdit,
    QLabel,
    QLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStyle,
    QStyleOptionButton,
    QStylePainter,
    QTabBar,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.blocks import LETTER_SPACING_RANGE
from cekoverlay.config import PROFILE_NAME_MAX, PROFILE_NOTE_MAX, validate_profile_name
from cekoverlay.fonts import embedded_families, is_embedded_alias
from cekoverlay.texts import VALUE_DECIMALS_MAX, get_language, tr
from cekoverlay.ui.theme import ITEMS_WINDOW_BTN_STYLE, MUTED_TEXT_COLOR


class WrapLabel(QLabel):
    # Texte à la ligne dans un formulaire : Qt garde parfois la hauteur calculée pour une autre largeur (en
    # élargissant la fenêtre, le texte passe de 3 à 2 lignes et la 2e serait coupée). À chaque redimensionnement,
    # la hauteur nécessaire pour la largeur réelle devient la hauteur minimale.
    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setWordWrap(True)

    def _fit_height(self):
        # La hauteur calculée par Qt ne descend jamais sous la hauteur minimale : elle est mesurée sans elle, sinon
        # la hauteur prise à une largeur étroite (au premier affichage) resterait pour toujours
        if self.width() <= 0:
            return
        old = self.minimumHeight()
        if old:
            self.setMinimumHeight(0)
        h = self.heightForWidth(self.width())
        self.setMinimumHeight(h if h > 0 else old)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_height()

    def setText(self, text: str):
        super().setText(text)
        self._fit_height()


class ElideLabel(QLabel):
    # Texte sur une ligne qui ne pousse jamais la mise en page : trop long, il finit par « … » et le texte entier
    # passe dans l'infobulle (noms choisis par l'utilisateur : blocs, images, overlays)
    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def full_text(self) -> str:
        return self._full

    def setText(self, text: str):
        self._full = text or ""
        self._elide()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self):
        shown = self.fontMetrics().elidedText(self._full, Qt.ElideRight, max(0, self.width()))
        if super().text() != shown:
            super().setText(shown)
        self.setToolTip(self._full if shown != self._full else "")


class NumberSpin(QDoubleSpinBox):
    # Champ de nombre à virgule : le point et la virgule sont acceptés tous les deux, quel que soit le
    # séparateur choisi dans l'onglet Système (sinon, en format point, « 70,5 » tapé dans un seuil deviendrait 705) ;
    # aucun séparateur des milliers n'est affiché dans ces champs, donc pas d'ambiguïté
    def _with_mark(self, text: str) -> str:
        mark = self.locale().decimalPoint()
        return text.replace("," if mark == "." else ".", mark)

    def validate(self, text, pos):
        return super().validate(self._with_mark(text), pos)

    def valueFromText(self, text):
        return super().valueFromText(self._with_mark(text))


def refresh_heights(root: QWidget) -> None:
    # Fait recalculer la hauteur pour la largeur (heightForWidth) de toutes les mises en page sous root :
    # Qt garde en cache la hauteur d'un champ pour une largeur ; une page cachée pendant un changement de largeur,
    # puis montrée, garde des hauteurs périmées et ses lignes passées à la ligne se chevauchent
    if root is None:
        return
    for wd in [root] + root.findChildren(QWidget):
        lay = wd.layout()
        if lay is not None:
            lay.invalidate()
        wd.updateGeometry()


class CurrentPageStack(QWidget):
    # Pages l'une à la place de l'autre, à la hauteur de la page affichée. QStackedWidget prend d'office
    # la hauteur de sa plus grande page (et sa hauteur pour une largeur donnée ignore toute règle de taille) : la
    # section Contenu d'un bloc image ou texte laisserait un grand vide en dessous. Ici, les autres pages sont
    # cachées, donc ne comptent ni en hauteur ni en largeur.
    currentChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        self._pages: list = []
        self._cur = -1

    def addWidget(self, page: QWidget) -> int:
        self._pages.append(page)
        self._lay.addWidget(page)
        idx = len(self._pages) - 1
        if self._cur < 0:
            self._cur = idx
        page.setVisible(idx == self._cur)
        return idx

    def count(self) -> int:
        return len(self._pages)

    def widget(self, i: int):
        return self._pages[i] if 0 <= i < len(self._pages) else None

    def currentIndex(self) -> int:
        return self._cur

    def currentWidget(self):
        return self.widget(self._cur)

    def setCurrentIndex(self, i: int):
        if i == self._cur or not 0 <= i < len(self._pages):
            return
        self._cur = i
        for k, page in enumerate(self._pages):
            page.setVisible(k == i)
        refresh_heights(self._pages[i])
        self.updateGeometry()
        self.currentChanged.emit(i)


def decimals_combo() -> QComboBox:
    # Décimales d'une valeur : Auto (None), puis 0 à 3
    cb = QComboBox()
    cb.addItem(tr("dec_auto"), None)
    for n in range(VALUE_DECIMALS_MAX + 1):
        cb.addItem(str(n), n)
    cb.setToolTip(tr("tip_display_decimals"))
    return cb


FONT_COMBO_CHARS = 16          # largeur d'une liste de polices, en caractères


def fit_font_combo(combo: QComboBox) -> None:
    # Largeur d'une liste de polices indépendante du plus long nom de police installé sur le PC (un nom de
    # 50 caractères élargirait tout le panneau du bloc) ; la liste qui s'ouvre montre les noms en entier
    combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(FONT_COMBO_CHARS)


FONT_GROUP_COLOR = "#8B97AB"           # titres « Polices de CEKOverlay » / « Polices de Windows » de la liste
FONT_LIST_ROWS = 22                     # lignes visibles d'une liste de polices ouverte
FONT_PREVIEW_PT = 11                    # taille des noms de polices écrits dans leur police
_windows_fonts: list | None = None


def _windows_font_entries() -> list:
    # Polices de Windows (une fois par lancement) : (famille, écrite dans sa police ?) ; une police de symboles
    # garde la police de l'interface, sinon son nom deviendrait illisible
    global _windows_fonts
    if _windows_fonts is None:
        _windows_fonts = [(fam, QFontDatabase.Latin in QFontDatabase.writingSystems(fam))
                          for fam in QFontDatabase.families()
                          if not fam.startswith("@") and not QFontDatabase.isPrivateFamily(fam)]
    return _windows_fonts


FONT_PREVIEW_ROLE = Qt.UserRole + 1     # ligne d'une police à écrire dans sa police quand la liste s'ouvre
MODEL_BTN_MARK = "▦  "                  # en tête du bouton d'un modèle : un clic ouvre une fenêtre
MODEL_BTN_PAD = 28                      # marges du texte dans le bouton orange


class ModelButton(QPushButton):
    # Bouton orange d'un modèle (jauge, graphique, jauge linéaire, horloge, cadre) : il montre le modèle choisi, un
    # clic ouvre la fenêtre des modèles en vignettes. La liste des modèles reste, cachée dans le bouton : la fenêtre
    # la règle et les réglages la lisent
    def __init__(self, combo: QComboBox, on_click, parent=None):
        super().__init__(parent)
        self.setStyleSheet(ITEMS_WINDOW_BTN_STYLE)
        self.combo = combo
        combo.setParent(self)
        combo.hide()
        combo.currentIndexChanged.connect(self._sync)
        self.clicked.connect(lambda _c=False: on_click())
        self._sync()

    def _sync(self, *_a):
        # Le bouton montre le nom sans « · 2 capteurs » (la partie CAPTEUR 2 le dit déjà) ; le nom entier est dans
        # l'infobulle ; un nom encore trop long finit par « … »
        name = self.combo.currentText()
        short = name.split(" · ")[0]
        self.setToolTip(tr("tip_model_btn") + (f"\n{name}" if short != name else ""))
        full = MODEL_BTN_MARK + short
        room = max(40, self.width() - MODEL_BTN_PAD)
        self.setText(self.fontMetrics().elidedText(full, Qt.ElideRight, room))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync()


class FontCombo(QComboBox):
    # Liste des polices : celles jointes à l'appli d'abord, puis celles de Windows, chacune écrite dans sa police.
    # Même usage qu'une QFontComboBox (currentFont, setCurrentFont, currentFontChanged). default_label : première
    # ligne « police par défaut » (family() vide). Une police absente du PC reste choisie, en tête de liste.
    currentFontChanged = Signal(QFont)

    def __init__(self, parent=None, default_label: str = ""):
        super().__init__(parent)
        self._previews_set = False
        self.setEditable(False)         # liste de choix (sinon chaque lettre tapée change la police)
        fit_font_combo(self)
        # Liste déroulante de FONT_LIST_ROWS lignes avec ascenseur : la liste de Windows prendrait toute la hauteur
        # de l'écran (plusieurs centaines de polices) et commencerait au-dessus du haut de l'écran
        self.setStyleSheet("QComboBox { combobox-popup: 0; }")
        self.setMaxVisibleItems(FONT_LIST_ROWS)
        if default_label:
            self.addItem(default_label, "")
        embedded = embedded_families()
        if embedded:
            self._add_group(tr("font_group_app"))
            for fam in embedded:
                self._add_family(fam, True)
            self._add_group(tr("font_group_windows"))
        for fam, preview in _windows_font_entries():
            if fam not in embedded and not is_embedded_alias(fam):
                self._add_family(fam, preview)
        self.currentIndexChanged.connect(lambda _i: self.currentFontChanged.emit(self.currentFont()))

    def _add_family(self, fam: str, preview: bool):
        self.addItem(fam, fam)
        if preview:
            self.setItemData(self.count() - 1, True, FONT_PREVIEW_ROLE)

    def showPopup(self):
        # Chaque police n'est écrite dans sa police qu'à la première ouverture de la liste : Qt mesure toutes les
        # lignes dès qu'elles ont leur propre police (≈ 1 s pour 400 polices), ce qui ralentirait chaque ouverture
        # des réglages, qui comptent plusieurs listes de polices
        if not self._previews_set:
            self._previews_set = True
            for i in range(self.count()):
                if self.itemData(i, FONT_PREVIEW_ROLE):
                    self.setItemData(i, QFont(self.itemData(i), FONT_PREVIEW_PT), Qt.FontRole)
        super().showPopup()

    def _add_group(self, text: str):
        self.addItem(text)
        i = self.count() - 1
        self.model().item(i).setFlags(Qt.NoItemFlags)     # titre : ni choisi ni survolé
        f = QFont(self.font())
        f.setBold(True)
        self.setItemData(i, f, Qt.FontRole)
        self.setItemData(i, QColor(FONT_GROUP_COLOR), Qt.ForegroundRole)

    def family(self) -> str:
        return self.currentData() or ""

    def currentFont(self) -> QFont:
        return QFont(self.family() or self.font().family())

    def set_family(self, family: str):
        family = (family or "").strip()
        i = self.findData(family)
        if i < 0:
            i = next((k for k in range(self.count())
                      if isinstance(self.itemData(k), str) and self.itemData(k).lower() == family.lower()), -1)
        if i < 0 and family:
            at = 1 if self.itemData(0) == "" else 0
            self.insertItem(at, family, family)
            self.setItemData(at, tr("tip_font_missing"), Qt.ToolTipRole)
            i = at
        self.setCurrentIndex(max(0, i))

    def setCurrentFont(self, font: QFont):
        self.set_family(font.family())


def spacing_spin() -> QSpinBox:
    # Espacement des lettres, en % de la taille du texte (il suit donc le zoom du bloc)
    s = QSpinBox()
    s.setRange(*LETTER_SPACING_RANGE)
    s.setSuffix(" %")
    s.setToolTip(tr("tip_letter_spacing"))
    return s


FLOW_STRETCH_PROP = "flowStretch"      # marque d'un groupe de FlowRow qui prend la place restante de sa ligne


# Bouton d'une couleur choisie : bouton gris comme les autres, la couleur montrée à gauche, son code en gris à droite
COLOR_BTN_STYLE = ("QPushButton { background-color: #1B2436; border: 1px solid #3B4A66; border-radius: 4px; "
                   "padding: 3px 8px; min-width: 0px; } QPushButton:hover { border-color: #4EA8DE; } "
                   "QPushButton:disabled { background-color: #161B26; border-color: #2A3142; }")
COLOR_BTN_FRAME_W = 18                  # marges intérieures (8 + 8) et bord (1 + 1) du style ci-dessus
COLOR_BTN_EDGE = "#55607A"              # contour de la pastille (une couleur proche du fond se voit quand même)
COLOR_BTN_CODE = "#9AA5B8"              # code de la couleur
COLOR_BTN_BACKDROP = "#12151C"          # fond de l'aperçu d'un texte quand on ne connaît pas celui du bloc
COLOR_BTN_DIM = 0.35                    # estompé : ce qu'il colore est éteint, ou bouton grisé
COLOR_SAMPLE_TEXT = "Abc"


class ColorButton(QPushButton):
    # Couleur d'une surface (cadre, fond, arc d'une jauge) : une pastille. Couleur d'un texte (titre, nom, valeur,
    # horloge…) : « Abc » écrit dans cette couleur sur le fond réel du bloc (set_backdrop), pour voir s'il se lira.
    # Le code est écrit à droite, hors de la couleur (text() le rend aussi). Estompé (set_dimmed) quand ce qu'il colore
    # est éteint : il reste cliquable pour préparer la couleur
    SWATCH_W, SAMPLE_W, BOX_H, PAD, GAP = 30, 42, 20, 6, 7

    def __init__(self, color: str = "#FFFFFF", kind: str = "surface", parent=None):
        super().__init__(parent)
        self._kind = "text" if kind == "text" else "surface"
        self._backdrop = COLOR_BTN_BACKDROP
        self._dimmed = False
        self._fit_min()
        self.setCursor(Qt.PointingHandCursor)
        self.set_color(color)

    def _fit_min(self):
        # Largeur minimale = celle qui laisse lire l'aperçu et le code entier : sans elle, le « min-width » d'une
        # feuille de style (qui l'emporte sur minimumSizeHint) laisserait une ligne serrée l'écraser
        inner = max(0, self.sizeHint().width() - COLOR_BTN_FRAME_W)
        self.setStyleSheet(COLOR_BTN_STYLE.replace("min-width: 0px;", f"min-width: {inner}px;"))

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.FontChange:
            self._fit_min()

    def kind(self) -> str:
        return self._kind

    def set_color(self, color: str):
        c = QColor(color)
        self.setText((c.name() if c.isValid() else str(color)).upper())
        self.updateGeometry()
        self.update()

    def set_backdrop(self, color: str):
        c = QColor(color or COLOR_BTN_BACKDROP)
        name = c.name() if c.isValid() else COLOR_BTN_BACKDROP
        if name != self._backdrop:
            self._backdrop = name
            self.update()

    def is_dimmed(self) -> bool:
        return self._dimmed

    def set_dimmed(self, on: bool):
        if bool(on) != self._dimmed:
            self._dimmed = bool(on)
            self.update()

    def _box_w(self) -> int:
        return self.SAMPLE_W if self._kind == "text" else self.SWATCH_W

    def sizeHint(self) -> QSize:
        w = self.PAD + self._box_w() + self.GAP + self.fontMetrics().horizontalAdvance("#DDDDDD") + self.PAD + 4
        return QSize(w, max(self.BOX_H + 8, super().sizeHint().height()))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, _e):
        p = QStylePainter(self)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        opt.text = ""
        p.drawControl(QStyle.CE_PushButton, opt)
        p.setRenderHint(QPainter.Antialiasing)
        if self._dimmed or not self.isEnabled():
            p.setOpacity(COLOR_BTN_DIM)
        bw, bh = self._box_w(), self.BOX_H
        box = QRectF(self.PAD + 0.5, (self.height() - bh) / 2 + 0.5, bw, bh)
        p.setPen(QPen(QColor(COLOR_BTN_EDGE), 1))
        p.setBrush(QColor(self._backdrop if self._kind == "text" else self.text()))
        p.drawRoundedRect(box, 3, 3)
        if self._kind == "text":
            f = QFont(self.font())
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(self.text()))
            p.drawText(box, Qt.AlignCenter, COLOR_SAMPLE_TEXT)
            p.setFont(self.font())
        p.setPen(QColor(COLOR_BTN_CODE))
        x = int(box.right()) + self.GAP
        p.drawText(QRect(x, 0, self.width() - x - self.PAD, self.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   self.text())


class FlowRow(QLayout):
    # Ligne de champs qui passe à la ligne quand la place manque : chaque groupe (un champ, ou un
    # libellé et son champ, ajoutés ensemble par add) reste d'un seul tenant ; alignée à gauche, chaque ligne
    # centrée en hauteur. Sa largeur minimale est celle de son groupe le plus large (pas la somme des groupes)
    def __init__(self, hspacing: int = 12, vspacing: int = 6):
        super().__init__()
        self._items = []
        self._hs, self._vs = hspacing, vspacing
        self.setContentsMargins(0, 0, 0, 0)

    def __del__(self):
        # Les éléments de mise en page sont rendus à Python un par un (sinon ils restent en mémoire)
        try:
            while self.takeAt(0) is not None:
                pass
        except RuntimeError:
            pass    # mise en page déjà détruite côté Qt

    def add(self, *widgets, stretch: bool = False) -> QWidget:
        # stretch : le groupe prend la place qui reste sur sa ligne (liste de polices du bloc de texte)
        if len(widgets) == 1:
            if stretch:
                widgets[0].setProperty(FLOW_STRETCH_PROP, True)
            self.addWidget(widgets[0])
            return widgets[0]
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        for wd in widgets:
            h.addWidget(wd)
        if stretch:
            box.setProperty(FLOW_STRETCH_PROP, True)
        self.addWidget(box)
        return box

    def addItem(self, item):
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._arrange(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, True)

    @staticmethod
    def _is_empty(it) -> bool:
        # Un groupe dont tous les champs sont cachés ne compte pas (sinon il garde sa place et un écart de plus)
        if it.isEmpty():
            return True
        box = it.widget()
        lay = box.layout() if box is not None else None
        if lay is None or lay.count() == 0:
            return False
        kids = [lay.itemAt(k).widget() for k in range(lay.count())]
        kids = [k for k in kids if k is not None]
        return bool(kids) and all(k.isHidden() for k in kids)

    def _shown(self):
        return [it for it in self._items if not self._is_empty(it)]

    def sizeHint(self) -> QSize:
        # Tout sur une ligne
        items = self._shown()
        m = self.contentsMargins()
        w = sum(it.sizeHint().width() for it in items) + self._hs * max(0, len(items) - 1)
        h = max((it.sizeHint().height() for it in items), default=0)
        return QSize(w + m.left() + m.right(), h + m.top() + m.bottom())

    def minimumSize(self) -> QSize:
        items = self._shown()
        m = self.contentsMargins()
        w = max((it.minimumSize().width() for it in items), default=0)
        h = max((it.minimumSize().height() for it in items), default=0)
        return QSize(w + m.left() + m.right(), h + m.top() + m.bottom())

    def _arrange(self, rect, apply: bool) -> int:
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        lines, line, x = [], [], 0
        for it in self._shown():
            sz = it.sizeHint()
            wd = max(it.minimumSize().width(), min(sz.width(), r.width()))
            if line and x + wd > r.width():
                lines.append(line)
                line, x = [], 0
            line.append((it, wd, sz.height()))
            x += wd + self._hs
        if line:
            lines.append(line)
        y = r.y()
        for ln in lines:
            lh = max(h for _it, _w, h in ln)
            if apply:
                ln = self._stretched(ln, r.width())
                x = r.x()
                for it, wd, h in ln:
                    it.setGeometry(QRect(QPoint(x, y + (lh - h) // 2), QSize(wd, h)))
                    x += wd + self._hs
            y += lh + self._vs
        if lines:
            y -= self._vs
        return y - rect.y() + m.bottom()

    def _stretched(self, ln, width: int):
        # Place qui reste sur la ligne, partagée entre ses groupes marqués « stretch » (jusqu'à leur largeur maximale)
        grow = [k for k, (it, _w, _h) in enumerate(ln) if it.widget() is not None
                and it.widget().property(FLOW_STRETCH_PROP)]
        spare = width - sum(w for _it, w, _h in ln) - self._hs * (len(ln) - 1)
        if not grow or spare <= 0:
            return ln
        ln = list(ln)
        for n, k in enumerate(grow):
            it, wd, h = ln[k]
            add = spare // (len(grow) - n)
            add = min(add, max(0, it.maximumSize().width() - wd))
            ln[k] = (it, wd + add, h)
            spare -= add
        return ln


INSPECTOR_TABS_STYLE = (
    "QTabBar#inspectorTabs::tab { background-color: #161A23; color: #9AA5B8; padding: 6px 12px; margin-right: 3px;"
    " border: 1px solid #2A3142; border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; }"
    "QTabBar#inspectorTabs::tab:selected { background-color: #1E2433; color: #FDE68A; font-weight: bold;"
    " border-top: 2px solid #FDE68A; }"
    "QTabBar#inspectorTabs::tab:disabled { color: #485166; }"
    "QTabBar#inspectorTabs::tab:!selected:!disabled:hover { color: #E6EDF7; }"
    "QFrame#inspectorTabPane { background-color: #1E2433; border: 1px solid #2A3142; border-radius: 0px;"
    " border-top-right-radius: 6px; border-bottom-left-radius: 6px; border-bottom-right-radius: 6px; }")


class InspectorTab(QObject):
    # Un onglet de l'inspecteur, vu de l'extérieur : l'ouvrir (set_open), savoir s'il est affiché (is_open), le
    # griser quand il n'a aucun réglage pour ce bloc (setVisible(False)) ; toggled : affiché ou non
    toggled = Signal(bool)

    def __init__(self, tabs, idx: int):
        super().__init__(tabs)
        self._tabs = tabs
        self._idx = idx

    def set_open(self, on: bool):
        if on:
            self._tabs.choose(self._idx)

    def is_open(self) -> bool:
        return self._tabs.current() == self._idx

    def setVisible(self, on: bool):
        # Grisé, pas caché : la barre des onglets ne saute pas d'un bloc à l'autre
        self._tabs.set_tab_enabled(self._idx, on)

    def isVisible(self) -> bool:
        return self._tabs.bar.isTabEnabled(self._idx)


class InspectorTabs(QWidget):
    # Onglets horizontaux de l'inspecteur (à la place des sections repliables) : panneau d'un bloc
    # (Contenu | Cadre et fond). L'onglet choisi est
    # retenu (_wanted) : s'il est grisé pour ce bloc, le premier est montré sans que le choix soit oublié
    chosen = Signal(str)

    def __init__(self, pages, wanted: str = "", parent=None):
        super().__init__(parent)
        self.setStyleSheet(INSPECTOR_TABS_STYLE)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.bar = QTabBar()
        self.bar.setObjectName("inspectorTabs")
        self.bar.setDrawBase(False)
        self.bar.setExpanding(False)
        self.bar.setUsesScrollButtons(False)
        self.bar.setElideMode(Qt.ElideRight)
        self.bar.setProperty("_cek_live", True)        # changer d'onglet ne change aucun réglage
        self.pane = QFrame()
        self.pane.setObjectName("inspectorTabPane")
        pl = QVBoxLayout(self.pane)
        pl.setContentsMargins(2, 8, 2, 6)   # étroit : le panneau doit tenir dans INSPECTOR_MIN_W
        self.stack = CurrentPageStack()                 # à la hauteur de l'onglet affiché
        pl.addWidget(self.stack)
        lay.addWidget(self.bar)
        lay.addWidget(self.pane)
        self.keys = []
        self.handles = {}
        for i, (key, title, body) in enumerate(pages):
            self.bar.addTab(title)
            self.stack.addWidget(body)
            self.keys.append(key)
            self.handles[key] = InspectorTab(self, i)
        self._wanted = self.keys.index(wanted) if wanted in self.keys else 0
        self._auto = False
        # Jamais plus haut que son contenu : la place en trop reste dessous
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.bar.currentChanged.connect(self._on_bar)
        self._apply()

    def current(self) -> int:
        return self.stack.currentIndex()

    def current_key(self) -> str:
        return self.keys[self.current()]

    def choose(self, idx: int):
        self._wanted = idx
        self._apply()
        self.chosen.emit(self.keys[idx])

    def set_tab_enabled(self, idx: int, on: bool):
        if self.bar.isTabEnabled(idx) != bool(on):
            # Griser l'onglet affiché fait passer Qt tout seul à l'onglet suivant : ce n'est pas un choix
            self._auto = True
            try:
                self.bar.setTabEnabled(idx, bool(on))
            finally:
                self._auto = False
            self._apply()

    def _apply(self):
        idx = self._wanted if self.bar.isTabEnabled(self._wanted) else 0
        old = self.stack.currentIndex()
        self._auto = True
        try:
            self.bar.setCurrentIndex(idx)
        finally:
            self._auto = False
        self.stack.setCurrentIndex(idx)
        self.updateGeometry()
        if old != idx:
            for i, k in enumerate(self.keys):
                if i in (old, idx):
                    self.handles[k].toggled.emit(i == idx)

    def _on_bar(self, idx: int):
        # Clic ou clavier sur la barre ; un onglet changé par _apply n'est pas un choix
        if self._auto or idx < 0:
            return
        self.choose(idx)

    def sizeHint(self):
        # Hauteur pour la largeur réelle : une ligne de champs qui passe à
        # la ligne (FlowRow), ou un libellé passé au-dessus de son champ, demande plus de hauteur
        sh = super().sizeHint()
        lay = self.layout()
        if lay is not None and lay.hasHeightForWidth() and self.width() > 0:
            sh.setHeight(max(sh.height(), lay.heightForWidth(self.width())))
        return sh

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.size().width() != e.oldSize().width():
            refresh_heights(self.stack.currentWidget())
            self.updateGeometry()


def draw_padlock(p: QPainter, r: QRectF, color: str):
    # Cadenas fermé dessiné dans le rectangle r (anse en haut, corps plein en bas)
    c = QColor(color)
    w, h = r.width(), r.height()
    body = QRectF(r.left() + w * 0.12, r.top() + h * 0.45, w * 0.76, h * 0.52)
    p.save()
    p.setPen(QPen(c, max(1.2, w * 0.13)))
    p.setBrush(Qt.NoBrush)
    shackle = QPainterPath()
    shackle.moveTo(r.left() + w * 0.28, body.top())
    shackle.lineTo(r.left() + w * 0.28, r.top() + h * 0.30)
    shackle.arcTo(QRectF(r.left() + w * 0.28, r.top() + h * 0.06, w * 0.44, h * 0.48), 180, -180)
    shackle.lineTo(r.left() + w * 0.72, body.top())
    p.drawPath(shackle)
    p.setPen(Qt.NoPen)
    p.setBrush(c)
    p.drawRoundedRect(body, w * 0.10, w * 0.10)
    p.restore()


def eye_icon(open_: bool, color: str, size: int = 16) -> QIcon:
    # Œil ouvert (bloc affiché) ou barré (masqué), dessiné (pas de fichier d'image)
    pm = QPixmap(size * 2, size * 2)          # dessiné en double, réduit à l'affichage : plus net
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    c = QColor(color)
    s = size * 2.0
    p.setPen(QPen(c, s * 0.09))
    p.setBrush(Qt.NoBrush)
    path = QPainterPath()
    path.moveTo(s * 0.08, s * 0.5)
    path.quadTo(s * 0.5, s * 0.08, s * 0.92, s * 0.5)
    path.quadTo(s * 0.5, s * 0.92, s * 0.08, s * 0.5)
    p.drawPath(path)
    p.setBrush(c)
    p.drawEllipse(QPointF(s * 0.5, s * 0.5), s * 0.13, s * 0.13)
    if not open_:
        p.setPen(QPen(c, s * 0.10, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(s * 0.15, s * 0.85), QPointF(s * 0.85, s * 0.15))
    p.end()
    return QIcon(pm)


# Interrupteur « Affiché » / « Masqué » des blocs choisis (colonne d'outils) : vert ou gris, avec un œil
# La forme des autres boutons des réglages ; seul l'état change la couleur (vert : affiché)
SHOWN_TOGGLE_STYLE = (
    "QPushButton#shownToggle { padding: 4px 8px; min-width: 0px; }"
    " QPushButton#shownToggle:checked { background-color: #1F6B3A; color: #DFF7E6; border: 1px solid #3FBF6A; }"
    " QPushButton#shownToggle:checked:hover { background-color: #26804A; }"
    " QPushButton#shownToggle:checked:disabled { background-color: #2A3B30; color: #9FB8A6;"
    " border: 1px solid #3D5A46; }"
)


class ShownToggle(QPushButton):
    # Bouton à bascule (setChecked / isChecked / toggled, comme une case) : vert « Affiché », gris « Masqué »
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("shownToggle")
        self.setCheckable(True)
        self.setChecked(True)
        self.setStyleSheet(SHOWN_TOGGLE_STYLE)
        self.setCursor(Qt.PointingHandCursor)
        self._icons = {True: eye_icon(True, "#DFF7E6"), False: eye_icon(False, "#C9CFDA")}
        self.toggled.connect(self._sync)
        self._sync(True)

    def _sync(self, on: bool):
        self.setText(tr("shown_on") if on else tr("shown_off"))
        self.setIcon(self._icons[bool(on)])


class HotkeyEdit(QKeySequenceEdit):
    # Champ du raccourci : Qt remet son texte anglais « Press shortcut » après chaque saisie ; on le remplace :
    # vide « Aucun raccourci. Cliquez ici… », et après le clic (champ actif) « Appuyez maintenant sur les touches… »
    def _fix_placeholder(self):
        inner = self.findChild(QLineEdit)
        # Champ actif = le champ qui a le focus dans sa fenêtre (même si la fenêtre n'est pas au premier plan)
        fw = self.window().focusWidget() if self.window() is not None else None
        want = tr("ph_hotkey_rec") if fw is not None and (fw is self or fw is inner) else tr("ph_hotkey")
        if inner is not None and inner.placeholderText() != want:
            inner.setPlaceholderText(want)

    def event(self, e):
        dying = e.type() == QEvent.DeferredDelete      # l'objet n'existe plus après cet événement
        res = super().event(e)
        if not dying:
            self._fix_placeholder()
        return res

    def keyPressEvent(self, e):
        # Qt efface la marque « pavé numérique » d'un chiffre ; Windows le distingue pourtant du chiffre de la rangée
        # du haut : la séquence est corrigée avant d'être annoncée (sinon c'est l'autre touche qui serait inscrite)
        if not (e.modifiers() & Qt.KeypadModifier and Qt.Key_0 <= e.key() <= Qt.Key_9):
            super().keyPressEvent(e)
            return
        before = self.keySequence()
        blocked = self.blockSignals(True)
        try:
            super().keyPressEvent(e)
            seq = self.keySequence()
            if seq.count() == 1 and seq[0].key() == e.key():
                self.setKeySequence(QKeySequence(seq[0].keyboardModifiers() | Qt.KeypadModifier | seq[0].key()))
        finally:
            self.blockSignals(blocked)
        if self.keySequence() != before:
            self.keySequenceChanged.emit(self.keySequence())
        self.editingFinished.emit()


# ---------------------------------------------------------------------------
# Icônes du bloc Boutons (profil, cadenas, roue crantée)
# ---------------------------------------------------------------------------

def set_icon_zoom(btn, f: float):
    # Icônes de l'overlay (profil, cadenas, roue crantée) : 28 px à 100 %, à f = zoom du bloc
    # Boutons ; 16 px au moins, pour rester cliquables
    f = max(16 / 28, float(f))
    if abs(getattr(btn, "_zoom", 1.0) - f) < 1e-6:
        return
    btn._zoom = f
    side = max(16, int(round(28 * f)))
    btn.setFixedSize(side, side)
    btn.update()


# ---------------------------------------------------------------------------
# Bouton Profils
# ---------------------------------------------------------------------------

class ProfileButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(28, 28)
        self.setCursor(Qt.PointingHandCursor)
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
        z = getattr(self, "_zoom", 1.0)
        painter.scale(z, z)             # dessinée sur 28 px, agrandie ou réduite par le zoom du bloc Boutons
        enabled = self.isEnabled()
        if self._hover and enabled:
            painter.setBrush(QColor(255, 255, 255, 28))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(0, 0, self.width() / z, self.height() / z), 6, 6)
        if not enabled:
            color = QColor("#4A5368")
        else:
            color = QColor("#FFFFFF") if self._hover else QColor("#8D99AE")
        cx, cy = self.width() / 2.0 / z, self.height() / 2.0 / z
        painter.setPen(QPen(color, 1.8))
        painter.setBrush(Qt.NoBrush)
        # Tête
        painter.drawEllipse(QPoint(int(cx), int(cy - 4)), 3, 3)
        # Épaules
        painter.drawArc(int(cx - 6), int(cy + 2), 12, 12, 0, 180 * 16)


# ---------------------------------------------------------------------------
# Bouton cadenas (verrouillage position / taille)
# ---------------------------------------------------------------------------

class LockButton(QPushButton):
    def __init__(self, locked: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedSize(28, 28)
        self.setCursor(Qt.PointingHandCursor)
        self._hover = False
        self._locked = False
        self.set_locked(locked)

    def set_locked(self, locked: bool):
        self._locked = bool(locked)
        self.setToolTip(tr("tip_unlock") if self._locked else tr("tip_lock"))
        self.update()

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
        z = getattr(self, "_zoom", 1.0)
        painter.scale(z, z)             # dessinée sur 28 px, agrandie ou réduite par le zoom du bloc Boutons

        if self._hover:
            painter.setBrush(QColor(255, 255, 255, 28))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(0, 0, self.width() / z, self.height() / z), 6, 6)

        if self._locked:
            color = QColor("#FFB020") if not self._hover else QColor("#FFC95C")
        else:
            color = QColor("#FFFFFF") if self._hover else QColor("#8D99AE")

        cx, cy = self.width() / 2.0 / z, self.height() / 2.0 / z
        body_top = cy - 1.0
        pen = QPen(color, 1.8)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)

        # Anse : fermée (deux côtés) ou ouverte (côté droit relevé)
        shackle = QPainterPath()
        shackle.moveTo(cx - 3.5, body_top)
        shackle.lineTo(cx - 3.5, body_top - 3.0)
        shackle.arcTo(cx - 3.5, body_top - 6.5, 7.0, 7.0, 180.0, -180.0)
        shackle.lineTo(cx + 3.5, body_top if self._locked else body_top - 3.0)
        painter.drawPath(shackle)

        # Corps
        painter.setBrush(color if self._locked else Qt.NoBrush)
        painter.drawRoundedRect(int(cx - 5.5), int(body_top), 11, 9, 2, 2)


# ---------------------------------------------------------------------------
# Bouton roue crantée moderne
# ---------------------------------------------------------------------------

class GearButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(28, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("tip_settings"))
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
        z = getattr(self, "_zoom", 1.0)
        painter.scale(z, z)             # dessinée sur 28 px, agrandie ou réduite par le zoom du bloc Boutons

        if self._hover:
            painter.setBrush(QColor(255, 255, 255, 28))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(0, 0, self.width() / z, self.height() / z), 6, 6)

        cx, cy = self.width() / 2.0 / z, self.height() / 2.0 / z
        color = QColor("#FFFFFF") if self._hover else QColor("#B8C2D6")
        painter.setPen(QPen(color, 1.8))
        painter.setBrush(Qt.NoBrush)

        r_inner = 4.2
        r_outer = 8.2
        painter.drawEllipse(QPoint(int(cx), int(cy)), int(r_inner), int(r_inner))
        for i in range(8):
            angle = i * (math.pi / 4.0)
            x1 = cx + math.cos(angle) * (r_inner + 1.2)
            y1 = cy + math.sin(angle) * (r_inner + 1.2)
            x2 = cx + math.cos(angle) * r_outer
            y2 = cy + math.sin(angle) * r_outer
            painter.drawLine(int(x1), int(y1), int(x2), int(y2))


# ---------------------------------------------------------------------------
# Poignée de glisser-déposer (3 barres horizontales ≡) et tableau réorganisable
# ---------------------------------------------------------------------------

class WidthGrip(QWidget):
    # Poignée verticale qu'on tire pour élargir ce qui est à sa gauche : « moved » donne le déplacement depuis le
    # clic, « released » la fin du geste, « reset » le double-clic (retour à la largeur automatique)
    moved = Signal(int)
    released = Signal()
    reset = Signal()
    WIDTH = 10

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover = False
        self._press_x = None
        self.setFixedWidth(self.WIDTH)
        self.setCursor(Qt.SizeHorCursor)

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        # Trait fin sur toute la hauteur, trois points au milieu ; plus clair au survol et pendant le geste
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        lit = self._hover or self._press_x is not None
        x = self.width() / 2
        painter.setPen(QPen(QColor("#7CC4FA" if lit else "#3A4356"), 2 if lit else 1))
        painter.drawLine(QPointF(x, 2), QPointF(x, self.height() - 2))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#E6EDF7" if lit else "#8D99AE"))
        mid = self.height() / 2
        for dy in (-8, 0, 8):
            painter.drawEllipse(QPointF(x, mid + dy), 2.2, 2.2)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_x = event.globalPosition().x()
            self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press_x is not None:
            self.moved.emit(int(round(event.globalPosition().x() - self._press_x)))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._press_x is not None and event.button() == Qt.LeftButton:
            self._press_x = None
            self.update()
            self.released.emit()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_x = None
            self.reset.emit()
        super().mouseDoubleClickEvent(event)


class DragHandleWidget(QWidget):
    def __init__(self, row_index: int, table: "DraggableSensorTable", parent=None):
        super().__init__(parent)
        self.row_index = row_index
        self.table = table
        self._hover = False
        self._press_pos: QPoint | None = None
        self.setFixedSize(28, 26)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip(tr("tip_drag_row"))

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
        if self._hover:
            painter.setBrush(QColor(255, 255, 255, 22))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 4, 4)

        color = QColor("#E6EDF7") if self._hover else QColor("#8D99AE")
        painter.setPen(QPen(color, 1.8, Qt.SolidLine, Qt.RoundCap))
        cx = self.width() // 2
        cy = self.height() // 2
        half_w = 6
        for dy in (-4, 0, 4):
            painter.drawLine(cx - half_w, cy + dy, cx + half_w, cy + dy)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_pos = event.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            self.table.setCurrentCell(self.row_index, 2)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.setCursor(Qt.OpenHandCursor)
        self._press_pos = None
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.LeftButton) and self._press_pos is not None:
            if (event.position().toPoint() - self._press_pos).manhattanLength() >= 4:
                self._press_pos = None
                self.table.start_row_drag(self.row_index)
                self.setCursor(Qt.OpenHandCursor)
        super().mouseMoveEvent(event)


# Colonnes du tableau de l'onglet Capteurs, par leur nom : ajouter une colonne ne décale rien ailleurs
(COL_HANDLE, COL_FAV, COL_SENSOR, COL_SOURCE, COL_CUSTOM_NAME, COL_LIVE) = range(6)
SENSOR_COL_COUNT = 6


FILTER_ON_COLOR = "#5FCFB8"     # entonnoir d'une colonne filtrée (sarcelle des textes d'info)
FILTER_OFF_COLOR = MUTED_TEXT_COLOR  # entonnoir d'une colonne sans filtre


class FilterHeader(QHeaderView):
    # Titres du tableau des capteurs : un entonnoir à droite des colonnes filtrables (plein et sarcelle quand
    # un filtre est actif) ; un clic sur le titre demande le menu de son filtre
    filter_clicked = Signal(int)
    ICON_W = 16                 # place de l'entonnoir, ajoutée à la largeur de ces colonnes

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.filter_cols: set[int] = set()
        self.active_cols: set[int] = set()
        self.setSectionsClickable(True)

    def funnel_rect(self, rect) -> QRectF:
        return QRectF(rect.right() - 15, rect.center().y() - 5, 10, 10)

    def paintSection(self, painter, rect, index):
        painter.save()
        super().paintSection(painter, rect, index)
        painter.restore()
        if index not in self.filter_cols:
            return
        on = index in self.active_cols
        r = self.funnel_rect(rect)
        x, y, w, h = r.x(), r.y(), r.width(), r.height()
        path = QPainterPath()
        path.moveTo(x, y)
        path.lineTo(x + w, y)
        path.lineTo(x + w * 0.6, y + h * 0.5)
        path.lineTo(x + w * 0.6, y + h)
        path.lineTo(x + w * 0.4, y + h * 0.82)
        path.lineTo(x + w * 0.4, y + h * 0.5)
        path.closeSubpath()
        color = QColor(FILTER_ON_COLOR if on else FILTER_OFF_COLOR)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if on:
            painter.fillPath(path, color)
        painter.setPen(QPen(color, 1.2))
        painter.drawPath(path)
        painter.restore()

    def mouseReleaseEvent(self, event):
        col = self.logicalIndexAt(event.position().toPoint())
        super().mouseReleaseEvent(event)
        if event.button() == Qt.LeftButton and col in self.filter_cols:
            self.filter_clicked.emit(col)


class DraggableSensorTable(QTableWidget):
    row_moved = Signal(int, int)  # (ligne de départ, ligne d'arrivée)

    def __init__(self, rows: int, cols: int, parent=None):
        super().__init__(rows, cols, parent)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self._drop_indicator_y: int | None = None
        self._drag_source_row: int = -1
        self.fit_columns = None             # fonction qui recalcule les largeurs des colonnes
        self.type_to_filter = None          # fonction appelée avec la lettre tapée (filtre de la colonne Capteur)

    def keyPressEvent(self, event):
        # Taper un nom dans le tableau ouvre le filtre de la colonne Capteur (Espace, Ctrl et Alt gardent leur rôle)
        txt = event.text()
        if (self.type_to_filter is not None and txt and txt.isprintable() and not txt.isspace()
                and not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier)):
            self.type_to_filter(txt)
            event.accept()
            return
        super().keyPressEvent(event)

    def viewportEvent(self, event):
        # La zone visible change aussi quand la barre de défilement verticale apparaît : on recalcule
        ok = super().viewportEvent(event)
        if event.type() == QEvent.Resize and self.fit_columns is not None:
            self.fit_columns()
        return ok

    def start_row_drag(self, source_row: int):
        if source_row < 0 or source_row >= self.rowCount():
            return
        self._drag_source_row = source_row
        drag = QDrag(self)
        mime = QMimeData()
        mime.setText(str(source_row))
        drag.setMimeData(mime)

        # Aperçu discret de la ligne glissée
        row_rect = self.visualRect(self.model().index(source_row, COL_SENSOR))
        pix = QPixmap(max(180, self.viewport().width() - 20), max(24, row_rect.height()))
        pix.fill(QColor(37, 59, 94, 210))
        painter = QPainter(pix)
        painter.setPen(QColor("#FFFFFF"))
        item_hw = self.item(source_row, COL_SENSOR)
        label_txt = item_hw.text() if item_hw else tr("drag_row", n=source_row + 1)
        painter.drawText(10, pix.height() // 2 + 5, f"≡  {label_txt}")
        painter.end()
        drag.setPixmap(pix)
        drag.setHotSpot(QPoint(14, pix.height() // 2))

        drag.exec(Qt.MoveAction)
        self._drop_indicator_y = None
        self._drag_source_row = -1
        self.viewport().update()

    def _compute_target_row_and_y(self, pos: QPoint) -> tuple[int, int]:
        count = self.rowCount()
        if count == 0:
            return 0, 0
        for r in range(count):
            rect = self.visualRect(self.model().index(r, 0))
            mid_y = rect.top() + rect.height() // 2
            if pos.y() < mid_y:
                return r, rect.top()
        last_rect = self.visualRect(self.model().index(count - 1, 0))
        return count, last_rect.bottom()

    def dragEnterEvent(self, event):
        if event.mimeData().hasText() and self._drag_source_row >= 0:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasText() and self._drag_source_row >= 0:
            pos = event.position().toPoint()
            # Défilement automatique près du haut et du bas
            if pos.y() < 24:
                self.verticalScrollBar().setValue(self.verticalScrollBar().value() - 1)
            elif pos.y() > self.viewport().height() - 24:
                self.verticalScrollBar().setValue(self.verticalScrollBar().value() + 1)

            _, line_y = self._compute_target_row_and_y(pos)
            self._drop_indicator_y = line_y
            self.viewport().update()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._drop_indicator_y = None
        self.viewport().update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasText() and self._drag_source_row >= 0:
            src_row = self._drag_source_row
            insert_idx, _ = self._compute_target_row_and_y(event.position().toPoint())
            self._drop_indicator_y = None
            self._drag_source_row = -1
            self.viewport().update()
            event.acceptProposedAction()

            dest_row = insert_idx if insert_idx <= src_row else insert_idx - 1
            dest_row = max(0, min(self.rowCount() - 1, dest_row))
            if dest_row != src_row:
                self.row_moved.emit(src_row, dest_row)
        else:
            event.ignore()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._drop_indicator_y is not None:
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.Antialiasing)
            y = max(1, min(self.viewport().height() - 2, self._drop_indicator_y))
            painter.setPen(QPen(QColor("#4EA8DE"), 2.5))
            painter.drawLine(4, y, self.viewport().width() - 4, y)
            painter.setBrush(QColor("#4EA8DE"))
            painter.drawEllipse(QPoint(6, y), 3, 3)


def show_window_beside(win: QWidget, w: QWidget) -> None:
    # Fenêtre de choix à droite de la fenêtre w s'il y a la place, sinon contre le bord droit de son écran
    g = w.frameGeometry()
    scr = w.screen().availableGeometry()
    right = g.right() + 8
    x = right if right + win.width() <= scr.right() else max(scr.left(), scr.right() - win.width())
    win.move(x, max(scr.top(), g.top()))
    win.show()


def show_message(parent, title: str, text: str) -> None:
    box = QMessageBox(parent)
    if parent is not None and parent.window().windowFlags() & Qt.WindowStaysOnTopHint:
        box.setWindowFlag(Qt.WindowStaysOnTopHint)     # sinon l'overlay au premier plan la recouvre
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Information)
    box.addButton(tr("btn_ok"), QMessageBox.AcceptRole)
    try:
        box.exec()
    finally:
        box.deleteLater()                   # avec l'overlay pour parent, elle resterait jusqu'à l'arrêt


def ask_confirm(parent, title: str, text: str, confirm_label: str) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Warning)
    ok_btn = box.addButton(confirm_label, QMessageBox.AcceptRole)
    box.addButton(tr("btn_cancel"), QMessageBox.RejectRole)
    try:
        box.exec()
        return box.clickedButton() is ok_btn
    finally:
        box.deleteLater()


class ProfileActionDialog(QDialog):
    # Petit choix ouvert par un double-clic sur un profil
    def __init__(self, parent, name: str, is_active: bool):
        super().__init__(parent)
        self.setWindowTitle(tr("dlg_prof_actions", name=name))
        self.choice: str | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addWidget(QLabel(tr("lbl_prof_actions")))
        self.btn_activate = QPushButton(tr("btn_prof_activate"))
        self.btn_activate.setEnabled(not is_active)
        self.btn_activate.clicked.connect(lambda: self._choose("activate"))
        self.btn_note = QPushButton(tr("btn_prof_note"))
        self.btn_note.clicked.connect(lambda: self._choose("note"))
        self.btn_rename = QPushButton(tr("btn_rename_more"))
        self.btn_rename.clicked.connect(lambda: self._choose("rename"))
        self.btn_cancel = QPushButton(tr("btn_cancel"))
        self.btn_cancel.clicked.connect(self.reject)
        for b in (self.btn_activate, self.btn_note, self.btn_rename, self.btn_cancel):
            layout.addWidget(b)

    def _choose(self, choice: str):
        self.choice = choice
        self.accept()


class ProfileEditDialog(QDialog):
    # Nom + remarque d'un profil (création, copie, renommage) ou remarque seule
    def __init__(self, parent, title: str, name: str = "", note: str = "",
                 existing_files=None, own_file: str | None = None,
                 show_base: bool = False, name_editable: bool = True):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(460, 340)
        self._existing = list(existing_files or [])
        self._own = own_file

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        layout.addWidget(QLabel(tr("lbl_prof_name")))
        self.name_edit = QLineEdit(name)
        self.name_edit.setMaxLength(PROFILE_NAME_MAX)
        self.name_edit.setEnabled(bool(name_editable))
        layout.addWidget(self.name_edit)

        layout.addWidget(QLabel(tr("lbl_prof_note")))
        self.note_edit = QPlainTextEdit()
        self.note_edit.setPlainText(note)
        layout.addWidget(self.note_edit)

        self.base_combo = None
        if show_base:
            layout.addWidget(QLabel(tr("lbl_prof_base")))
            self.base_combo = QComboBox()
            self.base_combo.addItem(tr("base_copy"), "copy")
            self.base_combo.addItem(tr("base_default"), "default")
            layout.addWidget(self.base_combo)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #F87171; background: transparent;")
        self.error_label.setVisible(False)
        layout.addWidget(self.error_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_ok = QPushButton(tr("btn_ok"))
        self.btn_cancel = QPushButton(tr("btn_cancel"))
        self.btn_ok.clicked.connect(self._on_ok)
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_ok)
        btn_row.addWidget(self.btn_cancel)
        layout.addLayout(btn_row)

    def _on_ok(self):
        if self.name_edit.isEnabled():
            err = validate_profile_name(self.name_edit.text(), self._existing, self._own)
            if err:
                self.error_label.setText(tr(err))
                self.error_label.setVisible(True)
                return
        self.accept()

    def values(self) -> tuple[str, str, str]:
        base = self.base_combo.currentData() if self.base_combo is not None else "copy"
        return (
            self.name_edit.text().strip(),
            self.note_edit.toPlainText().strip()[:PROFILE_NOTE_MAX],
            base or "copy",
        )


def _fmt_case(v) -> str:
    # 9 -> « 9 », 7.5 -> « 7,5 » en français
    t = f"{float(v):g}"
    return t.replace(".", ",") if get_language() == "fr" else t


# Largeur maximale des champs des réglages : ils gardent leur taille naturelle au lieu de s'étirer sur
# toute la largeur (nombres, listes, textes) ; les listes de capteurs ont droit à plus de place
FIELD_CAP_SPIN = 130
FIELD_CAP_COMBO = 260
FIELD_CAP_WIDE = 360
FIELD_CAP_TEXT = 300
FIELD_CAP_SLIDER = 320        # curseurs de « Fenêtre et fond » et de l'onglet Système
PROFILE_NOTE_COL = 260        # colonne « Remarque » des profils (la remarque entière est écrite sous le tableau)


def cap_field_widths(root) -> None:
    if root is None:
        return
    for w in [root] + root.findChildren(QWidget):
        if w.property("cek_nocap"):
            continue
        if isinstance(w, (QSpinBox, QDoubleSpinBox)):
            cap = FIELD_CAP_SPIN
        elif isinstance(w, QComboBox):
            cap = FIELD_CAP_WIDE if (w.property("cek_wide") or w.minimumContentsLength() >= 18) else FIELD_CAP_COMBO
        elif isinstance(w, QLineEdit) and not isinstance(w.parentWidget(), (QSpinBox, QDoubleSpinBox, QComboBox)):
            cap = FIELD_CAP_TEXT
        else:
            continue
        # Les éditeurs dans les cellules d'un tableau ou d'une liste ne sont pas touchés
        par, in_view = w.parentWidget(), False
        while par is not None:
            if isinstance(par, QAbstractItemView):
                in_view = True
                break
            par = par.parentWidget()
        if not in_view and w.maximumWidth() > cap:
            w.setMaximumWidth(cap)


# Panneau d'un bloc : une colonne de libellés et deux largeurs de champ, les mêmes pour tous les blocs et toutes les
# pages (deux demi-cases et leur écart font une case) ; 14 + 136 + 8 + 196 et la marge de droite tiennent dans
# l'inspecteur le plus étroit, ascenseur compris
PANEL_LABEL_W = 136
PANEL_FIELD_W = 196
PANEL_HALF_W = 94
PANEL_GAP = 8
ORANGE_BTN_MARK = "#F97316"     # couleur des boutons orange (ITEMS_WINDOW_BTN_STYLE) : la largeur d'une case


def _left_in(layout, target) -> int | None:
    # Marge à gauche de target dans layout et ses sous-parties (pages faites de colonnes : rien à gauche de lui)
    if layout is None:
        return None
    if layout.indexOf(target) >= 0:
        return layout.contentsMargins().left()
    for i in range(layout.count()):
        sub = layout.itemAt(i).layout()
        if sub is not None:
            r = _left_in(sub, target)
            if r is not None:
                return layout.contentsMargins().left() + r
    return None


def _form_outer_left(form, root) -> int | None:
    # Retrait du formulaire depuis root, sans sa propre marge ; None : formulaire rangé dans un autre formulaire
    x, o = 0, form.parent()
    while o is not None and o is not root:
        if isinstance(o, QFormLayout):
            return None
        if isinstance(o, QLayout):
            x += o.contentsMargins().left()
            o = o.parent()
            continue
        x += o.contentsMargins().left()
        pw = o.parentWidget()
        if pw is None:
            break
        if pw is not root:
            x += _left_in(pw.layout(), o) or 0
        o = pw
    return x


def align_panel_forms(root) -> None:
    # Les formulaires du panneau d'un bloc : libellés sur une largeur fixe (un libellé trop long passe à la ligne)
    # et commençant au même endroit sur toutes les pages ; listes, textes et boutons orange sur une case, nombres et
    # couleurs sur une demi-case ; une ligne faite de plusieurs éléments garde sa taille
    forms = []
    for form in root.findChildren(QFormLayout):
        outer = _form_outer_left(form, root)
        if outer is not None:
            forms.append((form, outer))
    start = max((outer + f.contentsMargins().left() for f, outer in forms), default=0)
    for form, outer in forms:
        m = form.contentsMargins()
        form.setContentsMargins(start - outer, m.top(), m.right(), m.bottom())
        form.setHorizontalSpacing(PANEL_GAP)
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        for row in range(form.rowCount()):
            li = form.itemAt(row, QFormLayout.LabelRole)
            lab = li.widget() if li is not None else None
            if isinstance(lab, QLabel):
                lab.setFixedWidth(PANEL_LABEL_W)
                lab.setWordWrap(True)
            fi = form.itemAt(row, QFormLayout.FieldRole)
            w = fi.widget() if fi is not None else None
            if w is None or w.property("cek_nocap"):
                continue
            if isinstance(w, ColorButton):
                w.setFixedWidth(max(PANEL_HALF_W, w.sizeHint().width()))   # « Abc » et le code entier se lisent
            elif isinstance(w, QAbstractSpinBox):
                w.setFixedWidth(PANEL_HALF_W)
            elif isinstance(w, (QComboBox, QLineEdit)) or (
                    isinstance(w, QPushButton) and ORANGE_BTN_MARK in w.styleSheet()):
                w.setFixedWidth(PANEL_FIELD_W)


SLIDER_MIN_W = 105              # curseur d'une ligne « curseur + valeur » : la ligne tient dans l'inspecteur
IMG_POS_LABEL_W = 100           # « 100 % à gauche », « 100 % to the right » sans faire bouger le curseur


def image_pos_text(v: int, sides: tuple[str, str]) -> str:
    # Position d'une image : « au centre », « 40 % à gauche », « 100 % en bas »…
    if v == 0:
        return tr("img_pos_center")
    return tr(sides[0] if v < 0 else sides[1], n=abs(v))


def slider_row(slider, label) -> QHBoxLayout:
    # Ligne « curseur + valeur » : curseur de largeur limitée, valeur juste à côté, le reste de la ligne vide
    slider.setMinimumWidth(max(slider.minimumWidth(), SLIDER_MIN_W))
    slider.setMaximumWidth(FIELD_CAP_SLIDER)
    label.setMinimumWidth(max(label.minimumWidth(), 48))
    row = QHBoxLayout()
    row.addWidget(slider, 1)
    row.addWidget(label)
    row.addStretch(1)
    return row
