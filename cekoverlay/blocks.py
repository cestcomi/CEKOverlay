# Blocs de l'overlay : types, styles, réglages des jauges, graphiques et jauges linéaires

import hashlib
import math
import re
import secrets
import unicodedata

from cekoverlay.backgrounds import BG_FITS, BG_IMAGE_NAME_RE, BG_LAYER_POS_RANGE, BG_POS_RANGE, BG_ZOOM_RANGE
from cekoverlay.paths import log_once
from cekoverlay.plan import (
    BLOCK_LAYERS,
    BLOCK_ZOOM_RANGE,
    PLAN_FRAME_MARGIN,
    PLAN_MAX,
    PLAN_TARGET_MAX,
    PLAN_TARGET_MIN,
    clean_pos,
    default_layer,
)
from cekoverlay.sources.base import is_sensor_key
from cekoverlay.texts import clean_value_decimals, format_value, tr, translate_unit

# Blocs : chaque bloc a sa place sur le plan (pos = [x, y, largeur, hauteur] en cases, au pixel près).
# Boutons (roue crantée, cadenas, profil) / horloge / date / une jauge / capteurs
# « image » : bloc image (son image est l'image de fond de son style ; sans image, il garde une place libre ou sert
# de panneau décoratif) ; « text » : texte libre
BLOCK_TYPES = ("buttons", "clock", "date", "gauge", "graph", "linear", "sensors", "text", "image")
# Boutons, horloge et date : un seul de chaque par overlay (deux montreraient les mêmes icônes, la même heure) ;
# ils s'ajoutent, se masquent et se suppriment comme les autres blocs
SINGLE_BLOCK_TYPES = ("buttons", "clock", "date")
# « Dupliquer » : pas les boutons, l'horloge ni la date (un seul de chaque)
DUPLICABLE_BLOCK_TYPES = tuple(t for t in BLOCK_TYPES if t not in SINGLE_BLOCK_TYPES)
# Limite commune : 24 blocs au plus de chaque type qu'on peut ajouter (au-delà, la fenêtre des réglages
# et l'overlay ralentissent sans rien apporter) ; un profil qui en a plus ne garde que les 24 premiers
MAX_BLOCKS_PER_TYPE = 24
BLOCK_ALIGNS = ("left", "center", "right")       # alignement du contenu des blocs horloge et date
# Bloc Boutons masqué : les 3 icônes peuvent apparaître au survol de la souris, dans un coin, par-dessus l'overlay
BUTTON_CORNERS = ("top_left", "top_right", "bottom_left", "bottom_right")
# Petit symbole devant chaque bloc dans la liste à gauche du plan (onglet Overlay)
BLOCK_ICONS = {"buttons": "⚙", "clock": "◷", "date": "▦", "gauge": "◔", "graph": "↗", "linear": "▭", "sensors": "☰",
               "text": "T", "image": "▣"}
BLOCK_SPACER = "__spacer__"                      # ligne vide à l'intérieur d'un bloc de capteurs
BLOCK_TITLE_MAX = 40
BLOCK_NO_TITLE = "----------"                    # affiché (grisé) pour les blocs sans titre
# Blocs de capteurs : lignes groupées (nom, valeur, unité en colonnes alignées) à gauche, au centre ou à droite du
# bloc, ou étalées (nom à gauche, valeur contre le bord droit)
BLOCK_ROWS = ("left", "center", "right", "spread")
# Position verticale des lignes d'un bloc de capteurs dans sa hauteur (« spread » : réparties sur toute la hauteur)
SENSOR_VALIGNS = ("top", "middle", "bottom", "spread")
# Jauge pas encore mesurable (sans capteur) : posée sur le plan à cette taille (pixels à 100 %)
GAUGE_NATURAL_SIZE = (130, 140)

# ---------------------------------------------------------------------------
# Affichage d'un capteur placé : « display » d'un placement (block["items"][i]) ou d'une jauge, d'un
# graphique, d'une jauge linéaire (block[type]). Seules les valeurs choisies sont gardées ; absentes : le nom du
# favori (sinon celui de la source), décimales Auto, nom et unité montrés. Un nom n'est jamais vide : pour le cacher,
# show_name = False.
# ---------------------------------------------------------------------------

# Un nom tapé par l'utilisateur (nom personnalisé d'un favori, nom dans un bloc, profil, overlay) : court, pour tenir
# dans un bloc de l'overlay comme dans les menus
CUSTOM_NAME_MAX = 30
DISPLAY_NAME_MAX = CUSTOM_NAME_MAX


# Icônes au trait qu'un titre de bloc ou un capteur peut porter (dessinées par ui\icons.py)
ICON_KEYS = ("cpu", "gpu", "ram", "disk", "network", "fan", "temp", "power", "fps", "freq", "board", "drop",
             "clock", "volt")


def clean_display(raw) -> dict:
    d = {}
    if not isinstance(raw, dict):
        return d
    name = raw.get("name")
    if isinstance(name, str) and name.strip():
        d["name"] = name.strip()[:DISPLAY_NAME_MAX]
    dec = raw.get("decimals")
    if dec is not None and not isinstance(dec, bool) and clean_value_decimals(dec) is not None:
        d["decimals"] = clean_value_decimals(dec)
    for k in ("show_name", "show_unit"):
        if raw.get(k) is False:
            d[k] = False
    if raw.get("icon") in ICON_KEYS:
        d["icon"] = raw["icon"]
    # Alerte : au-delà de l'avertissement, la ligne clignote ; au-delà du critique, elle clignote en rouge
    if raw.get("alert") is True:
        d["alert"] = True
    for k in ("warn", "crit"):
        v = raw.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            try:
                f = float(v)            # un entier trop grand pour un réel lève OverflowError
            except OverflowError:
                continue
            if math.isfinite(f):
                d[k] = f
    return d


# Champs de l'alerte d'un placement (gardés par « Revenir au favori ») et seuils d'origine
ALERT_DEFAULTS = {"warn": 70.0, "crit": 90.0}


def thresholds_fall(warn, crit) -> bool:
    # Sens des seuils, donné par leur ordre : avertissement sous le critique (70 → 90 : température, charge), plus
    # haut = pire ; avertissement au-dessus (50 → 30 : durée de vie d'un SSD, espace libre), plus bas = pire
    return float(warn) > float(crit)


def threshold_level(value: float, warn, crit) -> str:
    # Niveau d'une valeur selon ses deux seuils, dans leur sens : "ok", "warn" ou "crit"
    w, c = float(warn), float(crit)
    if thresholds_fall(w, c):
        return "crit" if value <= c else ("warn" if value <= w else "ok")
    return "crit" if value >= c else ("warn" if value >= w else "ok")


def threshold_spans(warn, crit, lo: float, hi: float) -> tuple:
    # Zones avertissement et critique sur une échelle lo → hi, dans le sens des seuils : ((de, à), (de, à)) en
    # valeurs (les dessins les ramènent à l'échelle)
    w, c = float(warn), float(crit)
    if thresholds_fall(w, c):
        return (c, w), (lo, c)
    return (w, c), (c, hi)


def sensor_level(disp: dict, value):
    # Niveau d'un capteur placé selon ses deux seuils : "ok", "warn" ou "crit" ; None sans alerte
    if not disp.get("alert") or isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return threshold_level(value, disp.get("warn", ALERT_DEFAULTS["warn"]), disp.get("crit", ALERT_DEFAULTS["crit"]))


def resolve_display(placement, favorite, reading, lang=None) -> dict:
    # Ce que montre un capteur placé : une seule règle pour l'overlay, le plan et les réglages.
    # placement : placement d'un bloc de capteurs ou réglages d'une jauge (« key », « display », « hw_name ») ;
    # favorite : son entrée de selected_sensors ; reading : sa lecture (None si la source se tait) ;
    # lang : langue de l'unité (None = la langue choisie)
    p, f, r = placement or {}, favorite or {}, reading or {}
    disp = clean_display(p.get("display"))
    key = p.get("key") or ""
    source = r.get("name") or f.get("hw_name") or p.get("hw_name") or ("" if is_slot_key(key) else key)
    fav = f.get("custom_name").strip() if isinstance(f.get("custom_name"), str) else ""
    value = r.get("value")
    dec = disp.get("decimals")
    return {
        "name": disp.get("name") or fav or source,
        "default_name": fav or source,          # nom montré quand le bloc n'en donne pas
        "unit": translate_unit(r.get("unit") or "", lang),
        "decimals": dec,
        "value_text": format_value(value, dec) if isinstance(value, (int, float)) else "",
        "show_name": disp.get("show_name", True),
        "show_unit": disp.get("show_unit", True),
        "icon": disp.get("icon", ""),
    }


def item_keys(b: dict) -> list:
    # Clés des placements d'un bloc de capteurs, dans l'ordre (BLOCK_SPACER pour une ligne vide)
    return [it.get("key") for it in (b or {}).get("items") or [] if isinstance(it, dict)]


def find_item(b: dict, key: str):
    # Placement d'un capteur dans un bloc (None s'il n'y est pas)
    return next((it for it in (b or {}).get("items") or [] if isinstance(it, dict) and it.get("key") == key), None)


def item_style(b: dict, key: str):
    # Style propre d'un capteur dans ce bloc (None : il suit le style par défaut)
    it = find_item(b, key)
    return it.get("style") if it else None


# ---------------------------------------------------------------------------
# Emplacements : une place prévue pour un capteur, encore vide (overlays tout faits, favori retiré). Dans un bloc de
# capteurs, un placement dont la clé commence par SLOT_PREFIX ; une jauge, un graphique ou une jauge linéaire sans
# capteur en est un aussi. Son étiquette est son nom dans le bloc (display["name"]) : il la garde une fois rempli ;
# son genre (« slot » : {"kind"}) donne l'unité attendue et range les suggestions. Sur l'overlay, il n'affiche rien.
# ---------------------------------------------------------------------------

SLOT_PREFIX = "slot:"
SLOT_KINDS = ("temp", "usage", "clock", "power", "volt", "fan", "fps", "memory", "rate", "other")
SLOT_KIND_UNITS = {"temp": "°C", "usage": "%", "clock": "MHz", "power": "W", "volt": "V", "fan": "RPM", "fps": "FPS",
                   "memory": "MB", "rate": "MB/s", "other": ""}
_SLOT_UNIT_KINDS = {"°c": "temp", "°f": "temp", "%": "usage", "mhz": "clock", "ghz": "clock", "w": "power",
                    "v": "volt", "mv": "volt", "rpm": "fan", "fps": "fps", "kb": "memory", "mb": "memory",
                    "gb": "memory", "tb": "memory"}


def is_slot_key(key) -> bool:
    return isinstance(key, str) and key.startswith(SLOT_PREFIX) and 0 < len(key) - len(SLOT_PREFIX) <= 16


def new_slot_key(taken=()) -> str:
    while True:
        key = SLOT_PREFIX + secrets.token_hex(4)
        if key not in taken:
            return key


def slot_key_for(key: str) -> str:
    # Emplacement laissé par un favori retiré : toujours la même clé pour le même capteur (le nettoyage peut repasser)
    return SLOT_PREFIX + hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]


def clean_slot(raw) -> dict:
    # {"kind": genre} ; genre inconnu ou « other » : rien (aucune unité attendue)
    kind = raw.get("kind") if isinstance(raw, dict) else None
    return {"kind": kind} if kind in SLOT_KINDS and kind != "other" else {}


def slot_kind(placement) -> str:
    return (clean_slot((placement or {}).get("slot")) or {"kind": "other"})["kind"]


def slot_kind_for_unit(unit: str) -> str:
    u = (unit or "").strip().lower().replace(" ", "")
    if "/s" in u or u.endswith("bps"):
        return "rate"
    return _SLOT_UNIT_KINDS.get(u, "other")


def slot_from_placement(it: dict, slot_key: str, label: str = "", kind: str = "other") -> dict:
    # Le placement d'un capteur devient un emplacement : son style et son affichage restent, son nom devient
    # l'étiquette
    ni = {"key": slot_key}
    s = clean_slot({"kind": kind})
    if s:
        ni["slot"] = s
    if isinstance(it.get("style"), dict):
        ni["style"] = clean_sensor_style(it["style"])
    d = clean_display(it.get("display"))
    if label and not d.get("name"):
        d = clean_display(dict(d, name=label))
    if d:
        ni["display"] = d
    return ni


def block_slots(b: dict) -> int:
    # Emplacements à remplir d'un bloc
    t = (b or {}).get("type")
    if t == "sensors":
        return sum(1 for k in item_keys(b) if is_slot_key(k))
    if t in ("gauge", "graph", "linear"):
        return 0 if ((b.get(t) or {}).get("key")) else 1
    return 0


def _keep_panel_slot(g: dict, raw) -> dict:
    # Jauge sans capteur (emplacement) : son genre est gardé tant qu'aucun capteur n'est choisi
    g.pop("slot", None)
    if not g["key"] and isinstance(raw, dict):
        s = clean_slot(raw.get("slot"))
        if s:
            g["slot"] = s
    return g

# ---------------------------------------------------------------------------
# Jauges : réglages d'une jauge (capteur, modèle, couleurs, seuils...) ; chaque jauge est un bloc.
# ---------------------------------------------------------------------------


GAUGE_SIZE_MIN = 25                          # % du diamètre plein : plancher d'une jauge trop haute pour son bloc
GAUGE_MAX_DIAMETER = 240                     # px pour un zoom de 100 %
GAUGE_NATURAL_WIDTH = 150                    # largeur naturelle d'un bloc jauge (px à 100 %) pour le mesurer en cases
GAUGE_MIN_DIAMETER = 36
_GAUGE_COLOR_RE = re.compile(r"#[0-9A-Fa-f]{6}")
_GAUGE_COLOR_FIELDS = ("color", "title_color", "value_color")
PANEL_TITLE_COLOR = "#E6EDF7"      # couleur par défaut du titre d'une jauge, d'un graphique, d'une jauge linéaire
HW_NAME_MAX = 120                  # nom d'un capteur lu à la source, gardé dans un favori ou un bloc
_GAUGE_NUM_FIELDS = ("min", "max", "warn", "crit")
# Modèles de jauge : arc de 270° (d'origine), demi-cercle, anneau complet, compteur à aiguille,
# barre horizontale, chiffre seul (avec le minimum et le maximum vus depuis le lancement), cadran plein (lunette,
# fond de couleur, graduations chiffrées, aiguille), éventail (lames qui s'allument de gauche à droite), pinceau
# (arc peint), niveau (cercle qui se remplit), ruban (échelle qui défile)
# Modèles à deux capteurs : deux aiguilles, anneaux concentriques, face à face, haut et bas, aiguille et compteur,
# niveau et anneau, aiguilles croisées (le second capteur : key2, sa couleur color_b, son échelle)
GAUGE_DUO_STYLES = ("duo_needles", "duo_rings", "duo_face", "duo_updown", "duo_counter", "duo_level", "duo_cross")
# Modèles dessinés (ui\gauge_models.py) : chacun pose sa couleur et sa 2e couleur quand on le choisit
GAUGE_MODEL_STYLES = ("neon_tube", "reactor", "altimeter", "glitch", "equalizer", "turbine", "armor", "power_reserve",
                      "crt", "circuit")
GAUGE_MODEL_COLORS = {"neon_tube": ("#FF2BD6", "#00E5FF"), "reactor": ("#00E5FF", "#5BC8FF"),
                      "altimeter": ("#FFFFFF", ""), "glitch": ("#FCEE0A", "#00E5FF"),
                      "equalizer": ("#FF2BD6", "#00E5FF"), "turbine": ("#00E5FF", ""), "armor": ("#9DB36B", "#FF3B30"),
                      "power_reserve": ("#D4AF37", ""), "crt": ("#FFB000", ""), "circuit": ("#00FF9C", "")}
GAUGE_STYLES = ("arc", "half", "ring", "needle", "bar", "digital", "dial", "fan", "brush", "liquid",
                "tape") + GAUGE_MODEL_STYLES + GAUGE_DUO_STYLES
GAUGE_DUO_COLOR = "#F59E0B"         # couleur du second capteur par défaut
GAUGE_RING_STYLES = ("arc", "half", "ring", "bar", "brush")          # épaisseur de l'anneau ou de la barre
GAUGE_GRADIENT_STYLES = ("arc", "half", "ring", "bar", "fan")        # dégradé de la couleur
GAUGE_DIAL_STYLES = ("dial", "altimeter", "power_reserve")           # cadran (couleur, chiffres)
# Épaisseur de l'anneau ou de la barre : facteur appliqué au trait d'origine
GAUGE_THICKNESS = {"thin": 0.55, "normal": 1.0, "thick": 1.6}
# Hauteur du dessin (sans le titre), en fraction de la largeur de la jauge
GAUGE_BODY_RATIO = {"arc": 1.0, "ring": 1.0, "half": 0.70, "needle": 0.72, "bar": 0.40, "digital": 0.62, "dial": 1.0,
                    "fan": 0.74, "brush": 1.0, "liquid": 1.0, "tape": 0.52, "duo_needles": 0.75, "duo_rings": 1.0,
                    "duo_face": 1.0, "duo_updown": 1.0, "duo_counter": 0.75, "duo_level": 1.0, "duo_cross": 0.85}
GAUGE_TITLE_POSITIONS = ("above", "below", "inset")   # au-dessus / sous la jauge / dans le cadre du bloc


def _default_gauge_item(color: str) -> dict:
    return {
        "key": "", "hw_name": "", "display": {},
        "color": color, "title_color": PANEL_TITLE_COLOR, "value_color": "#FFFFFF",
        "min": 0.0, "max": 100.0, "thresh": False, "warn": 70.0, "crit": 90.0,
        "style": "arc", "title_pos": "below",
        # Échelle automatique et affichage des bornes, comme pour les graphiques et les jauges linéaires
        "auto_range": False, "show_bounds": False,
        # Anneau en segments, graduations, dégradé vers color2 (vide = uni), épaisseur ; cadran plein : couleur du
        # fond, zones orange et rouge ; icône devant le titre (ICON_KEYS, vide = aucune)
        "segments": False, "ticks": False, "color2": "", "thickness": "normal", "face_color": "#161A22",
        "red_zone": True, "title_icon": "",
    }


def _clean_sensor_fields(g: dict, default: dict):
    # Commun aux jauges, graphiques et jauges linéaires : capteur, affichage, couleurs, bornes (max au-dessus de min)
    g["key"] = g["key"] if is_sensor_key(g["key"]) else ""     # clé sans source connue : aucun capteur
    g["hw_name"] = g["hw_name"][:HW_NAME_MAX] if isinstance(g["hw_name"], str) else ""
    g["display"] = clean_display(g["display"])
    for k in _GAUGE_COLOR_FIELDS:
        if not (isinstance(g[k], str) and _GAUGE_COLOR_RE.fullmatch(g[k])):
            g[k] = default[k]
    for k in _GAUGE_NUM_FIELDS:
        try:
            v = float(g[k])
        except (TypeError, ValueError, OverflowError):
            v = default[k]
        g[k] = v if math.isfinite(v) else default[k]
    if g["max"] <= g["min"]:
        g["max"] = g["min"] + 1.0


def _clean_gauge_item(raw, default: dict) -> dict:
    it = dict(default)
    if isinstance(raw, dict):
        it.update({k: raw[k] for k in default if k in raw})
    it["thresh"] = bool(it["thresh"])
    if it["style"] not in GAUGE_STYLES:
        it["style"] = "arc"
    it["auto_range"] = bool(it["auto_range"])
    it["show_bounds"] = bool(it["show_bounds"])
    for k in ("segments", "ticks", "red_zone"):
        it[k] = bool(it[k])
    if not isinstance(it["thickness"], str) or it["thickness"] not in GAUGE_THICKNESS:
        it["thickness"] = "normal"
    if not (isinstance(it["color2"], str) and _GAUGE_COLOR_RE.fullmatch(it["color2"])):
        it["color2"] = ""
    if not (isinstance(it["face_color"], str) and _GAUGE_COLOR_RE.fullmatch(it["face_color"])):
        it["face_color"] = default["face_color"]
    if it["title_icon"] not in ICON_KEYS:
        it["title_icon"] = ""
    if it["title_pos"] not in GAUGE_TITLE_POSITIONS:
        it["title_pos"] = "below"
    _clean_sensor_fields(it, default)
    return it


# Chaque jauge est un bloc : ses réglages (capteur, titre, couleurs, min/max, seuils)
# sont dans block["gauge"].
GAUGE_PALETTE = ("#FF0000", "#00FF00", "#3B82F6", "#F59E0B", "#A855F7", "#14B8A6", "#EC4899", "#EAB308")


def default_gauge_settings(color: str = "#FF0000") -> dict:
    return _default_gauge_item(color)


def clean_gauge_settings(raw, color: str = "#FF0000") -> dict:
    default = _default_gauge_item(color)
    it = _clean_gauge_item(raw, default)
    _clean_second_sensor(it, raw, GAUGE_DUO_STYLES)
    _clean_unit_colors(it, raw)
    return _keep_panel_slot(it, raw)


def _clean_unit_colors(it: dict, raw):
    # Couleur des unités d'une jauge, d'un graphique ou d'une jauge linéaire, pour chaque capteur (vide : la couleur
    # d'unité du style par défaut des capteurs, ou celle du modèle dessiné)
    raw = raw if isinstance(raw, dict) else {}
    for k in ("unit_color", "unit_color2"):
        v = raw.get(k)
        it[k] = v if isinstance(v, str) and _GAUGE_COLOR_RE.fullmatch(v) else ""


def _clean_second_sensor(it: dict, raw, duo_styles: tuple):
    # Second capteur d'une jauge, d'un graphique ou d'une jauge linéaire : seulement pour un modèle à deux capteurs
    # (un autre modèle l'oublie). Sa couleur, et son échelle (par défaut celle du capteur 1)
    raw = raw if isinstance(raw, dict) else {}
    key2 = raw.get("key2")
    duo = it["style"] in duo_styles
    it["key2"] = key2 if duo and is_sensor_key(key2) else ""
    name2 = raw.get("hw_name2")
    it["hw_name2"] = name2[:HW_NAME_MAX] if it["key2"] and isinstance(name2, str) else ""
    c2 = raw.get("color_b")
    it["color_b"] = c2 if isinstance(c2, str) and _GAUGE_COLOR_RE.fullmatch(c2) else GAUGE_DUO_COLOR
    # Titre du bloc, indépendant du nom du capteur 1 (vide : pas de titre)
    t = raw.get("title_text")
    it["title_text"] = t.strip()[:DISPLAY_NAME_MAX] if duo and isinstance(t, str) else ""
    # Son nom, son unité et ses décimales, comme le capteur 1 ; couleur de ses chiffres (vide : blanc)
    d2 = clean_display(raw.get("display2"))
    it["display2"] = {k: d2[k] for k in ("name", "decimals", "show_unit") if k in d2}
    v2 = raw.get("value_color2")
    it["value_color2"] = v2 if isinstance(v2, str) and _GAUGE_COLOR_RE.fullmatch(v2) else ""
    it["same_scale"] = bool(raw.get("same_scale", True))
    it["auto_range2"] = bool(raw.get("auto_range2", True))
    for k, dv in (("min2", 0.0), ("max2", 100.0)):
        try:
            v = float(raw.get(k, dv))
        except (TypeError, ValueError, OverflowError):
            v = dv
        it[k] = v if math.isfinite(v) else dv


# ---------------------------------------------------------------------------
# Graphiques : la courbe d'un capteur dans le temps ; chaque graphique est un bloc (block["graph"]).
# Les sources de capteurs ne gardent pas d'historique : il commence au lancement de l'overlay (GRAPH_HISTORY).
# ---------------------------------------------------------------------------

# Modèles : ligne, aire (remplie, translucide), barres, escalier, minimal (sans grille, valeur à droite),
# seuils (couleur selon le seuil : normal, orange, rouge, et les lignes des seuils)
# Modèles à deux capteurs : deux courbes (même échelle), deux échelles (à gauche et à droite), miroir (l'un vers le
# haut, l'autre vers le bas), aires empilées (le total au sommet), écart (la zone entre les courbes), nuage de points
GRAPH_DUO_STYLES = ("duo_lines", "duo_scales", "duo_mirror", "duo_stack", "duo_gap", "duo_scatter")
GRAPH_SHARED_SCALE_STYLES = ("duo_stack", "duo_gap")   # une seule échelle pour les deux capteurs (somme, écart)
# Graphiques dessinés (ui\graph_models.py) : chacun pose sa couleur et sa 2e couleur (vide = il n'en a pas)
GRAPH_MODEL_STYLES = ("neon", "oscilloscope", "monitor", "polar_radar", "equalizer", "mirror", "terminal", "hud_tape",
                      "tactical", "hologram", "constellation", "candles", "relief", "comet", "variometer")
GRAPH_MODEL_COLORS = {"neon": ("#FF2BD6", ""), "oscilloscope": ("#39FF88", ""), "monitor": ("#3DFFCF", ""),
                      "polar_radar": ("#39FF88", ""), "equalizer": ("#39FF88", "#FF2BD6"), "mirror": ("#00E5FF", ""),
                      "terminal": ("#39FF88", ""), "hud_tape": ("#39FF88", ""), "tactical": ("#FFB000", ""),
                      "hologram": ("#5BC8FF", ""), "constellation": ("#9FC2FF", ""), "candles": ("#26A69A", "#EF5350"),
                      "relief": ("#5BC8FF", ""), "comet": ("#5BC8FF", ""), "variometer": ("#39FF88", "#FFB000")}
GRAPH_STYLES = ("line", "area", "bars", "step", "minimal", "thresholds") + GRAPH_MODEL_STYLES + GRAPH_DUO_STYLES
GRAPH_DURATIONS = (30, 60, 120, 300, 600)        # durée affichée, en secondes
GRAPH_HISTORY_S = max(GRAPH_DURATIONS)           # historique gardé par capteur (secondes)


def models_in_order(codes, prefix: str) -> list:
    # Ordre des listes de modèles : alphabétique sur le nom affiché (sans tenir compte des accents ni des
    # majuscules), les modèles à deux capteurs à la fin
    def key(code: str):
        name = unicodedata.normalize("NFD", tr(prefix + code).casefold())
        return code.startswith("duo_"), "".join(ch for ch in name if not unicodedata.combining(ch))
    return sorted(codes, key=key)


GRAPH_PALETTE = ("#4EA8DE", "#22C55E", "#F59E0B", "#A855F7", "#14B8A6", "#EC4899", "#EAB308", "#EF4444")
GRAPH_NATURAL_SIZE = (220, 90)                   # taille naturelle d'un bloc graphique (px à 100 %)
_GRAPH_BOOL_FIELDS = ("auto_range", "thresh", "grid", "show_value", "show_bounds", "marker")
# Titre d'un graphique ou d'une jauge linéaire : en tête du dessin, ou dans le cadre du bloc
PANEL_TITLE_POSITIONS = ("above", "inset")


def default_graph_settings(color: str = "#4EA8DE") -> dict:
    return {
        "key": "", "hw_name": "", "display": {},
        "color": color, "title_color": PANEL_TITLE_COLOR, "value_color": "#FFFFFF",
        "auto_range": True, "min": 0.0, "max": 100.0, "thresh": False, "warn": 70.0, "crit": 90.0,
        "style": "line", "duration": 60, "grid": True, "show_value": True, "title_pos": "above",
        "show_bounds": True,       # bas et haut de l'échelle écrits à gauche (indépendants de la grille)
        "title_icon": "",
        "marker": False, "marker_value": 80.0,     # repère : trait tireté à cette valeur
        "color2": "",                              # 2e couleur d'un graphique dessiné (vide = celle du modèle)
    }


def clean_graph_settings(raw, color: str = "#4EA8DE") -> dict:
    default = default_graph_settings(color)
    g = dict(default)
    if isinstance(raw, dict):
        g.update({k: raw[k] for k in default if k in raw})
    for k in _GRAPH_BOOL_FIELDS:
        g[k] = bool(g[k])
    if g["title_pos"] not in PANEL_TITLE_POSITIONS:
        g["title_pos"] = "above"
    if g["style"] not in GRAPH_STYLES:
        g["style"] = "line"
    if g["title_icon"] not in ICON_KEYS:
        g["title_icon"] = ""
    try:
        dur = int(g["duration"])
    except (TypeError, ValueError, OverflowError):
        dur = 60
    g["duration"] = dur if dur in GRAPH_DURATIONS else 60
    _clean_sensor_fields(g, default)
    try:
        mv = float(g["marker_value"])
    except (TypeError, ValueError, OverflowError):
        mv = default["marker_value"]
    g["marker_value"] = mv if math.isfinite(mv) else default["marker_value"]
    if not (isinstance(g["color2"], str) and _GAUGE_COLOR_RE.fullmatch(g["color2"])):
        g["color2"] = ""
    # (le modèle « Seuils » colore selon les seuils sans toucher à la case « Couleur selon seuil » : voir graph_color)
    _clean_second_sensor(g, raw, GRAPH_DUO_STYLES)
    _clean_unit_colors(g, raw)
    return _keep_panel_slot(g, raw)


# ---------------------------------------------------------------------------
# Jauges linéaires : une barre droite, horizontale ou verticale ; chaque jauge linéaire est un bloc
# (block["linear"]). « Couleur selon seuil » n'est jamais cochée d'office (aucun modèle ne la force).
# ---------------------------------------------------------------------------

# Modèles : barre pleine, segments (LED), dégradé (votre couleur, puis orange, puis rouge), thermomètre,
# règle (graduations et curseur), fine + repère (trait fin et point sur la valeur)
# Modèles à deux capteurs : barres jumelles, barres en miroir (depuis le centre), barre et repère, barre dans la barre,
# thermomètres jumeaux (toujours dessinés à l'horizontale, côte à côte pour les thermomètres)
LINEAR_DUO_STYLES = ("duo_twin", "duo_mirror", "duo_marker", "duo_inner", "duo_thermos")
LINEAR_STYLES = ("bar", "segments", "gradient", "thermo", "ruler", "slim") + LINEAR_DUO_STYLES
LINEAR_ORIENTATIONS = ("horizontal", "vertical")
LINEAR_PALETTE = GRAPH_PALETTE
# Taille naturelle (px à 100 %) selon l'orientation
LINEAR_NATURAL_SIZE = {"horizontal": (200, 64), "vertical": (84, 170)}
_LINEAR_BOOL_FIELDS = ("thresh", "show_value", "show_bounds", "auto_range")


def default_linear_settings(color: str = "#4EA8DE") -> dict:
    return {
        "key": "", "hw_name": "", "display": {},
        "color": color, "title_color": PANEL_TITLE_COLOR, "value_color": "#FFFFFF",
        "min": 0.0, "max": 100.0, "auto_range": False, "thresh": False, "warn": 70.0, "crit": 90.0,
        "style": "bar", "orientation": "horizontal", "title_pos": "above", "show_value": True,
        "show_bounds": True, "title_icon": "",
    }


def clean_linear_settings(raw, color: str = "#4EA8DE") -> dict:
    default = default_linear_settings(color)
    g = dict(default)
    if isinstance(raw, dict):
        g.update({k: raw[k] for k in default if k in raw})
    for k in _LINEAR_BOOL_FIELDS:
        g[k] = bool(g[k])
    if g["title_pos"] not in PANEL_TITLE_POSITIONS:
        g["title_pos"] = "above"
    if g["style"] not in LINEAR_STYLES:
        g["style"] = "bar"
    if g["title_icon"] not in ICON_KEYS:
        g["title_icon"] = ""
    if g["orientation"] not in LINEAR_ORIENTATIONS:
        g["orientation"] = "horizontal"
    _clean_sensor_fields(g, default)
    _clean_second_sensor(g, raw, LINEAR_DUO_STYLES)
    _clean_unit_colors(g, raw)
    return _keep_panel_slot(g, raw)


# Nombre de blocs au plus, par type (boutons, horloge et date : un seul chacun)
BLOCK_LIMITS = {**{t: MAX_BLOCKS_PER_TYPE for t in ("sensors", "gauge", "graph", "linear", "text", "image")},
                **{t: 1 for t in SINGLE_BLOCK_TYPES}}
# Blocs de texte (block["text"]) : texte libre sur plusieurs lignes, police (vide = celle des capteurs), taille en
# points à 100 % (elle suit le zoom du bloc), gras / italique, couleur, alignement horizontal et
# vertical, retour à la ligne automatique
TEXT_MAX_CHARS = 2000
TEXT_SIZE_RANGE = (6, 200)
TEXT_ALIGNS = ("left", "center", "right")
TEXT_VALIGNS = ("top", "middle", "bottom")
TEXT_DEFAULT_COLOR = "#E6EDF7"

# Espacement des lettres, en % de la taille du texte (il suit donc le zoom du bloc)
LETTER_SPACING_RANGE = (-10, 50)


def clean_spacing(raw, default: int = 0) -> int:
    try:
        return max(LETTER_SPACING_RANGE[0], min(LETTER_SPACING_RANGE[1], int(raw)))
    except (TypeError, ValueError, OverflowError):
        return default


def default_text_settings(text: str = "") -> dict:
    return {"text": text, "font_family": "", "font_size": 12, "bold": False, "letter_spacing": 0,
            "italic": False, "color": TEXT_DEFAULT_COLOR, "align": "left", "valign": "top", "wrap": True,
            "user_height": False, "rotate": False, "flip": False}


def clean_text_settings(raw) -> dict:
    t = default_text_settings()
    if not isinstance(raw, dict):
        return t
    if isinstance(raw.get("text"), str):
        t["text"] = raw["text"].replace("\r\n", "\n").replace("\r", "\n")[:TEXT_MAX_CHARS]
    if isinstance(raw.get("font_family"), str):
        t["font_family"] = raw["font_family"].strip()[:100]
    try:
        t["font_size"] = max(TEXT_SIZE_RANGE[0], min(TEXT_SIZE_RANGE[1], int(raw.get("font_size", t["font_size"]))))
    except (TypeError, ValueError, OverflowError):
        pass
    t["letter_spacing"] = clean_spacing(raw.get("letter_spacing"), t["letter_spacing"])
    for k in ("bold", "italic", "wrap", "user_height", "rotate", "flip"):
        if k in raw:
            t[k] = bool(raw[k])
    if isinstance(raw.get("color"), str) and _COLOR_RE.fullmatch(raw["color"]):
        t["color"] = raw["color"]
    if raw.get("align") in TEXT_ALIGNS:
        t["align"] = raw["align"]
    if raw.get("valign") in TEXT_VALIGNS:
        t["valign"] = raw["valign"]
    return t


# Horloge (block["clock"]) et date (block["date"]) : police, taille en points à 100 %, couleur, gras, espacement
# des lettres ; secondes de l'horloge, jour de la semaine de la date. Les formats (24 h / 12 h, ordre de la date)
# sont des réglages généraux.
DEFAULT_CLOCK_SETTINGS = {"font_family": "Segoe UI", "font_size": 24, "font_color": "#FFFFFF",
                          "bold": True, "letter_spacing": 0, "glow": 0, "show_seconds": False,
                          "style": "text", "italic": False, "light_minutes": False, "color2": "",
                          "outline": 0, "outline_color": "#000000", "seg_off": 12, "seg_plate": "",
                          "numerals": "4", "date_window": True, "second_color": "#FF4040", "halo": False,
                          "hard_shadow": False, "date_in_clock": True, "sunrise": 6, "sunset": 18}
# Style de l'horloge : texte (police choisie), afficheur à 7 segments, aiguilles, tubes Nixie ou viseur, dessinés ;
# contour du texte en pixels ; segments éteints (chiffres éteints des tubes, graduations du viseur) : opacité en %
# (0 = invisibles) ; chiffres du cadran : aucun, 12 / 3 / 6 / 9 ou tous
# Horloges dessinées (ui\clock_models.py) : chacune pose sa couleur et sa 2e couleur ; « Date dans l'horloge » pour
# celles qui écrivent la date, heures du lever et du coucher pour « Jour et nuit »
CLOCK_MODEL_STYLES = ("neon_sign", "dot_matrix", "flaps", "cockpit_watch", "rings", "solar_system", "heading_tape",
                      "rollers", "poster", "day_night", "mission")
CLOCK_MODEL_COLORS = {"neon_sign": ("#FF2BD6", "#00E5FF"), "dot_matrix": ("#FF6A4D", ""),
                      "flaps": ("#F4F4F0", "#23262E"), "cockpit_watch": ("#FFFFFF", "#FF7A1A"),
                      "rings": ("#FF2BD6", "#00E5FF"), "solar_system": ("#5BC8FF", "#FF7A3A"),
                      "heading_tape": ("#39FF88", ""), "rollers": ("#F4F4F0", "#FFB000"),
                      "poster": ("#F4F0E6", "#D4AF37"), "day_night": ("#FFE08A", "#5BA8F0"),
                      "mission": ("#FFB000", "#39FF88")}
CLOCK_DATE_MODELS = ("solar_system", "poster", "mission")
CLOCK_GHOST_STYLES = ("seg7", "nixie", "scope")     # chiffres éteints visibles derrière
CLOCK_STYLES = ("text", "seg7", "analog", "nixie", "scope") + CLOCK_MODEL_STYLES
CLOCK_NUMERALS = ("none", "4", "12")
CLOCK_OUTLINE_RANGE = (0, 4)
SEG_OFF_RANGE = (0, 40)
DEFAULT_DATE_SETTINGS = {"font_family": "Segoe UI", "font_size": 10, "font_color": "#CBD5E1",
                         "bold": True, "letter_spacing": 0, "glow": 0, "show_weekday": True, "halo": False,
                         "hard_shadow": False, "rotate": False, "flip": False}
# Lueur d'un texte (capteurs, horloge, date) ou du cadre d'un bloc : 0 = aucune, 100 = la plus forte. Halo : la lueur
# d'un texte est sombre au lieu d'avoir la couleur du texte (texte clair lisible sur un fond clair). Ombre dure : un
# double du texte, décalé en bas à droite, sans flou (remplace la lueur)
GLOW_RANGE = (0, 100)


def clean_glow(raw, default: int = 0) -> int:
    try:
        return max(GLOW_RANGE[0], min(GLOW_RANGE[1], int(raw)))
    except (TypeError, ValueError, OverflowError):
        return default


CLOCK_SIZE_RANGE = (10, 200)
DATE_SIZE_RANGE = (8, 200)


def _clean_dt_settings(raw, default: dict, size_range: tuple, flag: str) -> dict:
    out = dict(default)
    if not isinstance(raw, dict):
        return out
    fam = raw.get("font_family")
    if isinstance(fam, str) and fam.strip():
        out["font_family"] = fam.strip()[:100]
    try:
        out["font_size"] = max(size_range[0], min(size_range[1], int(raw.get("font_size", out["font_size"]))))
    except (TypeError, ValueError, OverflowError):
        pass
    if isinstance(raw.get("font_color"), str) and _COLOR_RE.fullmatch(raw["font_color"]):
        out["font_color"] = raw["font_color"]
    out["letter_spacing"] = clean_spacing(raw.get("letter_spacing"), out["letter_spacing"])
    out["glow"] = clean_glow(raw.get("glow"), out["glow"])
    for k in ("bold", flag, "halo", "hard_shadow"):
        if k in raw:
            out[k] = bool(raw[k])
    return out


def _clamp_int(raw, bounds: tuple, default: int) -> int:
    try:
        return max(bounds[0], min(bounds[1], int(raw)))
    except (TypeError, ValueError, OverflowError):
        return default


def clean_clock_settings(raw) -> dict:
    out = _clean_dt_settings(raw, DEFAULT_CLOCK_SETTINGS, CLOCK_SIZE_RANGE, "show_seconds")
    if not isinstance(raw, dict):
        return out
    if raw.get("style") in CLOCK_STYLES:
        out["style"] = raw["style"]
    if raw.get("numerals") in CLOCK_NUMERALS:
        out["numerals"] = raw["numerals"]
    if isinstance(raw.get("second_color"), str) and _COLOR_RE.fullmatch(raw["second_color"]):
        out["second_color"] = raw["second_color"]
    for k in ("italic", "light_minutes", "date_window", "date_in_clock"):
        if k in raw:
            out[k] = bool(raw[k])
    out["sunrise"] = _clamp_int(raw.get("sunrise"), (0, 22), out["sunrise"])
    out["sunset"] = _clamp_int(raw.get("sunset"), (1, 23), out["sunset"])
    if out["sunset"] <= out["sunrise"]:
        out["sunset"] = out["sunrise"] + 1      # le coucher vient après le lever
    # Couleurs facultatives : vide = sans dégradé, sans plaque
    for k in ("color2", "seg_plate"):
        v = raw.get(k)
        out[k] = v if isinstance(v, str) and _COLOR_RE.fullmatch(v) else ""
    if isinstance(raw.get("outline_color"), str) and _COLOR_RE.fullmatch(raw["outline_color"]):
        out["outline_color"] = raw["outline_color"]
    out["outline"] = _clamp_int(raw.get("outline"), CLOCK_OUTLINE_RANGE, out["outline"])
    out["seg_off"] = _clamp_int(raw.get("seg_off"), SEG_OFF_RANGE, out["seg_off"])
    return out


def clean_date_settings(raw) -> dict:
    out = _clean_dt_settings(raw, DEFAULT_DATE_SETTINGS, DATE_SIZE_RANGE, "show_weekday")
    # Date tournée d'un quart de tour, lue de bas en haut (retournée : de haut en bas)
    out["rotate"] = bool(raw.get("rotate")) if isinstance(raw, dict) else False
    out["flip"] = bool(raw.get("flip")) if isinstance(raw, dict) else False
    return out


def block_of_type(blocks, btype: str) -> dict | None:
    # Le bloc de ce type (boutons, horloge, date : un seul par overlay), None s'il n'y en a pas
    return next((b for b in blocks or [] if isinstance(b, dict) and b.get("type") == btype), None)


def dt_settings(blocks, btype: str) -> dict:
    # Réglages de l'horloge ou de la date de l'overlay ; ceux d'origine s'il n'a pas ce bloc
    b = block_of_type(blocks, btype)
    return (clean_clock_settings if btype == "clock" else clean_date_settings)((b or {}).get(btype))


# Réglages du style des capteurs qui changent la taille d'une case ou la police d'un bloc de texte sans police
# propre (le gras des valeurs et l'espacement n'en font pas partie) : surveillés par l'overlay
SENSOR_FONT_KEYS = ("font_family", "font_size")

# Réglages d'un bloc de texte qui changent la hauteur dont il a besoin : seuls eux font oublier
# qu'il a été rapetissé exprès ; la couleur ou les alignements, non
TEXT_HEIGHT_KEYS = ("text", "font_family", "font_size", "bold", "letter_spacing", "italic", "wrap", "rotate")


def note_user_height(b: dict, new_pos) -> None:
    # Un bloc de texte rapetissé par l'utilisateur (plan, Maj + flèches, champ H) garde cette hauteur,
    # même si son texte n'y tient plus (coin rouge « déborde ») : il ne s'allonge plus tout seul au chargement.
    # Agrandi, ou son texte / sa police (ou la police des capteurs) modifiés : il s'allonge de nouveau tout seul
    # quand il ne tient plus
    if not isinstance(b, dict):
        return
    old = b.get("pos")
    if b.get("type") != "text" or not old or not new_pos or not isinstance(b.get("text"), dict):
        return
    if abs(float(new_pos[3]) - float(old[3])) > 1e-9:
        b["text"]["user_height"] = float(new_pos[3]) < float(old[3])


def forget_user_heights(blocks) -> bool:
    # La police des capteurs a changé (les blocs de texte qui n'ont pas leur propre police la prennent,
    # et elle fixe la taille d'une case) : aucun bloc de texte n'est plus « rapetissé exprès », chacun s'allonge
    # de nouveau s'il ne tient plus. Renvoie True si une marque a été effacée
    changed = False
    for b in blocks or []:
        t = b.get("text") if isinstance(b, dict) and b.get("type") == "text" else None
        if isinstance(t, dict) and t.get("user_height"):
            t["user_height"] = False
            changed = True
    return changed


PANEL_DEFAULTS = {"gauge": default_gauge_settings, "graph": default_graph_settings, "linear": default_linear_settings}
PANEL_CLEANERS = {"gauge": clean_gauge_settings, "graph": clean_graph_settings, "linear": clean_linear_settings}
PANEL_DEFAULT_COLORS = {"gauge": "#FF0000", "graph": "#4EA8DE", "linear": "#4EA8DE"}
# Modèles à deux capteurs de chaque sorte de bloc
PANEL_DUO_STYLES = {"gauge": GAUGE_DUO_STYLES, "graph": GRAPH_DUO_STYLES, "linear": LINEAR_DUO_STYLES}


# ---------------------------------------------------------------------------
# Blocs : { id, type, title, show_title, enabled, pos, items, style, ... }
#   type  : "buttons" (roue crantée, cadenas, profil), "clock", "date", "gauge", "graph", "linear", "sensors",
#           "text", "image"
#   pos   : [x, y, largeur, hauteur] en cases ; align : left / center / right (boutons, horloge, date)
#   items : pour un bloc de capteurs, placements {key, style, display} dans l'ordre (key = BLOCK_SPACER : ligne
#           vide) ; style absent = style par défaut de l'overlay, display : voir clean_display
# Un bloc de boutons, un d'horloge et un de date au plus (ajoutés, masqués ou supprimés, jamais dupliqués).
# ---------------------------------------------------------------------------

# Style d'un bloc : cadre (couleur, épaisseur, arrondi), fond (couleur, opacité), image de fond (nom du fichier
# copié dans le dossier des images, comme le fond de l'overlay ; mode, opacité, assombrissement), position du titre.
# Chaque bloc a son propre style ; un nouveau bloc prend DEFAULT_BLOCK_STYLE.
# Titre d'un bloc de capteurs : au-dessus des capteurs / incrusté dans le cadre / en onglet / sur un onglet en biais /
# sur une pastille posée sur le bord du haut / sur le côté (les quatre du milieu demandent un cadre)
BLOCK_TITLE_MODES = ("above", "inset", "tab", "slant", "pill", "side")
BLOCK_TITLE_FRAME_MODES = ("inset", "tab", "slant", "pill")         # places du titre posé sur le cadre
# Alignement du titre : auto = comme les lignes du bloc
BLOCK_TITLE_ALIGNS = ("auto", "left", "center", "right")
# Forme du cadre : arrondi, coins coupés ou en gradins (au choix), crochets dans les coins, filets (côtés au choix)
# Cadres dessinés (ui\frame_models.py) : chacun pose sa couleur et sa 2e couleur ; quatre ont une place pour le
# titre du bloc (FRAME_TITLE_SLOT_MODELS)
FRAME_MODEL_STYLES = ("neon_sign", "circuit", "fighter_hud", "hazard", "armor_plate", "notches", "hexagonal", "sweep",
                      "glitch", "hologram", "gangway", "art_deco", "scrolls", "glass", "tactical", "aurora", "console",
                      "dashboard", "airlock", "carbon")
FRAME_MODEL_COLORS = {"neon_sign": ("#FF2BD6", "#00E5FF"), "circuit": ("#00FF9C", ""), "fighter_hud": ("#39FF88", ""),
                      "hazard": ("#FCEE0A", ""), "armor_plate": ("#56633F", ""), "notches": ("#00E5FF", ""),
                      "hexagonal": ("#00E5FF", "#B36BFF"), "sweep": ("#00E5FF", "#FF2BD6"),
                      "glitch": ("#FCEE0A", "#00E5FF"), "hologram": ("#5BC8FF", ""), "gangway": ("#FF8A1F", ""),
                      "art_deco": ("#D4AF37", ""), "scrolls": ("#E9DFC2", ""), "glass": ("#FFFFFF", ""),
                      "tactical": ("#9DB36B", ""), "aurora": ("#FF2BD6", "#00E5FF"), "console": ("#39FF88", ""),
                      "dashboard": ("#4A4F57", ""), "airlock": ("#00E5FF", ""), "carbon": ("#FF3B30", "")}
FRAME_TITLE_SLOT_MODELS = ("notches", "tactical", "console", "dashboard")
BLOCK_SHAPES = ("round", "cut", "steps", "brackets", "lines") + FRAME_MODEL_STYLES


def title_on_frame(style: dict) -> bool:
    # Titre hors de la mise en page, posé par le cadre : sur le côté ; sur le bord (incrusté, onglet, pastille) ;
    # à sa place dans un cadre dessiné qui en a une (les autres cadres dessinés le gardent au-dessus du contenu)
    mode = style.get("title_mode")
    if mode == "side":
        return True
    if not style.get("border"):
        return False
    if style.get("shape") in FRAME_MODEL_STYLES:
        return style.get("shape") in FRAME_TITLE_SLOT_MODELS
    return mode in BLOCK_TITLE_FRAME_MODES


# Trait du cadre : plein, en tirets, en pointillés
BLOCK_LINES = ("solid", "dash", "dot")


def tab_text_color(border_color: str) -> str:
    # Texte d'un titre en onglet sans couleur propre : sombre sur un onglet clair, clair sur un onglet sombre
    # (l'onglet a la couleur du cadre)
    try:
        r, g, b = (int(border_color[i:i + 2], 16) for i in (1, 3, 5))
    except (TypeError, ValueError):
        return "#E6EDF7"
    return "#0B0F18" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#E6EDF7"


BLOCK_BORDER_WIDTH = (1, 3)
BLOCK_RADIUS = (0, 24)
DEFAULT_BLOCK_STYLE = {
    "border": False, "border_color": "#3A4560", "border_width": 1, "radius": 8,
    "shape": "round",
    "corners": [True, True, True, True],    # coins coupés : haut gauche, haut droit, bas droit, bas gauche
    "sides": [True, False, True, False],    # filets : haut, droite, bas, gauche
    "double": False,                        # second trait, plus fin, à l'intérieur du premier
    "border_color2": "",                    # cadre en dégradé jusqu'à cette couleur ; vide = couleur unie
    "glow": 0, "glow_color": "",            # lueur du cadre ; couleur vide = celle du cadre
    "shadow": False,                        # ombre portée sous le bloc
    "line": "solid",                        # trait du cadre : plein, tirets, pointillés (BLOCK_LINES)
    "reinforce": False,                     # renforts de coin : équerres plus claires sur les coins du cadre
    "rivets": False,                        # rivets : quatre points dans les coins, à l'intérieur du cadre
    "accent": "",                           # barre d'accent à gauche, de cette couleur ; vide = aucune
    "fill": False, "fill_color": "#0E1320", "fill_opacity": 55,
    "fill_color2": "",                      # fond en dégradé (de haut en bas) ; vide = couleur unie
    "title_mode": "above",
    "title_color": "",          # couleur du titre ; vide = celle des unités (thème)
    "title_font": "",           # police du titre (blocs de capteurs) ; vide = celle des capteurs
    "title_bold": True, "title_spacing": 0,
    "title_icon": "",           # icône devant le titre (ICON_KEYS) ; vide = aucune
    "title_align": "auto",
    "title_flip": False,        # titre sur le côté lu de haut en bas (sinon de bas en haut)
    "image": "", "image_label": "", "image_fit": "fill", "image_opacity": 100, "image_dim": 0,
    "image_zoom": 100, "image_x": 0, "image_y": 0,
}
BLOCK_IMAGE_LABEL_MAX = 80
# Bloc image : taille posée sur le plan (en cases) quand il n'a pas encore d'image
IMAGE_BLOCK_SIZE = (8.0, 4.0)
_COLOR_RE = re.compile(r"#[0-9A-Fa-f]{6}")

# Style d'un capteur : le style par défaut de l'overlay (config["sensors_style"]) ou, dans un bloc de capteurs,
# le style propre de ce capteur dans ce bloc (« style » de son placement : un capteur placé dans deux blocs
# peut avoir un style différent dans chacun)
DEFAULT_SENSOR_STYLE = {
    "font_family": "Segoe UI", "font_size": 12,
    "name_color": "#B8C2D6", "value_color": "#4EA8DE", "unit_color": "#8D99AE",
    "bold_values": True,
    "letter_spacing": 0,
    "glow": 0,                  # lueur du texte, de la couleur de chaque partie (nom, valeur, unité)
    "halo": False,              # la lueur est un halo sombre (texte clair sur un fond clair)
    "hard_shadow": False,       # ombre dure : double décalé, sans flou (remplace la lueur)
    "unit_size": 90,            # taille de l'unité, en % de celle de la valeur
    "unit_pos": "right",        # place de l'unité par rapport à la valeur (SENSOR_UNIT_POSITIONS)
}
SENSOR_FONT_SIZE_RANGE = (7, 200)
SENSOR_UNIT_SIZE_RANGE = (30, 150)
SENSOR_UNIT_POSITIONS = ("right", "left", "above", "below")


def clean_sensor_style(raw, base: dict | None = None) -> dict:
    # Style complet et valide ; ce qui manque ou est faux vient de base (sinon du style par défaut)
    st = dict(base or DEFAULT_SENSOR_STYLE)
    if not isinstance(raw, dict):
        return st
    if isinstance(raw.get("font_family"), str) and raw["font_family"].strip():
        st["font_family"] = raw["font_family"].strip()[:100]
    try:
        lo, hi = SENSOR_FONT_SIZE_RANGE
        st["font_size"] = max(lo, min(hi, int(raw.get("font_size", st["font_size"]))))
    except (TypeError, ValueError, OverflowError):
        pass
    for k in ("name_color", "value_color", "unit_color"):
        if isinstance(raw.get(k), str) and _COLOR_RE.fullmatch(raw[k]):
            st[k] = raw[k]
    if "bold_values" in raw:
        st["bold_values"] = bool(raw["bold_values"])
    st["letter_spacing"] = clean_spacing(raw.get("letter_spacing"), st["letter_spacing"])
    st["glow"] = clean_glow(raw.get("glow"), st.get("glow", 0))
    for k in ("halo", "hard_shadow"):
        if k in raw:
            st[k] = bool(raw[k])
    try:
        lo, hi = SENSOR_UNIT_SIZE_RANGE
        st["unit_size"] = max(lo, min(hi, int(raw.get("unit_size", st.get("unit_size", 90)))))
    except (TypeError, ValueError, OverflowError):
        pass
    if raw.get("unit_pos") in SENSOR_UNIT_POSITIONS:
        st["unit_pos"] = raw["unit_pos"]
    return st


def _clean_flags(raw, default: list) -> list:
    # Quatre cases (coins ou côtés) ; au moins une cochée, sinon celles par défaut
    if isinstance(raw, list) and len(raw) == 4:
        flags = [bool(x) for x in raw]
        if any(flags):
            return flags
    return list(default)


def clean_block_style(raw) -> dict:
    st = dict(DEFAULT_BLOCK_STYLE)
    if not isinstance(raw, dict):
        return st
    for k in ("border", "fill", "double", "shadow", "reinforce", "rivets"):
        if k in raw:
            st[k] = bool(raw[k])
    if raw.get("line") in BLOCK_LINES:
        st["line"] = raw["line"]
    for k in ("border_color", "fill_color"):
        if isinstance(raw.get(k), str) and _COLOR_RE.fullmatch(raw[k]):
            st[k] = raw[k]
    # Vide permis : pas de dégradé, lueur de la couleur du cadre, pas de barre d'accent
    for k in ("border_color2", "fill_color2", "glow_color", "accent"):
        if isinstance(raw.get(k), str) and (raw[k] == "" or _COLOR_RE.fullmatch(raw[k])):
            st[k] = raw[k]
    if raw.get("shape") in BLOCK_SHAPES:
        st["shape"] = raw["shape"]
    st["corners"] = _clean_flags(raw.get("corners"), DEFAULT_BLOCK_STYLE["corners"])
    st["sides"] = _clean_flags(raw.get("sides"), DEFAULT_BLOCK_STYLE["sides"])
    st["glow"] = clean_glow(raw.get("glow"), 0)
    for k, (lo, hi) in (("border_width", BLOCK_BORDER_WIDTH), ("radius", BLOCK_RADIUS), ("fill_opacity", (0, 100))):
        try:
            st[k] = max(lo, min(hi, int(raw.get(k, st[k]))))
        except (TypeError, ValueError, OverflowError):
            pass
    if raw.get("title_mode") in BLOCK_TITLE_MODES:
        st["title_mode"] = raw["title_mode"]
    if isinstance(raw.get("title_color"), str) and _COLOR_RE.fullmatch(raw["title_color"]):
        st["title_color"] = raw["title_color"]
    if isinstance(raw.get("title_font"), str):
        st["title_font"] = raw["title_font"].strip()[:100]
    if "title_bold" in raw:
        st["title_bold"] = bool(raw["title_bold"])
    st["title_spacing"] = clean_spacing(raw.get("title_spacing"), st["title_spacing"])
    if raw.get("title_icon") in ICON_KEYS:
        st["title_icon"] = raw["title_icon"]
    if raw.get("title_align") in BLOCK_TITLE_ALIGNS:
        st["title_align"] = raw["title_align"]
    if "title_flip" in raw:
        st["title_flip"] = bool(raw["title_flip"])
    if isinstance(raw.get("image"), str) and BG_IMAGE_NAME_RE.fullmatch(raw["image"]):
        st["image"] = raw["image"]
        if isinstance(raw.get("image_label"), str):
            st["image_label"] = raw["image_label"][:BLOCK_IMAGE_LABEL_MAX]
    if raw.get("image_fit") in BG_FITS:
        st["image_fit"] = raw["image_fit"]
    for k, (lo, hi) in (("image_opacity", (0, 100)), ("image_dim", (0, 100)), ("image_zoom", BG_ZOOM_RANGE),
                        ("image_x", BG_POS_RANGE), ("image_y", BG_POS_RANGE)):
        try:
            st[k] = max(lo, min(hi, int(raw.get(k, st[k]))))
        except (TypeError, ValueError, OverflowError):
            pass
    return st


def block_image_names(blocks) -> set:
    # Images de fond utilisées par des blocs (pour l'export et le ménage des images)
    out = set()
    for b in blocks if isinstance(blocks, list) else []:
        st = b.get("style") if isinstance(b, dict) else None
        if isinstance(st, dict) and isinstance(st.get("image"), str) and BG_IMAGE_NAME_RE.fullmatch(st["image"]):
            out.add(st["image"])
    return out


def new_block(btype: str, title: str = "", items=None, bid: str = "", gauge: dict | None = None,
              graph: dict | None = None, linear: dict | None = None, text: dict | None = None) -> dict:
    b = {
        "id": bid,
        "type": btype,
        "enabled": True,
        "title": title,
        "show_title": bool(title) and btype == "sensors",
        # Place sur le plan [x, y, largeur, hauteur] en cases ; None = à placer (place libre trouvée à l'affichage)
        "pos": None,
        "items": [dict(x) if isinstance(x, dict) else {"key": x} for x in items or []],
        "style": dict(DEFAULT_BLOCK_STYLE),
    }
    if btype in SINGLE_BLOCK_TYPES:
        b["align"] = "center"
    if btype == "gauge":
        b["gauge"] = clean_gauge_settings(gauge) if gauge else default_gauge_settings()
    if btype == "graph":
        b["graph"] = clean_graph_settings(graph) if graph else default_graph_settings()
    if btype == "linear":
        b["linear"] = clean_linear_settings(linear) if linear else default_linear_settings()
    if btype == "text":
        b["text"] = clean_text_settings(text)
    if btype == "sensors":
        b["rows"] = "left"
        b["valign"] = "top"
    if btype == "image":
        b["style"]["image_fit"] = "fit"     # une image (un logo) se montre entière
    b["layer"] = default_layer(btype)
    if btype == "buttons":
        b["hover"] = False              # bloc masqué : icônes au survol de la souris
        b["corner"] = "top_right"
    if btype == "clock":
        b["clock"] = dict(DEFAULT_CLOCK_SETTINGS)
    if btype == "date":
        b["date"] = dict(DEFAULT_DATE_SETTINGS)
    return b


def default_blocks() -> list[dict]:
    # Un overlay neuf : boutons, horloge et date seulement ; les capteurs, jauges et graphiques s'ajoutent avec
    # « + Ajouter un bloc », à la place choisie
    return [new_block(t) for t in SINGLE_BLOCK_TYPES]


def ensure_panel_favorites(sensors: list, raw_blocks) -> list[dict]:
    # Au chargement ou à l'import d'un profil : le capteur choisi d'une jauge, d'un graphique ou d'une jauge linéaire
    # qui ne serait pas un favori (profil modifié à la main) est coché comme favori. Jamais en passant à un autre
    # overlay : un favori retiré entre-temps y laisse ces blocs sans capteur (clean_blocks)
    if not isinstance(raw_blocks, list):
        return sensors
    by_key = {s["key"]: s for s in sensors}
    for b in raw_blocks:
        if not isinstance(b, dict) or b.get("type") not in ("gauge", "graph", "linear"):
            continue
        g = b.get(b["type"])
        if not isinstance(g, dict):
            continue
        # Le capteur, et le second capteur d'une jauge à deux capteurs
        for kf, nf in (("key", "hw_name"), ("key2", "hw_name2")):
            key = g.get(kf)
            if not is_sensor_key(key):
                continue
            if key in by_key:
                by_key[key]["enabled"] = True
            else:
                hw = g.get(nf) if isinstance(g.get(nf), str) and g.get(nf) else key
                by_key[key] = {"key": key, "hw_name": hw, "enabled": True}
                sensors.append(by_key[key])
    return sensors


# Zoom d'un bloc (block["zoom"], en %) : les blocs qui suivent leur contenu (block_family « A ») ont la taille de
# leur contenu × leur zoom ; la poignée du plan et Maj + flèches le règlent


def block_family(b: dict) -> str:
    # « A » : taille = contenu × zoom (horloge, date, boutons, jauge, texte sans retour à la ligne) ; « B » : largeur
    # choisie (bloc de capteurs, texte qui revient à la ligne) ; « C » : taille libre (graphique, jauge linéaire,
    # image)
    t = b.get("type")
    if t in ("graph", "linear", "image"):
        return "C"
    if t == "text" and (b.get("text") or {}).get("wrap", True):
        return "B"
    if t == "sensors":
        return "B"          # l'équerre garde la largeur choisie ; « Lignes » place le contenu dedans
    return "A"


def clamp_zoom(z: float) -> int:
    # Zoom d'un bloc arrondi au % et gardé dans BLOCK_ZOOM_RANGE
    return max(BLOCK_ZOOM_RANGE[0], min(BLOCK_ZOOM_RANGE[1], int(round(z))))


def block_zoom(b: dict) -> int:
    # Zoom du bloc, en % (100 sans réglage)
    try:
        z = int(b.get("zoom", 100))
    except (TypeError, ValueError, OverflowError):
        z = 100
    return max(BLOCK_ZOOM_RANGE[0], min(BLOCK_ZOOM_RANGE[1], z))


def zoom_bounds(blocks: list, win: dict, plan: dict | None = None) -> tuple[float, float]:
    # Facteurs de zoom permis pour tout l'overlay : aucun bloc ni l'image de fond ne sort de 25 à 400 %, la taille du
    # cadre reste dans ses bornes et aucun bloc ne sort du plan (au premier qui touche sa borne, le zoom s'arrête au
    # lieu de déformer)
    lo, hi = BLOCK_ZOOM_RANGE[0] / 100.0, BLOCK_ZOOM_RANGE[1] / 100.0
    zs = [block_zoom(b) for b in blocks if b.get("pos")]
    if win.get("bg_image"):
        try:
            zs.append(max(BG_ZOOM_RANGE[0], min(BG_ZOOM_RANGE[1], int(win.get("bg_image_zoom", 100)))))
        except (TypeError, ValueError, OverflowError):
            pass
    for z in zs:
        lo, hi = max(lo, BLOCK_ZOOM_RANGE[0] / z), min(hi, BLOCK_ZOOM_RANGE[1] / z)
    target = (plan or {}).get("target")
    if target and not (plan or {}).get("usb") and min(target) > 0:
        lo, hi = max(lo, PLAN_TARGET_MIN / min(target)), min(hi, PLAN_TARGET_MAX / max(target))
    far = max((max(b["pos"][0] + b["pos"][2], b["pos"][1] + b["pos"][3]) for b in blocks if b.get("pos")),
              default=0)
    if far > 0:
        hi = min(hi, PLAN_MAX / far)
    return lo, max(lo, hi)


def zoom_origin(blocks: list, plan: dict, unit_px: float = 0.0) -> tuple[float, float]:
    # Point fixe du zoom de tout l'overlay, en cases : le coin de l'overlay en taille fixe ; sinon sa marge d'une
    # demi-case, ou plus près du bord quand un bloc y est posé (il ne glisse pas d'une demi-case)
    if unit_px <= 0 or plan.get("target"):
        return 0.0, 0.0
    placed = [b["pos"] for b in blocks if b.get("pos")]
    return (min([PLAN_FRAME_MARGIN] + [p[0] for p in placed]),
            min([PLAN_FRAME_MARGIN] + [p[1] for p in placed]))


def zoom_layout(blocks: list, plan: dict, win: dict, f: float, unit_px: float = 0.0) -> float:
    # Coin du cadre (sur le plan ou sur l'overlay du bureau) : tout l'overlay zoomé de f, sans nombre d'échelle
    # gardé. Place et zoom de chaque bloc (verrouillés et masqués compris), zoom et place de l'image de fond, taille
    # du cadre. Toujours appliqué aux valeurs du début du geste (jamais un facteur sur un facteur). Renvoie le
    # facteur appliqué (borné par zoom_bounds). Cadre qui suit ses blocs (unit_px donné) : zoomé autour de sa marge,
    # qui reste d'une demi-case ; l'image de fond suit le même point, elle reste calée sur les blocs
    lo, hi = zoom_bounds(blocks, win, plan)
    f = max(lo, min(hi, float(f)))
    mx, my = zoom_origin(blocks, plan, unit_px)
    for b in blocks:
        if b.get("pos"):
            x, y, w, h = b["pos"]
            b["pos"] = clean_pos([mx + (x - mx) * f, my + (y - my) * f, w * f, h * f])
        b["zoom"] = clamp_zoom(block_zoom(b) * f)
    if plan.get("target") and not plan.get("usb"):
        plan["target"] = [int(round(v * f)) for v in plan["target"]]
    if win.get("bg_image"):
        for k in ("bg_image_zoom", "bg_image_x", "bg_image_y"):
            lo_k, hi_k = BG_ZOOM_RANGE if k == "bg_image_zoom" else BG_LAYER_POS_RANGE
            try:
                v = int(win.get(k, 100 if k == "bg_image_zoom" else 0))
                o = {"bg_image_zoom": 0.0, "bg_image_x": mx * unit_px, "bg_image_y": my * unit_px}[k]
                v = int(round(o + (v - o) * f))
            except (TypeError, ValueError, OverflowError):
                continue
            win[k] = max(lo_k, min(hi_k, v))
    return f


def clean_blocks(raw, sensors: list) -> list[dict]:
    # Valide la liste des blocs ; 24 blocs de chaque type au plus, un seul bouton, horloge et date (BLOCK_LIMITS).
    # Les blocs de capteurs ne gardent que des favoris (capteurs cochés dans l'onglet Capteurs) ; un même favori
    # peut être placé dans plusieurs blocs. Pas de liste : les blocs d'un nouvel overlay ; une liste vide reste vide
    # (tous les blocs ont été supprimés)
    if not isinstance(raw, list):
        return _number_blocks(default_blocks())
    favorites = {s["key"] for s in sensors or [] if isinstance(s, dict) and s.get("key") and s.get("enabled", True)}
    # Favoris retirés (gardés décochés avec leur nom) : leurs places deviennent des emplacements
    retired = {s["key"]: s for s in sensors or [] if isinstance(s, dict) and s.get("key")
               and s["key"] not in favorites}
    blocks = []
    counts = dict.fromkeys(BLOCK_LIMITS, 0)
    dropped: dict[str, int] = {}
    for b in raw:
        if not isinstance(b, dict) or b.get("type") not in BLOCK_TYPES:
            continue
        btype = b["type"]
        if btype in BLOCK_LIMITS:
            if counts[btype] >= BLOCK_LIMITS[btype]:
                dropped[btype] = dropped.get(btype, 0) + 1
                continue            # au-delà de la limite : les blocs suivants de ce type sont laissés
            counts[btype] += 1
        title = b.get("title") if isinstance(b.get("title"), str) else ""
        pos = clean_pos(b.get("pos"))
        items = []
        if btype == "sensors" and isinstance(b.get("items"), list):
            in_block: set[str] = set()
            for it in b["items"]:
                k = it.get("key") if isinstance(it, dict) else None
                if not isinstance(k, str) or not k or len(k) > 300:
                    continue
                if k == BLOCK_SPACER:
                    items.append({"key": BLOCK_SPACER})
                # Un favori peut être placé dans plusieurs blocs (une seule fois par bloc) ; un favori retiré
                # laisse un emplacement à sa place, un capteur inconnu du profil n'est plus placé nulle part
                elif k in favorites and k not in in_block:
                    in_block.add(k)
                    ni = {"key": k}
                    if isinstance(it.get("style"), dict):
                        ni["style"] = clean_sensor_style(it["style"])
                    disp = clean_display(it.get("display"))
                    if disp:
                        ni["display"] = disp
                    items.append(ni)
                elif is_slot_key(k) and k not in in_block:
                    in_block.add(k)
                    items.append(slot_from_placement(it, k, kind=slot_kind(it)))
                elif k in retired and slot_key_for(k) not in in_block:
                    sk = slot_key_for(k)
                    in_block.add(sk)
                    label = retired[k].get("custom_name") or retired[k].get("hw_name") or ""
                    items.append(slot_from_placement(it, sk, label if isinstance(label, str) else ""))
        nb = {
            "id": b.get("id") if isinstance(b.get("id"), str) else "",
            "type": btype,
            # Les boutons peuvent être masqués : les réglages restent accessibles par le clic droit sur
            # l'overlay et l'icône près de l'horloge Windows (s'il n'y a pas d'icône, ils restent affichés)
            "enabled": bool(b.get("enabled", True)),
            "title": title.strip()[:BLOCK_TITLE_MAX],
            "show_title": bool(b.get("show_title", bool(title))) if btype == "sensors" else False,
            "pos": pos,
            "items": items,
            "style": clean_block_style(b.get("style")),
        }
        if btype in SINGLE_BLOCK_TYPES:
            # Alignement du contenu : horloge et date ; les boutons restent centrés (le bloc a la largeur des icônes)
            nb["align"] = b.get("align") if b.get("align") in BLOCK_ALIGNS and btype != "buttons" else "center"
        # Devant ou derrière les autres blocs
        nb["layer"] = b.get("layer") if b.get("layer") in BLOCK_LAYERS else default_layer(btype)
        # Verrouillé : ni glissé, ni redimensionné, ni supprimé (son contenu et son style restent réglables)
        if b.get("locked"):
            nb["locked"] = True
        if "zoom" in b:
            nb["zoom"] = block_zoom(b)          # gardé même à 100 % : le bloc a déjà son zoom (rien à convertir)
        if btype == "sensors":
            nb["rows"] = b.get("rows") if b.get("rows") in BLOCK_ROWS else "left"
            nb["valign"] = b.get("valign") if b.get("valign") in SENSOR_VALIGNS else "top"
        rank = counts.get(btype, 0) - 1                 # rang du bloc parmi ceux de son type : couleur par défaut
        if btype == "gauge":
            nb["gauge"] = clean_gauge_settings(b.get("gauge"), GAUGE_PALETTE[rank % len(GAUGE_PALETTE)])
        if btype == "graph":
            nb["graph"] = clean_graph_settings(b.get("graph"), GRAPH_PALETTE[rank % len(GRAPH_PALETTE)])
        if btype == "linear":
            nb["linear"] = clean_linear_settings(b.get("linear"), LINEAR_PALETTE[rank % len(LINEAR_PALETTE)])
        if btype in ("gauge", "graph", "linear") and nb[btype].get("key") not in favorites:
            # Capteur qui n'est plus un favori : la jauge devient un emplacement, son nom pour étiquette
            old = retired.get(nb[btype].get("key")) or {}
            label = old.get("custom_name") or old.get("hw_name") or nb[btype].get("hw_name") or ""
            if nb[btype].get("key") and isinstance(label, str) and label and not nb[btype]["display"].get("name"):
                nb[btype]["display"] = clean_display(dict(nb[btype]["display"], name=label))
            nb[btype]["key"] = ""
            nb[btype]["hw_name"] = ""
        if btype in ("gauge", "graph", "linear") and nb[btype].get("key2") and nb[btype]["key2"] not in favorites:
            nb[btype]["key2"] = ""            # second capteur qui n'est plus un favori : sa place reste vide
            nb[btype]["hw_name2"] = ""
        if btype == "text":
            nb["text"] = clean_text_settings(b.get("text"))
        if btype == "buttons":
            nb["vertical"] = bool(b.get("vertical", False))     # icônes empilées à la verticale
            nb["hover"] = bool(b.get("hover", False))
            nb["corner"] = b.get("corner") if b.get("corner") in BUTTON_CORNERS else "top_right"
        if btype == "clock":
            nb["clock"] = clean_clock_settings(b.get("clock"))
        if btype == "date":
            nb["date"] = clean_date_settings(b.get("date"))
        blocks.append(nb)
    # (un favori qui n'est placé dans aucun bloc reste simplement non affiché : on le place soi-même)
    for btype, n in sorted(dropped.items()):
        # Profil fait à la main ou d'une autre version : on le dit au lieu de perdre ces blocs sans trace
        log_once(f"Profil : {n} bloc(s) « {btype} » au-delà de la limite de {BLOCK_LIMITS[btype]} laissé(s) de côté")
    return _number_blocks(blocks)


def _number_blocks(blocks: list) -> list[dict]:
    # Identifiants uniques et stables (b1, b2...) : ceux déjà valides sont conservés
    used, out = set(), []
    for b in blocks:
        bid = b.get("id") or ""
        if not re.fullmatch(r"b\d{1,4}", bid) or bid in used:
            bid = ""
        b["id"] = bid
        if bid:
            used.add(bid)
        out.append(b)
    n = 1
    for b in out:
        if not b["id"]:
            while f"b{n}" in used:
                n += 1
            b["id"] = f"b{n}"
            used.add(b["id"])
    return out
