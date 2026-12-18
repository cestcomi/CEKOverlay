# Sortie vers l'écran USB : l'overlay choisi pour l'écran est construit hors écran (fenêtre jamais montrée sur le PC)
# avec les capteurs de l'overlay du PC, dessiné chaque seconde et confié au fil d'envoi. Ses alarmes (colonne « Sur »
# de la Programmation) et ses deux raccourcis sont ici ; l'écran du PC n'en dépend jamais.

import json
import traceback
from datetime import datetime

from PySide6.QtCore import QObject, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication

from cekoverlay.config import (
    clean_usb_screen,
    config_with_overlay,
    overlay_part,
    profile_overlays,
    stored_overlay,
    usb_overlay_ids,
)
from cekoverlay.paths import log_once
from cekoverlay.plan import USB_SCREEN_SIZES, clean_plan
from cekoverlay.schedule import USB_OFF, last_alarm, seen_not_ahead
from cekoverlay.texts import tr
from cekoverlay.ui.anim import frozen_animations
from cekoverlay.ui.overlay import CEKOverlayWindow
from cekoverlay.usb_screen import frames
from cekoverlay.usb_screen.sender import Sender
from cekoverlay.version import APP_DISPLAY_NAME
from cekoverlay.winapi import GlobalHotkey

TICK_MS = 1000                      # une image par seconde, comme les capteurs
STOP_WAIT_S = 6                     # à la fermeture : la commande en cours finit, puis la dernière image part
USB_TOGGLE_ID = 0x4347              # raccourci « Écran USB allumé / éteint »
USB_NEXT_ID = 0x4348                # raccourci « Overlay USB suivant »
SIG_KEYS = ("language", "number_format", "date_format", "hour_format", "selected_sensors")


class UsbOutput(QObject):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.view: CEKOverlayWindow | None = None
        self.sender: Sender | None = None
        self.preview = None                 # fenêtre « Aperçu de l'écran USB », ouverte ou non
        self.last_sender: Sender | None = None
        self._shape = tuple(USB_SCREEN_SIZES[0])     # couché ou debout : celui du dernier overlay dessiné
        self._view_sig = None
        self.hotkey = GlobalHotkey(USB_TOGGLE_ID)
        self.hotkey.triggered.connect(self.toggle_screen)
        self.next_hotkey = GlobalHotkey(USB_NEXT_ID)
        self.next_hotkey.triggered.connect(self.next_overlay)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(TICK_MS)
        QApplication.instance().aboutToQuit.connect(self.shutdown)
        QTimer.singleShot(0, self.tick)

    # -- réglages ------------------------------------------------------------------------------------
    def settings(self) -> dict:
        return clean_usb_screen(self.host.config["window"].get("usb_screen"))

    def _set(self, **values) -> None:
        st = self.settings()
        st.update(values)
        self.host.config["window"]["usb_screen"] = st
        self.host._save()

    def _blocked(self) -> bool:
        # Réglages ouverts ou question à l'écran : ils ont leur propre copie des réglages, on n'y touche pas
        dlg = self.host._settings_dialog
        return (dlg is not None and dlg.isVisible()) or QApplication.activeModalWidget() is not None

    def overlay_ids(self) -> list[str]:
        ids = usb_overlay_ids(self.host.config)
        return [oid for oid, _n in profile_overlays(self.host.config) if oid in ids]

    def current_overlay(self, st: dict | None = None) -> str:
        st = st or self.settings()
        ids = self.overlay_ids()
        return st["overlay"] if st["overlay"] in ids else (ids[0] if ids else "")

    # -- gestes (menu, raccourcis) -------------------------------------------------------------------
    def _manual(self, **values) -> None:
        # Choix à la main : une alarme de l'écran USB qui attendait est tenue pour faite
        if self._blocked():
            return
        sched = self.host.config.get("schedule")
        if isinstance(sched, dict):
            sched["seen_usb"] = datetime.now().isoformat(timespec="minutes")
        self._set(**values)
        self.tick()

    def choose_overlay(self, oid: str) -> None:
        self._manual(overlay=oid, screen_off=False)

    def toggle_screen(self) -> None:
        self._manual(screen_off=not self.settings()["screen_off"])

    def set_sending(self, on: bool) -> None:
        if not self._blocked():
            self._set(on=bool(on))
            self.tick()

    def next_overlay(self) -> None:
        ids = self.overlay_ids()
        if ids:
            cur = self.current_overlay()
            self.choose_overlay(ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ids[0])

    # -- chaque seconde ------------------------------------------------------------------------------
    def tick(self) -> None:
        try:
            self._step()
        except Exception:
            log_once("Écran USB :\n" + traceback.format_exc())

    def _step(self) -> None:
        st = self.settings()
        for hk, text in ((self.hotkey, st["hotkey"]), (self.next_hotkey, st["next_hotkey"])):
            if hk.text != text:
                hk.register(text)
        if self._check_alarms():
            st = self.settings()
        if not st["on"]:
            # Envoi arrêté : rien ne part ; l'aperçu, s'il est ouvert, montre quand même l'overlay de l'écran.
            # L'appli tourne toujours : l'écran s'éteint (« CEKOverlay fermé » n'est dit qu'à la fermeture)
            self._stop_sender(dict(st, on_close="off"))
            if self.preview is None:
                self._drop_view()
            else:
                self._preview_step(st)
            return
        if (self.sender is not None and self.sender.state == "missing"
                and self.sender.port_setting == st["port"]):
            return          # pyserial manque : le fil s'est arrêté en le disant, le relancer n'y changerait rien
        if self.sender is None or self.sender.port_setting != st["port"] or not self.sender.is_alive():
            self._stop_sender(None)
            old = self.last_sender
            if old is not None and old.is_alive():
                return      # l'envoi d'avant finit sa commande et libère le port : le suivant part au coup d'après
            self.sender = Sender(st["port"], st["brightness"], not st["screen_off"])
            self.sender.start()
        if self.sender.brightness != st["brightness"]:
            self.sender.set_brightness(st["brightness"])
        if self.sender.screen_on == st["screen_off"]:
            self.sender.set_screen_on(not st["screen_off"])
        img = self._preview_step(st)
        if img is not None and not st["screen_off"]:
            self.sender.propose(self.panel_frame(img, st))

    def _preview_step(self, st: dict):
        # Image de l'écran (overlay de l'écran USB dessiné, ou message), montrée dans l'aperçu ; None : écran éteint
        if st["screen_off"]:
            self.show_preview(None)
            return None
        oid = self.current_overlay(st)
        if not oid:
            self._drop_view()
            img = self.message_image(tr("usb_no_overlay"), self._shape)
        else:
            self._sync_view(oid)
            self.host.extra_history_keys = self.view._history_keys()
            img = self.render_image(st)
        self.show_preview(img)
        return img

    def show_preview(self, img) -> None:
        if self.preview is None:
            return
        if img is None:
            w, h = self.screen_size()
            img = QImage(w, h, QImage.Format_RGB32)
            img.fill(QColor(0, 0, 0))
        from cekoverlay.usb_screen.hooks import state_text
        self.preview.show_image(img, state_text(self))

    def open_preview(self) -> None:
        from cekoverlay.usb_screen.preview import UsbPreview
        if self.preview is None:
            self.preview = UsbPreview(self)
        self.preview.show()
        self.preview.raise_()
        self.preview.activateWindow()
        self.tick()

    def _check_alarms(self) -> bool:
        # Dernière alarme de l'écran USB passée et pas encore faite : son overlay, ou l'écran éteint (réglages
        # fermés seulement, comme pour l'écran du PC)
        host = self.host
        sched = host.config.get("schedule")
        ids = usb_overlay_ids(host.config)
        if not isinstance(sched, dict) or not ids:
            return False
        now = datetime.now()
        last = last_alarm(sched.get("alarms") or [], ids | {USB_OFF}, now)
        if last is None:
            return False
        when = last[0].isoformat(timespec="minutes")
        seen = seen_not_ahead(sched, now, "seen_usb")
        if (seen and when <= seen) or self._blocked():
            return False
        sched["seen_usb"] = when
        oid = last[1]["overlay"]
        self._set(**({"screen_off": True} if oid == USB_OFF else {"overlay": oid, "screen_off": False}))
        return True

    # -- l'overlay de l'écran ------------------------------------------------------------------------
    def _overlay_sig(self, oid: str) -> str:
        cfg = self.host.config
        raw = overlay_part(cfg) if cfg.get("active_overlay") == oid else stored_overlay(cfg, oid)
        return json.dumps([raw] + [cfg.get(k) for k in SIG_KEYS], sort_keys=True, default=str)

    def _sync_view(self, oid: str) -> None:
        # L'overlay de l'écran suit les réglages : celui que le PC affiche (pour le modifier) tel qu'il est en
        # mémoire, les autres tels qu'enregistrés
        sig = self._overlay_sig(oid)
        if self.view is not None and sig == self._view_sig:
            return
        host = self.host
        if host.config.get("active_overlay") == oid:
            cfg = json.loads(json.dumps(host.config))
        else:
            cfg = config_with_overlay(host.config, oid)
        if cfg is None:
            return
        if self.view is None:
            self.view = CEKOverlayWindow(usb_config=cfg, host=host)
            self.view.setAttribute(Qt.WA_DontShowOnScreen, True)
            self.view.show()
        else:
            self.view.show_usb_config(cfg)
        self._view_sig = sig

    def _drop_view(self) -> None:
        if self.view is not None:
            self.view.timer.stop()
            self.view.hide()
            self.view.deleteLater()
            self.view = None
            self._view_sig = None
            self.host.extra_history_keys = set()

    def screen_size(self) -> list[int]:
        plan = clean_plan(self.view.config.get("plan")) if self.view is not None else None
        return list(plan["target"]) if plan and plan["usb"] else list(USB_SCREEN_SIZES[0])

    def render_image(self, st: dict) -> QImage:
        # L'overlay dessiné pixel pour pixel sur fond noir (l'écran n'a pas de transparence)
        w, h = self.screen_size()
        self._shape = (w, h)            # couché ou debout : les messages suivants le sont aussi
        img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        img.fill(QColor(0, 0, 0))
        with frozen_animations(not st["animations"]):
            self.view.render(img)
        return img

    def render(self, st: dict) -> bytes:
        return self.panel_frame(self.render_image(st), st)

    @staticmethod
    def panel_frame(img: QImage, st: dict) -> bytes:
        # Image couchée ou debout tournée pour l'écran (portrait), à l'envers si demandé
        return frames.panel_bytes(img, (90 if img.width() > img.height() else 0) + (180 if st["flip"] else 0))

    def message_frame(self, text: str, st: dict) -> bytes:
        return self.panel_frame(self.message_image(text, self._shape), st)

    @staticmethod
    def message_image(text: str, size=None) -> QImage:
        # Message de l'écran, couché ou debout comme le dernier overlay envoyé (size)
        w, h = size or USB_SCREEN_SIZES[0]
        img = QImage(w, h, QImage.Format_RGB32)
        img.fill(QColor(0, 0, 0))
        p = QPainter(img)
        p.setPen(QColor("#8D99AE"))
        f = QFont()
        f.setPixelSize(18)
        p.setFont(f)
        p.drawText(QRect(0, 40, w, 40), Qt.AlignCenter, APP_DISPLAY_NAME)
        p.setPen(QColor("#E9ECEF"))
        f.setPixelSize(24)
        p.setFont(f)
        p.drawText(QRect(20, 90, w - 40, h - 130), Qt.AlignCenter | Qt.TextWordWrap, text)
        p.end()
        return img

    # -- fermeture -----------------------------------------------------------------------------------
    def _stop_sender(self, st: dict | None, wait: bool = False) -> None:
        # st : ce que l'écran montre ensuite (« CEKOverlay fermé » ou éteint) ; None : laissé tel quel.
        # wait : seulement à la fermeture de l'appli (la dernière image doit partir) ; sinon l'interface ne
        # l'attend pas, le fil finit seul
        if self.sender is None:
            return
        final = None
        if st is not None:
            final = "off" if st["on_close"] == "off" else self.message_frame(tr("usb_closed"), st)
        self.sender.stop(final)
        if wait:
            self.sender.join(STOP_WAIT_S)
        self.last_sender, self.sender = self.sender, None     # ses étapes restent pour le rapport

    def shutdown(self) -> None:
        self.timer.stop()
        if self.preview is not None:
            self.preview.close()
        for hk in (self.hotkey, self.next_hotkey):
            hk.unregister()
        self._stop_sender(self.settings(), wait=True)

    def state(self) -> str:
        # État montré dans les réglages et le menu : off / screen_off / no_overlay, ou celui du fil d'envoi
        st = self.settings()
        if not st["on"]:
            return "off"
        if self.sender is None:
            return "searching"
        if self.sender.state == "connected":
            if st["screen_off"]:
                return "screen_off"
            if not self.current_overlay(st):
                return "no_overlay"
        return self.sender.state
