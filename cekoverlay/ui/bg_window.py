# Fenêtre « Image de fond » (Fenêtre et fond de l'overlay) : aucune image, l'image actuelle, une image du PC
# ou un fond intégré ; le choix est appliqué quand on la ferme (OK, la croix ou Échap), Annuler ne change rien

import html
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.backgrounds import (
    BUILTIN_BACKGROUNDS,
    BUILTIN_NATIVE_SIZE,
    bg_image_draw_rect,
    bg_image_path,
    bg_layer_rect,
    builtin_background_thumb,
    draw_builtin_background,
    image_thumb,
)
from cekoverlay.texts import _T, tr
from cekoverlay.ui.plan_parts import section_heading
from cekoverlay.ui.theme import INFO_TEXT_COLOR
from cekoverlay.ui.widgets import FlowRow, show_window_beside

BG_WINDOW_SIZE = (900, 820)
BG_TILE_SIZE = QSize(150, 84)          # vignettes de la fenêtre (fonds intégrés, mes images)
BG_TILE_COLUMNS = 5
BG_PREVIEW_MAX = QSize(420, 236)       # aperçu du choix, aux proportions de l'overlay
BG_TILE_STYLE = (
    "QToolButton { border: 2px solid #2F3B52; border-radius: 6px; padding: 3px; background: transparent;"
    " color: #C9D3E3; }"
    " QToolButton:hover { border-color: #4EA8DE; }"
    " QToolButton:checked { border-color: #F97316; background-color: #2A1E14; color: #FFE3C7; }"
)
BG_BUTTON_MIN_W = 120                 # Annuler et OK : aussi larges que les boutons des réglages
BG_CHOSEN_COLOR = "#FFD43B"            # nom du fond choisi : jaune vif, pour ressortir


_TILE_CACHE: dict[str, QPixmap] = {}    # vignettes des fonds intégrés : dessinées une fois par lancement


def _builtin_tile(key: str) -> QPixmap:
    pm = _TILE_CACHE.get(key)
    if pm is None:
        pm = _TILE_CACHE[key] = builtin_background_thumb(key, BG_TILE_SIZE)
    return pm


def is_builtin_label(label: str) -> bool:
    # Nom enregistré d'un fond intégré (« Fond intégré : Orage », dans l'une ou l'autre langue)
    return builtin_short_name(label) != label


def builtin_short_name(label: str) -> str:
    # « Fond intégré : Nid d'abeille » (nom enregistré, dans l'une ou l'autre langue) -> « Nid d'abeille »
    for _k, lb, _f in BUILTIN_BACKGROUNDS:
        for i in (0, 1):
            if label == _T["bg_builtin_label"][i].format(name=_T[lb][i]):
                return tr(lb)
    return label


def shown_label(label: str) -> str:
    # Nom montré d'une image : un fond intégré, enregistré dans l'une ou l'autre langue, dans la langue de l'interface
    short = builtin_short_name(label)
    return tr("bg_builtin_label", name=short) if short != label else label


class _Tile(QToolButton):
    # Vignette d'un fond : un clic la choisit, un double-clic la choisit et ferme la fenêtre (comme OK)
    def __init__(self, on_double):
        super().__init__()
        self._on_double = on_double

    def mouseDoubleClickEvent(self, event):
        self._on_double()


class BackgroundWindow(QWidget):
    # choice : ("none",) / ("current",) / ("file", chemin) / ("builtin", clé)
    closed_with = Signal(tuple)

    def __init__(self, parent, current_name: str, current_label: str, overlay_size: tuple[int, int], fit: str,
                 framing: tuple[int, int, int] = (100, 0, 0), title: str = "", img_scale: float = 1.0):
        # overlay_size : la zone que l'image remplit (l'overlay, ou un bloc pour l'image d'un bloc), en pixels de
        # l'écran ; img_scale : pixels de l'écran par pixel de l'image à 100 % (mise à l'échelle de Windows, zoom
        # du bloc), pour une image posée à sa propre taille (« layer », « center »)
        super().__init__(parent, Qt.Window)
        self.setWindowTitle(title or tr("bg_window_title"))
        self._current_name = current_name
        self._current_label = current_label
        self._ow, self._oh = max(1, overlay_size[0]), max(1, overlay_size[1])
        self._fit = fit or "fill"
        self._img_scale = max(0.01, float(img_scale or 1.0))
        self._framing = framing             # zoom, positions horizontale et verticale de la page Fond
        self._choice = ("current",) if current_name else ("none",)
        self._cancelled = False
        self._initial = self._choice
        self._sources: dict[tuple, QPixmap] = {}     # image de chaque choix déjà montré : relue une seule fois
        self._file_path = ""                # image prise par « Parcourir… » (sa vignette la reprend)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 20, 12, 12)
        root.setSpacing(10)
        # « Aperçu : » et le nom du fond choisi
        self.chosen_label = QLabel()
        self.chosen_label.setTextFormat(Qt.RichText)
        self.chosen_label.setStyleSheet("background: transparent;")
        root.addWidget(self.chosen_label)

        # Aperçu du choix aux proportions de l'overlay ; à sa droite, « Mes images »
        top = QHBoxLayout()
        top.setSpacing(14)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet("background: #0B0E14; border: 1px solid #2F3B52;")
        ps = QSize(self._ow, self._oh).scaled(BG_PREVIEW_MAX, Qt.KeepAspectRatio)
        self.preview.setFixedSize(ps.width() + 2, ps.height() + 2)
        top.addWidget(self.preview, 0, Qt.AlignTop)
        side = QVBoxLayout()
        side.setSpacing(6)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.tiles: dict[tuple, QToolButton] = {}
        # Mes images : aucune, l'image actuelle, l'image prise sur le PC, Parcourir…
        side.addWidget(section_heading(tr("bg_window_mine"), first=True)[0])
        mine = FlowRow(8, 8)            # passe à la ligne si l'aperçu (overlay en largeur) prend la place
        self.tile_none = self._tile(self._none_pixmap(), tr("block_image_none"), ("none",))
        mine.addWidget(self.tile_none)
        if current_name:
            pm = self._file_pixmap(str(bg_image_path(current_name) or ""))
            mine.addWidget(self._tile(pm, tr("bg_window_current"), ("current",)))
        self.tile_file = self._tile(QPixmap(), "", ("file",))
        self.tile_file.hide()
        mine.addWidget(self.tile_file)
        self.btn_browse = QToolButton()
        self.btn_browse.setText(tr("bg_window_browse"))
        self.btn_browse.setIcon(self._browse_icon())
        self.btn_browse.setIconSize(BG_TILE_SIZE)
        self.btn_browse.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.btn_browse.setStyleSheet(BG_TILE_STYLE)
        self.btn_browse.clicked.connect(self._browse)
        mine.addWidget(self.btn_browse)
        side.addLayout(mine)
        side.addStretch(1)
        top.addLayout(side, 1)
        root.addLayout(top)

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        root.addWidget(sc, 1)
        inner = QWidget()
        sc.setWidget(inner)
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 6, 0)
        il.setSpacing(8)
        # Fonds intégrés : dessinés à la taille de l'overlay quand on ferme la fenêtre
        il.addWidget(section_heading(tr("row_bg_builtin"))[0])
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        for n, (key, label, _fn) in enumerate(BUILTIN_BACKGROUNDS):
            t = self._tile(_builtin_tile(key), tr(label), ("builtin", key))
            grid.addWidget(t, n // BG_TILE_COLUMNS, n % BG_TILE_COLUMNS)
        grid.setColumnStretch(BG_TILE_COLUMNS, 1)
        il.addLayout(grid)
        il.addStretch(1)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.btn_cancel = QPushButton(tr("btn_cancel"))
        self.btn_cancel.setMinimumWidth(BG_BUTTON_MIN_W)
        self.btn_cancel.setToolTip(tr("tip_bg_cancel"))
        self.btn_cancel.clicked.connect(self._cancel)
        bottom.addWidget(self.btn_cancel)
        self.btn_close = QPushButton(tr("btn_ok"))
        self.btn_close.setObjectName("primaryBtn")         # bleu, comme le OK des réglages
        self.btn_close.setDefault(True)
        self.btn_close.setMinimumWidth(BG_BUTTON_MIN_W)
        self.btn_close.setToolTip(tr("tip_bg_ok"))
        self.btn_close.clicked.connect(self.close)
        bottom.addWidget(self.btn_close)
        root.addLayout(bottom)
        QShortcut(QKeySequence(Qt.Key_Escape), self, self.close)
        self.resize(*BG_WINDOW_SIZE)
        self._select(self._choice)

    # -- parties
    def _tile(self, pm: QPixmap, text: str, choice: tuple) -> QToolButton:
        b = _Tile(lambda ch=choice: (self._select(ch), self.close()))
        b.setCheckable(True)
        b.setIcon(QIcon(pm))
        b.setIconSize(BG_TILE_SIZE)
        b.setText(text)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        b.setStyleSheet(BG_TILE_STYLE)
        b.clicked.connect(lambda _c=False, ch=choice: self._select(ch))
        self.group.addButton(b)
        self.tiles[choice[:2] if choice[0] == "builtin" else choice[:1]] = b
        return b

    @staticmethod
    def _none_pixmap() -> QPixmap:
        pm = QPixmap(BG_TILE_SIZE)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.GlobalColor.black)
        p.setOpacity(0.35)
        p.drawRoundedRect(pm.rect().adjusted(1, 1, -1, -1), 4, 4)
        p.setOpacity(1.0)
        p.setPen(Qt.GlobalColor.gray)
        f = p.font()
        f.setPointSize(26)
        p.setFont(f)
        p.drawText(pm.rect(), Qt.AlignCenter, "⊘")
        p.end()
        return pm

    @staticmethod
    def _browse_icon() -> QPixmap:
        pm = QPixmap(BG_TILE_SIZE)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setPen(Qt.GlobalColor.lightGray)
        f = p.font()
        f.setPointSize(28)
        p.setFont(f)
        p.drawText(pm.rect(), Qt.AlignCenter, "📁")
        p.end()
        return pm

    @staticmethod
    def _file_pixmap(path: str) -> QPixmap:
        return image_thumb(path, BG_TILE_SIZE)

    # -- choix
    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("img_dialog_title"), "", tr("img_filter"))
        if not path:
            self._select(self._choice)
            return
        pm = self._file_pixmap(path)
        if pm.isNull():
            self._select(self._choice)
            self.chosen_label.setText(html.escape(tr("img_err_read")))    # après _select, qui réécrit la ligne
            return
        self.tile_file.setIcon(QIcon(pm))
        self.tile_file.setText(Path(path).name[:24])
        self.tile_file.setToolTip(path)
        self.tile_file.show()
        self._file_path = path
        self._select(("file", path))

    def _select(self, choice: tuple):
        if choice[0] == "file" and len(choice) < 2:
            choice = ("file", self._file_path)      # clic sur la vignette de l'image prise par « Parcourir… »
        self._choice = choice
        key = choice[:2] if choice[0] == "builtin" else choice[:1]
        b = self.tiles.get(key)
        if b is not None:
            b.setChecked(True)
        self._refresh_preview()

    def _choice_name(self) -> str:
        kind = self._choice[0]
        if kind == "none":
            return tr("block_image_none")
        if kind == "current":
            return builtin_short_name(self._current_label) or self._current_name
        if kind == "file":
            return Path(self._choice[1]).name
        label = next((lb for k, lb, _f in BUILTIN_BACKGROUNDS if k == self._choice[1]), "")
        return tr(label)

    def _refresh_preview(self):
        w, h = self.preview.width() - 2, self.preview.height() - 2
        out = QPixmap(w, h)
        out.fill(Qt.GlobalColor.black)
        kind = self._choice[0]
        src = self._sources.get(self._choice)
        if src is None and kind != "none":
            if kind == "builtin":
                src = QPixmap.fromImage(draw_builtin_background(self._choice[1], *BUILTIN_NATIVE_SIZE))
            elif kind == "current":
                src = QPixmap(str(bg_image_path(self._current_name) or ""))
            else:
                src = QPixmap(self._choice[1])
            # Seule l'image choisie est gardée (une image intégrée pleine taille pèse ≈ 8 Mo)
            self._sources = {self._choice: src}
        if src is not None and not src.isNull():
            p = QPainter(out)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            # Un autre fond que l'actuel sera recentré à 100 % : l'aperçu le montre ainsi
            framing = self._framing if kind == "current" else (100, 0, 0)
            if self._fit == "layer":
                # Image de l'overlay : l'aperçu est l'overlay réduit, l'image posée depuis son coin, à son zoom
                x, y, dw, dh = bg_layer_rect(src.width(), src.height(), *framing, s=w / self._ow * self._img_scale)
            elif self._fit == "center":
                # Image centrée : sa propre taille dans le bloc, réduite comme le bloc dans l'aperçu
                s = w / self._ow * self._img_scale
                x, y, dw, dh = bg_image_draw_rect(round(src.width() * s), round(src.height() * s), w, h, "center",
                                                  *framing)
            else:
                x, y, dw, dh = bg_image_draw_rect(src.width(), src.height(), w, h, self._fit, *framing)
            p.drawPixmap(x, y, dw, dh, src)
            p.end()
        self.preview.setPixmap(out)
        cap, name = html.escape(tr("row_preview")), html.escape(self._choice_name())
        self.chosen_label.setText(f'<span style="color:{INFO_TEXT_COLOR}">{cap}</span> '
                                  f'<b style="color:{BG_CHOSEN_COLOR}">{name}</b>')

    def show_beside(self, w: QWidget):
        show_window_beside(self, w)

    def _cancel(self):
        self._cancelled = True
        self.close()

    def closeEvent(self, event):
        if not self._cancelled and self._choice != self._initial:
            self.closed_with.emit(self._choice)
        super().closeEvent(event)
