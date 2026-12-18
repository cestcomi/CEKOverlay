# Rapport de l'écran USB : un fichier texte à renvoyer après un essai sur un vrai écran (PC, ports COM, réglages,
# étapes de l'envoi et mesures, lignes « Écran USB » du journal). Rien de personnel : ni profil, ni noms d'overlays,
# ni capteurs, ni chemins du PC.

import platform
import re
import time
from pathlib import Path

from cekoverlay.config import clean_usb_screen
from cekoverlay.paths import CONFIG_PATH, LOG_PATH
from cekoverlay.usb_screen import link
from cekoverlay.usb_screen import protocol as P
from cekoverlay.version import APP_DISPLAY_NAME, APP_VERSION, VERSION_HISTORY

REPORT_PATH = CONFIG_PATH.with_name("cekoverlay_rapport_usb.txt")
LOG_LINES = 80                      # dernières lignes du journal sur l'écran USB, traces comprises
_LOG_ENTRY = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
# Chemins du PC (« C:\Users\<compte>\…\overlay.py ») : seul le nom du fichier est gardé. Entre guillemets ou
# apostrophes (traces, messages d'erreur), tout le chemin, espaces compris ; ailleurs, jusqu'au premier espace
_QUOTED_PATH = re.compile(r'(["\'])(?:[A-Za-z]:|\\\\)[^"\'\r\n]*[\\/]([^"\'\\/]*)\1')
_PATH = re.compile(r'(?:[A-Za-z]:|\\\\[^\\\s"]+)[\\/](?:[^"\s\\/]*[\\/])*')


def strip_paths(line: str) -> str:
    # Chemins retirés d'une ligne du journal (le nom du compte Windows en fait partie) ; le nom du fichier reste
    return _PATH.sub("", _QUOTED_PATH.sub(r'\1\2\1', line))


def _pc_lines() -> list[str]:
    from PySide6 import __version__ as qt_version
    from PySide6.QtGui import QGuiApplication
    lines = [f"{APP_DISPLAY_NAME} {APP_VERSION} — {VERSION_HISTORY[0][2]['fr']}",
             f"Windows : {platform.platform()}",
             f"Python {platform.python_version()} ; PySide6 {qt_version} ; pyserial {_pyserial_version()}"]
    for s in QGuiApplication.screens():
        g = s.geometry()
        lines.append(f"Écran du PC : {g.width()} × {g.height()} à {round(s.devicePixelRatio() * 100)} %")
    return lines


def _pyserial_version() -> str:
    try:
        import serial
        return serial.__version__
    except Exception:
        return "absent"


def _port_lines() -> list[str]:
    ports = link.port_list()
    if not ports:
        return ["aucun port COM"]
    out, found = [], link.find_screens()          # lue une fois (elle relit tous les ports)
    for p in ports:
        ids = f"{p['vid']:04X}:{p['pid']:04X}" if p["vid"] is not None and p["pid"] is not None else "—"
        mark = "  ← écran reconnu" if p["device"] in found else ""
        # Numéro de série et fabricant : seulement pour un écran (celui d'un autre appareil, Bluetooth par exemple,
        # peut dire de quel appareil il s'agit)
        screen = (p["vid"], p["pid"]) == (link.SCREEN_VID, link.SCREEN_PID)
        more = f" ; série « {p['serial']} » ; fabricant « {p['maker']} »" if screen else ""
        out.append(f"{p['device']} : {p['description']} ; VID:PID {ids}{more}{mark}")
    return out


def _settings_lines(out) -> list[str]:
    st = clean_usb_screen(out.host.config["window"].get("usb_screen"))
    oid = out.current_overlay(st)
    w, h = out.screen_size()
    blocks = []
    if out.view is not None:
        kinds: dict = {}
        for b in out.view.config.get("blocks") or []:
            if b.get("enabled", True):
                kinds[b.get("type")] = kinds.get(b.get("type"), 0) + 1
        blocks = [f"{k} × {n}" for k, n in sorted(kinds.items())]
    return [f"Envoi : {'coché' if st['on'] else 'non coché'} ; écran choisi : {st['port']}",
            f"Sens : {'à l’envers' if st['flip'] else 'à l’endroit'} ; luminosité {st['brightness']} % ; "
            f"animations {'oui' if st['animations'] else 'non'} ; écran {'éteint' if st['screen_off'] else 'allumé'}",
            f"À la fermeture : {st['on_close']}",
            f"Overlay envoyé : {'oui' if oid else 'aucun'} ; {w} × {h}"
            + (f" ; blocs affichés : {', '.join(blocks)}" if blocks else "")]


def _send_lines(out) -> list[str]:
    snd = out.sender or out.last_sender
    lines = [f"État : {out.state()} ; port ouvert : {snd.port if snd is not None and snd.port else '—'}"]
    if snd is None:
        return lines + ["Envoi jamais démarré pendant cette session"]
    s = snd.stats
    rate = s["bytes"] / s["send_s"] / 1000 if s["send_s"] > 0 else 0
    lines += [f"Réponse au salut : {snd.hello_reply.hex(' ') if snd.hello_reply else 'aucune'}"]
    lines += [f"Ouvertures : {s['opened']} ; images envoyées : {s['frames']} ; {s['bytes'] // 1000} Ko en tout ; "
              f"erreurs : {s['errors']}",
              f"Image entière : {s['full_ms']} ms ; dernière mise à jour : {s['last_ms']} ms ; la plus longue : "
              f"{s['max_ms']} ms",
              f"Débit réel moyen : {rate:.0f} Ko/s (prévu : environ {P.RATE_BYTES_S // 1000} Ko/s) ; "
              f"charge : {snd.load_percent()} %",
              "", "Dernières étapes :"]
    lines += [f"  {t}  {text}" for t, text in list(snd.events)] or ["  aucune"]
    return lines


def _log_lines() -> list[str]:
    try:
        text = Path(LOG_PATH).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ["journal absent"]
    # Une entrée du journal commence par sa date ; ses lignes suivantes (la trace de l'erreur) vont avec elle
    entries: list[list[str]] = []
    for ln in text.splitlines():
        if _LOG_ENTRY.match(ln) or not entries:
            entries.append([ln])
        else:
            entries[-1].append(ln)
    found = [strip_paths(ln)
             for e in entries if "Écran USB" in "\n".join(e) for ln in e][-LOG_LINES:]
    return found or ["aucune ligne « Écran USB »"]


def report_text(out) -> str:
    parts = [("Rapport de l'écran USB (EXPÉRIMENTAL) — " + time.strftime("%Y-%m-%d %H:%M:%S"), []),
             ("PC", _pc_lines()), ("Ports COM", _port_lines()), ("Réglages de l'écran USB", _settings_lines(out)),
             ("Envoi", _send_lines(out)), ("Journal", _log_lines())]
    text = []
    for title, lines in parts:
        text += [title, "-" * len(title)] + lines + [""]
    return "\n".join(text)


def write_report(out) -> Path:
    REPORT_PATH.write_text(report_text(out), encoding="utf-8")
    return REPORT_PATH
