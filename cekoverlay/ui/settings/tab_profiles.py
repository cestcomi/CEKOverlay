# Onglet Profils : liste, nouveau, dupliquer, renommer, activer, export / import

import html
import os
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.config import (
    DEFAULT_CONFIG,
    EXPORT_SUFFIX,
    PROFILE_NAME_MAX,
    NewerExportError,
    ProfileError,
    ProfileUnreadable,
    _sanitize_profile_stem,
    delete_profile_file,
    export_profile,
    follow_profile_rename,
    import_profile_images,
    list_profiles,
    profile_active_overlay,
    profile_file_for_name,
    profile_files_on_disk,
    profile_load_blocked,
    profile_path,
    read_profile,
    read_profile_export_data,
    rename_profile,
    set_profile_load_blocked,
    split_config,
    unique_profile_name,
    update_profile_note,
    write_global_config,
    write_profile,
)
from cekoverlay.paths import CONFIG_PATH, log_once
from cekoverlay.texts import tr
from cekoverlay.ui.settings.overlay_manage import export_start_dir
from cekoverlay.ui.theme import ACTIVE_TEXT_COLOR, INFO_TEXT_STYLE
from cekoverlay.ui.widgets import PROFILE_NOTE_COL, ProfileActionDialog, ProfileEditDialog, ask_confirm, show_message
from cekoverlay.winapi import recycle_bin_keeps

# Colonne d'explication à droite du tableau des profils (largeur maximale, écart avec le tableau)
PROFILE_INFO_W = 420
PROFILE_INFO_MIN_W = 240
PROFILE_INFO_GAP = 28


class ProfilesTabMixin:
    # Méthodes de SettingsDialog (self = la fenêtre des réglages), réunies par onglet

    def _build_profiles_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # Le tableau à gauche, l'explication dans une colonne à sa droite
        top = QHBoxLayout()
        top.setSpacing(PROFILE_INFO_GAP)
        self.prof_info = QLabel(tr("prof_info"))
        self.prof_info.setWordWrap(True)
        self.prof_info.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.prof_info.setMinimumWidth(PROFILE_INFO_MIN_W)
        self.prof_info.setMaximumWidth(PROFILE_INFO_W)
        self.prof_info.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.prof_info.setStyleSheet(INFO_TEXT_STYLE)

        self.profiles_table = QTableWidget(0, 4)
        self.profiles_table.setHorizontalHeaderLabels(
            ["", tr("col_prof_name"), tr("col_prof_note"), tr("col_prof_modified")]
        )
        self.profiles_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.profiles_table.setSelectionMode(QTableWidget.SingleSelection)
        self.profiles_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.profiles_table.verticalHeader().setVisible(False)
        header = self.profiles_table.horizontalHeader()
        # Colonnes à largeur fixe (la remarque entière est écrite sous le tableau) ; le tableau prend
        # la largeur de ses colonnes au lieu de s'étirer sur toute la fenêtre
        header.setStretchLastSection(False)
        cols = (28, 210, PROFILE_NOTE_COL, 130)
        for c, wdt in enumerate(cols):
            self.profiles_table.setColumnWidth(c, wdt)
        self.profiles_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.profiles_table.setMaximumWidth(sum(cols) + 2 * self.profiles_table.frameWidth()
                                            + self.profiles_table.verticalScrollBar().sizeHint().width() + 2)
        self.profiles_table.itemSelectionChanged.connect(self._on_profile_selected)
        self.profiles_table.itemDoubleClicked.connect(self._on_profile_double_click)
        top.addWidget(self.profiles_table, 1)
        top.addWidget(self.prof_info, 1)
        top.addStretch(1)
        layout.addLayout(top, 1)

        self.prof_note_view = QLabel("")
        self.prof_note_view.setWordWrap(True)
        self.prof_note_view.setMinimumHeight(48)
        self.prof_note_view.setStyleSheet("color: #B8C2D6; background: transparent;")
        layout.addWidget(self.prof_note_view)

        row = QHBoxLayout()
        self.btn_prof_activate = QPushButton(tr("btn_prof_activate"))
        self.btn_prof_new = QPushButton(tr("btn_prof_new"))
        self.btn_prof_dup = QPushButton(tr("btn_dup_more"))
        self.btn_prof_rename = QPushButton(tr("btn_rename_more"))
        self.btn_prof_note = QPushButton(tr("btn_prof_note"))
        self.btn_prof_delete = QPushButton(tr("btn_delete"))
        self.btn_prof_folder = QPushButton(tr("btn_prof_folder"))
        self.btn_prof_export = QPushButton(tr("btn_prof_export"))
        self.btn_prof_import = QPushButton(tr("btn_prof_import"))
        for btn, key in ((self.btn_prof_activate, "tip_prof_activate"), (self.btn_prof_new, "tip_prof_new"),
                         (self.btn_prof_dup, "tip_prof_dup"), (self.btn_prof_rename, "tip_prof_rename"),
                         (self.btn_prof_note, "tip_prof_note"), (self.btn_prof_delete, "tip_prof_delete"),
                         (self.btn_prof_folder, "tip_prof_folder")):
            btn.setToolTip(tr(key))
        self.btn_prof_export.setToolTip(tr("tip_prof_export"))
        self.btn_prof_import.setToolTip(tr("tip_prof_import"))
        self.btn_prof_export.clicked.connect(self._on_profile_export)
        self.btn_prof_import.clicked.connect(self._on_profile_import)
        self.btn_prof_activate.clicked.connect(self._on_profile_activate)
        self.btn_prof_new.clicked.connect(self._on_profile_new)
        self.btn_prof_dup.clicked.connect(self._on_profile_duplicate)
        self.btn_prof_rename.clicked.connect(self._on_profile_rename)
        self.btn_prof_note.clicked.connect(self._on_profile_note)
        self.btn_prof_delete.clicked.connect(self._on_profile_delete)
        self.btn_prof_folder.clicked.connect(self._on_profile_open_folder)
        for b in (self.btn_prof_activate, self.btn_prof_new, self.btn_prof_dup,
                  self.btn_prof_rename, self.btn_prof_note, self.btn_prof_delete):
            row.addWidget(b)
        row.addStretch()
        layout.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(self.btn_prof_export)
        row2.addWidget(self.btn_prof_import)
        row2.addStretch()
        row2.addWidget(self.btn_prof_folder)
        layout.addLayout(row2)

        self._refresh_profiles_table()
        return tab

    def _profile_files(self) -> list[str]:
        return [p["file"] for p in list_profiles()]

    @staticmethod
    def _names_taken() -> list[str]:
        # Noms refusés à un profil nouveau, copié, renommé ou importé : ceux de tous les fichiers de profil, même
        # illisibles (sinon leur fichier serait remplacé)
        return profile_files_on_disk()

    def _selected_profile_file(self) -> str | None:
        row = self.profiles_table.currentRow()
        if row is None or row < 0:
            return None
        item = self.profiles_table.item(row, 1)
        return item.data(Qt.UserRole) if item is not None else None

    def _update_active_profile_label(self):
        lbl = self.active_profile_label
        if lbl is None:
            return
        active = self.config.get("active_profile", "")
        name = active
        for p in list_profiles():
            if p["file"] == active:
                name = p["name"]
                break
        shown = name if len(name) <= 28 else name[:27] + "…"
        lbl.setText(
            f'<span style="color:#B8C2D6;">{html.escape(tr("lbl_active_profile"))}</span> '
            f'<span style="color:{ACTIVE_TEXT_COLOR};font-weight:bold;">{html.escape(shown)}</span>'
        )
        lbl.setToolTip(name)

    def _refresh_profiles_table(self, select_file: str | None = None):
        self._update_active_profile_label()
        profiles = list_profiles()
        active = self.config.get("active_profile", "")
        self._profiles_cache = {p["file"]: p for p in profiles}
        self.profiles_table.setRowCount(len(profiles))
        select_row = -1
        for r, p in enumerate(profiles):
            is_active = p["file"] == active
            mark = QTableWidgetItem("●" if is_active else "")
            mark.setTextAlignment(Qt.AlignCenter)
            # Nombre d'overlays du profil, à droite du nom
            n = p.get("overlays", 1)
            count = tr("prof_overlays_one") if n == 1 else tr("prof_overlays_n", n=n)
            name_item = QTableWidgetItem(f"{p['name']}    · {count}")
            name_item.setData(Qt.UserRole, p["file"])
            if is_active:
                f = QFont()
                f.setBold(True)
                name_item.setFont(f)
            short = " ".join(p["note"].split())
            if len(short) > 90:
                short = short[:89] + "…"
            note_item = QTableWidgetItem(short)
            when = datetime.fromtimestamp(p["modified"]).strftime("%Y-%m-%d %H:%M") if p["modified"] else ""
            self.profiles_table.setItem(r, 0, mark)
            self.profiles_table.setItem(r, 1, name_item)
            self.profiles_table.setItem(r, 2, note_item)
            self.profiles_table.setItem(r, 3, QTableWidgetItem(when))
            if p["file"] == select_file or (select_file is None and is_active):
                select_row = r
        if select_row >= 0:
            self.profiles_table.selectRow(select_row)
        self._on_profile_selected()

    def _on_profile_selected(self):
        fname = self._selected_profile_file()
        p = self._profiles_cache.get(fname) if fname else None
        self.prof_note_view.setText(p["note"] if p else "")

    def _require_selection(self) -> str | None:
        fname = self._selected_profile_file()
        if not fname:
            show_message(self, tr("msg_title"), tr("msg_select_profile"))
        return fname

    def _profile_error(self, err):
        # Erreur d'un profil : dans la langue choisie quand elle a son texte (ProfileError) ; sinon celle du système
        key = getattr(err, "key", "")
        show_message(self, tr("msg_title"), tr("msg_error_write", err=tr(key) if key else str(err)))

    def _on_profile_double_click(self, _item=None):
        fname = self._selected_profile_file()
        if not fname:
            return
        name = next((p["name"] for p in list_profiles() if p["file"] == fname), fname)
        dlg = ProfileActionDialog(self, name, fname == self.config.get("active_profile"))
        try:
            dlg.exec()
            choice = dlg.choice
        finally:
            dlg.deleteLater()               # détruit après usage
        if choice == "activate":
            self._on_profile_activate()
        elif choice == "note":
            self._on_profile_note()
        elif choice == "rename":
            self._on_profile_rename()

    @staticmethod
    def _ask_profile_dialog(dlg):
        # Ouvre un petit dialogue des profils (nouveau, dupliquer, renommer, remarque, importer), lit ses valeurs,
        # puis le détruit (sinon chacun resterait en mémoire jusqu'à la fermeture des réglages)
        try:
            ok = bool(dlg.exec())
            return ok, (dlg.values() if ok else None)
        finally:
            dlg.deleteLater()

    def _on_profile_activate(self):
        fname = self._require_selection()
        if not fname:
            return
        if fname == self.config.get("active_profile") and fname != profile_load_blocked():
            # (profil illisible au lancement : « Activer » le relit, comme le conseille le message)
            show_message(self, tr("msg_title"), tr("msg_already_active"))
            return
        host = self._host()
        if host is None:
            return
        self._flush_live()  # les changements en cours sont appliqués au profil qu'on quitte
        if not host.switch_profile(fname):
            self._profile_error(ProfileError("err_profile_unreadable", "profil illisible"))
            return
        # Différé : le bouton cliqué fait partie du contenu qui va être reconstruit
        QTimer.singleShot(0, self._reload_from_host)

    def _on_profile_new(self):
        dlg = ProfileEditDialog(
            self, tr("dlg_prof_new"), existing_files=self._names_taken(), show_base=True
        )
        ok, vals = self._ask_profile_dialog(dlg)
        if not ok:
            return
        name, note, base = vals
        if base == "copy":
            try:
                prof = split_config(self._snapshot_config())[1]   # avec tous les overlays du profil
            except ProfileUnreadable:
                # Profil actuel tenu ou illisible : ses autres overlays ne sont pas connus, la copie serait incomplète
                show_message(self, tr("msg_title"), tr("msg_profile_copy_unreadable"))
                return
        else:
            prof = split_config(dict(DEFAULT_CONFIG, language=self.config.get("language")))[1]
            win = profile_active_overlay(prof)["window"]
            win.update({k: self.config["window"].get(k, win[k]) for k in ("x", "y")})
        host = self._host()
        if host is not None and base == "copy":
            profile_active_overlay(prof)["window"].update(x=host.x(), y=host.y(), width=host.width(),
                                                          height=host.height())
        fname = profile_file_for_name(name)
        try:
            write_profile(fname, prof, name, note, False)
        except Exception as e:
            self._profile_error(e)
            return
        self._refresh_profiles_table(fname)

    def _on_profile_duplicate(self):
        src = self._require_selection()
        if not src:
            return
        if src == self.config.get("active_profile"):
            self._flush_live()        # la copie part avec les derniers changements
        data = read_profile(src)
        if data is None:
            self._profile_error(ProfileError("err_profile_unreadable", "profil illisible"))
            return
        dlg = ProfileEditDialog(
            self, tr("dlg_prof_dup"),
            name=(str(data.get("name", "")) + tr("copy_suffix"))[:PROFILE_NAME_MAX],
            note=str(data.get("note", "")), existing_files=self._names_taken(),
        )
        ok, vals = self._ask_profile_dialog(dlg)
        if not ok:
            return
        name, note, _base = vals
        fname = profile_file_for_name(name)
        try:
            write_profile(fname, data["config"], name, note, False)
        except Exception as e:
            self._profile_error(e)
            return
        self._refresh_profiles_table(fname)

    def _on_profile_rename(self):
        fname = self._require_selection()
        if not fname:
            return
        info = self._profiles_cache.get(fname, {})
        dlg = ProfileEditDialog(
            self, tr("dlg_prof_rename"), name=info.get("name", ""), note=info.get("note", ""),
            existing_files=self._names_taken(), own_file=fname,
        )
        ok, vals = self._ask_profile_dialog(dlg)
        if not ok:
            return
        name, note, _base = vals
        try:
            new_file = rename_profile(fname, name)
        except Exception as e:
            self._profile_error(e)
            return
        follow_profile_rename(fname, new_file)     # les overlays gardés en mémoire suivent le nouveau nom
        try:
            update_profile_note(new_file, note)
        except Exception as e:
            self._profile_error(e)
        if fname == profile_load_blocked():
            set_profile_load_blocked(new_file)     # profil illisible au lancement : il reste protégé sous son nom
        if fname == self.config.get("active_profile"):
            self.config["active_profile"] = new_file
            host = self._host()
            if host is not None:
                host.config["active_profile"] = new_file
                write_global_config(host.config)
        self._refresh_profiles_table(new_file)

    def _on_profile_note(self):
        fname = self._require_selection()
        if not fname:
            return
        info = self._profiles_cache.get(fname, {})
        dlg = ProfileEditDialog(
            self, tr("dlg_prof_note"), name=info.get("name", ""), note=info.get("note", ""),
            name_editable=False,
        )
        ok, vals = self._ask_profile_dialog(dlg)
        if not ok:
            return
        _name, note, _base = vals
        try:
            update_profile_note(fname, note)
        except Exception as e:
            self._profile_error(e)
            return
        self._refresh_profiles_table(fname)

    def _on_profile_delete(self):
        fname = self._require_selection()
        if not fname:
            return
        info = self._profiles_cache.get(fname, {})
        if fname == self.config.get("active_profile"):
            show_message(self, tr("msg_title"), tr("msg_cannot_delete_active"))
            return
        if info.get("is_default"):
            show_message(self, tr("msg_title"), tr("msg_cannot_delete_default"))
            return
        if len(self._profile_files()) <= 1:
            show_message(self, tr("msg_title"), tr("msg_cannot_delete_last"))
            return
        # Sans Corbeille (clé USB, disque réseau, Corbeille désactivée), Windows supprime pour de bon : le dire
        kept = recycle_bin_keeps(profile_path(fname).resolve())
        if not ask_confirm(self, tr("msg_title"),
                           tr("msg_confirm_delete" if kept else "msg_confirm_delete_final",
                              name=info.get("name", fname)),
                           tr("btn_delete")):
            return
        try:
            delete_profile_file(fname)
        except Exception as e:
            self._profile_error(e)
            return
        self._refresh_profiles_table()

    def _on_profile_export(self):
        fname = self._require_selection()
        if not fname:
            return
        if fname == self.config.get("active_profile"):
            self._flush_live()        # le fichier du profil actif est à jour avant d'être exporté
        info = self._profiles_cache.get(fname, {})
        start = export_start_dir()
        stem = _sanitize_profile_stem(info.get("name", "")) or "CEKOverlay"
        dest, _f = QFileDialog.getSaveFileName(self, tr("dlg_prof_export"), str(start / (stem + EXPORT_SUFFIX)),
                                               tr("filter_cekprofile"))
        if not dest:
            return
        try:
            skipped = export_profile(fname, dest)
        except Exception as e:
            self._profile_error(e)
            return
        text = tr("msg_prof_exported", name=info.get("name", fname), path=dest)
        if skipped:
            text += "\n\n" + tr("msg_export_images_skipped", n=skipped)
        show_message(self, tr("msg_title"), text)

    def _on_profile_import(self):
        src, _f = QFileDialog.getOpenFileName(self, tr("dlg_prof_import"), str(export_start_dir()),
                                              tr("filter_cekprofile"))
        if not src:
            return
        try:
            name, note, prof, pngs = read_profile_export_data(src)
        except Exception as e:
            log_once(f"Import de profil impossible ({src}) : {e}")
            show_message(self, tr("msg_title"), tr("msg_prof_import_newer" if isinstance(e, NewerExportError)
                                                   else "msg_prof_import_bad"))
            return
        files = self._names_taken()
        dlg = ProfileEditDialog(self, tr("dlg_prof_import"), name=unique_profile_name(name, files), note=note,
                                existing_files=files)
        ok, vals = self._ask_profile_dialog(dlg)
        if not ok:
            return
        name, note, _base = vals
        fname = profile_file_for_name(name)
        try:
            import_profile_images(prof, pngs)       # seulement une fois l'import confirmé
            write_profile(fname, prof, name, note, False)
        except Exception as e:
            self._profile_error(e)
            return
        self._refresh_profiles_table(fname)

    def _on_profile_open_folder(self):
        try:
            os.startfile(str(CONFIG_PATH.parent))
        except Exception as e:
            log_once(f"Ouverture du dossier des profils impossible : {e}")
