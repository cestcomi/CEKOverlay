# Images de fond et fonds intégrés dessinés par le programme

import hashlib
import json
import math
import os
import random
import re
import time
from bisect import bisect_right
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QImageReader,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)

from cekoverlay.paths import APP_NAME, CONFIG_PATH, appdata_dir, settings_read_only


def _image_dirs() -> list[Path]:
    # Dossier des images de fond : %APPDATA%\\CEKOverlay\\images (sinon à côté des réglages)
    base = appdata_dir() / APP_NAME
    return [base / "images", CONFIG_PATH.parent / "images"]


# Images connues de chaque installation : le dossier des images de %APPDATA% est commun à toutes les
# copies de CEKOverlay du PC (exe de tous les jours, version essayée dans un autre dossier). Chaque copie note dans un
# petit fichier à elle, rangé avec les images, celles qu'elle connaît (importées ou utilisées par ses profils) et
# celles qu'elle utilise : le ménage ne retire que des images connues de la copie lancée, et que plus aucune copie
# encore présente n'utilise (cleanup_unused_images, config.py)
IMAGE_RECORD_PREFIX = "installation_"
IMAGE_RECORD_SUFFIX = ".json"


def install_id() -> str:
    # Empreinte du dossier des réglages de cette copie (le même dossier donne toujours la même empreinte)
    try:
        where = str(CONFIG_PATH.parent.resolve())
    except OSError:
        where = str(CONFIG_PATH.parent)
    return hashlib.sha1(where.casefold().encode("utf-8")).hexdigest()[:12]


def image_record_path() -> Path:
    return _image_dirs()[0] / f"{IMAGE_RECORD_PREFIX}{install_id()}{IMAGE_RECORD_SUFFIX}"


def read_image_record(path: Path) -> dict | None:
    # {"dir": dossier des réglages, "known": [...], "used": [...]} ; None si absent ou illisible
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    out = {"dir": data.get("dir") if isinstance(data.get("dir"), str) else ""}
    for k in ("known", "used"):
        v = data.get(k)
        out[k] = sorted({n for n in v if isinstance(n, str) and BG_IMAGE_NAME_RE.fullmatch(n)}) \
            if isinstance(v, list) else []
    return out


def update_image_record(add_known=(), used=None, forget=(), add_used=()) -> dict | None:
    # Ajoute des images connues, remplace la liste des images utilisées (si donnée) ou y ajoute des images (add_used),
    # oublie des images retirées ; renvoie la fiche écrite, None si l'écriture a échoué (ou en lecture seule)
    if settings_read_only():
        return None
    path = image_record_path()
    rec = read_image_record(path) if path.exists() else None
    if rec is None:
        if path.exists():
            return None                 # fiche illisible (tenue un instant ?) : on ne l'écrase pas
        rec = {"dir": "", "known": [], "used": []}
    known = (set(rec["known"]) | set(add_known) | set(used or ()) | set(add_used)) - set(forget)
    in_use = set(used) if used is not None else (set(rec["used"]) | set(add_used)) - set(forget)
    rec = {"dir": str(CONFIG_PATH.parent), "known": sorted(known), "used": sorted(in_use)}
    tmp = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        return None
    _NOTED_IN_USE.clear()
    _NOTED_IN_USE.update(rec["used"])
    return rec


# Images déjà notées « utilisées » dans la fiche de cette copie : une image choisie pendant la session
# y est ajoutée dès l'enregistrement des réglages, sans attendre le lancement suivant (sinon le ménage d'une autre
# copie qui la connaît aussi pourrait la retirer entre-temps)
_NOTED_IN_USE: set[str] = set()


def note_images_in_use(names) -> None:
    names = {n for n in names if isinstance(n, str) and BG_IMAGE_NAME_RE.fullmatch(n)}
    if names - _NOTED_IN_USE:
        update_image_record(add_used=names)


# Fiche d'une copie disparue (son dossier n'existe plus depuis RECORD_STALE_DAYS jours : la fiche n'a plus été
# écrite depuis) : retirée à la Corbeille ; ses images connues passent à la copie lancée, qui les
# retirera à son tour quand plus aucune copie ne s'en servira. Un dossier absent un moment (disque débranché) ne
# fait rien : sa copie réécrit sa fiche à chaque lancement.
RECORD_STALE_DAYS = 30


def retire_vanished_records(recycle) -> int:
    mine = image_record_path().name
    try:
        records = list(_image_dirs()[0].glob(f"{IMAGE_RECORD_PREFIX}*{IMAGE_RECORD_SUFFIX}"))
    except OSError:
        return 0
    now = datetime.now().timestamp()
    retired = 0
    for p in records:
        if p.name == mine:
            continue
        rec = read_image_record(p)
        try:
            if rec is None or not rec["dir"] or Path(rec["dir"]).is_dir():
                continue
            if now - p.stat().st_mtime < RECORD_STALE_DAYS * 86400:
                continue
        except OSError:
            continue                    # disque absent un instant : la copie compte encore
        if update_image_record(add_known=rec["known"]) is not None and recycle(p.resolve()):
            retired += 1
    return retired


def other_installations_used() -> set[str] | None:
    # Images utilisées par les autres copies encore présentes ; None en cas de doute (fiche illisible)
    used: set[str] = set()
    mine = image_record_path().name
    try:
        records = list(_image_dirs()[0].glob(f"{IMAGE_RECORD_PREFIX}*{IMAGE_RECORD_SUFFIX}"))
    except OSError:
        return None
    for p in records:
        if p.name == mine:
            continue
        rec = read_image_record(p)
        if rec is None:
            return None
        try:
            present = bool(rec["dir"]) and Path(rec["dir"]).is_dir()
            # Dossier absent (clé USB, disque réseau débranché) : la copie compte encore tant que sa fiche a moins
            # de RECORD_STALE_DAYS jours (comme retire_vanished_records)
            present = present or time.time() - p.stat().st_mtime < RECORD_STALE_DAYS * 86400
        except OSError:
            present = True              # disque absent un instant : la copie compte encore
        if present:
            used |= set(rec["used"])
    return used


def bg_image_path(name: str) -> Path | None:
    if not BG_IMAGE_NAME_RE.fullmatch(name or ""):
        return None
    for d in _image_dirs():
        p = d / name
        try:
            if p.is_file():
                return p
        except OSError:
            continue
    return None


def image_pixel_size(name: str) -> list | None:
    # [largeur, hauteur] de l'image de fond, lues sans la charger entièrement ; None si absente ou illisible
    p = bg_image_path(name) if name else None
    if p is None:
        return None
    s = QImageReader(str(p)).size()
    return [int(s.width()), int(s.height())] if s.isValid() and s.width() > 0 and s.height() > 0 else None


BG_ZOOM_RANGE = (25, 400)      # zoom de l'image de fond, en %
BG_POS_RANGE = (-100, 100)     # position : -100 = bord gauche / haut, 0 = centre, 100 = bord droit / bas
BG_LAYER_POS_RANGE = (-7680, 7680)   # image de fond de l'overlay : sa place depuis le coin de l'overlay, en pixels


def bg_image_draw_rect(sw: int, sh: int, tw: int, th: int, fit: str, zoom: int = 100, px: int = 0,
                       py: int = 0) -> tuple[int, int, int, int]:
    # Où dessiner une image sw x sh dans une zone tw x th : (x, y, largeur, hauteur). L'ajustement donne la taille,
    # le zoom l'agrandit ou la réduit, la position choisit la partie montrée (ou la place d'une image plus petite)
    sw, sh, tw, th = max(1, sw), max(1, sh), max(1, tw), max(1, th)
    if fit == "stretch":
        dw, dh = tw, th
    elif fit == "center":
        dw, dh = sw, sh
    else:
        ratio = min(tw / sw, th / sh) if fit == "fit" else max(tw / sw, th / sh)
        dw, dh = sw * ratio, sh * ratio
    z = max(BG_ZOOM_RANGE[0], min(BG_ZOOM_RANGE[1], int(zoom))) / 100
    dw, dh = max(1, round(dw * z)), max(1, round(dh * z))
    px = max(BG_POS_RANGE[0], min(BG_POS_RANGE[1], int(px)))
    py = max(BG_POS_RANGE[0], min(BG_POS_RANGE[1], int(py)))
    return round((tw - dw) * (px + 100) / 200), round((th - dh) * (py + 100) / 200), dw, dh


def bg_layer_rect(sw: int, sh: int, zoom: int, px: int, py: int, s: float = 1.0) -> tuple[int, int, int, int]:
    # Image de fond de l'overlay, posée comme une couche : sa place (px, py) depuis le coin de l'overlay et sa
    # taille (ses pixels × son zoom), le tout × s (pixels de l'écran) : (x, y, largeur, hauteur)
    z = max(BG_ZOOM_RANGE[0], min(BG_ZOOM_RANGE[1], int(zoom))) / 100
    return round(px * s), round(py * s), max(1, round(sw * z * s)), max(1, round(sh * z * s))


BG_FITS = ("fill", "fit", "stretch", "center")
BUILTIN_NATIVE_SIZE = (1920, 1080)   # taille native des fonds intégrés : la même image que leur vignette


def bg_framing(win: dict) -> tuple[int, int, int]:
    # Cadrage de l'image de fond d'un overlay : (zoom, position horizontale, position verticale)
    out = []
    for key, default, (lo, hi) in (("bg_image_zoom", 100, BG_ZOOM_RANGE), ("bg_image_x", 0, BG_LAYER_POS_RANGE),
                                   ("bg_image_y", 0, BG_LAYER_POS_RANGE)):
        try:
            v = int(win.get(key, default))
        except (TypeError, ValueError, OverflowError):
            v = default
        out.append(max(lo, min(hi, v)))
    return out[0], out[1], out[2]


BG_IMAGE_MAX_SIDE = 2000
BG_IMAGE_NAME_RE = re.compile(r"bg_[A-Za-z0-9_-]{1,70}\.(?:png|gif)")
BG_GIF_MAX_BYTES = 20 * 1024 * 1024    # GIF animé gardé tel quel (Qt ne sait pas en écrire) : 20 Mo au plus


# ---------- Fonds intégrés : dessinés par le programme à la taille de l'overlay ----------
def _bg_col(hexa: str, a: int = 255) -> QColor:
    c = QColor(hexa)
    c.setAlpha(max(0, min(255, int(a))))
    return c


def _bg_glow(p: QPainter, w: int, h: int, x: float, y: float, r: float, color: str, a: int):
    g = QRadialGradient(QPointF(x, y), max(1.0, r))
    g.setColorAt(0, _bg_col(color, a))
    g.setColorAt(1, _bg_col(color, 0))
    p.fillRect(QRectF(0, 0, w, h), g)


def _bg_carbon(p, w, h, rnd):
    p.fillRect(0, 0, w, h, _bg_col("#0E1015"))
    s = 6
    for j in range(0, h + s, s):
        for i in range(0, w + s, s):
            odd = ((i // s) + (j // s)) % 2
            g = QLinearGradient(i, j, i + s, j + s) if odd else QLinearGradient(i + s, j, i, j + s)
            g.setColorAt(0, _bg_col("#1B1F27"))
            g.setColorAt(1, _bg_col("#0B0D11"))
            p.fillRect(QRectF(i, j, s, s), g)
    _bg_glow(p, w, h, w * 0.3, -h * 0.2, max(w, h) * 0.9, "#4EA8DE", 22)


def _bg_circuit(p, w, h, rnd):
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, _bg_col("#08141A"))
    g.setColorAt(1, _bg_col("#0B1020"))
    p.fillRect(QRectF(0, 0, w, h), g)
    step = 14
    for _ in range(max(4, int(w * h / 2600))):
        x, y = rnd.randrange(0, w // step + 1) * step, rnd.randrange(0, h // step + 1) * step
        path = QPainterPath(QPointF(x, y))
        for _k in range(rnd.randint(2, 5)):
            d = rnd.choice(((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1)))
            n = rnd.randint(1, 5) * step
            x, y = x + d[0] * n, y + d[1] * n
            path.lineTo(x, y)
        a = rnd.randint(35, 80)
        p.setPen(QPen(_bg_col("#2DD4BF", a), 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.setBrush(_bg_col("#2DD4BF", a + 30))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(x, y), 2.2, 2.2)
    _bg_glow(p, w, h, w * 0.8, h * 0.9, max(w, h) * 0.7, "#14B8A6", 25)


def _bg_honeycomb(p, w, h, rnd):
    p.fillRect(0, 0, w, h, _bg_col("#0D1118"))
    _bg_glow(p, w, h, w * 0.5, h * 0.5, max(w, h) * 0.75, "#3B82F6", 40)
    r = 16
    dx, dy = r * math.sqrt(3), r * 1.5
    p.setBrush(Qt.NoBrush)
    for j in range(-1, int(h / dy) + 2):
        for i in range(-1, int(w / dx) + 2):
            cx = i * dx + (dx / 2 if j % 2 else 0)
            cy = j * dy
            pts = [QPointF(cx + r * math.cos(math.radians(60 * k + 30)), cy + r * math.sin(math.radians(60 * k + 30)))
                   for k in range(6)]
            dist = math.hypot(cx - w / 2, cy - h / 2) / max(w, h)
            p.setPen(QPen(_bg_col("#6FA8FF", max(12, 60 - dist * 90)), 1))
            p.drawPolygon(QPolygonF(pts))


def _bg_night(p, w, h, rnd):
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, _bg_col("#0A0F24"))
    g.setColorAt(1, _bg_col("#1E1238"))
    p.fillRect(QRectF(0, 0, w, h), g)
    _bg_glow(p, w, h, w * 0.15, h * 0.1, max(w, h) * 0.6, "#6366F1", 50)
    _bg_glow(p, w, h, w * 0.9, h * 0.95, max(w, h) * 0.6, "#A855F7", 40)
    p.setPen(Qt.NoPen)
    for _ in range(int(w * h / 900)):
        p.setBrush(_bg_col("#FFFFFF", rnd.randint(30, 140)))
        p.drawEllipse(QPointF(rnd.uniform(0, w), rnd.uniform(0, h)), rnd.uniform(0.4, 1.1), rnd.uniform(0.4, 1.1))


def _bg_grid(p, w, h, rnd):
    p.fillRect(0, 0, w, h, _bg_col("#0B1220"))
    for step, a in ((10, 22), (50, 55)):
        p.setPen(QPen(_bg_col("#60A5FA", a), 1))
        for x in range(0, w + 1, step):
            p.drawLine(x, 0, x, h)
        for y in range(0, h + 1, step):
            p.drawLine(0, y, w, y)
    _bg_glow(p, w, h, w * 0.5, h * 1.1, max(w, h) * 0.8, "#2563EB", 45)


def _bg_dots(p, w, h, rnd):
    p.fillRect(0, 0, w, h, _bg_col("#0E1116"))
    p.setPen(Qt.NoPen)
    s = 9
    for y in range(s // 2, h, s):
        for x in range(s // 2, w, s):
            d = math.hypot((x - w * 0.2) / w, (y - h * 0.2) / h)
            p.setBrush(_bg_col("#94A3B8", max(10, 70 - d * 60)))
            p.drawEllipse(QPointF(x, y), 1.1, 1.1)


def _bg_metal(p, w, h, rnd):
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, _bg_col("#23272F"))
    g.setColorAt(0.5, _bg_col("#171A20"))
    g.setColorAt(1, _bg_col("#1D2027"))
    p.fillRect(QRectF(0, 0, w, h), g)
    for y in range(h):
        p.setPen(QPen(_bg_col("#FFFFFF", rnd.randint(0, 9)), 1))
        x0 = rnd.uniform(-w * 0.3, w * 0.5)
        p.drawLine(QPointF(x0, y + 0.5), QPointF(x0 + rnd.uniform(w * 0.3, w), y + 0.5))
    _bg_glow(p, w, h, w * 0.7, h * 0.2, max(w, h) * 0.5, "#FFFFFF", 12)


def _bg_contours(p, w, h, rnd):
    p.fillRect(0, 0, w, h, _bg_col("#0C1414"))
    ph = [rnd.uniform(0, 6.28) for _ in range(2)]
    p.setBrush(Qt.NoBrush)
    n = max(8, int(26 * max(1.0, h / 236)))
    for k in range(n):
        base = (k + 0.5) / n * (h + w * 0.4) - w * 0.2
        path = QPainterPath()
        for i in range(0, w + 8, 6):
            t = i / max(1, w)
            y = base + 10 * math.sin(t * 7 + ph[0] + k * 0.3) + 6 * math.sin(t * 13 + ph[1]) - t * w * 0.25
            if i == 0:
                path.moveTo(i, y)
            else:
                path.lineTo(i, y)
        p.setPen(QPen(_bg_col("#34D399", 70 if k % 5 == 0 else 28), 1.2 if k % 5 == 0 else 1))
        p.drawPath(path)


def _bg_stripes(p, w, h, rnd):
    p.fillRect(0, 0, w, h, _bg_col("#12151C"))
    p.setPen(QPen(_bg_col("#FFFFFF", 9), 7))
    for k in range(-h, w + h, 22):
        p.drawLine(k, 0, k + h, h)
    g = QLinearGradient(0, 0, w, 0)
    g.setColorAt(0, _bg_col("#F59E0B", 30))
    g.setColorAt(0.25, _bg_col("#F59E0B", 0))
    p.fillRect(QRectF(0, 0, w, h), g)


def _bg_aurora(p, w, h, rnd):
    # Voiles très larges et flous : dessinés au quart de la taille puis agrandis (même aspect, 15 fois plus vite)
    sw, sh = max(8, w // AURORA_SHRINK), max(8, h // AURORA_SHRINK)
    small = QImage(sw, sh, QImage.Format_ARGB32_Premultiplied)
    q = QPainter(small)
    q.setRenderHint(QPainter.Antialiasing)
    _bg_aurora_at(q, sw, sh, rnd)
    q.end()
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(QRectF(0, 0, w, h), small)
    p.restore()


AURORA_SHRINK = 4


def _bg_aurora_at(p, w, h, rnd):
    p.fillRect(0, 0, w, h, _bg_col("#070B14"))
    for color, off, amp in (("#22C55E", 0.35, 0.12), ("#06B6D4", 0.5, 0.1), ("#8B5CF6", 0.65, 0.14)):
        path = QPainterPath()
        ph = rnd.uniform(0, 6.28)
        for i in range(0, w + 8, 2):
            t = i / max(1, w)
            y = h * (off + amp * math.sin(t * 5 + ph))
            if i == 0:
                path.moveTo(i, y)
            else:
                path.lineTo(i, y)
        for width, a in ((min(w, h) * 0.5, 10), (min(w, h) * 0.25, 18), (min(w, h) * 0.08, 30)):
            p.setPen(QPen(_bg_col(color, a), max(1.0, width), Qt.SolidLine, Qt.RoundCap))
            p.drawPath(path)


def _bg_unit(w, h):
    # Échelle des détails : un fond dessiné en vignette garde des traits lisibles, un grand fond des traits fins
    return max(0.5, min(w, h) / 400.0)


def _bg_wave(p, w, y0, amp, freq, ph, step=6):
    path = QPainterPath()
    for i in range(0, w + step + 2, step):
        y = y0 + amp * math.sin(i / max(1, w) * freq + ph)
        if i == 0:
            path.moveTo(i, y)
        else:
            path.lineTo(i, y)
    return path


def _bg_storm(p, w, h, rnd):
    # Orage : nuit bleue, nuées éclairées, éclairs ramifiés
    s = _bg_unit(w, h)
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, _bg_col("#0A1B3D"))
    g.setColorAt(1, _bg_col("#03060F"))
    p.fillRect(QRectF(0, 0, w, h), g)
    for _ in range(5):
        _bg_glow(p, w, h, rnd.uniform(0, w), rnd.uniform(0, h * 0.4), max(w, h) * rnd.uniform(0.2, 0.4),
                 "#3B82F6", rnd.randint(25, 45))
    p.setBrush(Qt.NoBrush)

    def bolt(x, y, y_end, spread, depth):
        pts = [QPointF(x, y)]
        while y < y_end:
            x += rnd.uniform(-1, 1) * spread
            y += rnd.uniform(0.02, 0.05) * h
            pts.append(QPointF(x, y))
            if depth < 2 and rnd.random() < 0.18:
                bolt(x, y, min(h, y + h * rnd.uniform(0.1, 0.25)), spread * 0.7, depth + 1)
        path = QPainterPath(pts[0])
        for q in pts[1:]:
            path.lineTo(q)
        k = 1.0 if depth == 0 else 0.55
        for width, color, a in ((12, "#3B82F6", 14), (6, "#60A5FA", 35), (2.5, "#BFE9FF", 140), (1, "#FFFFFF", 230)):
            p.setPen(QPen(_bg_col(color, a * k), max(0.6, width * s * k), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
    for _ in range(max(2, int(w / max(1, h) * 2))):
        bolt(rnd.uniform(w * 0.05, w * 0.95), 0, h * rnd.uniform(0.55, 0.95), w * 0.03, 0)


def _bg_tube(p, w, h, rnd):
    # Tube : écran vert à phosphore, lueur au centre, lignes de balayage, bords plus sombres
    p.fillRect(0, 0, w, h, _bg_col("#020A04"))
    _bg_glow(p, w, h, w * 0.5, h * 0.5, max(w, h) * 0.7, "#16A34A", 55)
    _bg_glow(p, w, h, w * 0.5, h * 0.45, max(w, h) * 0.3, "#4ADE80", 25)
    p.setPen(QPen(_bg_col("#000000", 70), 1))
    for y in range(0, h, 3):
        p.drawLine(0, y, w, y)
    g = QRadialGradient(QPointF(w / 2, h / 2), max(w, h) * 0.75)
    g.setColorAt(0.55, _bg_col("#000000", 0))
    g.setColorAt(1, _bg_col("#000000", 170))
    p.fillRect(QRectF(0, 0, w, h), g)


def _bg_sheet(p, w, h, rnd):
    # Tôle : acier à motif de larmes, bandes de danger en haut et en bas
    s = _bg_unit(w, h)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, _bg_col("#30343C"))
    g.setColorAt(1, _bg_col("#1A1C21"))
    p.fillRect(QRectF(0, 0, w, h), g)
    step = 22 * s
    lw, lh = 11 * s, 3.2 * s
    p.setPen(Qt.NoPen)
    j = 0
    y = step / 2
    while y < h + step:
        x = step / 2 + (step / 2 if j % 2 else 0)
        while x < w + step:
            for dy, col in ((0.8 * s, "#0E0F12"), (0, "#4A505B")):
                p.save()
                p.translate(x, y + dy)
                p.rotate(45 if (j % 2) == 0 else -45)
                p.setBrush(_bg_col(col, 200))
                p.drawRoundedRect(QRectF(-lw / 2, -lh / 2, lw, lh), lh / 2, lh / 2)
                p.restore()
            x += step
        y += step / 2
        j += 1
    band = max(6.0, h * 0.06)
    for y0 in (0.0, h - band):
        p.save()
        clip = QPainterPath()
        clip.addRect(QRectF(0, y0, w, band))
        p.setClipPath(clip)
        p.fillRect(QRectF(0, y0, w, band), _bg_col("#111111"))
        p.setPen(QPen(_bg_col("#F5C518"), band * 0.7))
        for k in range(-int(band * 2), int(w + band * 2), int(band * 2)):
            p.drawLine(QPointF(k, y0 + band), QPointF(k + band, y0))
        p.restore()
    _bg_glow(p, w, h, w * 0.3, h * 0.2, max(w, h) * 0.6, "#FFFFFF", 14)


def _bg_ice(p, w, h, rnd):
    # Banquise : nuit polaire, aurore, étoiles, icebergs sur l'eau
    s = _bg_unit(w, h)
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, _bg_col("#020814"))
    g.setColorAt(0.7, _bg_col("#0A2238"))
    g.setColorAt(1, _bg_col("#05111F"))
    p.fillRect(QRectF(0, 0, w, h), g)
    p.setPen(Qt.NoPen)
    for _ in range(int(w * h / 1800)):
        p.setBrush(_bg_col("#FFFFFF", rnd.randint(30, 130)))
        p.drawEllipse(QPointF(rnd.uniform(0, w), rnd.uniform(0, h * 0.55)), 0.7 * s, 0.7 * s)
    p.setBrush(Qt.NoBrush)
    for color, off in (("#34D399", 0.2), ("#22D3EE", 0.3)):
        path = _bg_wave(p, w, h * off, h * 0.07, 4.5, rnd.uniform(0, 6.28))
        for width, a in ((min(w, h) * 0.25, 10), (min(w, h) * 0.1, 18), (min(w, h) * 0.03, 26)):
            p.setPen(QPen(_bg_col(color, a), max(1.0, width), Qt.SolidLine, Qt.RoundCap))
            p.drawPath(path)
    sea = h * 0.78
    p.setPen(Qt.NoPen)
    x = -w * 0.05
    while x < w:
        bw = w * rnd.uniform(0.08, 0.2)
        top = sea - h * rnd.uniform(0.06, 0.2)
        pts = [QPointF(x, sea), QPointF(x + bw * rnd.uniform(0.15, 0.35), top + h * rnd.uniform(0, 0.04)),
               QPointF(x + bw * rnd.uniform(0.45, 0.6), top), QPointF(x + bw * rnd.uniform(0.7, 0.85),
                                                                     top + h * rnd.uniform(0.02, 0.06)),
               QPointF(x + bw, sea)]
        berg = QLinearGradient(0, top, 0, sea)
        berg.setColorAt(0, _bg_col("#A5D8F3", 120))
        berg.setColorAt(1, _bg_col("#1E4A6B", 160))
        p.setBrush(berg)
        p.drawPolygon(QPolygonF(pts))
        p.setBrush(_bg_col("#7DD3FC", 25))
        p.drawPolygon(QPolygonF([QPointF(q.x(), 2 * sea - q.y() * 1.0 + (q.y() - sea) * 0.4) for q in pts]))
        x += bw + w * rnd.uniform(0.05, 0.25)
    p.fillRect(QRectF(0, sea, w, h - sea), _bg_col("#020814", 110))


def _bg_scales(p, w, h, rnd):
    # Écailles : rangées d'écailles sombres qui se chevauchent, reflet bleu-vert
    s = _bg_unit(w, h)
    p.fillRect(0, 0, w, h, _bg_col("#05100F"))
    r = 15 * s
    j = 0
    y = -r
    while y < h + r:
        x = (r if j % 2 else 0) - r
        while x < w + 2 * r:
            g = QRadialGradient(QPointF(x, y - r * 0.4), r * 1.2)
            light = 0.5 + 0.5 * math.sin(x / max(1, w) * 3.1 + y / max(1, h) * 2.0)
            g.setColorAt(0, _bg_col("#1F5E58", int(120 + 80 * light)))
            g.setColorAt(1, _bg_col("#061614", 255))
            p.setBrush(g)
            p.setPen(QPen(_bg_col("#5EEAD4", int(25 + 50 * light)), max(0.6, 0.9 * s)))
            p.drawEllipse(QPointF(x, y), r, r)
            x += 2 * r
        y += r * 0.75
        j += 1
    _bg_glow(p, w, h, w * 0.75, h * 0.3, max(w, h) * 0.6, "#14B8A6", 30)


# Les 15 fonds intégrés, dans l'ordre de la galerie : (clé, texte du nom, dessin)
BUILTIN_BACKGROUNDS = (
    ("carbon", "bg_carbon", _bg_carbon),
    ("circuit", "bg_circuit", _bg_circuit),
    ("honeycomb", "bg_honeycomb", _bg_honeycomb),
    ("night", "bg_night", _bg_night),
    ("grid", "bg_grid", _bg_grid),
    ("dots", "bg_dots", _bg_dots),
    ("metal", "bg_metal", _bg_metal),
    ("contours", "bg_contours", _bg_contours),
    ("stripes", "bg_stripes", _bg_stripes),
    ("aurora", "bg_aurora", _bg_aurora),
    ("storm", "bg_storm", _bg_storm),
    ("tube", "bg_tube", _bg_tube),
    ("sheet", "bg_sheet", _bg_sheet),
    ("ice", "bg_ice", _bg_ice),
    ("scales", "bg_scales", _bg_scales),
)
BG_THUMB_SIZE = QSize(88, 50)       # vignettes de la galerie (« Fenêtre et fond », onglet Overlay)


def draw_builtin_background(key: str, width: int, height: int) -> QImage:
    # Dessine le fond « key » à la taille donnée (pixels), toujours pareil pour une même taille
    # (tirage au sort à graine fixe) ; QImage vide si la clé est inconnue
    for n, (k, _label, fn) in enumerate(BUILTIN_BACKGROUNDS):
        if k == key:
            break
    else:
        return QImage()
    scale = min(1.0, BG_IMAGE_MAX_SIDE / max(1, width, height))
    w = max(16, int(width * scale))
    h = max(16, int(height * scale))
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    try:
        p.setRenderHint(QPainter.Antialiasing)
        fn(p, w, h, random.Random(7 + n))
    finally:
        p.end()
    return img


def builtin_background_thumb(key: str, size: QSize = BG_THUMB_SIZE) -> QPixmap:
    # Vignette : dessinée 2 fois plus grande puis réduite (motifs plus fins, comme sur un vrai overlay)
    img = draw_builtin_background(key, size.width() * 2, size.height() * 2)
    if img.isNull():
        return QPixmap()
    return QPixmap.fromImage(img.scaled(size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))


_THUMBS: dict = {}          # vignettes déjà faites, par fichier (chemin, date, taille) et taille de vignette
_THUMBS_MAX = 48


def image_thumb(path, size: QSize = BG_THUMB_SIZE) -> QPixmap:
    # Vignette d'une image du disque, rognée depuis le coin haut gauche pour remplir « size ». Gardée tant que le
    # fichier ne change pas : les réglages la redemandent à chaque cran d'un curseur, et relire une grande photo
    # prend plusieurs centaines de millisecondes. Lue déjà réduite quand le format le permet (JPEG)
    if not path:
        return QPixmap()
    try:
        info = os.stat(path)
    except OSError:
        return QPixmap()
    key = (str(path), info.st_mtime_ns, info.st_size, size.width(), size.height())
    pm = _THUMBS.get(key)
    if pm is None:
        reader = QImageReader(str(path))
        full = reader.size()
        box = QSize(2 * size.width(), 2 * size.height())
        if full.isValid() and full.width() > box.width() and full.height() > box.height():
            reader.setScaledSize(full.scaled(box, Qt.KeepAspectRatioByExpanding))
        img = reader.read()
        if img.isNull():
            pm = QPixmap()
        else:
            pm = QPixmap.fromImage(img.scaled(size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation).copy(
                0, 0, size.width(), size.height()))
        while len(_THUMBS) >= _THUMBS_MAX:
            _THUMBS.pop(next(iter(_THUMBS)))
        _THUMBS[key] = pm
    return pm


class ImageTooLarge(ValueError):
    # GIF animé au-delà de BG_GIF_MAX_BYTES
    pass


def import_error_key(e: Exception) -> str:
    # Clé du texte à montrer quand l'import d'une image échoue
    if isinstance(e, ImageTooLarge):
        return "img_err_gif_big"
    return "img_err_read" if isinstance(e, ValueError) else "img_err_save"


def is_animated_name(name) -> bool:
    # Image gardée animée (GIF de plusieurs images)
    return isinstance(name, str) and name.endswith(".gif")


_GIF_TIMES: dict = {}       # durée de chaque image des GIF déjà lus, par fichier (chemin, date, taille)


def _gif_times(path: str) -> list:
    # Durée de chaque image (ms) ; lue une fois par fichier : il faut lire tout le GIF pour la connaître
    try:
        info = os.stat(path)
    except OSError:
        return [100]
    key = (path, info.st_mtime_ns, info.st_size)
    times = _GIF_TIMES.get(key)
    if times is None:
        try:
            with open(path, "rb") as f:
                times = gif_frame_delays(f.read())
        except (OSError, ValueError, IndexError):
            times = None
        if not times:
            # Fichier que la lecture rapide ne comprend pas : Qt le décode en entier (lent, mais sûr)
            reader = QImageReader(path)
            times = []
            while not reader.read().isNull():
                times.append(reader.nextImageDelay())
        # 10 ms ou moins (0 compris) : 100 ms, comme les navigateurs ; le GIF défile à la même vitesse qu'ailleurs
        times = [d if d > 10 else 100 for d in times] or [100]
        if len(_GIF_TIMES) > 16:
            _GIF_TIMES.clear()
        _GIF_TIMES[key] = times
    return times


def gif_frame_delays(raw: bytes) -> list:
    # Durée de chaque image d'un GIF (ms, 0 = non dite), lue dans sa structure sans décoder les images : Qt ne la
    # donne qu'en décodant tout le GIF (près d'une seconde pour un grand GIF). ValueError : pas un GIF compris
    if raw[:6] not in (b"GIF87a", b"GIF89a"):
        raise ValueError("pas un GIF")
    i = 13
    if raw[10] & 0x80:                                       # palette globale
        i += 3 * (2 << (raw[10] & 7))
    delays, delay = [], 0

    def skip_blocks(j: int) -> int:
        while raw[j]:
            j += raw[j] + 1
        return j + 1
    while True:
        tag = raw[i]
        if tag == 0x3B:                                       # fin du GIF
            return delays
        if tag == 0x21:                                       # extension (contrôle de l'image : sa durée)
            if raw[i + 1] == 0xF9 and raw[i + 2] >= 4:
                delay = (raw[i + 4] | raw[i + 5] << 8) * 10
            i = skip_blocks(i + 2)
        elif tag == 0x2C:                                     # une image
            flags = raw[i + 9]
            i += 10
            if flags & 0x80:                                  # palette locale
                i += 3 * (2 << (flags & 7))
            i = skip_blocks(i + 1)                            # taille de départ du code, puis les données
            delays.append(delay)
            delay = 0
        else:
            raise ValueError("GIF mal formé")


GIF_MAX_STEP = 2            # images décodées au plus par dessin : quand la cadence baisse, le GIF ralentit


class GifClip:
    # Les images d'un GIF animé, lues dans l'ordre : chaque image d'un GIF peut ne redessiner qu'une partie de la
    # précédente, il ne se lit donc qu'image après image. Un lecteur par dessin (overlay, bloc, écran USB) : deux
    # dessins à des instants différents ne se font pas relire le GIF depuis le début
    def __init__(self, path):
        self.path = str(path)
        self._set_times(_gif_times(self.path))
        self.fps = 1000.0 / min(self.times)
        self._reader = None
        self._index = -1
        self._image = None
        self._t0 = None             # instant de sa première image : un lecteur neuf part du début du GIF

    def _set_times(self, times: list):
        self.times = times
        self.starts, t = [], 0
        for d in times:
            self.starts.append(t)
            t += d
        self.total = max(1, t)

    def index_at(self, t: float) -> int:
        # Image montrée à l'instant t (secondes) ; 0 quand les animations sont figées (t = 0)
        if len(self.times) < 2:
            return 0
        return bisect_right(self.starts, (t * 1000.0) % self.total) - 1

    def frame_at(self, t: float, advance: bool = True):
        # (n° de l'image, QImage ou None) à montrer à l'instant t (secondes ; 0 : animations figées, la première
        # image). Pas plus de GIF_MAX_STEP images décodées par appel : rattraper les images sautées coûterait autant
        # que les montrer toutes, et la baisse de cadence des animations n'allégerait rien. advance faux : l'image
        # déjà montrée (dessin demandé par autre chose que la minuterie des animations)
        if t <= 0 or len(self.times) < 2:
            return 0, self.frame(0)
        if self._index >= 0 and not advance:
            return self._index, self._image
        if self._t0 is None:
            self._t0 = t
        want = self.index_at(t - self._t0)
        if self._index < 0:
            return 0, self.frame(0)
        ahead = (want - self._index) % len(self.times)
        step = min(ahead, GIF_MAX_STEP)
        if step:
            nxt = (self._index + step) % len(self.times)
            if nxt < self._index:                             # bout du GIF : il reprend au début
                self.frame(0)
                nxt = min(nxt, GIF_MAX_STEP - 1)
            self.frame(nxt)
        return self._index, self._image

    def frame(self, index: int):
        # L'image n° index (QImage), ou None si le GIF ne se lit plus
        index = min(index, len(self.times) - 1)     # au-delà de la dernière image lisible : celle-ci
        if index == self._index:
            return self._image
        if self._reader is None or index < self._index:
            self._reader, self._index = QImageReader(self.path), -1
        img = None
        while self._index < index:
            nxt = self._reader.read()
            if nxt.isNull():
                # Image illisible (fichier abîmé, changé ou retiré) : le GIF s'arrête à la dernière image lue, sans
                # être relu depuis le début à chaque coup de la minuterie ; dès la première : plus rien n'est relu
                # (l'image 0 est retenue vide)
                self._reader = None
                self._set_times(self.times[:max(1, self._index + 1)])
                self._index = max(0, self._index)
                break
            img = nxt
            self._index += 1
        if img is not None:
            self._image = img.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        return self._image


def import_background_image(src: str) -> str:
    # Copie l'image choisie dans le dossier de l'application (PNG, 2000 px maximum ; GIF animé tel quel) et renvoie
    # son nom. ValueError : image illisible ou GIF trop lourd ; OSError : copie impossible.
    # Lue avec son orientation : une photo prise en portrait au téléphone (orientation EXIF) est importée droite,
    # comme l'Explorateur et la visionneuse de Windows la montrent
    reader = QImageReader(src)
    if bytes(reader.format()) == b"gif" and reader.imageCount() != 1:
        return copy_animated_image(src)
    reader.setAutoTransform(True)
    # Très grande photo (plus de ≈ 64 millions de pixels : téléphones de 108 ou 200 Mpx) : Qt refuse de
    # la lire en entier (plus de 256 Mo) ; elle est lue déjà réduite, au double de la taille gardée (puis réduite
    # proprement à 2000 px par save_background_qimage)
    size = reader.size()
    box = 2 * BG_IMAGE_MAX_SIDE
    if size.isValid() and max(size.width(), size.height()) > box:
        reader.setScaledSize(size.scaled(QSize(box, box), Qt.KeepAspectRatio))
    img = reader.read()
    if img.isNull():
        raise ValueError("image illisible")
    return save_background_qimage(img)


def _new_image_name(ext: str) -> str:
    stamp = int(datetime.now().timestamp() * 1000)
    name, k = f"bg_{stamp}.{ext}", 2
    while any((d / name).exists() for d in _image_dirs()):
        name, k = f"bg_{stamp}_{k}.{ext}", k + 1      # Jamais deux images sous le même nom
    return name


def copy_animated_image(src: str) -> str:
    # GIF animé : copié tel quel (Qt ne sait pas écrire de GIF : le réduire le figerait)
    if os.path.getsize(src) > BG_GIF_MAX_BYTES:
        raise ImageTooLarge("GIF trop lourd")
    with open(src, "rb") as f:
        return save_animated_bytes(f.read())


def save_animated_bytes(raw: bytes) -> str:
    # Enregistre un GIF animé (ses octets, tels quels) dans le dossier des images et renvoie son nom.
    # ValueError : pas un GIF lisible ; OSError : copie impossible
    if len(raw) > BG_GIF_MAX_BYTES:
        raise ImageTooLarge("GIF trop lourd")
    buf = QBuffer()
    buf.setData(QByteArray(raw))
    buf.open(QIODevice.ReadOnly)
    reader = QImageReader(buf)
    if bytes(reader.format()) != b"gif":
        raise ValueError("image illisible")
    size = reader.size()
    if reader.read().isNull():
        raise ValueError("image illisible")
    # Gardé tel quel, il ne peut pas être réduit comme une autre image : chacune de ses images se décode à chaque
    # dessin, sa surface est donc bornée comme celle des autres images
    if max(size.width(), size.height()) > BG_IMAGE_MAX_SIDE:
        raise ImageTooLarge("GIF trop grand")
    name = _new_image_name("gif")
    last_err: Exception = OSError("copie impossible")
    for d in _image_dirs():
        try:
            d.mkdir(parents=True, exist_ok=True)
            (d / name).write_bytes(raw)
            update_image_record(add_known=[name])
            return name
        except OSError as e:
            last_err = e
    raise OSError(str(last_err))


def save_background_qimage(img: QImage) -> str:
    # Enregistre l'image (PNG, 2000 px maximum) dans le dossier des images et renvoie son nom
    if max(img.width(), img.height()) > BG_IMAGE_MAX_SIDE:
        img = img.scaled(BG_IMAGE_MAX_SIDE, BG_IMAGE_MAX_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    name = _new_image_name("png")
    last_err: Exception = OSError("copie impossible")
    for d in _image_dirs():
        try:
            d.mkdir(parents=True, exist_ok=True)
            if img.save(str(d / name), "PNG"):
                update_image_record(add_known=[name])   # connue de cette copie : seule elle la retirera
                return name
        except OSError as e:
            last_err = e
    raise OSError(str(last_err))
