# Source LibreHardwareMonitor : l'application LibreHardwareMonitor (lancée par l'utilisateur, en administrateur,
# avec son pilote) publie ses capteurs par son serveur web (Options → Remote Web Server), sur
# http://127.0.0.1:<port>/data.json. On lit ce fichier une fois par seconde, en arrière-plan.

import json
import re
import threading

from cekoverlay.paths import log_once
from cekoverlay.sources.base import SensorSource, make_reading

LHM_DEFAULT_PORT = 8085

# Type LibreHardwareMonitor (champ « Type », ou nom du groupe dans les anciennes versions) → type commun
LHM_TYPES = {
    "Temperature": "temperature", "Voltage": "voltage", "Fan": "fan", "Current": "current", "Power": "power",
    "Clock": "clock", "Frequency": "clock", "Load": "usage", "Control": "usage", "Level": "usage",
}
LHM_GROUPS = {
    "Temperatures": "Temperature", "Voltages": "Voltage", "Fans": "Fan", "Currents": "Current",
    "Powers": "Power", "Clocks": "Clock", "Frequencies": "Frequency", "Loads": "Load",
    "Controls": "Control", "Levels": "Level",
}
# Unité des coefficients du processeur (« 48.0 » sans unité, type « Factor » d'un /amdcpu/… ou /intelcpu/… ;
# les compteurs des SSD, « Power On Hours », sont aussi des « Factor » mais restent sans unité)
LHM_CPU_FACTOR_UNIT = "×"
# « 45.3 °C », « 45,3 °C », « 1 234,5 MHz », « -3.2 V » : nombre puis unité
_VALUE_RE = re.compile(r"^\s*([-+]?[\d\s\u00a0\u202f.,]*\d)\s*(.*?)\s*$")


def parse_lhm_value(value) -> tuple[float | None, str]:
    # (nombre, unité) d'une valeur du serveur web ; (None, "") si ce n'est pas une mesure
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value), ""
    if not isinstance(value, str):
        return None, ""
    m = _VALUE_RE.match(value)
    if not m:
        return None, ""
    num = re.sub(r"[\s\u00a0\u202f]", "", m.group(1))
    if "," in num and "." in num:
        # Le dernier séparateur est la virgule décimale, l'autre sépare les milliers
        if num.rfind(",") > num.rfind("."):
            num = num.replace(".", "").replace(",", ".")
        else:
            num = num.replace(",", "")
    elif num.count(",") == 1:
        num = num.replace(",", ".")
    else:
        num = num.replace(",", "")
    try:
        return float(num), m.group(2)
    except ValueError:
        return None, ""


# Débits (type « Throughput ») : LibreHardwareMonitor écrit « 64.4 KB/s » sous 1 Mo/s et « 3.7 MB/s » au-dessus ;
# lus en octets par seconde (« RawValue », sinon « Value » converti) et donnés dans une unité fixe,
# KB/s pour le réseau, MB/s pour le reste (disques, bus PCIe du GPU) ; base 1024 comme LibreHardwareMonitor
LHM_RATE_FACTORS = {"B/S": 1.0, "KB/S": 1024.0, "MB/S": 1024.0 ** 2, "GB/S": 1024.0 ** 3}
LHM_RATE_NET_UNIT = "KB/s"
LHM_RATE_UNIT = "MB/s"


def lhm_throughput(node: dict, value: float, unit: str, local: str, name: str = "") -> tuple[float, str]:
    raw, raw_unit = parse_lhm_value(node.get("RawValue"))
    if raw is not None and raw_unit.strip().upper() in ("", "B/S"):
        bps = raw
    else:
        f = LHM_RATE_FACTORS.get((unit or "").strip().upper())
        if f is None:
            return value, unit                  # unité inconnue : laissée telle quelle
        bps = value * f
    low = name.lower()
    if local.split("/")[0] == "nic" or "download" in low or "upload" in low:
        return bps / 1024.0, LHM_RATE_NET_UNIT
    return bps / 1024.0 ** 2, LHM_RATE_UNIT


def parse_lhm_tree(root: dict, source_id: str = "lhm") -> dict[str, dict]:
    # Arbre de data.json : racine → ordinateur → matériel (→ sous-matériel) → groupe (« Temperatures »…) → capteur.
    # L'appareil d'un capteur est le parent de son groupe
    out: dict[str, dict] = {}

    def walk(node, parents):
        kids = node.get("Children") or []
        if not kids and len(parents) >= 3 and "Value" in node:
            value, unit = parse_lhm_value(node.get("Value"))
            if value is None:
                return
            group = str(parents[-1].get("Text") or "").strip()
            device = str(parents[-2].get("Text") or "").strip()      # « Samsung SSD 850 EVO 500GB␣ »
            name = str(node.get("Text") or "").strip()
            ltype = node.get("Type") or LHM_GROUPS.get(group, "")
            sid = node.get("SensorId")
            local = sid.strip("/") if isinstance(sid, str) and sid.strip("/") else f"{device}/{group}/{name}".lower()
            if ltype == "TimeSpan" or unit.startswith(":"):
                return                          # durée (« 1.02:03:04 ») : pas une mesure
            if ltype == "Throughput":
                value, unit = lhm_throughput(node, value, unit, local, name)
            if not unit and ltype == "Factor" and local.split("/")[0].endswith("cpu"):
                unit = LHM_CPU_FACTOR_UNIT
            r = make_reading(source_id, local, device, name, LHM_TYPES.get(ltype, "other"), unit, value)
            out.setdefault(r["key"], r)
            return
        for child in kids:
            if isinstance(child, dict):
                walk(child, parents + [node])

    if isinstance(root, dict):
        walk(root, [])
    return out


class LHMSource(SensorSource):
    source_id = "lhm"
    INTERVAL_S = 1.0
    TIMEOUT_S = 0.8
    # LibreHardwareMonitor est « non détecté » après FAILS_BEFORE_DOWN lectures ratées de suite (une seule peut rater
    # quand il est occupé) ; d'ici là on garde le dernier bon résultat
    FAILS_BEFORE_DOWN = 2
    RETRY_S = 0.3                   # après une lecture ratée, on réessaie plus vite (absent en 2 à 3 s)

    def __init__(self, port: int = LHM_DEFAULT_PORT, host: str = "127.0.0.1", background: bool = True):
        self.port = int(port)
        self.url = f"http://{host}:{self.port}/data.json"
        self._opener = None                               # préparé à la première lecture (_open)
        self._lock = threading.Lock()
        self._result: tuple[bool, dict] = (True, {})    # avant la 1re lecture : « disponible, sans capteur »
        self._fails = 0                                   # lectures ratées de suite
        self._stop = threading.Event()
        self._thread = None
        if background:
            self._thread = threading.Thread(target=self._loop, name="CEKOverlay-LHMSource", daemon=True)
            self._thread.start()

    def _loop(self):
        while not self._stop.is_set():
            self.poll()
            self._stop.wait(self.RETRY_S if 0 < self._fails < self.FAILS_BEFORE_DOWN else self.INTERVAL_S)

    def _open(self):
        # urllib (et http.client, email…) n'est chargé qu'ici, dans le fil de fond : ≈ 0,1 s de moins au lancement.
        # Sans proxy : le serveur est sur ce PC
        if self._opener is None:
            import urllib.request
            self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return self._opener.open(self.url, timeout=self.TIMEOUT_S)

    def poll(self) -> tuple[bool, dict]:
        # Une lecture du serveur (dans le fil de fond, ou directement dans les tests)
        try:
            with self._open() as resp:
                raw = resp.read()
        except OSError:
            res = (False, {})          # LibreHardwareMonitor fermé ou serveur web arrêté : rien à noter
        except Exception as e:
            # Autre erreur (module absent de l'exe, réponse HTTP invalide) : notée, pour ne pas passer pour LHM fermé
            log_once(f"Source LibreHardwareMonitor : lecture impossible ({type(e).__name__}: {e})")
            res = (False, {})
        else:
            try:
                res = (True, parse_lhm_tree(json.loads(raw.decode("utf-8-sig")), self.source_id))
            except Exception as e:
                log_once(f"Source LibreHardwareMonitor : réponse illisible ({type(e).__name__}: {e})")
                res = (False, {})
        with self._lock:
            if res[0]:
                self._fails = 0
            else:
                self._fails += 1
                if self._fails < self.FAILS_BEFORE_DOWN:
                    res = self._result
            self._result = res
        return res

    def read(self) -> tuple[bool, dict[str, dict]]:
        with self._lock:
            return self._result

    def close(self):
        self._stop.set()
