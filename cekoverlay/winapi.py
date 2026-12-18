# Appels Windows : mémoire partagée, raccourci global, fenêtres

import ctypes
import traceback
import winreg
from ctypes import wintypes

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QWidget

from cekoverlay.paths import log_once

APP_USER_MODEL_ID = "Cestcomi.CEKOverlay"


def set_app_user_model_id():
    # Identité propre de l'appli pour Windows : la barre des tâches montre le logo de CEKOverlay
    # au lieu de la ranger avec Python
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(APP_USER_MODEL_ID))
    except Exception:
        log_once("Identité de l'appli pour la barre des tâches :\n" + traceback.format_exc())


# ---------------------------------------------------------------------------
# Corbeille : un fichier retiré par l'appli reste récupérable
# ---------------------------------------------------------------------------

class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040                  # vers la Corbeille (pas de suppression définitive, sauf choix de Windows)
FOF_NOERRORUI = 0x0400


# Verrou du lancement : un mutex nommé de Windows, gardé tant que l'appli tourne. Deux exe lancés au même instant
# ne construisent pas chacun leur overlay : le second voit le verrou pris et passe la main au premier
ERROR_ALREADY_EXISTS = 183
_START_LOCK = []
# kernel32 qui garde la dernière erreur de Windows (« déjà pris ») : réglé une fois, le verrou peut être redemandé en
# boucle au lancement
_k32_lock = ctypes.WinDLL("kernel32", use_last_error=True)
_k32_lock.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_k32_lock.CreateMutexW.restype = wintypes.HANDLE
_k32_lock.CloseHandle.argtypes = [wintypes.HANDLE]


def claim_start_lock(name: str) -> bool:
    # Vrai si ce lancement est le premier (verrou pris) ; le verrou part avec le processus
    handle = _k32_lock.CreateMutexW(None, False, f"Local\\{name}")
    err = ctypes.get_last_error()
    if not handle:
        return True                     # verrou impossible : l'instance unique suffit
    if err == ERROR_ALREADY_EXISTS:
        # Pris par un autre : le rendre tout de suite, pour qu'il disparaisse avec ce processus-là (on peut retenter)
        _k32_lock.CloseHandle(handle)
        return False
    _START_LOCK.append(handle)
    return True


def send_to_recycle_bin(path) -> bool:
    # Met un fichier à la Corbeille, sans fenêtre ni question ; faux si Windows a refusé (fichier gardé).
    # Seule exception, décidée par Windows : sur un disque sans Corbeille, ou si l'utilisateur l'a
    # désactivée dans ses propriétés, Windows supprime le fichier pour de bon, sans question (FOF_NOCONFIRMATION)
    try:
        op = _SHFILEOPSTRUCTW()
        op.wFunc = FO_DELETE
        op.pFrom = str(path) + "\0"     # liste terminée par deux caractères nuls (le second est ajouté par ctypes)
        op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
        rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        return rc == 0 and not op.fAnyOperationsAborted
    except Exception:
        log_once("Corbeille :\n" + traceback.format_exc())
        return False


DRIVE_FIXED = 3
BITBUCKET_VOLUMES = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume"


def recycle_bin_keeps(path) -> bool:
    # Vrai si Windows garderait ce fichier dans la Corbeille : disque fixe (une clé USB ou un disque réseau n'en
    # ont pas) et Corbeille de ce disque non désactivée (« Ne pas déplacer les fichiers vers la Corbeille »)
    try:
        root = ctypes.create_unicode_buffer(260)
        if not ctypes.windll.kernel32.GetVolumePathNameW(str(path), root, 260):
            return False
        if ctypes.windll.kernel32.GetDriveTypeW(root.value) != DRIVE_FIXED:
            return False
        vol = ctypes.create_unicode_buffer(260)
        if not ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(root.value, vol, 260):
            return True
        guid = vol.value[vol.value.find("{"):vol.value.find("}") + 1]
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{BITBUCKET_VOLUMES}\{guid}") as key:
                nuke, _t = winreg.QueryValueEx(key, "NukeOnDelete")
        except OSError:
            return True                 # réglage jamais changé : la Corbeille est active
        return not nuke
    except Exception:
        log_once("Corbeille du disque :\n" + traceback.format_exc())
        return False


# ---------------------------------------------------------------------------
# Fonctions de Windows pour lire une mémoire partagée (lecteur HWiNFO : sources\hwinfo.py)
# ---------------------------------------------------------------------------

FILE_MAP_READ = 0x0004

kernel32 = ctypes.windll.kernel32
kernel32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenFileMappingW.restype = wintypes.HANDLE

kernel32.MapViewOfFile.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_size_t,
]
kernel32.MapViewOfFile.restype = ctypes.c_void_p

kernel32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
kernel32.UnmapViewOfFile.restype = wintypes.BOOL

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    # Décrit une zone de mémoire (sert à connaître la taille réelle de la mémoire partagée lue)
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wintypes.DWORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wintypes.DWORD),
        ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD),
    ]


kernel32.VirtualQuery.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
kernel32.VirtualQuery.restype = ctypes.c_size_t


user32 = ctypes.windll.user32
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL

SW_SHOW = 5
SW_RESTORE = 9

# ---------------------------------------------------------------------------
# Raccourci clavier global : masque / affiche l'overlay depuis n'importe quelle application
# ---------------------------------------------------------------------------

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
HOTKEY_MAX_LEN = 40
# Touches Qt sans équivalent direct par leur code : leur code de touche virtuelle Windows
_HOTKEY_VK = {
    Qt.Key_Space: 0x20, Qt.Key_PageUp: 0x21, Qt.Key_PageDown: 0x22, Qt.Key_End: 0x23, Qt.Key_Home: 0x24,
    Qt.Key_Left: 0x25, Qt.Key_Up: 0x26, Qt.Key_Right: 0x27, Qt.Key_Down: 0x28, Qt.Key_Insert: 0x2D,
    Qt.Key_Delete: 0x2E, Qt.Key_Pause: 0x13, Qt.Key_Print: 0x2C, Qt.Key_ScrollLock: 0x91,
}


def hotkey_to_win(text: str):
    # « Ctrl+Alt+H » -> (modificateurs Windows, touche virtuelle), ou None si ce n'est pas un raccourci
    # utilisable : une seule combinaison, une touche ordinaire, et au moins Ctrl, Alt ou Win (sauf F1 à F24)
    if not isinstance(text, str) or not text or len(text) > HOTKEY_MAX_LEN:
        return None
    seq = QKeySequence.fromString(text, QKeySequence.PortableText)
    if seq.count() != 1:
        return None
    combo = seq[0]
    key, mods = combo.key(), combo.keyboardModifiers()
    if Qt.Key_0 <= key <= Qt.Key_9 and mods & Qt.KeypadModifier:
        vk = 0x60 + int(key) - int(Qt.Key_0)            # chiffre du pavé numérique : une autre touche pour Windows
    elif Qt.Key_A <= key <= Qt.Key_Z or Qt.Key_0 <= key <= Qt.Key_9:
        vk = int(key)                                   # mêmes codes que Windows (lettres, chiffres)
    elif Qt.Key_F1 <= key <= Qt.Key_F24:
        vk = 0x70 + int(key) - int(Qt.Key_F1)
    else:
        vk = _HOTKEY_VK.get(key)
    if vk is None:
        return None
    win = 0
    if mods & Qt.ControlModifier:
        win |= MOD_CONTROL
    if mods & Qt.AltModifier:
        win |= MOD_ALT
    if mods & Qt.ShiftModifier:
        win |= MOD_SHIFT
    if mods & Qt.MetaModifier:
        win |= MOD_WIN
    if not win & (MOD_CONTROL | MOD_ALT | MOD_WIN) and not Qt.Key_F1 <= key <= Qt.Key_F24:
        return None                     # une lettre seule (ou Maj + lettre) gênerait la frappe partout
    return win, vk


def clean_hotkey(value) -> str:
    # Raccourci enregistré (texte « portable » de Qt), ou "" (aucun) s'il n'est pas utilisable
    if not isinstance(value, str) or hotkey_to_win(value) is None:
        return ""
    return QKeySequence.fromString(value, QKeySequence.PortableText).toString(QKeySequence.PortableText)


class GlobalHotkey(QWidget):
    # Petite fenêtre invisible (jamais affichée) qui reçoit le raccourci de Windows. Une fenêtre à part,
    # car celle de l'overlay est recréée par Qt quand on change « Overlay au-dessus des autres fenêtres ».
    triggered = Signal()
    HOTKEY_ID = 0x4345          # « CE » : masquer / afficher
    NEXT_OVERLAY_ID = 0x4346    # « Overlay suivant »

    def __init__(self, hotkey_id: int = HOTKEY_ID):
        super().__init__(None)
        self.HOTKEY_ID = hotkey_id
        self.setAttribute(Qt.WA_DontShowOnScreen, True)
        self._hwnd = int(self.winId())      # crée la fenêtre Windows sans l'afficher
        self.text = ""
        self.state = "none"                 # none / ok / taken / invalid

    def register(self, text: str) -> str:
        self.unregister()
        self.text = text or ""
        if not self.text:
            self.state = "none"
            return self.state
        win = hotkey_to_win(self.text)
        if win is None:
            self.state = "invalid"
        elif user32.RegisterHotKey(self._hwnd, self.HOTKEY_ID, win[0] | MOD_NOREPEAT, win[1]):
            self.state = "ok"
        else:
            self.state = "taken"            # déjà pris par Windows ou une autre application
        return self.state

    def unregister(self):
        if self.state == "ok":
            user32.UnregisterHotKey(self._hwnd, self.HOTKEY_ID)
        self.state = "none"

    def nativeEvent(self, event_type, message):
        try:
            if event_type == b"windows_generic_MSG":
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
                    QTimer.singleShot(0, self.triggered.emit)
                    return True, 0
        except Exception:
            # Appelé pour chaque message de Windows : une erreur ici ne doit jamais remonter dans Qt, et le message est
            # simplement laissé à Qt (False)
            pass
        return False, 0


def force_window_visible(widget) -> str:
    # Qt peut croire qu'une fenêtre est visible alors que Windows l'a gardée cachée
    # (cas d'une appli lancée "cachée" au démarrage : le 1er affichage est ignoré).
    # On interroge Windows directement et on force l'affichage si besoin.
    try:
        hwnd = int(widget.winId())
        was_visible = bool(user32.IsWindowVisible(hwnd))
        was_iconic = bool(user32.IsIconic(hwnd))
        if was_iconic:
            user32.ShowWindow(hwnd, SW_RESTORE)
        if not was_visible:
            user32.ShowWindow(hwnd, SW_SHOW)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        now_visible = bool(user32.IsWindowVisible(hwnd))
        return f"Windows : visible avant={was_visible}, après={now_visible}, réduite={was_iconic}"
    except Exception as e:
        return f"diagnostic Windows impossible ({e})"
