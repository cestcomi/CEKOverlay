# Onglet Programmation : à une heure et des jours donnés, le profil affiche un de ses overlays

from datetime import datetime

from PySide6.QtCore import Qt, QTime, QTimer
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTimeEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.config import overlay_label, profile_overlays, usb_overlay_ids
from cekoverlay.paths import _deep_copy
from cekoverlay.schedule import (
    ALL_DAYS,
    SCHEDULE_MAX,
    USB_OFF,
    alarm_when_text,
    clean_schedule,
    next_alarm,
    settle_all,
)
from cekoverlay.texts import WEEKDAY_NAMES, get_language, tr
from cekoverlay.ui.theme import ACTIVE_TEXT_COLOR, HOTKEY_BAD_COLOR, INFO_TEXT_STYLE
from cekoverlay.ui.widgets import WrapLabel
from cekoverlay.usb_optional import usb_hooks

DAY_BTN_STYLE = (
    "QToolButton { min-width: 26px; max-width: 26px; min-height: 24px; border: 1px solid #2F3B52;"
    " border-radius: 4px; background: #1A1F2B; color: #8D99AE; font-weight: bold; }"
    "QToolButton:checked { background: #2B4C7E; color: #FFFFFF; border-color: #4EA8DE; }"
    "QToolButton:disabled { color: #3A4356; }"
)
TABLE_STYLE = "QFrame#alarmTable { background: #161B26; border: 1px solid #2A3245; border-radius: 6px; }"
HEAD_STYLE = "color: #8D99AE; font-weight: bold; background: transparent;"
OVERLAY_COMBO_W = 196                   # largeur de la liste des overlays (noms de 30 caractères au plus, coupés)
NEXT_REFRESH_MS = 15_000                # « Prochaine alarme » suit l'heure qui passe
TIME_APPLY_MS = 300                     # heure d'une alarme : appliquée après une courte pause (une étape)
NO_DAY_STYLE = "color: #E07A5F; background: transparent;"


class AlarmTimeEdit(QTimeEdit):
    # Heure d'une alarme : les flèches et la molette sur les minutes passent à l'heure voisine (12:59 → 13:00), et
    # sur les heures de 23 à 00 ; le champ ne bute jamais
    def __init__(self, t: QTime):
        super().__init__(t)
        self.setDisplayFormat("HH:mm")
        self.setWrapping(True)

    def stepBy(self, steps: int):
        unit = 60 if self.currentSection() == QDateTimeEdit.MinuteSection else 3600
        self.setTime(self.time().addSecs(unit * steps))

    def stepEnabled(self):
        return QAbstractSpinBox.StepUpEnabled | QAbstractSpinBox.StepDownEnabled


class ScheduleTabMixin:
    # Méthodes de SettingsDialog (self = la fenêtre des réglages), réunies par onglet

    def _build_schedule_tab(self) -> QWidget:
        tab = QWidget()
        v = QVBoxLayout(tab)
        v.setContentsMargins(20, 20, 20, 20)
        v.setSpacing(12)
        self.config["schedule"] = clean_schedule(self.config.get("schedule"))

        intro = WrapLabel(tr("sched_intro"))
        intro.setStyleSheet(INFO_TEXT_STYLE)
        v.addWidget(intro)

        self.sched_next = QLabel()
        self.sched_next.setStyleSheet(f"color: {ACTIVE_TEXT_COLOR}; font-weight: bold; background: transparent;")
        v.addWidget(self.sched_next)

        self.sched_few = WrapLabel(tr("sched_need_two"))
        self.sched_few.setStyleSheet(f"color: {HOTKEY_BAD_COLOR}; background: transparent;")
        v.addWidget(self.sched_few)

        self._sched_rows_box = QVBoxLayout()
        self._sched_rows_box.setSpacing(0)
        v.addLayout(self._sched_rows_box)
        # « Prochaine alarme » suit l'heure qui passe (une alarme faite laisse la place à la suivante)
        timer = QTimer(tab)
        timer.timeout.connect(self._sched_update_next)
        timer.start(NEXT_REFRESH_MS)

        self.sched_add_btn = QPushButton(tr("sched_add"))
        self.sched_add_btn.setToolTip(tr("tip_sched_add"))
        self.sched_add_btn.clicked.connect(self._sched_add)
        row = QHBoxLayout()
        row.addWidget(self.sched_add_btn)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)

        self._sched_fill_rows()
        return tab

    # -- lignes des alarmes --------------------------------------------------------------------------
    def _sched_overlays(self) -> list[tuple[str, str]]:
        return profile_overlays(self.config)

    def _sched_split(self):
        # (overlays de l'écran du PC, overlays de l'écran USB) ; sans dossier de l'écran USB, tous sont du PC
        usb = usb_overlay_ids(self.config) if usb_hooks is not None else set()
        overlays = self._sched_overlays()
        return [o for o in overlays if o[0] not in usb], [o for o in overlays if o[0] in usb]

    def _sched_choices(self, usb_list) -> list[tuple[str, str]]:
        # Choix d'une alarme de l'écran USB : ses overlays (avec leur repère), puis « Écran éteint »
        return [(oid, overlay_label(name, True)) for oid, name in usb_list] + [(USB_OFF, tr("sched_usb_off"))]

    def _sched_names(self) -> dict:
        pc, usb = self._sched_split()
        names = dict(pc)
        if usb:
            names.update(self._sched_choices(usb))
        return names

    def _sched_fill_rows(self):
        box = self._sched_rows_box
        while box.count():
            w = box.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        pc, usb = self._sched_split()
        enough = len(pc) >= 2 or bool(usb)        # l'écran USB n'a besoin que d'un overlay (ou de s'éteindre)
        alarms = self.config["schedule"]["alarms"]
        self._sched_widgets = []
        if alarms:
            table = QFrame()
            table.setObjectName("alarmTable")
            table.setStyleSheet(TABLE_STYLE)
            grid = QGridLayout(table)
            grid.setContentsMargins(12, 8, 12, 8)
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(8)
            cols = ("sched_col_on", "sched_col_time", "sched_col_days") + (("sched_col_screen",) if usb else ()) \
                + ("sched_col_overlay",)
            for col, key in enumerate(cols):
                head = QLabel(tr(key))
                head.setStyleSheet(HEAD_STYLE)
                grid.addWidget(head, 0, col, Qt.AlignLeft if col else Qt.AlignHCenter)
            for i, alarm in enumerate(alarms):
                self._sched_row(grid, i + 1, alarm, pc, usb, enough)
            box.addWidget(table, 0, Qt.AlignLeft)      # le tableau garde la largeur de ses colonnes
            # Lignes refaites (ajout, suppression, renommage) : la molette ne change un champ que si on a cliqué dessus
            if self._live_timer is not None:
                self._hook_changes(table)
        else:
            empty = QLabel(tr("sched_empty"))
            empty.setStyleSheet("color: #8D99AE; background: transparent;")
            box.addWidget(empty)
        self.sched_few.setVisible(not enough)
        self.sched_add_btn.setEnabled(enough and len(alarms) < SCHEDULE_MAX)
        self._sched_update_next()

    def _sched_row(self, grid: QGridLayout, r: int, alarm: dict, pc: list, usb: list, enough: bool):
        i = r - 1
        col = 3
        on = QCheckBox()
        pal = on.palette()
        pal.setColor(QPalette.Text, QColor(ACTIVE_TEXT_COLOR))       # coche jaune : alarme active
        on.setPalette(pal)
        on.setChecked(alarm["on"])
        on.setToolTip(tr("tip_sched_on"))
        grid.addWidget(on, r, 0, Qt.AlignHCenter)

        hh, mm = (int(x) for x in alarm["time"].split(":"))
        t = AlarmTimeEdit(QTime(hh, mm))
        t.setToolTip(tr("tip_sched_time"))
        grid.addWidget(t, r, 1)

        letters = tr("sched_day_letters").split()
        names = WEEKDAY_NAMES.get(get_language(), WEEKDAY_NAMES["en"])
        days_box = QHBoxLayout()
        days_box.setSpacing(4)
        days = []
        for d in ALL_DAYS:
            b = QToolButton()
            b.setText(letters[d])
            b.setCheckable(True)
            b.setChecked(d in alarm["days"])
            b.setToolTip(names[d])
            b.setStyleSheet(DAY_BTN_STYLE)
            days_box.addWidget(b)
            days.append(b)
        # Aucun jour coché : l'alarme ne joue jamais, même cochée « Active » ; la ligne le dit
        no_day = QLabel(tr("sched_no_days"))
        no_day.setStyleSheet(NO_DAY_STYLE)
        no_day.setToolTip(tr("tip_sched_no_days"))
        no_day.setVisible(not alarm["days"])
        days_box.addWidget(no_day)
        grid.addLayout(days_box, r, 2)

        combo = QComboBox()
        combo.setFixedWidth(OVERLAY_COMBO_W)
        # Liste qui se déroule sous le champ (pas par-dessus, centrée sur le choix), noms des overlays en jaune
        combo.setStyleSheet(f"QComboBox {{ combobox-popup: 0; color: {ACTIVE_TEXT_COLOR}; }}")
        usb_choices = self._sched_choices(usb) if usb else []
        # Sans overlay pour le PC, l'alarme ne peut aller que sur l'écran USB
        on_usb = bool(usb) and (alarm["overlay"] in {oid for oid, _n in usb_choices} or not pc)

        def fill(choices, current):
            combo.blockSignals(True)
            combo.clear()
            for oid, name in choices:
                combo.addItem(name, oid)
            idx = combo.findData(current)
            if idx < 0 and current:
                combo.addItem(tr("sched_overlay_gone"), current)     # overlay supprimé : l'alarme ne fait rien
                idx = combo.count() - 1
            combo.setCurrentIndex(max(0, idx))
            combo.blockSignals(False)

        fill(usb_choices if on_usb else pc, alarm["overlay"])
        combo.setToolTip(tr("tip_sched_overlay"))
        widgets = [t, combo, *days]
        if usb:
            # « Sur » : l'écran de l'alarme ; la liste ne propose que les overlays de cet écran (jamais un overlay
            # qui ne va pas sur lui)
            screen = QComboBox()
            screen.setStyleSheet("QComboBox { combobox-popup: 0; }")
            if pc:
                screen.addItem(tr("sched_screen_pc"), "pc")
            screen.addItem(tr("sched_screen_usb"), "usb")
            screen.setCurrentIndex(max(0, screen.findData("usb" if on_usb else "pc")))
            screen.setToolTip(tr("tip_sched_screen"))

            def on_screen(_i, sc=screen):
                fill(usb_choices if sc.currentData() == "usb" else pc, "")
                self._sched_harvest()
            screen.currentIndexChanged.connect(on_screen)
            grid.addWidget(screen, r, col)
            widgets.append(screen)
            col += 1
        grid.addWidget(combo, r, col)

        dele = QPushButton(tr("btn_delete"))
        dele.setToolTip(tr("tip_sched_delete"))
        dele.clicked.connect(lambda _c=False, n=i: self._sched_delete(n))
        grid.addWidget(dele, r, col + 1)

        for w in widgets:
            w.setEnabled(enough)
        on.toggled.connect(self._sched_harvest)
        t.timeChanged.connect(self._sched_harvest_soon)
        combo.currentIndexChanged.connect(self._sched_harvest)
        for b in days:
            b.toggled.connect(self._sched_harvest)
            b.toggled.connect(lambda _c=False, bs=days, lbl=no_day: lbl.setVisible(not any(x.isChecked() for x in bs)))
        self._sched_widgets.append((on, t, days, combo))

    # -- changements ---------------------------------------------------------------------------------
    def _sched_harvest_soon(self, *_a):
        # Heure qui change cran par cran (flèches, molette) : une seule étape d'historique et une seule écriture
        timer = self._sched_time_timer
        if timer is None:
            timer = self._sched_time_timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._sched_harvest)
        timer.start(TIME_APPLY_MS)

    def _sched_harvest(self, *_a):
        # Les lignes affichées deviennent la programmation du profil ; une alarme déjà passée n'est pas rejouée
        timer = self._sched_time_timer
        if timer is not None:
            timer.stop()
        alarms = []
        for on, t, days, combo in self._sched_widgets:
            alarms.append({"time": t.time().toString("HH:mm"),
                           "days": [d for d, b in zip(ALL_DAYS, days) if b.isChecked()],
                           "overlay": combo.currentData(), "on": on.isChecked()})
        sched = clean_schedule({"alarms": alarms})
        self._sched_settle(self.config.get("schedule"), sched)
        self.config["schedule"] = sched
        self._sched_update_next()
        self._schedule_live_apply(0)

    def _sched_settle(self, old, new, now=None):
        pc, usb = self._sched_split()
        settle_all(old, new, {oid for oid, _n in pc}, {oid for oid, _n in usb}, now)

    def _sched_add(self):
        sched = self.config["schedule"]
        pc, usb = self._sched_split()
        if (len(pc) < 2 and not usb) or len(sched["alarms"]) >= SCHEDULE_MAX:
            return
        # Nouvelle alarme : l'heure ronde qui suit, tous les jours, vers un overlay du PC qui n'est pas celui
        # affiché (le premier overlay de l'écran USB quand le PC n'en a qu'un)
        now = datetime.now()
        if len(pc) >= 2:
            other = next((oid for oid, _n in pc if oid != self.config.get("active_overlay")), pc[0][0])
        else:
            other = usb[0][0]
        sched = _deep_copy(sched)
        sched["alarms"].append({"time": f"{(now.hour + 1) % 24:02d}:00", "days": list(ALL_DAYS),
                                "overlay": other, "on": True})
        new = clean_schedule(sched)
        self._sched_settle(self.config["schedule"], new, now)
        self.config["schedule"] = new
        self._sched_fill_rows()
        self._schedule_live_apply(0)

    def _sched_delete(self, n: int):
        sched = _deep_copy(self.config["schedule"])
        if 0 <= n < len(sched["alarms"]):
            del sched["alarms"][n]
        new = clean_schedule(sched)
        self._sched_settle(self.config["schedule"], new)
        self.config["schedule"] = new
        self._sched_fill_rows()
        self._schedule_live_apply(0)

    def _sched_update_next(self):
        pc, usb = self._sched_split()
        names = self._sched_names()
        if len(pc) < 2:                       # une alarme du PC ne change rien avec un seul overlay du PC
            names = {k: v for k, v in names.items() if k not in dict(pc)}
        now = datetime.now()
        nxt = next_alarm(self.config["schedule"]["alarms"], names, now) if names else None
        if nxt is None:
            self.sched_next.setText(tr("sched_next_none"))
        else:
            self.sched_next.setText(tr("sched_next", name=names[nxt[1]["overlay"]], when=alarm_when_text(nxt[0], now)))
