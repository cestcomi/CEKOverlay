# Fenêtre des réglages (un fichier par onglet). Ce que le reste du programme utilise :
from cekoverlay.ui.settings.base import (
    BLOCKS_TAB_INDEX,
    HISTORY_MAX,
    PROFILES_TAB_INDEX,
    SYSTEM_TAB_INDEX,
    settings_pos_on_screen,
)

# La fenêtre des réglages n'est chargée qu'au premier usage (≈ 0,1 s de moins au lancement ; l'overlay la charge
# d'avance une fois dessiné)


def __getattr__(name):
    if name == "SettingsDialog":
        from cekoverlay.ui.settings.dialog import SettingsDialog
        return SettingsDialog
    raise AttributeError(name)


__all__ = ["BLOCKS_TAB_INDEX", "HISTORY_MAX", "PROFILES_TAB_INDEX", "SYSTEM_TAB_INDEX", "settings_pos_on_screen"]
