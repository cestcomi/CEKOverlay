# Images de l'écran USB : l'overlay dessiné devient une image de l'écran (portrait 320 × 480, RGB565) ; seules les
# zones changées depuis l'image précédente sont envoyées, en commandes de 12 800 pixels au plus

from PySide6.QtGui import QImage, QTransform

from cekoverlay.usb_screen import protocol as P

LINE_BYTES = P.PANEL_W * P.BYTES_PER_PIXEL
TILE = 4                            # côté des carrés comparés (pixels) : peu de pixels inutiles, calcul court


def panel_bytes(img: QImage, rotate: int) -> bytes:
    # Image de l'overlay (déjà sur fond opaque) tournée de rotate degrés : octets de l'écran, ligne par ligne
    if rotate % 360:
        img = img.transformed(QTransform().rotate(rotate))
    out = img.convertToFormat(QImage.Format_RGB16)
    if out.width() != P.PANEL_W or out.height() != P.PANEL_H or out.bytesPerLine() != LINE_BYTES:
        raise ValueError(f"image de {out.width()} × {out.height()} pour un écran de {P.PANEL_W} × {P.PANEL_H}")
    return bytes(out.constBits())


def changed_rects(before: bytes | None, after: bytes, tile: int = TILE) -> list[tuple[int, int, int, int]]:
    # Rectangles (x, y, w, h) qui couvrent les pixels changés, à la tuile près : les tuiles changées d'une rangée
    # sont réunies en bandes, puis les bandes identiques de rangées voisines en rectangles
    if before is None:
        return [(0, 0, P.PANEL_W, P.PANEL_H)]
    cols = (P.PANEL_W + tile - 1) // tile
    open_: dict = {}
    done = []
    for y0 in range(0, P.PANEL_H, tile):
        y1 = min(y0 + tile, P.PANEL_H)
        dirty = [False] * cols
        for y in range(y0, y1):
            a = before[y * LINE_BYTES:(y + 1) * LINE_BYTES]
            b = after[y * LINE_BYTES:(y + 1) * LINE_BYTES]
            if a == b:
                continue
            for c in range(cols):
                if not dirty[c]:
                    d, f = c * tile * 2, min((c + 1) * tile, P.PANEL_W) * 2
                    if a[d:f] != b[d:f]:
                        dirty[c] = True
        bands = []
        c = 0
        while c < cols:
            if dirty[c]:
                start = c
                while c + 1 < cols and dirty[c + 1]:
                    c += 1
                bands.append((start, c))
            c += 1
        nxt = {}
        for band in bands:
            r = open_.pop(band, None)
            if r is not None:
                r[1] = y1
                nxt[band] = r
            else:
                nxt[band] = [y0, y1]
        done.extend(open_.items())
        open_ = nxt
    done.extend(open_.items())
    rects = []
    for (c0, c1), (y0, y1) in done:
        x0, x1 = c0 * tile, min((c1 + 1) * tile, P.PANEL_W)
        rects.append((x0, y0, x1 - x0, y1 - y0))
    return rects


def split(rects, max_px: int = P.MAX_PIXELS_PER_COMMAND) -> list[tuple[int, int, int, int]]:
    # Chaque rectangle coupé en bandes horizontales de max_px pixels au plus
    out = []
    for x, y, w, h in rects:
        lines = max(1, max_px // w)
        for dy in range(0, h, lines):
            out.append((x, y + dy, w, min(lines, h - dy)))
    return out


def commands(frame: bytes, rects) -> list[bytes]:
    # Une commande par rectangle (déjà découpé) : l'envoi les écrit une à une
    return [P.image(x, y, w, h, b"".join(frame[(y + k) * LINE_BYTES + x * 2:(y + k) * LINE_BYTES + (x + w) * 2]
                                         for k in range(h)))
            for x, y, w, h in rects]
