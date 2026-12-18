# Réglages : les overlays du profil — en afficher un autre, Nouveau, Dupliquer, Renommer, Exporter, Importer,
# Supprimer.
# Un seul overlay est affiché à la fois ; changer d'overlay enregistre celui qu'on quitte, recharge les réglages et
# remet l'historique à zéro (on ne « défait » pas vers les réglages d'un autre overlay)

from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from cekoverlay.config import (
    MAX_OVERLAYS,
    OVERLAY_EXPORT_SUFFIX,
    OVERLAY_NAME_MAX,
    OverlayImportError,
    _sanitize_profile_stem,
    add_overlay,
    import_label,
    import_overlay,
    overlay_copy_path,
    overlay_name_error,
    overlay_names_taken,
    read_overlay_export,
    remove_overlay,
    rename_overlay,
    save_config,
    sort_overlay_sensors,
    trash_overlay_copy,
    unique_overlay_name,
    usb_overlay_ids,
    write_overlay_copy,
)
from cekoverlay.paths import _deep_copy, log_once
from cekoverlay.schedule import overlay_alarm_count
from cekoverlay.sources.base import source_name, split_sensor_key
from cekoverlay.texts import tr
from cekoverlay.ui.widgets import ask_confirm, show_message

IMPORT_NAMES_SHOWN = 4                      # noms de capteurs cités par ligne dans la fenêtre d'import
IMPORT_COLORS = {"found": "#4ADE80", "matched": "#38BDF8", "missing": "#FBBF24", "silent": "#94A3B8"}


def export_start_dir() -> Path:
    # Dossier proposé pour exporter ou importer un overlay ou un profil : Documents
    start = Path.home() / "Documents"
    return start if start.is_dir() else Path.home()


class OverlayImportDialog(QDialog):
    # Import d'un overlay : le nom du nouvel overlay, ce que contient le fichier et ce que deviennent ses capteurs
    # sur ce PC (lus, retrouvés sous le même nom, introuvables, d'une source qui ne répond pas)
    def __init__(self, parent, file_name: str, data: dict, sorted_keys: dict, name: str, cfg: dict):
        super().__init__(parent)
        self.setWindowTitle(tr("dlg_overlay_import"))
        self.setMinimumWidth(480)
        self._cfg = cfg
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)
        head = QLabel(tr("lbl_import_file", file=file_name))
        head.setStyleSheet("font-weight: 600;")
        head.setWordWrap(True)
        lay.addWidget(head)
        blocks = [b for b in data["overlay"].get("blocks") or [] if isinstance(b, dict)]
        made = QLabel(tr("lbl_import_made", version=data["app_version"] or "?", blocks=len(blocks),
                         images=len(data["images_png"])))
        made.setStyleSheet(f"color: {IMPORT_COLORS['silent']};")
        lay.addWidget(made)
        lay.addSpacing(4)
        lay.addWidget(QLabel(tr("lbl_overlay_name")))
        self.name_edit = QLineEdit(name)
        self.name_edit.setMaxLength(OVERLAY_NAME_MAX)
        lay.addWidget(self.name_edit)
        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #F87171; background: transparent;")
        self.error_label.setVisible(False)
        lay.addWidget(self.error_label)
        total = sum(len(v) for v in sorted_keys.values())
        self.chk_slots = None
        if total:
            lay.addSpacing(4)
            title = QLabel(tr("lbl_import_sensors", n=total))
            title.setStyleSheet("font-weight: 600;")
            lay.addWidget(title)

            def names(keys) -> str:
                shown = [import_label(data, k) for k in keys[:IMPORT_NAMES_SHOWN]]
                return ", ".join(shown) + (" …" if len(keys) > IMPORT_NAMES_SHOWN else "")

            matched = list(sorted_keys["matched"])
            silent_sources = sorted({source_name(split_sensor_key(k)[0]) for k in sorted_keys["silent"]})
            lines = [("found", tr("import_found", n=len(sorted_keys["found"])) if sorted_keys["found"] else ""),
                     ("matched", tr("import_matched", n=len(matched), names=names(matched)) if matched else ""),
                     ("missing", tr("import_missing", n=len(sorted_keys["missing"]),
                                    names=names(sorted_keys["missing"])) if sorted_keys["missing"] else ""),
                     ("silent", tr("import_silent", n=len(sorted_keys["silent"]), names=", ".join(silent_sources))
                      if sorted_keys["silent"] else "")]
            for kind, text in lines:
                if text:
                    lab = QLabel(text)
                    lab.setWordWrap(True)
                    lab.setStyleSheet(f"color: {IMPORT_COLORS[kind]}; padding-left: 8px;")
                    lay.addWidget(lab)
            if sorted_keys["missing"]:
                self.chk_slots = QCheckBox(tr("chk_import_slots"))
                self.chk_slots.setToolTip(tr("tip_import_slots"))
                self.chk_slots.setChecked(True)
                lay.addWidget(self.chk_slots)
        lay.addSpacing(6)
        row = QHBoxLayout()
        row.addStretch()
        self.btn_ok = QPushButton(tr("btn_import"))
        self.btn_ok.setDefault(True)
        self.btn_cancel = QPushButton(tr("btn_cancel"))
        self.btn_ok.clicked.connect(self._on_ok)
        self.btn_cancel.clicked.connect(self.reject)
        row.addWidget(self.btn_ok)
        row.addWidget(self.btn_cancel)
        lay.addLayout(row)

    def _on_ok(self):
        text = self.name_edit.text().strip()
        err = overlay_name_error(self._cfg, text)
        if err:
            self.error_label.setText(tr(err, name=text))
            self.error_label.setVisible(True)
            return
        self.accept()

    def values(self) -> tuple[str, bool]:
        # (nom du nouvel overlay, capteurs introuvables changés en emplacements)
        return self.name_edit.text().strip(), self.chk_slots is not None and self.chk_slots.isChecked()


class OverlaysMixin:
    def _ask_overlay_name(self, title: str, default: str, exclude_id: str = "") -> str | None:
        # Nom d'un overlay (non vide, pas déjà pris) ; None : abandon. Redemandé tant qu'il ne convient pas
        text = default
        while True:
            box = QInputDialog(self)
            box.setWindowTitle(title)
            box.setLabelText(tr("lbl_overlay_name"))
            box.setTextValue(text)
            box.setOkButtonText(tr("btn_ok"))
            box.setCancelButtonText(tr("btn_cancel"))
            edit = box.findChild(QLineEdit)
            if edit is not None:
                edit.setMaxLength(OVERLAY_NAME_MAX)
            try:
                if not box.exec():
                    return None
                text = box.textValue().strip()[:OVERLAY_NAME_MAX]
            finally:
                box.deleteLater()
            host = self._host()
            err = overlay_name_error(host.config if host is not None else self.config, text, exclude_id)
            if not err:
                return text
            show_message(self, tr("msg_title"), tr(err, name=text))

    def switch_overlay_from_host(self, oid: str):
        # Menu de l'overlay ou raccourci « Overlay suivant » pendant que les réglages sont ouverts
        self._on_overlay_chosen(oid)

    def _on_overlay_chosen(self, oid: str, emit: bool = True) -> bool:
        host = self._host()
        if host is None or oid == host.config.get("active_overlay"):
            return False
        if emit:
            self._flush_live()        # les changements en cours vont à l'overlay qu'on quitte
        if not host.switch_overlay(oid):
            show_message(self, tr("msg_title"), tr("msg_overlay_switch_failed"))
            self.blocks_ws.refresh_overlay_bar()
            return False
        # Différé : le signal qui a demandé le changement vient d'un élément de la fenêtre
        QTimer.singleShot(0, self._reload_overlay_from_host)
        return True

    def _reload_overlay_from_host(self):
        # Autre overlay affiché : les réglages le reprennent (même onglet), sans bloc choisi, historique remis à zéro
        host = self._host()
        if host is None:
            return
        self.config = _deep_copy(host.config)
        self.available_sensors = host.latest_sensors
        self._init_ordered_keys()
        ws = self.blocks_ws
        ws._sel, ws._multi = "", []
        self._rebuild_content(self.tabs.currentIndex())
        self.blocks_ws.set_selection([], "")
        self.blocks_ws.refresh_overlay_bar()
        self._reset_history()
        self._refresh_plan()

    def _on_overlay_new(self):
        self._overlay_add(False)

    def _on_overlay_duplicate(self):
        self._overlay_add(True)

    def _overlay_add(self, copy_current: bool, usb_size=None):
        # usb_size : nouvel overlay de l'écran USB (couché ou debout), demandé par « Gérer ▾ »
        host = self._host()
        if host is None:
            return
        entries = host.overlay_entries()
        if len(entries) >= MAX_OVERLAYS:
            show_message(self, tr("msg_title"), tr("msg_overlay_max", n=MAX_OVERLAYS))
            return
        if copy_current:
            default = tr("overlay_copy_name", name=host.active_overlay_name())
        elif usb_size is not None:
            default = tr("overlay_usb_name", n=len(usb_overlay_ids(host.config)) + 1)
        else:
            default = tr("overlay_new_name", n=len(entries) + 1)
        default = unique_overlay_name(default, overlay_names_taken(host.config))
        name = self._ask_overlay_name(tr("dlg_overlay_dup" if copy_current else "dlg_overlay_new"), default)
        if name is None:
            return
        self._flush_live()
        host._sync_geometry_to_config()
        oid = add_overlay(host.config, name, copy_current, usb_size)
        if not oid:
            show_message(self, tr("msg_title"), tr("msg_overlay_switch_failed"))
            return
        self._on_overlay_chosen(oid)

    def _on_overlay_rename(self):
        host = self._host()
        if host is None:
            return
        oid = host.config.get("active_overlay", "")
        cur = host.active_overlay_name()
        name = self._ask_overlay_name(tr("dlg_overlay_rename"), cur, oid)
        if name is None or name == cur:
            return
        self._flush_live()
        host._sync_geometry_to_config()
        rename_overlay(host.config, oid, name)
        self.blocks_ws.refresh_overlay_bar()
        self._sched_fill_rows()         # les listes de l'onglet Programmation prennent le nouveau nom

    def _on_overlay_export(self):
        # L'overlay affiché dans un fichier .cekoverlay (Documents par défaut), avec ses derniers changements
        host = self._host()
        if host is None:
            return
        self._flush_live()
        host._sync_geometry_to_config()
        save_config(host.config)
        oid, name = host.config.get("active_overlay", ""), host.active_overlay_name()
        stem = _sanitize_profile_stem(name) or "overlay"
        dest, _f = QFileDialog.getSaveFileName(self, tr("dlg_overlay_export"),
                                               str(export_start_dir() / (stem + OVERLAY_EXPORT_SUFFIX)),
                                               tr("filter_cekoverlay"))
        if not dest:
            return
        try:
            skipped = write_overlay_copy(host.config, oid, dest, host.latest_sensors)
        except (OSError, ValueError) as e:
            log_once(f"Export de l'overlay impossible ({dest}) : {e}")
            show_message(self, tr("msg_title"), tr("msg_overlay_export_failed"))
            return
        text = tr("msg_overlay_exported", name=name, path=dest)
        if skipped:
            text += "\n\n" + tr("msg_export_images_skipped", n=skipped)
        show_message(self, tr("msg_title"), text)

    def _on_overlay_import(self):
        # Un overlay venu d'un fichier .cekoverlay : vérifié, montré (nom, capteurs trouvés sur ce PC), puis ajouté au
        # profil et affiché. Rien n'est ajouté ni copié (images comprises) avant « Importer »
        host = self._host()
        if host is None:
            return
        if len(host.overlay_entries()) >= MAX_OVERLAYS:
            show_message(self, tr("msg_title"), tr("msg_overlay_max", n=MAX_OVERLAYS))
            return
        src, _f = QFileDialog.getOpenFileName(self, tr("dlg_overlay_import"), str(export_start_dir()),
                                              tr("filter_cekoverlay"))
        if not src:
            return
        try:
            data = read_overlay_export(src)
        except OverlayImportError as e:
            log_once(f"Import d'overlay refusé ({src}) : {e}")
            show_message(self, tr("msg_title"), tr(e.code))
            return
        readings = host.latest_sensors or {}
        sorted_keys = sort_overlay_sensors(data, readings)
        name = unique_overlay_name(data["name"], overlay_names_taken(host.config))
        dlg = OverlayImportDialog(self, Path(src).name, data, sorted_keys, name, host.config)
        try:
            if not dlg.exec():
                return
            name, to_slots = dlg.values()
        finally:
            dlg.deleteLater()
        self._flush_live()
        host._sync_geometry_to_config()
        try:
            oid = import_overlay(host.config, data, name, sorted_keys, to_slots, readings)
        except Exception as e:      # fichier fait à la main : refusé plutôt qu'une erreur au milieu de l'import
            log_once(f"Import d'overlay impossible : {e}")
            show_message(self, tr("msg_title"), tr("msg_overlay_import_bad"))
            return
        if not oid:
            show_message(self, tr("msg_title"), tr("msg_overlay_switch_failed"))
            return
        # Rien n'est renvoyé avant d'afficher l'overlay importé : le tableau des capteurs des réglages ne connaît pas
        # encore les favoris ajoutés par l'import, et les décocherait (emplacements vidés)
        self._on_overlay_chosen(oid, emit=False)

    def _on_overlay_delete(self):
        # Supprimer l'overlay affiché : confirmation, copie (.cekoverlay) mise à la Corbeille, l'overlay d'avant
        # (ou le suivant) est affiché à sa place. Le dernier overlay du profil ne se supprime pas
        host = self._host()
        if host is None:
            return
        entries = host.overlay_entries()
        if len(entries) < 2:
            show_message(self, tr("msg_title"), tr("tip_overlay_delete_last"))
            return
        idx = next((i for i, e in enumerate(entries) if e[2]), 0)
        oid, name = entries[idx][0], entries[idx][1]
        other = entries[idx - 1] if idx > 0 else entries[1]
        text = tr("msg_overlay_delete", name=name, file=overlay_copy_path(name).name, other=other[1])
        n_alarms = overlay_alarm_count(host.config.get("schedule"), oid)
        if n_alarms:
            text += "\n" + tr("msg_overlay_delete_alarms", n=n_alarms)
        if not ask_confirm(self, tr("dlg_overlay_delete"), text, tr("btn_delete")):
            return
        self._flush_live()
        host._sync_geometry_to_config()
        save_config(host.config)                    # la copie part avec ses derniers changements
        copied, kept = trash_overlay_copy(host.config, oid)
        if not copied:
            show_message(self, tr("msg_title"), tr("msg_overlay_copy_failed", name=name))
            return
        if not host.switch_overlay(other[0]):
            show_message(self, tr("msg_title"), tr("msg_overlay_switch_failed"))
            return
        remove_overlay(host.config, oid)
        if kept is not None:
            show_message(self, tr("msg_title"), tr("msg_overlay_copy_kept", path=str(kept)))
        QTimer.singleShot(0, self._reload_overlay_from_host)
