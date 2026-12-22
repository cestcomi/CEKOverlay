# Réglages généraux et profils (lecture, écriture, export, import), démarrage Windows

import base64
import json
import os
import re
import shutil
import sys
import time
import uuid
import winreg
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QLocale
from PySide6.QtGui import QImage

from cekoverlay.backgrounds import (
    BG_IMAGE_NAME_RE,
    _image_dirs,
    bg_framing,
    bg_image_path,
    is_animated_name,
    note_images_in_use,
    other_installations_used,
    retire_vanished_records,
    save_animated_bytes,
    save_background_qimage,
    update_image_record,
)
from cekoverlay.blocks import (
    CUSTOM_NAME_MAX,
    DEFAULT_SENSOR_STYLE,
    HW_NAME_MAX,
    SINGLE_BLOCK_TYPES,
    block_image_names,
    clean_blocks,
    clean_sensor_style,
    default_blocks,
    ensure_panel_favorites,
    item_keys,
    new_block,
    slot_from_placement,
    slot_key_for,
    slot_kind_for_unit,
)
from cekoverlay.paths import (
    APP_NAME,
    CONFIG_PATH,
    _deep_copy,
    get_app_dir,
    log_once,
    settings_read_only,
)
from cekoverlay.plan import DEFAULT_PLAN, PLAN_GRID_RANGE, PLAN_TARGET_MIN, USB_SCREEN_SIZES, clean_plan
from cekoverlay.schedule import clean_schedule, drop_overlay_alarms
from cekoverlay.sources.base import SENSOR_SOURCES, is_sensor_key, split_sensor_key
from cekoverlay.sources.lhm import LHM_DEFAULT_PORT
from cekoverlay.texts import (
    DATE_FORMAT_DEFAULT,
    DATE_FORMATS,
    HOUR_FORMAT_DEFAULT,
    HOUR_FORMATS,
    NUMBER_FORMAT_DEFAULT,
    SUPPORTED_LANGS,
    clean_number_format,
    get_language,
    tr,
)
from cekoverlay.version import APP_VERSION
from cekoverlay.winapi import clean_hotkey, recycle_bin_keeps, send_to_recycle_bin

SETTINGS_SMALL_SCREEN = (1000, 700)   # en dessous : les réglages s'ouvrent sur le plus grand écran
SETTINGS_MIN_SIZE = (500, 400)
SETTINGS_DEFAULT_SIZE = (1080, 700)    # le plan et l'inspecteur côte à côte


DEFAULT_CONFIG = {
    "window": {
        "x": 100,
        "y": 100,
        "width": 340,
        "height": 260,
        "topmost": True,
        "bg_alpha": 195,
        "bg_color": "#12151C",
        "border_color": "#2A3142",
        "autostart_delay": 5,
        "animations": True,         # modèles animés en mouvement (sinon image fixe)
        "locked": False,
        "hotkey": "",               # raccourci global masquer / afficher ("" = aucun)
        "next_hotkey": "",          # raccourci global « Overlay suivant »
        "sources": None,            # sources de capteurs activées (clean_sources_config)
        "usb_screen": None,         # écran USB, EXPÉRIMENTAL (clean_usb_screen)
        "bg_image": "",
        "bg_image_label": "",
        "bg_image_opacity": 100,
        "bg_image_dim": 0,
        "bg_image_zoom": 100,       # image posée en couche : son zoom (%) et sa place depuis le coin de l'overlay (px)
        "bg_image_x": 0,
        "bg_image_y": 0,
    },
    "sensors_style": {
        "font_family": "Segoe UI",
        "font_size": 12,
        "name_color": "#B8C2D6",
        "value_color": "#4EA8DE",
        "unit_color": "#8D99AE",
        "bold_values": True,
        "letter_spacing": 0,
    },
    "selected_sensors": [],
    "blocks": [],
    "plan": dict(DEFAULT_PLAN),
    "language": "en",
    "number_format": dict(NUMBER_FORMAT_DEFAULT),
    # Formats de la date et de l'heure : réglages généraux, les mêmes pour tous les profils
    "date_format": DATE_FORMAT_DEFAULT,
    "hour_format": HOUR_FORMAT_DEFAULT,
}


def _clean_sensor_list(raw: list) -> list[dict]:
    # Ne garde que les capteurs valides (dict avec une clé préfixée par une source connue, « hwinfo:… ») ;
    # les lignes vides et la place des capteurs sont réglées dans les blocs
    # Un favori = clé, nom lu à la source (copie, pour un capteur disparu), nom personnalisé, coché.
    # Son affichage (décimales, unité, style) se règle dans chaque bloc où il est placé
    out, seen = [], set()
    for it in raw:
        if not isinstance(it, dict) or not is_sensor_key(it.get("key")) or it["key"] in seen:
            continue                    # un capteur n'est qu'une fois favori : la première entrée compte
        seen.add(it["key"])
        hw = it.get("hw_name") if isinstance(it.get("hw_name"), str) else ""
        e = {"key": it["key"], "hw_name": hw[:HW_NAME_MAX], "enabled": bool(it.get("enabled", True))}
        # Nom personnalisé : absent = le nom de la source (il la suit) ; jamais vide ni identique au nom de la source
        name = it.get("custom_name").strip() if isinstance(it.get("custom_name"), str) else ""
        if name and name != hw:
            e["custom_name"] = name[:CUSTOM_NAME_MAX]
        out.append(e)
    return out


# ---------------------------------------------------------------------------
# Profils : réglages généraux (cekoverlay_config.json) + un fichier cekoverlay_profil_<nom>.json par profil
# ---------------------------------------------------------------------------

PROFILE_PREFIX = "cekoverlay_profil_"
PROFILE_SUFFIX = ".json"
# Numéro du format des profils. Un profil d'un autre numéro n'est ni lu ni modifié (aucune conversion dans
# l'appli) : il est traité comme un profil tenu au lancement, avec son propre message
PROFILE_FORMAT = 5
PROFILE_NAME_MAX = CUSTOM_NAME_MAX
PROFILE_NOTE_MAX = 1000
DEFAULT_PROFILE_NAMES = {"en": "Default", "fr": "Défaut"}
# Favoris du tout premier profil : des capteurs de la source Windows (cochée d'office) qui existent sur tous les PC,
# sans nom de disque, de carte réseau ou de carte graphique ; cochés, placés dans le bloc « Exemple » (first_block)
FIRST_FAVORITES = (
    ("win:cpu:total", "Total CPU Usage"),
    ("win:mem:load", "Physical Memory Load"),
    ("win:mem:used", "Physical Memory Used"),
    ("win:vol:C:used", "C: Used Space"),
)
# Bloc « Exemple » du tout premier profil : titre, puis nom court de chaque favori (dans l'ordre de FIRST_FAVORITES)
# dans la langue du premier lancement, et couleur de sa valeur
FIRST_BLOCK_TITLES = {"en": "Example", "fr": "Exemple"}
FIRST_BLOCK_NAMES = {"en": ("CPU", "Memory", "Memory used", "Drive C: used"),
                     "fr": ("Processeur", "Mémoire", "Mémoire utilisée", "Disque C: utilisé")}
FIRST_BLOCK_COLORS = ("#4EA8DE", "#B388FF", "#5DD39E", "#F4A259")
FIRST_BLOCK_BORDER = "#6B7FA8"
# Dans le profil : tout ce qui touche à l'apparence, au contenu, à la taille et à la position
PROFILE_WINDOW_KEYS = (
    "x", "y", "width", "height", "bg_alpha", "bg_color", "border_color",
    "bg_image", "bg_image_label", "bg_image_opacity", "bg_image_dim",
    "bg_image_zoom", "bg_image_x", "bg_image_y",
)
# Délai du démarrage avec Windows, en secondes
AUTOSTART_DELAY_RANGE = (5, 60)
# Plages des entiers de la fenêtre : un profil abîmé ou importé ne doit pas empêcher le lancement
WINDOW_INT_RANGES = {
    "x": (-32000, 32000), "y": (-32000, 32000),             # écrans à gauche ou au-dessus : négatif permis
    "width": (PLAN_TARGET_MIN, 16000), "height": (PLAN_TARGET_MIN, 16000),   # taille minimale de l'overlay
    "bg_alpha": (0, 255),
    "autostart_delay": AUTOSTART_DELAY_RANGE,
}
# Un profil = ses favoris (selected_sensors) + ses overlays (24 au plus), un seul affiché ; un overlay =
# sa fenêtre (PROFILE_WINDOW_KEYS) et ces sections
OVERLAY_SECTIONS = ("sensors_style", "blocks", "plan")
MAX_OVERLAYS = 24
OVERLAY_NAME_MAX = CUSTOM_NAME_MAX
DEFAULT_OVERLAY_NAMES = {"en": "Main", "fr": "Principal"}
OVERLAY_ID_RE = re.compile(r"[a-z0-9]{1,16}")
# Général (commun à tous les profils) : langue, profil actif, verrouillage, premier plan, démarrage
GLOBAL_WINDOW_KEYS = ("topmost", "autostart_delay", "animations", "locked", "hotkey", "next_hotkey", "sources",
                      "usb_screen")


def _backup_file(path: Path, label: str) -> None:
    if settings_read_only():
        return                      # auto-vérification : rien n'est écrit à côté des vrais réglages
    try:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        # Suffixe après « .json » : la copie d'un profil n'est pas prise pour un profil (glob « *.json »)
        dst = path.with_name(f"{path.name}.{label}-{stamp}")
        shutil.copy2(path, dst)
        log_once(f"Copie de sauvegarde créée -> {dst}")
    except Exception as e:
        log_once(f"Copie de sauvegarde impossible ({path.name}) : {e}")


# Remplacement d'un fichier : Windows le refuse parfois un court instant (« Accès refusé » : antivirus ou indexation
# qui lit le fichier) ; on réessaie quelques fois avant d'abandonner
REPLACE_TRIES = 5
REPLACE_WAIT_S = 0.05


def _retry_access(action, target: Path) -> None:
    # Réessaie une action refusée un court instant ; un fichier en lecture seule est un refus définitif :
    # attendre gèlerait l'appli 0,5 s à chaque enregistrement pour rien
    for i in range(REPLACE_TRIES):
        try:
            action()
            return
        except PermissionError:
            read_only = target.exists() and not os.access(target, os.W_OK)
            if read_only or i == REPLACE_TRIES - 1:
                raise
            time.sleep(REPLACE_WAIT_S * (i + 1))


def _replace_retry(src: Path, dst: Path) -> None:
    _retry_access(lambda: os.replace(src, dst), dst)


# Dernier contenu écrit par chaque fichier, et sa date et sa taille sur le disque juste après : un geste enregistre
# souvent 2 ou 3 fois la même chose (overlay, réglages, Défaire), chaque écriture coûte ≈ 5 à 10 ms (et bien plus
# quand le disque traîne)
_LAST_WRITTEN: dict[str, tuple] = {}


def _file_stamp(path: Path):
    try:
        st = path.stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


# Réglages en lecture seule (auto-vérification de l'exe) : rien n'est écrit dans le dossier des réglages, quel
# qu'il soit (« --selftest » lancé à côté des vrais réglages ne les change pas)
def _atomic_write_json(path: Path, data, ignore: tuple = (), remember: bool = True) -> None:
    # Écriture atomique : fichier temporaire puis remplacement, jamais de JSON à moitié écrit. Rien n'est écrit quand
    # le contenu (hors des clés ignore) est celui de la dernière écriture et que le fichier n'a pas changé depuis
    if settings_read_only() and path.parent == CONFIG_PATH.parent:
        return
    core = {k: v for k, v in data.items() if k not in ignore} if ignore and isinstance(data, dict) else data
    key = str(path).casefold()
    last = _LAST_WRITTEN.get(key)
    if last is not None and last[0] == core and last[1] == _file_stamp(path):
        return
    if last is None and remember and path.exists():
        # Premier enregistrement depuis le lancement : un fichier qui dit déjà la même chose n'est pas réécrit
        try:
            on_disk = json.loads(path.read_text(encoding="utf-8"))
            if ignore and isinstance(on_disk, dict):
                on_disk = {k: v for k, v in on_disk.items() if k not in ignore}
            # Comparé en JSON : 1 et true, 1 et 1.0 ne sont pas le même réglage (un fichier édité à la main)
            if json.dumps(on_disk, sort_keys=True) == json.dumps(core, sort_keys=True):
                _LAST_WRITTEN[key] = (_deep_copy(core), _file_stamp(path))
                return
        except (OSError, ValueError):
            pass
    _LAST_WRITTEN.pop(key, None)
    tmp_path = path.with_name(path.name + ".tmp")
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        _replace_retry(tmp_path, path)
        if remember:
            # Pas un export : un export (images comprises) resterait en mémoire jusqu'à la fermeture
            _LAST_WRITTEN[key] = (_deep_copy(core), _file_stamp(path))
    except Exception:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise


def _clean_settings_size(value):
    # [largeur, hauteur] de la fenêtre des réglages, ou None si absent / invalide
    try:
        w, h = int(value[0]), int(value[1])
    except (TypeError, ValueError, IndexError, KeyError, OverflowError):
        return None
    if not (SETTINGS_MIN_SIZE[0] <= w <= 10000 and SETTINGS_MIN_SIZE[1] <= h <= 10000):
        return None
    return [w, h]


# Onglets de l'inspecteur dont le choix est retenu (ui_state) : clé -> onglets possibles
INSPECTOR_TAB_KEYS = {"block_tab": ("content", "style")}


def _clean_ui_state(value) -> dict:
    # Ce que la fenêtre des réglages retient d'une fois sur l'autre : dernier onglet, dernier bloc choisi,
    # place du séparateur du plan, largeur de la liste des blocs, bulles d'aide, grille et son pas, image de fond
    # verrouillée sur le plan
    out = {}
    if not isinstance(value, dict):
        return out
    tab = value.get("tab")
    if type(tab) is int and 0 <= tab < 20:
        out["tab"] = tab
    blk = value.get("block")
    if isinstance(blk, str) and len(blk) <= 64:
        out["block"] = blk
    for k, v in value.items():
        if isinstance(k, str) and k.startswith("split_") and len(k) <= 24 and isinstance(v, list) and len(v) == 2 \
                and all(type(n) is int and 0 <= n <= 20000 for n in v):
            out[k] = list(v)
    lw = value.get("ws_list_w")
    if type(lw) is int and 50 <= lw <= 4000:
        out["ws_list_w"] = lw
    for k in ("tips_off", "grid_off", "bg_locked", "plan_seen"):
        if isinstance(value.get(k), bool):
            out[k] = value[k]
    gp = value.get("grid_px")
    if type(gp) is int and PLAN_GRID_RANGE[0] <= gp <= PLAN_GRID_RANGE[1]:
        out["grid_px"] = gp
    # Largeur ajoutée au tableau des capteurs par sa poignée
    ew = value.get("sensors_extra_w")
    if type(ew) is int and 0 < ew <= 4000:
        out["sensors_extra_w"] = ew
    # Onglet retenu du panneau d'un bloc
    for k, keys in INSPECTOR_TAB_KEYS.items():
        if value.get(k) in keys:
            out[k] = value[k]
    return out


def system_language() -> str:
    # Langue au premier lancement (aucun réglage) : celle de Windows si l'appli la connaît, sinon l'anglais
    try:
        code = QLocale.system().name().split("_")[0].lower()
    except Exception:
        return "en"
    return code if code in SUPPORTED_LANGS else "en"


def system_date_format() -> str:
    # Format de la date au premier lancement (aucun réglage) : l'ordre du jour, du mois et de l'année dans la date
    # courte du format régional de Windows (pas la langue : l'anglais britannique écrit le jour d'abord)
    try:
        f = QLocale.system().dateFormat(QLocale.ShortFormat)
    except Exception:
        return DATE_FORMAT_DEFAULT
    pos = {k: f.find(k) for k in ("d", "M", "y")}
    if min(pos.values()) < 0:
        return DATE_FORMAT_DEFAULT
    order = "".join(k for k, _p in sorted(pos.items(), key=lambda kv: kv[1])).lower()
    return order if order in DATE_FORMATS else DATE_FORMAT_DEFAULT


def system_hour_format() -> str:
    # Format de l'heure au premier lancement : 12 h si le format régional de Windows écrit AM / PM
    try:
        f = QLocale.system().timeFormat(QLocale.ShortFormat)
    except Exception:
        return HOUR_FORMAT_DEFAULT
    return "12h" if "a" in f.lower() else "24h"


_WINDOW_COLOR_RE = re.compile(r"#[0-9A-Fa-f]{6}")


def _normalize_config(data: dict, panel_favorites: bool = True) -> dict:
    # Complète et valide une config (complète ou partielle) à partir des valeurs par défaut. panel_favorites : le
    # capteur d'une jauge / d'un graphique / d'une jauge linéaire devient favori (faux en passant à un autre overlay)
    merged = _deep_copy(DEFAULT_CONFIG)
    for section in ("window", "sensors_style"):
        src = data.get(section)
        if isinstance(src, dict):
            merged[section].update(src)
    # Fenêtre : seulement les clés connues (une clé inconnue n'est pas réécrite dans le profil)
    merged["window"] = {k: v for k, v in merged["window"].items() if k in DEFAULT_CONFIG["window"]}
    merged["sensors_style"] = clean_sensor_style(merged["sensors_style"])
    if isinstance(data.get("selected_sensors"), list):
        merged["selected_sensors"] = _clean_sensor_list(data["selected_sensors"])
    if panel_favorites:
        ensure_panel_favorites(merged["selected_sensors"], data.get("blocks"))
    merged["blocks"] = clean_blocks(data.get("blocks"), merged["selected_sensors"])
    merged["plan"] = clean_plan(data.get("plan"))
    merged["schedule"] = clean_schedule(data.get("schedule"))
    for k in (
        "x", "y", "width", "height", "bg_alpha", "autostart_delay",
    ):
        try:
            merged["window"][k] = int(merged["window"][k])
        except (TypeError, ValueError, OverflowError):
            merged["window"][k] = DEFAULT_CONFIG["window"][k]
        # Valeur ramenée dans sa plage : au-delà de 2^31, Qt refuse de placer la fenêtre et l'overlay ne
        # s'ouvre plus du tout (profil abîmé ou importé) ; _ensure_on_screen fait le reste
        lo, hi = WINDOW_INT_RANGES[k]
        merged["window"][k] = max(lo, min(hi, merged["window"][k]))
    merged["window"]["locked"] = bool(merged["window"].get("locked", False))
    merged["window"]["topmost"] = bool(merged["window"].get("topmost", True))
    for k in ("bg_color", "border_color"):
        c = merged["window"].get(k)
        if not (isinstance(c, str) and _WINDOW_COLOR_RE.fullmatch(c)):
            merged["window"][k] = DEFAULT_CONFIG["window"][k]
    merged["window"]["animations"] = bool(merged["window"].get("animations", True))
    merged["window"]["hotkey"] = clean_hotkey(merged["window"].get("hotkey", ""))
    merged["window"]["next_hotkey"] = clean_hotkey(merged["window"].get("next_hotkey", ""))
    merged["window"]["sources"] = clean_sources_config(merged["window"].get("sources"))
    merged["window"]["usb_screen"] = clean_usb_screen(merged["window"].get("usb_screen"))
    img = merged["window"].get("bg_image", "")
    merged["window"]["bg_image"] = img if isinstance(img, str) and BG_IMAGE_NAME_RE.fullmatch(img) else ""
    lbl = merged["window"].get("bg_image_label", "")
    merged["window"]["bg_image_label"] = lbl[:80] if isinstance(lbl, str) and merged["window"]["bg_image"] else ""
    zx = bg_framing(merged["window"])
    merged["window"]["bg_image_zoom"], merged["window"]["bg_image_x"], merged["window"]["bg_image_y"] = zx
    for key, default in (("bg_image_opacity", 100), ("bg_image_dim", 0)):
        try:
            val = int(merged["window"].get(key, default))
        except (TypeError, ValueError, OverflowError):
            val = default
        merged["window"][key] = max(0, min(100, val))
    merged["date_format"] = data.get("date_format") if data.get("date_format") in DATE_FORMATS else system_date_format()
    merged["hour_format"] = data.get("hour_format") if data.get("hour_format") in HOUR_FORMATS else system_hour_format()
    lang = data.get("language")
    merged["language"] = lang if lang in SUPPORTED_LANGS else system_language()
    merged["number_format"] = clean_number_format(data.get("number_format"))
    merged["settings_size"] = _clean_settings_size(data.get("settings_size"))
    merged["ui_state"] = _clean_ui_state(data.get("ui_state"))
    merged["sensors_filter"] = clean_sensors_filter(data.get("sensors_filter"))
    active = data.get("active_profile")
    merged["active_profile"] = active if isinstance(active, str) else ""
    oid = data.get("active_overlay")
    merged["active_overlay"] = oid if isinstance(oid, str) and OVERLAY_ID_RE.fullmatch(oid) else ""
    return merged


# Sources de capteurs (onglet Système, réglages généraux) : une case par source, et le port du serveur web
# de LibreHardwareMonitor


def clean_sources_config(value) -> dict:
    # Sources jamais réglées : Windows seule cochée (toujours là) ; HWiNFO et LibreHardwareMonitor sont des
    # programmes à installer : l'utilisateur les coche lui-même (inutile de les chercher toutes les 2 s sur un PC qui
    # ne les a pas)
    v = value if isinstance(value, dict) else {"win": True}
    out = {s: bool(v.get(s, False)) for s in SENSOR_SOURCES}
    try:
        port = int(v.get("lhm_port", LHM_DEFAULT_PORT))
    except (TypeError, ValueError, OverflowError):
        port = LHM_DEFAULT_PORT
    out["lhm_port"] = port if 1 <= port <= 65535 else LHM_DEFAULT_PORT
    return out


# Écran USB (EXPÉRIMENTAL, réglages généraux) : envoi coché ou non, port (« auto » : trouvé tout seul, « sim » : le
# simulateur des essais, ou « COM3 »…), image à l'envers, luminosité, animations, ce que montre l'écran à la
# fermeture, overlay envoyé (un autre overlay de l'écran USB s'il n'existe plus), écran éteint, deux raccourcis
USB_CLOSE_MODES = ("message", "off")
USB_BRIGHTNESS_DEFAULT = 80
_USB_PORT_RE = re.compile(r"auto|sim|COM\d{1,3}")


def clean_usb_screen(value) -> dict:
    v = value if isinstance(value, dict) else {}
    port = v.get("port")
    try:
        bright = int(v.get("brightness", USB_BRIGHTNESS_DEFAULT))
    except (TypeError, ValueError, OverflowError):
        bright = USB_BRIGHTNESS_DEFAULT
    oid = v.get("overlay")
    return {"on": bool(v.get("on", False)),
            "port": port if isinstance(port, str) and _USB_PORT_RE.fullmatch(port) else "auto",
            "flip": bool(v.get("flip", False)),
            "brightness": max(0, min(100, bright)),
            "animations": bool(v.get("animations", False)),
            "on_close": v.get("on_close") if v.get("on_close") in USB_CLOSE_MODES else "message",
            "overlay": oid if isinstance(oid, str) and OVERLAY_ID_RE.fullmatch(oid) else "",
            "screen_off": bool(v.get("screen_off", False)),
            "hotkey": clean_hotkey(v.get("hotkey", "")),
            "next_hotkey": clean_hotkey(v.get("next_hotkey", ""))}


def sources_off(value) -> set:
    # Sources décochées (onglet Système) : l'utilisateur ne s'en sert pas. Leurs capteurs
    # affichent « OFF » sur l'overlay, sans message d'alerte (ce n'est pas une panne)
    cfg = clean_sources_config(value)
    return {s for s in SENSOR_SOURCES if not cfg[s]}


# Filtres de l'onglet Capteurs gardés d'une ouverture à l'autre (réglages généraux) : colonne Favori
# (tous / favoris / non favoris), sources cachées, colonne Nom (tous / personnalisés / d'origine). Le texte cherché
# n'est pas gardé.
SENSOR_FILTER_FAV = ("all", "fav", "nonfav")
SENSOR_FILTER_NAME = ("all", "custom", "source")


def clean_sensors_filter(value) -> dict:
    v = value if isinstance(value, dict) else {}
    fav = v.get("fav") if v.get("fav") in SENSOR_FILTER_FAV else "all"
    hide = v.get("hide") if isinstance(v.get("hide"), (list, tuple)) else []
    name = v.get("name") if v.get("name") in SENSOR_FILTER_NAME else "all"
    return {"fav": fav, "hide": [s for s in SENSOR_SOURCES if s in hide], "name": name}


def general_part(cfg: dict) -> dict:
    # Partie générale d'une config complète (cekoverlay_config.json)
    win = cfg.get("window", {})
    general = {
        "language": cfg.get("language", "en"),
        "number_format": clean_number_format(cfg.get("number_format")),
        "date_format": cfg.get("date_format", DATE_FORMAT_DEFAULT),
        "hour_format": cfg.get("hour_format", HOUR_FORMAT_DEFAULT),
        "active_profile": cfg.get("active_profile", ""),
        "settings_size": _clean_settings_size(cfg.get("settings_size")),
        "ui_state": _clean_ui_state(cfg.get("ui_state")),
        "sensors_filter": clean_sensors_filter(cfg.get("sensors_filter")),
        "window": {k: win[k] for k in GLOBAL_WINDOW_KEYS if k in win},
    }
    return _deep_copy(general)


def split_config(cfg: dict) -> tuple[dict, dict]:
    # (partie générale, partie profil) d'une config complète
    return general_part(cfg), profile_part(cfg)


# ---------------------------------------------------------------------------
# Overlays d'un profil : la config en mémoire reste « à plat » (général + favoris + overlay affiché) ;
# les autres overlays du profil affiché sont gardés ici, hors de la config (ni dans l'historique des réglages, ni
# dans son empreinte), et réécrits tels quels avec le profil. Un overlay non affiché n'est jamais nettoyé en
# silence : son contenu n'est validé qu'au moment de l'afficher.
# ---------------------------------------------------------------------------
_OVERLAYS = {"file": None, "list": []}


def default_overlay_name(lang: str | None = None) -> str:
    return DEFAULT_OVERLAY_NAMES.get(lang or get_language(), DEFAULT_OVERLAY_NAMES["en"])


def first_block(lang: str) -> dict:
    # Bloc de capteurs du tout premier profil : les favoris de départ, avec un cadre et sans fond, pour montrer ce
    # qu'est un bloc. Un overlay ajouté ensuite n'en a pas (default_blocks)
    names = FIRST_BLOCK_NAMES.get(lang, FIRST_BLOCK_NAMES["en"])
    items = [{"key": key, "style": dict(DEFAULT_SENSOR_STYLE, value_color=color), "display": {"name": name}}
             for (key, _hw), name, color in zip(FIRST_FAVORITES, names, FIRST_BLOCK_COLORS, strict=True)]
    b = new_block("sensors", FIRST_BLOCK_TITLES.get(lang, FIRST_BLOCK_TITLES["en"]), items)
    b["rows"] = "spread"
    b["style"].update(border=True, border_color=FIRST_BLOCK_BORDER, fill=False, title_mode="inset",
                      title_align="center")
    return b


def new_overlay_id(taken) -> str:
    # Identifiant d'un overlay, jamais réutilisé en pratique (8 caractères au hasard)
    while True:
        oid = uuid.uuid4().hex[:8]
        if oid not in taken:
            return oid


def unique_overlay_name(name: str, taken) -> str:
    # « Nom », sinon « Nom (2) », « Nom (3) »… (taken : noms déjà pris, en minuscules)
    base = (name or "").strip()[:OVERLAY_NAME_MAX] or default_overlay_name()
    cand, n = base, 2
    while cand.casefold() in taken:
        suffix = f" ({n})"
        cand = base[:OVERLAY_NAME_MAX - len(suffix)] + suffix
        n += 1
    return cand


def clean_overlay_list(raw) -> list[dict]:
    # Overlays d'un profil : dictionnaires, identifiants valides et uniques, noms non vides et uniques, 24 au plus.
    # Le contenu (fenêtre, blocs…) n'est pas touché ici
    out, ids, names = [], set(), set()
    for ov in raw if isinstance(raw, list) else []:
        if not isinstance(ov, dict):
            continue
        if len(out) >= MAX_OVERLAYS:
            log_once(f"Profil de plus de {MAX_OVERLAYS} overlays : les suivants sont ignorés")
            break
        ov = _deep_copy(ov)
        oid = ov.get("id")
        if not (isinstance(oid, str) and OVERLAY_ID_RE.fullmatch(oid)) or oid in ids:
            oid = new_overlay_id(ids)
        ov["id"] = oid
        ov["name"] = unique_overlay_name(ov.get("name") if isinstance(ov.get("name"), str) else "", names)
        ids.add(oid)
        names.add(ov["name"].casefold())
        out.append(ov)
    return out


def overlay_part(cfg: dict) -> dict:
    # Contenu de l'overlay affiché d'une config complète (sans son identifiant ni son nom)
    win = cfg.get("window", {})
    ov = {"window": {k: win[k] for k in PROFILE_WINDOW_KEYS if k in win}}
    for section in OVERLAY_SECTIONS:
        if section in cfg:
            ov[section] = cfg[section]
    return _deep_copy(ov)


class ProfileError(ValueError):
    """Échec d'une action sur un profil, montré à l'utilisateur dans sa langue (clé de texte) ; le message en
    français reste pour le journal."""
    def __init__(self, key: str, log: str):
        super().__init__(log)
        self.key = key


class ProfileUnreadable(Exception):
    """Profil présent sur le disque mais illisible : ses overlays ne sont pas connus, rien ne doit l'écraser."""


class ProfileOverlaysFull(ProfileUnreadable):
    """Overlay affiché introuvable dans un profil qui a déjà MAX_OVERLAYS overlays : l'ajouter donnerait un fichier
    que l'appli ne relirait pas en entier, rien n'est écrit."""


def _stored_overlays(fname) -> list:
    # Overlays enregistrés d'un profil : ceux gardés en mémoire pour le profil affiché, sinon ceux de son fichier
    # (aucun fichier : liste vide ; fichier illisible : ProfileUnreadable, sinon on le réécrirait sans ses overlays)
    if fname and _OVERLAYS["file"] == fname:
        return _OVERLAYS["list"]
    if is_valid_profile_filename(fname) and profile_path(fname).exists():
        for i in range(SAVE_READ_TRIES):
            data = read_profile(fname)
            if data is not None:
                return clean_overlay_list(data["config"].get("overlays"))
            if i < SAVE_READ_TRIES - 1:
                time.sleep(REPLACE_WAIT_S * (i + 1))        # fichier tenu un instant : on réessaie
        raise ProfileUnreadable(fname)
    return []


def profile_part(cfg: dict) -> dict:
    # Partie profil d'une config complète : favoris, overlay affiché (celui de cfg) et autres overlays du profil
    stored = _stored_overlays(cfg.get("active_profile"))
    oid = cfg.get("active_overlay") or ""
    cur = overlay_part(cfg)
    overlays, found = [], False
    for ov in stored:
        if ov["id"] == oid:
            overlays.append({"id": oid, "name": ov["name"], **cur})
            found = True
        else:
            overlays.append(ov)
    if not found:
        if len(overlays) >= MAX_OVERLAYS:
            raise ProfileOverlaysFull(cfg.get("active_profile"))
        if overlays:
            log_once(f"Overlay affiché introuvable dans le profil ({cfg.get('active_profile')}, {oid or '-'}) : "
                     f"gardé comme nouvel overlay")
        oid = new_overlay_id({ov["id"] for ov in overlays})
        taken = {ov["name"].casefold() for ov in overlays}
        name = unique_overlay_name(default_overlay_name(cfg.get("language")), taken)
        overlays.insert(0, {"id": oid, "name": name, **cur})
    return _deep_copy({"selected_sensors": cfg.get("selected_sensors", []), "active_overlay": oid,
                       "overlays": overlays, "schedule": clean_schedule(cfg.get("schedule"))})


def profile_active_overlay(prof: dict) -> dict:
    # Overlay affiché d'une partie profil (celle de profile_part ou d'un fichier)
    ovs = prof.get("overlays") or []
    return next((ov for ov in ovs if ov.get("id") == prof.get("active_overlay")), ovs[0] if ovs else {})


def adopt_profile_overlays(cfg: dict, fname: str, prof: dict) -> None:
    # Après lecture ou écriture d'un profil : ses overlays sont ceux gardés en mémoire, cfg affiche le sien
    _OVERLAYS["file"] = fname
    _OVERLAYS["list"] = _deep_copy(prof.get("overlays") or [])
    cfg["active_overlay"] = prof.get("active_overlay", "")


def follow_profile_rename(old_file: str, new_file: str) -> None:
    # Profil renommé : les overlays gardés en mémoire pour l'ancien fichier sont ceux du nouveau
    if _OVERLAYS["file"] == old_file:
        _OVERLAYS["file"] = new_file


def profile_overlays(cfg: dict) -> list[tuple[str, str]]:
    # [(identifiant, nom)] des overlays du profil affiché, dans l'ordre
    lst = _own_overlays(cfg)
    if lst is None:
        return [(cfg.get("active_overlay") or "", default_overlay_name(cfg.get("language")))]
    return [(ov["id"], ov["name"]) for ov in lst]


def profile_image_names(prof: dict) -> set:
    # Images (fond de la fenêtre, fonds des blocs) de tous les overlays d'une partie profil (sinon le
    # ménage des images mettrait à la Corbeille celles des overlays non affichés)
    names = set()
    for ov in (prof or {}).get("overlays") or []:
        if not isinstance(ov, dict):
            continue
        win = ov.get("window")
        if isinstance(win, dict) and isinstance(win.get("bg_image"), str) and win["bg_image"]:
            names.add(win["bg_image"])
        names |= block_image_names(ov.get("blocks"))
    return names


def normalize_profile(pcfg: dict, lang: str | None = None) -> dict:
    # Partie profil validée en entier (import d'un profil) : favoris, et contenu de chaque overlay
    favs = _clean_sensor_list(pcfg.get("selected_sensors") if isinstance(pcfg.get("selected_sensors"), list) else [])
    overlays = []
    for ov in clean_overlay_list(pcfg.get("overlays")):
        full = _normalize_config({**{k: ov[k] for k in OVERLAY_SECTIONS + ("window",) if k in ov},
                                  "selected_sensors": favs})
        favs = full["selected_sensors"]          # une jauge peut ajouter son capteur aux favoris
        overlays.append({"id": ov["id"], "name": ov["name"], **overlay_part(full)})
    if not overlays:
        full = _normalize_config({"selected_sensors": favs})
        overlays.append({"id": new_overlay_id(set()), "name": default_overlay_name(lang), **overlay_part(full)})
    active = pcfg.get("active_overlay")
    if not isinstance(active, str) or active not in {ov["id"] for ov in overlays}:
        active = overlays[0]["id"]
    return {"selected_sensors": favs, "active_overlay": active, "overlays": overlays,
            "schedule": clean_schedule(pcfg.get("schedule"))}


def _sanitize_profile_stem(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", name or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:80].rstrip(". ")


def profile_file_for_name(name: str) -> str | None:
    stem = _sanitize_profile_stem(name)
    return f"{PROFILE_PREFIX}{stem}{PROFILE_SUFFIX}" if stem else None


def is_valid_profile_filename(fname) -> bool:
    return (
        isinstance(fname, str)
        and fname.startswith(PROFILE_PREFIX)
        and fname.endswith(PROFILE_SUFFIX)
        and len(fname) > len(PROFILE_PREFIX) + len(PROFILE_SUFFIX)
        and Path(fname).name == fname
        and ".." not in fname
    )


def profile_path(fname: str) -> Path:
    return CONFIG_PATH.with_name(fname)


def profile_files_on_disk() -> list[str]:
    # Tous les fichiers de profil du dossier, lisibles ou non : un nom pris par un profil illisible ou d'un autre
    # format ne doit pas être donné à un nouveau profil (son fichier serait remplacé)
    try:
        return sorted(p.name for p in CONFIG_PATH.parent.glob(f"{PROFILE_PREFIX}*{PROFILE_SUFFIX}")
                      if is_valid_profile_filename(p.name))
    except OSError:
        return []


def validate_profile_name(name: str, existing_files, own_file: str | None = None) -> str:
    # Renvoie la clé de traduction de l'erreur, ou "" si le nom est valable
    name = (name or "").strip()
    if not name:
        return "err_name_empty"
    fname = profile_file_for_name(name)
    if fname is None:
        return "err_name_invalid"
    taken = {f.casefold() for f in existing_files if f != own_file}
    if fname.casefold() in taken:
        return "err_name_exists"
    return ""


# Nom, remarque, « par défaut » et date de création de chaque profil lu, gardés en mémoire : si le
# fichier ne peut pas être relu au moment d'enregistrer (antivirus, indexation), ils ne sont pas perdus
_PROFILE_META: dict[str, dict] = {}
PROFILE_META_KEYS = ("name", "note", "is_default", "created")
_PROFILE_WRITTEN: dict[str, tuple] = {}     # profil -> empreinte de son fichier après le dernier write_profile
SAVE_READ_TRIES = 3


def _remember_profile_meta(fname: str, data: dict) -> None:
    _PROFILE_META[str(fname).casefold()] = {k: data.get(k) for k in PROFILE_META_KEYS}


# Profils d'un autre format vus à la lecture : nom du fichier (en minuscules) -> numéro trouvé
_WRONG_FORMAT: dict[str, object] = {}


def profile_wrong_format(fname: str | None):
    # Numéro de format trouvé dans ce profil s'il n'est pas celui de cette version (sinon None)
    return _WRONG_FORMAT.get(str(fname or "").casefold())


def read_profile(fname: str) -> dict | None:
    try:
        with open(profile_path(fname), "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("config"), dict):
            raise ValueError("profil sans section config")
    except Exception as e:
        log_once(f"Profil illisible ({fname}) : {e}")
        return None
    found = data.get("profile_format")
    if found != PROFILE_FORMAT:
        _WRONG_FORMAT[str(fname).casefold()] = found
        log_once(f"Profil d'un autre format ({fname}) : format {found}, attendu {PROFILE_FORMAT} ; ni lu ni modifié")
        return None
    _WRONG_FORMAT.pop(str(fname).casefold(), None)
    _remember_profile_meta(fname, data)
    return data


def write_profile(fname: str, profile_cfg: dict, name: str, note: str = "",
                  is_default: bool = False, created: str | None = None) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    data = {
        "profile_format": PROFILE_FORMAT,
        "name": name,
        "note": (note or "")[:PROFILE_NOTE_MAX],
        "is_default": bool(is_default),
        "created": created or now,
        "modified": now,
        "config": profile_cfg,
    }
    _atomic_write_json(profile_path(fname), data, ignore=("modified",))
    _remember_profile_meta(fname, data)
    # Empreinte du fichier juste après cette écriture : tant qu'elle ne change pas, nom, remarque et « par défaut »
    # gardés ici sont ceux du fichier (une autre écriture, remarque ou renommage par exemple, la change)
    _PROFILE_WRITTEN[str(fname).casefold()] = _file_stamp(profile_path(fname))


# Fiche de chaque profil déjà lu, avec l'empreinte de son fichier : la liste des profils est demandée plusieurs fois
# de suite (réglages, menu de l'icône) et un profil n'est relu que si son fichier a changé
_PROFILE_ENTRIES: dict[str, tuple] = {}


def list_profiles() -> list[dict]:
    result = []
    try:
        files = sorted(CONFIG_PATH.parent.glob(f"{PROFILE_PREFIX}*{PROFILE_SUFFIX}"))
    except OSError:
        files = []
    for p in files:
        if not is_valid_profile_filename(p.name):
            continue
        stamp = _file_stamp(p)
        known = _PROFILE_ENTRIES.get(p.name)
        if stamp is not None and known is not None and known[0] == stamp:
            result.append(dict(known[1]))
            continue
        data = read_profile(p.name)
        if data is None:
            continue
        stem = p.name[len(PROFILE_PREFIX):-len(PROFILE_SUFFIX)]
        entry = {
            "file": p.name,
            "name": str(data.get("name") or stem),
            "note": str(data.get("note") or ""),
            "is_default": bool(data.get("is_default", False)),
            "modified": stamp[0] / 1e9 if stamp else 0.0,
            "overlays": max(1, len(clean_overlay_list(data["config"].get("overlays")))),
        }
        if stamp is not None:
            _PROFILE_ENTRIES[p.name] = (stamp, entry)
        result.append(dict(entry))
    result.sort(key=lambda d: (not d["is_default"], d["name"].casefold()))
    return result


def rename_profile(old_file: str, new_name: str) -> str:
    new_file = profile_file_for_name(new_name)
    data = read_profile(old_file)
    if new_file is None or data is None:
        raise ProfileError("err_profile_rename", "renommage impossible")
    data["name"] = new_name.strip()
    data["modified"] = datetime.now().isoformat(timespec="seconds")
    if new_file.casefold() == old_file.casefold():
        # Même fichier pour Windows (seules les majuscules changent) : déplacé sur lui-même, puis réécrit
        if new_file != old_file:
            _replace_retry(profile_path(old_file), profile_path(new_file))
        _atomic_write_json(profile_path(new_file), data)
        return new_file
    # Le contenu est écrit sous le nouveau nom avant de retirer l'ancien fichier : un échec en route laisse soit
    # l'ancien profil seul, soit le nouveau seul, jamais les deux
    _atomic_write_json(profile_path(new_file), data)
    try:
        _unlink_retry(profile_path(old_file))
    except OSError:
        profile_path(new_file).unlink(missing_ok=True)
        raise
    return new_file


def _unlink_retry(path: Path) -> None:
    # Réessaie si le fichier est un instant bloqué (antivirus, sauvegarde, indexation)
    _retry_access(path.unlink, path)


def update_profile_note(fname: str, note: str) -> None:
    data = read_profile(fname)
    if data is None:
        raise ProfileError("err_profile_unreadable", "profil illisible")
    data["note"] = (note or "")[:PROFILE_NOTE_MAX]
    data["modified"] = datetime.now().isoformat(timespec="seconds")
    _atomic_write_json(profile_path(fname), data)


def delete_profile_file(fname: str) -> None:
    # À la Corbeille (un profil supprimé par erreur se retrouve) ; refusé par Windows : le profil reste
    if not is_valid_profile_filename(fname):
        raise ProfileError("err_profile_name", "nom de profil invalide")
    if not send_to_recycle_bin(profile_path(fname).resolve()):
        raise ProfileError("err_recycle_refused", "la Corbeille a refusé le fichier")


# Exporter / importer un profil : un seul fichier, à garder en sauvegarde ou à partager.
# L'image de fond y est incluse (PNG en base64) ; les réglages généraux (langue, démarrage...) non.
EXPORT_SUFFIX = ".cekprofile"
EXPORT_KEY = "cekoverlay_export"
EXPORT_FORMAT = 3                            # Tous les overlays du profil et toutes leurs images
EXPORT_MAX_BYTES = 40 * 1024 * 1024
EXPORT_IMAGE_MAX_BYTES = 25 * 1024 * 1024


def export_profile(fname: str, dest) -> int:
    # Rend le nombre d'images laissées de côté (au-delà de EXPORT_IMAGE_MAX_BYTES), pour le dire à l'utilisateur
    data = read_profile(fname)
    if data is None:
        raise ProfileError("err_profile_unreadable", "profil illisible")
    out = {EXPORT_KEY: EXPORT_FORMAT, "profile_format": PROFILE_FORMAT, "app_version": APP_VERSION,
           "name": str(data.get("name") or ""),
           "note": str(data.get("note") or ""), "config": data["config"]}
    # Images de tous les overlays (fonds de la fenêtre et des blocs), sous leur nom : l'import les recopie sous un
    # nouveau nom
    imgs, skipped = _images_png(profile_image_names(data["config"]))
    if imgs:
        out["images_png"] = imgs
    _atomic_write_json(Path(dest), out, remember=False)
    return skipped


def _images_png(names) -> tuple[dict, int]:
    # ({nom: PNG en base64} des images trouvées sur ce PC, EXPORT_IMAGE_MAX_BYTES au plus en tout ; nombre d'images
    # laissées de côté faute de place)
    imgs, total = {}, 0
    names = sorted(names)
    for i, name in enumerate(names):
        p = bg_image_path(name)
        if p is None:
            continue
        try:
            raw = p.read_bytes()
        except OSError as e:
            log_once(f"Export : image illisible ({e})")
            continue
        total += len(raw)
        if total > EXPORT_IMAGE_MAX_BYTES:
            log_once("Export : images trop lourdes, les suivantes ne sont pas incluses")
            return imgs, 1 + sum(1 for n in names[i + 1:] if bg_image_path(n) is not None)
        imgs[name] = base64.b64encode(raw).decode("ascii")
    return imgs, 0


def read_profile_export(src) -> tuple[str, str, dict]:
    # (nom, remarque, réglages du profil validés) d'un fichier exporté (ou d'un fichier de profil copié).
    # ValueError si ce n'est pas un profil CEKOverlay. Les images incluses sont recopiées dans le dossier des images.
    name, note, prof, pngs = read_profile_export_data(src)
    import_profile_images(prof, pngs)
    return name, note, prof


def read_profile_export_data(src) -> tuple[str, str, dict, dict]:
    # Comme read_profile_export, sans rien copier : les images incluses sont rendues à part, pour n'être copiées
    # (import_profile_images) qu'une fois l'import confirmé
    path = Path(src)
    if path.stat().st_size > EXPORT_MAX_BYTES:
        raise ValueError("fichier trop gros")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("config"), dict) \
            or not (data.get(EXPORT_KEY) or "profile_format" in data):
        raise ValueError("pas un profil CEKOverlay")
    fmt = data.get(EXPORT_KEY)
    if isinstance(fmt, int) and not isinstance(fmt, bool) and fmt > EXPORT_FORMAT:
        # Exporté par une version plus récente : ce qu'il a de nouveau serait perdu sans rien dire
        raise NewerExportError(f"profil exporté par une version plus récente (format {fmt}, attendu {EXPORT_FORMAT})")
    pf = data.get("profile_format")
    if isinstance(pf, int) and not isinstance(pf, bool) and pf > PROFILE_FORMAT:
        raise NewerExportError(f"profil d'une version plus récente (format {pf}, attendu {PROFILE_FORMAT})")
    if pf != PROFILE_FORMAT:
        raise ValueError(f"profil d'un autre format ({data.get('profile_format')}, attendu {PROFILE_FORMAT})")
    prof = normalize_profile(data["config"])
    pngs = data.get("images_png")
    name = str(data.get("name") or path.stem)[:PROFILE_NAME_MAX].strip()
    return name, str(data.get("note") or "")[:PROFILE_NOTE_MAX], prof, pngs if isinstance(pngs, dict) else {}


def import_profile_images(prof: dict, pngs) -> None:
    # Recopie les images incluses dans un export (une fois par image) et donne leur nouveau nom au fond de chaque
    # overlay et aux blocs ; une image ni incluse ni présente sur ce PC est retirée
    pngs = pngs if isinstance(pngs, dict) else {}
    saved: dict[str, str] = {}

    def new_name(old: str) -> str:
        if old not in saved:
            new = ""
            png = pngs.get(old)
            if isinstance(png, str) and png:
                try:
                    raw = base64.b64decode(png, validate=True)
                    if is_animated_name(old):
                        new = save_animated_bytes(raw)         # GIF animé : gardé tel quel, toujours animé
                    else:
                        img = QImage.fromData(raw)
                        new = save_background_qimage(img) if not img.isNull() else ""
                except (ValueError, OSError) as e:
                    log_once(f"Import : image ignorée ({e})")
            elif bg_image_path(old) is not None:
                new = old
            saved[old] = new
        return saved[old]

    for ov in prof.get("overlays") or []:
        if not isinstance(ov, dict):
            continue
        win = ov.get("window") if isinstance(ov.get("window"), dict) else {}
        if isinstance(win.get("bg_image"), str) and win["bg_image"]:
            win["bg_image"] = new_name(win["bg_image"])
        if not win.get("bg_image"):
            win["bg_image_label"] = ""
        blocks = ov.get("blocks")
        for b in blocks if isinstance(blocks, list) else []:
            st = b.get("style") if isinstance(b, dict) else None
            if not isinstance(st, dict) or not isinstance(st.get("image"), str) or not st["image"]:
                continue
            st["image"] = new_name(st["image"])
            if not st["image"]:
                st["image_label"] = ""


# ---------------------------------------------------------------------------
# Overlays du profil affiché : cfg est la config de l'overlay affiché. Chaque opération enregistre le
# profil ; la liste gardée en mémoire (_OVERLAYS) est celle que save_config vient d'écrire
# ---------------------------------------------------------------------------
OVERLAY_EXPORT_KEY = "cekoverlay_overlay"
OVERLAY_EXPORT_FORMAT = 1
OVERLAY_EXPORT_SUFFIX = ".cekoverlay"


def _own_overlays(cfg: dict) -> list | None:
    # Liste des overlays du profil de cfg (relue du profil si la mémoire en garde un autre) ; None si le profil est
    # illisible à cet instant ou tenu depuis le lancement (rien n'est alors ajouté, retiré ni écrit)
    if _LOAD_BLOCKED["file"]:
        return None
    if _OVERLAYS["file"] != cfg.get("active_profile"):
        try:
            prof = profile_part(cfg)
        except ProfileUnreadable:
            return None
        adopt_profile_overlays(cfg, cfg.get("active_profile"), prof)
    return _OVERLAYS["list"]


def usb_overlay_ids(cfg: dict) -> set:
    # Overlays du profil faits pour l'écran USB ; celui qui est affiché d'après la config en mémoire
    ids = {ov["id"] for ov in _own_overlays(cfg) or []
           if isinstance(ov.get("plan"), dict) and ov["plan"].get("usb") is True}
    act = cfg.get("active_overlay")
    if act:
        if clean_plan(cfg.get("plan"))["usb"]:
            ids.add(act)
        else:
            ids.discard(act)
    return ids


def overlay_label(name: str, usb: bool) -> str:
    # Nom d'un overlay dans les listes : ceux de l'écran USB portent un repère
    return f"{name}   {tr('usb_mark')}" if usb else name


def overlay_names_taken(cfg: dict, exclude_id: str = "") -> set:
    return {ov["name"].casefold() for ov in _own_overlays(cfg) or [] if ov["id"] != exclude_id}


def overlay_name_error(cfg: dict, name: str, exclude_id: str = "") -> str:
    # "" si le nom convient, sinon la clé du message (vide, déjà pris)
    name = (name or "").strip()
    if not name:
        return "msg_overlay_name_empty"
    if name[:OVERLAY_NAME_MAX].casefold() in overlay_names_taken(cfg, exclude_id):
        return "msg_overlay_name_taken"
    return ""


def can_manage_overlays() -> bool:
    # Profil tenu ou d'un autre format au lancement : rien n'est écrit, donc aucun overlay ajouté ni retiré
    return not _LOAD_BLOCKED["file"]


def add_overlay(cfg: dict, name: str, copy_current: bool = False, usb_size=None) -> str:
    # Ajoute un overlay en fin de liste et enregistre le profil ; renvoie son identifiant ("" si impossible).
    # Nouveau : boutons, horloge et date, style d'origine, à la place de l'overlay affiché ; copie : tout l'overlay
    # affiché (blocs, fond, styles, place). usb_size : nouvel overlay de l'écran USB (USB_SCREEN_SIZES), à fond
    # opaque et sans bloc Boutons (l'écran n'a pas de souris)
    lst = _own_overlays(cfg)
    if lst is None or len(lst) >= MAX_OVERLAYS or not can_manage_overlays():
        return ""
    if copy_current:
        content = overlay_part(cfg)
    else:
        usb = usb_size is not None and list(usb_size) in USB_SCREEN_SIZES
        types = [t for t in SINGLE_BLOCK_TYPES if not (usb and t == "buttons")]
        data = {"language": cfg.get("language"), "selected_sensors": cfg.get("selected_sensors"),
                "blocks": [new_block(t) for t in types]}
        if usb:
            data["plan"] = {"usb": True, "target": list(usb_size)}
            data["window"] = {"bg_alpha": 255, "width": usb_size[0], "height": usb_size[1]}
        content = overlay_part(_normalize_config(data))
        content["window"].update({k: cfg["window"][k] for k in ("x", "y") if k in cfg.get("window", {})})
    oid = new_overlay_id({ov["id"] for ov in lst})
    lst.append({"id": oid, "name": unique_overlay_name(name, overlay_names_taken(cfg)), **content})
    save_config(cfg)
    return oid


def rename_overlay(cfg: dict, oid: str, name: str) -> str:
    # Nouveau nom (rendu unique) ; "" si l'overlay n'existe pas
    for ov in _own_overlays(cfg) or []:
        if ov["id"] == oid and can_manage_overlays():
            ov["name"] = unique_overlay_name(name, overlay_names_taken(cfg, oid))
            save_config(cfg)
            return ov["name"]
    return ""


def remove_overlay(cfg: dict, oid: str) -> bool:
    # Retire un overlay qui n'est pas affiché (jamais le dernier du profil) et enregistre le profil
    lst = _own_overlays(cfg)
    if lst is None or oid == cfg.get("active_overlay") or len(lst) <= 1 or oid not in {ov["id"] for ov in lst} \
            or not can_manage_overlays():
        return False
    _OVERLAYS["list"] = [ov for ov in lst if ov["id"] != oid]
    drop_overlay_alarms(cfg.get("schedule"), oid)      # ses alarmes partent avec lui
    save_config(cfg)
    return True


def config_with_overlay(cfg: dict, oid: str) -> dict | None:
    # Config complète qui affiche l'overlay oid du profil de cfg : partie générale et favoris de cfg, contenu de
    # l'overlay validé maintenant (jamais avant : un overlay non affiché n'est pas nettoyé en silence)
    ov = next((o for o in _own_overlays(cfg) or [] if o["id"] == oid), None)
    if ov is None:
        return None
    win = cfg.get("window", {})
    ov_win = ov.get("window") if isinstance(ov.get("window"), dict) else {}
    combined = general_part(cfg)
    combined["window"] = {**{k: win[k] for k in GLOBAL_WINDOW_KEYS if k in win},
                          **{k: ov_win[k] for k in PROFILE_WINDOW_KEYS if k in ov_win}}
    combined["selected_sensors"] = _deep_copy(cfg.get("selected_sensors", []))
    combined["schedule"] = _deep_copy(cfg.get("schedule"))
    for section in OVERLAY_SECTIONS:
        combined[section] = _deep_copy(ov.get(section))
    combined["active_overlay"] = oid
    return _normalize_config(combined, panel_favorites=False)


def overlay_sensor_keys(ov: dict) -> set:
    # Capteurs placés dans un overlay (blocs de capteurs, jauges, graphiques, jauges linéaires)
    keys = set()
    blocks = (ov or {}).get("blocks")
    for b in blocks if isinstance(blocks, list) else []:
        if not isinstance(b, dict):
            continue
        keys.update(k for k in item_keys(b) if is_sensor_key(k))
        panel = b.get(b.get("type")) if b.get("type") in ("gauge", "graph", "linear") else None
        if isinstance(panel, dict):
            keys.update(k for k in (panel.get("key"), panel.get("key2")) if is_sensor_key(k))
    return keys


def other_overlays_using(cfg: dict) -> dict:
    # {clé d'un capteur : [noms des autres overlays du profil (pas celui affiché) où il est placé]}
    out: dict = {}
    for ov in _own_overlays(cfg) or []:
        if ov["id"] != cfg.get("active_overlay"):
            for key in overlay_sensor_keys(ov):
                out.setdefault(key, []).append(ov["name"])
    return out


def set_style_in_other_overlays(cfg: dict, style: dict) -> int:
    # Style par défaut des capteurs donné aussi aux autres overlays du profil (écrit au prochain enregistrement) ;
    # renvoie le nombre d'overlays changés
    n = 0
    for ov in _own_overlays(cfg) or []:
        if ov["id"] != cfg.get("active_overlay") and can_manage_overlays():
            ov["sensors_style"] = _deep_copy(style)
            n += 1
    return n


def stored_overlay(cfg: dict, oid: str) -> dict | None:
    # Overlay du profil de cfg tel qu'enregistré (l'overlay affiché : tel qu'il est dans cfg)
    if oid == cfg.get("active_overlay"):
        try:
            return next((o for o in profile_part(cfg)["overlays"] if o["id"] == oid), None)
        except ProfileUnreadable:
            return None
    return next((o for o in _own_overlays(cfg) or [] if o["id"] == oid), None)


def overlay_copy_path(name: str) -> Path:
    # Fichier libre « cekoverlay_overlay_<nom>.cekoverlay » à côté des réglages
    stem = _sanitize_profile_stem(name) or "overlay"
    folder = CONFIG_PATH.parent
    cand, n = folder / f"cekoverlay_overlay_{stem}{OVERLAY_EXPORT_SUFFIX}", 2
    while cand.exists():
        cand = folder / f"cekoverlay_overlay_{stem} ({n}){OVERLAY_EXPORT_SUFFIX}"
        n += 1
    return cand


def write_overlay_copy(cfg: dict, oid: str, dest, readings: dict | None = None) -> int:
    # Un overlay dans un fichier : son contenu, les favoris qu'il place (avec leur nom), l'unité de ceux que ce PC
    # lit (sur un autre PC, elle donne le genre d'un emplacement et aide à retrouver un capteur sous le même nom) et
    # ses images. Rend le nombre d'images laissées de côté (au-delà de EXPORT_IMAGE_MAX_BYTES)
    ov = stored_overlay(cfg, oid)
    if ov is None:
        raise ValueError("overlay introuvable")
    keys = overlay_sensor_keys(ov)
    out = {OVERLAY_EXPORT_KEY: OVERLAY_EXPORT_FORMAT, "profile_format": PROFILE_FORMAT, "app_version": APP_VERSION,
           "name": ov["name"], "overlay": ov,
           "selected_sensors": [s for s in cfg.get("selected_sensors", []) if s.get("key") in keys]}
    units = {k: r["unit"] for k, r in (readings or {}).items()
             if k in keys and isinstance(r, dict) and isinstance(r.get("unit"), str)}
    if units:
        out["units"] = units
    imgs, skipped = _images_png(profile_image_names({"overlays": [ov]}))
    if imgs:
        out["images_png"] = imgs
    _atomic_write_json(Path(dest), out, remember=False)
    return skipped


class NewerExportError(ValueError):
    """Profil exporté par une version plus récente de l'appli (ce qu'il a de nouveau serait perdu)."""


class OverlayImportError(Exception):
    """Fichier .cekoverlay qui ne s'importe pas ici ; code : clé du message à montrer."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


def _tidy_imported_overlay(ov: dict) -> dict:
    # Overlay d'un fichier, avant l'import : chaque valeur lue par l'import (fenêtre, blocs, capteurs, images) a le
    # bon genre ; le reste est validé plus tard, avec l'overlay
    ov = dict(ov)
    win = ov.get("window") if isinstance(ov.get("window"), dict) else {}
    if not isinstance(win.get("bg_image", ""), str):
        win = {k: v for k, v in win.items() if k != "bg_image"}
    ov["window"] = win
    blocks = []
    for b in ov.get("blocks") if isinstance(ov.get("blocks"), list) else []:
        if not isinstance(b, dict):
            continue
        b = dict(b)
        if "items" in b:
            items = b["items"] if isinstance(b["items"], list) else []
            b["items"] = [it for it in items if isinstance(it, dict) and isinstance(it.get("key", ""), str)]
        if not isinstance(b.get("style", {}), dict):
            b.pop("style")
        elif not isinstance(b.get("style", {}).get("image", ""), str):
            b["style"] = {k: v for k, v in b["style"].items() if k != "image"}
        panel = b.get(b.get("type")) if b.get("type") in ("gauge", "graph", "linear") else None
        if isinstance(panel, dict):
            b[b["type"]] = panel = dict(panel)
            for k in ("key", "key2"):
                if not isinstance(panel.get(k, ""), str):
                    panel[k] = ""
        blocks.append(b)
    ov["blocks"] = blocks
    return ov


def read_overlay_export(src) -> dict:
    # Contenu vérifié d'un fichier .cekoverlay : {"name", "overlay", "favorites", "units", "images_png",
    # "app_version"}. Refusé (OverlayImportError) : fichier illisible, profil entier, fait par une version plus
    # récente (un exe plus ancien perdrait en silence ce qu'il ne connaît pas en l'enregistrant), ou plus ancienne
    path = Path(src)
    try:
        if path.stat().st_size > EXPORT_MAX_BYTES:
            raise ValueError("fichier trop gros")
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError) as e:
        # RecursionError : JSON trop imbriqué
        raise OverlayImportError("msg_overlay_import_bad", str(e)) from e
    if not isinstance(data, dict):
        raise OverlayImportError("msg_overlay_import_bad", "pas un objet JSON")
    if data.get(EXPORT_KEY) or isinstance(data.get("config"), dict):
        raise OverlayImportError("msg_overlay_import_profile", "profil entier")
    fmt, pf = data.get(OVERLAY_EXPORT_KEY), data.get("profile_format")
    if not isinstance(fmt, int) or isinstance(fmt, bool) or not isinstance(data.get("overlay"), dict):
        raise OverlayImportError("msg_overlay_import_bad", "pas un overlay CEKOverlay")
    if fmt > OVERLAY_EXPORT_FORMAT or (isinstance(pf, int) and pf > PROFILE_FORMAT):
        raise OverlayImportError("msg_overlay_import_newer", f"format {fmt} / profil {pf}")
    if pf != PROFILE_FORMAT:
        raise OverlayImportError("msg_overlay_import_old", f"profil au format {pf}, attendu {PROFILE_FORMAT}")
    ov = _tidy_imported_overlay(data["overlay"])
    favs = _clean_sensor_list(data["selected_sensors"] if isinstance(data.get("selected_sensors"), list) else [])
    raw_units = data.get("units") if isinstance(data.get("units"), dict) else {}
    pngs = data.get("images_png") if isinstance(data.get("images_png"), dict) else {}
    name = str(data.get("name") or ov.get("name") or path.stem).strip()[:OVERLAY_NAME_MAX]
    return {"name": name, "overlay": ov, "favorites": favs,
            "units": {k: u for k, u in raw_units.items() if is_sensor_key(k) and isinstance(u, str)},
            "images_png": pngs, "app_version": str(data.get("app_version") or "")[:20]}


def sort_overlay_sensors(data: dict, readings: dict | None) -> dict:
    # Capteurs d'un overlay à importer, d'après ce que lit ce PC : "found" (lus ici), "matched" ({clé du fichier :
    # clé d'ici} : même source, même nom et même unité, un seul candidat libre), "missing" (introuvables), "silent"
    # (d'une source qui ne lit rien ici : impossible de savoir s'ils existent, ils restent tels quels)
    keys = sorted(overlay_sensor_keys(data["overlay"]))
    favs = {s["key"]: s for s in data["favorites"]}
    readings = readings or {}
    live = {r.get("source") for r in readings.values() if isinstance(r, dict)}
    by_name: dict = {}
    for k, r in readings.items():
        if isinstance(r, dict) and isinstance(r.get("name"), str):
            by_name.setdefault((r.get("source"), r["name"].casefold()), []).append(k)
    out = {"found": [], "matched": {}, "missing": [], "silent": []}
    for k in keys:
        source = split_sensor_key(k)[0]
        if k in readings:
            out["found"].append(k)
        elif source not in live:
            out["silent"].append(k)
        else:
            hw = favs.get(k, {}).get("hw_name", "")
            unit = data["units"].get(k)
            cands = [c for c in by_name.get((source, hw.casefold()), [])
                     if c not in keys and c not in out["matched"].values()
                     and (unit is None or readings[c].get("unit", "") == unit)]
            if hw and len(cands) == 1:
                out["matched"][k] = cands[0]
            else:
                out["missing"].append(k)
    return out


def import_label(data: dict, key: str) -> str:
    # Nom d'un capteur du fichier : son nom personnalisé, sinon celui de la source (étiquette d'un emplacement)
    f = next((s for s in data["favorites"] if s["key"] == key), {})
    return (f.get("custom_name") or f.get("hw_name") or split_sensor_key(key)[1])[:CUSTOM_NAME_MAX]


def import_overlay(cfg: dict, data: dict, name: str, sorted_keys: dict, to_slots: bool,
                   readings: dict | None = None) -> str:
    # Ajoute au profil l'overlay d'un fichier (nouvel identifiant, nom rendu unique), ses images et ses capteurs,
    # et enregistre ; renvoie son identifiant ("" si impossible). Ses capteurs deviennent des favoris AVANT que
    # l'overlay soit validé (sinon le nettoyage en ferait des emplacements) ; un capteur retrouvé sous le même nom
    # prend la clé d'ici ; un capteur introuvable devient, au choix, un emplacement (son nom pour étiquette, son
    # unité pour genre)
    lst = _own_overlays(cfg)
    if lst is None or len(lst) >= MAX_OVERLAYS or not can_manage_overlays():
        return ""
    ov = _deep_copy(data["overlay"])
    matched = sorted_keys.get("matched") or {}
    gone = set(sorted_keys.get("missing") or []) if to_slots else set()
    for b in ov.get("blocks") or []:
        if not isinstance(b, dict):
            continue
        if isinstance(b.get("items"), list):
            items = []
            for it in b["items"]:
                k = it.get("key") if isinstance(it, dict) else None
                if k in matched:
                    it = dict(it, key=matched[k])
                elif k in gone:
                    it = slot_from_placement(it, slot_key_for(k), import_label(data, k),
                                             slot_kind_for_unit(data["units"].get(k, "")))
                items.append(it)
            b["items"] = items
        panel = b.get(b.get("type")) if b.get("type") in ("gauge", "graph", "linear") else None
        if isinstance(panel, dict) and panel.get("key") in matched:
            panel["key"] = matched[panel["key"]]
        elif isinstance(panel, dict) and panel.get("key") in gone:
            k = panel["key"]
            disp = dict(panel["display"]) if isinstance(panel.get("display"), dict) else {}
            if not disp.get("name"):
                disp["name"] = import_label(data, k)
            panel.update(key="", hw_name="", display=disp)
            kind = slot_kind_for_unit(data["units"].get(k, ""))
            if kind != "other":
                panel["slot"] = {"kind": kind}
        # Second capteur d'une jauge : retrouvé, il prend la clé d'ici ; introuvable, la jauge le laisse vide
        if isinstance(panel, dict) and panel.get("key2") in matched:
            panel["key2"] = matched[panel["key2"]]
        elif isinstance(panel, dict) and panel.get("key2") in gone:
            panel.update(key2="", hw_name2="")
    favs = {s["key"]: s for s in data["favorites"]}
    origin = {new: favs.get(old, {}) for old, new in matched.items()}
    mine = {s["key"]: s for s in cfg.setdefault("selected_sensors", [])}
    for k in sorted(overlay_sensor_keys(ov)):
        if k in mine:
            mine[k]["enabled"] = True
            continue
        f = favs.get(k) or origin.get(k) or {}
        e = {"key": k, "hw_name": str((readings or {}).get(k, {}).get("name") or f.get("hw_name") or ""),
             "enabled": True}
        if f.get("custom_name"):
            e["custom_name"] = f["custom_name"]
        cfg["selected_sensors"].append(e)
        mine[k] = e
    cfg["selected_sensors"] = _clean_sensor_list(cfg["selected_sensors"])
    import_profile_images({"overlays": [ov]}, data.get("images_png"))
    oid = new_overlay_id({o["id"] for o in lst})
    content = {k: ov[k] for k in ("window", *OVERLAY_SECTIONS) if k in ov}
    lst.append({"id": oid, "name": unique_overlay_name(name, overlay_names_taken(cfg)), **content})
    save_config(cfg)
    return oid


def trash_overlay_copy(cfg: dict, oid: str) -> tuple[bool, Path | None]:
    # Avant de supprimer un overlay : sa copie (fichier .cekoverlay) mise à la Corbeille, pour pouvoir le
    # retrouver. (copie écrite, fichier gardé là où il est si la Corbeille l'a refusé) ; (False, None) : pas de
    # copie, l'overlay n'est pas supprimé
    ov = stored_overlay(cfg, oid)
    if ov is None:
        return False, None
    path = overlay_copy_path(ov["name"])
    try:
        write_overlay_copy(cfg, oid, path)
    except (OSError, ValueError) as e:
        log_once(f"Copie de l'overlay impossible ({path}) : {e}")
        return False, None
    # Sans Corbeille (clé USB, disque réseau, Corbeille désactivée), Windows détruirait la copie : elle reste là
    if recycle_bin_keeps(path.resolve()) and send_to_recycle_bin(path.resolve()):
        return True, None
    log_once(f"Copie de l'overlay gardée hors de la Corbeille : {path}")
    return True, path


def unique_profile_name(name: str, existing_files) -> str:
    # Nom libre pour un profil importé : « Nom », sinon « Nom (2) », « Nom (3) »...
    base = (name or "Import")[:PROFILE_NAME_MAX]
    taken = {f.casefold() for f in existing_files}
    cand, n = base, 2
    while (profile_file_for_name(cand) or "").casefold() in taken:
        suffix = f" ({n})"
        cand = base[:PROFILE_NAME_MAX - len(suffix)] + suffix   # le suffixe compte dans la longueur permise
        n += 1
    return cand


# Réglages généraux (cekoverlay_config.json) qu'on ne peut pas ouvrir : tenus par un autre programme
# (antivirus, sauvegarde, synchronisation, souvent à l'ouverture de session). Après une courte attente, l'appli
# continue avec des réglages gardés en mémoire (les derniers lus ou écrits, ou ceux par défaut au lancement) et
# n'écrit plus ce fichier jusqu'à sa fermeture : les vrais réglages ne sont jamais écrasés. Un fichier abîmé (il
# s'ouvre, mais son contenu est faux) est copié puis remplacé par les réglages par défaut : « reset ».
_GLOBAL_STATE = {"blocked": False, "reset": False, "memory": None}


def global_config_blocked() -> bool:
    return _GLOBAL_STATE["blocked"]


def global_config_reset() -> bool:
    return _GLOBAL_STATE["reset"]


def _remember_global(data: dict) -> None:
    _GLOBAL_STATE["memory"] = _deep_copy(data)


def _read_global_config() -> dict:
    if _GLOBAL_STATE["blocked"]:
        return _deep_copy(_GLOBAL_STATE["memory"] or {})
    if not CONFIG_PATH.exists():
        return {}
    _wait_for_files([CONFIG_PATH])
    try:
        with open(CONFIG_PATH, "rb") as f:
            raw = f.read()
    except OSError as e:
        _GLOBAL_STATE["blocked"] = True
        log_once(f"Réglages généraux tenus par un autre programme ({e}) : réglages en mémoire, fichier laissé intact "
                 f"jusqu'à la fermeture")
        return _deep_copy(_GLOBAL_STATE["memory"] or {})
    try:
        # Un fichier enregistré en ANSI par un éditeur lève UnicodeDecodeError (une ValueError), un JSON trop
        # imbriqué RecursionError : tous deux comptent comme un fichier abîmé
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("la racine du JSON n'est pas un objet")
    except (ValueError, RecursionError) as e:
        # Copie du fichier abîmé avant de repartir sur les valeurs par défaut,
        # sinon la prochaine sauvegarde l'écraserait.
        log_once(f"Erreur lecture config : {e}")
        _backup_file(CONFIG_PATH, "illisible")
        _GLOBAL_STATE["reset"] = True
        return {}
    _remember_global(data)
    return data


def _write_general(general: dict) -> None:
    # Toute écriture de cekoverlay_config.json passe par ici (jamais quand le fichier est tenu)
    _remember_global(general)
    if _GLOBAL_STATE["blocked"]:
        return
    _atomic_write_json(CONFIG_PATH, general)


def write_global_config(cfg: dict) -> None:
    try:
        _write_general(general_part(cfg))
        _note_save()
    except Exception as e:
        _note_save(str(e) or type(e).__name__)
        log_once(f"Erreur sauvegarde config : {e}")


def _path_locked(p: Path) -> bool:
    # Fichier présent mais qu'on ne peut pas ouvrir en ce moment (antivirus, sauvegarde, synchronisation qui le
    # tient, souvent à l'ouverture de session) ; un fichier abîmé, lui, s'ouvre
    try:
        if not p.is_file():
            return False
        with open(p, "rb") as f:
            f.read(1)
        return False
    except OSError:
        return True


def _profile_locked(fname: str) -> bool:
    return _path_locked(profile_path(fname))


def _wait_for_files(paths) -> None:
    # Laisse un peu de temps aux fichiers tenus un instant : jusqu'à LOAD_WAIT_TRIES essais (3 s au plus)
    for i in range(LOAD_WAIT_TRIES):
        if not any(_path_locked(p) for p in paths):
            return
        time.sleep(LOAD_WAIT_S * (i + 1))


def _wait_for_profiles(fnames) -> None:
    # Laisse un peu de temps aux profils tenus un instant
    _wait_for_files([profile_path(f) for f in fnames])


LOAD_WAIT_TRIES = 5
LOAD_WAIT_S = 0.2                           # 0,2 + 0,4 + 0,6 + 0,8 + 1 s : 3 s au plus
# Profil laissé intact faute d'avoir pu le lire au lancement : l'overlay part sur des réglages par défaut
# en mémoire, et ce profil n'est jamais réécrit avec eux (sinon le vrai profil serait écrasé)
_LOAD_BLOCKED = {"file": None}


def profile_load_blocked() -> str | None:
    return _LOAD_BLOCKED["file"]


def set_profile_load_blocked(fname: str | None) -> None:
    _LOAD_BLOCKED["file"] = fname


# Profil actif illisible au lancement (fichier abîmé, pas tenu) : l'overlay ouvre un autre profil, et le lancement
# le dit (sinon l'utilisateur ne verrait que d'autres réglages, sans savoir pourquoi)
_UNREADABLE_START = {"file": None}


def profile_unreadable_at_start() -> str | None:
    return _UNREADABLE_START["file"]


def _blocked_start(raw: dict, fname: str) -> dict:
    _LOAD_BLOCKED["file"] = fname
    why = "d'un autre format" if profile_wrong_format(fname) is not None else "illisible"
    log_once(f"Profil {why} au lancement ({fname}) : réglages par défaut en mémoire, profil laissé intact")
    full = _normalize_config(raw)
    full["active_profile"] = fname
    return full


def load_config() -> dict:
    # Config complète en mémoire = partie générale + profil actif
    raw = _read_global_config()
    _UNREADABLE_START["file"] = None
    on_disk = profile_files_on_disk()
    active = raw.get("active_profile") if isinstance(raw.get("active_profile"), str) else ""
    # Profils tenus un instant : on attend un peu au lieu de croire à une première utilisation (profil
    # par défaut créé et rendu actif) ou de se replier sans le dire sur un autre profil
    # Seul le profil actif est attendu (un autre profil tenu pour de bon ajouterait 3 s à chaque lancement
    # et à chaque changement de profil) ; tous les profils seulement si aucun n'est lisible
    _wait_for_profiles([active] if active in on_disk else on_disk)
    profiles = list_profiles()
    if on_disk and not profiles:
        _wait_for_profiles(on_disk)
        profiles = list_profiles()
    locked = [f for f in on_disk if _profile_locked(f)]
    if locked and (not profiles or active in locked):
        return _blocked_start(raw, active if active in locked else locked[0])
    # Profil d'un autre format : comme un profil tenu, jamais réécrit ; s'il n'y a que des profils d'un
    # autre format, aucun profil par défaut n'est créé à côté d'eux
    wrong = [f for f in on_disk if profile_wrong_format(f) is not None]
    if active in wrong or (wrong and not profiles):
        return _blocked_start(raw, active if active in wrong else wrong[0])

    if active in on_disk and active not in {p["file"] for p in profiles}:
        _UNREADABLE_START["file"] = active          # fichier abîmé : un autre profil est ouvert, on le dira
    if not profiles:
        # Première utilisation avec les profils : les réglages actuels deviennent le profil par défaut
        _LOAD_BLOCKED["file"] = None
        full = _normalize_config(raw)
        if not on_disk and "selected_sensors" not in raw:
            # Tout premier lancement : quelques capteurs de Windows déjà en favoris, montrés dans un bloc d'exemple
            full["selected_sensors"] = [{"key": k, "hw_name": n, "enabled": True} for k, n in FIRST_FAVORITES]
            full["blocks"] = clean_blocks([*default_blocks(), first_block(full["language"])],
                                          full["selected_sensors"])
        name = DEFAULT_PROFILE_NAMES.get(full["language"], "Default")
        fname = profile_file_for_name(name)
        if profile_path(fname).exists():
            _backup_file(profile_path(fname), "illisible")  # profil par défaut abîmé : on le garde
        # Profil neuf, construit sans relire le disque : le profil actif noté peut être le fichier abîmé, et sa
        # relecture lèverait ProfileUnreadable (l'appli ne démarrerait plus)
        prof = profile_part(dict(full, active_profile=""))
        try:
            write_profile(fname, prof, name, "", True)
        except Exception as e:
            log_once(f"Création du profil par défaut impossible : {e}")
        full["active_profile"] = fname
        adopt_profile_overlays(full, fname, prof)
        write_global_config(full)
        log_once(f"Profil par défaut créé : {fname}")
        return full

    by_file = {p["file"]: p for p in profiles}
    if active not in by_file:
        fallback = next((p for p in profiles if p["is_default"]), profiles[0])
        if active:
            log_once(f"Profil actif introuvable ({active}) : repli sur {fallback['file']}")
        active = fallback["file"]

    pdata = read_profile(active)
    if pdata is None:
        _wait_for_profiles([active])
        pdata = read_profile(active)
        if pdata is None:                           # lu à l'instant par list_profiles, illisible maintenant
            return _blocked_start(raw, active)
    _LOAD_BLOCKED["file"] = None
    pcfg = pdata["config"]
    # Le profil a ses overlays ; seul celui qui est affiché passe dans la config (et y est validé)
    overlays = clean_overlay_list(pcfg.get("overlays"))
    if not overlays:
        overlays = [{"id": new_overlay_id(set()), "name": default_overlay_name(raw.get("language"))}]
    ov = next((o for o in overlays if o["id"] == pcfg.get("active_overlay")), overlays[0])
    raw_win = raw.get("window") if isinstance(raw.get("window"), dict) else {}
    prof_win = ov.get("window") if isinstance(ov.get("window"), dict) else {}
    combined = {
        "language": raw.get("language"),
        "number_format": raw.get("number_format"),
        "date_format": raw.get("date_format"),
        "hour_format": raw.get("hour_format"),
        "active_profile": active,
        "settings_size": raw.get("settings_size"),
        "ui_state": raw.get("ui_state"),
        "sensors_filter": raw.get("sensors_filter"),
        "window": {
            **{k: raw_win[k] for k in GLOBAL_WINDOW_KEYS if k in raw_win},
            **{k: prof_win[k] for k in PROFILE_WINDOW_KEYS if k in prof_win},
        },
    }
    combined["selected_sensors"] = pcfg.get("selected_sensors")
    combined["schedule"] = pcfg.get("schedule")
    for section in OVERLAY_SECTIONS:
        combined[section] = ov.get(section)
    combined["active_overlay"] = ov["id"]
    full = _normalize_config(combined)
    adopt_profile_overlays(full, active, {"overlays": overlays, "active_overlay": ov["id"]})
    return full


# Témoin de lenteur : un enregistrement prend quelques millisecondes ; au-delà de SLOW_SAVE_MS (disque
# lent ou plein, antivirus, dossier synchronisé), une ligne dans le journal, une seule fois par lancement
SLOW_SAVE_MS = 200
_SLOW_SAVE_LOGGED = [False]


# Dernier enregistrement raté (disque plein, dossier protégé…) : l'overlay le montre dans son bandeau d'alerte
# jusqu'au premier enregistrement réussi ("" : tout est enregistré)
_SAVE_FAILED = [""]


def save_failed() -> str:
    return _SAVE_FAILED[0]


def _note_save(err: str = "") -> None:
    _SAVE_FAILED[0] = err[:200]


def save_config(cfg: dict) -> None:
    t0 = time.perf_counter()
    try:
        _save_config(cfg)
    finally:
        ms = (time.perf_counter() - t0) * 1000.0
        if ms > SLOW_SAVE_MS and not _SLOW_SAVE_LOGGED[0]:
            _SLOW_SAVE_LOGGED[0] = True
            log_once(f"Enregistrement des réglages lent : {ms:.0f} ms (au-delà de {SLOW_SAVE_MS} ms ; "
                     f"signalé une seule fois)")


def _save_config(cfg: dict) -> None:
    # Profil actif -> son fichier ; reste -> cekoverlay_config.json
    fname = cfg.get("active_profile")
    if _LOAD_BLOCKED["file"]:
        # Profil qu'on n'a pas pu lire au lancement : les réglages en mémoire sont des réglages par défaut,
        # aucun profil n'est écrit avec eux, quel que soit son nom (renommé entre-temps)
        write_global_config(cfg)
        return
    try:
        if not is_valid_profile_filename(fname):
            default = next((p for p in list_profiles() if p["is_default"]), None)
            fname = default["file"] if default else profile_file_for_name(
                DEFAULT_PROFILE_NAMES.get(cfg.get("language", "en"), "Default")
            )
            cfg["active_profile"] = fname
        general, profile_cfg = split_config(cfg)
        # La mémoire garde les overlays avant l'écriture : si le fichier est tenu, le prochain enregistrement
        # écrira tout (l'overlay qu'on quitte en changeant d'overlay n'est pas perdu)
        adopt_profile_overlays(cfg, fname, profile_cfg)
        existing = None
        path = profile_path(fname)
        stamp = _PROFILE_WRITTEN.get(fname.casefold())
        meta = _PROFILE_META.get(fname.casefold())
        if meta is not None and stamp is not None and stamp == _file_stamp(path):
            existing = meta         # fichier inchangé depuis le dernier enregistrement du profil : rien à relire
        elif path.exists():
            for i in range(SAVE_READ_TRIES):
                existing = read_profile(fname)
                if existing is not None or i == SAVE_READ_TRIES - 1:
                    break                                   # (pas d'attente après le dernier essai)
                time.sleep(REPLACE_WAIT_S * (i + 1))        # fichier tenu un instant : on réessaie
            if existing is None:
                existing = _PROFILE_META.get(fname.casefold())   # sinon : ce qu'on en savait
        stem = fname[len(PROFILE_PREFIX):-len(PROFILE_SUFFIX)]
        write_profile(
            fname, profile_cfg,
            (existing or {}).get("name") or stem,
            (existing or {}).get("note", ""),
            bool((existing or {}).get("is_default", False)),
            (existing or {}).get("created"),
        )
        _write_general(general)
        _note_save()
        note_images_in_use(profile_image_names(profile_cfg))
    except ProfileOverlaysFull:
        _note_save(f"{MAX_OVERLAYS} overlays")    # rien d'écrit : le bandeau d'alerte le dit jusqu'au prochain réussi
        log_once(f"Profil déjà à {MAX_OVERLAYS} overlays, overlay affiché introuvable ({fname}) : rien n'est écrit")
    except ProfileUnreadable:
        _note_save(fname)
        log_once(f"Profil illisible au moment de l'enregistrer ({fname}) : rien n'est écrit, nouvel essai au "
                 f"prochain enregistrement")
    except Exception as e:
        _note_save(str(e) or type(e).__name__)
        log_once(f"Erreur sauvegarde config : {e}")


# ---------------------------------------------------------------------------
# Démarrage automatique Windows : clé « Run » de l'utilisateur
# ---------------------------------------------------------------------------
# La clé Run ne demande aucun droit administrateur ; CEKOverlay paraît alors dans l'onglet
# Démarrage du Gestionnaire des tâches, où on peut le désactiver (clé StartupApproved : la case des réglages se
# montre alors décochée). Le délai est attendu par l'exe lui-même (« --delay N », voir app.py)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
RUN_VALUE = APP_NAME
DELAY_ARG = "--delay"


def autostart_command(delay_seconds: int) -> str:
    # Commande inscrite dans la clé Run : l'exe (ou pythonw et le lanceur, sans l'exe) et son délai
    clamped = max(AUTOSTART_DELAY_RANGE[0], min(AUTOSTART_DELAY_RANGE[1], int(delay_seconds)))
    if getattr(sys, "frozen", False):
        cmd = f'"{sys.executable}"'
    else:
        exe = Path(sys.executable)
        pyw = exe.with_name("pythonw.exe")         # pas de fenêtre console au démarrage
        cmd = f'"{pyw if pyw.exists() else exe}" "{get_app_dir() / "CEKOverlay.py"}"'
    return f"{cmd} {DELAY_ARG} {clamped}"


def _read_reg(key: str, name: str):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _delete_reg(key: str, name: str) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except FileNotFoundError:
        pass


def is_autostart_enabled() -> bool:
    if not _read_reg(RUN_KEY, RUN_VALUE):
        return False
    approved = _read_reg(APPROVED_KEY, RUN_VALUE)
    # Gestionnaire des tâches : premier octet pair = activé (02, 06), impair = désactivé (03…)
    return not (isinstance(approved, bytes) and approved[:1] and approved[0] & 1)


def _command_program(cmd: str) -> str:
    # Programme d'une commande de la clé Run : le premier élément, entre guillemets ou non
    cmd = (cmd or "").strip()
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        return cmd[1:end] if end > 0 else cmd[1:]
    return cmd.split(" ", 1)[0]


def autostart_needs_refresh(delay_seconds: int) -> bool:
    # Au lancement : commande à remettre à jour pour CET exe, seulement si elle lance déjà cet exe avec un autre
    # délai, ou si l'exe inscrit n'existe plus (exe déplacé) ; jamais pour une autre copie encore présente (version
    # essayée dans un autre dossier), ni depuis Python (sinon Windows démarrerait cette copie au lieu de l'exe de tous
    # les jours)
    cur = _read_reg(RUN_KEY, RUN_VALUE)
    if not cur or cur == autostart_command(delay_seconds) or not getattr(sys, "frozen", False):
        return False
    prog = _command_program(cur)
    if prog and os.path.normcase(os.path.abspath(prog)) == os.path.normcase(os.path.abspath(sys.executable)):
        return True                                     # même exe, seul le délai diffère
    try:
        return not prog or not Path(prog).is_file()     # exe inscrit disparu : celui-ci prend la relève
    except OSError:
        return False


def autostart_other_program() -> str | None:
    # Programme qu'inscrit le démarrage avec Windows quand c'est une AUTRE copie de CEKOverlay, encore
    # présente (exe de tous les jours vu d'une version essayée ailleurs, ou l'inverse) ; None sinon
    cur = _read_reg(RUN_KEY, RUN_VALUE)
    if not cur:
        return None
    prog = _command_program(cur)
    mine = _command_program(autostart_command(AUTOSTART_DELAY_RANGE[0]))
    try:
        if not prog or os.path.normcase(os.path.abspath(prog)) == os.path.normcase(os.path.abspath(mine)):
            return None
        return prog if Path(prog).is_file() else None
    except (OSError, ValueError):
        return None


def set_autostart(enabled: bool, delay_seconds: int = 5) -> None:
    if settings_read_only():
        return
    try:
        if enabled:
            cmd = autostart_command(delay_seconds)
            if _read_reg(RUN_KEY, RUN_VALUE) != cmd:
                with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                    winreg.SetValueEx(k, RUN_VALUE, 0, winreg.REG_SZ, cmd)
            # Coché dans les réglages : on le réactive aussi s'il avait été désactivé dans le Gestionnaire des tâches
            _delete_reg(APPROVED_KEY, RUN_VALUE)
        else:
            _delete_reg(RUN_KEY, RUN_VALUE)
            _delete_reg(APPROVED_KEY, RUN_VALUE)
    except OSError as e:
        log_once(f"Démarrage automatique : registre inaccessible ({e})")


def cleanup_unused_images(max_age_hours: float = 24.0) -> int:
    # Met à la Corbeille les images que cette copie de CEKOverlay connaît (importées ou utilisées un jour par ses
    # profils), que plus aucun de ses profils n'utilise, ni aucune autre copie encore présente (et vieilles de plus
    # de max_age_hours) : le dossier des images de %APPDATA% est commun à toutes les copies. En cas de doute
    # (profil ou fiche illisible, aucun profil) on ne retire rien.
    files = profile_files_on_disk()
    if not files:
        return 0
    used: set[str] = set()
    for fname in files:
        data = read_profile(fname)
        if data is None:
            return 0
        used |= profile_image_names(data["config"])        # tous ses overlays
    retire_vanished_records(send_to_recycle_bin)       # fiches des copies disparues depuis longtemps
    rec = update_image_record(used=used)
    others = other_installations_used()
    if rec is None or others is None:
        return 0
    candidates = set(rec["known"]) - used - others
    now = datetime.now().timestamp()
    removed: set[str] = set()
    for d in _image_dirs():
        for name in sorted(candidates):
            p = d / name
            try:
                if (BG_IMAGE_NAME_RE.fullmatch(name) and p.is_file()
                        and now - p.stat().st_mtime > max_age_hours * 3600 and recycle_bin_keeps(p.resolve())
                        and send_to_recycle_bin(p.resolve())):          # jamais supprimée pour de bon
                    removed.add(name)
            except OSError:
                continue
    if removed:
        update_image_record(forget=removed)
    return len(removed)
