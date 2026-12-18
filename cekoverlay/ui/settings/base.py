# Constantes et fonctions communes à la fenêtre des réglages et à l'overlay

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication

# Nombre d'étapes gardées par « Défaire » dans le dialogue des réglages
HISTORY_MAX = 50
HISTORY_CLICK_MS = 150    # clics rapides sur Défaire / Refaire : un seul rétablissement à la fin


def settings_pos_on_screen(pos, w: int, h: int) -> bool:
    # La fenêtre des réglages posée en pos serait-elle visible ? Sa barre de titre doit être sur un écran
    # (au moins 120 px de large sur 30 px de haut), pour pouvoir encore la déplacer
    bar = QRect(int(pos.x()), int(pos.y()), max(1, int(w)), 30)
    for sc in QGuiApplication.screens():
        inter = sc.availableGeometry().intersected(bar)
        if inter.width() >= min(120, int(w)) and inter.height() >= 20:
            return True
    return False


BLOCKS_TAB_INDEX = 1    # position de l'onglet Overlay (blocs, plan, fenêtre et fond) dans la fenêtre de réglages
SCHEDULE_TAB_INDEX = 2  # position de l'onglet Programmation
PROFILES_TAB_INDEX = 3  # position de l'onglet Profils
SYSTEM_TAB_INDEX = 4    # position de l'onglet Système (sources de capteurs)
