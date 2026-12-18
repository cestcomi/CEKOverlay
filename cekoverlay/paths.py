# Dossiers du programme et des réglages, journal des erreurs

import json
import os
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Chemins et configuration
# ---------------------------------------------------------------------------

APP_NAME = "CEKOverlay"


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent      # le dossier qui contient cekoverlay\


def appdata_dir() -> Path:
    # %APPDATA% (« …\AppData\Roaming ») ; sans la variable (rare), le même dossier sous le dossier personnel, jamais
    # un chemin relatif au dossier courant
    env = os.environ.get("APPDATA", "").strip()
    return Path(env) if env else Path.home() / "AppData" / "Roaming"


def _dir_is_writable(directory: Path) -> bool:
    # Fichier d'essai au nom unique, effacé par Windows lui-même à sa fermeture : deux lancements au même instant ne
    # se gênent pas, et un antivirus qui tient un instant le fichier ne fait pas croire le dossier protégé (les
    # réglages partiraient dans %APPDATA%). Protégé = impossible d'y créer un fichier
    try:
        with tempfile.TemporaryFile(dir=directory, prefix=".cekoverlay_essai_"):
            return True
    except OSError:
        return False


def _resolve_config_path(app_dir: Path | None = None, fallback_dir: Path | None = None) -> Path:
    # Dossier du programme si on peut y écrire, sinon %APPDATA%\CEKOverlay. Des réglages posés à côté de
    # l'exe dans un dossier protégé (Program Files) n'y restent pas (rien ne peut s'y enregistrer, pas même le
    # journal) : ils sont recopiés une fois dans %APPDATA%\CEKOverlay, qui sert ensuite
    app_dir = app_dir or get_app_dir()
    preferred = app_dir / "cekoverlay_config.json"
    if _dir_is_writable(app_dir):
        return preferred
    fallback_dir = fallback_dir or appdata_dir() / APP_NAME
    target = fallback_dir / "cekoverlay_config.json"
    try:
        fallback_dir.mkdir(parents=True, exist_ok=True)
        if preferred.exists() and not target.exists():
            for src in app_dir.glob("cekoverlay_*.json"):
                dst = fallback_dir / src.name
                if not dst.exists():
                    dst.write_bytes(src.read_bytes())
    except OSError:
        return preferred if preferred.exists() else target
    return target


CONFIG_PATH = _resolve_config_path()
LOG_PATH = CONFIG_PATH.with_name("cekoverlay.log")
LOG_MAX_BYTES = 512 * 1024      # au-delà, le journal est raccourci au démarrage (on garde la fin)


def trim_log() -> None:
    # Le journal ne grossit pas sans fin : au démarrage, s'il dépasse LOG_MAX_BYTES, on garde sa 2e moitié
    try:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > LOG_MAX_BYTES:
            data = LOG_PATH.read_bytes()[-(LOG_MAX_BYTES // 2):]
            cut = data.find(b"\n")
            LOG_PATH.write_bytes(data[cut + 1:] if cut >= 0 else data)
    except OSError:
        pass


_LOGGED_MESSAGES: set[str] = set()
LOGGED_MAX = 1000           # messages retenus au plus ; au-delà on repart de zéro (mémoire bornée)
LOG_TRIM_EVERY = 50         # le journal est aussi raccourci pendant que l'appli tourne
_LOG_WRITES = [0]
_LOG_LOCK = threading.Lock()    # les fils des sources écrivent aussi : une ligne à la fois, jamais pendant un trim_log


def log_once(message: str) -> None:
    # Affiche et écrit chaque message une seule fois (pas de spam chaque seconde)
    with _LOG_LOCK:
        if message in _LOGGED_MESSAGES:
            return
        if len(_LOGGED_MESSAGES) >= LOGGED_MAX:
            _LOGGED_MESSAGES.clear()
        _LOGGED_MESSAGES.add(message)
        print(message)
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}\n")
        except OSError:
            pass
        _LOG_WRITES[0] += 1
        if _LOG_WRITES[0] % LOG_TRIM_EVERY == 0:
            trim_log()


def _deep_copy(obj):
    return json.loads(json.dumps(obj))


# Lecture seule (auto-vérification de l'exe, lancée à côté des vrais réglages) : ni réglages, ni fiche des images,
# ni clé de démarrage de Windows ne sont écrits
_SETTINGS_READ_ONLY = [False]


def set_settings_read_only(on: bool) -> None:
    _SETTINGS_READ_ONLY[0] = bool(on)


def settings_read_only() -> bool:
    return _SETTINGS_READ_ONLY[0]
