# Auto-vérification de l'appli (« CEKOverlay.exe --selftest ») : l'exe est compilé sans les parties de Qt et de
# Python qu'il n'utilise pas (CEKOverlay.spec) ; ces vérifications montrent qu'il a encore tout ce qu'il lui faut
# (images, polices, icône, sources, réglages, export, démarrage avec Windows, zoom des blocs). Le résultat est écrit à
# côté des réglages (cekoverlay_selftest.txt) ; les réglages eux-mêmes ne sont jamais écrits (set_settings_read_only :
# lancée à côté des vrais réglages, elle ne les change pas), rien n'est inscrit dans Windows et aucun overlay qui
# tourne n'est touché.

import hashlib
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QColor, QImage, QImageReader
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from cekoverlay.blocks import BLOCK_SHAPES, CLOCK_STYLES, GAUGE_STYLES, GRAPH_STYLES, LINEAR_STYLES, block_family
from cekoverlay.config import (
    DELAY_ARG,
    autostart_command,
    is_autostart_enabled,
    read_overlay_export,
    write_overlay_copy,
)
from cekoverlay.fonts import EMBEDDED_FONTS, load_embedded_fonts
from cekoverlay.paths import CONFIG_PATH, LOG_PATH, set_settings_read_only
from cekoverlay.ui.theme import app_tray_icon
from cekoverlay.usb_optional import usb_hooks
from cekoverlay.version import APP_DISPLAY_NAME, APP_VERSION

SELFTEST_ARG = "--selftest"
SELFTEST_PATH = CONFIG_PATH.with_name("cekoverlay_selftest.txt")
# Texte de « Zoom des blocs » quand il n'y a rien à vérifier (verifier_exe.ps1 le cherche)
ZOOM_NONE = "aucun bloc à zoom, rien à vérifier"
# Formats des images de fond qu'on peut choisir (et les icônes) ; ceux qu'on écrit pour les relire
IMAGE_FORMATS_READ = ("png", "jpg", "jpeg", "webp", "bmp", "gif", "ico")
IMAGE_FORMATS_WRITE = ("png", "jpg", "bmp", "webp", "ico")
SETTINGS_TABS = 6 + (usb_hooks is not None)     # « Écran USB » : avec son dossier seulement
# Lignes du journal qui font échouer « Journal sans erreur »
LOG_ERROR_MARKS = ("Traceback", "Exception non gérée", "  Qt : ", "lecture impossible", "Démarrage impossible",
                   "Error", "a échoué", "illisible")


def _pump(app, ms: int = 0):
    end = time.monotonic() + ms / 1000.0
    while True:
        app.processEvents()
        if time.monotonic() >= end:
            return
        time.sleep(0.01)


def _check_images() -> tuple[bool, str]:
    # Une image rouge écrite puis relue dans chaque format qu'on sait écrire
    bad = []
    for fmt in IMAGE_FORMATS_WRITE:
        img = QImage(16, 16, QImage.Format_RGB32)
        img.fill(QColor("#FF0000"))
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.WriteOnly)
        ok = img.save(buf, fmt.upper())
        buf.close()
        back = QImage.fromData(data, fmt.upper()) if ok else QImage()
        px = back.pixelColor(8, 8) if not back.isNull() else QColor()
        if not (ok and back.width() == 16 and px.red() > 200 and px.green() < 60):
            bad.append(fmt)
    return not bad, "écrites et relues : " + ", ".join(IMAGE_FORMATS_WRITE) + (f" ; en échec : {bad}" if bad else "")


def _check_lhm_reader() -> tuple[bool, str]:
    import urllib.error  # chargé ici seulement : l'appli l'importe dans le fil de LibreHardwareMonitor
    import urllib.request
    # Lecture HTTP de LibreHardwareMonitor : un port fermé doit donner une erreur de connexion, pas un module absent
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        opener.open("http://127.0.0.1:9/data.json", timeout=1).close()
        return True, "réponse reçue"
    except (urllib.error.URLError, OSError) as e:
        return True, f"lecteur prêt ({type(e).__name__})"


def _check_windows_counters() -> tuple[bool, str]:
    import time

    from cekoverlay.sources.windows import WindowsSource
    # Compteurs de performance de Windows (pdh.dll) lus deux fois : un pourcentage n'a de valeur qu'à la 2e mesure.
    # L'attente dépasse MIN_INTERVAL_S, sinon la 2e lecture rendrait la première, gardée en mémoire
    src = WindowsSource(background=False)
    try:
        src.read()
        time.sleep(WindowsSource.MIN_INTERVAL_S + 0.1)
        ok, data = src.read()
        return bool(ok and "win:cpu:total" in (data or {})), f"{len(data or {})} capteurs lus"
    finally:
        src.close()


def selftest_checks(app, window) -> list[tuple[str, bool, str]]:
    # Vérifications sur une fenêtre d'overlay déjà construite ; chacune rend (nom, réussie, détail)
    out = []

    def check(name, fn):
        try:
            ok, detail = fn()
        except Exception:
            ok, detail = False, traceback.format_exc().strip().splitlines()[-1]
        out.append((name, bool(ok), detail))

    def platform():
        return app.platformName() == "windows", app.platformName()

    def formats():
        have = {bytes(f).decode("ascii", "ignore").lower() for f in QImageReader.supportedImageFormats()}
        missing = [f for f in IMAGE_FORMATS_READ if f not in have]
        return not missing, "manquants : " + ", ".join(missing) if missing else ", ".join(IMAGE_FORMATS_READ)

    def fonts():
        got = load_embedded_fonts()
        return len(got) == len(EMBEDDED_FONTS), f"{len(got)} / {len(EMBEDDED_FONTS)}"

    def icon():
        tray = QSystemTrayIcon.isSystemTrayAvailable()
        return not app_tray_icon().isNull(), "zone de notification " + ("présente" if tray else "absente")

    def digest():
        # Empreinte connue de « abc » : hashlib marche sans la bibliothèque OpenSSL (retirée de l'exe)
        h = hashlib.sha1(b"abc").hexdigest()
        return h == "a9993e364706816aba3e25717850c26c9cd0d89d", h[:8]

    def settings():
        window.open_settings()
        _pump(app, 300)
        dlg = window._settings_dialog
        if dlg is None:
            return False, "réglages non ouverts"
        n = dlg.tabs.count()
        for i in range(n):
            dlg.tabs.setCurrentIndex(i)
            _pump(app, 50)
        dlg.close()
        _pump(app, 100)
        return n == SETTINGS_TABS, f"{n} onglets parcourus"

    def export():
        with tempfile.TemporaryDirectory(prefix="cek_selftest_") as tmp:
            dest = Path(tmp) / "essai.cekoverlay"
            write_overlay_copy(window.config, window.config.get("active_overlay", ""), dest, window.latest_sensors)
            data = read_overlay_export(dest)
        return isinstance(data.get("overlay"), dict), f"overlay « {data.get('name', '')} » écrit et relu"

    def instance():
        # Instance unique : un 2e lancement trouve le premier (serveur local de Qt) ou son verrou de Windows ;
        # essayé sous un nom à part, sans toucher à un overlay qui tourne
        from PySide6.QtNetwork import QLocalServer, QLocalSocket

        from cekoverlay.winapi import claim_start_lock
        name = f"{APP_DISPLAY_NAME}_selftest_{os.getpid()}"
        server = QLocalServer()
        got = []
        if not server.listen(name):
            return False, f"écoute impossible ({server.errorString()})"
        server.newConnection.connect(lambda: got.append(server.nextPendingConnection()))
        sock = QLocalSocket()
        sock.connectToServer(name)
        ok = sock.waitForConnected(1000)
        _pump(app, 100)
        sock.abort()
        server.close()
        lock = claim_start_lock(name) and not claim_start_lock(name)
        return ok and bool(got) and lock, "serveur trouvé, verrou pris" if ok and got and lock else "à revoir"

    def zoom():
        # Blocs qui suivent leur contenu : leur contenu tient dans leur place (mesures de Qt)
        a = [b for b in window.config.get("blocks") or [] if block_family(b) == "A" and b.get("pos")
             and b.get("enabled", True) and not b.get("locked")]     # verrouillé : gardé tel quel
        over = window.block_overflows()
        bad = [b.get("type") for b in a if b.get("id") in over]
        # Sans bloc à zoom (horloge, date, boutons, jauge, texte) il n'y a rien à vérifier : réussi, et dit tel quel
        # (verifier_exe.ps1, sur les profils de référence qui en ont toujours, refuse ce cas)
        if not a:
            return True, ZOOM_NONE
        return not bad, f"{len(a)} bloc(s) à zoom" + (f", à revoir : {', '.join(bad)}" if bad else "")

    def models():
        # Fenêtres « Choisir un modèle » : une vignette dessinée par modèle (jauge, graphique, jauge linéaire,
        # horloge, cadre)
        from cekoverlay.ui.models_window import ModelsWindow
        done = []
        lists = (("gauge", GAUGE_STYLES, "gauge_style_"), ("graph", GRAPH_STYLES, "graph_style_"),
                 ("linear", LINEAR_STYLES, "linear_style_"), ("clock", CLOCK_STYLES, "clock_style_"),
                 ("frame", BLOCK_SHAPES, "shape_"))
        for kind, codes, prefix in lists:
            win = ModelsWindow(None, kind, codes, prefix, {}, codes[0])
            ok = len(win.tiles) == len(codes) and all(not t._still.isNull() for t in win.tiles)
            win.close()
            _pump(app, 30)
            done.append(len(codes) if ok else 0)
        want = tuple(len(codes) for _k, codes, _p in lists)
        return tuple(done) == want, " + ".join(str(n) for n in done) + " vignettes"

    def qt_french():
        # Traduction française de Qt jointe à l'exe (choix d'une couleur, menu des champs, noms des touches)
        from PySide6.QtCore import QTranslator

        from cekoverlay.ui.theme import qt_translation_dirs
        found = [d for d in qt_translation_dirs() if QTranslator().load("qtbase_fr", d)]
        return bool(found), "qtbase_fr.qm lue" if found else "qtbase_fr.qm introuvable"

    def usb_screen():
        # Écran USB (EXPÉRIMENTAL) : pyserial joint à l'exe (ports, simulateur des essais), image tournée et
        # convertie pour l'écran, une commande écrite et relue par un lien en boucle (aucun vrai écran ouvert)
        import importlib

        from cekoverlay.usb_screen import frames, link, protocol
        if not link.available():
            return False, "pyserial manque"
        for name in ("serial.tools.list_ports", "serial.urlhandler.protocol_socket", "serial.urlhandler.protocol_loop"):
            importlib.import_module(name)
        img = QImage(480, 320, QImage.Format_RGB32)
        img.fill(QColor(255, 0, 0))
        frame = frames.panel_bytes(img, 90)
        # Le lien en boucle ne garde que 4 Ko (une écriture plus grosse attendrait un lecteur) : une commande courte
        ln = link.serial.serial_for_url("loop://", timeout=1, write_timeout=1)
        try:
            data = protocol.brightness(50)
            link.write(ln, data)
            back = ln.read(len(data))
        finally:
            ln.close()
        ok = len(frame) == 320 * 480 * 2 and frame[:2] == b"\x00\xf8" and back == data
        return ok, f"{len(link.find_screens())} écran(s) branché(s) ; image de {len(frame)} octets ; lien en boucle"

    def autostart():
        cmd = autostart_command(15)
        on = is_autostart_enabled()         # lu seulement : rien n'est inscrit
        exe_ok = (not getattr(sys, "frozen", False)) or cmd.startswith(f'"{sys.executable}"')
        state = "coché" if on else "non coché"
        return exe_ok and cmd.endswith(f"{DELAY_ARG} 15"), f"commande prête ; démarrage {state}"

    check("Qt sur Windows", platform)
    check("Formats d'image lus", formats)
    check("Images écrites et relues", _check_images)
    check("Polices jointes", fonts)
    check("Icône de l'appli", icon)
    check("Empreintes (hashlib)", digest)
    check("Lecteur de LibreHardwareMonitor", _check_lhm_reader)
    check("Compteurs de Windows", _check_windows_counters)
    check("Fenêtre des réglages", settings)
    check("Export et relecture d'un overlay", export)
    check("Instance unique", instance)
    check("Zoom des blocs", zoom)
    check("Vignettes des modèles", models)
    check("Traduction française de Qt", qt_french)
    check("Démarrage avec Windows", autostart)
    if usb_hooks is not None:
        check("Écran USB (EXPÉRIMENTAL)", usb_screen)
    return out


def log_size() -> int:
    # Taille du journal au lancement : ce qui s'y ajoute ensuite est lu par « Journal sans erreur »
    try:
        return LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
    except OSError:
        return 0


def run_selftest(app: QApplication, log_start: int) -> int:
    # Construit l'overlay, fait les vérifications, écrit le résultat ; 0 si tout est bon, 1 sinon
    from cekoverlay.ui.overlay import CEKOverlayWindow
    set_settings_read_only(True)
    results = []
    window = None
    try:
        window = CEKOverlayWindow()
        window.show()
        _pump(app, 1500)
        results.append(("Overlay construit et affiché", window.isVisible(), ""))
        results += selftest_checks(app, window)
    except Exception:
        results.append(("Overlay construit et affiché", False, traceback.format_exc().strip().splitlines()[-1]))
    finally:
        if window is not None:
            window.hide()
            _pump(app, 100)
    # Journal : aucune erreur ajoutée pendant la vérification (erreur de Python, avertissement de Qt sur une partie
    # manquante, source illisible)
    try:
        with open(LOG_PATH, "rb") as f:
            f.seek(log_start)
            new = f.read().decode("utf-8", "replace")
        errors = [ln for ln in new.splitlines() if any(m in ln for m in LOG_ERROR_MARKS)]
    except FileNotFoundError:
        errors = []                           # rien d'écrit : aucune erreur
    except OSError as e:
        errors = [f"journal illisible : {e}"]
    results.append(("Journal sans erreur", not errors, errors[0][:120] if errors else ""))
    lines = [f"{APP_DISPLAY_NAME} {APP_VERSION} — auto-vérification du {time.strftime('%Y-%m-%d %H:%M:%S')}",
             f"Exe compilé : {'oui' if getattr(sys, 'frozen', False) else 'non (Python)'}", ""]
    lines += [f"{'OK   ' if ok else 'ÉCHEC'} {name}" + (f" — {detail}" if detail else "")
              for name, ok, detail in results]
    failed = sum(1 for _n, ok, _d in results if not ok)
    lines += ["", f"{len(results) - failed}/{len(results)} réussies"]
    try:
        SELFTEST_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        return 1                              # résultat non écrit : vérification impossible à lire, donc ratée
    return 1 if failed else 0
