# Compilation de CEKOverlay.exe (« pyinstaller --noconfirm CEKOverlay.spec ») : un seul exe (onefile), sans console,
# avec les polices jointes (fonts\) et l'icône, mais sans les parties de Qt et de Python que l'appli n'utilise pas
# (3D et OpenGL, QML, clavier virtuel, PDF, SVG, connexions chiffrées, traductions de Qt sauf le français,
# formats d'image rares) :
# l'exe est deux fois plus léger et s'ouvre plus vite. Pour remettre une partie : retirer sa ligne ci-dessous, puis
# recompiler et lancer « dist\CEKOverlay.exe --selftest » (l'exe se vérifie lui-même).
import os
import re
import runpy

from PyInstaller.utils.win32 import versioninfo as vi

ROOT = SPECPATH  # noqa: F821 (donné par PyInstaller : le dossier de ce fichier)

# Fichiers laissés de côté (nom en minuscules)
EXCLUDED_FILES = {
    "opengl32sw.dll",                                       # OpenGL dessiné par le processeur
    "qt6quick.dll", "qt6qml.dll", "qt6qmlmeta.dll", "qt6qmlmodels.dll", "qt6qmlworkerscript.dll",   # QML
    "qt6virtualkeyboard.dll",                               # clavier virtuel
    "qt6pdf.dll", "qt6svg.dll", "qt6opengl.dll",            # PDF, SVG, OpenGL
    "libcrypto-3.dll", "libcrypto-3-x64.dll", "libssl-3.dll", "libssl-3-x64.dll",   # OpenSSL (HTTPS)
    "_ssl.pyd", "_hashlib.pyd",                             # hashlib prend alors sa version intégrée
    "qdirect2d.dll", "qminimal.dll", "qoffscreen.dll",      # autres affichages que Windows
    "qicns.dll", "qpdf.dll", "qsvg.dll", "qtga.dll", "qtiff.dll", "qwbmp.dll", "qsvgicon.dll",  # formats rares
}
# Dossiers laissés de côté (chemin dans l'exe, en minuscules)
EXCLUDED_DIRS = (
    "pyside6/translations/",                                # traductions de Qt (sauf le français, KEPT_FILES)
    "pyside6/plugins/tls/",                                 # connexions chiffrées
    "pyside6/plugins/networkinformation/",
    "pyside6/plugins/platforminputcontexts/",               # clavier virtuel (il tirerait QML)
    "pyside6/plugins/generic/",                             # écrans tactiles
    "pyside6/plugins/iconengines/",                         # icônes SVG
)
# Modules de Python et de PySide6 jamais importés
EXCLUDED_MODULES = ["ssl", "_ssl", "_hashlib", "tkinter", "unittest", "pydoc", "PySide6.QtQuick", "PySide6.QtQml",
                    "PySide6.QtOpenGL", "PySide6.QtPdf", "PySide6.QtSvg"]


# Gardés malgré tout : la traduction française de Qt (choix d'une couleur, menu des champs, noms des touches)
KEPT_FILES = ("pyside6/translations/qtbase_fr.qm",)


def keep(entry):
    dest = entry[0].replace("\\", "/").lower()
    if dest in KEPT_FILES:
        return True
    return os.path.basename(dest) not in EXCLUDED_FILES and not dest.startswith(EXCLUDED_DIRS)


# Écran USB (EXPÉRIMENTAL) : pyserial ouvre ses liens par leur nom (« socket:// » pour le simulateur, « loop:// »
# pour l'auto-vérification) ; ces modules ne sont importés qu'à l'usage, la compilation ne les voit pas seule
HIDDEN_IMPORTS = ["serial.tools.list_ports", "serial.tools.list_ports_windows", "serial.urlhandler.protocol_socket",
                  "serial.urlhandler.protocol_loop", "cekoverlay.usb_screen.output",
                  "cekoverlay.usb_screen.settings_page"]

a = Analysis([os.path.join(ROOT, "CEKOverlay.py")], pathex=[ROOT],  # noqa: F821
             datas=[(os.path.join(ROOT, "fonts"), "fonts")], hiddenimports=HIDDEN_IMPORTS, excludes=EXCLUDED_MODULES,
             noarchive=False)
a.binaries = [e for e in a.binaries if keep(e)]
a.datas = [e for e in a.datas if keep(e)]
# Infos de version de l'exe (Propriétés > Détails ; nom montré par le Gestionnaire des tâches) : un exe qui dit
# son nom, son auteur et sa version paraît moins suspect à Windows et aux antivirus. Tirées de version.py et du
# numéro de build de l'en-tête du lanceur, pour ne rien écrire deux fois.
VERSION = runpy.run_path(os.path.join(ROOT, "cekoverlay", "version.py"))
with open(os.path.join(ROOT, "CEKOverlay.py"), encoding="utf-8") as f:
    BUILD = int(re.search(r"\(Build (\d+)\)", f.read()).group(1))
NUMBERS = tuple(int(n) for n in VERSION["APP_VERSION"].split(".")) + (BUILD,)
TEXT_VERSION = f'{VERSION["APP_VERSION"]} (Build {BUILD:03d})'
YEAR = VERSION["VERSION_HISTORY"][0][1][:4]
NAME, AUTHOR = VERSION["APP_DISPLAY_NAME"], VERSION["APP_AUTHOR"]
VERSION_INFO = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=NUMBERS, prodvers=NUMBERS),
    kids=[vi.StringFileInfo([vi.StringTable("040904B0", [
              vi.StringStruct("CompanyName", AUTHOR), vi.StringStruct("FileDescription", NAME),
              vi.StringStruct("FileVersion", TEXT_VERSION), vi.StringStruct("InternalName", NAME),
              vi.StringStruct("LegalCopyright", f"© {YEAR} {AUTHOR}"),
              vi.StringStruct("OriginalFilename", f"{NAME}.exe"), vi.StringStruct("ProductName", NAME),
              vi.StringStruct("ProductVersion", TEXT_VERSION)])]),
          vi.VarFileInfo([vi.VarStruct("Translation", [0x0409, 1200])])])

pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="CEKOverlay", debug=False, strip=False, upx=False,  # noqa: F821
          runtime_tmpdir=None, console=False, icon=os.path.join(ROOT, "Logos", "CEKOverlay.ico"),
          version=VERSION_INFO)
