# Sources de capteurs : format commun, clés « source:clé », répartiteur SensorHub

import math
import re
import time

from cekoverlay.paths import log_once

# ---------------------------------------------------------------------------
# Capteurs : format commun à toutes les sources
#   { "key", "source", "device", "name", "type", "unit", "value" }
#   key    : "<source>:<clé propre à la source>", par exemple "hwinfo:E0002000.0:1:16777216:GPU Temperature"
#   device : appareil (« GPU [#0]: NVIDIA … ») ; name : nom de la lecture ; type : un des SENSOR_TYPES
# ---------------------------------------------------------------------------

SENSOR_SOURCES = ("hwinfo", "win", "lhm")      # sources connues (HWiNFO, Windows, LibreHardwareMonitor)
# Nom court de chaque source (colonne « Source » de l'onglet Capteurs, listes de capteurs)
SOURCE_NAMES = {"hwinfo": "HWiNFO", "win": "Windows", "lhm": "LHM"}
SENSOR_TYPES = ("temperature", "voltage", "fan", "current", "power", "clock", "usage", "other")
SENSOR_KEY_MAX = 300
_SENSOR_KEY_RE = re.compile(r"([a-z]+):(.+)", re.S)


def source_name(source: str) -> str:
    return SOURCE_NAMES.get(source, source)


def sensor_key(source: str, local_key: str) -> str:
    return f"{source}:{local_key}"


def split_sensor_key(key) -> tuple[str, str]:
    # (source, clé propre à la source) ; ("", "") si la clé n'a pas de préfixe de source
    m = _SENSOR_KEY_RE.fullmatch(key) if isinstance(key, str) else None
    return (m[1], m[2]) if m else ("", "")


def is_sensor_key(key) -> bool:
    # Clé valide : texte pas trop long, préfixé par une source connue
    if not isinstance(key, str) or len(key) > SENSOR_KEY_MAX:
        return False
    source, local = split_sensor_key(key)
    return source in SENSOR_SOURCES and bool(local)


def make_reading(source: str, local_key: str, device: str, name: str, stype: str, unit: str, value: float) -> dict:
    # Un capteur au format commun
    return {
        "key": sensor_key(source, local_key),
        "source": source,
        "device": device,
        "name": name,
        "type": stype if stype in SENSOR_TYPES else "other",
        "unit": unit,
        "value": value,
    }


def reading_is_finite(reading) -> bool:
    # Une lecture garde une valeur numérique finie (HWiNFO lit des nombres bruts en mémoire partagée : un infini ou
    # un NaN y est possible, et ferait planter l'échelle automatique d'une jauge)
    try:
        v = reading["value"]
        return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)
    except (KeyError, TypeError):
        return False


# ---------------------------------------------------------------------------
# Sources de capteurs et répartiteur
# ---------------------------------------------------------------------------

class SensorSource:
    # Une source de capteurs. read() renvoie (source disponible ?, {clé: capteur au format commun}) ;
    # toutes les clés commencent par « <source_id>: ».
    source_id = ""

    def read(self) -> tuple[bool, dict[str, dict]]:
        return False, {}

    def close(self):
        pass


class SensorHub:
    # Répartiteur : interroge chaque source, l'une après l'autre, et réunit leurs capteurs.
    # read_sensors() renvoie (au moins une source disponible ?, {clé: capteur}) ; status() dit quelles
    # sources répondent.
    # Témoin de lenteur : une lecture lit la mémoire ou reprend ce qu'un fil a préparé, elle prend
    # moins d'une milliseconde ; au-delà de SLOW_READ_MS, l'overlay saccade : une ligne dans le journal, une seule
    # fois par source (la première lecture, qui ouvre la source, ne compte pas)
    SLOW_READ_MS = 50

    def __init__(self, sources):
        self.sources = list(sources)
        self._status = {s.source_id: False for s in self.sources}
        self._reads = {s.source_id: 0 for s in self.sources}
        self._slow_logged: set[str] = set()

    def read_sensors(self) -> tuple[bool, dict[str, dict]]:
        merged: dict[str, dict] = {}
        any_ok = False
        for src in self.sources:
            t0 = time.perf_counter()
            try:
                ok, data = src.read()
            except Exception as e:
                log_once(f"Source {src.source_id} : {type(e).__name__}: {e}")
                ok, data = False, {}
            self._note_duration(src.source_id, (time.perf_counter() - t0) * 1000.0)
            self._status[src.source_id] = bool(ok)
            any_ok = any_ok or bool(ok)
            for k, v in data.items():
                if not reading_is_finite(v):
                    continue                # infini ou pas un nombre : ni affiché, ni gardé par les jauges
                merged.setdefault(k, v)     # clés préfixées par la source : pas de collision entre sources
        return any_ok, merged

    def _note_duration(self, source_id: str, ms: float):
        n = self._reads.get(source_id, 0) + 1
        self._reads[source_id] = n
        if n > 1 and ms > self.SLOW_READ_MS and source_id not in self._slow_logged:
            self._slow_logged.add(source_id)
            log_once(f"Source {source_id} lente : {ms:.0f} ms pour une lecture (au-delà de {self.SLOW_READ_MS} ms, "
                     f"l'overlay peut saccader ; signalé une seule fois)")

    def status(self) -> dict[str, bool]:
        return dict(self._status)

    def close(self):
        for src in self.sources:
            try:
                src.close()
            except Exception as e:
                log_once(f"Fermeture de la source {src.source_id} : {type(e).__name__}: {e}")
