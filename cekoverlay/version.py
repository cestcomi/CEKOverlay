# Nom, version et historique des versions de l'appli

# Modifiable avant compilation (le texte de l'aide est dans texts.py)
APP_DISPLAY_NAME = "CEKOverlay"
APP_VERSION = "1.0.1"
APP_AUTHOR = "Cestcomi"

# Historique : (version, date, {"en": "...", "fr": "..."}) - la plus récente en premier
VERSION_HISTORY_TITLE = {"en": "Version history", "fr": "Historique des versions"}
VERSION_HISTORY = [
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
