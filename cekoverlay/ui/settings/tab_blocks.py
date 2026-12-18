# Onglet Overlay : liste des blocs (et « Fenêtre et fond »), ajout, titres, plan

import re
import traceback
import unicodedata

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QVBoxLayout, QWidget

from cekoverlay.blocks import (
    BLOCK_ICONS,
    BLOCK_LIMITS,
    BLOCK_NO_TITLE,
    GAUGE_PALETTE,
    GRAPH_PALETTE,
    LINEAR_PALETTE,
    SINGLE_BLOCK_TYPES,
    _number_blocks,
    clean_blocks,
    default_gauge_settings,
    default_graph_settings,
    default_linear_settings,
    default_text_settings,
    forget_user_heights,
    item_keys,
    new_block,
    resolve_display,
    slot_kind_for_unit,
)
from cekoverlay.paths import log_once
from cekoverlay.plan import clean_plan
from cekoverlay.sources.base import source_name, split_sensor_key
from cekoverlay.texts import tr
from cekoverlay.ui.blocks_workspace import BlocksWorkspace
from cekoverlay.ui.sensor_picker import SensorPicker
from cekoverlay.ui.theme import (
    ACTIVE_TEXT_COLOR,
    DARK_DISABLED_TEXT,
    INFO_TEXT_STYLE,
    MENU_STYLE,
    TEXT_COLOR,
)
from cekoverlay.ui.widgets import COL_FAV, COL_SENSOR, _fmt_case

SLOT_SUGGEST_MAX = 12                # capteurs proposés en tête pour un emplacement
GUIDE_RELEASE_MS = 150               # après la fermeture d'une fenêtre du guide : la suivante a pu s'ouvrir


class BlocksTabMixin:
    # Méthodes de SettingsDialog (self = la fenêtre des réglages) : l'onglet Overlay

    def _build_blocks_tab(self, tab=None) -> QWidget:
        tab = tab if tab is not None else QWidget()
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(8)
        # Cette liste reste cachée : c'est le « bloc courant » des éditeurs (ligne -1 = aucun bloc : « Fenêtre et
        # fond ») et elle porte la case Affiché de chaque bloc. La liste visible est celle de l'espace des blocs
        # (BlocksWorkspace.blocks_view).
        self.blocks_list = QListWidget(tab)
        self.blocks_list.hide()
        self.blocks_list.currentRowChanged.connect(self._on_block_selected)
        # « + Ajouter un bloc ▾ » (dans la barre de l'espace des blocs)
        self.block_add_menu = QMenu(tab)
        self.block_add_menu.setStyleSheet(MENU_STYLE)
        self.act_add_sensors = self.block_add_menu.addAction(tr("menu_add_sensors_block"))
        self.act_add_sensors.triggered.connect(lambda: self._on_block_add("sensors"))
        # « Bloc image » juste après le bloc de capteurs dans le menu
        self.act_add_image = self.block_add_menu.addAction(tr("menu_add_image_block"))
        self.act_add_image.triggered.connect(lambda: self._on_block_add("image"))
        self.act_add_text = self.block_add_menu.addAction(tr("menu_add_text_block"))
        self.act_add_text.triggered.connect(lambda: self._on_block_add("text"))
        self.act_add_gauge = self.block_add_menu.addAction(tr("menu_add_gauge_block"))
        self.act_add_gauge.triggered.connect(lambda: self._on_block_add("gauge"))
        self.act_add_linear = self.block_add_menu.addAction(tr("menu_add_linear_block"))
        self.act_add_linear.triggered.connect(lambda: self._on_block_add("linear"))
        self.act_add_graph = self.block_add_menu.addAction(tr("menu_add_graph_block"))
        self.act_add_graph.triggered.connect(lambda: self._on_block_add("graph"))
        # Horloge, date et boutons : un seul de chaque, grisés quand l'overlay les a déjà
        self.block_add_menu.addSeparator()
        self.act_add_clock = self.block_add_menu.addAction(tr("menu_add_clock_block"))
        self.act_add_clock.triggered.connect(lambda: self._on_block_add("clock"))
        self.act_add_date = self.block_add_menu.addAction(tr("menu_add_date_block"))
        self.act_add_date.triggered.connect(lambda: self._on_block_add("date"))
        self.act_add_buttons = self.block_add_menu.addAction(tr("menu_add_buttons_block"))
        self.act_add_buttons.triggered.connect(lambda: self._on_block_add("buttons"))

        keep = self._ws_keep
        # « Fenêtre et fond » : page de l'inspecteur quand aucun bloc n'est choisi
        self.window_page = self._build_window_page()
        # L'espace des blocs : barre d'outils, liste, plan et inspecteur
        self._blocks_updating = False
        # Après Défaire / Tout défaire, les réglages sont reconstruits : l'espace des blocs est gardé (zoom,
        # choix, poignées) et reçoit les nouveaux éditeurs
        self._ws_keep = None
        # Le panneau du bloc choisi (block_inspector.py) se construit dans un porte-panneau déjà rangé dans
        # l'inspecteur, lui-même déjà dans l'onglet : chaque élément n'est mis en forme qu'une fois
        self._panel_holder = QWidget()
        holder_lay = QVBoxLayout(self._panel_holder)
        holder_lay.setContentsMargins(0, 0, 0, 0)
        if keep is not None:
            keep.attach_inspector(self._panel_holder, self.window_page, self.block_add_menu)
            self.blocks_ws = keep
        else:
            self.blocks_ws = BlocksWorkspace(self, self._panel_holder, self.window_page)
        outer.addWidget(self.blocks_ws, 1)
        self._build_block_panel(tab)
        self.blocks_ws.panel = self.block_panel         # sa largeur compte pour l'inspecteur
        self.blocks_ws._hook_pages()
        self.blocks_ws.sync_frame_fields(clean_plan(self.config.get("plan")))
        self.blocks_ws.refresh_overlay_bar()
        self.btn_block_add = self.blocks_ws.btn_add
        self.blocks_ws_ov_card = self.blocks_ws.ov_card

        # Les réglages se rouvrent sur le dernier bloc choisi
        last = self._ui_get("block", "")
        rows = [k for k, b in enumerate(self.config.get("blocks") or []) if last and b.get("id") == last]
        self._refresh_blocks_list(rows[0] if rows else 0)
        return tab

    def _host_has_tray(self) -> bool:
        host = self._host()
        return bool(host is not None and host.tray_available())

    # -- le plan
    def _refresh_plan(self):
        # Le plan suit les changements (blocs ajoutés, masqués, déplacés, Défaire...)
        ws = self.blocks_ws
        if ws is not None and ws.isVisible():
            ws.refresh()

    def _adopt_host_positions(self):
        # L'overlay a posé ou retaillé des blocs (bloc créé, premier lancement, bloc à zoom qui suit son contenu) :
        # le dialogue reprend leurs places et leurs zooms, pour ne pas renvoyer les anciens à la prochaine application
        host = self._host()
        if host is None:
            return
        hosts = {b.get("id"): b for b in host.config.get("blocks") or []}
        changed = False
        for b in self.config.get("blocks") or []:
            hb = hosts.get(b.get("id")) or {}
            hp = hb.get("pos")
            if hp and b.get("pos") != hp:
                b["pos"] = list(hp)
                changed = True
            # Zoom donné par l'overlay
            if "zoom" in hb and b.get("zoom") != hb["zoom"]:
                b["zoom"] = hb["zoom"]
                changed = True
        if changed:
            self._live_sig = self._cfg_sig(self.config)
            self._refresh_block_labels()
            self._refresh_plan()

    def _forget_text_user_heights(self):
        # L'overlay a vu la police des capteurs changer et a effacé la marque « rapetissé exprès » des
        # blocs de texte : le dialogue fait de même (appelé pendant l'envoi, donc avant d'enregistrer l'étape)
        if forget_user_heights(self.config.get("blocks")):
            self._live_sig = self._cfg_sig(self._snapshot_config())

    def _refresh_block_labels(self):
        # Taille de chaque bloc dans la liste et place du bloc choisi (après un changement sur le plan)
        if self.blocks_list is None:
            return
        for i, bb in enumerate(self.config.get("blocks") or []):
            it = self.blocks_list.item(i)
            if it is not None and it.text() != self._block_label(bb):
                it.setText(self._block_label(bb))

    # -- données
    def _sensor_entries_by_key(self) -> dict:
        return {s["key"]: s for s in self.config.get("selected_sensors", []) if s.get("key")}

    def _sensor_label(self, key: str, entries: dict | None = None) -> str:
        # entries : les favoris par clé, déjà rassemblés (une liste de choix demande le nom de chaque favori)
        s = (self._sensor_entries_by_key() if entries is None else entries).get(key)
        live = self.available_sensors.get(key) if isinstance(self.available_sensors, dict) else None
        if s:
            return s.get("custom_name") or s.get("hw_name") or (live or {}).get("name") or key
        return (live or {}).get("name") or key

    @staticmethod
    def _hint_page(text: str) -> QWidget:
        # Page « Contenu » qui commence par une explication (bloc image)
        page = QWidget()
        lay = QVBoxLayout(page)
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(INFO_TEXT_STYLE)
        lay.addWidget(lbl)
        lay.addStretch(1)
        return page

    def _panel_label(self, g: dict) -> str:
        # Nom d'une jauge, d'un graphique, d'une jauge linéaire : celui montré sur l'overlay
        if not g.get("key"):
            return (g.get("display") or {}).get("name") or tr("gauge_no_sensor")
        return resolve_display(g, self._sensor_entries_by_key().get(g["key"]),
                               (self.available_sensors or {}).get(g["key"]))["name"]

    def _block_short_name(self, b: dict) -> str:
        # Nom d'un bloc sans détail de taille (liste, plan de la grille, titre de l'éditeur)
        if b["type"] in SINGLE_BLOCK_TYPES:
            return tr("block_" + b["type"])
        if b["type"] == "image":
            label = ((b.get("style") or {}).get("image_label") or "").strip()
            return tr("block_kind_name", kind=tr("block_image"), name=label) if label else tr("block_image")
        if b["type"] in ("gauge", "graph", "linear"):
            g = b.get(b["type"]) or {}
            label = (g.get("title_text") or "").strip() or self._panel_label(g)      # deux capteurs : son titre
            return tr("block_kind_name", kind=tr("block_" + b["type"]), name=label)
        if b["type"] == "text":
            # Première ligne non vide du texte, raccourcie
            line = next((x.strip() for x in ((b.get("text") or {}).get("text") or "").splitlines() if x.strip()), "")
            if not line:
                return tr("block_text")
            short = line if len(line) <= 28 else line[:27].rstrip() + "…"
            return tr("block_kind_name", kind=tr("block_text"), name=short)
        return b.get("title") or tr("block_untitled")

    def _block_label(self, b: dict) -> str:
        name = f"{BLOCK_ICONS.get(b['type'], '')}  {self._block_short_name(b)}"
        p = b.get("pos")
        size = tr("block_size_short", w=_fmt_case(p[2]), h=_fmt_case(p[3])) if p else tr("block_to_place")
        return f"{name}   ({size})"

    def _sync_blocks(self, harvested: bool = False):
        # Les capteurs cochés dans l'onglet Capteurs et absents des blocs rejoignent le dernier bloc. harvested : le
        # tableau des capteurs vient d'être relu (l'instantané de la config le fait déjà)
        try:
            if self.sensors_table is not None and not harvested:
                self._harvest_sensors_from_table()
        except Exception:
            log_once("Lecture des capteurs pour les blocs :\n" + traceback.format_exc())
        self.config["blocks"] = clean_blocks(self.config.get("blocks"), self.config.get("selected_sensors", []))

    def _current_block(self):
        row = self.blocks_list.currentRow() if self.blocks_list is not None else -1
        blocks = self.config.get("blocks") or []
        return (row, blocks[row]) if 0 <= row < len(blocks) else (-1, None)

    # -- affichage
    def _refresh_blocks_list(self, select: int | None = None):
        if self.blocks_list is None:
            return
        self._sync_blocks()
        cur = self.blocks_list.currentRow() if select is None else select
        self._blocks_updating = True
        self.blocks_list.clear()
        for b in self.config["blocks"]:
            item = QListWidgetItem(self._block_label(b))
            self.blocks_list.addItem(item)
            # Case à droite : activer / masquer le bloc (son contenu est gardé)
            holder = QWidget()
            hl = QHBoxLayout(holder)
            hl.setContentsMargins(0, 0, 6, 0)
            hl.addStretch(1)
            cb = QCheckBox()
            cb.setChecked(bool(b.get("enabled", True)))
            if b["type"] == "buttons" and not self._host_has_tray():
                # Pas d'icône près de l'horloge Windows : les boutons sont le seul accès, ils restent affichés
                cb.setChecked(True)
                cb.setEnabled(False)
                cb.setToolTip(tr("tip_buttons_always"))
            else:
                cb.setToolTip(tr("tip_block_enabled"))
                # Par identifiant : la liste des blocs est recopiée à chaque application des réglages
                cb.toggled.connect(lambda on, bid=b["id"]: self._on_block_enabled(bid, on))
            hl.addWidget(cb)
            self.blocks_list.setItemWidget(item, holder)
            self._style_block_item(item, b)
        n = self.blocks_list.count()
        # -1 = aucun bloc choisi sur le plan : on le garde. Le signal de la liste se tait : le panneau du bloc n'est
        # rempli qu'une fois, juste après
        self.blocks_list.setCurrentRow(-1 if (cur is None or cur < 0 or n == 0) else min(n - 1, cur))
        self._blocks_updating = False
        self._blocks_fav_sig = self._favorites_signature()
        self._on_block_selected(self.blocks_list.currentRow())
        # Cases des blocs recréées : branchées sur l'application immédiate ; ajout, suppression
        # ou déplacement de bloc passent par ici et s'appliquent aussi
        if self._live_timer is not None and self.btn_ok is not None:
            self._hook_changes(self.blocks_list)
            self._schedule_live_apply(0)

    def _favorites_signature(self):
        # Ce qui, venu de l'onglet Capteurs, change la liste des blocs et leurs capteurs : favoris et capteurs lus
        live = self.available_sensors if isinstance(self.available_sensors, dict) else {}
        return repr(self.config.get("selected_sensors")), frozenset(live)

    def _sync_block_checkboxes(self):
        # Cases « Affiché » de la liste des blocs et couleurs des noms, sans refaire la liste (masquer / afficher)
        blocks = self.config.get("blocks") or []
        if self.blocks_list.count() != len(blocks):
            self._refresh_blocks_list()
            return
        for i, b in enumerate(blocks):
            cb = self._block_checkbox(i)
            if cb is not None and cb.isEnabled() and cb.isChecked() != bool(b.get("enabled", True)):
                cb.blockSignals(True)
                cb.setChecked(bool(b.get("enabled", True)))
                cb.blockSignals(False)
        self._restyle_block_items()
        self._on_block_selected(self.blocks_list.currentRow())

    def _style_block_item(self, item, b: dict):
        # Bloc choisi : nom en jaune pâle (comme l'onglet actif) ; bloc désactivé : nom en gris
        if item is None:
            return
        selected = self.blocks_list.row(item) == self.blocks_list.currentRow()
        if selected:
            item.setForeground(QColor(ACTIVE_TEXT_COLOR))
        else:
            item.setForeground(QColor(TEXT_COLOR if b.get("enabled", True) else DARK_DISABLED_TEXT))

    def _restyle_block_items(self):
        blocks = self.config.get("blocks") or []
        for i in range(min(self.blocks_list.count(), len(blocks))):
            self._style_block_item(self.blocks_list.item(i), blocks[i])

    def _block_checkbox(self, row: int):
        lst = self.blocks_list
        holder = lst.itemWidget(lst.item(row)) if 0 <= row < lst.count() else None
        return holder.findChild(QCheckBox) if holder is not None else None

    def _on_block_enabled(self, bid: str, on: bool):
        if self._blocks_updating:
            return
        blocks = self.config.get("blocks") or []
        row = next((i for i, x in enumerate(blocks) if x.get("id") == bid), -1)
        if row < 0:
            return
        blocks[row]["enabled"] = bool(on)
        self._style_block_item(self.blocks_list.item(row), blocks[row])
        self._refresh_plan()

    def _on_block_selected(self, _row=None):
        if self._blocks_updating:
            return
        # Les champs se remplissent avec les réglages du bloc choisi : rien n'a changé, rien à appliquer
        self._fields_loading = True
        try:
            self._fill_block_fields()
        finally:
            self._fields_loading = False
        self._sync_color_previews()         # fond des aperçus « Abc » du bloc choisi

    def _fill_block_fields(self):
        row, b = self._current_block()
        if (b or {}).get("id") != self._models_block_id:
            from cekoverlay.ui.models_window import close_models_windows
            close_models_windows()          # la fenêtre des modèles d'un autre bloc ne lui enverrait pas son choix
            self._models_block_id = (b or {}).get("id")
        self._restyle_block_items()      # le bloc choisi passe en jaune pâle, les autres reprennent leur couleur
        is_sensors = bool(b) and b["type"] == "sensors"
        is_gauge = bool(b) and b["type"] == "gauge"
        is_graph = bool(b) and b["type"] == "graph"
        is_linear = bool(b) and b["type"] == "linear"
        is_fixed = bool(b) and b["type"] in SINGLE_BLOCK_TYPES
        self._blocks_updating = True
        self.block_align_combo.setCurrentIndex(
            max(0, self.block_align_combo.findData((b or {}).get("align", "center"))))
        self.block_align_combo.setEnabled(is_fixed)
        is_buttons = bool(b) and b["type"] == "buttons"
        self.block_vertical_combo.setCurrentIndex(1 if (b or {}).get("vertical") else 0)
        self.block_vertical_combo.setEnabled(is_buttons)
        # Seuls les blocs de capteurs ont un titre : « ---------- » grisé pour les autres
        self.block_title_edit.setText(b.get("title", "") if is_sensors else (BLOCK_NO_TITLE if b else ""))
        self.block_title_edit.setEnabled(is_sensors)
        self.block_show_title_cb.setChecked(bool(is_sensors and b.get("show_title")))
        self.block_show_title_cb.setEnabled(is_sensors)
        mode = ((b or {}).get("style") or {}).get("title_mode", "above")
        self.block_title_pos_combo.setCurrentIndex(max(0, self.block_title_pos_combo.findData(mode)))
        self.block_title_pos_combo.setEnabled(bool(is_sensors and b.get("show_title")))
        st = (b or {}).get("style") or {}
        for field, combo in (("title_icon", self.block_title_icon_combo),
                             ("title_align", self.block_title_align_combo)):
            combo.setCurrentIndex(max(0, combo.findData(st.get(field, ""))))
            combo.setEnabled(bool(is_sensors and b.get("show_title")))
        self.block_title_flip_cb.setChecked(bool(st.get("title_flip")))
        self._sync_block_title_color()
        self._sync_block_title_flip()
        self.block_rows_combo.setCurrentIndex(
            max(0, self.block_rows_combo.findData((b or {}).get("rows", "left"))))
        self.block_rows_combo.setEnabled(is_sensors)
        self.block_valign_combo.setCurrentIndex(
            max(0, self.block_valign_combo.findData((b or {}).get("valign", "top"))))
        self.block_valign_combo.setEnabled(is_sensors)
        self._blocks_updating = False
        if is_fixed:
            self.block_kind_hint.setText(tr("block_hint_single"))
        else:
            self.block_kind_hint.setText("")
        self.block_kind_hint.setVisible(bool(self.block_kind_hint.text()))
        self.block_look_form.setRowVisible(self.block_rows_combo, is_sensors)
        self.block_look_form.setRowVisible(self.block_valign_combo, is_sensors)
        # Alignement : l'horloge et la date gardent la place de leur texte le plus large ; le bloc Boutons a juste la
        # largeur de ses icônes (rien à aligner)
        self.block_look_form.setRowVisible(self.block_align_combo, bool(b) and b["type"] in ("clock", "date"))
        self.block_look_form.setRowVisible(self.block_vertical_combo, is_buttons)
        for w in self._text_layout_rows:
            self.block_look_form.setRowVisible(w, bool(b) and b["type"] == "text")
        for w in self._date_layout_rows:
            self.block_look_form.setRowVisible(w, bool(b) and b["type"] == "date")
        self.block_look_form.setRowVisible(self.block_kind_hint, bool(self.block_kind_hint.text()))
        # Partie MISE EN PAGE : seulement pour les blocs qui en ont
        self.block_layout_box.setVisible(bool(b) and b["type"] in ("sensors", "clock", "date", "buttons", "text"))
        self._sync_place_fields()
        # Section Contenu : la page du type de bloc (capteurs, jauge, horloge, date, boutons)
        if b is not None:
            self.block_content_stack.setCurrentIndex(self._content_pages[b["type"]])
        if b is not None and b["type"] == "image":
            self._sync_image_page(b)
        self.block_items_widget.setEnabled(is_sensors)
        if is_gauge or is_graph or is_linear:
            self._load_panel_editor(b["type"], b[b["type"]])
        if b is not None and b["type"] in ("clock", "date"):
            self._update_dt_previews()
        if b is not None and b["type"] == "text":
            self._load_text_editor(b)
        if b is not None and b["type"] == "buttons":
            self._blocks_updating = True
            self.buttons_hover_cb.setChecked(bool(b.get("hover")))
            self.buttons_corner_combo.setCurrentIndex(
                max(0, self.buttons_corner_combo.findData(b.get("corner", "top_right"))))
            self._sync_buttons_hover(b)
            self._blocks_updating = False
        self._load_block_style_editor(b)
        self._sync_title_inset()
        ws = self.blocks_ws
        if ws is not None:
            ws.follow_current()         # le plan et l'inspecteur montrent le bloc courant
        self._refresh_plan()
        # « Ajouter un bloc » : chaque type grisé quand sa limite est atteinte (24 blocs ; horloge, date et boutons :
        # un seul, BLOCK_LIMITS)
        counts = self._block_counts()
        for btype, act in (("sensors", self.act_add_sensors), ("image", self.act_add_image),
                           ("text", self.act_add_text), ("gauge", self.act_add_gauge),
                           ("linear", self.act_add_linear), ("graph", self.act_add_graph),
                           ("clock", self.act_add_clock), ("date", self.act_add_date),
                           ("buttons", self.act_add_buttons)):
            act.setEnabled(counts.get(btype, 0) < BLOCK_LIMITS[btype])
        self._refresh_block_items()

    def _blocks_using(self, key: str) -> list[str]:
        # Noms des blocs de capteurs où ce favori est placé
        return [ob.get("title") or tr("block_untitled") for ob in self.config.get("blocks") or []
                if ob.get("type") == "sensors" and key in item_keys(ob)]

    def _choice_label(self, key: str, exclude: dict | None = None) -> str:
        # Un favori dans une liste de choix (« Ajouter » d'un bloc, capteur d'une jauge / d'un graphique) : son nom,
        # puis les autres blocs où il est déjà affiché
        where = [ob.get("title") or tr("block_untitled") for ob in self.config.get("blocks") or []
                 if ob is not exclude and ob.get("type") == "sensors" and key in item_keys(ob)]
        where += [self._block_short_name(ob) for ob in self._panels_using(key) if ob is not exclude]
        return (self._sensor_label(key) + self._source_suffix(key)
                + (f"   ({tr('also_in', where=', '.join(where))})" if where else ""))

    def _sensor_picker(self, taken: set, current: str = "", multi: bool = False, allow_none: bool = False,
                       suggest: list | None = None, for_name: str = ""):
        # Fenêtre « Choisir un capteur » : les favoris (dans leur ordre), puis tous les capteurs lus par les sources
        host = self._host()
        live = (host.latest_sensors if host is not None else None) or self.available_sensors or {}
        saved = self._sensor_entries_by_key()
        favs = [s["key"] for s in self.config.get("selected_sensors", []) if s.get("key") and s.get("enabled", True)]
        fav_set = set(favs)
        entries = []
        for k in dict.fromkeys(favs + list(live)):
            r, s = live.get(k) or {}, saved.get(k) or {}
            hw = r.get("name") or s.get("hw_name") or k
            custom = s.get("custom_name") or ""
            entries.append({"key": k, "name": custom or hw, "hw_name": hw, "custom": bool(custom),
                            "device": r.get("device") or "", "source": r.get("source") or split_sensor_key(k)[0],
                            "unit": r.get("unit") or "", "fav": k in fav_set})

        def live_now():
            h = self._host()
            return (h.latest_sensors if h is not None else None) or {}

        def placed(key):
            where = self._placements(key)
            return tr("tip_placed_in", where=", ".join(where)) if where else ""
        return SensorPicker(self, entries, favs, taken, live_now, current=current, multi=multi,
                            allow_none=allow_none, tip=placed, suggest=suggest, for_name=for_name)

    def _slot_suggestions(self, kind: str, label: str) -> list:
        # Capteurs qui ressemblent à un emplacement : du même genre (unité attendue), rangés par les mots de son
        # étiquette retrouvés dans leur nom (sans accents : « Température » trouve « Temperature »), favoris d'abord
        host = self._host()
        live = (host.latest_sensors if host is not None else None) or self.available_sensors or {}
        favs = {s["key"] for s in self.config.get("selected_sensors", []) if s.get("enabled", True)}

        def plain(text):
            return "".join(c for c in unicodedata.normalize("NFKD", text or "") if not unicodedata.combining(c)).lower()

        words = [w for w in re.split(r"\W+", plain(label)) if len(w) >= 3]
        scored = []
        for k, r in live.items():
            if kind != "other" and slot_kind_for_unit(r.get("unit", "")) != kind:
                continue
            hay = plain(f"{r.get('name', '')} {r.get('device', '')}")
            hits = sum(1 for w in words if w in hay)
            if kind == "other" and not hits:
                continue
            scored.append((-(hits * 2 + (1 if k in favs else 0)), len(scored), k))
        scored.sort()
        return [k for _s, _i, k in scored[:SLOT_SUGGEST_MAX]]

    def _make_favorites(self, keys: list):
        # Capteurs choisis hors des favoris : ils deviennent des favoris (cochés dans l'onglet Capteurs) ; le même
        # Défaire les retire avec le capteur placé
        host = self._host()
        if host is not None and host.latest_sensors:
            self.available_sensors = host.latest_sensors
        table = self.sensors_table
        if table is not None:
            self._harvest_sensors_from_table()
        sel = self.config.setdefault("selected_sensors", [])
        by_key = {s.get("key"): s for s in sel}
        added = []
        for k in keys:
            if not k:
                continue
            s = by_key.get(k)
            if s is None:
                name = ((self.available_sensors or {}).get(k) or {}).get("name") or k
                by_key[k] = {"key": k, "hw_name": name, "enabled": True}
                sel.append(by_key[k])
                added.append(k)
            elif not s.get("enabled", True):
                s["enabled"] = True
                added.append(k)
        if not added or table is None:
            return
        order = self._ordered_keys
        if order is not None:
            order.extend(k for k in added if k not in order)
        # Case de sa ligne cochée (sinon la relecture du tableau le décocherait), puis le tableau refait
        for r in range(table.rowCount()):
            it = table.item(r, COL_SENSOR)
            box = table.cellWidget(r, COL_FAV) if it is not None and it.data(Qt.UserRole) in added else None
            cb = box.findChild(QCheckBox) if box is not None else None
            if cb is not None:
                cb.blockSignals(True)
                cb.setChecked(True)
                cb.blockSignals(False)
        self._populate_sensors_table()

    def _source_suffix(self, key: str) -> str:
        # « (Windows) » après le nom quand un autre favori porte le même nom (même capteur lu par deux sources)
        entries = self._sensor_entries_by_key()
        name = self._sensor_label(key, entries)
        twins = any(s.get("key") and s.get("enabled") and s["key"] != key
                    and self._sensor_label(s["key"], entries) == name for s in self.config.get("selected_sensors", []))
        return f" ({source_name(split_sensor_key(key)[0])})" if twins else ""

    def _panels_using(self, key: str) -> list[dict]:
        # Jauges, graphiques et jauges linéaires qui affichent ce capteur
        # (le second capteur d'une jauge à deux capteurs compte aussi)
        return [ob for ob in self.config.get("blocks") or []
                if ob.get("type") in ("gauge", "graph", "linear")
                and key in ((ob.get(ob["type"]) or {}).get("key"), (ob.get(ob["type"]) or {}).get("key2"))]

    def _placements(self, key: str) -> list[str]:
        # Où ce capteur est affiché : ses blocs, puis jauge, graphique, jauge linéaire (capteur 1 ou 2)
        out = self._blocks_using(key)
        types = {ob.get("type") for ob in self._panels_using(key)}
        out += [tr(k) for t, k in (("gauge", "placed_gauge"), ("graph", "placed_graph"), ("linear", "placed_linear"))
                if t in types]
        return out

    # -- actions sur les blocs
    def _block_counts(self) -> dict:
        # Nombre de blocs de chaque type dans le profil
        counts: dict = {}
        for x in self.config.get("blocks") or []:
            counts[x.get("type")] = counts.get(x.get("type"), 0) + 1
        return counts

    def _on_block_add(self, btype: str = "sensors"):
        self._sync_blocks()
        n = self._block_counts().get(btype, 0)
        if n >= BLOCK_LIMITS.get(btype, 0):
            return                                  # limite atteinte (24 blocs de ce type, un seul bloc unique)
        if btype == "gauge":
            nb = new_block("gauge", gauge=default_gauge_settings(GAUGE_PALETTE[n % len(GAUGE_PALETTE)]))
        elif btype == "graph":
            nb = new_block("graph", graph=default_graph_settings(GRAPH_PALETTE[n % len(GRAPH_PALETTE)]))
        elif btype == "linear":
            nb = new_block("linear", linear=default_linear_settings(LINEAR_PALETTE[n % len(LINEAR_PALETTE)]))
        elif btype == "text":
            nb = new_block("text", text=default_text_settings(tr("text_block_default")))
        elif btype in ("image", *SINGLE_BLOCK_TYPES):
            nb = new_block(btype)
        else:
            nb = new_block("sensors", tr("block_new_title"))
        # Un nouveau bloc est posé sous tous les autres sur le plan : il va donc en fin de liste (ordre du plan)
        pos = len(self.config["blocks"])
        self.config["blocks"].insert(pos, nb)
        self.config["blocks"] = _number_blocks(self.config["blocks"])
        if btype == "text":
            # Posé à sa taille mesurée : il s'allonge après sa pose s'il ne tient pas
            self._text_grow_ids.add(self.config["blocks"][pos]["id"])
        if btype in ("clock", "date"):
            self._load_dt_editor(btype)             # l'éditeur montre les réglages d'origine du nouveau bloc
        self._refresh_blocks_list(pos)
        ws = self.blocks_ws
        if ws is not None:
            ws.after_add(self.config["blocks"][pos].get("id"))     # choisi, éclair sarcelle, onglet Contenu
        if btype == "image":                        # l'image se choisit dans Cadre et fond : l'onglet s'ouvre
            sec = (self.block_sections or {}).get("style")
            if sec is not None:
                sec.set_open(True)
        if self.guide_new_blocks and btype in ("gauge", "graph", "linear", "sensors", "image"):
            bid = self.config["blocks"][pos].get("id")
            QTimer.singleShot(0, lambda: self._guide_new_block(btype, bid))

    # --- Guide d'un bloc neuf : ce qu'il faut choisir s'ouvre l'un après l'autre (modèle, capteur 1, capteur 2 ;
    # capteurs d'un bloc de capteurs ; image d'un bloc image). Fermer une fenêtre sans choisir arrête le guide

    def _guide_same_block(self, bid) -> bool:
        return (self._current_block()[1] or {}).get("id") == bid

    def _guide_hold(self, win):
        # Tant qu'une fenêtre du guide est ouverte, ses choix complètent l'étape d'ajout du bloc ; la suivante
        # s'ouvre juste après le choix, avant que la précédente soit détruite
        if win is None:
            return
        self._guide_open += 1
        gen = self._guide_gen
        win.destroyed.connect(lambda *_: QTimer.singleShot(GUIDE_RELEASE_MS, lambda: self._guide_release(gen)))

    def _guide_release(self, gen: int):
        if gen != self._guide_gen:
            return                          # fenêtre d'un guide précédent : ne compte pas pour celui en cours
        self._guide_open = max(0, self._guide_open - 1)
        if not self._guide_open:
            self._guide_hist = None

    def _guide_new_block(self, btype: str, bid):
        if not self._guide_same_block(bid):
            return
        self._flush_live()                  # l'ajout est une étape ; les choix du guide la complètent
        self._guide_hist = self._hist_idx
        self._guide_open = 0
        self._guide_gen += 1
        self._guide_bid = bid
        if btype == "sensors":
            self._guide_hold(self._on_block_pick(self.btn_items_window))   # sous le bouton « Capteurs du bloc »
        elif btype == "image":
            self._open_block_image_window()
            self._guide_hold(self.block_bg_window)
        else:
            win = self._open_models_window(btype)
            self._guide_hold(win)
            if win is not None:
                win.chosen.connect(lambda _code: QTimer.singleShot(0, lambda: self._guide_sensor(btype, bid, 1)))
        if not self._guide_open:
            self._guide_hist = None

    def _guide_sensor(self, kind: str, bid, n: int):
        if not self._guide_same_block(bid):
            return
        c = self._panel_ctrls.get(kind)
        if not c:
            return
        duo = bool(c.get("duo_on"))
        if n == 1:
            pick = self._open_panel_picker(kind, tr("sec_sensor1") if duo else None)
            self._guide_hold(pick)
            if duo:
                pick.picked.connect(lambda _keys: QTimer.singleShot(0, lambda: self._guide_sensor(kind, bid, 2)))
        else:
            self._guide_hold(self._open_sensor2_picker(kind, tr("sec_sensor2")))

    def _update_block_label(self, row: int, b: dict):
        # Le nom seul : le plan suit l'application des réglages (qui attend la fin de la frappe), pas chaque touche
        item = self.blocks_list.item(row)
        if item is not None:
            item.setText(self._block_label(b))

