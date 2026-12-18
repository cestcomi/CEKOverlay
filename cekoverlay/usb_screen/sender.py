# Envoi à l'écran USB dans un fil à part : l'interface ne l'attend jamais. La dernière image gagne (une image qui
# n'a pas pu partir est remplacée par la suivante), une commande est toujours écrite en entier (une commande coupée
# fige l'écran), l'écran est cherché et rouvert tout seul quand on le débranche et le rebranche.

import collections
import threading
import time

from cekoverlay.paths import log_once
from cekoverlay.usb_screen import frames, link
from cekoverlay.usb_screen import protocol as P

RETRY_S = 3                             # nouvel essai quand l'écran manque ou que son port est pris
RECOVER_ZEROS = 2_200_000               # octets de zéros qui débloquent un écran resté au milieu d'une image
FULL_EVERY_S = 60                       # une image entière par minute : un écran qui a raté des zones se refait
LOAD_FRAMES = 5                         # charge : la plus grosse des 5 dernières mises à jour
EVENTS_MAX = 200                        # étapes gardées pour le rapport de l'écran USB


class Sender(threading.Thread):
    def __init__(self, port: str, brightness: int, screen_on: bool):
        super().__init__(daemon=True, name="usb_screen")
        self.port_setting = port        # « auto », « sim » ou « COM3 »
        self.port = ""                  # port ouvert
        self.state = "searching"        # searching / busy / connected / frozen / lost / missing / stopped
        self.sizes: list[int] = []      # octets des dernières mises à jour (sans la première image entière)
        self._cond = threading.Condition()
        self._frame: bytes | None = None
        self.brightness = int(brightness)   # gardés : renvoyés à chaque ouverture de l'écran
        self.screen_on = bool(screen_on)
        self._bright: int | None = None
        self._on: bool | None = None
        self._stop = False
        self._final = None              # à la fermeture : une dernière image, ou "off"
        # Pour le rapport : dernières étapes (heure, texte) et mesures de l'envoi
        self.events: collections.deque = collections.deque(maxlen=EVENTS_MAX)
        self.hello_reply = b""                  # réponse de l'écran au salut (rapport)
        self.stats = {"opened": 0, "frames": 0, "bytes": 0, "send_s": 0.0, "full_ms": 0, "last_ms": 0,
                      "max_ms": 0, "errors": 0}
        self._last_note = ""

    # -- demandes de l'interface ---------------------------------------------------------------------
    def propose(self, frame: bytes) -> None:
        with self._cond:
            self._frame = frame
            self._cond.notify()

    def set_brightness(self, percent: int) -> None:
        with self._cond:
            self.brightness = self._bright = int(percent)
            self._cond.notify()

    def set_screen_on(self, on: bool) -> None:
        with self._cond:
            self.screen_on = self._on = bool(on)
            self._cond.notify()

    def stop(self, final=None) -> None:
        # final : dernière image à montrer, "off" pour éteindre l'écran, None pour le laisser tel quel
        with self._cond:
            self._final = final
            self._stop = True
            self._cond.notify()

    def note(self, text: str, repeat: bool = True) -> None:
        # Une étape pour le rapport ; repeat=False : pas deux fois de suite la même (recherche toutes les 3 s)
        if not repeat and text == self._last_note:
            return
        self._last_note = text
        self.events.append((time.strftime("%H:%M:%S"), text))

    def load_percent(self) -> int:
        return round(100 * max(self.sizes) / P.RATE_BYTES_S) if self.sizes else 0

    # -- fil d'envoi ------------------------------------------------------------------------------------
    def _wait(self, seconds: float) -> None:
        with self._cond:
            if not self._stop:
                self._cond.wait(seconds)

    def _resolve_port(self) -> str:
        # Port choisi à la main : seulement s'il porte bien un écran reconnu ; un autre appareil série qui aurait
        # pris ce numéro (Arduino, imprimante…) ne reçoit jamais d'image ni de RESET. Le simulateur n'a pas de port
        if self.port_setting == "sim":
            return "sim"
        found = link.find_screens()
        if self.port_setting != "auto":
            return self.port_setting if self.port_setting in found else ""
        return found[0] if found else ""

    def run(self):
        if not link.available():
            self.state = "missing"
            self.note("pyserial manque : envoi impossible")
            return
        self.note(f"envoi démarré (écran : {self.port_setting}, luminosité {self.brightness} %, "
                  f"{'allumé' if self.screen_on else 'éteint'})")
        while not self._stop:
            port = self._resolve_port()
            if not port:
                self.state = "searching"
                self.note("aucun écran trouvé (recherche toutes les 3 s)", repeat=False)
                self._wait(RETRY_S)
                continue
            try:
                ln = link.open_link(port)
            except link.LinkBusy as e:
                self.state = "busy"
                self.note(f"{port} occupé par un autre programme ({e})", repeat=False)
                self._wait(RETRY_S)
                continue
            except Exception as e:
                self.state = "searching"
                self.note(f"ouverture de {port} impossible : {type(e).__name__}: {e}", repeat=False)
                log_once(f"Écran USB : ouverture de {port} impossible : {type(e).__name__}: {e}")
                self._wait(RETRY_S)
                continue
            self.port = port
            self.stats["opened"] += 1
            self.note(f"{port} ouvert")
            try:
                self._session(ln)
            except Exception as e:
                if link.is_timeout(e):
                    self.state = "frozen"
                    self.stats["errors"] += 1
                    self.note(f"{port} n'avale plus rien (écran figé) : essai de déblocage")
                    log_once(f"Écran USB : {port} n'avale plus rien, essai de déblocage")
                    self._recover(ln)
                else:
                    self.state = "lost"
                    self.stats["errors"] += 1
                    self.note(f"lien coupé : {type(e).__name__}: {e}")
                    log_once(f"Écran USB : lien coupé ({type(e).__name__}: {e})")
            finally:
                try:
                    ln.close()
                except Exception:
                    pass
            if not self._stop:
                self._wait(1)
        self.state = "stopped"
        self.note("envoi arrêté")

    def _session(self, ln) -> None:
        # Ouverture (une commande à la fois, avec une pause), puis une image entière, puis les zones changées
        with self._cond:
            self._bright = self._on = None
            opening = [P.hello(), P.orientation_portrait(), P.brightness(self.brightness)]
            if not self.screen_on:
                opening.append(P.simple(P.SCREEN_OFF))
        for k, cmd in enumerate(opening):
            link.write(ln, cmd)
            if k == 0:
                self._read_hello(ln)
            time.sleep(P.OPEN_PAUSE_S)
        self.note("salut, sens et luminosité envoyés" + ("" if self.screen_on else ", écran éteint"))
        prev = None
        full_at = time.monotonic()
        self.state = "connected"
        while True:
            with self._cond:
                while not (self._stop or self._frame is not None or self._bright is not None
                           or self._on is not None):
                    self._cond.wait(1.0)
                frame, self._frame = self._frame, None
                bright, self._bright = self._bright, None
                on, self._on = self._on, None
                stop, final = self._stop, self._final
            if bright is not None:
                link.write(ln, P.brightness(bright))
                self.note(f"luminosité {bright} %")
            if on is not None:
                link.write(ln, P.simple(P.SCREEN_ON if on else P.SCREEN_OFF))
                self.note("écran allumé" if on else "écran éteint")
                if on:
                    prev = None                 # écran rallumé : image entière
            if stop:
                self.note("fermeture : " + ("écran éteint" if final == "off" else
                                            "dernière image" if isinstance(final, bytes) else "écran laissé tel quel"))
                if final == "off":
                    link.write(ln, P.simple(P.SCREEN_OFF))
                elif isinstance(final, bytes):
                    self._send(ln, prev, final)
                return
            if frame is not None:
                if time.monotonic() - full_at >= FULL_EVERY_S:
                    prev, full_at = None, time.monotonic()      # image entière de temps en temps
                t0 = time.perf_counter()
                size = self._send(ln, prev, frame)
                self._measure(size, time.perf_counter() - t0, full=prev is None)
                if prev is not None:
                    self.sizes = (self.sizes + [size])[-LOAD_FRAMES:]
                prev = frame

    def _read_hello(self, ln) -> None:
        # Réponse de l'écran au salut (6 octets) : notée pour le rapport (un écran d'un autre modèle s'y reconnaît)
        try:
            reply = ln.read(6)
        except Exception as e:
            reply = b""
            self.note(f"réponse au salut illisible : {type(e).__name__}: {e}")
        self.hello_reply = bytes(reply or b"")
        self.note("réponse au salut : " + (self.hello_reply.hex(" ") if self.hello_reply else "aucune"))

    def _measure(self, size: int, seconds: float, full: bool) -> None:
        st = self.stats
        ms = round(seconds * 1000)
        st["frames"] += 1
        st["bytes"] += size
        st["send_s"] += seconds
        st["last_ms"] = ms
        st["max_ms"] = max(st["max_ms"], ms)
        if full:
            st["full_ms"] = ms
            rate = size / seconds / 1000 if seconds > 0 else 0
            self.note(f"image entière envoyée : {size // 1000} Ko en {ms} ms ({rate:.0f} Ko/s)")

    @staticmethod
    def _send(ln, prev: bytes | None, frame: bytes) -> int:
        size = 0
        for cmd in frames.commands(frame, frames.split(frames.changed_rects(prev, frame))):
            link.write(ln, cmd)
            size += len(cmd)
        return size

    def _recover(self, ln) -> None:
        # Écran resté au milieu d'une image (il attend des pixels et ignore tout) : des zéros pour finir cette image,
        # puis RESET ; l'écran revient sur son port (peut-être un autre) et repart d'une image entière
        self.note("déblocage : zéros puis RESET")
        try:
            zeros = bytes(link.CHUNK)
            for _ in range(RECOVER_ZEROS // link.CHUNK):
                if self._stop:
                    return              # appli qui se ferme : le fil s'arrête proprement, pas au milieu d'un envoi
                ln.write(zeros)
            ln.flush()
            link.write(ln, P.simple(P.RESET))
        except Exception as e:
            self.note(f"déblocage raté : {type(e).__name__}: {e}")
            log_once(f"Écran USB : déblocage raté ({type(e).__name__}: {e}) : le débrancher et le rebrancher")
            return
        self._wait(5)
