# Fenêtre « Choisir un capteur » (bloc de capteurs, jauge, graphique, jauge linéaire) et liste qui l'ouvre

from collections.abc import Callable

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from cekoverlay.sources.base import source_name
from cekoverlay.texts import format_value, tr, translate_unit
from cekoverlay.ui.theme import ACTIVE_TEXT_COLOR, INFO_TEXT_COLOR, INFO_TEXT_PT

# Petite fenêtre « Choisir un capteur » : favoris en tête, puis tous les capteurs des sources, rangés par source et
# par appareil ; une recherche (nom, appareil, unité, source) filtre les deux listes
PICKER_W, PICKER_H = 620, 480
PICKER_KEY_ROLE = Qt.UserRole                # clé du capteur d'une ligne ("" : aucun capteur ; None : en-tête)
PICKER_GROUP_COLOR = "#9AA5B8"
PICKER_TAKEN_COLOR = "#808A9C"
PICKER_VALUE_MS = 1000                       # valeurs mises à jour toutes les secondes
PICKER_STYLE = (
    "QFrame#sensorPicker { background: #151A24; border: 1px solid #3B4A66; border-radius: 6px; }"
    "QLabel { background: transparent; }"
    "QTreeWidget { background: #10141C; border: 1px solid #2F3B52; }"
    "QTreeWidget::item { padding: 2px 0; }"
)


class PickerCombo(QComboBox):
    # Liste d'un capteur (jauge, graphique, jauge linéaire) : elle garde ses choix (favoris), mais s'ouvre sur la
    # fenêtre « Choisir un capteur » au lieu de sa liste déroulante
    popup_requested = Signal()

    def showPopup(self):
        self.popup_requested.emit()


class SensorPicker(QFrame):
    # entries : un dict par capteur {key, name, hw_name, custom, device, source, unit, fav} ; favorites : clés des
    # favoris dans leur ordre ; taken : clés déjà dans ce bloc (grisées) ; live() : lectures actuelles
    picked = Signal(list)

    def __init__(self, parent, entries: list[dict], favorites: list[str], taken: set[str],
                 live: Callable[[], dict], current: str = "", multi: bool = False, allow_none: bool = False,
                 tip: Callable[[str], str] | None = None, suggest: list[str] | None = None, for_name: str = ""):
        super().__init__(parent, Qt.Popup)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setObjectName("sensorPicker")
        self.setStyleSheet(PICKER_STYLE)
        self._entries = {e["key"]: e for e in entries}
        self._favorites = [k for k in favorites if k in self._entries]
        self._taken = set(taken)
        self._live = live
        self._current = current
        self._multi = multi
        self._allow_none = allow_none
        self._tip = tip
        # Emplacement à remplir : les capteurs qui lui ressemblent, en tête
        self._suggest = [k for k in (suggest or []) if k in self._entries]
        self._rows: dict[str, list[QTreeWidgetItem]] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)
        title = QLabel(tr("picker_title_slot", name=for_name) if for_name else tr("picker_title"))
        f = title.font()
        f.setBold(True)
        title.setFont(f)
        lay.addWidget(title)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("picker_search_ph"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._fill)
        self.search.installEventFilter(self)
        lay.addWidget(self.search)
        t = self.tree = QTreeWidget()
        t.setColumnCount(3)
        t.setHeaderLabels([tr("col_sensor"), tr("col_item_value"), tr("col_source")])
        t.setRootIsDecorated(True)
        t.setUniformRowHeights(True)
        t.setSelectionMode(QAbstractItemView.ExtendedSelection if multi else QAbstractItemView.SingleSelection)
        hh = t.header()
        hh.setStretchLastSection(False)
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        t.itemDoubleClicked.connect(self._on_double)
        t.itemSelectionChanged.connect(self._sync_note)
        lay.addWidget(t, 1)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet(f"color: {INFO_TEXT_COLOR}; font-size: {INFO_TEXT_PT}pt;")
        lay.addWidget(self.note)
        row = QHBoxLayout()
        hint = QLabel(tr("picker_hint_multi") if multi else tr("picker_hint"))
        hint.setStyleSheet(f"color: {PICKER_GROUP_COLOR};")
        row.addWidget(hint, 1)
        self.btn_ok = QPushButton(tr("picker_btn"))
        self.btn_ok.clicked.connect(self._choose_selected)
        row.addWidget(self.btn_ok)
        lay.addLayout(row)
        self._fill()
        self.resize(PICKER_W, PICKER_H)
        self._timer = QTimer(self)
        self._timer.setInterval(PICKER_VALUE_MS)
        self._timer.timeout.connect(self._update_values)
        self._timer.start()

    # -- remplissage
    def _matches(self, e: dict, words: list[str]) -> bool:
        hay = " ".join((e["name"], e["hw_name"], e["device"], e["unit"], translate_unit(e["unit"]),
                        source_name(e["source"]))).lower()
        return all(w in hay for w in words)

    def _group(self, parent, text: str) -> QTreeWidgetItem:
        it = QTreeWidgetItem(parent, [text])
        it.setFlags(Qt.ItemIsEnabled)
        it.setData(0, PICKER_KEY_ROLE, None)
        it.setForeground(0, QColor(PICKER_GROUP_COLOR))
        f = QFont(it.font(0))
        f.setBold(True)
        it.setFont(0, f)
        it.setFirstColumnSpanned(True)
        return it

    def _sensor_row(self, parent, e: dict) -> QTreeWidgetItem:
        key = e["key"]
        taken = key in self._taken
        name = e["name"] + (f"   — {tr('picker_taken')}" if taken else "")
        it = QTreeWidgetItem(parent, [name, "", source_name(e["source"])])
        it.setData(0, PICKER_KEY_ROLE, key)
        it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
        tip = f"{e['device']} — {e['hw_name']}" if e["device"] else e["hw_name"]
        if self._tip is not None:
            more = self._tip(key)
            tip += f"\n{more}" if more else ""
        for col in range(3):
            it.setToolTip(col, tip)
        if taken:
            it.setFlags(Qt.NoItemFlags)
            for col in range(3):
                it.setForeground(col, QColor(PICKER_TAKEN_COLOR))
        elif e["custom"]:
            it.setForeground(0, QColor(ACTIVE_TEXT_COLOR))
        self._rows.setdefault(key, []).append(it)
        return it

    def _fill(self, *_a):
        words = self.search.text().lower().split()
        t = self.tree
        t.clear()
        self._rows = {}
        if self._allow_none and not words:
            none = QTreeWidgetItem(t, [tr("gauge_no_sensor")])
            none.setData(0, PICKER_KEY_ROLE, "")
            none.setForeground(0, QColor(PICKER_GROUP_COLOR))
            self._rows[""] = [none]
        if self._suggest and not words:
            g = self._group(t, tr("picker_group_suggest", n=len(self._suggest)))
            for k in self._suggest:
                self._sensor_row(g, self._entries[k])
            g.setExpanded(True)
        favs = [self._entries[k] for k in self._favorites if self._matches(self._entries[k], words)]
        if favs:
            g = self._group(t, tr("picker_group_favs", n=len(favs)))
            for e in favs:
                self._sensor_row(g, e)
            g.setExpanded(True)
        others = [e for e in self._entries.values() if not e["fav"] and self._matches(e, words)]
        if others:
            top = self._group(t, tr("picker_group_all", n=len(others)))
            top.setExpanded(True)
            by_src: dict[str, dict[str, list[dict]]] = {}
            for e in others:
                by_src.setdefault(e["source"], {}).setdefault(e["device"] or "—", []).append(e)
            many = len(by_src) > 1
            for src, devices in by_src.items():
                sg = self._group(top, source_name(src)) if many else top
                sg.setExpanded(True)
                for dev, lst in devices.items():
                    dg = self._group(sg, f"{dev}  ({len(lst)})")
                    for e in lst:
                        self._sensor_row(dg, e)
                    # Recherche : tout est ouvert ; sinon les appareils restent fermés (la liste se parcourt)
                    dg.setExpanded(bool(words) or len(devices) == 1)
        if not favs and not others and not (self._allow_none and not words):
            empty = QTreeWidgetItem(t, [tr("picker_nothing")])
            empty.setFlags(Qt.NoItemFlags)
        self._update_values()
        # Ligne choisie : le capteur actuel, sinon la première qu'on peut choisir
        first = self._rows[self._current][0] if self._current in self._rows else None
        if first is None or not first.flags() & Qt.ItemIsSelectable:
            first = next((x for x in self._iter_rows() if x.flags() & Qt.ItemIsSelectable), None)
        if first is not None:
            t.setCurrentItem(first)
            t.scrollToItem(first)
        self._sync_note()

    def _iter_rows(self):
        for items in self._rows.values():
            yield from items

    def _update_values(self):
        live = self._live() or {}
        for key, items in self._rows.items():
            if not key:
                continue
            r = live.get(key)
            text = f"{format_value(r['value'])} {translate_unit(r.get('unit', ''))}".strip() if r else "—"
            for it in items:
                if it.text(1) != text:
                    it.setText(1, text)

    # -- choix
    def _selected_keys(self) -> list[str]:
        out = []
        for it in self.tree.selectedItems():
            k = it.data(0, PICKER_KEY_ROLE)
            if k is not None and k not in out and k not in self._taken:
                out.append(k)
        return out

    def _sync_note(self):
        new = [k for k in self._selected_keys() if k and not self._entries[k]["fav"]]
        if len(new) == 1:
            self.note.setText(tr("picker_will_fav", name=self._entries[new[0]]["name"]))
        elif new:
            self.note.setText(tr("picker_will_fav_n", n=len(new)))
        else:
            self.note.setText("")
        self.note.setVisible(bool(new))
        self.btn_ok.setEnabled(bool(self._selected_keys()))       # la ligne « Aucun capteur » compte (clé vide)

    def _on_double(self, it: QTreeWidgetItem, _col: int):
        k = it.data(0, PICKER_KEY_ROLE)
        if k is None or k in self._taken:
            return
        self._emit([k])

    def _choose_selected(self):
        keys = self._selected_keys()
        if keys:
            self._emit(keys)

    def _emit(self, keys: list[str]):
        self._timer.stop()
        self.close()
        self.picked.emit(keys)

    def eventFilter(self, obj, e):
        # Dans la recherche : ↑ / ↓ parcourent la liste, Entrée choisit
        if obj is self.search and e.type() == QEvent.KeyPress:
            if e.key() in (Qt.Key_Down, Qt.Key_Up, Qt.Key_PageDown, Qt.Key_PageUp):
                self.tree.setFocus()
                QGuiApplication.sendEvent(self.tree, e)
                self.search.setFocus()
                return True
            if e.key() in (Qt.Key_Return, Qt.Key_Enter):
                self._choose_selected()
                return True
        return super().eventFilter(obj, e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._choose_selected()
            return
        super().keyPressEvent(e)

    def popup_at(self, anchor):
        # Sous le bouton (ou au-dessus s'il n'y a pas la place), dans l'écran
        at = anchor.mapToGlobal(QPoint(0, anchor.height() + 2))
        scr = QGuiApplication.screenAt(at) or QGuiApplication.primaryScreen()
        if scr is not None:
            av = scr.availableGeometry()
            if at.y() + self.height() > av.bottom():
                at.setY(anchor.mapToGlobal(QPoint(0, 0)).y() - self.height() - 2)
            at.setX(max(av.left(), min(at.x(), av.right() - self.width())))
            at.setY(max(av.top(), min(at.y(), av.bottom() - self.height())))
        self.move(at)
        self.show()
        self.search.setFocus()
