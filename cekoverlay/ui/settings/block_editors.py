# Éditeurs de l'inspecteur des blocs : jauge, graphique, jauge linéaire, horloge, date, texte

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.blocks import (
    CLOCK_DATE_MODELS,
    CLOCK_GHOST_STYLES,
    CLOCK_MODEL_COLORS,
    CLOCK_NUMERALS,
    CLOCK_OUTLINE_RANGE,
    CLOCK_SIZE_RANGE,
    CLOCK_STYLES,
    DATE_SIZE_RANGE,
    DISPLAY_NAME_MAX,
    GAUGE_DIAL_STYLES,
    GAUGE_DUO_COLOR,
    GAUGE_GRADIENT_STYLES,
    GAUGE_MODEL_COLORS,
    GAUGE_RING_STYLES,
    GAUGE_STYLES,
    GAUGE_THICKNESS,
    GAUGE_TITLE_POSITIONS,
    GRAPH_DUO_STYLES,
    GRAPH_DURATIONS,
    GRAPH_MODEL_COLORS,
    GRAPH_SHARED_SCALE_STYLES,
    GRAPH_STYLES,
    LINEAR_ORIENTATIONS,
    LINEAR_STYLES,
    PANEL_CLEANERS,
    PANEL_DEFAULT_COLORS,
    PANEL_DEFAULTS,
    PANEL_DUO_STYLES,
    PANEL_TITLE_POSITIONS,
    SEG_OFF_RANGE,
    SLOT_KINDS,
    TEXT_ALIGNS,
    TEXT_DEFAULT_COLOR,
    TEXT_HEIGHT_KEYS,
    TEXT_MAX_CHARS,
    TEXT_SIZE_RANGE,
    TEXT_VALIGNS,
    clean_text_settings,
    dt_settings,
    item_keys,
    models_in_order,
    resolve_display,
    slot_kind,
    slot_kind_for_unit,
    thresholds_fall,
)
from cekoverlay.fonts import styled_font
from cekoverlay.texts import DATE_FORMAT_DEFAULT, DATE_FORMATS, format_overlay_date, format_overlay_time, tr
from cekoverlay.ui.clock_face import ClockFace
from cekoverlay.ui.graph_models import MODEL_GRAPHS
from cekoverlay.ui.icons import fill_icon_combo
from cekoverlay.ui.panels import glow_slider_row, halo_checkbox, hard_shadow_checkbox, panel_section
from cekoverlay.ui.sensor_picker import PickerCombo
from cekoverlay.ui.theme import INFO_TEXT_STYLE
from cekoverlay.ui.widgets import (
    FIELD_CAP_WIDE,
    PANEL_FIELD_W,
    FlowRow,
    FontCombo,
    ModelButton,
    NumberSpin,
    WrapLabel,
    decimals_combo,
    spacing_spin,
)


def threshold_dir_label() -> QLabel:
    # Ligne qui dit le sens des seuils, donné par leur ordre (avertissement au-dessus du critique : plus bas = pire)
    lbl = QLabel(tr("thresh_rises"))
    lbl.setStyleSheet(INFO_TEXT_STYLE)
    lbl.setToolTip(tr("tip_thresh_dir"))
    return lbl


def sync_threshold_dir(lbl: QLabel, warn: float, crit: float):
    lbl.setText(tr("thresh_falls" if thresholds_fall(warn, crit) else "thresh_rises"))


# Champs de l'éditeur d'une jauge, d'un graphique, d'une jauge linéaire qui vont dans son « display » (ou le capteur)
PANEL_DISPLAY_CTRLS = ("sensor", "sensor2", "title", "show_title", "unit_cb", "decimals", "slot_kind", "name1", "name2",
                       "unit2_cb", "decimals2")
TEXT_LIMIT_NOTE_COLOR = "#E0A458"      # note « limite atteinte » du bloc de texte (orange doux)


class BlockEditorsMixin:
    # Méthodes de SettingsDialog (self = la fenêtre des réglages) : les éditeurs propres à chaque type de bloc

    # ----- Réglages d'une jauge, d'un graphique ou d'une jauge linéaire (onglet Contenu) ----------------
    # Un seul éditeur par type, chargé avec les réglages du bloc choisi ; chaque modification est aussitôt
    # écrite dans block[type]. Les lignes communes (capteur, titre, unité, couleurs, échelle, seuils) sont
    # construites, chargées et relues par les mêmes fonctions ; seules l'ordre des lignes et quelques lignes
    # propres à chaque type changent. self._panel_ctrls[type] = champs de l'éditeur (widgets et couleurs).

    def _build_panel_editor(self, kind: str) -> QWidget:
        if self._panel_ctrls is None:
            self._panel_ctrls = {}
            self._panel_loading = False
        d = PANEL_DEFAULTS[kind]()
        c = {"color": d["color"], "title_color": d["title_color"], "value_color": d["value_color"], "hw_name": "",
             "thresh_user": False}
        self._panel_ctrls[kind] = c
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(9, 9, 9, 9)
        form = QFormLayout()
        form.setSpacing(10)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)        # trop étroit : le libellé passe au-dessus
        # Trois parties, puis une quatrième pour un modèle à deux capteurs : Titre, Modèle, Capteur (1), Capteur 2
        self._panel_title(form, c, kind, GAUGE_TITLE_POSITIONS if kind == "gauge" else PANEL_TITLE_POSITIONS)
        self._panel_section(form, "sec_model")
        if kind == "gauge":
            self._panel_combo(form, c, "style", "row_model", GAUGE_STYLES, "gauge_style_", models=kind)
            self._gauge_look_rows(form, c)
        elif kind == "graph":
            self._panel_combo(form, c, "style", "row_model", GRAPH_STYLES, "graph_style_", models=kind)
            self._graph_color2_row(form, c)
            c["duration"] = QComboBox()
            for sec in GRAPH_DURATIONS:
                c["duration"].addItem(tr("dur_seconds", n=sec) if sec < 60 else tr("dur_minutes", n=sec // 60), sec)
            form.addRow(tr("row_graph_duration"), c["duration"])
        else:
            self._panel_combo(form, c, "style", "row_model", LINEAR_STYLES, "linear_style_", models=kind)
            self._panel_combo(form, c, "orientation", "row_linear_orientation", LINEAR_ORIENTATIONS, "linear_ori_")
        # « Afficher » vaut pour tout le dessin (les deux capteurs d'un modèle à deux capteurs)
        if kind == "gauge":
            # Min / max (chiffre seul : le plus bas et le plus haut vus depuis le lancement)
            self._panel_checks(form, c, (("show_bounds", "cb_linear_bounds", "tip_gauge_bounds"),))
        else:
            checks = (("show_value", "cb_graph_value", ""), ("grid", "cb_graph_grid", ""),
                      ("show_bounds", "cb_linear_bounds", ""))
            self._panel_checks(form, c, [x for x in checks if kind == "graph" or x[0] != "grid"])
        # Capteur (« Capteur 1 » pour un modèle à deux capteurs) : le capteur et tout ce qui le concerne
        _box, c["sec_sensor"] = self._panel_section(form, "sec_sensor")
        c["sensor"] = PickerCombo()
        c["sensor"].popup_requested.connect(lambda k=kind: self._open_panel_picker(k))
        # Largeur indépendante du plus long nom de capteur (la liste qui s'ouvre reste assez large)
        c["sensor"].setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        c["sensor"].setMinimumContentsLength(16)
        self._fill_gauge_sensor_combo(c["sensor"], d)
        form.addRow(tr("row_gauge_sensor"), c["sensor"])
        # Nom du capteur 1 : sa ligne n'existe que pour un modèle à deux capteurs (sinon c'est le texte du titre)
        c["name1"] = QLineEdit()
        c["name1"].setMaxLength(DISPLAY_NAME_MAX)
        c["name1"].setPlaceholderText(tr("ph_gauge_title"))
        form.addRow(tr("row_sensor_name"), c["name1"])
        c["duo_on"] = False
        c["title_text_kept"] = ""
        # Sans capteur, c'est un emplacement : son genre (unité attendue) range les suggestions
        c["slot_kind"] = QComboBox()
        for k in SLOT_KINDS:
            c["slot_kind"].addItem(self._slot_kind_text(k), k)
        c["slot_kind"].setToolTip(tr("tip_slot_kind"))
        c["slot_lbl"] = QLabel(tr("row_slot_kind"))
        form.addRow(c["slot_lbl"], c["slot_kind"])
        c["slot_hint"] = self._info_label("hint_panel_slot")
        form.addRow("", c["slot_hint"])
        self._panel_unit(form, c)
        self._panel_colors(form, c, kind, "lbl_gauge_color" if kind != "graph" else "lbl_graph_color")
        self._panel_range(form, c, tip=kind != "graph")
        self._panel_thresh(form, c)
        if kind == "graph":
            mk = FlowRow()
            c["marker"] = QCheckBox(tr("cb_graph_marker"))
            c["marker"].setToolTip(tr("tip_graph_marker"))
            c["marker_value"] = self._value_spin()
            mk.add(c["marker"], c["marker_value"])
            form.addRow(tr("row_graph_marker"), mk)
        self._second_sensor_rows(form, c, kind)
        lay.addLayout(form)
        if kind != "gauge":
            lay.addSpacing(6)
            lay.addWidget(self._info_label("hint_graph_history" if kind == "graph" else "hint_linear"))
        lay.addStretch(1)
        # Chaque champ écrit aussitôt dans le bloc ; le capteur change aussi les indications (unité, titre)
        c["sensor"].currentIndexChanged.connect(lambda *_a, k=kind: self._on_panel_sensor_changed(k))
        for f, w in list(c.items()):
            sig = None
            if isinstance(w, QComboBox):
                sig = w.currentIndexChanged
            elif isinstance(w, QCheckBox):
                sig = w.toggled
            elif isinstance(w, QLineEdit):
                sig = w.textEdited
            elif isinstance(w, (QDoubleSpinBox, QSlider)):
                sig = w.valueChanged
            if sig is not None:
                sig.connect(lambda *_a, k=kind: self._on_panel_edited(k))
        self._on_panel_sensor_changed(kind)
        return page

    def _info_label(self, key: str) -> QLabel:
        # Texte d'information (sarcelle), sur plusieurs lignes
        lbl = WrapLabel(tr(key))
        lbl.setStyleSheet(INFO_TEXT_STYLE)
        return lbl

    # Modèles de chaque sorte de bloc : liste et début de leur clé de texte (fenêtre « Choisir un modèle »)
    _MODEL_LISTS = {"gauge": (GAUGE_STYLES, "gauge_style_"), "graph": (GRAPH_STYLES, "graph_style_"),
                    "linear": (LINEAR_STYLES, "linear_style_")}

    def _open_models_window(self, kind: str):
        # Une seule fenêtre à la fois ; les vignettes prennent les réglages du bloc choisi
        from cekoverlay.ui.models_window import open_models_window
        _row, b = self._current_block()
        bid = (b or {}).get("id")

        def same_block() -> bool:
            return (self._current_block()[1] or {}).get("id") == bid
        if kind == "clock":
            return open_models_window(self, "clock", CLOCK_STYLES, "clock_style_", self._clock_fields(),
                                      self.clock_style_combo, self, same_block)
        if b is None or b.get("type") != kind:
            return None
        codes, prefix = self._MODEL_LISTS[kind]
        return open_models_window(self, kind, codes, prefix, b.get(kind) or {}, self._panel_ctrls[kind]["style"],
                                  self, same_block)

    def _panel_combo(self, form: QFormLayout, c: dict, field: str, row_key: str, codes, prefix: str, tip: str = "",
                     models: str = ""):
        # models : le type des modèles ; un bouton orange prend alors la place de la liste
        combo = QComboBox()
        for code in models_in_order(codes, prefix):
            combo.addItem(tr(prefix + code), code)
        if tip:
            combo.setToolTip(tr(tip))
        c[field] = combo
        if models:
            # Le modèle : un bouton orange qui le montre et ouvre la fenêtre des modèles (la liste reste, cachée)
            c["models_btn"] = ModelButton(combo, lambda: self._open_models_window(models))
            form.addRow(tr(row_key), c["models_btn"])
        else:
            form.addRow(tr(row_key), combo)

    def _panel_section(self, form: QFormLayout, key: str, first: bool = False):
        return panel_section(form, key, first)

    def _panel_title(self, form: QFormLayout, c: dict, kind: str, positions):
        # Partie « Titre » : l'afficher, son texte, sa place, sa couleur, son icône
        self._panel_section(form, "sec_title", first=True)
        c["show_title"], c["title_pos"], c["title_hint"], _row, c["btn_title_color"], c["btn_title_color_reset"] = \
            self._title_row(positions, on_pick=lambda: self._pick_panel_title_color(kind),
                            on_reset=lambda: self._reset_panel_title_color(kind), parts=True)
        c["show_title"].toggled.connect(lambda _on: self._sync_panel_title_color(kind))
        # Le texte d'abord, puis « Afficher le titre » dessous
        self._panel_title_text(form, c)
        form.addRow("", c["show_title"])
        # La place et, dessous, la remarque « Pour afficher le titre dans le cadre… » quand le bloc n'a pas de cadre
        place = QWidget()
        pv = QVBoxLayout(place)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(4)
        c["title_pos"].setFixedWidth(PANEL_FIELD_W)
        pv.addWidget(c["title_pos"])
        pv.addWidget(c["title_hint"])
        form.addRow(tr("row_title_place"), place)
        color = FlowRow()
        color.add(c["btn_title_color"], c["btn_title_color_reset"])
        form.addRow(tr("row_one_color"), color)
        c["title_icon"] = QComboBox()
        fill_icon_combo(c["title_icon"])
        form.addRow(tr("row_title_icon"), c["title_icon"])

    def _gauge_look_rows(self, form: QFormLayout, c: dict):
        # Anneau (segments, graduations, épaisseur), dégradé le long de la jauge, cadran plein (fond, zones)
        ring = FlowRow()
        c["segments"] = QCheckBox(tr("cb_gauge_segments"))
        c["ticks"] = QCheckBox(tr("cb_gauge_ticks"))
        c["thickness"] = QComboBox()
        for code in GAUGE_THICKNESS:
            c["thickness"].addItem(tr("gauge_thick_" + code), code)
        ring.add(c["segments"])
        ring.add(c["ticks"])
        ring.add(QLabel(tr("lbl_gauge_thickness")), c["thickness"])
        form.addRow(tr("row_gauge_ring"), ring)
        grad = FlowRow()
        c["grad_cb"] = QCheckBox(tr("cb_gauge_gradient"))
        c["color2"] = "#FFD23F"
        c["btn_color2"] = self._make_color_btn(c["color2"], "surface")
        c["btn_color2"].clicked.connect(lambda: self._pick_panel_color("gauge", "color2"))
        grad.add(c["grad_cb"], c["btn_color2"])
        form.addRow(tr("row_gradient"), grad)
        dial = FlowRow()
        c["face_color"] = "#161A22"
        c["btn_face_color"] = self._make_color_btn(c["face_color"], "surface")
        c["btn_face_color"].clicked.connect(lambda: self._pick_panel_color("gauge", "face_color"))
        c["red_zone"] = QCheckBox(tr("cb_gauge_red_zone"))
        dial.add(QLabel(tr("lbl_gauge_face")), c["btn_face_color"])
        dial.add(c["red_zone"])
        form.addRow(tr("row_gauge_dial"), dial)
        self._gauge_rows = (form, ring, grad, dial)
        c["style"].currentIndexChanged.connect(lambda *_a: self._sync_gauge_rows())
        c["style"].currentIndexChanged.connect(lambda *_a: self._apply_model_colors())
        c["grad_cb"].toggled.connect(lambda on: c["btn_color2"].setEnabled(on))

    def _apply_model_colors(self, kind: str = "gauge"):
        # Un modèle dessiné choisi : il pose sa couleur et sa 2e couleur (modifiables ensuite)
        if self._panel_loading:
            return
        c = self._panel_ctrls[kind]
        cols = (GAUGE_MODEL_COLORS if kind == "gauge" else GRAPH_MODEL_COLORS).get(c["style"].currentData() or "")
        if not cols:
            return
        c["color"] = cols[0]
        c["btn_color"].set_color(c["color"])
        if cols[1]:
            c["color2"] = cols[1]
            c["btn_color2"].set_color(c["color2"])   # un modèle dessiné la garde sans la case Dégradé

    def _graph_color2_row(self, form: QFormLayout, c: dict):
        # 2e couleur d'un graphique dessiné qui en a une ; ligne masquée pour les autres modèles
        c["color2"] = "#FF2BD6"
        c["btn_color2"] = self._make_color_btn(c["color2"], "surface")
        c["btn_color2"].clicked.connect(lambda: self._pick_panel_color("graph", "color2"))
        form.addRow(tr("row_gauge_color2"), c["btn_color2"])
        self._graph_c2 = (form, c["btn_color2"])
        c["style"].currentIndexChanged.connect(lambda *_a: self._sync_graph_color2())
        c["style"].currentIndexChanged.connect(lambda *_a: self._apply_model_colors("graph"))

    def _sync_graph_color2(self):
        rows = self._graph_c2
        if rows:
            st = self._panel_ctrls["graph"]["style"].currentData() or ""
            rows[0].setRowVisible(rows[1], bool((GRAPH_MODEL_COLORS.get(st) or ("", ""))[1]))
        self._sync_graph_marks()

    def _sync_graph_marks(self):
        # Un graphique dessiné, « Minimal » et un graphique à deux capteurs ont leurs propres repères : « Min / max »,
        # « Repère » (et la grille d'un modèle dessiné ou de « Minimal ») n'y changent rien, grisés avec la raison
        c = self._panel_ctrls.get("graph") or {}
        if "style" not in c:
            return
        st = c["style"].currentData() or ""
        drawn = st in MODEL_GRAPHS or st == "minimal"      # « Minimal » : la courbe seule, sans grille ni repères
        own = drawn or st in GRAPH_DUO_STYLES
        for f, off, tip in (("show_bounds", own, ""), ("marker", own, tr("tip_graph_marker")),
                            ("marker_value", own, ""), ("grid", drawn, "")):
            w = c.get(f)
            if w is not None:
                w.setEnabled(not off)
                w.setToolTip(tr("tip_graph_model_marks") if off else tip)

    def _sync_gauge_rows(self):
        rows = self._gauge_rows
        if not rows:
            return
        form, ring, grad, dial = rows
        st = self._panel_ctrls["gauge"]["style"].currentData() or "arc"
        ring_on = st in GAUGE_RING_STYLES
        form.setRowVisible(ring, ring_on)
        # Pinceau : seulement l'épaisseur du trait. Une case montrée dans une ligne masquée flotterait par-dessus la
        # ligne voisine : elle n'est montrée qu'avec sa ligne
        for k in ("segments", "ticks"):
            self._panel_ctrls["gauge"][k].setVisible(ring_on and st != "brush")
        # Modèle dessiné à deux couleurs : la ligne devient « 2e couleur », toujours utilisée
        model2 = bool((GAUGE_MODEL_COLORS.get(st) or ("", ""))[1])
        form.setRowVisible(grad, st in GAUGE_GRADIENT_STYLES or model2)
        lbl = form.labelForField(grad)
        if lbl is not None:
            lbl.setText(tr("row_gauge_color2" if model2 else "row_gradient"))
        c = self._panel_ctrls["gauge"]
        c["grad_cb"].setVisible(not model2)
        c["btn_color2"].setEnabled(model2 or c["grad_cb"].isChecked())
        form.setRowVisible(dial, st in GAUGE_DIAL_STYLES)
        c["red_zone"].setVisible(st == "dial")

    def _second_sensor_rows(self, form: QFormLayout, c: dict, kind: str):
        # Partie « Capteur 2 » : le capteur, sa couleur, son échelle ; seulement pour un modèle à deux capteurs
        sec2, _lab = self._panel_section(form, "sec_sensor2")
        c["sensor2"] = PickerCombo()
        c["sensor2"].setToolTip(tr("tip_sensor2"))
        c["sensor2"].popup_requested.connect(lambda k=kind: self._open_sensor2_picker(k))
        c["sensor2"].setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        c["sensor2"].setMinimumContentsLength(16)
        self._fill_gauge_sensor_combo(c["sensor2"], {"key": ""})
        form.addRow(tr("row_gauge_sensor"), c["sensor2"])
        c["sensor2"].currentIndexChanged.connect(lambda *_a, k=kind: self._on_panel_sensor2_changed(k))
        c["name2"] = QLineEdit()
        c["name2"].setMaxLength(DISPLAY_NAME_MAX)
        c["name2"].setPlaceholderText(tr("ph_gauge_title"))
        form.addRow(tr("row_sensor_name"), c["name2"])
        unit2 = FlowRow()
        c["unit2_cb"] = QCheckBox(tr("unit_none_short"))
        c["unit2_cb"].setToolTip(tr("tip_display_unit"))
        c["decimals2"] = decimals_combo()
        unit2.add(c["unit2_cb"])
        unit2.add(QLabel(tr("lbl_decimals")), c["decimals2"])
        form.addRow(tr("row_gauge_unit"), unit2)
        colors2 = FlowRow()
        c["color_b"] = GAUGE_DUO_COLOR
        c["btn_color_b"] = self._make_color_btn(c["color_b"], "surface")
        c["btn_color_b"].clicked.connect(lambda: self._pick_panel_color(kind, "color_b"))
        colors2.add(QLabel(tr("lbl_gauge_color" if kind != "graph" else "lbl_graph_color")), c["btn_color_b"])
        c["value_color2"] = "#FFFFFF"
        c["btn_value_color2"] = self._make_color_btn(c["value_color2"], "text")
        c["btn_value_color2"].clicked.connect(lambda: self._pick_panel_color(kind, "value_color2"))
        colors2.add(QLabel(tr("lbl_gauge_value_color")), c["btn_value_color2"])
        self._unit_color_btns(c, kind, "unit_color2", colors2)
        form.addRow(tr("row_gauge_colors"), colors2)
        r2 = FlowRow()
        c["same_scale"] = QCheckBox(tr("cb_same_scale"))
        c["auto_range2"] = QCheckBox(tr("cb_graph_auto"))
        r2.add(c["same_scale"], c["auto_range2"])
        for f, key in (("min2", "lbl_gauge_min"), ("max2", "lbl_gauge_max")):
            c[f] = self._value_spin()
            r2.add(QLabel(tr(key)), c[f])
        form.addRow(tr("row_gauge_range"), r2)
        self._duo_rows[kind] = (form, sec2, c["sensor2"], c["name2"], unit2, colors2, r2)
        for sig in (c["style"].currentIndexChanged, c["same_scale"].toggled, c["auto_range2"].toggled):
            sig.connect(lambda *_a, k=kind: self._sync_duo_rows(k))

    def _sync_duo_rows(self, kind: str):
        rows = (self._duo_rows or {}).get(kind)
        if not rows:
            return
        c = self._panel_ctrls[kind]
        on = c["style"].currentData() in PANEL_DUO_STYLES[kind]
        for wdg in rows[1:]:
            rows[0].setRowVisible(wdg, on)
        rows[0].setRowVisible(c["name1"], on)
        if on != c["duo_on"]:
            # Deux capteurs : le nom du capteur 1 passe sur sa ligne et le titre garde ce qu'il montrait (recopié
            # une fois, ensuite indépendant) ; un capteur : le texte du titre redevient le nom du capteur (le titre
            # est gardé pour un retour)
            c["duo_on"] = on
            if on:
                c["name1"].setText(c["title"].text())
                c["title"].setText(c["title_text_kept"] or c["title"].text())
            else:
                c["title_text_kept"] = c["title"].text()
                c["title"].setText(c["name1"].text())
            self._sync_title_placeholder(kind)
        c["sec_sensor"].setText(tr("sec_sensor1" if on else "sec_sensor").upper())
        # « Écart » et « Aires empilées » dessinent les deux capteurs sur une seule échelle : celle du capteur 2 n'y
        # sert pas (grisée, la raison en infobulle)
        shared = kind == "graph" and c["style"].currentData() in GRAPH_SHARED_SCALE_STYLES
        c["same_scale"].setEnabled(not shared)
        c["same_scale"].setToolTip(tr("tip_graph_shared_scale") if shared else "")
        own = on and not shared and not c["same_scale"].isChecked()
        c["auto_range2"].setEnabled(own)
        for f in ("min2", "max2"):
            c[f].setEnabled(own and not c["auto_range2"].isChecked())

    def _panel_checks(self, form: QFormLayout, c: dict, fields):
        # Ligne « Afficher » : (champ, texte, infobulle)
        row = FlowRow()
        for f, key, tip in fields:
            c[f] = QCheckBox(tr(key))
            if tip:
                c[f].setToolTip(tr(tip))
            row.add(c[f])
        form.addRow(tr("row_graph_show"), row)

    def _panel_title_text(self, form: QFormLayout, c: dict):
        # Texte du titre (vide = nom du favori, sinon celui de la source, écrit en indication)
        c["title"] = QLineEdit()
        c["title"].setMaxLength(DISPLAY_NAME_MAX)
        c["title"].setPlaceholderText(tr("ph_gauge_title"))
        form.addRow(tr("row_gauge_title_text"), c["title"])

    def _panel_unit(self, form: QFormLayout, c: dict):
        # Unité de la source (traduite), montrée ou non, et décimales de la valeur
        row = FlowRow()
        c["unit_cb"] = QCheckBox(tr("unit_none_short"))
        c["unit_cb"].setToolTip(tr("tip_display_unit"))
        c["decimals"] = decimals_combo()
        row.add(c["unit_cb"])
        row.add(QLabel(tr("lbl_decimals")), c["decimals"])
        form.addRow(tr("row_gauge_unit"), row)

    def _panel_colors(self, form: QFormLayout, c: dict, kind: str, color_label: str):
        # Couleur du dessin et du chiffre (celle du titre est sur la ligne « Titre »)
        row = FlowRow()
        for field, key in (("color", color_label), ("value_color", "lbl_gauge_value_color")):
            btn = self._make_color_btn(c[field], "surface" if field == "color" else "text")
            btn.clicked.connect(lambda _c=False, f=field: self._pick_panel_color(kind, f))
            c["btn_" + field] = btn
            row.add(QLabel(tr(key)), btn)
        self._unit_color_btns(c, kind, "unit_color", row)
        form.addRow(tr("row_gauge_colors"), row)

    def _unit_color_btns(self, c: dict, kind: str, field: str, row):
        # Couleur des unités d'un capteur (vide : celle du style par défaut des capteurs, ou du modèle dessiné), et
        # « Par défaut » pour y revenir
        c[field] = ""
        btn = self._make_color_btn(self._default_unit_color(), "text")
        btn.setToolTip(tr("tip_unit_color"))
        btn.clicked.connect(lambda _c=False: self._pick_panel_color(kind, field))
        reset = QPushButton(tr("btn_title_color_default"))
        reset.setToolTip(tr("tip_unit_color_default"))
        reset.clicked.connect(lambda _c=False: self._reset_unit_color(kind, field))
        c["btn_" + field], c["btn_" + field + "_reset"] = btn, reset
        row.add(QLabel(tr("lbl_gauge_unit_color")), btn)
        row.add(reset)

    def _default_unit_color(self) -> str:
        return (self.config.get("sensors_style") or {}).get("unit_color") or "#8D99AE"

    def _show_unit_color(self, c: dict, field: str):
        c["btn_" + field].set_color(c[field] or self._default_unit_color())
        c["btn_" + field + "_reset"].setEnabled(bool(c[field]))

    def _reset_unit_color(self, kind: str, field: str):
        c = self._panel_ctrls[kind]
        c[field] = ""
        self._show_unit_color(c, field)
        self._on_panel_edited(kind)

    @staticmethod
    def _value_spin() -> QDoubleSpinBox:
        sp = NumberSpin()                       # point ou virgule acceptés
        sp.setRange(-1000000.0, 1000000.0)
        sp.setDecimals(1)
        return sp

    def _panel_range(self, form: QFormLayout, c: dict, tip: bool):
        # Échelle : automatique, ou min et max fixés
        row = FlowRow()
        c["auto_range"] = QCheckBox(tr("cb_graph_auto"))
        if tip:
            c["auto_range"].setToolTip(tr("tip_auto_range"))
        row.add(c["auto_range"])
        for f, key in (("min", "lbl_gauge_min"), ("max", "lbl_gauge_max")):
            c[f] = self._value_spin()
            row.add(QLabel(tr(key)), c[f])
        c["auto_range"].toggled.connect(lambda on: (c["min"].setEnabled(not on), c["max"].setEnabled(not on)))
        form.addRow(tr("row_gauge_range"), row)

    def _panel_thresh(self, form: QFormLayout, c: dict):
        # Sur 2 lignes : la case, puis les deux seuils (sinon la ligne déborde de l'inspecteur)
        box = QVBoxLayout()
        box.setSpacing(6)
        c["thresh"] = QCheckBox(tr("cb_thresh"))
        box.addWidget(c["thresh"])
        row = FlowRow()
        for f, key in (("warn", "lbl_warn"), ("crit", "lbl_crit")):
            c[f] = self._value_spin()
            row.add(QLabel(tr(key)), c[f])
        box.addLayout(row)
        c["thresh_dir"] = threshold_dir_label()
        for f in ("warn", "crit"):
            c[f].valueChanged.connect(lambda _v, c=c: sync_threshold_dir(c["thresh_dir"], c["warn"].value(),
                                                                         c["crit"].value()))
        box.addWidget(c["thresh_dir"])
        form.addRow(tr("row_gauge_thresh"), box)

    def _load_panel_editor(self, kind: str, raw: dict):
        c = self._panel_ctrls[kind]
        g = PANEL_CLEANERS[kind](raw, (raw or {}).get("color", PANEL_DEFAULT_COLORS[kind]))
        self._panel_loading = True
        try:
            self._fill_gauge_sensor_combo(c["sensor"], g)
            c["hw_name"] = g.get("hw_name", "")
            disp = g["display"]
            duo = g.get("style") in PANEL_DUO_STYLES[kind]
            c["duo_on"] = duo
            c["title_text_kept"] = g.get("title_text", "")
            c["name1"].setText(disp.get("name", ""))
            c["title"].setText(g.get("title_text", "") if duo else disp.get("name", ""))
            c["show_title"].setChecked(disp.get("show_name", True))
            c["unit_cb"].setChecked(disp.get("show_unit", True))
            c["decimals"].setCurrentIndex(max(0, c["decimals"].findData(disp.get("decimals"))))
            c["slot_kind"].setCurrentIndex(max(0, c["slot_kind"].findData(slot_kind(g))))
            for f in ("color", "title_color", "value_color"):
                c[f] = g[f]
                c["btn_" + f].set_color(c[f])
            for f, w in c.items():
                if f == "sensor" or f not in g:
                    continue
                if isinstance(w, QComboBox):
                    w.setCurrentIndex(max(0, w.findData(g[f])))
                elif isinstance(w, QCheckBox):
                    w.setChecked(bool(g[f]))
                elif isinstance(w, QDoubleSpinBox):
                    w.setValue(float(g[f]))
                elif isinstance(w, QSlider):
                    w.setValue(int(g[f]))
            c["thresh_user"] = bool(g["thresh"])
            self._fill_gauge_sensor_combo(c["sensor2"], {"key": g["key2"], "hw_name": g["hw_name2"]})
            c["hw_name2"] = g.get("hw_name2", "")
            c["color_b"] = g["color_b"]
            c["btn_color_b"].set_color(c["color_b"])
            d2 = g.get("display2") or {}
            c["name2"].setText(d2.get("name", ""))
            c["unit2_cb"].setChecked(d2.get("show_unit", True))
            c["decimals2"].setCurrentIndex(max(0, c["decimals2"].findData(d2.get("decimals"))))
            c["value_color2"] = g.get("value_color2") or "#FFFFFF"
            c["btn_value_color2"].set_color(c["value_color2"])
            for f in ("unit_color", "unit_color2"):
                c[f] = g.get(f, "")
                self._show_unit_color(c, f)
            self._on_panel_sensor2_changed(kind)
            self._sync_duo_rows(kind)
            if kind == "gauge":
                c["color2"] = g["color2"] or c["color2"]
                c["face_color"] = g["face_color"]
                c["grad_cb"].setChecked(bool(g["color2"]))
                c["btn_color2"].setEnabled(bool(g["color2"]))
                for f in ("color2", "face_color"):
                    c["btn_" + f].set_color(c[f])
                self._sync_gauge_rows()
            if kind == "graph":
                c["color2"] = g["color2"] or (GRAPH_MODEL_COLORS.get(g["style"]) or ("", ""))[1] or c["color2"]
                c["btn_color2"].set_color(c["color2"])
                self._sync_graph_color2()
            c["min"].setEnabled(not g["auto_range"])
            c["max"].setEnabled(not g["auto_range"])
            c["title_pos"].setEnabled(c["show_title"].isChecked())
            self._sync_panel_title_color(kind)
            if kind == "graph":
                self._sync_graph_thresh_box()
            self._on_panel_sensor_changed(kind)
        finally:
            self._panel_loading = False

    def _open_sensor2_picker(self, kind: str, for_name: str = ""):
        c = self._panel_ctrls[kind]
        pick = self._sensor_picker(taken=set(), current=c["sensor2"].currentData() or "", allow_none=True, suggest=[],
                                   for_name=for_name)
        pick.picked.connect(lambda keys, k=kind: self._on_sensor2_picked(keys, k))
        pick.popup_at(c["sensor2"])
        return pick

    def _on_sensor2_picked(self, keys: list, kind: str = "gauge"):
        c = self._panel_ctrls[kind]
        key = keys[0] if keys else ""
        self._make_favorites([key])
        if key and c["sensor2"].findData(key) < 0:
            self._fill_gauge_sensor_combo(c["sensor2"])
        c["sensor2"].setCurrentIndex(max(0, c["sensor2"].findData(key)))

    def _open_panel_picker(self, kind: str, for_name: str | None = None):
        # Clic sur la liste du capteur : la fenêtre « Choisir un capteur », avec « ⌖ à choisir » en tête ; for_name :
        # le titre de la fenêtre (guide d'un bloc neuf : « Capteur 1 »)
        c = self._panel_ctrls[kind]
        key = c["sensor"].currentData() or ""
        label = (c["name1"] if c["duo_on"] else c["title"]).text().strip()
        # Emplacement : les capteurs qui lui ressemblent en tête
        suggest = [] if key else self._slot_suggestions(c["slot_kind"].currentData() or "other", label)
        if for_name is None:
            for_name = "" if key else (label or tr("slot_unnamed"))
        pick = self._sensor_picker(taken=set(), current=key, allow_none=True, suggest=suggest, for_name=for_name)
        pick.picked.connect(lambda keys, k=kind: self._on_panel_picked(k, keys))
        pick.popup_at(c["sensor"])
        return pick

    def _on_panel_picked(self, kind: str, keys: list):
        c = self._panel_ctrls[kind]
        key = keys[0] if keys else ""
        old = c["sensor"].currentData() or ""
        if not key and old:
            # Vidée : elle devient un emplacement, avec le nom du capteur pour étiquette et son genre
            live = (self.available_sensors or {}).get(old) or {}
            shown = resolve_display({"key": old, "hw_name": c.get("hw_name", "")},
                                    self._sensor_entries_by_key().get(old), live)
            name = c["name1"] if c["duo_on"] else c["title"]
            if not name.text().strip():
                name.setText(shown["name"])
            c["slot_kind"].setCurrentIndex(max(0, c["slot_kind"].findData(slot_kind_for_unit(live.get("unit", "")))))
        self._make_favorites([key])
        if key and c["sensor"].findData(key) < 0:
            self._fill_gauge_sensor_combo(c["sensor"])
        c["sensor"].setCurrentIndex(max(0, c["sensor"].findData(key)))

    def _panel_from_ctrl(self, kind: str) -> dict:
        # Réglages lus dans l'éditeur (nettoyés ensuite par clean_gauge / graph / linear_settings)
        c = self._panel_ctrls[kind]
        key = c["sensor"].currentData() or ""
        live = (self.available_sensors or {}).get(key)
        # Nom HWiNFO : celui du capteur en direct, sinon celui gardé avec le favori (la liste montre le nom perso)
        entry = self._sensor_entries_by_key().get(key) or {}
        name = live.get("name", "") if live else ((entry.get("hw_name") or c.get("hw_name", "")) if key else "")
        out = {
            "key": key,
            "hw_name": name or str(c["sensor"].currentText()).split("  (")[0],
            # Affichage du capteur dans ce bloc (clean_display ne garde que ce qui diffère du choix par défaut)
            "display": {"name": (c["name1"] if c["duo_on"] else c["title"]).text(),
                        "decimals": c["decimals"].currentData(),
                        "show_name": c["show_title"].isChecked(), "show_unit": c["unit_cb"].isChecked()},
            "color": c["color"], "title_color": c["title_color"], "value_color": c["value_color"],
        }
        for f, w in c.items():
            if f in PANEL_DISPLAY_CTRLS:
                continue
            if isinstance(w, QComboBox):
                out[f] = w.currentData()
            elif isinstance(w, QCheckBox):
                out[f] = w.isChecked()
            elif isinstance(w, (QDoubleSpinBox, QSlider)):
                out[f] = w.value()
        k2 = c["sensor2"].currentData() or ""
        live2 = (self.available_sensors or {}).get(k2)
        # Même règle que le capteur 1 : nom du capteur en direct, sinon celui gardé avec le favori ou le bloc
        entry2 = self._sensor_entries_by_key().get(k2) or {}
        name2 = live2.get("name", "") if live2 else ((entry2.get("hw_name") or c.get("hw_name2", "")) if k2 else "")
        out["key2"] = k2
        out["hw_name2"] = name2 or (str(c["sensor2"].currentText()).split("  (")[0] if k2 else "")
        out["color_b"] = c["color_b"]
        out["title_text"] = c["title"].text() if c["duo_on"] else c["title_text_kept"]
        out["display2"] = {"name": c["name2"].text(), "decimals": c["decimals2"].currentData(),
                           "show_unit": c["unit2_cb"].isChecked()}
        out["value_color2"] = c["value_color2"]
        out["unit_color"], out["unit_color2"] = c["unit_color"], c["unit_color2"]
        if kind == "gauge":
            model2 = bool((GAUGE_MODEL_COLORS.get(out.get("style", "")) or ("", ""))[1])
            out["color2"] = c["color2"] if c["grad_cb"].isChecked() or model2 else ""
            out["face_color"] = c["face_color"]
        if kind == "graph":
            out["color2"] = c["color2"] if (GRAPH_MODEL_COLORS.get(out.get("style", "")) or ("", ""))[1] else ""
        if not key:
            out["slot"] = {"kind": c["slot_kind"].currentData() or "other"}
        if kind == "graph" and not c["thresh"].isEnabled():
            out["thresh"] = bool(c.get("thresh_user"))      # modèle « Seuils » : le choix de l'utilisateur est gardé
        return out

    def _on_panel_edited(self, kind: str):
        if self._panel_loading:
            return
        row, b = self._current_block()
        if not b or b["type"] != kind:
            return
        c = self._panel_ctrls[kind]
        if kind == "graph" and c["thresh"].isEnabled():
            c["thresh_user"] = c["thresh"].isChecked()      # le choix de l'utilisateur, gardé hors « Seuils »
        b[kind] = PANEL_CLEANERS[kind](self._panel_from_ctrl(kind), b[kind].get("color", PANEL_DEFAULT_COLORS[kind]))
        if kind == "graph":
            self._panel_loading = True
            try:
                self._sync_graph_thresh_box()
            finally:
                self._panel_loading = False
        self._update_block_label(row, b)

    def _sync_graph_thresh_box(self):
        # Modèle « Seuils » : il colore toujours selon les seuils, la case est cochée et grisée ; les autres
        # modèles retrouvent le choix de l'utilisateur
        c = self._panel_ctrls["graph"]
        forced = c["style"].currentData() == "thresholds"
        c["thresh"].setEnabled(not forced)
        c["thresh"].setChecked(True if forced else bool(c.get("thresh_user")))

    def _on_panel_sensor_changed(self, kind: str):
        # Indications : l'unité du capteur choisi (sur la case Unité), et le nom du favori comme nom par défaut
        c = self._panel_ctrls[kind]
        key = c["sensor"].currentData() or ""
        live = (self.available_sensors or {}).get(key)
        s = self._sensor_entries_by_key().get(key)
        shown = resolve_display({"key": key, "hw_name": c.get("hw_name", "")}, s, live)
        c["unit_cb"].setText(shown["unit"] or tr("unit_none_short"))
        c["sensor"].setToolTip(c["sensor"].itemData(c["sensor"].currentIndex(), Qt.ToolTipRole) or "")
        for w in (c["slot_lbl"], c["slot_kind"], c["slot_hint"]):
            w.setVisible(not key)
        c["name1"].setPlaceholderText((shown["default_name"] if key else "") or tr("ph_gauge_title"))
        self._sync_title_placeholder(kind)

    def _sync_title_placeholder(self, kind: str):
        # Indication du texte du titre : deux capteurs, vide = pas de titre ; un capteur, le nom du favori
        c = self._panel_ctrls[kind]
        c["title"].setPlaceholderText(tr("ph_no_title") if c["duo_on"] else c["name1"].placeholderText())

    def _on_panel_sensor2_changed(self, kind: str):
        # Comme le capteur 1 : l'unité du capteur choisi sur la case Unité, le nom du favori comme nom par défaut
        c = self._panel_ctrls[kind]
        key = c["sensor2"].currentData() or ""
        live = (self.available_sensors or {}).get(key)
        s = self._sensor_entries_by_key().get(key)
        shown = resolve_display({"key": key, "hw_name": c.get("hw_name2", "")}, s, live)
        c["unit2_cb"].setText(shown["unit"] or tr("unit_none_short"))
        c["name2"].setPlaceholderText((shown["default_name"] if key else "") or tr("ph_gauge_title"))

    def _pick_panel_color(self, kind: str, field: str):
        c = self._panel_ctrls[kind]
        # Couleur des unités « Par défaut » (vide) : le choix s'ouvre sur celle des chiffres
        start = c[field] or (c.get("value_color2" if field == "unit_color2" else "value_color") or "#FFFFFF")
        color = QColorDialog.getColor(QColor(start), self, tr("dlg_color"))
        if not color.isValid():
            return
        c[field] = color.name()
        c["btn_" + field].set_color(c[field])
        if field in ("unit_color", "unit_color2"):
            c["btn_" + field + "_reset"].setEnabled(True)
        self._on_panel_edited(kind)

    def _shown_sensor_keys_in_order(self) -> list[str]:
        # Capteurs affichés, dans l'ordre des blocs (puis ceux qui ne seraient dans aucun bloc)
        shown = {s["key"]: s for s in self.config.get("selected_sensors", []) if s.get("enabled", True)}
        order = []
        for b in self.config.get("blocks") or []:
            for k in item_keys(b):
                if k in shown and k not in order:
                    order.append(k)
        order += [k for k in shown if k not in order]
        return order

    def _fill_gauge_sensor_combo(self, combo: QComboBox, it: dict | None = None):
        # Choix gardés par la liste du capteur : les favoris (nom personnalisé, puis nom de la source) et le capteur
        # choisi ; elle s'ouvre sur la fenêtre « Choisir un capteur » (PickerCombo)
        wanted = (it or {}).get("key", "") if it is not None else (combo.currentData() or "")
        fallback = (it or {}).get("hw_name", "") if it is not None else ""
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(tr("gauge_no_sensor"), "")
        mine = self._shown_sensor_keys_in_order()
        _row, cur = self._current_block() if self.blocks_list is not None else (-1, None)
        for key in mine:
            # Liste fermée : le nom seul (« aussi dans… » n'y tiendrait pas) ; le détail est dans l'infobulle
            combo.addItem(self._sensor_label(key) + self._source_suffix(key), key)
            combo.setItemData(combo.count() - 1, self._choice_label(key, cur), Qt.ToolTipRole)
        if wanted and combo.findData(wanted) < 0:
            combo.addItem(fallback or wanted, wanted)  # capteur absent pour l'instant : on le garde
        combo.setCurrentIndex(max(0, combo.findData(wanted)))
        combo.setToolTip(combo.itemData(combo.currentIndex(), Qt.ToolTipRole) or "")
        combo.blockSignals(False)
        # Liste de capteurs : champ plus large que les autres listes, et sa liste ouverte à la taille des noms
        combo.setProperty("cek_wide", True)
        combo.setMaximumWidth(FIELD_CAP_WIDE)

    # -- horloge et date (réglages dans l'éditeur de leur bloc)
    def _dt_preview(self, lbl: QLabel | None = None) -> QLabel:
        lbl = lbl if lbl is not None else QLabel("")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setMinimumHeight(48)
        return lbl

    def _build_clock_editor(self) -> QWidget:
        page = QWidget()
        layout = QFormLayout(page)
        layout.setRowWrapPolicy(QFormLayout.WrapLongRows)
        layout.setSpacing(10)
        clk = dt_settings(self.config.get("blocks"), "clock")
        self.clock_font_combo = FontCombo()
        self.clock_font_combo.set_family(clk["font_family"])
        self.clock_size_spin = QSpinBox()
        self.clock_size_spin.setRange(*CLOCK_SIZE_RANGE)
        self.clock_size_spin.setSuffix(" pt")
        self.clock_size_spin.setToolTip(tr("tip_text_size"))
        self.clock_size_spin.setValue(clk["font_size"])
        self.clock_color = clk["font_color"]
        self.btn_clock_color = self._make_color_btn(self.clock_color, "text")
        self.btn_clock_color.clicked.connect(lambda: self._pick_color("clock"))
        self.clock_bold_cb = QCheckBox(tr("cb_text_bold"))
        self.clock_bold_cb.setChecked(clk["bold"])
        self.clock_italic_cb = QCheckBox(tr("cb_text_italic"))
        self.clock_italic_cb.setToolTip(tr("tip_clock_italic"))
        self.clock_italic_cb.setChecked(clk["italic"])
        self.clock_spacing_spin = spacing_spin()
        self.clock_spacing_spin.setValue(clk["letter_spacing"])
        self.clock_glow_slider, clock_glow_row = glow_slider_row()
        self.clock_glow_slider.setValue(clk["glow"])
        self.clock_halo_cb = halo_checkbox(self.clock_glow_slider)
        self.clock_halo_cb.setChecked(clk["halo"])
        clock_glow_row.addWidget(self.clock_halo_cb)
        self.clock_hard_cb = hard_shadow_checkbox(self.clock_glow_slider, self.clock_halo_cb)
        self.clock_hard_cb.setChecked(clk["hard_shadow"])
        # Modèle : texte, 7 segments, aiguilles, tubes Nixie, viseur ou horloge dessinée ; chacun montre ses lignes
        self.clock_style_combo = QComboBox()
        for code in models_in_order(CLOCK_STYLES, "clock_style_"):
            self.clock_style_combo.addItem(tr("clock_style_" + code), code)
        self.clock_style_combo.setCurrentIndex(max(0, self.clock_style_combo.findData(clk["style"])))
        self.clock_light_cb = QCheckBox(tr("cb_clock_light_minutes"))
        self.clock_light_cb.setChecked(clk["light_minutes"])
        self.clock_light_cb.setToolTip(tr("tip_clock_light_minutes"))
        # Couleurs facultatives : gardées même décochées, pour revenir au même choix
        self.clock_color2 = clk["color2"] or QColor(clk["font_color"]).darker(170).name()
        self.clock_grad_cb = QCheckBox(tr("cb_clock_gradient"))
        self.clock_grad_cb.setChecked(bool(clk["color2"]))
        self.btn_clock_color2 = self._make_color_btn(self.clock_color2, "text")
        self.btn_clock_color2.clicked.connect(lambda: self._pick_color("clock2"))
        self.clock_outline_spin = QSpinBox()
        self.clock_outline_spin.setRange(*CLOCK_OUTLINE_RANGE)
        self.clock_outline_spin.setSuffix(" px")
        self.clock_outline_spin.setValue(clk["outline"])
        self.clock_outline_color = clk["outline_color"]
        self.btn_clock_outline = self._make_color_btn(self.clock_outline_color, "surface")
        self.btn_clock_outline.clicked.connect(lambda: self._pick_color("clock_outline"))
        self.clock_seg_off_slider = QSlider(Qt.Horizontal)
        self.clock_seg_off_slider.setRange(*SEG_OFF_RANGE)
        self.clock_seg_off_slider.setValue(clk["seg_off"])
        self.clock_seg_off_slider.setToolTip(tr("tip_clock_seg_off"))
        seg_off_lbl = QLabel(f"{clk['seg_off']} %")
        seg_off_lbl.setMinimumWidth(48)
        self.clock_seg_off_slider.valueChanged.connect(lambda v: seg_off_lbl.setText(f"{v} %"))
        self.clock_plate = clk["seg_plate"] or "#B9C4A8"
        self.clock_plate_cb = QCheckBox(tr("cb_clock_plate"))
        self.clock_plate_cb.setChecked(bool(clk["seg_plate"]))
        self.clock_plate_cb.setToolTip(tr("tip_clock_plate"))
        self.btn_clock_plate = self._make_color_btn(self.clock_plate, "surface")
        self.btn_clock_plate.clicked.connect(lambda: self._pick_color("clock_plate"))

        # Horloge à aiguilles : chiffres du cadran, guichet de date, couleur de la trotteuse
        self.clock_num_combo = QComboBox()
        for code in CLOCK_NUMERALS:
            self.clock_num_combo.addItem(tr("clock_num_" + code), code)
        self.clock_num_combo.setCurrentIndex(max(0, self.clock_num_combo.findData(clk["numerals"])))
        self.clock_date_cb = QCheckBox(tr("cb_clock_date_window"))
        self.clock_date_cb.setChecked(clk["date_window"])
        self.clock_second = clk["second_color"]
        self.btn_clock_second = self._make_color_btn(self.clock_second, "text")
        self.btn_clock_second.clicked.connect(lambda: self._pick_color("clock_second"))

        def line(*widgets):
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(0, 0, 0, 0)
            for wdg in widgets:
                lay.addWidget(wdg)
            lay.addStretch(1)
            return row
        style_row = line(self.clock_bold_cb, self.clock_italic_cb)
        grad_row = line(self.clock_grad_cb, self.btn_clock_color2)
        outline_row = line(self.clock_outline_spin, self.btn_clock_outline)
        seg_off_row = QWidget()
        so_lay = QHBoxLayout(seg_off_row)
        so_lay.setContentsMargins(0, 0, 0, 0)
        so_lay.addWidget(self.clock_seg_off_slider)
        so_lay.addWidget(seg_off_lbl)
        plate_row = line(self.clock_plate_cb, self.btn_clock_plate)
        second_row = line(self.btn_clock_second, QLabel(tr("lbl_clock_second")))
        # Horloges dessinées : date écrite par le modèle, heures du lever et du coucher (« Jour et nuit »)
        self.clock_in_date_cb = QCheckBox(tr("cb_clock_in_date"))
        self.clock_in_date_cb.setToolTip(tr("tip_clock_in_date"))
        self.clock_in_date_cb.setChecked(bool(clk.get("date_in_clock", True)))
        self.clock_rise_spin, self.clock_set_spin = QSpinBox(), QSpinBox()
        for sp, v in ((self.clock_rise_spin, clk.get("sunrise", 6)), (self.clock_set_spin, clk.get("sunset", 18))):
            sp.setRange(0, 23)
            sp.setSuffix(" h")
            sp.setToolTip(tr("tip_clock_daylight"))
        self.clock_rise_spin.setMaximum(22)
        self.clock_set_spin.setMinimum(1)
        self.clock_rise_spin.setValue(int(clk.get("sunrise", 6)))
        self.clock_set_spin.setValue(int(clk.get("sunset", 18)))
        # Le coucher vient toujours après le lever : chaque champ borne l'autre
        self.clock_rise_spin.valueChanged.connect(lambda v: self.clock_set_spin.setMinimum(v + 1))
        self.clock_set_spin.valueChanged.connect(lambda v: self.clock_rise_spin.setMaximum(v - 1))
        self.clock_set_spin.setMinimum(self.clock_rise_spin.value() + 1)
        self.clock_rise_spin.setMaximum(self.clock_set_spin.value() - 1)
        daylight_row = line(self.clock_rise_spin, QLabel("→"), self.clock_set_spin)
        self.clock_seconds_cb = QCheckBox(tr("cb_show_seconds"))
        self.clock_seconds_cb.setChecked(bool(clk.get("show_seconds", False)))
        self.clock_format_combo = QComboBox()
        self.clock_format_combo.addItem(tr("fmt_24h"), "24h")
        self.clock_format_combo.addItem(tr("fmt_12h"), "12h")
        self.clock_format_combo.setCurrentIndex(max(0, self.clock_format_combo.findData(
            self.config.get("hour_format", "24h"))))
        self.clock_preview = self._dt_preview(ClockFace(""))
        self.clock_models_btn = ModelButton(self.clock_style_combo, lambda: self._open_models_window("clock"))
        self._panel_section(layout, "sec_model", first=True)
        layout.addRow(tr("row_model"), self.clock_models_btn)
        self._panel_section(layout, "sec_look")
        layout.addRow(tr("lbl_font"), self.clock_font_combo)
        layout.addRow(tr("row_text_size"), self.clock_size_spin)
        layout.addRow(tr("row_text_color"), self.btn_clock_color)
        layout.addRow(tr("row_style"), style_row)
        layout.addRow(tr("lbl_letter_spacing"), self.clock_spacing_spin)
        layout.addRow(tr("row_text_glow"), clock_glow_row)
        layout.addRow(tr("row_text_shadow"), self.clock_hard_cb)
        layout.addRow(tr("row_clock_weights"), self.clock_light_cb)
        layout.addRow(tr("row_gradient"), grad_row)
        layout.addRow(tr("row_clock_outline"), outline_row)
        layout.addRow(tr("row_clock_seg_off"), seg_off_row)
        layout.addRow(tr("row_clock_plate"), plate_row)
        layout.addRow(tr("row_clock_numerals"), self.clock_num_combo)
        layout.addRow(tr("row_clock_date_window"), self.clock_date_cb)
        layout.addRow(tr("row_clock_second"), second_row)
        layout.addRow(tr("row_clock_in_date"), self.clock_in_date_cb)
        layout.addRow(tr("row_clock_daylight"), daylight_row)
        self._clock_model_rows = (self.clock_in_date_cb, daylight_row, grad_row, self.clock_font_combo, style_row,
                                  self.clock_spacing_spin)
        self.clock_style_combo.currentIndexChanged.connect(lambda *_a: self._apply_clock_model_colors())
        self._clock_form = layout
        self._clock_text_rows = (self.clock_light_cb, grad_row, outline_row)
        self._clock_seg_rows = (seg_off_row, plate_row)
        self._clock_analog_rows = (self.clock_num_combo, self.clock_date_cb, second_row)
        # Format 12 h / 24 h : réglage général, dans l'onglet Système ; une ligne le rappelle ici. Les secondes,
        # comme le jour de la date, juste au-dessus de l'aperçu qu'elles changent
        self._panel_section(layout, "sec_display")
        layout.addRow("", self._info_label("hint_time_format_moved"))
        layout.addRow(tr("row_seconds"), self.clock_seconds_cb)
        layout.addRow(tr("row_preview"), self.clock_preview)
        for sig in (self.clock_font_combo.currentFontChanged, self.clock_size_spin.valueChanged,
                    self.clock_bold_cb.toggled, self.clock_spacing_spin.valueChanged,
                    self.clock_seconds_cb.toggled,
                    self.clock_format_combo.currentIndexChanged, self.clock_style_combo.currentIndexChanged,
                    self.clock_italic_cb.toggled, self.clock_light_cb.toggled, self.clock_grad_cb.toggled,
                    self.clock_outline_spin.valueChanged, self.clock_seg_off_slider.valueChanged,
                    self.clock_plate_cb.toggled, self.clock_num_combo.currentIndexChanged,
                    self.clock_date_cb.toggled, self.clock_in_date_cb.toggled, self.clock_rise_spin.valueChanged,
                    self.clock_set_spin.valueChanged, self.clock_glow_slider.valueChanged,
                    self.clock_halo_cb.toggled, self.clock_hard_cb.toggled):
            sig.connect(lambda *_a: self._update_dt_previews())
        self._sync_clock_rows()
        return page

    def _sync_clock_rows(self):
        # Lignes propres au style choisi : graisses, dégradé, contour (texte) ; éteints (7 segments, tubes, viseur) ;
        # plaque, cadran, socle ou fond (tous sauf le texte) ; chiffres, date, trotteuse (aiguilles). Les lignes
        # communes prennent le nom qui va au style
        form = self._clock_form
        if form is None:
            return
        st = self.clock_style_combo.currentData() or "text"
        model = st in CLOCK_MODEL_COLORS
        seg_off_row, plate_row = self._clock_seg_rows
        for wdg in self._clock_text_rows:
            form.setRowVisible(wdg, st == "text")
        form.setRowVisible(seg_off_row, st in CLOCK_GHOST_STYLES)
        form.setRowVisible(plate_row, st != "text" and not model)
        # Horloge dessinée : ses polices à elle (police, style et espacement masqués), sa 2e couleur, la date pour
        # celles qui l'écrivent, le lever et le coucher pour « Jour et nuit »
        in_date, daylight, grad_row, font_w, style_row, spacing = self._clock_model_rows
        model2 = model and bool(CLOCK_MODEL_COLORS[st][1])
        form.setRowVisible(grad_row, st == "text" or model2)
        glbl = form.labelForField(grad_row)
        if glbl is not None:
            glbl.setText(tr("row_gauge_color2" if model2 else "row_gradient"))
        self.clock_grad_cb.setVisible(not model2)
        for wdg in (font_w, style_row, spacing):
            form.setRowVisible(wdg, not model)
        form.setRowVisible(in_date, st in CLOCK_DATE_MODELS)
        form.setRowVisible(daylight, st == "day_night")
        for wdg in self._clock_analog_rows:
            form.setRowVisible(wdg, st == "analog")
        names = ((plate_row, {"analog": "row_clock_face", "nixie": "row_clock_base",
                              "scope": "row_clock_scope_bg"}.get(st, "row_clock_plate")),
                 (seg_off_row, {"nixie": "row_clock_ghost", "scope": "row_clock_ticks_off"}.get(
                     st, "row_clock_seg_off")))
        for wdg, key in names:
            lbl = form.labelForField(wdg)
            if lbl is not None:
                lbl.setText(tr(key))
        self.clock_plate_cb.setText(tr("cb_clock_plate" if st == "seg7" else "cb_clock_show_color"))
        self.btn_clock_color2.setEnabled(model2 or self.clock_grad_cb.isChecked())
        self.btn_clock_outline.setEnabled(self.clock_outline_spin.value() > 0)
        self.btn_clock_plate.setEnabled(self.clock_plate_cb.isChecked())

    def _apply_clock_model_colors(self):
        # Une horloge dessinée choisie : elle pose sa couleur et sa 2e couleur (modifiables ensuite)
        if self._dt_loading:
            return
        cols = CLOCK_MODEL_COLORS.get(self.clock_style_combo.currentData() or "")
        if not cols:
            return
        self.clock_color = cols[0]
        self.btn_clock_color.set_color(self.clock_color)
        if cols[1]:
            self.clock_color2 = cols[1]
            self.btn_clock_color2.set_color(self.clock_color2)

    def _clock_fields(self) -> dict:
        # Réglages de l'horloge lus dans les champs (enregistrés dans son bloc, et pour l'aperçu)
        return {
            "font_family": self.clock_font_combo.family(),
            "font_size": self.clock_size_spin.value(),
            "font_color": self.clock_color,
            "bold": self.clock_bold_cb.isChecked(),
            "letter_spacing": self.clock_spacing_spin.value(),
            "glow": self.clock_glow_slider.value(),
            "halo": self.clock_halo_cb.isChecked(),
            "hard_shadow": self.clock_hard_cb.isChecked(),
            "show_seconds": self.clock_seconds_cb.isChecked(),
            "style": self.clock_style_combo.currentData() or "text",
            "italic": self.clock_italic_cb.isChecked(),
            "light_minutes": self.clock_light_cb.isChecked(),
            "color2": self.clock_color2 if self.clock_grad_cb.isChecked() or (CLOCK_MODEL_COLORS.get(
                self.clock_style_combo.currentData() or "") or ("", ""))[1] else "",
            "outline": self.clock_outline_spin.value(),
            "outline_color": self.clock_outline_color,
            "seg_off": self.clock_seg_off_slider.value(),
            "seg_plate": self.clock_plate if self.clock_plate_cb.isChecked() else "",
            "numerals": self.clock_num_combo.currentData() or "4",
            "date_window": self.clock_date_cb.isChecked(),
            "second_color": self.clock_second,
            "date_in_clock": self.clock_in_date_cb.isChecked(),
            "sunrise": self.clock_rise_spin.value(),
            "sunset": self.clock_set_spin.value(),
        }

    def _build_date_editor(self) -> QWidget:
        page = QWidget()
        layout = QFormLayout(page)
        layout.setRowWrapPolicy(QFormLayout.WrapLongRows)
        layout.setSpacing(10)
        dt_cfg = dt_settings(self.config.get("blocks"), "date")
        self.date_font_combo = FontCombo()
        self.date_font_combo.set_family(dt_cfg["font_family"])
        self.date_size_spin = QSpinBox()
        self.date_size_spin.setRange(*DATE_SIZE_RANGE)
        self.date_size_spin.setSuffix(" pt")
        self.date_size_spin.setToolTip(tr("tip_text_size"))
        self.date_size_spin.setValue(int(dt_cfg.get("font_size", 10)))
        self.date_color = dt_cfg.get("font_color", "#CBD5E1")
        self.btn_date_color = self._make_color_btn(self.date_color, "text")
        self.btn_date_color.clicked.connect(lambda: self._pick_color("date"))
        self.date_bold_cb = QCheckBox(tr("cb_text_bold"))
        self.date_bold_cb.setChecked(dt_cfg["bold"])
        self.date_spacing_spin = spacing_spin()
        self.date_spacing_spin.setValue(dt_cfg["letter_spacing"])
        self.date_glow_slider, date_glow_row = glow_slider_row()
        self.date_glow_slider.setValue(dt_cfg["glow"])
        self.date_halo_cb = halo_checkbox(self.date_glow_slider)
        self.date_halo_cb.setChecked(dt_cfg["halo"])
        date_glow_row.addWidget(self.date_halo_cb)
        self.date_hard_cb = hard_shadow_checkbox(self.date_glow_slider, self.date_halo_cb)
        self.date_hard_cb.setChecked(dt_cfg["hard_shadow"])
        self.date_weekday_cb = QCheckBox(tr("cb_date_weekday"))
        self.date_weekday_cb.setChecked(bool(dt_cfg.get("show_weekday", True)))
        self.date_format_combo = QComboBox()
        for code in DATE_FORMATS:
            self.date_format_combo.addItem(tr("date_fmt_" + code), code)
        self.date_format_combo.setCurrentIndex(
            max(0, self.date_format_combo.findData(self.config.get("date_format", DATE_FORMAT_DEFAULT))))
        self.date_preview = self._dt_preview()
        self._panel_section(layout, "sec_look", first=True)
        layout.addRow(tr("lbl_font"), self.date_font_combo)
        layout.addRow(tr("row_text_size"), self.date_size_spin)
        layout.addRow(tr("row_text_color"), self.btn_date_color)
        layout.addRow(tr("row_style"), self.date_bold_cb)
        layout.addRow(tr("lbl_letter_spacing"), self.date_spacing_spin)
        layout.addRow(tr("row_text_glow"), date_glow_row)
        layout.addRow(tr("row_text_shadow"), self.date_hard_cb)
        # Format de la date : réglage général, dans l'onglet Système
        self._panel_section(layout, "sec_display")
        layout.addRow("", self._info_label("hint_date_format_moved"))
        # Sens du texte
        self.date_rotate_cb = QCheckBox(tr("cb_text_rotate"))
        self.date_rotate_cb.setToolTip(tr("tip_text_rotate"))
        self.date_rotate_cb.setChecked(bool(dt_cfg.get("rotate")))
        # Retourner : seulement pour un texte vertical
        self.date_flip_cb = QCheckBox(tr("cb_text_flip"))
        self.date_flip_cb.setToolTip(tr("tip_text_flip"))
        self.date_flip_cb.setChecked(bool(dt_cfg.get("flip")))
        self.date_flip_cb.setEnabled(bool(dt_cfg.get("rotate")))
        self.date_rotate_cb.toggled.connect(self.date_flip_cb.setEnabled)
        layout.addRow(tr("row_date_weekday"), self.date_weekday_cb)
        layout.addRow(tr("row_preview"), self.date_preview)
        for sig in (self.date_font_combo.currentFontChanged, self.date_size_spin.valueChanged,
                    self.date_bold_cb.toggled, self.date_spacing_spin.valueChanged,
                    self.date_weekday_cb.toggled,
                    self.date_format_combo.currentIndexChanged):
            sig.connect(lambda *_a: self._update_dt_previews())
        return page

    def _load_dt_editor(self, kind: str):
        # Champs de l'horloge ou de la date remis aux réglages de leur bloc (bloc ajouté : réglages d'origine)
        st = dt_settings(self.config.get("blocks"), kind)
        self._dt_loading = True
        try:
            self._load_dt_fields(kind, st)
        finally:
            self._dt_loading = False
        self._update_dt_previews()

    def _load_dt_fields(self, kind: str, st: dict):
        if kind == "clock":
            self.clock_font_combo.set_family(st["font_family"])
            self.clock_size_spin.setValue(st["font_size"])
            self.clock_color = st["font_color"]
            self.btn_clock_color.set_color(self.clock_color)
            self.clock_bold_cb.setChecked(st["bold"])
            self.clock_spacing_spin.setValue(st["letter_spacing"])
            self.clock_glow_slider.setValue(st["glow"])
            self.clock_halo_cb.setChecked(st["halo"])
            self.clock_hard_cb.setChecked(st["hard_shadow"])
            self.clock_seconds_cb.setChecked(st["show_seconds"])
            self.clock_style_combo.setCurrentIndex(max(0, self.clock_style_combo.findData(st["style"])))
            self.clock_italic_cb.setChecked(st["italic"])
            self.clock_light_cb.setChecked(st["light_minutes"])
            if st["color2"]:
                self.clock_color2 = st["color2"]
                self.btn_clock_color2.set_color(self.clock_color2)
            self.clock_grad_cb.setChecked(bool(st["color2"]))
            self.clock_outline_spin.setValue(st["outline"])
            self.clock_outline_color = st["outline_color"]
            self.btn_clock_outline.set_color(self.clock_outline_color)
            self.clock_seg_off_slider.setValue(st["seg_off"])
            if st["seg_plate"]:
                self.clock_plate = st["seg_plate"]
                self.btn_clock_plate.set_color(self.clock_plate)
            self.clock_plate_cb.setChecked(bool(st["seg_plate"]))
            self.clock_in_date_cb.setChecked(st["date_in_clock"])
            self.clock_rise_spin.setMaximum(22)         # bornes de l'un par l'autre levées le temps du chargement
            self.clock_set_spin.setMinimum(1)
            self.clock_rise_spin.setValue(st["sunrise"])
            self.clock_set_spin.setValue(st["sunset"])
            self.clock_set_spin.setMinimum(st["sunrise"] + 1)
            self.clock_rise_spin.setMaximum(st["sunset"] - 1)
            self.clock_num_combo.setCurrentIndex(max(0, self.clock_num_combo.findData(st["numerals"])))
            self.clock_date_cb.setChecked(st["date_window"])
            self.clock_second = st["second_color"]
            self.btn_clock_second.set_color(self.clock_second)
        else:
            self.date_font_combo.set_family(st["font_family"])
            self.date_size_spin.setValue(st["font_size"])
            self.date_color = st["font_color"]
            self.btn_date_color.set_color(self.date_color)
            self.date_bold_cb.setChecked(st["bold"])
            self.date_spacing_spin.setValue(st["letter_spacing"])
            self.date_glow_slider.setValue(st["glow"])
            self.date_halo_cb.setChecked(st["halo"])
            self.date_hard_cb.setChecked(st["hard_shadow"])
            self.date_weekday_cb.setChecked(st["show_weekday"])
            self.date_rotate_cb.setChecked(st["rotate"])
            self.date_flip_cb.setChecked(st["flip"])
            self.date_flip_cb.setEnabled(st["rotate"])

    def _update_dt_previews(self):
        # Aperçu de l'horloge et de la date avec la police, la taille (plafonnée) et la couleur choisies
        if self.date_preview is None or self.clock_preview is None:
            return
        now = datetime.now()
        for lbl, combo, spin, bold, spacing, color, text in (
            (self.clock_preview, self.clock_font_combo, self.clock_size_spin, self.clock_bold_cb,
             self.clock_spacing_spin, self.clock_color,
             format_overlay_time(now, self.clock_seconds_cb.isChecked(),
                                 self.clock_format_combo.currentData() or "24h")),
            (self.date_preview, self.date_font_combo, self.date_size_spin, self.date_bold_cb,
             self.date_spacing_spin, self.date_color,
             format_overlay_date(now, self.date_weekday_cb.isChecked(),
                                 fmt=self.date_format_combo.currentData() or DATE_FORMAT_DEFAULT)),
        ):
            clock = lbl is self.clock_preview
            italic = clock and self.clock_italic_cb.isChecked()
            lbl.setFont(styled_font(combo.family(), min(28.0, float(spin.value())), bold.isChecked(), spacing.value(),
                                    italic))
            lbl.setText(text)
            lbl.setStyleSheet(f"color: {color}; background-color: #11151E; border-radius: 6px; padding: 4px;")
            if clock:
                lbl.set_time(now)
                lbl.set_clock_style(self._clock_fields(), min(1.0, 28.0 / max(1.0, float(spin.value()))))
        self._sync_clock_rows()

    # ----- Bloc de texte (onglet Contenu) : texte libre, police, taille, style, couleur, alignements --------
    # Chaque modification est aussitôt écrite dans block["text"] ; police vide = celle des capteurs

    def _sensors_font_family(self) -> str:
        return (self.config.get("sensors_style") or {}).get("font_family") or "Segoe UI"

    def _build_text_editor(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setSpacing(10)
        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText(tr("ph_text_block"))
        self.text_edit.setMinimumHeight(90)
        self.text_edit.setMaximumHeight(170)
        self.text_edit.textChanged.connect(self._on_text_typed)
        self._panel_section(form, "sec_text", first=True)
        form.addRow(tr("row_text_text"), self.text_edit)
        # Limite atteinte : le surplus est coupé dans le champ et cette note le dit
        self.text_limit_note = WrapLabel(tr("text_limit_note", n=TEXT_MAX_CHARS))
        self.text_limit_note.setStyleSheet(f"color: {TEXT_LIMIT_NOTE_COLOR};")
        self.text_limit_note.hide()
        form.addRow("", self.text_limit_note)
        self.text_font_combo = FontCombo()
        self.text_font_combo.currentFontChanged.connect(self._on_text_font_picked)
        self.btn_text_font_default = QPushButton(tr("font_default_sensors"))
        self.btn_text_font_default.setToolTip(tr("tip_text_font_default"))
        self.btn_text_font_default.clicked.connect(self._on_text_font_default)
        frow = FlowRow()
        frow.add(self.text_font_combo, stretch=True)      # s'élargit dans un panneau large
        frow.add(self.btn_text_font_default)
        self._panel_section(form, "sec_look")
        form.addRow(tr("lbl_font"), frow)
        self.text_size_spin = QSpinBox()
        self.text_size_spin.setRange(*TEXT_SIZE_RANGE)
        self.text_size_spin.setSuffix(" pt")
        self.text_size_spin.setToolTip(tr("tip_text_size"))
        self.text_size_spin.valueChanged.connect(lambda *_a: self._on_text_edited())
        form.addRow(tr("row_text_size"), self.text_size_spin)
        # Police, taille, couleur, style, espacement : l'ordre de l'horloge et de la date
        self.text_color = TEXT_DEFAULT_COLOR
        self.btn_text_color = self._make_color_btn(self.text_color, "text")
        self.btn_text_color.clicked.connect(self._pick_text_color)
        form.addRow(tr("row_text_color"), self.btn_text_color)
        self.text_bold_cb = QCheckBox(tr("cb_text_bold"))
        self.text_italic_cb = QCheckBox(tr("cb_text_italic"))
        srow = FlowRow()
        srow.add(self.text_bold_cb)
        srow.add(self.text_italic_cb)
        form.addRow(tr("row_style"), srow)
        self.text_spacing_spin = spacing_spin()
        form.addRow(tr("lbl_letter_spacing"), self.text_spacing_spin)
        self.text_align_combo = QComboBox()
        for code in TEXT_ALIGNS:
            self.text_align_combo.addItem(tr("align_" + code), code)
        self.text_valign_combo = QComboBox()
        for code in TEXT_VALIGNS:
            self.text_valign_combo.addItem(tr("valign_" + code), code)
        # Alignement, position verticale et sens : dans MISE EN PAGE, avec ceux des autres blocs
        self.text_wrap_cb = QCheckBox(tr("cb_text_wrap"))
        self.text_wrap_cb.setToolTip(tr("tip_text_wrap"))
        form.addRow(tr("row_text_wrap"), self.text_wrap_cb)
        self.text_rotate_cb = QCheckBox(tr("cb_text_rotate"))
        self.text_rotate_cb.setToolTip(tr("tip_text_rotate"))
        self.text_flip_cb = QCheckBox(tr("cb_text_flip"))
        self.text_flip_cb.setToolTip(tr("tip_text_flip"))
        # Tourné, le texte ne revient pas à la ligne : la case est grisée ; Retourner ne vaut que pour lui
        self.text_rotate_cb.toggled.connect(lambda on: self.text_wrap_cb.setEnabled(not on))
        self.text_rotate_cb.toggled.connect(self.text_flip_cb.setEnabled)
        for w in (self.text_bold_cb, self.text_italic_cb, self.text_wrap_cb, self.text_rotate_cb, self.text_flip_cb):
            w.toggled.connect(lambda *_a: self._on_text_edited())
        for w in (self.text_align_combo, self.text_valign_combo):
            w.currentIndexChanged.connect(lambda *_a: self._on_text_edited())
        self.text_spacing_spin.valueChanged.connect(lambda *_a: self._on_text_edited())
        form.addRow("", self._info_label("hint_text_scale"))
        self._text_font_family = ""
        return page

    def _load_text_editor(self, b: dict):
        t = clean_text_settings(b.get("text"))
        self._text_loading = True
        try:
            if self.text_edit.toPlainText() != t["text"]:
                self.text_edit.setPlainText(t["text"])
            self.text_limit_note.setVisible(len(t["text"]) >= TEXT_MAX_CHARS)
            self._text_font_family = t["font_family"]
            self.text_font_combo.set_family(t["font_family"] or self._sensors_font_family())
            self.btn_text_font_default.setEnabled(bool(t["font_family"]))
            self.text_size_spin.setValue(t["font_size"])
            self.text_bold_cb.setChecked(t["bold"])
            self.text_spacing_spin.setValue(t["letter_spacing"])
            self.text_italic_cb.setChecked(t["italic"])
            self.text_color = t["color"]
            self.btn_text_color.set_color(t["color"])
            self.text_align_combo.setCurrentIndex(max(0, self.text_align_combo.findData(t["align"])))
            self.text_valign_combo.setCurrentIndex(max(0, self.text_valign_combo.findData(t["valign"])))
            self.text_wrap_cb.setChecked(t["wrap"])
            self.text_rotate_cb.setChecked(t["rotate"])
            self.text_wrap_cb.setEnabled(not t["rotate"])
            self.text_flip_cb.setChecked(t["flip"])
            self.text_flip_cb.setEnabled(t["rotate"])
        finally:
            self._text_loading = False

    def _text_from_ctrl(self) -> dict:
        return {
            "text": self.text_edit.toPlainText(),
            "font_family": self._text_font_family,
            "font_size": self.text_size_spin.value(),
            "bold": self.text_bold_cb.isChecked(),
            "letter_spacing": self.text_spacing_spin.value(),
            "italic": self.text_italic_cb.isChecked(),
            "color": self.text_color,
            "align": self.text_align_combo.currentData(),
            "valign": self.text_valign_combo.currentData(),
            "wrap": self.text_wrap_cb.isChecked(),
            "rotate": self.text_rotate_cb.isChecked(),
            "flip": self.text_flip_cb.isChecked(),
        }

    def _on_text_edited(self):
        if self._text_loading:
            return
        row, b = self._current_block()
        if not b or b["type"] != "text":
            return
        old = b.get("text") if isinstance(b.get("text"), dict) else {}
        new = clean_text_settings(self._text_from_ctrl())
        if any(new.get(k) != old.get(k) for k in TEXT_HEIGHT_KEYS):
            # Texte, police, taille, gras, italique ou retour à la ligne changés : vérifié après l'envoi à l'overlay,
            # s'il ne tient plus le bloc s'allonge (_grow_text_blocks), même s'il avait été rapetissé exprès
            new["user_height"] = False
            self._text_grow_ids.add(b["id"])
        else:
            # Couleur ou alignement : la hauteur nécessaire ne change pas ; un bloc rapetissé exprès le reste
            new["user_height"] = bool(old.get("user_height"))
        b["text"] = new
        self._update_block_label(row, b)

    def _on_text_typed(self):
        # Le champ de texte (QPlainTextEdit) n'est pas branché par _hook_changes : il demande lui-même l'application
        if self._text_loading:
            return
        self._cap_text_edit()
        self._on_text_edited()
        self._schedule_live_apply(300)

    def _cap_text_edit(self):
        # Au-delà de TEXT_MAX_CHARS, le surplus est retiré du champ lui-même (le curseur reste à sa place), et une
        # note le dit sous le champ
        ed = self.text_edit
        txt = ed.toPlainText()
        if len(txt) > TEXT_MAX_CHARS:
            pos = min(ed.textCursor().position(), TEXT_MAX_CHARS)
            ed.blockSignals(True)
            try:
                ed.setPlainText(txt[:TEXT_MAX_CHARS])
                cur = ed.textCursor()
                cur.setPosition(pos)
                ed.setTextCursor(cur)
            finally:
                ed.blockSignals(False)
        self.text_limit_note.setVisible(len(ed.toPlainText()) >= TEXT_MAX_CHARS)

    def _on_text_font_picked(self, font):
        if self._text_loading:
            return
        self._text_font_family = font.family()
        self.btn_text_font_default.setEnabled(True)
        self._on_text_edited()

    def _on_text_font_default(self):
        # Retour à la police des capteurs
        self._text_font_family = ""
        self._text_loading = True
        try:
            self.text_font_combo.set_family(self._sensors_font_family())
        finally:
            self._text_loading = False
        self.btn_text_font_default.setEnabled(False)
        self._on_text_edited()

    def _pick_text_color(self):
        color = QColorDialog.getColor(QColor(self.text_color), self, tr("dlg_color"))
        if not color.isValid():
            return
        self.text_color = color.name()
        self.btn_text_color.set_color(self.text_color)
        self._on_text_edited()
