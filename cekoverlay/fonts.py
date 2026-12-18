# Polices libres jointes à l'appli (dossier fonts, licences OFL 1.1 et Apache 2.0 à côté de chaque police) :
# chargées une fois au lancement, proposées en tête des listes de polices ; espacement des lettres.

import sys
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

from cekoverlay.paths import log_once

# Polices jointes : (famille, dossier dans fonts), dans l'ordre des listes de polices
EMBEDDED_FONTS = (
    ("Audiowide", "audiowide"), ("Chakra Petch", "chakrapetch"), ("Exo 2", "exo2"),
    ("Josefin Sans", "josefinsans"), ("Jost", "jost"), ("Limelight", "limelight"),
    ("Old Standard TT", "oldstandardtt"), ("Orbitron", "orbitron"), ("Rajdhani", "rajdhani"),
    ("Saira Condensed", "sairacondensed"), ("Saira Stencil One", "sairastencilone"),
    ("Share Tech Mono", "sharetechmono"), ("Special Elite", "specialelite"), ("Teko", "teko"), ("VT323", "vt323"),
)

_loaded: list[str] = []
# Autres noms que Windows donne aux mêmes fichiers (« Jost Light », « Saira ») : ils doublonneraient la liste
_aliases: set[str] = set()


def fonts_dir() -> Path:
    # Dans l'exe « onefile », les fichiers joints (--add-data) sont dépliés dans sys._MEIPASS
    base = getattr(sys, "_MEIPASS", None)
    return (Path(base) if base else Path(__file__).resolve().parent.parent) / "fonts"


def load_embedded_fonts() -> list[str]:
    # Une seule fois par lancement ; une police absente ou illisible est notée dans le journal et
    # simplement retirée de la liste (Windows prend alors une police proche)
    if _loaded:
        return list(_loaded)
    root = fonts_dir()
    for family, folder in EMBEDDED_FONTS:
        names = set()
        for path in sorted((root / folder).glob("*.ttf")):
            fid = QFontDatabase.addApplicationFont(str(path))
            if fid < 0:
                log_once(f"Police illisible : {path}")
                continue
            names.update(QFontDatabase.applicationFontFamilies(fid))
        if family in names:
            _loaded.append(family)
            _aliases.update(names - {family})
        else:
            log_once(f"Police introuvable : {family} ({root / folder})")
    return list(_loaded)


def embedded_families() -> list[str]:
    return list(_loaded)


def is_embedded_alias(name: str) -> bool:
    return name in _aliases


def trailing_spacing(font: QFont) -> int:
    # Espacement des lettres que Qt ajoute aussi après le dernier caractère : un texte aligné à droite (ou centré)
    # serait décalé d'autant ; une marge droite négative de cette valeur le remet contre le bord. Espacement négatif :
    # la dernière lettre dépasserait de la largeur du texte, la marge (positive) lui rend sa place
    if font.letterSpacingType() == QFont.AbsoluteSpacing and font.letterSpacing():
        return int(round(font.letterSpacing()))
    return 0


def styled_font(family: str, point_size: float, bold: bool = False, spacing: int = 0,
                italic: bool = False) -> QFont:
    # Police d'un texte de l'overlay : l'espacement des lettres est en % de la taille, il suit donc le zoom
    f = QFont(family)
    f.setPointSizeF(max(1.0, float(point_size)))
    f.setBold(bool(bold))
    f.setItalic(bool(italic))
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, float(point_size) * 96.0 / 72.0 * spacing / 100.0)
    return f
