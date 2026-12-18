# Onglet « Écran USB » des réglages : badge EXPÉRIMENTAL, avertissement, envoi, écran, overlay envoyé, sens,
# luminosité, animations, fermeture, état, charge, deux raccourcis, aperçu et rapport (libellés et champs alignés
# comme dans l'onglet Système). Chaque champ écrit dlg.config["window"]["usb_screen"] puis les réglages
# s'appliquent comme les autres (historique compris).

import sys

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.config import clean_usb_screen, profile_overlays, usb_overlay_ids
from cekoverlay.texts import tr
from cekoverlay.ui.theme import (
    FIT_OVER_COLOR,
    HOTKEY_BAD_COLOR,
    HOTKEY_OK_COLOR,
    HOTKEY_TEXT_MAX_W,
    INFO_TEXT_COLOR,
    INFO_TEXT_PT,
)
from cekoverlay.ui.widgets import FIELD_CAP_COMBO, FIELD_CAP_SLIDER, FIELD_CAP_WIDE, HotkeyEdit, WrapLabel, slider_row
from cekoverlay.usb_screen import link
from cekoverlay.usb_screen.preview import BADGE_STYLE

LOAD_COLORS = ((70, HOTKEY_OK_COLOR), (100, FIT_OVER_COLOR))     # au-delà : rouge


def build_usb_page(dlg):
    from cekoverlay.usb_screen.hooks import output, state_text
    head = QWidget()
    hl = QHBoxLayout(head)
    hl.setContentsMargins(0, 0, 0, 0)
    hl.addWidget(QLabel(tr("row_usb_screen")))
    badge = QLabel(tr("usb_badge"))
    badge.setStyleSheet(BADGE_STYLE)
    hl.addWidget(badge)
    hl.addStretch(1)

    st0 = clean_usb_screen(dlg.config["window"].get("usb_screen"))

    def note(text, color):
        lab = WrapLabel(text)
        size = f" font-size: {INFO_TEXT_PT}pt;" if color == INFO_TEXT_COLOR else ""
        lab.setStyleSheet(f"color: {color};{size} background: transparent;")
        lab.setMaximumWidth(HOTKEY_TEXT_MAX_W)
        return lab

    def save(delay=0, **values):
        st = clean_usb_screen(dlg.config["window"].get("usb_screen"))
        st.update(values)
        dlg.config["window"]["usb_screen"] = clean_usb_screen(st)
        dlg._schedule_live_apply(delay)

    rows = []

    def row(label_key, widget):
        if isinstance(widget, QComboBox):
            widget.setMaximumWidth(FIELD_CAP_COMBO)
        rows.append((tr(label_key) if label_key else "", widget))

    rows.append((head, note(tr("usb_warning"), FIT_OVER_COLOR)))
    send = QCheckBox(tr("usb_send"))
    send.setChecked(st0["on"])
    send.toggled.connect(lambda on: save(on=bool(on)))
    # La case et ce qu'elle fait, sur une seule ligne du formulaire (pas d'espace de ligne entre les deux)
    send_box = _FitBox()
    send_lay = QVBoxLayout(send_box)
    send_lay.setContentsMargins(0, 0, 0, 0)
    send_lay.setSpacing(4)
    send_lay.addWidget(send)
    send_note = note(tr("tip_usb_send"), INFO_TEXT_COLOR)
    send_lay.addWidget(send_note)
    row("", send_box)
    dlg.usb_send_cb = send

    port = QComboBox()
    port.addItem(tr("usb_port_auto"), "auto")
    for p in link.find_screens():
        port.addItem(tr("usb_port_found", port=p), p)
    if st0["port"] not in ("auto", "sim") and port.findData(st0["port"]) < 0:
        port.addItem(tr("usb_port_found", port=st0["port"]), st0["port"])    # écran choisi, débranché pour l'instant
    if not getattr(sys, "frozen", False) or st0["port"] == "sim":
        # Simulateur des essais : jamais proposé dans l'exe (l'image partirait vers tout programme local à l'écoute)
        port.addItem(tr("usb_port_sim"), "sim")
    port.setCurrentIndex(max(0, port.findData(st0["port"])))
    port.setToolTip(tr("tip_usb_port"))
    port.currentIndexChanged.connect(lambda _i: save(port=port.currentData() or "auto"))
    row("row_usb_port", port)

    ids = usb_overlay_ids(dlg.config)
    overlays = [(oid, name) for oid, name in profile_overlays(dlg.config) if oid in ids]
    if overlays:
        ov = QComboBox()
        ov.setStyleSheet("QComboBox { combobox-popup: 0; }")
        for oid, name in overlays:
            ov.addItem(name, oid)              # la liste n'a que des overlays de l'écran USB : pas de repère
        cur = st0["overlay"] if st0["overlay"] in ids else overlays[0][0]
        ov.setCurrentIndex(max(0, ov.findData(cur)))
        ov.setToolTip(tr("tip_usb_overlay"))
        ov.currentIndexChanged.connect(lambda _i: save(overlay=ov.currentData() or "", screen_off=False))
        row("row_usb_overlay", ov)
    else:
        row("row_usb_overlay", note(tr("usb_overlay_none"), FIT_OVER_COLOR))

    flip = QComboBox()
    flip.addItem(tr("usb_flip_no"), False)
    flip.addItem(tr("usb_flip_yes"), True)
    flip.setCurrentIndex(1 if st0["flip"] else 0)
    flip.currentIndexChanged.connect(lambda i: save(flip=i == 1))
    row("row_usb_flip", flip)

    bright = dlg.usb_bright_slider = QSlider(Qt.Horizontal)
    bright.setMaximumWidth(FIELD_CAP_SLIDER)
    bright.setRange(0, 100)
    bright.setValue(st0["brightness"])
    bright_lab = QLabel(f"{st0['brightness']} %")
    bright_lab.setMinimumWidth(42)
    bright.valueChanged.connect(lambda v: (bright_lab.setText(f"{v} %"), save(300, brightness=v)))
    row("row_usb_brightness", _wrap(slider_row(bright, bright_lab)))

    anim = QCheckBox(tr("cb_usb_animations"))
    anim.setChecked(st0["animations"])
    anim.toggled.connect(lambda on: save(animations=bool(on)))
    row("", anim)

    close = QComboBox()
    close.addItem(tr("usb_close_message"), "message")
    close.addItem(tr("usb_close_off"), "off")
    close.setCurrentIndex(max(0, close.findData(st0["on_close"])))
    close.currentIndexChanged.connect(lambda _i: save(on_close=close.currentData() or "message"))
    row("row_usb_close", close)

    state = QLabel()
    preview_btn = QPushButton(tr("usb_preview_open"))
    preview_btn.setToolTip(tr("tip_usb_preview"))
    preview_btn.clicked.connect(lambda: output() is not None and output().open_preview())
    state_row = QWidget()
    sl = QHBoxLayout(state_row)
    sl.setContentsMargins(0, 0, 0, 0)
    sl.addWidget(state)
    sl.addSpacing(16)
    sl.addWidget(preview_btn)
    report_btn = QPushButton(tr("usb_report_open"))
    report_btn.setToolTip(tr("tip_usb_report"))
    report_btn.clicked.connect(lambda: save_report(dlg))
    sl.addWidget(report_btn)
    sl.addStretch(1)
    row("row_usb_state", state_row)
    load = QLabel()
    load.setToolTip(tr("tip_usb_load"))
    row("row_usb_load", load)

    edits, statuses = {}, {}
    for which, key in (("hotkey", "row_usb_hotkey"), ("next_hotkey", "row_usb_next_hotkey")):
        edit = HotkeyEdit(QKeySequence.fromString(st0[which], QKeySequence.PortableText))
        edit.setMaximumSequenceLength(1)
        edit.setClearButtonEnabled(True)
        edit.setFixedWidth(FIELD_CAP_WIDE)
        inner = edit.findChild(QLineEdit)
        if inner is not None:
            inner.setProperty("cek_nocap", True)
        edit._fix_placeholder()
        status = WrapLabel("")
        status.setMaximumWidth(HOTKEY_TEXT_MAX_W)
        # Champ et phrase d'état dans un vrai conteneur, comme les raccourcis du PC (hauteur de la phrase juste)
        cell = QWidget()
        cl = QVBoxLayout(cell)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(6)
        cl.addWidget(edit)
        cl.addWidget(status)
        edits[which], statuses[which] = edit, status
        row(key, cell)
    row("", note(tr("hint_usb_hotkeys"), INFO_TEXT_COLOR))

    refused = {}

    def show_hotkey(which):
        text = clean_usb_screen(dlg.config["window"].get("usb_screen"))[which]
        out = output()
        hk = getattr(out, which, None) if out is not None else None
        state_ = refused.get(which) or (hk.state if hk is not None and hk.text == text else ("ok" if text else "none"))
        color = {"ok": HOTKEY_OK_COLOR, "taken": HOTKEY_BAD_COLOR, "same": HOTKEY_BAD_COLOR,
                 "invalid": HOTKEY_BAD_COLOR}.get(state_, INFO_TEXT_COLOR)
        keys = QKeySequence.fromString(text, QKeySequence.PortableText).toString(QKeySequence.NativeText)
        statuses[which].setStyleSheet(f"color: {color}; background: transparent;")
        statuses[which].setText(tr("usb_hotkey_ok" if state_ == "ok" else "hotkey_" + state_,
                                   keys=keys.replace("+", " + ")))

    def hotkey_done(which):
        from cekoverlay.winapi import clean_hotkey
        edit = edits[which]
        text = edit.keySequence().toString(QKeySequence.PortableText)
        cleaned = clean_hotkey(text)
        st = clean_usb_screen(dlg.config["window"].get("usb_screen"))
        old = st[which]
        win = dlg.config["window"]
        pc = [getattr(dlg, "_hotkey_text", None) or win.get("hotkey", ""),
              getattr(dlg, "_next_hotkey_text", None) or win.get("next_hotkey", "")]
        other = st["next_hotkey" if which == "hotkey" else "hotkey"]
        refused.pop(which, None)
        if text and not cleaned:
            refused[which] = "invalid"
        elif cleaned and cleaned in set(pc + [other]) - {""}:
            refused[which] = "same"           # déjà donné à un autre raccourci de CEKOverlay : l'ancien reste
        if refused.get(which) or cleaned == old:
            edit.setKeySequence(QKeySequence.fromString(old, QKeySequence.PortableText))
        else:
            save(**{which: cleaned})
        QTimer.singleShot(1200, state, lambda w=which: show_hotkey(w))   # Windows répond une fois appliqué
        show_hotkey(which)

    for which, edit in edits.items():
        edit.editingFinished.connect(lambda w=which: hotkey_done(w))
        edit.keySequenceChanged.connect(lambda seq, w=which: seq.isEmpty() and hotkey_done(w))

    def refresh():
        out = output()
        st = clean_usb_screen(dlg.config["window"].get("usb_screen"))
        text = state_text(out)
        bad = text.startswith("✕")
        state.setText(text)
        color = HOTKEY_BAD_COLOR if bad else (HOTKEY_OK_COLOR if text.startswith("●") else INFO_TEXT_COLOR)
        state.setStyleSheet(f"color: {color}; background: transparent; font-weight: bold;")
        sender = out.sender if out is not None and st["on"] else None
        pc = sender.load_percent() if sender is not None else 0
        kb = round(max(sender.sizes) / 1000) if sender is not None and sender.sizes else 0
        color = next((c for lim, c in LOAD_COLORS if pc <= lim), HOTKEY_BAD_COLOR)
        load.setText(tr("usb_load", pc=pc, kb=kb) if sender is not None else "—")
        load.setStyleSheet(f"color: {color}; background: transparent; font-weight: bold;")
        for w in edits:
            if w not in refused:
                show_hotkey(w)

    timer = QTimer(state)
    timer.setInterval(1000)
    timer.timeout.connect(lambda: state.isVisible() and refresh())     # seulement l'onglet à l'écran
    timer.start()
    refresh()
    return rows


def build_usb_tab(dlg) -> QWidget:
    tab = QWidget()
    layout = QFormLayout(tab)
    layout.setContentsMargins(20, 20, 20, 20)
    layout.setSpacing(14)
    for label, field in build_usb_page(dlg):
        layout.addRow(label, field)
    return tab


class _FitBox(QWidget):
    # Case et texte à la ligne dessous : le formulaire prend la hauteur que demande la boîte à sa vraie largeur (la
    # hauteur par défaut d'un texte à la ligne est calculée pour une largeur étroite et laisse un vide dessous)
    def sizeHint(self):
        hint = super().sizeHint()
        h = self.heightForWidth(self.width()) if self.width() > 0 else -1
        return QSize(hint.width(), h) if h > 0 else hint

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.oldSize().width() != e.size().width():
            self.updateGeometry()


def _wrap(layout) -> QWidget:
    w = QWidget()
    layout.setContentsMargins(0, 0, 0, 0)
    w.setLayout(layout)
    return w


def save_report(dlg) -> None:
    # Rapport écrit à côté des réglages, puis le dossier ouvert avec le fichier choisi (à renvoyer)
    import subprocess

    from cekoverlay.ui.widgets import show_message
    from cekoverlay.usb_screen.hooks import output
    from cekoverlay.usb_screen.report import write_report
    out = output()
    if out is None:
        return
    try:
        path = write_report(out)
    except Exception as e:
        show_message(dlg, tr("usb_report_open"), tr("usb_report_failed", error=f"{type(e).__name__}: {e}"))
        return
    if getattr(dlg, "usb_report_opens_folder", True):
        subprocess.Popen(["explorer", "/select,", str(path)])
    dlg.usb_last_report = path
