# Source Windows : compteurs de performance (PDH) et appels système, sans droits administrateur.
# Charges du processeur, mémoire, lecteurs et disques, réseau, GPU. Pas de températures ni de ventilateurs.

import ctypes
import string
import threading
import time
from ctypes import wintypes

from cekoverlay.paths import log_once
from cekoverlay.sources.base import SensorSource, make_reading
from cekoverlay.winapi import DRIVE_FIXED

pdh = ctypes.WinDLL("pdh")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PDH_FMT_DOUBLE = 0x00000200
PDH_MORE_DATA = 0x800007D2
DXGI_ADAPTER_FLAG_SOFTWARE = 2


class _PDH_VALUE(ctypes.Structure):
    _fields_ = [("CStatus", wintypes.DWORD), ("_pad", wintypes.DWORD), ("doubleValue", ctypes.c_double)]


class _PDH_ITEM(ctypes.Structure):
    _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", _PDH_VALUE)]


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


class _DXGI_ADAPTER_DESC1(ctypes.Structure):
    _fields_ = [("Description", ctypes.c_wchar * 128), ("VendorId", ctypes.c_uint), ("DeviceId", ctypes.c_uint),
                ("SubSysId", ctypes.c_uint), ("Revision", ctypes.c_uint),
                ("DedicatedVideoMemory", ctypes.c_size_t), ("DedicatedSystemMemory", ctypes.c_size_t),
                ("SharedSystemMemory", ctypes.c_size_t), ("LuidLow", wintypes.DWORD), ("LuidHigh", wintypes.LONG),
                ("Flags", ctypes.c_uint)]


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


# IDXGIFactory1 = {770aae78-f26f-4dba-a829-253c83d1b387}
_IID_IDXGIFactory1 = _GUID(0x770AAE78, 0xF26F, 0x4DBA,
                           (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))


def _com_call(obj, index, restype, *args, argtypes=()):
    # Appelle la méthode n° index de la table virtuelle d'un objet COM
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[index])
    return fn(obj, *args)


def gpu_adapter_names() -> dict[str, str]:
    # Nom de chaque carte graphique matérielle, par LUID (« 0x00000000_0x0000D1C2 », comme dans les compteurs)
    names = {}
    try:
        dxgi = ctypes.WinDLL("dxgi")
        factory = ctypes.c_void_p()
        if dxgi.CreateDXGIFactory1(ctypes.byref(_IID_IDXGIFactory1), ctypes.byref(factory)) != 0:
            return names
        try:
            i = 0
            while i < 16:
                adapter = ctypes.c_void_p()
                hr = _com_call(factory, 12, ctypes.c_long, i, ctypes.byref(adapter),          # EnumAdapters1
                               argtypes=(ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)))
                if hr != 0:
                    break
                try:
                    desc = _DXGI_ADAPTER_DESC1()
                    if _com_call(adapter, 10, ctypes.c_long, ctypes.byref(desc),               # GetDesc1
                                 argtypes=(ctypes.POINTER(_DXGI_ADAPTER_DESC1),)) == 0 \
                            and not desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE:
                        luid = f"0x{desc.LuidHigh & 0xFFFFFFFF:08X}_0x{desc.LuidLow:08X}"
                        name = desc.Description.strip() or "GPU"
                        n = 2
                        while name in names.values():      # deux cartes identiques : « … #2 »
                            name = f"{desc.Description.strip()} #{n}"
                            n += 1
                        names[luid] = name
                finally:
                    _com_call(adapter, 2, ctypes.c_ulong)                                        # Release
                i += 1
        finally:
            _com_call(factory, 2, ctypes.c_ulong)
    except Exception as e:
        log_once(f"Source Windows, noms des GPU : {type(e).__name__}: {e}")
    return names


def _luid_of(instance: str) -> str:
    # « pid_12_luid_0x00000000_0x0000D1C2_phys_0_eng_3_engtype_3D » -> « 0x00000000_0x0000D1C2 »
    low = instance.lower()
    i = low.find("luid_")
    if i < 0:
        return ""
    parts = instance[i + 5:].split("_")
    return f"{parts[0]}_{parts[1]}".upper().replace("0X", "0x") if len(parts) >= 2 else ""


class WindowsSource(SensorSource):
    source_id = "win"
    # Les compteurs ne sont relus qu'une fois par seconde (débits mesurés sur l'intervalle) ;
    # entre deux lectures, read() renvoie la dernière
    MIN_INTERVAL_S = 1.0
    # Compteurs (noms anglais : valables quelle que soit la langue de Windows)
    COUNTERS = {
        "cpu": r"\Processor Information(*)\% Processor Utility",
        "cpu_old": r"\Processor Information(*)\% Processor Time",
        "disk_read": r"\PhysicalDisk(*)\Disk Read Bytes/sec",
        "disk_write": r"\PhysicalDisk(*)\Disk Write Bytes/sec",
        "disk_idle": r"\PhysicalDisk(*)\% Idle Time",
        "net_rx": r"\Network Interface(*)\Bytes Received/sec",
        "net_tx": r"\Network Interface(*)\Bytes Sent/sec",
        "gpu_3d": r"\GPU Engine(*engtype_3D)\Utilization Percentage",
        "gpu_mem": r"\GPU Adapter Memory(*)\Dedicated Usage",
    }

    def __init__(self, background: bool = True):
        self._closing = False
        self._query = None
        self._counters: dict[str, wintypes.HANDLE] = {}
        self._last_t = 0.0
        self._last: dict[str, dict] = {}
        self._gpu_names: dict[str, str] | None = None
        self._gpu_unknown: frozenset = frozenset()     # LUID vus dans les compteurs, sans nom connu
        self._lock = threading.Lock()
        self._ready = threading.Event()
        # Ouvrir les compteurs prend près d'une seconde (surtout ceux du GPU) : en arrière-plan, pour ne pas
        # retarder l'affichage ; d'ici là, read() répond « disponible, sans capteur »
        if background:
            threading.Thread(target=self._prepare, name="CEKOverlay-WindowsSource", daemon=True).start()
        else:
            self._prepare()

    def _prepare(self):
        try:
            with self._lock:
                self._gpu_names = gpu_adapter_names()
                self._open()
        except Exception as e:
            log_once(f"Source Windows : {type(e).__name__}: {e}")
        finally:
            self._ready.set()
            if self._closing:
                self._close_now()       # fermée pendant l'ouverture : c'est ce fil qui ferme

    # ---- compteurs PDH
    def _open(self) -> bool:
        if self._query is not None:
            return True
        q = wintypes.HANDLE()
        if pdh.PdhOpenQueryW(None, None, ctypes.byref(q)) != 0:
            return False
        self._query = q
        for name, path in self.COUNTERS.items():
            if name == "cpu_old" and "cpu" in self._counters:
                continue            # « % Processor Utility » existe (Windows 8 et suivants)
            h = wintypes.HANDLE()
            if pdh.PdhAddEnglishCounterW(q, path, None, ctypes.byref(h)) == 0:
                self._counters["cpu" if name == "cpu_old" else name] = h
        pdh.PdhCollectQueryData(q)      # 1re mesure : les débits seront calculés à la suivante
        return True

    def close(self):
        # Attente courte : sinon décocher la source pendant son ouverture gèle les réglages jusqu'à 5 s ;
        # si l'ouverture n'est pas finie, le fil d'ouverture fermera lui-même les compteurs (_prepare)
        self._closing = True
        if self._ready.wait(0.2):
            self._close_now()

    def _close_now(self):
        with self._lock:
            if self._query is not None:
                pdh.PdhCloseQuery(self._query)
            self._query = None
            self._counters = {}

    def _values(self, name: str) -> dict[str, float]:
        # {instance: valeur} d'un compteur à plusieurs instances (instances sans valeur valide écartées)
        h = self._counters.get(name)
        if h is None:
            return {}
        size, count = wintypes.DWORD(0), wintypes.DWORD(0)
        st = pdh.PdhGetFormattedCounterArrayW(h, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), None)
        if st & 0xFFFFFFFF != PDH_MORE_DATA or not size.value:
            return {}
        buf = (ctypes.c_byte * size.value)()
        if pdh.PdhGetFormattedCounterArrayW(h, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), buf) != 0:
            return {}
        items = ctypes.cast(buf, ctypes.POINTER(_PDH_ITEM))
        out: dict[str, float] = {}
        for i in range(count.value):
            it = items[i]
            if it.FmtValue.CStatus in (0, 1) and it.szName is not None:    # PDH_CSTATUS_VALID_DATA / NEW_DATA
                out[it.szName] = out.get(it.szName, 0.0) + it.FmtValue.doubleValue
        return out

    # ---- lecture
    def read(self) -> tuple[bool, dict[str, dict]]:
        if not self._ready.is_set():
            return True, {}
        now = time.monotonic()
        if self._query is not None and now - self._last_t < self.MIN_INTERVAL_S:
            return True, self._last
        with self._lock:
            return self._read_now(now)

    def _read_now(self, now: float) -> tuple[bool, dict[str, dict]]:
        if self._closing or not self._open():       # source fermée : jamais rouverte (requête jamais refermée)
            return False, {}
        pdh.PdhCollectQueryData(self._query)
        self._last_t = now
        out: dict[str, dict] = {}

        def add(local, device, name, stype, unit, value):
            r = make_reading(self.source_id, local, device, name, stype, unit, float(value))
            out[r["key"]] = r

        # Processeur : charge totale, puis chaque processeur logique (instances « groupe,n »)
        cpu = self._values("cpu")
        if "_Total" in cpu:
            add("cpu:total", "CPU", "Total CPU Usage", "usage", "%", min(100.0, cpu["_Total"]))
        logical = sorted((tuple(int(x) for x in k.split(",")), v) for k, v in cpu.items()
                         if "," in k and "_Total" not in k and all(x.isdigit() for x in k.split(",")))
        for n, (_, v) in enumerate(logical):
            add(f"cpu:{n}", "CPU", f"CPU {n} Usage", "usage", "%", min(100.0, v))

        # Mémoire vive
        ms = _MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(ms)
        if kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            gb = 1024 ** 3
            add("mem:used", "Memory", "Physical Memory Used", "other", "GB", (ms.ullTotalPhys - ms.ullAvailPhys) / gb)
            add("mem:free", "Memory", "Physical Memory Available", "other", "GB", ms.ullAvailPhys / gb)
            add("mem:load", "Memory", "Physical Memory Load", "usage", "%", ms.dwMemoryLoad)

        # Lecteurs fixes : espace libre et utilisé
        mask = kernel32.GetLogicalDrives()
        for i, letter in enumerate(string.ascii_uppercase):
            if not mask >> i & 1:
                continue
            root = f"{letter}:\\"
            if kernel32.GetDriveTypeW(root) != DRIVE_FIXED:
                continue
            free, total = ctypes.c_ulonglong(), ctypes.c_ulonglong()
            if kernel32.GetDiskFreeSpaceExW(root, ctypes.byref(free), ctypes.byref(total), None) and total.value:
                add(f"vol:{letter}:free", f"Drive {letter}:", f"{letter}: Free Space", "other", "GB",
                    free.value / 1024 ** 3)
                add(f"vol:{letter}:used", f"Drive {letter}:", f"{letter}: Used Space", "usage", "%",
                    100.0 * (total.value - free.value) / total.value)

        # Disques physiques : débits et activité (instance « 0 C: »)
        rd, wr, idle = self._values("disk_read"), self._values("disk_write"), self._values("disk_idle")
        for inst in sorted(set(rd) | set(wr) | set(idle)):
            if inst == "_Total":
                continue
            num, _, letters = inst.partition(" ")
            dev = f"Disk {num}" + (f" ({letters})" if letters else "")
            if inst in rd:
                add(f"disk:{inst}:read", dev, "Read Rate", "other", "MB/s", rd[inst] / 1024 ** 2)
            if inst in wr:
                add(f"disk:{inst}:write", dev, "Write Rate", "other", "MB/s", wr[inst] / 1024 ** 2)
            if inst in idle:
                add(f"disk:{inst}:activity", dev, "Total Activity", "usage", "%",
                    max(0.0, min(100.0, 100.0 - idle[inst])))

        # Réseau : débits de chaque carte
        rx, tx = self._values("net_rx"), self._values("net_tx")
        for inst in sorted(set(rx) | set(tx)):
            if inst in rx:
                add(f"net:{inst}:rx", inst, "Download Rate", "other", "KB/s", rx[inst] / 1024)
            if inst in tx:
                add(f"net:{inst}:tx", inst, "Upload Rate", "other", "KB/s", tx[inst] / 1024)

        # GPU : charge 3D (somme des moteurs 3D de tous les programmes) et mémoire vidéo dédiée, par carte
        load: dict[str, float] = {}
        for inst, v in self._values("gpu_3d").items():
            luid = _luid_of(inst)
            load[luid] = load.get(luid, 0.0) + v
        mem: dict[str, float] = {}
        for inst, v in self._values("gpu_mem").items():
            luid = _luid_of(inst)
            mem[luid] = mem.get(luid, 0.0) + v
        unknown = frozenset(set(load) | set(mem)) - set(self._gpu_names or {})
        if unknown and unknown != self._gpu_unknown:
            # Nouveau LUID (pilote mis à jour ou relancé, carte ajoutée) : les noms des cartes sont relus, une fois
            # par changement (une carte logicielle, sans nom, ne les fait pas relire à chaque seconde)
            self._gpu_unknown = unknown
            try:
                self._gpu_names = gpu_adapter_names()
            except Exception as e:
                log_once(f"Source Windows (noms des cartes) : {type(e).__name__}: {e}")
        for luid, gname in (self._gpu_names or {}).items():
            # Clé par nom de carte (le LUID change à chaque démarrage de Windows)
            if luid in load:
                add(f"gpu:{gname}:3d", gname, "GPU 3D Usage", "usage", "%", min(100.0, load[luid]))
            if luid in mem:
                add(f"gpu:{gname}:mem", gname, "GPU Dedicated Memory Used", "other", "MB", mem[luid] / 1024 ** 2)

        self._last = out
        return True, out
