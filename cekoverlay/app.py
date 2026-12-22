# Démarrage de l'appli : journal des erreurs, instance unique, main()

import hashlib
import os
import re
import sys
import time
import traceback

from PySide6.QtCore import QTimer, qInstallMessageHandler
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from cekoverlay.config import (
    AUTOSTART_DELAY_RANGE,
    DELAY_ARG,
    PROFILE_FORMAT,
    PROFILE_PREFIX,
    PROFILE_SUFFIX,
    _profile_locked,
    cleanup_unused_images,
    global_config_blocked,
    global_config_reset,
    profile_load_blocked,
    profile_unreadable_at_start,
    profile_wrong_format,
)
from cekoverlay.paths import CONFIG_PATH, LOG_PATH, log_once, trim_log
from cekoverlay.selftest import SELFTEST_ARG, log_size, run_selftest
from cekoverlay.texts import tr
from cekoverlay.ui.gc_safe import SafeGarbageCollector
from cekoverlay.ui.overlay import CEKOverlayWindow
from cekoverlay.ui.settings import SYSTEM_TAB_INDEX
from cekoverlay.ui.theme import app_tray_icon, apply_app_theme, tips_paused
from cekoverlay.ui.widgets import show_message
from cekoverlay.usb_optional import usb_hooks
from cekoverlay.version import APP_DISPLAY_NAME
from cekoverlay.winapi import claim_start_lock, set_app_user_model_id

# « CEKOverlay.exe --quit » ferme proprement l'overlay qui tourne : arrêté de force, un exe onefile
# laisse dans %TEMP% son dossier _MEI… (≈ 100 Mo) ; à utiliser avant de compiler ou de lancer les tests
QUIT_ARG = "--quit"
INSTANCE_SHOW = b"show"
INSTANCE_QUIT = b"quit"
INSTANCE_WAIT_MS = 2000         # attente de la réponse de l'instance qui tourne (elle coupe une fois le message lu)


USB_START_MS = 1000                     # l'écran USB démarre une fois l'overlay du PC affiché
# Messages de Qt qui ne disent rien de l'appli : profil de couleurs de l'écran (réglé dans Windows) que Qt ne sait pas
# lire, lu à la création de l'application ; l'affichage n'en dépend pas
QT_IGNORED = ("fromIccProfile:",)


def qt_message_kept(text: str) -> bool:
    # Message de Qt écrit dans le journal (les erreurs et diagnostics de l'appli)
    return bool(text) and not text.startswith(QT_IGNORED)


def _install_error_logging():
    # Sans console (exe / pythonw), les erreurs ne se voient nulle part : elles sont écrites dans cekoverlay.log
    def hook(exc_type, exc, tb):
        log_once("Exception non gérée :\n" + "".join(traceback.format_exception(exc_type, exc, tb)))
    sys.excepthook = hook

    def qt_handler(mode, context, message):
        text = str(message)
        if qt_message_kept(text):
            log_once(f"Qt : {text}")
    qInstallMessageHandler(qt_handler)


START_LOCK_WAIT_S = 20          # second lancement : attente de l'overlay du premier, au plus


def _instance_name() -> str:
    # Nom propre à l'utilisateur Windows : deux comptes peuvent chacun avoir leur overlay. La partie
    # lisible du nom (lettres latines) plus une courte empreinte du nom complet : deux noms non latins de même
    # longueur (« ____ ») ne se confondent pas
    raw = os.environ.get("USERNAME", "user")
    user = re.sub(r"[^A-Za-z0-9_-]", "_", raw)[:40]
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]
    return f"{APP_DISPLAY_NAME}_instance_{user}_{digest}"


def _delay_seconds(argv: list) -> int:
    # « --delay N » (démarrage avec Windows) : attendre N secondes avant d'ouvrir l'overlay, borné comme le réglage
    try:
        i = argv.index(DELAY_ARG)
        return max(0, min(AUTOSTART_DELAY_RANGE[1], int(argv[i + 1])))
    except (ValueError, IndexError):
        return 0


def _send_to_running_instance(message: bytes) -> bool:
    # Une instance tourne déjà : on lui envoie un message (se montrer, ou se fermer), et celle-ci s'arrête là
    sock = QLocalSocket()
    sock.connectToServer(_instance_name())
    if not sock.waitForConnected(400):
        return False
    sock.write(message)
    sock.flush()
    sock.waitForBytesWritten(400)
    # On attend que l'instance qui tourne coupe la liaison une fois le message lu : couper tout de suite peut
    # perdre le message (liaison fermée avant sa lecture)
    if sock.state() != QLocalSocket.UnconnectedState:
        sock.waitForDisconnected(INSTANCE_WAIT_MS)
    sock.abort()
    return True


def _activate_running_instance() -> bool:
    return _send_to_running_instance(INSTANCE_SHOW)


def _listen_for_other_instances(window) -> None:
    # Un 2e lancement de l'exe réaffiche cet overlay au lieu d'en ouvrir un second
    server = QLocalServer(window)
    QLocalServer.removeServer(_instance_name())      # nom resté pris après un arrêt brutal
    if not server.listen(_instance_name()):
        log_once(f"Instance unique : écoute impossible ({server.errorString()})")
        return

    def on_message(conn):
        data = bytes(conn.readAll().data())
        if not data:
            return
        conn.disconnectFromServer()              # message lu : l'autre lancement peut s'arrêter
        if INSTANCE_QUIT in data:
            window._quit_application()          # comme « Quitter » : réglages enregistrés, sources fermées
        else:
            window.show()
            window.raise_()
            window.activateWindow()

    def on_connection():
        conn = server.nextPendingConnection()
        if conn is None:
            return
        conn.disconnected.connect(conn.deleteLater)
        conn.readyRead.connect(lambda c=conn: on_message(c))
        if conn.bytesAvailable() > 0:            # message arrivé avant le branchement
            on_message(conn)
    server.newConnection.connect(on_connection)
    window._instance_server = server


def _cleanup_images():
    try:
        cleanup_unused_images()
    except Exception:
        log_once("Nettoyage des images :\n" + traceback.format_exc())


def main():
    # Démarrage avec Windows : l'exe attend lui-même son délai, puis vérifie seulement ensuite qu'un
    # overlay n'est pas déjà ouvert
    delay = _delay_seconds(sys.argv[1:])
    if delay:
        time.sleep(delay)
    _install_error_logging()
    trim_log()
    log_start = log_size()                      # l'auto-vérification compte aussi ce que Qt écrit à sa création
    set_app_user_model_id()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_tray_icon())          # logo dans la barre des tâches et les titres des fenêtres
    apply_app_theme(app)
    # Ménage de la mémoire de Python seulement entre deux événements de Qt, jamais au milieu d'une reconstruction
    app._cek_gc = SafeGarbageCollector(app)
    if SELFTEST_ARG in sys.argv[1:]:
        # Auto-vérification, sans passer par l'instance unique : un overlay qui tourne n'est pas touché
        sys.exit(run_selftest(app, log_start))
    if QUIT_ARG in sys.argv[1:]:
        _send_to_running_instance(INSTANCE_QUIT)      # aucune instance : rien à fermer
        return
    if _activate_running_instance():
        return
    if not claim_start_lock(_instance_name()):
        # Un autre lancement construit son overlay (on attend qu'il écoute, puis on le montre) ou un overlay est en
        # train de se fermer (son verrou part avec lui : ce lancement démarre alors le sien)
        deadline = time.monotonic() + START_LOCK_WAIT_S
        while True:
            if _activate_running_instance():
                return
            if claim_start_lock(_instance_name()):
                break
            if time.monotonic() >= deadline:
                return
            time.sleep(0.25)
    had_config = CONFIG_PATH.exists()
    try:
        with tips_paused():
            window = CEKOverlayWindow()
    except Exception:
        # L'exe n'a pas de console : sans ce message, il se fermerait sans rien montrer
        log_once("Démarrage impossible :\n" + traceback.format_exc())
        show_message(None, APP_DISPLAY_NAME, tr("msg_start_failed", path=str(LOG_PATH)))
        return
    # Aucun réglage encore, ou réglages généraux abîmés remis à zéro (sources remises à leur départ : Windows seule,
    # l'utilisateur doit le voir)
    first_launch = not had_config or global_config_reset()
    _listen_for_other_instances(window)
    app.aboutToQuit.connect(window._save_geometry)
    window.show()
    QTimer.singleShot(1500, _cleanup_images)    # le ménage des images relit tous les profils : après l'affichage
    if usb_hooks is not None:
        QTimer.singleShot(USB_START_MS, lambda: usb_hooks.start(window))   # écran USB : après l'affichage
    if first_launch:
        # Tout premier lancement : les réglages s'ouvrent sur l'onglet Système, où l'utilisateur coche
        # les sources de capteurs qu'il a (seule Windows est cochée d'office)
        QTimer.singleShot(800, lambda: open_first_settings(window))
    blocked = profile_load_blocked()
    if blocked and profile_wrong_format(blocked) is not None:
        # Profil d'un autre format : il n'est pas relu (il ne changera pas tout seul), on le dit
        name = blocked[len(PROFILE_PREFIX):-len(PROFILE_SUFFIX)]
        QTimer.singleShot(0, lambda: show_message(window, APP_DISPLAY_NAME, tr(
            "msg_profile_format", name=name, found=profile_wrong_format(blocked), want=PROFILE_FORMAT)))
    elif blocked:
        retry_blocked_profile(window, blocked)
    bad = profile_unreadable_at_start()
    if bad and not blocked:
        # Profil actif abîmé : un autre profil est ouvert, le fichier abîmé reste tel quel ; on le dit
        def stem(f: str) -> str:
            return f[len(PROFILE_PREFIX):-len(PROFILE_SUFFIX)]
        other = stem(window.config.get("active_profile") or "")
        QTimer.singleShot(0, lambda: show_message(window, APP_DISPLAY_NAME, tr(
            "msg_profile_unreadable", name=stem(bad), other=other, file=bad)))
    if global_config_blocked():
        # Réglages généraux tenus par un autre programme : réglages par défaut en mémoire, fichier intact
        QTimer.singleShot(1500, lambda: show_message(window, APP_DISPLAY_NAME, tr("msg_config_locked")))
    sys.exit(app.exec())


BLOCKED_RETRY_MS = 2000                 # profil tenu au lancement : relu toutes les 2 s…
BLOCKED_RETRY_TRIES = 15                # … pendant 30 s


def open_first_settings(window, tries: int = 0):
    # Premier lancement : réglages ouverts sur l'onglet Système. Si un profil est tenu au même moment,
    # on attend qu'il soit relu (ou la fin des essais) : sinon les réglages et le message du profil tenu s'ouvrent
    # l'un sur l'autre, et les réglages ouverts empêchent la relecture du profil
    if profile_load_blocked() and tries < BLOCKED_RETRY_TRIES:
        QTimer.singleShot(BLOCKED_RETRY_MS, lambda: open_first_settings(window, tries + 1))
        return
    window.open_settings(SYSTEM_TAB_INDEX)


def retry_blocked_profile(window, fname: str):
    # Profil tenu par un autre programme au lancement : relu tout seul dès qu'il se libère ;
    # le message n'est montré que s'il est encore tenu au premier essai. Pas de relecture pendant que les réglages
    # sont ouverts (ils ont leur copie des réglages) : le bouton « Activer » de l'onglet Profils le fait.
    timer = QTimer(window)
    timer.setInterval(BLOCKED_RETRY_MS)
    state = {"n": 0}
    name = fname[len(PROFILE_PREFIX):-len(PROFILE_SUFFIX)]

    def tick():
        state["n"] += 1
        if profile_load_blocked() != fname:
            timer.stop()                # déjà relu (bouton Activer), ou renommé
            return
        if window._settings_dialog is None and not _profile_locked(fname) and window.switch_profile(fname):
            timer.stop()
            log_once(f"Profil relu après sa libération : {fname}")
            return
        if state["n"] == 1:
            QTimer.singleShot(0, lambda: show_message(window, APP_DISPLAY_NAME, tr("msg_profile_locked", name=name)))
        if state["n"] >= BLOCKED_RETRY_TRIES:
            timer.stop()

    timer.timeout.connect(tick)
    timer.start()
    window._blocked_retry = timer       # gardé par la fenêtre (et visible des tests)
    return timer
