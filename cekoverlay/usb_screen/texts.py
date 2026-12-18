# Textes de l'écran USB (anglais, français) et sa section de l'aide : ajoutés aux textes de l'appli à l'import, ils
# partent avec le dossier
from cekoverlay.texts import _T, HELP_TEXT

USB_TEXTS = {
    "usb_menu": ("USB screen (EXPERIMENTAL)", "Écran USB (EXPÉRIMENTAL)"),
    "usb_badge": ("EXPERIMENTAL", "EXPÉRIMENTAL"),
    "usb_warning": ("Feature on trial: it is not guaranteed to work with every screen. Screen planned: Turing / "
                    "TURZX 3.5″ (revision A, 480 × 320). Close the maker's software first.",
                    "Fonction en essai : son bon fonctionnement n'est pas garanti avec tous les écrans. Écran prévu : "
                    "Turing / TURZX 3,5″ (révision A, 480 × 320). Fermez d'abord le logiciel du fabricant."),
    "row_usb_screen": ("USB screen", "Écran USB"),
    "usb_send": ("Send to the USB screen", "Envoyer à l'écran USB"),
    "tip_usb_send": ("Checked: every second, the overlay chosen below is drawn and sent to the USB screen, at the same "
                     "time as the PC overlay. Unchecked: nothing is sent and the screen stays free for the maker's "
                     "software.",
                     "Cochée : chaque seconde, l'overlay choisi ci-dessous est dessiné et envoyé à l'écran USB, en même "
                     "temps que l'overlay du PC. Décochée : rien n'est envoyé et l'écran reste libre pour le logiciel du "
                     "fabricant."),
    "row_usb_port": ("Screen:", "Écran :"),
    "usb_port_auto": ("Found automatically", "Trouvé tout seul"),
    "usb_port_found": ("Turing 3.5″ on {port}", "Turing 3,5″ sur {port}"),
    "usb_port_sim": ("Simulator (tests)", "Simulateur (essais)"),
    "tip_usb_port": ("“Found automatically” looks for a Turing 3.5″ revision A plugged into this PC. A screen chosen "
                     "in the list receives images only while a Turing 3.5″ is found on its port (never another "
                     "device that took its number).",
                     "« Trouvé tout seul » cherche un Turing 3,5″ révision A branché sur ce PC. Un écran choisi dans "
                     "la liste ne reçoit d'images que tant qu'un Turing 3,5″ est trouvé sur son port (jamais un autre "
                     "appareil qui aurait pris son numéro)."),
    "row_usb_overlay": ("Overlay sent:", "Overlay envoyé :"),
    "tip_usb_overlay": ("Overlay shown on the USB screen (alarms on the USB screen change it).",
                        "Overlay montré sur l'écran USB (les alarmes « Sur : écran USB » le changent)."),
    "usb_overlay_none": ("No overlay for the USB screen yet: Overlay tab, Manage ▾, “New overlay for the USB "
                         "screen”.",
                         "Pas encore d'overlay pour l'écran USB : onglet Overlay, Gérer ▾, « Nouvel overlay pour "
                         "l'écran USB »."),
    "row_usb_flip": ("Orientation:", "Sens :"),
    "usb_flip_no": ("Upright", "À l'endroit"),
    "usb_flip_yes": ("Upside down (180°)", "À l'envers (180°)"),
    "row_usb_brightness": ("Brightness:", "Luminosité :"),
    "cb_usb_animations": ("Animated models move on the USB screen (not advised: many pixels to send)",
                          "Modèles animés en mouvement sur l'écran USB (déconseillé : beaucoup de pixels à envoyer)"),
    "row_usb_close": ("When closing:", "À la fermeture :"),
    "usb_close_message": ("Show “CEKOverlay closed”", "Afficher « CEKOverlay fermé »"),
    "usb_close_off": ("Turn the screen off", "Éteindre l'écran"),
    "row_usb_state": ("State:", "État :"),
    "row_usb_load": ("Load:", "Charge :"),
    "usb_load": ("{pc} % ({kb} KB per second; the screen draws about 165)",
                 "{pc} % ({kb} Ko par seconde ; l'écran en dessine environ 165)"),
    "tip_usb_load": ("Pixels sent each second compared with what the screen can draw. Above 100 %, it no longer "
                     "keeps up: fewer graphs or animations.",
                     "Pixels envoyés chaque seconde par rapport à ce que l'écran peut dessiner. Au-delà de 100 %, il "
                     "ne suit plus : moins de graphiques ou d'animations."),
    "row_usb_hotkey": ("Screen on / off:", "Écran allumé / éteint :"),
    "row_usb_next_hotkey": ("Next USB overlay:", "Overlay USB suivant :"),
    "usb_hotkey_ok": ("✓ Active: {keys}.", "✓ Actif : {keys}."),
    "hint_usb_hotkeys": ("The “Hide / show the overlay” and “Next overlay” shortcuts act on the PC screen only.",
                         "Les raccourcis « Masquer / afficher l'overlay » et « Overlay suivant » agissent sur l'écran "
                         "du PC seulement."),
    "usb_state_off": ("— Not sending", "— Envoi arrêté"),
    "usb_state_searching": ("… Looking for the screen", "… Recherche de l'écran"),
    "usb_state_busy": ("✕ Screen used by another program (the maker's software?): close it",
                       "✕ Écran occupé par un autre programme (logiciel du fabricant ?) : fermez-le"),
    "usb_state_connected": ("● Connected ({port})", "● Connecté ({port})"),
    "usb_state_screen_off": ("● Connected, screen off", "● Connecté, écran éteint"),
    "usb_state_no_overlay": ("● Connected, but no overlay for the USB screen yet",
                             "● Connecté, mais pas encore d'overlay pour l'écran USB"),
    "usb_state_frozen": ("✕ Screen frozen: unplug it and plug it back in", "✕ Écran figé : débranchez-le et "
                                                                           "rebranchez-le"),
    "usb_state_lost": ("✕ Link lost: new try…", "✕ Lien coupé : nouvel essai…"),
    "usb_state_missing": ("✕ This copy of CEKOverlay cannot open a USB screen (pyserial is missing)",
                          "✕ Cette copie de CEKOverlay ne peut pas ouvrir d'écran USB (pyserial manque)"),
    "usb_state_stopped": ("— Stopped", "— Arrêté"),
    "usb_no_overlay": ("No overlay for the USB screen yet. In the settings: Overlay tab, Manage ▾.",
                       "Pas encore d'overlay pour l'écran USB. Dans les réglages : onglet Overlay, Gérer ▾."),
    "usb_closed": ("CEKOverlay closed", "CEKOverlay fermé"),
    "usb_menu_screen_off": ("Turn the screen off", "Éteindre l'écran"),
    "usb_menu_screen_on": ("Turn the screen on", "Allumer l'écran"),
    "usb_menu_next": ("Next USB overlay", "Overlay USB suivant"),
    "usb_report_open": ("USB screen report…", "Rapport de l'écran USB…"),
    "tip_usb_report": ("Writes cekoverlay_rapport_usb.txt next to the settings (PC, COM ports, settings, sending steps "
                       "and measures) and opens its folder: send this file after a try with a real screen. Nothing "
                       "personal in it.",
                       "Écrit cekoverlay_rapport_usb.txt à côté des réglages (PC, ports COM, réglages, étapes de "
                       "l'envoi et mesures) et ouvre son dossier : ce fichier est à renvoyer après un essai sur un "
                       "vrai écran. Rien de personnel dedans."),
    "usb_report_failed": ("The report could not be written: {error}", "Le rapport n'a pas pu être écrit : {error}"),
    "usb_preview_open": ("USB screen preview…", "Aperçu de l'écran USB…"),
    "usb_preview_title": ("USB screen preview (EXPERIMENTAL)", "Aperçu de l'écran USB (EXPÉRIMENTAL)"),
    "usb_preview_note": ("What the USB screen shows, pixel for pixel, updated every second, even without a screen "
                         "plugged in. Gradients may show steps on the real screen (fewer colors).",
                         "Ce que montre l'écran USB, pixel pour pixel, mis à jour chaque seconde, même sans écran "
                         "branché. Sur le vrai écran, les dégradés peuvent faire des marches (moins de couleurs)."),
    "tip_usb_preview": ("Shows the overlay of the USB screen next to the PC overlay, even without a screen.",
                        "Montre l'overlay de l'écran USB à côté de celui du PC, même sans écran."),
    "tip_usb_menu_disabled": ("Close the settings first: they have their own copy of these settings.",
                              "Fermez d'abord les réglages : ils ont leur propre copie de ces réglages."),
    "usb_overlay_new_land": ("New overlay for the USB screen: landscape 480 × 320",
                             "Nouvel overlay pour l'écran USB : couché 480 × 320"),
    "usb_overlay_new_port": ("New overlay for the USB screen: portrait 320 × 480",
                             "Nouvel overlay pour l'écran USB : debout 320 × 480"),
    "tip_usb_overlay_new": ("EXPERIMENTAL. An overlay the size of the USB screen (fixed), with an opaque background "
                            "and without the Buttons block.",
                            "EXPÉRIMENTAL. Un overlay à la taille de l'écran USB (fixe), à fond opaque et sans bloc "
                            "Boutons."),
}

HELP_USB = {
    "en": """### USB screen (EXPERIMENTAL)
- **Experimental**: sending to a small USB screen is on trial; it is not guaranteed to work with every screen. Screen planned: Turing / TURZX 3.5″ (revision A, 480 × 320), seen by Windows as a COM port, nothing to install. Close the maker's software first: the screen cannot be used by two programs.
- **An overlay for the screen**: Overlay tab, *Manage ▾ → New overlay for the USB screen* (landscape 480 × 320 or portrait 320 × 480). Its size is the screen's and does not change; zoom the plan to work on it. In the lists it is marked *▭ USB*. One pixel of the overlay is one pixel of the screen; its background is drawn on black (the screen has no transparency).
- **Send to the USB screen** (USB screen tab): checked, every second the overlay chosen in *Overlay sent* is drawn and sent to the screen, at the same time as the PC overlay; unchecked, nothing is sent and the screen stays free for the maker's software.
- **Two overlays at once**: the PC shows its overlay, the USB screen shows its own, with the same sensors (read once for both). *Next overlay* and the PC alarms skip the USB overlays.
- **USB screen tab** (after *System*; it is not there when the folder of the USB screen is removed): sending on or off, screen (found automatically), overlay sent, direction, brightness, animations (off by default: an animation sends many pixels), what the screen shows when CEKOverlay closes, state, load, and two shortcuts of its own (screen on / off, next USB overlay).
- **Preview**: *USB screen preview…* (USB screen menu, or next to the state in the USB screen tab) shows the overlay of the USB screen, pixel for pixel, next to the PC overlay, even without a screen plugged in or sending on.
- **Report**: after a try with a real screen, *USB screen report…* (USB screen tab) writes *cekoverlay_rapport_usb.txt* next to the settings and opens its folder: the PC, the COM ports, the USB screen settings, the last sending steps and measures. Nothing personal in it; send this file (with a photo of the screen if something is wrong).
- **Load**: the pixels sent each second compared with what the screen can draw (about 165 KB/s). Above 100 % it no longer keeps up: fewer graphs or animations.
- **Schedule**: the *Screen* column chooses the PC or the USB screen; a USB alarm shows a USB overlay or turns the screen off.
- **Right-click menu and tray icon**: *USB screen (EXPERIMENTAL) ▸* gives the state, the USB overlays, screen on / off and the next USB overlay.
- **If the screen freezes**: CEKOverlay tries to unblock it; if it stays frozen, unplug it and plug it back in. Gradients may show steps: the screen has fewer colors than the PC.

---
""",
    "fr": """### Écran USB (EXPÉRIMENTAL)
- **Expérimental** : l'envoi à un petit écran USB est en essai ; son bon fonctionnement n'est pas garanti avec tous les écrans. Écran prévu : Turing / TURZX 3,5″ (révision A, 480 × 320), vu par Windows comme un port COM, rien à installer. Fermez d'abord le logiciel du fabricant : l'écran ne peut pas servir à deux programmes.
- **Un overlay pour l'écran** : onglet Overlay, *Gérer ▾ → Nouvel overlay pour l'écran USB* (couché 480 × 320 ou debout 320 × 480). Sa taille est celle de l'écran et ne change pas ; zoomez sur le plan pour y travailler. Dans les listes, il porte le repère *▭ USB*. Un pixel de l'overlay est un pixel de l'écran ; son fond est dessiné sur du noir (l'écran n'a pas de transparence).
- **Envoyer à l'écran USB** (onglet Écran USB) : cochée, chaque seconde l'overlay choisi dans *Overlay envoyé* est dessiné et envoyé à l'écran, en même temps que l'overlay du PC ; décochée, rien n'est envoyé et l'écran reste libre pour le logiciel du fabricant.
- **Deux overlays à la fois** : le PC montre son overlay, l'écran USB le sien, avec les mêmes capteurs (lus une seule fois pour les deux). *Overlay suivant* et les alarmes du PC passent les overlays de l'écran USB.
- **Onglet Écran USB** (après *Système* ; il n'est pas là quand le dossier de l'écran USB est retiré) : envoi coché ou non, écran (trouvé tout seul), overlay envoyé, sens, luminosité, animations (non cochées au départ : une animation envoie beaucoup de pixels), ce que montre l'écran à la fermeture de CEKOverlay, état, charge, et deux raccourcis à lui (écran allumé / éteint, overlay USB suivant).
- **Aperçu** : *Aperçu de l'écran USB…* (menu Écran USB, ou à côté de l'état dans l'onglet Écran USB) montre l'overlay de l'écran USB, pixel pour pixel, à côté de celui du PC, même sans écran branché ni envoi coché.
- **Rapport** : après un essai sur un vrai écran, *Rapport de l'écran USB…* (onglet Écran USB) écrit *cekoverlay_rapport_usb.txt* à côté des réglages et ouvre son dossier : le PC, les ports COM, les réglages de l'écran USB, les dernières étapes de l'envoi et ses mesures. Rien de personnel dedans ; ce fichier est à renvoyer (avec une photo de l'écran si quelque chose cloche).
- **Charge** : les pixels envoyés chaque seconde par rapport à ce que l'écran peut dessiner (environ 165 Ko/s). Au-delà de 100 %, il ne suit plus : moins de graphiques ou d'animations.
- **Programmation** : la colonne *Sur* choisit le PC ou l'écran USB ; une alarme de l'écran USB affiche un overlay de l'écran USB ou éteint l'écran.
- **Clic droit et icône près de l'horloge** : *Écran USB (EXPÉRIMENTAL) ▸* donne l'état, les overlays de l'écran USB, l'écran allumé / éteint et l'overlay USB suivant.
- **Si l'écran se fige** : CEKOverlay essaie de le débloquer ; s'il reste figé, débranchez-le et rebranchez-le. Les dégradés peuvent faire des marches : l'écran a moins de couleurs que le PC.

---
""",
}
_BEFORE = {"en": "\n## Files", "fr": "\n## Fichiers"}

for _k, _v in USB_TEXTS.items():
    if _k in _T and _T[_k] != _v:
        raise KeyError(f"texte de l'écran USB déjà pris : {_k}")
    _T[_k] = _v
for _lang, _section in HELP_USB.items():
    if _section not in HELP_TEXT[_lang]:
        _i = HELP_TEXT[_lang].index(_BEFORE[_lang])
        HELP_TEXT[_lang] = HELP_TEXT[_lang][:_i + 1] + _section + HELP_TEXT[_lang][_i + 1:]
