# « Fenêtre et fond » (onglet Overlay) : premier plan, verrouillage, taille de l'overlay ; fond, image
# d'arrière-plan (choisie dans la fenêtre « Image de fond », ui\bg_window.py)

import math
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from cekoverlay.backgrounds import (
    BG_LAYER_POS_RANGE,
    BG_THUMB_SIZE,
    BG_ZOOM_RANGE,
    BUILTIN_BACKGROUNDS,
    BUILTIN_NATIVE_SIZE,
    bg_framing,
    bg_image_path,
    bg_layer_rect,
    draw_builtin_background,
    image_pixel_size,
    image_thumb,
    import_background_image,
    import_error_key,
    save_background_qimage,
)
from cekoverlay.paths import log_once
from cekoverlay.plan import PLAN_TARGET_MAX, PLAN_TARGET_MIN, clean_plan
from cekoverlay.texts import format_number, tr
from cekoverlay.ui.bg_window import BackgroundWindow, is_builtin_label, shown_label
from cekoverlay.ui.plan_parts import PLAN_SCREEN_OVER_COLOR, section_heading
from cekoverlay.ui.theme import INFO_TEXT_COLOR, INFO_TEXT_PT, ITEMS_WINDOW_BTN_STYLE
from cekoverlay.ui.widgets import (
    IMG_POS_LABEL_W,
    ElideLabel,
    WrapLabel,
    show_message,
    slider_row,
)

USB_NOTE_COLOR = "#FFD98A"    # note de l'overlay de l'écran USB (partie Fenêtre)
PLAN_SIZE_SPIN_MIN_W = 94     # champs L × H (une demi-case, comme les nombres des blocs) de la taille de l'overlay
IMG_THUMB_STYLE = "background: #0B0E14; border: 1px solid #2F3B52;"   # vignette de l'image de fond


class WindowTabMixin:
    # Méthodes de SettingsDialog (self = la fenêtre des réglages) : la page « Fenêtre et fond »
    # de l'onglet Overlay (page de l'inspecteur quand aucun bloc n'est choisi)

    def _build_window_page(self) -> QWidget:
        # Une seule page, en deux parties séparées par une ligne : Fenêtre (premier plan, verrouillage, taille de
        # l'overlay) puis Fond (opacité, couleur, image, fonds intégrés)
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(2, 2, 6, 2)
        outer.setSpacing(8)

        win = self.config["window"]
        w_window = self._build_window_part(win)
        w_bg = self._build_background_part(win)

        # Peu de réglages : une seule page, sans onglets, tout visible d'un coup d'œil (elle défile si besoin).
        # Le style par défaut des capteurs se change depuis un bloc (« Style par défaut ▾ » du style d'un capteur)
        # Parties titrées comme partout (FENÊTRE, puis FOND sous un trait)
        win_box, self.page_window_title = section_heading(tr("sec_window"), first=True)
        bg_box, self.page_bg_title = section_heading(tr("sec_background"))
        self.page_window_part, self.page_bg_part = w_window, w_bg
        outer.addWidget(win_box)
        outer.addWidget(w_window)
        outer.addWidget(bg_box)
        outer.addWidget(w_bg)
        outer.addStretch(1)
        return page

    @staticmethod
    def _form_body() -> tuple:
        w = QWidget()
        f = QFormLayout(w)
        f.setContentsMargins(4, 2, 2, 6)
        f.setSpacing(10)
        f.setRowWrapPolicy(QFormLayout.WrapLongRows)      # trop étroit : le libellé passe au-dessus
        return w, f

    def _build_window_part(self, win: dict) -> QWidget:
        # Partie Fenêtre : premier plan et verrouillage, puis la taille de l'overlay
        # Verrouillage et premier plan sont des réglages généraux (GLOBAL_WINDOW_KEYS), montrés ici avec ceux de
        # l'overlay : l'infobulle le dit
        self.lock_cb = QCheckBox(tr("menu_lock"))
        self.lock_cb.setChecked(bool(win.get("locked", False)))
        self.lock_cb.setToolTip(tr("tip_window_shared"))

        self.topmost_cb = QCheckBox(tr("cb_topmost"))
        self.topmost_cb.setChecked(win["topmost"])
        self.topmost_cb.setToolTip(tr("tip_window_shared"))

        # Taille de l'overlay : L × H montrent toujours sa vraie taille (remplis et suivis par l'espace des blocs :
        # BlocksWorkspace) ; y écrire fixe la taille. Deux actions (pas des modes) posent le cadre
        self.plan_w_spin, self.plan_h_spin = QSpinBox(), QSpinBox()
        for sp in (self.plan_w_spin, self.plan_h_spin):
            sp.setRange(PLAN_TARGET_MIN, PLAN_TARGET_MAX)
            sp.setSuffix(" px")
            sp.setMinimumWidth(PLAN_SIZE_SPIN_MIN_W)
            sp.setToolTip(tr("tip_plan_size"))
            sp.valueChanged.connect(self._on_plan_size_changed)
        plan_box = QVBoxLayout()
        plan_box.setSpacing(4)
        size_row = QHBoxLayout()
        size_row.setSpacing(6)
        for wdg in (QLabel(tr("plan_size_w")), self.plan_w_spin, QLabel("×"), QLabel(tr("plan_size_h")),
                    self.plan_h_spin):
            size_row.addWidget(wdg)
        size_row.addStretch(1)
        plan_box.addLayout(size_row)
        self.btn_frame_blocks = QPushButton(tr("btn_frame_blocks"))
        self.btn_frame_blocks.setToolTip(tr("tip_frame_blocks"))
        self.btn_frame_blocks.clicked.connect(lambda: self.blocks_ws and self.blocks_ws.frame_to_blocks())
        self.btn_frame_image = QPushButton(tr("btn_frame_image"))
        self.btn_frame_image.setToolTip(tr("tip_frame_image"))
        self.btn_frame_image.clicked.connect(lambda: self.blocks_ws and self.blocks_ws.frame_to_image())
        frame_row = QHBoxLayout()
        frame_row.setSpacing(6)
        frame_row.addWidget(self.btn_frame_blocks)
        frame_row.addWidget(self.btn_frame_image)
        frame_row.addStretch(1)
        plan_box.addLayout(frame_row)
        # Taille fixe plus grande que l'écran de l'overlay : dit en rouge (rien ne la réduit)
        self.plan_fixed_warn = WrapLabel()
        self.plan_fixed_warn.setStyleSheet(f"color: {PLAN_SCREEN_OVER_COLOR}; background: transparent;")
        self.plan_fixed_warn.hide()
        plan_box.addWidget(self.plan_fixed_warn)
        for sp in (self.plan_w_spin, self.plan_h_spin):
            sp.valueChanged.connect(lambda _v: QTimer.singleShot(0, self._update_fixed_warn))

        w_window, f_window = self._form_body()
        f_window.addRow(tr("row_positioning"), self.topmost_cb)
        f_window.addRow(tr("row_lock"), self.lock_cb)
        f_window.addRow(tr("plan_target"), plan_box)
        if clean_plan(self.config.get("plan"))["usb"]:
            # Overlay de l'écran USB : la taille de l'écran (un pixel de l'overlay est un pixel de l'écran), rien à
            # régler ici
            note = WrapLabel(tr("usb_plan_note"))
            note.setStyleSheet(f"color: {USB_NOTE_COLOR}; background: transparent;")
            f_window.insertRow(0, "", note)
        return w_window

    def _build_background_part(self, win: dict) -> QWidget:
        # Partie Fond : opacité, couleur, image de fond, fonds intégrés
        self.bg_color = win.get("bg_color", "#12151C")
        self.btn_bg_color = self._make_color_btn(self.bg_color, "surface")
        self.btn_bg_color.clicked.connect(lambda: self._pick_color("bg"))

        # Image de fond
        self.bg_image = str(win.get("bg_image", "") or "")
        self.bg_image_label_text = str(win.get("bg_image_label", "") or "")
        self.img_name_label = ElideLabel()        # un nom trop long finit par « … » (nom entier en infobulle)
        self.img_thumb = QLabel()                 # vignette de l'image choisie
        self.img_thumb.setFixedSize(BG_THUMB_SIZE.width() + 2, BG_THUMB_SIZE.height() + 2)
        self.img_thumb.setStyleSheet(IMG_THUMB_STYLE)
        self.btn_img_choose = QPushButton(tr("btn_bg_window"))
        self.btn_img_choose.setStyleSheet(ITEMS_WINDOW_BTN_STYLE)
        self.btn_img_choose.setToolTip(tr("tip_bg_window"))
        self.btn_img_choose.clicked.connect(self._open_bg_window)
        self.btn_img_remove = QPushButton(tr("btn_img_remove"))
        self.btn_img_remove.setToolTip(tr("tip_img_remove"))
        self.btn_img_remove.clicked.connect(self._remove_bg_image)
        self.img_box = QVBoxLayout()
        self.img_box.setSpacing(8)
        img_top = QHBoxLayout()
        img_top.addWidget(self.img_thumb)
        img_col = QVBoxLayout()
        img_col.setSpacing(6)
        img_col.addWidget(self.img_name_label)
        img_btns = QHBoxLayout()
        img_btns.addWidget(self.btn_img_choose)
        img_btns.addWidget(self.btn_img_remove)
        img_btns.addStretch(1)
        img_col.addLayout(img_btns)
        img_top.addLayout(img_col, 1)
        self.img_box.addLayout(img_top)
        # Information sur la taille de l'image : juste sous le choix de l'image, mise à jour en direct
        self.img_info = WrapLabel()
        self.img_info.setContentsMargins(0, 0, 0, 0)
        self.img_box.addWidget(self.img_info)
        self.img_opacity_slider = QSlider(Qt.Horizontal)
        self.img_opacity_slider.setRange(0, 100)
        self.img_opacity_slider.setValue(int(win.get("bg_image_opacity", 100)))
        self.img_opacity_label = QLabel(f"{self.img_opacity_slider.value()} %")
        self.img_opacity_slider.valueChanged.connect(lambda v: self.img_opacity_label.setText(f"{v} %"))
        self.img_dim_slider = QSlider(Qt.Horizontal)
        self.img_dim_slider.setRange(0, 100)
        self.img_dim_slider.setValue(int(win.get("bg_image_dim", 0)))
        self.img_dim_label = QLabel(f"{self.img_dim_slider.value()} %")
        self.img_dim_slider.valueChanged.connect(lambda v: self.img_dim_label.setText(f"{v} %"))
        # Cadrage de l'image : zoom, positions horizontale et verticale depuis le coin de l'overlay, « Recentrer »
        zoom0, x0, y0 = bg_framing(win)
        self.img_zoom_slider = QSlider(Qt.Horizontal)
        self.img_zoom_slider.setRange(*BG_ZOOM_RANGE)
        self.img_zoom_slider.setValue(zoom0)
        self.img_zoom_label = QLabel(f"{zoom0} %")
        self.img_zoom_slider.valueChanged.connect(self._on_img_zoom)
        self.img_x_slider = QSlider(Qt.Horizontal)
        self.img_y_slider = QSlider(Qt.Horizontal)
        self.img_x_label, self.img_y_label = QLabel(), QLabel()
        # Place de l'image depuis le coin de l'overlay, en pixels (elle se glisse aussi sur le plan)
        for sl, lab, v in ((self.img_x_slider, self.img_x_label, x0), (self.img_y_slider, self.img_y_label, y0)):
            sl.setRange(*BG_LAYER_POS_RANGE)
            sl.setValue(v)
            sl.valueChanged.connect(lambda val, lab=lab: lab.setText(f"{val} px"))
            sl.valueChanged.connect(lambda _v: self.refresh_image_info())     # la place décide si elle couvre
            lab.setText(f"{v} px")
            lab.setMinimumWidth(IMG_POS_LABEL_W)
        self.btn_img_recenter = QPushButton(tr("btn_img_recenter"))
        self.btn_img_recenter.setToolTip(tr("tip_img_recenter"))
        self.btn_img_recenter.clicked.connect(self._recenter_bg_image)
        self.img_zoom_row = slider_row(self.img_zoom_slider, self.img_zoom_label)
        self.img_x_row = slider_row(self.img_x_slider, self.img_x_label)
        self.img_y_row = slider_row(self.img_y_slider, self.img_y_label)
        self.img_opacity_row = slider_row(self.img_opacity_slider, self.img_opacity_label)
        self.img_dim_row = slider_row(self.img_dim_slider, self.img_dim_label)
        self._update_bg_image_controls()

        self.alpha_slider = QSlider(Qt.Horizontal)
        self.alpha_slider.setRange(0, 255)
        self.alpha_slider.setValue(win["bg_alpha"])
        self.alpha_label = QLabel(f"{round(win['bg_alpha'] / 255 * 100)} %")
        self.alpha_slider.valueChanged.connect(
            lambda v: self.alpha_label.setText(f"{round(v / 255 * 100)} %")
        )
        alpha_row = slider_row(self.alpha_slider, self.alpha_label)

        w_bg, f_bg = self._form_body()
        f_bg.addRow(tr("row_opacity"), alpha_row)
        color_row = QHBoxLayout()
        color_row.addWidget(self.btn_bg_color)
        color_row.addStretch()
        f_bg.addRow(tr("row_bg_color"), color_row)
        f_bg.addRow(tr("row_bg_image"), self.img_box)
        f_bg.addRow(tr("row_img_zoom"), self.img_zoom_row)
        f_bg.addRow(tr("row_img_x"), self.img_x_row)
        f_bg.addRow(tr("row_img_y"), self.img_y_row)
        recenter_row = QHBoxLayout()
        recenter_row.addWidget(self.btn_img_recenter)
        recenter_row.addStretch(1)
        f_bg.addRow("", recenter_row)
        f_bg.addRow(tr("row_img_opacity"), self.img_opacity_row)
        f_bg.addRow(tr("row_img_dim"), self.img_dim_row)
        return w_bg

    def _update_fixed_warn(self):
        try:
            lab = self.plan_fixed_warn
            host = self._host()
            scr = host.screen() if host is not None else None
            if scr is None:
                lab.hide()
                return
            a = scr.availableGeometry()
            # Rien ne réduit l'overlay à son écran : la ligne rouge dit seulement qu'il dépasse
            w, h = host.width(), host.height()
            if w > a.width() or h > a.height():
                lab.setText(tr("plan_free_too_big", w=a.width(), h=a.height()))
                lab.show()
            else:
                lab.hide()
        except RuntimeError:
            pass                                # réglages déjà fermés

    def _on_plan_size_changed(self, _v=None):
        ws = self.blocks_ws
        if ws is not None:
            ws._on_target_size()

    def _update_bg_image_controls(self):
        has = bool(self.bg_image)
        self.img_name_label.setText(shown_label(self.bg_image_label_text) or self.bg_image if has else tr("img_none"))
        self.img_thumb.setPixmap(image_thumb(bg_image_path(self.bg_image)) if has else QPixmap())
        for w in (self.btn_img_remove, self.img_opacity_slider, self.img_dim_slider,
                  self.img_zoom_slider, self.img_x_slider, self.img_y_slider, self.btn_img_recenter):
            w.setEnabled(has)
        if self.blocks_ws is not None:
            self.blocks_ws.sync_frame_fields(clean_plan(self.config.get("plan")))   # « Cadre à l'image de fond »
        self.refresh_image_info()

    def _overlay_pixel_size(self) -> tuple[int, int]:
        # Taille réelle de l'overlay en pixels de l'écran (mise à l'échelle de Windows comprise)
        host = self._host()
        try:
            dpr = float(host.devicePixelRatioF()) if host is not None else 1.0
            w = max(1, round(host.width() * dpr)) if host is not None else int(self.config["window"].get("width", 340))
            h = (max(1, round(host.height() * dpr)) if host is not None
                 else int(self.config["window"].get("height", 260)))
        except Exception:
            w, h = int(self.config["window"].get("width", 340)), int(self.config["window"].get("height", 260))
        return w, h

    @staticmethod
    def _image_pixel_size(name: str) -> tuple[int, int] | None:
        # Dimensions de l'image de fond, lues sans la charger entièrement
        size = image_pixel_size(name)
        return (size[0], size[1]) if size else None

    def _recommended_image_text(self) -> tuple[str, bool]:
        # (texte, avertissement ?) : taille conseillée, ou verdict sur l'image choisie (couvre-t-elle l'overlay ?)
        w, h = self._overlay_pixel_size()
        size = self._image_pixel_size(self.bg_image) if self.bg_image else None
        if size is None:
            return tr("img_recommended", w=w, h=h), False
        iw, ih = size
        if is_builtin_label(self.bg_image_label_text):
            return tr("img_builtin_info", iw=iw, ih=ih), False
        zs = self.img_zoom_slider
        zoom = (zs.value() if zs is not None else 100) / 100
        if zoom == 1:
            # L'image garde sa propre taille : nette, mais elle ne couvre pas l'overlay si elle est plus petite ou
            # posée trop loin du coin (sa place X / Y compte, en pixels de l'écran comme w et h)
            host = self._host()
            try:
                dpr = float(host.devicePixelRatioF()) if host is not None else 1.0
            except RuntimeError:
                dpr = 1.0
            xs, ys = getattr(self, "img_x_slider", None), getattr(self, "img_y_slider", None)
            x, y, dw, dh = bg_layer_rect(iw, ih, 100, xs.value() if xs is not None else 0,
                                         ys.value() if ys is not None else 0, dpr)
            covers = x <= 0 and y <= 0 and x + dw >= w and y + dh >= h
            key = "img_center_ok" if covers else "img_center_small"
            return tr(key, iw=iw, ih=ih, w=w, h=h), False
        factor = zoom                           # même règle que le dessin du fond : sa taille × son zoom
        if factor <= 1.02:
            return tr("img_sharp", iw=iw, ih=ih, w=w, h=h), False
        f = format_number(factor)
        # Arrondi au pixel supérieur, sans compter les imprécisions de calcul (1200 × 1,6 = 1920,0000000002)
        nw, nh = int(math.ceil(iw * factor - 1e-6)), int(math.ceil(ih * factor - 1e-6))
        return tr("img_blurry", iw=iw, ih=ih, w=w, h=h, f=f, nw=nw, nh=nh), True

    def refresh_image_info(self):
        # Appelé à l'ouverture, au choix d'une image, au changement de zoom ou de place, et dès que l'overlay change de
        # taille
        lbl = getattr(self, "img_info", None)
        if lbl is None:
            return
        try:
            text, warn = self._recommended_image_text()
        except Exception:
            log_once("Texte de taille d'image :\n" + traceback.format_exc())
            return
        lbl.setText(text)
        lbl.setStyleSheet(f"color: {'#FFB020' if warn else INFO_TEXT_COLOR}; font-size: {INFO_TEXT_PT}pt; "
                          "background: transparent;")

    def _on_img_zoom(self, v: int):
        self.img_zoom_label.setText(f"{v} %")
        self.refresh_image_info()             # le zoom change la netteté de l'image

    def _recenter_bg_image(self):
        self.img_zoom_slider.setValue(100)
        self.img_x_slider.setValue(0)
        self.img_y_slider.setValue(0)

    def _choose_builtin_background(self, key: str) -> bool:
        # Fond dessiné à sa taille native (la même image que sa vignette), puis enregistré comme une image choisie
        # (il suit donc le profil, l'export et l'import) ; le zoom et la position le cadrent
        label = next((lb for k, lb, _f in BUILTIN_BACKGROUNDS if k == key), None)
        if label is None:
            return False
        img = draw_builtin_background(key, *BUILTIN_NATIVE_SIZE)
        try:
            name = save_background_qimage(img)
        except OSError as e:
            log_once(f"Fond intégré non enregistré : {e}")
            show_message(self, tr("msg_title"), tr("img_err_save"))
            return False
        self.bg_image = name
        self.bg_image_label_text = tr("bg_builtin_label", name=tr(label))[:80]
        self._update_bg_image_controls()
        return True

    def _open_bg_window(self):
        # Fenêtre « Image de fond » : le fond choisi est appliqué à sa fermeture (OK, la croix, Échap)
        old = self.bg_window
        if old is not None:
            try:
                old.raise_()
                old.activateWindow()
                return
            except RuntimeError:
                self.bg_window = None     # déjà détruite
        # Aperçu : l'overlay réduit, l'image posée comme sur lui (sa place depuis le coin, son zoom)
        # Place lue dans les curseurs : un mouvement tout juste fait n'est appliqué qu'après un instant
        host = self._host()
        try:
            dpr = float(host.devicePixelRatioF()) if host is not None else 1.0
        except RuntimeError:
            dpr = 1.0
        win = BackgroundWindow(self, self.bg_image, self.bg_image_label_text, self._overlay_pixel_size(), "layer",
                               (self.img_zoom_slider.value(), self.img_x_slider.value(), self.img_y_slider.value()),
                               img_scale=dpr)
        win.setAttribute(Qt.WA_DeleteOnClose)
        owner = self._image_owner()
        win.closed_with.connect(lambda choice: owner == self._image_owner() and self._apply_bg_choice(choice))
        win.destroyed.connect(lambda *_: setattr(self, "bg_window", None))
        self.bg_window = win
        win.show_beside(self)

    def _apply_bg_choice(self, choice: tuple):
        # Un autre fond : cadrage remis au centre, à 100 %, seulement s'il a bien été pris (une image illisible
        # laisse le fond et son cadrage tels quels)
        kind = choice[0]
        taken = False
        if kind == "none":
            self._remove_bg_image()
        elif kind == "builtin":
            taken = self._choose_builtin_background(choice[1])
        elif kind == "file":
            taken = self._import_bg_file(choice[1])
        if taken:
            self._recenter_bg_image()
        self._schedule_live_apply(0)

    def _import_bg_file(self, path: str) -> bool:
        try:
            name = import_background_image(path)
        except ValueError as e:
            show_message(self, tr("msg_title"), tr(import_error_key(e)))
            return False
        except OSError as e:
            log_once(f"Image de fond non copiée : {e}")
            show_message(self, tr("msg_title"), tr("img_err_save"))
            return False
        self.bg_image = name
        self.bg_image_label_text = Path(path).name[:80]
        self._update_bg_image_controls()
        return True

    def _remove_bg_image(self):
        self.bg_image = ""
        self.bg_image_label_text = ""
        self._update_bg_image_controls()

    def _adopt_host_geometry(self):
        # Après un placement ou un changement de taille : la géométrie réelle de l'overlay est reprise
        host = self._host()
        if host is None:
            return
        hw = host.config["window"]
        for k in ("x", "y", "width", "height"):
            if k in hw:
                self.config["window"][k] = hw[k]
