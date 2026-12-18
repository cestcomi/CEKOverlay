# Onglet Aide

import unicodedata

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QKeySequence,
    QShortcut,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.texts import build_help_markdown, tr
from cekoverlay.ui.theme import PLACED_TEXT_COLOR

HELP_TITLE_SIZES = {3: 2, 4: 1}  # crans de taille : titres d'un onglet (###), sous-titres (####)
HELP_SUBTITLE_TOP = 10          # espace au-dessus d'un sous-titre, en pixels
HELP_TOC_LEVELS = (2, 3, 4)     # titres repris dans le sommaire (le titre 1 est le nom de l'appli)
HELP_TOC_W = 240                # largeur de départ du sommaire, en pixels
HELP_SEARCH_MS = 150            # attente après une frappe avant de chercher
HELP_HIT_BG = "#5A4A12"         # fond des mots trouvés
HELP_HIT_CUR_BG = "#E0A030"     # fond du mot trouvé courant


def style_help_subtitles(view: QTextBrowser):
    # Le Markdown de Qt dessine les titres de niveau 3 et 4 presque comme le texte : plus grands (un cran par
    # niveau, comme les titres de Qt : une taille en points ou en pixels n'y change rien), les sous-titres en
    # couleur, ils se repèrent
    doc = view.document()
    block = doc.begin()
    while block.isValid():
        level = block.blockFormat().headingLevel()
        if level in HELP_TITLE_SIZES:
            fmt = QTextCharFormat()
            fmt.setFontWeight(QFont.Bold)
            fmt.setProperty(QTextFormat.FontSizeAdjustment, HELP_TITLE_SIZES[level])
            if level == 4:
                fmt.setForeground(QColor(PLACED_TEXT_COLOR))
            cur = QTextCursor(block)
            cur.select(QTextCursor.BlockUnderCursor)
            cur.mergeCharFormat(fmt)
            if level == 4:
                bf = QTextBlockFormat()
                bf.setTopMargin(HELP_SUBTITLE_TOP)
                cur.mergeBlockFormat(bf)
        block = block.next()


def _fold(text: str) -> str:
    # Texte comparé sans majuscules ni accents, lettre pour lettre (même longueur : les places restent justes)
    return "".join((unicodedata.normalize("NFD", ch)[:1] or ch).lower()[:1] or ch for ch in text)


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


class HelpPane(QWidget):
    # L'aide : champ de recherche, sommaire cliquable qui suit la lecture, et le texte

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("help_search_ph"))
        self.search.setClearButtonEnabled(True)
        self.count = QLabel("")
        self.count.setMinimumWidth(90)
        self.btn_prev, self.btn_next = QPushButton("↑"), QPushButton("↓")
        self.btn_prev.setToolTip(tr("tip_help_prev"))
        self.btn_next.setToolTip(tr("tip_help_next"))
        for b in (self.btn_prev, self.btn_next):
            b.setFixedWidth(34)
            b.setStyleSheet("font-size: 12pt; font-weight: bold;")
            b.setEnabled(False)
        row.addWidget(self.search, 1)
        row.addWidget(self.count)
        row.addWidget(self.btn_prev)
        row.addWidget(self.btn_next)
        lay.addLayout(row)
        self.split = QSplitter(Qt.Horizontal)
        self.toc = QTreeWidget()
        self.toc.setHeaderLabel(tr("help_toc"))
        self.toc.setIndentation(14)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(False)
        self.view.setMarkdown(build_help_markdown())
        style_help_subtitles(self.view)
        self.split.addWidget(self.toc)
        self.split.addWidget(self.view)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([HELP_TOC_W, 800])
        lay.addWidget(self.split, 1)
        self._heads: list = []          # (bloc du titre, ligne du sommaire)
        self._hits: list = []           # (début, fin) des mots trouvés
        self._cur = -1
        self._build_toc()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(HELP_SEARCH_MS)
        self._timer.timeout.connect(self._run_search)
        self.search.textChanged.connect(lambda _t: self._timer.start())
        self.search.returnPressed.connect(lambda: self._step(1))
        QShortcut(QKeySequence("Shift+Return"), self.search, lambda: self._step(-1))
        self.btn_next.clicked.connect(lambda: self._step(1))
        self.btn_prev.clicked.connect(lambda: self._step(-1))
        self.toc.itemClicked.connect(self._on_toc_clicked)
        self.view.verticalScrollBar().valueChanged.connect(self._follow_reading)

    # --- sommaire

    def _build_toc(self):
        parents: dict = {}
        block = self.view.document().begin()
        while block.isValid():
            level = block.blockFormat().headingLevel()
            if level in HELP_TOC_LEVELS and block.text().strip():
                above = next((parents[lv] for lv in range(level - 1, 1, -1) if lv in parents), None)
                item = QTreeWidgetItem([block.text().strip()])
                (above.addChild(item) if above is not None else self.toc.addTopLevelItem(item))
                parents[level] = item
                for lv in [lv for lv in parents if lv > level]:
                    del parents[lv]
                self._heads.append((block, item))
            block = block.next()
        self.toc.expandAll()

    def _block_top(self, block) -> int:
        return int(self.view.document().documentLayout().blockBoundingRect(block).top())

    def go_to_heading(self, item):
        # Le titre choisi en haut du texte
        for block, it in self._heads:
            if it is item:
                self.view.verticalScrollBar().setValue(self._block_top(block))
                return

    def _on_toc_clicked(self, item, _col=0):
        self.go_to_heading(item)

    def _follow_reading(self, value: int):
        # La ligne du sommaire suit le titre lu (le dernier passé en haut du texte)
        cur = None
        for block, item in self._heads:
            if self._block_top(block) <= value + 4:
                cur = item
            else:
                break
        if cur is not None and self.toc.currentItem() is not cur:
            self.toc.blockSignals(True)
            self.toc.setCurrentItem(cur)
            self.toc.scrollToItem(cur)
            self.toc.blockSignals(False)

    # --- recherche

    def _run_search(self):
        self._timer.stop()      # une recherche déjà faite n'est pas refaite (elle ramènerait au premier mot)
        needle = _fold(self.search.text().strip())
        self._hits = []
        if needle:
            # Bloc par bloc : le texte d'un bloc suit ses places dans le document ; Qt compte en UTF-16 (un émoji
            # prend deux places)
            block = self.view.document().begin()
            while block.isValid():
                text, base = block.text(), block.position()
                hay = _fold(text)
                i = hay.find(needle)
                while i >= 0:
                    a = base + _utf16_len(text[:i])
                    self._hits.append((a, a + _utf16_len(text[i:i + len(needle)])))
                    i = hay.find(needle, i + len(needle))
                block = block.next()
        self._cur = 0 if self._hits else -1
        self._show_hits()

    def _step(self, d: int):
        if not self._hits:
            return
        self._cur = (self._cur + d) % len(self._hits)
        self._show_hits()

    def _show_hits(self):
        sels = []
        for k, (a, b) in enumerate(self._hits):
            sel = QTextEdit.ExtraSelection()
            sel.cursor = QTextCursor(self.view.document())
            sel.cursor.setPosition(a)
            sel.cursor.setPosition(b, QTextCursor.KeepAnchor)
            sel.format.setBackground(QColor(HELP_HIT_CUR_BG if k == self._cur else HELP_HIT_BG))
            if k == self._cur:
                sel.format.setForeground(QColor("#000000"))
            sels.append(sel)
        self.view.setExtraSelections(sels)
        n = len(self._hits)
        has = bool(self.search.text().strip())
        self.count.setText(tr("help_search_count", n=self._cur + 1, total=n) if n
                           else (tr("help_search_none") if has else ""))
        for b in (self.btn_prev, self.btn_next):
            b.setEnabled(n > 1)
        if n:
            # Le mot trouvé au tiers du texte : on lit ce qui le précède et ce qui le suit
            cur = QTextCursor(self.view.document())
            cur.setPosition(self._hits[self._cur][0])
            self.view.setTextCursor(cur)
            bar = self.view.verticalScrollBar()
            y = self.view.cursorRect(cur).top() + bar.value()
            bar.setValue(int(y - self.view.viewport().height() / 3))


class HelpTabMixin:
    # Méthodes de SettingsDialog (self = la fenêtre des réglages), réunies par onglet

    def _build_help_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        self.help_pane = HelpPane()
        self.help_view = self.help_pane.view
        layout.addWidget(self.help_pane)
        return tab
