# Source HWiNFO (mémoire partagée)

import ctypes
import re
import struct
import time

from cekoverlay.paths import log_once
from cekoverlay.sources.base import SensorSource, make_reading, sensor_key
from cekoverlay.winapi import FILE_MAP_READ, MEMORY_BASIC_INFORMATION, kernel32


def _decode_hw_str(raw: bytes) -> str:
    # UTF-8 strict d'abord, puis la page de codes de ce Windows (« mbcs ») ; cp1252 en premier n'échouerait presque
    # jamais, et sur un Windows chinois, japonais, russe… noms et unités sortiraient en caractères faux
    raw = raw.split(b"\x00", 1)[0]
    for enc in ("utf-8", "mbcs", "cp1252", "latin-1"):
        try:
            return raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="ignore").strip()


# ---------------------------------------------------------------------------
# Clés HWiNFO : stables (ID + instance du capteur)
# ---------------------------------------------------------------------------

_PERF_RANK_RE = re.compile(r"\s*\(perf #\d+/\d+\)")

# Types de lecture HWiNFO (SENSOR_READING_TYPE) → types communs
HWINFO_TYPES = {1: "temperature", 2: "voltage", 3: "fan", 4: "current", 5: "power", 6: "clock", 7: "usage", 8: "other"}


def normalize_label(label: str) -> str:
    # Retire le classement dynamique "(perf #5/6)" que HWiNFO ajoute aux horloges de cœurs
    return _PERF_RANK_RE.sub("", label).strip()


def make_hwinfo_key(sensor_id: int, sensor_inst: int, r_type: int, r_id: int, label_orig: str) -> str:
    # Clé propre à HWiNFO : <ID capteur en hexa>.<instance>:<type>:<id lecture>:<label d'origine>
    # (stable d'un lancement à l'autre, contrairement à l'index du capteur), sans le préfixe « hwinfo: »
    return f"{sensor_id:08X}.{sensor_inst}:{r_type}:{r_id}:{normalize_label(label_orig)}"


# ---------------------------------------------------------------------------
# Source HWiNFO : lecture de la mémoire partagée
# ---------------------------------------------------------------------------

class HWiNFOSource(SensorSource):
    source_id = "hwinfo"
    MAP_NAMES = (
        "Global\\HWiNFO_SENS_SM2",
        "HWiNFO_SENS_SM2",
    )
    # Élément capteur : dwSensorID(4) + dwSensorInst(4) + nom d'origine(128) + nom utilisateur(128)
    SENSOR_ELEM_SIZE = 264
    # Élément lecture : type(4) sensorIdx(4) id(4) labelOrig(128) labelUser(128) unit(16) value(8)
    READING_MIN_SIZE = 292
    MAX_BLOCK_BYTES = 32 * 1024 * 1024

    # Relecture complète forcée au moins toutes les FULL_PARSE_S secondes, même si HWiNFO dit n'avoir rien changé
    FULL_PARSE_S = 5.0

    # La mémoire partagée reste ouverte entre deux lectures. Si HWiNFO ne publie plus rien pendant STALE_INTERVALS fois
    # son intervalle de mise à jour (mesuré ; au moins STALE_MIN_S secondes), HWiNFO a été fermé ou a coupé sa mémoire
    # partagée : on la referme et on la rouvre ; si elle n'existe plus, HWiNFO est « non détecté »
    STALE_MIN_S = 6.0
    STALE_INTERVALS = 3
    POLL_INTERVAL_DEFAULT_S = 2.0   # intervalle de HWiNFO par défaut, avant d'avoir pu le mesurer
    POLL_INTERVAL_MAX_S = 60.0

    def __init__(self):
        self._last_poll = None          # horodatage de la dernière mise à jour publiée par HWiNFO
        self._last_result: dict[str, dict] = {}
        self._last_parse_t = 0.0
        self._handle = None             # mémoire partagée ouverte (poignée, adresse, taille lisible)
        self._base = 0
        self._view_size = 0
        self._poll_changed_t = 0.0      # dernier changement de l'horodatage de HWiNFO
        self._poll_interval = self.POLL_INTERVAL_DEFAULT_S   # intervalle mesuré entre deux mises à jour de HWiNFO
        self._interval_measured = False  # au moins un intervalle vu depuis le lancement
        self._frozen_poll = None        # horodatage d'une zone figée (HWiNFO arrêté, zone gardée ouverte ailleurs)

    def stale_after(self) -> float:
        # Délai sans nouvelle mise à jour au bout duquel HWiNFO est considéré comme fermé ; tant qu'aucun intervalle
        # n'a été vu, le plus long admis : un HWiNFO réglé sur 10 ou 20 s n'est pas pris pour figé au lancement
        if not self._interval_measured:
            return self.POLL_INTERVAL_MAX_S
        return max(self.STALE_MIN_S, self.STALE_INTERVALS * self._poll_interval)

    def _open(self) -> bool:
        for name in self.MAP_NAMES:
            h = kernel32.OpenFileMappingW(FILE_MAP_READ, False, name)
            if h:
                break
        else:
            return False
        ptr = kernel32.MapViewOfFile(h, FILE_MAP_READ, 0, 0, 0)
        if not ptr:
            kernel32.CloseHandle(h)
            log_once("HWiNFO : MapViewOfFile a échoué")
            return False
        # Taille réelle de la zone lue : on ne lira jamais au-delà (sinon plantage si HWiNFO publie des
        # positions fausses)
        mbi = MEMORY_BASIC_INFORMATION()
        size = int(mbi.RegionSize) if kernel32.VirtualQuery(ctypes.c_void_p(int(ptr)), ctypes.byref(mbi),
                                                             ctypes.sizeof(mbi)) else 0
        self._handle, self._base, self._view_size = h, int(ptr), size
        self._poll_changed_t = time.monotonic()
        return True

    def _poll_stamp(self) -> int:
        # Heure de la dernière mise à jour publiée par HWiNFO
        return struct.unpack_from("<q", ctypes.string_at(self._base + 12, 8), 0)[0]

    def close(self):
        if self._handle:
            kernel32.UnmapViewOfFile(ctypes.c_void_p(self._base))
            kernel32.CloseHandle(self._handle)
        self._handle, self._base, self._view_size = None, 0, 0
        self._last_poll, self._last_result = None, {}

    def read(self) -> tuple[bool, dict[str, dict]]:
        if not self._handle and not self._open():
            return False, {}
        try:
            if self._view_size < 44:
                return True, {}
            # HWiNFO publie l'heure de sa dernière mise à jour (toutes les 2 s par défaut) : si elle n'a pas
            # changé, les valeurs non plus ; on évite de tout décoder 5 fois par seconde
            poll = self._poll_stamp()
            now = time.monotonic()
            if self._frozen_poll is not None:
                if poll != self._frozen_poll:
                    self._frozen_poll = None            # HWiNFO publie de nouveau
                elif now - self._poll_changed_t <= self.stale_after():
                    return False, {}
            if poll != self._last_poll:
                if self._last_poll is not None:
                    gap = now - self._poll_changed_t
                    if 0.05 < gap <= self.POLL_INTERVAL_MAX_S:
                        self._poll_interval = gap
                        self._interval_measured = True
                self._poll_changed_t = now
            elif now - self._poll_changed_t > self.stale_after():
                # Plus rien de neuf depuis longtemps : on rouvre (HWiNFO fermé ou relancé). Toujours le même
                # horodatage après réouverture : la zone est figée (HWiNFO arrêté, sa zone gardée ouverte par un
                # autre programme, limite de 12 h de la version gratuite) : ses valeurs sont périmées, rien n'est rendu
                self.close()
                if not self._open():
                    return False, {}
                if self._view_size >= 44 and self._poll_stamp() == poll:
                    if self._frozen_poll is None:
                        log_once("HWiNFO : mémoire partagée figée (plus de mise à jour) : valeurs écartées")
                    self._frozen_poll = self._last_poll = poll    # revue (rouverte) au délai suivant
                    return False, {}
                return self.read()
            if (poll and poll == self._last_poll and self._last_result
                    and now - self._last_parse_t < self.FULL_PARSE_S):
                return True, self._last_result
            result = self._parse(self._base, self._view_size)
            self._last_poll, self._last_result, self._last_parse_t = poll, result, now
            return True, result
        except Exception as e:
            log_once(f"Lecture mémoire partagée HWiNFO : {type(e).__name__}: {e}")
            self.close()                # rouverte à la prochaine lecture
            return False, {}            # lecture impossible : le bandeau d'alerte le dit

    def _parse(self, base_addr: int, view_size: int) -> dict[str, dict]:
        hdr_bytes = ctypes.string_at(base_addr, 44)
        (
            sig, _, _, _, _,
            sens_off, sens_sz, sens_cnt,
            read_off, read_sz, read_cnt,
        ) = struct.unpack_from("<IIIIIIIIIII", hdr_bytes, 0)

        if (
            sig not in (0x53695748, 0x48776953)
            or sens_cnt == 0
            or read_cnt == 0
            or sens_cnt > 5000
            or read_cnt > 20000
            or sens_sz < 8
            or sens_sz > 8192
            or read_sz < self.READING_MIN_SIZE
            or read_sz > 8192
            or sens_cnt * sens_sz > self.MAX_BLOCK_BYTES
            or read_cnt * read_sz > self.MAX_BLOCK_BYTES
        ):
            return {}
        # Les deux sections doivent tenir entièrement dans la zone réellement lue
        if (sens_off + sens_cnt * sens_sz > view_size) or (read_off + read_cnt * read_sz > view_size):
            log_once("HWiNFO : positions des capteurs hors de la mémoire partagée (lecture ignorée)")
            return {}

        # Capteurs : une seule lecture mémoire pour toute la section
        sblock = ctypes.string_at(base_addr + sens_off, sens_cnt * sens_sz)
        n_keep = min(sens_sz, self.SENSOR_ELEM_SIZE)
        sensors: dict[int, tuple[int, int, str]] = {}
        for i in range(sens_cnt):
            o = i * sens_sz
            chunk = sblock[o:o + n_keep]
            if len(chunk) < 8:
                break
            sid, sinst = struct.unpack_from("<II", chunk, 0)
            orig_name = _decode_hw_str(chunk[8:136]) if len(chunk) >= 136 else ""
            user_name = _decode_hw_str(chunk[136:264]) if len(chunk) >= 264 else ""
            sensors[i] = (sid, sinst, user_name or orig_name or f"Sensor {i}")

        # Lectures : une seule lecture mémoire pour toute la section
        rblock = ctypes.string_at(base_addr + read_off, read_cnt * read_sz)
        results: dict[str, dict] = {}
        for r_idx in range(read_cnt):
            o = r_idx * read_sz
            if o + self.READING_MIN_SIZE > len(rblock):
                break

            r_type, s_idx, r_id = struct.unpack_from("<III", rblock, o)
            label_orig = _decode_hw_str(rblock[o + 12:o + 140])
            label_user = _decode_hw_str(rblock[o + 140:o + 268])
            unit = _decode_hw_str(rblock[o + 268:o + 284])
            val = struct.unpack_from("<d", rblock, o + 284)[0]

            label = label_user or label_orig or f"Reading {r_idx}"
            sid, sinst, parent = sensors.get(s_idx, (0, s_idx, f"Sensor {s_idx}"))
            base_key = make_hwinfo_key(sid, sinst, r_type, r_id, label_orig)
            local = base_key
            dup = 2
            while sensor_key(self.source_id, local) in results:
                local = f"{base_key}#{dup}"
                dup += 1

            reading = make_reading(self.source_id, local, parent, label, HWINFO_TYPES.get(r_type, "other"), unit, val)
            results[reading["key"]] = reading

        return results
