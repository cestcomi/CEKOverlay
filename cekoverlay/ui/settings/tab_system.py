# Onglet Système : langue, formats, animations, démarrage avec Windows, raccourci global, sources de capteurs

import traceback

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.config import (
    AUTOSTART_DELAY_RANGE,
    autostart_other_program,
    clean_sources_config,
    is_autostart_enabled,
)
from cekoverlay.paths import log_once
from cekoverlay.sources.base import SENSOR_SOURCES
from cekoverlay.texts import LANGUAGE_NAMES, format_value, get_language, get_number_format, tr
from cekoverlay.ui.panels import SOURCE_OFF_COLOR
from cekoverlay.ui.plan_parts import section_heading
from cekoverlay.ui.settings.base import SYSTEM_TAB_INDEX
from cekoverlay.ui.theme import (
    FIT_OVER_COLOR,
    HOTKEY_BAD_COLOR,
    HOTKEY_OK_COLOR,
    HOTKEY_TEXT_MAX_W,
    INFO_TEXT_COLOR,
    INFO_TEXT_STYLE,
    MUTED_TEXT_COLOR,
)
from cekoverlay.ui.widgets import FIELD_CAP_WIDE, HotkeyEdit, WrapLabel, slider_row
from cekoverlay.winapi import clean_hotkey


class SystemTabMixin:
    # Méthodes de SettingsDialog (self = la fenêtre des réglages), réunies par onglet

    def _build_system_tab(self) -> QWidget:
        tab = QWidget()
        layout = QFormLayout(tab)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)
        win = self.config["window"]

        self.lang_combo = QComboBox()
        for code, label in LANGUAGE_NAMES.items():
            self.lang_combo.addItem(label, code)
        self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(get_language())))
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)

        # Format des nombres : séparateur décimal et des milliers, avec un exemple
        nf = get_number_format()
        self._shown_nf = dict(nf)               # format avec lequel la fenêtre a été construite
        self.dec_sep_combo = QComboBox()
        self.dec_sep_combo.addItem(tr("num_dec_point"), "point")
        self.dec_sep_combo.addItem(tr("num_dec_comma"), "comma")
        self.dec_sep_combo.setCurrentIndex(max(0, self.dec_sep_combo.findData(nf["decimal"])))
        self.th_sep_combo = QComboBox()
        self.th_sep_combo.addItem(tr("num_th_space"), "space")
        self.th_sep_combo.addItem(tr("num_th_none"), "none")
        self.th_sep_combo.setCurrentIndex(max(0, self.th_sep_combo.findData(nf["thousands"])))
        for cb in (self.dec_sep_combo, self.th_sep_combo):
            cb.setToolTip(tr("tip_number_format"))
            cb.currentIndexChanged.connect(self._on_number_format_changed)
        self.num_preview = QLabel(tr("num_preview", sample=" · ".join(
            (f"{format_value(3600.0)} MHz", f"{format_value(42.53)} °C", f"{format_value(1.25, 3)} V"))))
        self.num_preview.setStyleSheet(f"color: {INFO_TEXT_COLOR}; background: transparent;")

        self.autostart_cb = QCheckBox(tr("cb_autostart"))
        self.autostart_cb.setChecked(
            self._autostart_state if self._autostart_state is not None else is_autostart_enabled()
        )

        current_delay = max(5, min(60, int(win.get("autostart_delay", 5))))
        self.delay_slider = QSlider(Qt.Horizontal)
        self.delay_slider.setRange(*AUTOSTART_DELAY_RANGE)
        self.delay_slider.setValue(current_delay)
        self.delay_label = QLabel(f"{current_delay} s")
        self.delay_label.setMinimumWidth(42)
        self.delay_slider.valueChanged.connect(
            lambda v: self.delay_label.setText(f"{v} s")
        )
        delay_row = slider_row(self.delay_slider, self.delay_label)

        # Raccourcis clavier globaux : masquer / afficher l'overlay, overlay suivant
        self._make_hotkey_field("hotkey", win.get("hotkey", ""), tr("tip_hotkey"))
        self._make_hotkey_field("next_hotkey", win.get("next_hotkey", ""), tr("tip_next_hotkey"))

        # Parties de l'onglet, chacune sous son titre : langue et formats, sources, démarrage, performances, raccourcis
        self._system_section(layout, tr("sys_sec_lang"), first=True)
        layout.addRow(tr("row_language"), self.lang_combo)
        layout.addRow(tr("row_decimal_sep"), self.dec_sep_combo)
        layout.addRow(tr("row_thousands_sep"), self.th_sep_combo)
        layout.addRow("", self.num_preview)
        # Formats de l'heure et de la date : réglages généraux, les mêmes pour tous les profils ; leurs
        # listes sont faites avec les blocs Horloge et Date (aperçus) et placées ici
        layout.addRow(tr("row_time_format"), self.clock_format_combo)
        layout.addRow(tr("row_date_format"), self.date_format_combo)
        self._system_section(layout, tr("sys_sec_sources"))
        layout.addRow(self._build_sources_box())
        self._system_section(layout, tr("sys_sec_start"))
        layout.addRow(tr("row_autostart"), self.autostart_cb)
        layout.addRow(tr("row_delay"), delay_row)
        # Le démarrage avec Windows lance une autre copie de CEKOverlay : on le dit (la case paraît
        # cochée) ; changer le délai ici ne la remplace pas par celle-ci
        self.autostart_other_note = WrapLabel("")
        self.autostart_other_note.setMaximumWidth(HOTKEY_TEXT_MAX_W)
        self.autostart_other_note.setStyleSheet(f"color: {FIT_OVER_COLOR}; background: transparent;")
        layout.addRow("", self.autostart_other_note)
        self._refresh_autostart_note()
        # Animations : réglage général, pour le processeur ; décochée, chaque modèle animé montre une image fixe
        self._system_section(layout, tr("sys_sec_perf"))
        self.animations_cb = QCheckBox(tr("cb_animations"))
        self.animations_cb.setToolTip(tr("tip_animations"))
        self.animations_cb.setChecked(bool(win.get("animations", True)))
        anim_hint = WrapLabel(tr("tip_animations"))
        anim_hint.setStyleSheet(INFO_TEXT_STYLE)
        anim_hint.setMaximumWidth(HOTKEY_TEXT_MAX_W)
        # La case et ce qu'elle fait, sur une seule ligne du formulaire (pas d'espace de ligne entre les deux)
        anim_box = QWidget()
        anim_lay = QVBoxLayout(anim_box)
        anim_lay.setContentsMargins(0, 0, 0, 0)
        anim_lay.setSpacing(4)
        anim_lay.addWidget(self.animations_cb)
        anim_lay.addWidget(anim_hint)
        layout.addRow(tr("row_animations"), anim_box)
        self._system_section(layout, tr("sys_sec_hotkeys"))
        layout.addRow(tr("row_hotkey"), self.hotkey_box)
        layout.addRow(tr("row_next_hotkey"), self.next_hotkey_box)
        self._show_hotkey_status()
        self._show_hotkey_status(which="next_hotkey")
        return tab

    @staticmethod
    def _system_section(layout: QFormLayout, title: str, first: bool = False):
        # Titre d'une partie de l'onglet, comme partout ailleurs
        layout.addRow(section_heading(title, first)[0])

    def _refresh_autostart_note(self):
        note = self.autostart_other_note
        if note is None:
            return
        prog = autostart_other_program()
        note.setText(tr("note_autostart_other", path=prog) if prog else "")
        note.setVisible(bool(prog))

    # -- sources de capteurs
    def _build_sources_box(self) -> QWidget:
        # Une case par source, son état (✓ N capteurs / ✕ absente / — désactivée), le port de LibreHardwareMonitor
        cfg = clean_sources_config(self.config["window"].get("sources"))
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)
        self.source_cbs, self.source_states = {}, {}
        for row, sid in enumerate(SENSOR_SOURCES):
            cb = QCheckBox(tr("source_full_" + sid))
            cb.setChecked(cfg[sid])
            cb.setToolTip(tr("tip_source_" + sid))
            cb.toggled.connect(lambda _on: QTimer.singleShot(80, self, self._refresh_sources_state))
            cb.toggled.connect(lambda on, s=sid: self._mirror_source(s, on))
            state = QLabel()
            self.source_cbs[sid], self.source_states[sid] = cb, state
            grid.addWidget(cb, row, 0)
            grid.addWidget(state, row, 2)
            if sid == "lhm":
                port_box = QWidget()
                port_lay = QHBoxLayout(port_box)
                port_lay.setContentsMargins(0, 0, 0, 0)
                port_lay.addWidget(QLabel(tr("lbl_lhm_port")))
                self.lhm_port_spin = QSpinBox()
                self.lhm_port_spin.setRange(1, 65535)
                self.lhm_port_spin.setValue(cfg["lhm_port"])
                self.lhm_port_spin.setToolTip(tr("tip_lhm_port"))
                port_lay.addWidget(self.lhm_port_spin)
                grid.addWidget(port_box, row, 1)
        grid.setColumnStretch(3, 1)
        # Aucune source cochée (premier lancement) : on dit quoi faire
        self.no_source_note = WrapLabel(tr("hint_no_source"))
        self.no_source_note.setStyleSheet(f"color: {FIT_OVER_COLOR}; background: transparent; font-weight: bold;")
        self.no_source_note.setMaximumWidth(HOTKEY_TEXT_MAX_W)
        grid.addWidget(self.no_source_note, len(SENSOR_SOURCES), 0, 1, 4)
        hint = WrapLabel(tr("hint_sources"))
        hint.setStyleSheet(INFO_TEXT_STYLE)
        hint.setMaximumWidth(HOTKEY_TEXT_MAX_W)
        grid.addWidget(hint, len(SENSOR_SOURCES) + 1, 0, 1, 4)
        # L'état suit la vraie lecture de l'overlay, une fois par seconde, quand l'onglet Système est à l'écran (il
        # est remis à jour en y revenant)
        self._sources_timer = QTimer(box)
        self._sources_timer.setInterval(1000)
        self._sources_timer.timeout.connect(
            lambda: self.tabs.currentIndex() == SYSTEM_TAB_INDEX and self._refresh_sources_state())
        self._sources_timer.start()
        self._refresh_sources_state()
        self._show_no_source_notes()
        return box

    def _sources_from_ctrl(self) -> dict:
        cbs = self.source_cbs
        if not cbs:
            return clean_sources_config(self.config["window"].get("sources"))
        cfg = {sid: cb.isChecked() for sid, cb in cbs.items()}
        cfg["lhm_port"] = self.lhm_port_spin.value()
        return clean_sources_config(cfg)

    def _refresh_sources_state(self):
        labels = self.source_states
        if not labels:
            return
        host = self._host()
        reader = host.reader if host is not None else None
        status = reader.status() if reader is not None and hasattr(reader, "status") else {}
        latest = (host.latest_sensors if host is not None else None) or {}
        try:
            shown_keys = host._displayed_sensor_keys() if host is not None else set()
        except Exception:
            log_once("État des sources : capteurs affichés :\n" + traceback.format_exc())
            shown_keys = set()
        for sid, lbl in labels.items():
            shown = sum(1 for k in shown_keys if k.startswith(sid + ":"))
            off = not self.source_cbs[sid].isChecked()
            if off:
                text, color = tr("source_state_off"), (SOURCE_OFF_COLOR if shown else MUTED_TEXT_COLOR)
            elif sid not in status:
                text, color = tr("source_state_wait"), MUTED_TEXT_COLOR
            elif status[sid]:
                n = sum(1 for k in latest if k.startswith(sid + ":"))
                ok = tr("source_state_ok_one") if n == 1 else tr("source_state_ok", n=n)
                text, color = ((ok, HOTKEY_OK_COLOR) if n
                               else (tr("source_state_empty"), INFO_TEXT_COLOR))
            else:
                text, color = tr("source_state_down"), HOTKEY_BAD_COLOR
            # Favoris de cette source (cochés dans l'onglet Capteurs)
            favs = sum(1 for it in self.config.get("selected_sensors") or []
                       if it.get("enabled") and str(it.get("key", "")).startswith(sid + ":"))
            text += tr("source_state_favs", n=favs)
            # Capteurs affichés sur l'overlay (blocs, jauges, graphiques) ; source décochée : ils montrent « OFF »
            if shown:
                text += tr("source_state_shown_off" if off else "source_state_shown", n=shown)
            if lbl.text() != text:
                lbl.setText(text)
            style = f"color: {color}; background: transparent;"
            if lbl.styleSheet() != style:
                lbl.setStyleSheet(style)            # un nouveau style refait la mise en forme : seulement s'il change

    def _make_hotkey_field(self, which: str, value: str, tip: str):
        # Champ d'un raccourci global et sa phrase d'état : self.<which>_edit, _status, _box, self._<which>_text
        edit = HotkeyEdit(QKeySequence.fromString(value, QKeySequence.PortableText))
        edit.setMaximumSequenceLength(1)
        edit.setClearButtonEnabled(True)
        edit.setFixedWidth(FIELD_CAP_WIDE)        # la phrase « Aucun raccourci… » tient en entier
        inner = edit.findChild(QLineEdit)
        if inner is not None:
            inner.setProperty("cek_nocap", True)
        edit._fix_placeholder()
        edit.setToolTip(tip)
        edit.editingFinished.connect(lambda w=which: self._on_hotkey_edited(w))
        # Effacé avec la petite croix : aucun raccourci, appliqué tout de suite
        edit.keySequenceChanged.connect(lambda seq, w=which: seq.isEmpty() and self._on_hotkey_edited(w))
        status = WrapLabel("")
        status.setMaximumWidth(HOTKEY_TEXT_MAX_W)
        # Champ et phrase d'état dans un vrai conteneur : le formulaire calcule alors la hauteur de la phrase
        # pour sa vraie largeur (dans une simple mise en page imbriquée, la 3e ligne serait coupée)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(6)
        bl.addWidget(edit)
        bl.addWidget(status)
        setattr(self, which + "_edit", edit)
        setattr(self, which + "_status", status)
        setattr(self, which + "_box", box)
        setattr(self, f"_{which}_text", clean_hotkey(value))

    def _on_hotkey_edited(self, which: str = "hotkey"):
        edit = getattr(self, which + "_edit")
        text = edit.keySequence().toString(QKeySequence.PortableText)
        cleaned = clean_hotkey(text)
        old = getattr(self, f"_{which}_text")
        if text and not cleaned:
            # Raccourci refusé (lettre seule, touche non gérée…) : on garde l'ancien
            edit.setKeySequence(QKeySequence.fromString(old, QKeySequence.PortableText))
            self._show_hotkey_status("invalid", which)
            return
        if cleaned == old:
            self._show_hotkey_status(which=which)       # l'ancien retapé après un refus : la phrase rouge part
            return
        other = "next_hotkey" if which == "hotkey" else "hotkey"
        usb = self.config["window"].get("usb_screen") or {}
        taken = {getattr(self, f"_{other}_text") or ""} | {usb.get(k) or "" for k in ("hotkey", "next_hotkey")}
        if cleaned and cleaned in taken - {""}:
            # Déjà donné à l'autre raccourci de CEKOverlay : on garde l'ancien
            edit.setKeySequence(QKeySequence.fromString(old, QKeySequence.PortableText))
            self._show_hotkey_status("same", which)
            return
        setattr(self, f"_{which}_text", cleaned)
        self._schedule_live_apply(0)
        QTimer.singleShot(60, self, lambda w=which: self._show_hotkey_status(which=w))

    def _show_hotkey_status(self, state: str | None = None, which: str = "hotkey"):
        # Ce que Windows a répondu : raccourci actif, déjà pris par une autre application, ou refusé
        lbl = getattr(self, which + "_status")
        if lbl is None:
            return
        text = (getattr(self, f"_{which}_text") or "")
        if state is None:
            host = self._host()
            hk = getattr(host, which) if host is not None else None
            same = hk is not None and hk.text == text
            state = hk.state if same else ("ok" if text else "none")
        # Sans raccourci : la phrase d'aide ; sinon l'état (vert = actif, rouge = pris ou impossible)
        color = {"ok": HOTKEY_OK_COLOR, "taken": HOTKEY_BAD_COLOR, "same": HOTKEY_BAD_COLOR,
                 "invalid": HOTKEY_BAD_COLOR}.get(state, INFO_TEXT_COLOR)
        lbl.setStyleSheet(f"color: {color}; background: transparent;")
        keys = QKeySequence.fromString(text, QKeySequence.PortableText).toString(QKeySequence.NativeText)
        key = "next_hotkey_ok" if (which, state) == ("next_hotkey", "ok") else "hotkey_" + state
        lbl.setText(tr(key, keys=keys.replace("+", " + ")))
