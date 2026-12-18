# Plan aimanté : places des blocs en cases, taille de l'overlay

import math

# Plan : chaque bloc a sa place [x, y, largeur, hauteur] en cases ; 1 case = la hauteur d'une ligne de capteur.
# Un bloc se pose où on le lâche, devant ou derrière les autres : sur les lignes de la grille quand elle est montrée
# (son pas est en pixels de l'overlay), sinon au pixel ; Alt : au pixel
PLAN_STEP = 0.5
PLAN_MAX = 400.0
BLOCK_ZOOM_RANGE = (25, 400)    # zoom d'un bloc, en % (block["zoom"], blocks.block_zoom)
PLAN_MIN_SIZE = 0.5
# Le cadre de l'overlay : target = sa vraie taille en pixels, ou None (il suit ses blocs) ; fixed s'en déduit
DEFAULT_PLAN = {"target": None, "fixed": False, "usb": False}
# Overlay de l'écran USB (« usb ») : la taille de l'écran, couché ou debout, toujours fixe
USB_SCREEN_SIZES = ([480, 320], [320, 480])
# Taille donnée au cadre de l'overlay (L × H, bords du cadre) : largeur et hauteur en pixels, dans ces bornes
PLAN_TARGET_MIN = 100
PLAN_TARGET_MAX = 7680


# ---------------------------------------------------------------------------
# Plan : la place de chaque bloc en cases (1 case = 1 ligne de capteur)
# ---------------------------------------------------------------------------

def snap_half(v: float) -> float:
    return round(float(v) / PLAN_STEP) * PLAN_STEP


def ceil_half(v: float) -> float:
    # Arrondi à la demi-case supérieure (une taille mesurée ne doit jamais être trop petite)
    return math.ceil(float(v) / PLAN_STEP - 1e-6) * PLAN_STEP


PLAN_FINE_STEP = 0.05
# Cadre qui suit ses blocs : la même marge (en cases) aux quatre côtés
PLAN_FRAME_MARGIN = 0.5
BLOCK_LAYERS = ("back", "front")


# Places gardées en cases, à 4 décimales : assez fin pour tomber sur chaque pixel (une case fait au moins 4 px)
PLAN_DIGITS = 4


def round_pos(v: float) -> float:
    # Une valeur de place (en cases) arrondie à PLAN_DIGITS décimales : au pixel près, sans bruit de calcul
    return round(float(v), PLAN_DIGITS)


PLAN_GRID_PX = 10               # pas de la grille du plan, en pixels de l'overlay
PLAN_GRID_RANGE = (2, 200)


def snap_grid(v: float, unit: float | None, step_px: float) -> float:
    # Sur la ligne de grille la plus proche (une ligne tous les step_px pixels de l'overlay)
    if not unit or unit <= 0:
        return snap_half(v)
    g = float(step_px) / unit
    return round(round(float(v) / g) * g, PLAN_DIGITS)


def next_grid(v: float, unit: float | None, step_px: float, direction: int) -> float:
    # La ligne de grille suivante dans ce sens (+1 / -1) ; une place entre deux lignes va à la plus proche dans ce sens
    if not unit or unit <= 0:
        return snap_half(float(v) + direction * PLAN_STEP)
    g = float(step_px) / unit
    k = float(v) / g
    r = round(k)
    # Déjà sur une ligne, à l'arrondi des places près (4 décimales de case, compté en pas de grille) : la ligne d'à côté
    if abs(k - r) < max(1e-3, 2e-4 * unit / float(step_px)):
        n = r + (1 if direction > 0 else -1)
    else:
        n = math.floor(k) + 1 if direction > 0 else math.ceil(k) - 1
    return round(n * g, PLAN_DIGITS)


def snap_px(v: float, unit: float | None) -> float:
    # Au pixel de l'overlay (unit = pixels d'une case) ; sans taille de case connue, au 1/20 de case
    if not unit or unit <= 0:
        return round(round(float(v) / PLAN_FINE_STEP) * PLAN_FINE_STEP, 2)
    return round(round(float(v) * unit) / unit, PLAN_DIGITS)


def ceil_fine(v: float) -> float:
    return round(math.ceil(float(v) / PLAN_FINE_STEP - 1e-6) * PLAN_FINE_STEP, 2)


def default_layer(btype: str) -> str:
    # Couche d'un bloc : une image passe derrière les autres blocs (un décor), les autres blocs devant
    return "back" if btype == "image" else "front"


def clean_pos(raw):
    # [x, y, largeur, hauteur] en cases, à 4 décimales ; None si absent ou invalide
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    try:
        x, y, w, h = (float(v) for v in raw)
    except (TypeError, ValueError, OverflowError):
        return None
    if not all(math.isfinite(v) for v in (x, y, w, h)):
        return None
    x = max(0.0, min(PLAN_MAX, round_pos(x)))
    y = max(0.0, min(PLAN_MAX, round_pos(y)))
    w = max(PLAN_MIN_SIZE, min(PLAN_MAX, round_pos(w)))
    h = max(PLAN_MIN_SIZE, min(PLAN_MAX, round_pos(h)))
    return [x, y, w, h]


def _clean_plan_size(t):
    # [largeur, hauteur] en pixels, bornée ; None si ce n'est pas une taille
    if not (isinstance(t, (list, tuple)) and len(t) == 2):
        return None
    try:
        tw, th = int(t[0]), int(t[1])
    except (TypeError, ValueError, OverflowError):
        return None
    if tw <= 0 or th <= 0:
        return None
    return [max(PLAN_TARGET_MIN, min(PLAN_TARGET_MAX, tw)), max(PLAN_TARGET_MIN, min(PLAN_TARGET_MAX, th))]


# Écran USB présent (son dossier) : sans lui, un overlay marqué pour l'écran USB redevient un overlay du PC (sinon il
# resterait marqué, à la taille de l'écran, sans moyen de le démarquer). Posé par usb_optional
USB_SCREEN_PRESENT = {"on": True}


def clean_plan(raw) -> dict:
    p = dict(DEFAULT_PLAN)
    if isinstance(raw, dict):
        p["target"] = _clean_plan_size(raw.get("target"))
        p["fixed"] = p["target"] is not None
        if raw.get("usb") is True and USB_SCREEN_PRESENT["on"]:
            size = list(p["target"] if p["target"] in USB_SCREEN_SIZES else USB_SCREEN_SIZES[0])
            p.update(usb=True, target=size, fixed=True)
    return p


def settle_blocks_origin(blocks: list, margin: float = PLAN_FRAME_MARGIN) -> tuple[float, float] | None:
    # Cadre qui suit ses blocs : le coin des blocs posés (masqués compris) est ramené à « margin » du coin du cadre,
    # tous ensemble (ils gardent leur place les uns par rapport aux autres) ; rend le déplacement (en cases) retiré
    # aux blocs, pour que l'image de fond et la fenêtre le suivent, ou None si rien n'a bougé
    on = [b["pos"] for b in blocks or [] if b.get("pos")]
    if not on:
        return None
    dx = min(p[0] for p in on) - margin
    dy = min(p[1] for p in on) - margin
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return None
    for b in blocks:
        if b.get("pos"):
            p = b["pos"]
            b["pos"] = clean_pos([max(0.0, p[0] - dx), max(0.0, p[1] - dy), p[2], p[3]])
    return (dx, dy)


def plan_bbox(rects) -> tuple[float, float]:
    # Largeur et hauteur occupées (en cases), depuis le coin haut-gauche du plan
    rects = [r for r in rects if r]
    if not rects:
        return (0.0, 0.0)
    return (max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects))


def grow_block_for_items(blocks: list, b: dict) -> bool:
    # Une ligne vient d'être ajoutée à un bloc de capteurs (ou son unité passe au-dessus ou en dessous) : s'il n'a
    # plus la place, il s'allonge et les blocs posés sous lui descendent d'autant (grow_block_by)
    p = b.get("pos")
    if not p or b.get("type") != "sensors":
        return False
    title_lines = 1 if (b.get("show_title") and b.get("title")) else 0
    # Une case par ligne à 100 % ; un bloc zoomé a des lignes plus hautes
    try:
        zoom = max(BLOCK_ZOOM_RANGE[0], min(BLOCK_ZOOM_RANGE[1], int(b.get("zoom", 100))))
    except (TypeError, ValueError, OverflowError):
        zoom = 100
    # Une ligne dont l'unité est au-dessus ou en dessous de la valeur en prend deux
    lines = sum(2 if (it.get("style") or {}).get("unit_pos") in ("above", "below") else 1
                for it in b.get("items") or [])
    need = (lines + title_lines) * zoom / 100.0
    grow = ceil_half(need - p[3]) if p[3] + 0.25 < need else 0.0
    return grow_block_by(blocks, b, grow)


def push_below(blocks: list, b: dict, bottom: float, grow: float):
    # Le bloc b s'allonge de « grow » cases sous la ligne « bottom » (son ancien bas) : les blocs posés sous lui, dans
    # sa largeur, descendent d'autant, puis ceux posés sous eux, et ainsi de suite (les écarts restent les mêmes).
    # Les blocs masqués aussi : leur place reste réservée. Un bloc verrouillé ne bouge jamais (ni ceux sous lui).
    moved = [b]
    pushed = set()
    while moved:
        m = moved.pop()
        mp = m.get("pos")
        mb = bottom if m is b else mp[1] + mp[3] - grow
        for o in blocks:
            q = o.get("pos")
            if (o is b or id(o) in pushed or not q or o.get("locked") or q[1] < mb - 0.01
                    or not (q[0] < mp[0] + mp[2] - 1e-6 and mp[0] < q[0] + q[2] - 1e-6)):
                continue
            q[1] = round_pos(q[1] + grow)
            pushed.add(id(o))
            moved.append(o)


def grow_block_by(blocks: list, b: dict, grow: float) -> bool:
    # Allonge un bloc de « grow » cases (au 1/20 de case au-dessus) ; les blocs posés sous lui descendent d'autant
    p = b.get("pos")
    grow = ceil_fine(grow) if grow > 0 else 0.0
    if not p or grow <= 0:
        return False
    push_below(blocks, b, p[1] + p[3], grow)
    p[3] = round_pos(p[3] + grow)
    return True


def fit_block_pos(blocks: list, b: dict, size):
    # Donne à un bloc la taille naturelle `size` de son contenu, au même coin. Plus haut qu'avant : les blocs posés
    # sous lui descendent (un bloc plus court ne fait remonter personne)
    p = b["pos"]
    pos = clean_pos([p[0], p[1], size[0], size[1]])
    if pos[3] > p[3] + 1e-6:
        push_below(blocks, b, p[1] + p[3], pos[3] - p[3])
    b["pos"] = pos


# Aligner, mettre à la même taille, espacer : plusieurs blocs choisis (colonne d'outils)
ALIGN_MODES = ("left", "hcenter", "right", "top", "vcenter", "bottom", "width", "height", "size")
SPACE_MODES = ("h", "v")


def arrange_blocks(blocks: list, ids, how: str, ref: str = "") -> tuple:
    # Nouvelles places des blocs choisis `ids` : alignés sur le bloc de référence `ref` (il ne bouge pas), mis à sa
    # taille, ou espacés de façon égale (les deux blocs des bouts ne bougent pas). Renvoie
    # (places, état) : places = {id: [x, y, l, h]} des blocs qui changent ; état « ok », « same » (rien ne change),
    # « locked » (les blocs qui bougeraient sont verrouillés), « out » (un bloc choisi sortirait du plan), « few »
    # (pas assez de blocs choisis)
    old = {b["id"]: list(b["pos"]) for b in blocks if isinstance(b, dict) and b.get("id") and b.get("pos")}
    locked = {b["id"] for b in blocks if b.get("locked")}       # verrouillés : ils ne bougent pas (référence permise)
    sel = [i for i in dict.fromkeys(ids) if i in old]
    new = {k: list(v) for k, v in old.items()}
    if how in SPACE_MODES:
        if len(sel) < 3:
            return {}, "few"
        a = 0 if how == "h" else 1
        order = sorted(sel, key=lambda i: (old[i][a], old[i][1 - a]))
        first, last = old[order[0]], old[order[-1]]
        gap = (last[a] + last[a + 2] - first[a] - sum(old[i][a + 2] for i in order)) / (len(order) - 1)
        cur = first[a] + first[a + 2] + gap
        for i in order[1:-1]:
            if i not in locked:
                new[i][a] = cur
            cur += old[i][a + 2] + gap
    elif how in ALIGN_MODES:
        if len(sel) < 2 or ref not in sel:
            return {}, "few"
        R = old[ref]
        for i in sel:
            if i == ref or i in locked:
                continue
            p = new[i]
            if how == "left":
                p[0] = R[0]
            elif how == "hcenter":
                p[0] = R[0] + (R[2] - p[2]) / 2
            elif how == "right":
                p[0] = R[0] + R[2] - p[2]
            elif how == "top":
                p[1] = R[1]
            elif how == "vcenter":
                p[1] = R[1] + (R[3] - p[3]) / 2
            elif how == "bottom":
                p[1] = R[1] + R[3] - p[3]
            if how in ("width", "size"):
                p[2] = R[2]
            if how in ("height", "size"):
                p[3] = R[3]
    else:
        return {}, "few"
    if any(new[i][0] < -1e-6 or new[i][1] < -1e-6 or new[i][0] > PLAN_MAX or new[i][1] > PLAN_MAX for i in sel):
        return {}, "out"
    places = {}
    for k, q in new.items():
        q = clean_pos(q)
        if q != old[k]:
            places[k] = q
    if not places:
        return {}, "locked" if any(i in locked for i in sel if i != ref) else "same"
    return places, "ok"
