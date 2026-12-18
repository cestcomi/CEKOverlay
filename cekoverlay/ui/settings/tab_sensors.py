# Onglet Capteurs : tableau des capteurs, favoris et noms (l'affichage d'un capteur se règle dans ses blocs)

import html
import re

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QActionGroup, QColor, QFont, QFontMetricsF
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from cekoverlay.blocks import (
    CUSTOM_NAME_MAX,
    clean_display,
    item_keys,
    new_slot_key,
    resolve_display,
    slot_from_placement,
    slot_kind_for_unit,
)
from cekoverlay.config import clean_sensors_filter, other_overlays_using, sources_off
from cekoverlay.sources.base import SENSOR_SOURCES, source_name, split_sensor_key
from cekoverlay.texts import _T, format_value, tr, translate_unit
from cekoverlay.ui.panels import SOURCE_OFF_COLOR
from cekoverlay.ui.settings.base import SYSTEM_TAB_INDEX
from cekoverlay.ui.theme import (
    ACTIVE_TEXT_COLOR,
    FIT_OVER_COLOR,
    INFO_TEXT_COLOR,
    INFO_TEXT_PT,
    MENU_STYLE,
    MUTED_TEXT_COLOR,
    PLACED_TEXT_COLOR,
)
from cekoverlay.ui.widgets import (
    COL_CUSTOM_NAME,
    COL_FAV,
    COL_HANDLE,
    COL_LIVE,
    COL_SENSOR,
    COL_SOURCE,
    SENSOR_COL_COUNT,
    DraggableSensorTable,
    DragHandleWidget,
    FilterHeader,
    WidthGrip,
    WrapLabel,
    ask_confirm,
)

# Après une source cochée : la liste regarde de nouveau si ses capteurs sont arrivés (toutes les 1,5 s, 4 fois ;
# une passe tombée pendant une saisie dans le tableau ne compte pas, 10 passes au plus en tout)
LIVE_VALUES_MS = 1000                   # colonne « Valeur en direct » : relue chaque seconde
SOURCES_LATE_MS = 1500
SOURCES_LATE_TRIES = 4
SOURCES_LATE_MAX_TICKS = 10
SENSOR_OFF_ROW_COLOR = MUTED_TEXT_COLOR  # nom et source d'un favori dont la source est décochée


SENSOR_ROW_PAD = 14          # marges et bordure d'un champ nom, plus la grille
# Largeurs des colonnes Capteur et Nom personnalisé : celle de leur contenu, entre ces bornes
SENSOR_COL_MAX_W = 420
CUSTOM_NAME_COL_MIN_W = 160
CUSTOM_NAME_COL_MAX_W = 320
SENSORS_HINT_MIN_W = 220     # explication à droite du tableau
SENSORS_EXTRA_MAX_W = 4000   # largeur ajoutée au tableau par sa poignée, au plus
SENSORS_EXTRA_KEY = "sensors_extra_w"     # largeur ajoutée retenue (ui_state)
FILTER_SEP_COLOR = "#3A4356"
# Infobulle de base du capteur (appareil — nom), à laquelle s'ajoute « Placé dans : … »
SENSOR_TIP_ROLE = Qt.UserRole + 1


def sensor_value_text(value: float, decimals=None) -> str:
    # Valeur live comme sur l'overlay (décimales automatiques : elles se règlent dans chaque bloc)
    return format_value(value, decimals)


def hint_paragraphs(text: str) -> str:
    # Une phrase par ligne : un paragraphe après chaque point
    sentences = [p.strip() for p in re.split(r"(?<=\.)\s+", text) if p.strip()]
    return "".join(f"<p style='margin: 0 0 10px 0;'>{html.escape(p, quote=False)}</p>" for p in sentences)


class SensorsTabMixin:
    # Méthodes de SettingsDialog (self = la fenêtre des réglages), réunies par onglet

    def _build_sensors_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Filtres par colonne (entonnoirs des titres Favori, Capteur, Source, Nom personnalisé) :
        # texte, favoris, sources cachées, noms personnalisés ou d'origine
        self._sensor_filter = {"text": "", **clean_sensors_filter(self.config.get("sensors_filter"))}
        self._filter_menu = None
        # Colonne « Valeur en direct » : les lignes visibles suivent la lecture de l'overlay, une fois par seconde
        live_timer = QTimer(tab)
        live_timer.setInterval(LIVE_VALUES_MS)
        live_timer.timeout.connect(self._refresh_live_values)
        live_timer.start()
        self._filter_timer = QTimer(tab)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(200)
        self._filter_timer.timeout.connect(self._populate_sensors_table)

        # Aucune source cochée : la liste est vide, les sources se cochent dans l'onglet Système
        self.sensors_no_source_note = WrapLabel(
            html.escape(tr("hint_no_source_sensors"), quote=False)
            + f" <a href='system' style='color: {PLACED_TEXT_COLOR};'>"
            f"{html.escape(tr('link_system_tab'), quote=False)}</a>")
        self.sensors_no_source_note.setTextFormat(Qt.RichText)
        self.sensors_no_source_note.setStyleSheet(
            f"color: {FIT_OVER_COLOR}; background: transparent; font-weight: bold;")
        self.sensors_no_source_note.linkActivated.connect(lambda _l: self.tabs.setCurrentIndex(SYSTEM_TAB_INDEX))
        layout.addWidget(self.sensors_no_source_note)
        self._show_no_source_notes()

        self.sensors_table = DraggableSensorTable(0, SENSOR_COL_COUNT)
        fheader = FilterHeader(self.sensors_table)
        fheader.filter_cols = {COL_FAV, COL_SENSOR, COL_SOURCE, COL_CUSTOM_NAME}
        fheader.filter_clicked.connect(self._open_sensor_filter)
        self.sensors_table.setHorizontalHeader(fheader)
        self.sensors_table.type_to_filter = self._type_to_filter
        self.sensors_table.setHorizontalHeaderLabels([
            "",
            tr("col_show"),
            tr("col_sensor"),
            tr("col_source"),
            tr("col_custom_name"),
            tr("col_live"),
        ])
        self.sensors_table.setAlternatingRowColors(True)
        self.sensors_table.verticalHeader().setVisible(False)
        self.sensors_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.sensors_table.setSelectionMode(QTableWidget.SingleSelection)
        self.sensors_table.row_moved.connect(self._on_table_row_dragged)
        for c in fheader.filter_cols:
            self.sensors_table.horizontalHeaderItem(c).setToolTip(tr("tip_filter_col"))
        header = self.sensors_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Fixed)       # largeurs calculées par _fit_sensor_columns
        header.setStretchLastSection(False)
        self.sensors_table.fit_columns = self._fit_sensor_columns
        # Le tableau a la largeur de ses colonnes ; l'explication est à sa droite, une phrase par ligne
        self.sensors_hint = QLabel(hint_paragraphs(tr("hint_sensors_blocks")))
        self.sensors_hint.setTextFormat(Qt.RichText)
        self.sensors_hint.setWordWrap(True)
        self.sensors_hint.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.sensors_hint.setMinimumWidth(SENSORS_HINT_MIN_W)
        self.sensors_hint.setStyleSheet(
            f"color: {INFO_TEXT_COLOR}; font-size: {INFO_TEXT_PT}pt; background: transparent; padding: 4px 0 0 8px;")
        # « N capteurs sur M (…) » et le bouton « Effacer les filtres » : sous l'explication, après un trait,
        # seulement quand un filtre cache des capteurs
        self.sensor_filter_sep = QFrame()
        self.sensor_filter_sep.setFrameShape(QFrame.HLine)
        self.sensor_filter_sep.setFixedHeight(1)
        self.sensor_filter_sep.setStyleSheet(f"background-color: {FILTER_SEP_COLOR}; border: none;")
        self.sensor_filter_sep.setVisible(False)
        self.sensor_filter_status = QLabel()
        self.sensor_filter_status.setWordWrap(True)
        self.sensor_filter_status.setStyleSheet(
            f"color: {INFO_TEXT_COLOR}; font-size: {INFO_TEXT_PT}pt; background: transparent; padding: 0 0 0 8px;")
        self.sensor_filter_status.setVisible(False)
        self.btn_clear_filters = QPushButton(tr("filter_clear"))
        self.btn_clear_filters.clicked.connect(self._clear_sensor_filters)
        self.btn_clear_filters.setVisible(False)
        clear_row = QHBoxLayout()
        clear_row.setContentsMargins(8, 0, 0, 0)
        clear_row.addWidget(self.btn_clear_filters)
        clear_row.addStretch(1)
        side = QWidget()
        side.setMinimumWidth(SENSORS_HINT_MIN_W)
        side_col = QVBoxLayout(side)
        side_col.setContentsMargins(0, 0, 0, 0)
        side_col.setSpacing(10)
        side_col.addWidget(self.sensors_hint)
        side_col.addWidget(self.sensor_filter_sep)
        side_col.addWidget(self.sensor_filter_status)
        side_col.addLayout(clear_row)
        side_col.addStretch(1)
        self.sensors_side = side
        # Poignée entre le tableau et l'explication : la largeur en plus va aux colonnes Capteur et Nom personnalisé
        self.sensors_grip = WidthGrip()
        self.sensors_grip.setToolTip(tr("tip_sensors_grip"))
        self.sensors_grip.moved.connect(self._on_sensors_grip_moved)
        self.sensors_grip.released.connect(self._on_sensors_grip_released)
        self.sensors_grip.reset.connect(self._on_sensors_grip_reset)
        self._sensors_extra_w = self._saved_sensors_extra()
        self._sensors_extra_start = None
        table_row = QHBoxLayout()
        table_row.setSpacing(0)
        table_row.addWidget(self.sensors_table)
        table_row.addSpacing(4)
        table_row.addWidget(self.sensors_grip)
        table_row.addWidget(side, 1)
        layout.addLayout(table_row, 1)

        self._populate_sensors_table()
        return tab

    def _show_no_source_notes(self):
        # « Aucune source cochée » : dans les onglets Capteurs et Système, tant qu'aucune case n'est cochée
        cfg = self._sources_from_ctrl()
        none = not any(cfg.get(sid) for sid in SENSOR_SOURCES)
        for name in ("no_source_note", "sensors_no_source_note"):
            lbl = getattr(self, name)
            if lbl is not None:
                lbl.setVisible(none)

    def _mirror_source(self, sid: str, on: bool):
        # Case d'une source cochée / décochée dans l'onglet Système (la seule) : la liste des capteurs
        # est refaite une fois l'overlay passé aux nouvelles sources
        self._show_no_source_notes()
        t = self._sources_reload_timer
        if t is None:
            t = self._sources_reload_timer = QTimer(self)
            t.setSingleShot(True)
            t.setInterval(150)
            t.timeout.connect(self._reload_sensor_sources)
        t.start()

    def _reload_sensor_sources(self):
        if self.sensors_table is None:
            return
        self._flush_live()                  # les sources choisies sont envoyées à l'overlay, qui les lit aussitôt
        host = self._host()
        if host is not None:
            self.available_sensors = host.latest_sensors
        self._populate_sensors_table()
        # Une source qu'on vient de cocher n'a souvent encore rien envoyé (LibreHardwareMonitor et
        # Windows lisent en arrière-plan, HWiNFO publie toutes les secondes) : la liste regarde de nouveau
        # quelques fois, et se refait dès que de nouveaux capteurs sont arrivés
        lt = self._sources_late_timer
        if lt is None:
            lt = self._sources_late_timer = QTimer(self)
            lt.setSingleShot(True)
            lt.setInterval(SOURCES_LATE_MS)
            lt.timeout.connect(self._late_sensor_sources)
        self._sources_late_left = SOURCES_LATE_TRIES
        self._sources_late_ticks = SOURCES_LATE_MAX_TICKS
        lt.start()

    def _refresh_live_values(self):
        t = self.sensors_table
        host = self._host()
        if t is None or host is None or self.tabs.currentIndex() != 0 or not t.isVisible() or t.rowCount() == 0:
            return
        live = host.latest_sensors or {}
        off = sources_off(self._sources_from_ctrl())
        first = max(0, t.rowAt(0))
        last = t.rowAt(t.viewport().height() - 1)
        last = t.rowCount() - 1 if last < 0 else last
        for r in range(first, last + 1):
            cell, val = t.item(r, COL_SENSOR), t.item(r, COL_LIVE)
            if cell is None or val is None:
                continue
            k = cell.data(Qt.UserRole)
            reading = live.get(k)
            if reading is None or (reading.get("source") or split_sensor_key(k)[0]) in off:
                continue                # capteur absent ou source décochée : « — » ou « OFF » restent
            text = f"{sensor_value_text(reading['value'])} {translate_unit(reading['unit'])}".strip()
            if val.text() != text:
                val.setText(text)

    def _sensor_table_editing(self):
        # Champ du tableau des capteurs (nom, filtre de colonne) en cours de saisie, sinon None.
        # Le champ qui a le curseur dans la fenêtre des réglages (valable même quand elle n'est pas
        # active : on est passé à une autre application), ou celui du menu d'un filtre (fenêtre à part).
        # Seulement s'il a été modifié (un curseur laissé dans un champ ne bloque pas la liste ;
        # la saisie finie, Entrée ou champ quitté, le remet à « non modifié ») ; tableau détruit : None
        t = self.sensors_table
        if t is None:
            return None
        try:
            for fw in (t.window().focusWidget(), QApplication.focusWidget()):
                if isinstance(fw, QLineEdit) and fw.isModified() and t.isAncestorOf(fw):
                    return fw
        except RuntimeError:
            return None
        return None

    def _hook_sensor_edit_done(self, edit: QLineEdit):
        # Saisie validée (Entrée) ou champ quitté : le champ n'est plus « en cours de saisie ». Branché dès la
        # création du champ : sinon une saisie validée par Entrée garderait la liste figée jusqu'à ce qu'on le quitte
        if not edit.property("cekLateHook"):
            edit.setProperty("cekLateHook", True)
            edit.editingFinished.connect(self._after_sensor_edit)

    def _after_sensor_edit(self):
        # Saisie finie dans un champ du tableau : la liste peut de nouveau se refaire (passe repoussée rattrapée)
        fw = self.sender()
        try:
            if isinstance(fw, QLineEdit):
                fw.setModified(False)
        except RuntimeError:
            return
        t = self._sources_late_timer
        if t is not None and not t.isActive() and self._sources_late_pending:
            QTimer.singleShot(0, self._late_sensor_sources)

    def _late_sensor_sources(self):
        if self.sensors_table is None:
            return
        host = self._host()
        editing = self._sensor_table_editing()
        if editing is not None:
            self._hook_sensor_edit_done(editing)
        # Une passe repoussée reste à faire tant que la saisie n'est pas finie (rattrapée par _after_sensor_edit)
        self._sources_late_pending = editing is not None
        if host is not None and self.tabs.currentIndex() == 0 and not editing:
            # Ailleurs, l'onglet Capteurs refera sa liste en s'ouvrant (_on_tab_changed) ; pendant une saisie dans
            # le tableau (nom, filtre), elle n'est pas refaite : le curseur ne saute pas, et la passe est
            # repoussée
            if set(host.latest_sensors or {}) != set(self.available_sensors or {}):
                self.available_sensors = host.latest_sensors
                self._populate_sensors_table()
        if not editing:
            self._sources_late_left = self._sources_late_left - 1
        self._sources_late_ticks = self._sources_late_ticks - 1
        if self._sources_late_left > 0 and self._sources_late_ticks > 0:
            self._sources_late_timer.start()

    def _init_ordered_keys(self):
        self._ordered_keys = []
        seen: set[str] = set()
        for item in self.config.get("selected_sensors", []):
            k = item.get("key")
            if k and k not in seen:
                self._ordered_keys.append(k)
                seen.add(k)
        for k in self.available_sensors.keys():
            if k not in seen:
                self._ordered_keys.append(k)
                seen.add(k)

    def _sync_selected_sensors_order(self):
        by_key = {it.get("key"): it for it in self.config.get("selected_sensors", [])}
        reordered = []
        for k in self._ordered_keys:
            if k in by_key:
                reordered.append(by_key[k])
        self.config["selected_sensors"] = reordered

    def _on_table_row_dragged(self, src_row: int, dst_row: int):
        if src_row == dst_row or src_row < 0 or dst_row < 0:
            return
        if src_row >= self.sensors_table.rowCount() or dst_row >= self.sensors_table.rowCount():
            return

        self._harvest_sensors_from_table()
        src_item = self.sensors_table.item(src_row, COL_SENSOR)
        dst_item = self.sensors_table.item(dst_row, COL_SENSOR)
        if not src_item or not dst_item:
            return

        src_key = src_item.data(Qt.UserRole)
        dst_key = dst_item.data(Qt.UserRole)
        if src_key not in self._ordered_keys or dst_key not in self._ordered_keys:
            return

        self._ordered_keys.remove(src_key)
        new_dst_idx = self._ordered_keys.index(dst_key)
        if src_row < dst_row:
            new_dst_idx += 1
        self._ordered_keys.insert(new_dst_idx, src_key)

        self._sync_selected_sensors_order()
        self._populate_sensors_table()
        self.sensors_table.selectRow(dst_row)
        self.sensors_table.setCurrentCell(dst_row, COL_SENSOR)
        new_item = self.sensors_table.item(dst_row, COL_SENSOR)
        if new_item:
            self.sensors_table.scrollToItem(new_item)

    # -- filtres par colonne
    def _set_sensor_filter(self, **changes):
        # Le texte attend 200 ms (frappe) ; Favori et Source s'appliquent tout de suite. Favori et sources
        # cachées sont gardés dans la config (rouverts tels quels)
        self._sensor_filter.update(changes)
        self.config["sensors_filter"] = clean_sensors_filter(self._sensor_filter)
        if set(changes) == {"text"}:
            self._filter_timer.start()
        else:
            self._populate_sensors_table()

    def _clear_sensor_filters(self, *_args):
        self._filter_timer.stop()
        self._set_sensor_filter(text="", fav="all", hide=[], name="all")

    def _toggle_source_filter(self, source: str, shown: bool):
        hide = [s for s in self._sensor_filter["hide"] if s != source] + ([] if shown else [source])
        self._set_sensor_filter(hide=hide)

    def _type_to_filter(self, text: str):
        self._open_sensor_filter(COL_SENSOR, self._sensor_filter["text"] + text)

    def _open_sensor_filter(self, col: int, text: str | None = None):
        # Menu du filtre sous le titre de la colonne : champ de texte (Capteur), sources (Source),
        # tous / favoris / non favoris (Favori), tous / personnalisés / d'origine (Nom personnalisé)
        t = self.sensors_table
        menu = QMenu(t)
        menu.setStyleSheet(MENU_STYLE)
        menu.setToolTipsVisible(True)       # infobulles des sources
        menu.setAttribute(Qt.WA_DeleteOnClose)
        self._filter_menu = menu
        if col == COL_SENSOR:
            box = QWidget()
            lay = QHBoxLayout(box)
            lay.setContentsMargins(8, 6, 8, 6)
            edit = QLineEdit()
            edit.setPlaceholderText(tr("ph_filter"))
            edit.setClearButtonEnabled(True)
            edit.setMinimumWidth(300)
            edit.setText(self._sensor_filter["text"] if text is None else text)
            edit.textChanged.connect(lambda s: self._set_sensor_filter(text=s))
            edit.returnPressed.connect(menu.close)
            lay.addWidget(edit)
            wa = QWidgetAction(menu)
            wa.setDefaultWidget(box)
            menu.addAction(wa)
            menu.filter_edit = edit
            if text is not None and text != self._sensor_filter["text"]:
                self._set_sensor_filter(text=text)
            QTimer.singleShot(0, lambda: (edit.setFocus(), edit.end(False)))
        elif col == COL_SOURCE:
            for src in SENSOR_SOURCES:
                act = menu.addAction(source_name(src))
                act.setCheckable(True)
                act.setChecked(src not in self._sensor_filter["hide"])
                act.setToolTip(tr("tip_source_" + src) if ("tip_source_" + src) in _T else source_name(src))
                act.toggled.connect(lambda on, s=src: self._toggle_source_filter(s, on))
            menu.addSeparator()
            menu.addAction(tr("filter_all_sources"), lambda: self._set_sensor_filter(hide=[]))
        elif col == COL_FAV:
            group = QActionGroup(menu)
            for value, key in (("all", "filter_fav_all"), ("fav", "filter_fav_only"), ("nonfav", "filter_nonfav_only")):
                act = menu.addAction(tr(key))
                act.setCheckable(True)
                act.setChecked(self._sensor_filter["fav"] == value)
                act.setData(value)
                group.addAction(act)
                act.triggered.connect(lambda _c=False, v=value: self._set_sensor_filter(fav=v))
        elif col == COL_CUSTOM_NAME:
            group = QActionGroup(menu)
            for value, key in (("all", "filter_name_all"), ("custom", "filter_name_custom"),
                               ("source", "filter_name_source")):
                act = menu.addAction(tr(key))
                act.setCheckable(True)
                act.setChecked(self._sensor_filter["name"] == value)
                act.setData(value)
                group.addAction(act)
                act.triggered.connect(lambda _c=False, v=value: self._set_sensor_filter(name=v))
        else:
            menu.deleteLater()
            self._filter_menu = None
            return
        hdr = t.horizontalHeader()
        x = hdr.sectionViewportPosition(col)
        menu.popup(hdr.mapToGlobal(QPoint(max(0, x), hdr.height())))

    def _sync_filter_status(self, shown: int, total: int):
        f = self._sensor_filter
        hdr = self.sensors_table.horizontalHeader()
        active = set()
        if f["fav"] != "all":
            active.add(COL_FAV)
        if f["text"].strip():
            active.add(COL_SENSOR)
        if f["hide"]:
            active.add(COL_SOURCE)
        if f["name"] != "all":
            active.add(COL_CUSTOM_NAME)
        if isinstance(hdr, FilterHeader) and hdr.active_cols != active:
            hdr.active_cols = active
            hdr.viewport().update()
        lbl = self.sensor_filter_status
        if lbl is None:
            return
        sep = self.sensor_filter_sep
        if sep is not None:
            sep.setVisible(bool(active))
        if self.btn_clear_filters is not None:
            self.btn_clear_filters.setVisible(bool(active))
        if not active:
            lbl.setVisible(False)
            return
        what = []
        if f["fav"] != "all":
            what.append(tr("filter_fav_only" if f["fav"] == "fav" else "filter_nonfav_only"))
        if f["hide"]:
            what.append(", ".join(source_name(s) for s in SENSOR_SOURCES if s not in f["hide"])
                        or tr("filter_no_source"))
        if f["name"] != "all":
            what.append(tr("filter_name_custom" if f["name"] == "custom" else "filter_name_source"))
        if f["text"].strip():
            what.append(tr("filter_text", text=f["text"].strip()))
        lbl.setText(tr("filter_status", shown=shown, total=total) + f" ({' · '.join(what)})")
        lbl.setVisible(True)

    def _fit_sensor_rows(self):
        # Lignes au moins aussi hautes que les champs du nom (avec un texte agrandi dans Windows, le bas des
        # lettres serait coupé)
        t = self.sensors_table
        probe = t.cellWidget(0, COL_CUSTOM_NAME) if t.rowCount() else None
        if probe is None:
            return
        probe.ensurePolished()
        vh = t.verticalHeader()
        # Hauteur du texte + marges et bordure du style des champs (padding 5 px, bordure 1 px) + la grille
        need = max(probe.sizeHint().height(), probe.fontMetrics().height() + SENSOR_ROW_PAD)
        if need > vh.defaultSectionSize():
            vh.setDefaultSectionSize(need)
            for r in range(t.rowCount()):
                t.setRowHeight(r, need)

    def _populate_sensors_table(self):
        self._harvest_sensors_from_table()

        flt = self._sensor_filter
        filter_txt = flt["text"].strip().lower()
        fav_mode = flt["fav"]
        hidden_sources = set(flt["hide"])
        name_mode = flt["name"]
        off_sources = sources_off(self._sources_from_ctrl())
        saved_list = list(self.config["selected_sensors"])
        saved_map = {item["key"]: item for item in saved_list if item.get("key")}

        # Les capteurs apparus depuis l'ouverture s'ajoutent à la fin de _ordered_keys
        known = set(self._ordered_keys)
        for k in self.available_sensors.keys():
            if k not in known:
                self._ordered_keys.append(k)
                known.add(k)

        rows = []
        total = 0
        for k in self._ordered_keys:
            saved = saved_map.get(k)
            live = self.available_sensors.get(k)
            if saved is None and live is None:
                continue                # capteur d'une source décochée ou disparue, jamais enregistré
            total += 1
            is_checked = bool(saved and saved.get("enabled", True))

            if (fav_mode == "fav" and not is_checked) or (fav_mode == "nonfav" and is_checked):
                continue
            src = (live or {}).get("source") or split_sensor_key(k)[0]
            if src in hidden_sources:
                continue

            hw_name = (live["name"] if live else "") or (saved.get("hw_name") if saved else None) or k
            custom_name = (saved.get("custom_name") if saved else None) or hw_name
            # Unité de la source, dans la langue choisie
            unit = translate_unit(live["unit"]) if live else ""

            device = (live or {}).get("device") or ""
            haystack = f"{hw_name} {custom_name} {unit} {device}".lower()
            if filter_txt and filter_txt not in haystack:
                continue
            # Nom personnalisé (en jaune pâle dans la liste)
            name_custom = self.is_custom_name(custom_name, hw_name)
            if (name_mode == "custom" and not name_custom) or (name_mode == "source" and name_custom):
                continue

            if src in off_sources:
                val_str = tr("value_off")       # favori d'une source décochée
            else:
                val_str = f"{sensor_value_text(live['value'])} {unit}".strip() if live is not None else "—"

            rows.append((k, is_checked, hw_name, custom_name, val_str, src, device))

        self.sensors_table.setRowCount(len(rows))
        for row_idx, (k, checked, hw_name, custom_name, val_str, src, device) in enumerate(rows):
            handle_w = DragHandleWidget(row_idx, self.sensors_table)
            self.sensors_table.setCellWidget(row_idx, COL_HANDLE, handle_w)

            cb = QCheckBox()
            cb.setChecked(checked)
            # Décocher un favori placé dans des blocs : on demande confirmation (il quittera ces blocs)
            cb.toggled.connect(lambda on, key=k, box=cb: self._on_favorite_toggled(key, on, box))
            cb_container = QWidget()
            cb_lay = QHBoxLayout(cb_container)
            cb_lay.addWidget(cb)
            cb_lay.setAlignment(Qt.AlignCenter)
            cb_lay.setContentsMargins(0, 0, 0, 0)
            self.sensors_table.setCellWidget(row_idx, COL_FAV, cb_container)

            item_hw = QTableWidgetItem(hw_name)
            item_hw.setData(Qt.UserRole, k)
            item_hw.setFlags(item_hw.flags() & ~Qt.ItemIsEditable)
            # Infobulle : l'appareil (« GPU [#0]: NVIDIA … »), pour distinguer deux capteurs de même nom, puis les
            # blocs où il est placé (_refresh_placed_tips)
            item_hw.setData(SENSOR_TIP_ROLE, f"{device} — {hw_name}" if device else hw_name)
            self.sensors_table.setItem(row_idx, COL_SENSOR, item_hw)

            item_src = QTableWidgetItem(source_name(src))
            item_src.setFlags(item_src.flags() & ~Qt.ItemIsEditable)
            item_src.setToolTip(tr("tip_source_" + src) if ("tip_source_" + src) in _T else source_name(src))
            self.sensors_table.setItem(row_idx, COL_SOURCE, item_src)

            edit_name = QLineEdit(custom_name)
            edit_name.setMaxLength(self._name_max_len(custom_name, hw_name))
            edit_name.textEdited.connect(
                lambda t, e=edit_name, hw=hw_name: e.setMaxLength(self._name_max_len(t, hw)))
            # Nom personnalisé (différent du nom de la source) : en jaune pâle ; même nom ou champ vide : couleur
            # normale
            edit_name.textChanged.connect(lambda _t, e=edit_name, hw=hw_name: self._style_custom_name(e, hw))
            self._style_custom_name(edit_name, hw_name)
            edit_name.setPlaceholderText(hw_name)
            edit_name.editingFinished.connect(lambda e=edit_name, hw=hw_name: self._restore_empty_name(e, hw))
            self._hook_sensor_edit_done(edit_name)
            self.sensors_table.setCellWidget(row_idx, COL_CUSTOM_NAME, edit_name)

            item_val = QTableWidgetItem(val_str)
            item_val.setFlags(item_val.flags() & ~Qt.ItemIsEditable)
            if src in off_sources:
                # Source décochée : « OFF » en rouge éteint, nom et source en gris
                item_val.setForeground(QColor(SOURCE_OFF_COLOR))
                item_val.setToolTip(tr("tip_value_off", name=source_name(src)))
                for it in (item_hw, item_src):
                    it.setForeground(QColor(SENSOR_OFF_ROW_COLOR))
            self.sensors_table.setItem(row_idx, COL_LIVE, item_val)

        self._refresh_placed_tips()
        self._fit_sensor_columns()
        self._fit_sensor_rows()
        self._sync_filter_status(len(rows), total)

        # Nouvelles lignes : branchées sur l'application immédiate ; un déplacement de ligne s'applique aussi
        if self._live_timer is not None:
            self._hook_changes(self.sensors_table)
            self._schedule_live_apply(0)

    @staticmethod
    def is_custom_name(text: str, hw_name: str) -> bool:
        t = (text or "").strip()
        return bool(t) and t != (hw_name or "")

    @classmethod
    def _name_max_len(cls, text: str, hw_name: str) -> int:
        # Un nom tapé : CUSTOM_NAME_MAX caractères au plus ; le nom de la source, souvent plus long, reste entier
        if cls.is_custom_name(text, hw_name):
            return CUSTOM_NAME_MAX
        return max(CUSTOM_NAME_MAX, len(hw_name or ""))

    @classmethod
    def _restore_empty_name(cls, edit: QLineEdit, hw_name: str):
        # Case du nom vidée : le nom de la source y revient (en quittant la case ou avec Entrée)
        if not edit.text().strip() and hw_name:
            edit.setMaxLength(cls._name_max_len(hw_name, hw_name))
            edit.setText(hw_name)

    def _style_custom_name(self, edit: QLineEdit, hw_name: str):
        edit.setStyleSheet(f"color: {ACTIVE_TEXT_COLOR};" if self.is_custom_name(edit.text(), hw_name) else "")

    def _fit_sensor_columns(self):
        # Chaque colonne prend la largeur de son contenu, jamais moins que son titre (Capteur et Nom
        # personnalisé entre des bornes) ; le tableau a juste la largeur de ses colonnes, l'explication prend le reste
        t = self.sensors_table
        if t is None:
            return
        f = QFont(t.horizontalHeader().font())
        f.setBold(True)
        fm = QFontMetricsF(f)
        fmc = QFontMetricsF(t.font())

        hdr = t.horizontalHeader()
        filter_cols = hdr.filter_cols if isinstance(hdr, FilterHeader) else set()

        def title_w(c):
            # Titre + marges, + la place de l'entonnoir dans les colonnes filtrables
            it = t.horizontalHeaderItem(c)
            return (int(fm.horizontalAdvance(it.text() if it else "")) + 24
                    + (FilterHeader.ICON_W if c in filter_cols else 0))

        def text_w(texts):
            return int(max((fmc.horizontalAdvance(x) for x in texts), default=0))

        widths = {COL_HANDLE: max(30, hdr.minimumSectionSize())}
        for c in (COL_FAV, COL_SOURCE, COL_LIVE):
            widths[c] = max(title_w(c), t.sizeHintForColumn(c) + 6)
        names = [t.item(r, COL_SENSOR).text() for r in range(t.rowCount()) if t.item(r, COL_SENSOR)]
        widths[COL_SENSOR] = max(title_w(COL_SENSOR), min(SENSOR_COL_MAX_W, text_w(names) + 24))
        customs = []
        for r in range(t.rowCount()):
            e = t.cellWidget(r, COL_CUSTOM_NAME)
            if isinstance(e, QLineEdit):
                customs += [e.text(), e.placeholderText()]
        widths[COL_CUSTOM_NAME] = max(title_w(COL_CUSTOM_NAME), CUSTOM_NAME_COL_MIN_W,
                                      min(CUSTOM_NAME_COL_MAX_W, text_w(customs) + 30))
        self._sensors_auto_w = sum(widths.values()) + t.verticalScrollBar().sizeHint().width() + 2 * t.frameWidth() + 2
        extra = min(self._sensors_extra_w, self._sensors_extra_room())
        if extra > 0:
            # D'abord aux noms de capteurs coupés, le reste au nom personnalisé
            to_sensor = min(extra, max(0, text_w(names) + 24 - widths[COL_SENSOR]))
            widths[COL_SENSOR] += to_sensor
            widths[COL_CUSTOM_NAME] += extra - to_sensor
        for c, wd in widths.items():
            if t.columnWidth(c) != wd:
                t.setColumnWidth(c, wd)
        total = sum(widths.values()) + t.verticalScrollBar().sizeHint().width() + 2 * t.frameWidth() + 2
        if t.width() != total:
            t.setFixedWidth(total)

    def _saved_sensors_extra(self) -> int:
        v = self._ui_get(SENSORS_EXTRA_KEY, 0)
        return v if type(v) is int and 0 < v <= SENSORS_EXTRA_MAX_W else 0

    def _sensors_extra_room(self) -> int:
        # Largeur qu'on peut encore donner au tableau : l'explication garde sa largeur minimale. Onglet pas encore
        # mis en page : pas de borne (elle sera prise au premier redimensionnement du tableau)
        side, grip = self.sensors_side, self.sensors_grip
        if side is None or grip is None or not side.isVisible():
            return SENSORS_EXTRA_MAX_W
        t = self.sensors_table
        auto_w = t.width() if self._sensors_auto_w is None else self._sensors_auto_w
        free = side.width() - SENSORS_HINT_MIN_W + (t.width() - auto_w)
        return max(0, min(SENSORS_EXTRA_MAX_W, free))

    def _on_sensors_grip_moved(self, dx: int):
        if self._sensors_extra_start is None:
            # Départ du geste : la largeur réellement ajoutée (bornée par la place), pas celle retenue
            self._sensors_extra_start = self.sensors_table.width() - (
                self.sensors_table.width() if self._sensors_auto_w is None else self._sensors_auto_w)
            self._sensors_room_start = self._sensors_extra_room()
        room = self._sensors_room_start
        self._sensors_extra_w = max(0, min(room, self._sensors_extra_start + dx))
        self._fit_sensor_columns()

    def _on_sensors_grip_released(self):
        self._sensors_extra_start = None
        self._remember_sensors_extra()

    def _on_sensors_grip_reset(self):
        self._sensors_extra_start = None
        self._sensors_extra_w = 0
        self._fit_sensor_columns()
        self._remember_sensors_extra()

    def _remember_sensors_extra(self):
        # Largeur retenue d'une ouverture des réglages à l'autre ; 0 = largeur automatique
        if self._sensors_extra_w > 0:
            self._ui_set(SENSORS_EXTRA_KEY, int(self._sensors_extra_w))
        else:
            self._ui_state().pop(SENSORS_EXTRA_KEY, None)

    def _refresh_placed_tips(self):
        # Infobulle du capteur : appareil et nom, puis les blocs
        # (et jauges) où il est affiché, ou « Placé nulle part » ; puis les autres overlays du profil
        table = self.sensors_table
        if table is None:
            return
        others = other_overlays_using(self.config)
        for r in range(table.rowCount()):
            it = table.item(r, COL_SENSOR)
            if it is None:
                continue
            key = it.data(Qt.UserRole)
            where = self._placements(key)
            placed = tr("tip_placed_in", where=", ".join(where)) if where else tr("tip_placed_nowhere")
            if others.get(key):
                placed += "\n" + tr("tip_placed_other_overlays", where=", ".join(others[key]))
            it.setToolTip(f"{it.data(SENSOR_TIP_ROLE) or it.text()}\n{placed}")

    def _on_favorite_toggled(self, key: str, on: bool, box: QCheckBox):
        if on:
            return
        panels = self._panels_using(key)
        placed = self._blocks_using(key) + [self._block_short_name(ob) for ob in panels]
        # Placé dans d'autres overlays du profil : il en sera retiré quand ils seront affichés
        others = other_overlays_using(self.config).get(key, [])
        if not placed and not others:
            return
        name = self._sensor_label(key)
        texts = [tr("dlg_unfav_text", name=name, where=", ".join(placed))] if placed else []
        if others:
            texts.append(tr("dlg_unfav_other_overlays", name=name, where=", ".join(others)))
        # Pendant la question, rien ne s'applique (sinon l'overlay changerait avant la réponse)
        self._live_paused = True
        try:
            ok = ask_confirm(self, tr("dlg_unfav_title"), "\n\n".join(texts), tr("btn_unfav"))
        finally:
            self._live_paused = False
        if ok:
            # Sa place reste, vide : un emplacement, avec son nom pour étiquette et son genre (unité)
            live = self.available_sensors if isinstance(self.available_sensors, dict) else {}
            reading = live.get(key)
            fav = self._sensor_entries_by_key().get(key)
            kind = slot_kind_for_unit((reading or {}).get("unit", ""))
            for ob in self.config.get("blocks") or []:
                if ob.get("type") != "sensors":
                    continue
                items = ob.get("items", [])
                for i, it in enumerate(items):
                    if it.get("key") == key:
                        items[i] = slot_from_placement(it, new_slot_key(item_keys(ob)),
                                                       resolve_display(it, fav, reading)["name"], kind)
            for ob in panels:
                g = ob[ob["type"]]
                if g.get("key2") == key:
                    g["key2"] = ""              # second capteur d'une jauge : sa place reste vide
                    g["hw_name2"] = ""
                if g.get("key") != key:
                    continue
                name = resolve_display(g, fav, reading)["name"]
                d = clean_display(g.get("display"))
                if name and not d.get("name"):
                    d = clean_display(dict(d, name=name))
                g["display"] = d
                g["key"] = ""
                g["hw_name"] = ""
                if kind != "other":
                    g["slot"] = {"kind": kind}
            if self.blocks_list is not None:
                self._refresh_block_items()
                self._refresh_plan()
                _row, cur = self._current_block()
                if cur is not None and cur["type"] in ("gauge", "graph", "linear"):
                    self._load_panel_editor(cur["type"], cur[cur["type"]])
        else:
            box.blockSignals(True)
            box.setChecked(True)            # on garde le favori et sa place
            box.blockSignals(False)
        self._refresh_placed_tips()
        self._schedule_live_apply(0)

    @staticmethod
    def _is_customized(entry: dict) -> bool:
        # Capteur renommé (le nom est le seul réglage d'un favori)
        return bool(entry.get("custom_name"))

    def _harvest_sensors_from_table(self):
        if self.sensors_table.rowCount() == 0:
            return
        existing_map = {
            item["key"]: item
            for item in self.config["selected_sensors"]
            if item.get("key")
        }

        # Entrées à conserver. Un capteur décoché garde ses réglages (nom)
        # s'il avait déjà été enregistré ou personnalisé : il est juste marqué "enabled: False".
        kept: dict[str, dict] = {}
        seen_rows: set[str] = set()

        for r in range(self.sensors_table.rowCount()):
            item_hw = self.sensors_table.item(r, COL_SENSOR)
            if not item_hw:
                continue
            key = item_hw.data(Qt.UserRole)
            seen_rows.add(key)

            cb_container = self.sensors_table.cellWidget(r, COL_FAV)
            cb = cb_container.findChild(QCheckBox) if cb_container else None
            checked = cb.isChecked() if cb else True

            hw_name = item_hw.text()
            edit_name = self.sensors_table.cellWidget(r, COL_CUSTOM_NAME)
            custom_name = edit_name.text().strip() if edit_name else hw_name

            entry = dict(existing_map.get(key, {}))
            entry.update({"key": key, "hw_name": hw_name, "enabled": checked})
            # Nom personnalisé : enregistré seulement s'il diffère de celui de la source (absent = il la suit)
            if self.is_custom_name(custom_name, hw_name):
                entry["custom_name"] = custom_name[:CUSTOM_NAME_MAX]
            else:
                entry.pop("custom_name", None)

            if checked or key in existing_map or self._is_customized(entry):
                kept[key] = entry

        final_selected: list[dict] = []
        for k in self._ordered_keys:
            if k in kept:
                final_selected.append(kept[k])
            elif k not in seen_rows and k in existing_map:
                # ligne masquée par le filtre : on garde l'entrée telle quelle
                final_selected.append(existing_map[k])

        self.config["selected_sensors"] = final_selected
