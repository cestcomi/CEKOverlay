# Nom, version et historique des versions de l'appli

# Modifiable avant compilation (le texte de l'aide est dans texts.py)
APP_DISPLAY_NAME = "CEKOverlay"
APP_VERSION = "1.0.2"
APP_AUTHOR = "Cestcomi"

# Historique : (version, date, {"en": "...", "fr": "..."}) - la plus récente en premier
VERSION_HISTORY_TITLE = {"en": "Version history", "fr": "Historique des versions"}
VERSION_HISTORY = [
    (
        "1.0.2",
        "2026-12-22",
        {
            "en": "The very first time, the overlay opens at the right size (it stayed a narrow strip). A first start "
                  "shows the buttons, the clock, the date and an example block of Windows sensors. Thresholds work "
                  "both ways (warning above critical: the lower the value, the worse) (Build 295).",
            "fr": "La toute première fois, l'overlay s'ouvre à la bonne taille (il restait une bande étroite). Un "
                  "premier lancement montre les boutons, l'horloge, la date et un bloc d'exemple de capteurs de "
                  "Windows. Seuils dans les deux sens (avertissement au-dessus du critique : plus la valeur descend, "
                  "plus c'est grave) (Build 295).",
        },
    ),
    (
        "1.0.1",
        "2026-12-19",
        {
            "en": "The overlay frame goes down to 32 px (the frame can be tightened around a clock). Smooth W × H "
                  "fields (Build 293).",
            "fr": "Le cadre de l'overlay descend jusqu'à 32 px (on peut le resserrer autour d'une horloge). Champs "
                  "L × H fluides (Build 293).",
        },
    ),
    (
        "1.0.0",
        "2026-12-18",
        {
            "en": "Public release (Build 291).",
            "fr": "Version publique (Build 291).",
        },
    ),
]
