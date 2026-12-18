# Protocole série du Turing Smart Screen 3,5″ « révision A » (USB35INCHIPS / USB35INCHIPSV2), écrit d'après la
# description publique du protocole. Chaque commande commence par un en-tête de 6 octets : quatre coordonnées de
# 10 bits (x, y, ex, ey, coins inclus) tassées dans 5 octets, puis le code de la commande. L'écran est en portrait
# 320 × 480 : un affichage couché se fait en tournant l'image avant de l'envoyer.

PANEL_W, PANEL_H = 320, 480
BYTES_PER_PIXEL = 2                 # RGB565, octet de poids faible d'abord
MAX_PIXELS_PER_COMMAND = 12800      # au-delà, l'écran abîme l'image
RATE_BYTES_S = 165_000              # ce que l'écran dessine par seconde (mesuré sur un vrai écran)

HELLO = 69
RESET = 101
CLEAR = 102
SCREEN_OFF = 108
SCREEN_ON = 109
BRIGHTNESS = 110
ORIENTATION = 121
DISPLAY_BITMAP = 197

ORIENTATION_PACKET = 16             # la commande d'orientation est un paquet de 16 octets
OPEN_PAUSE_S = 0.05                 # entre les commandes d'ouverture, comme le logiciel essayé sur ce modèle
PORTRAIT = 0


def header(x: int, y: int, ex: int, ey: int, cmd: int) -> bytes:
    for v in (x, y, ex, ey):
        if not 0 <= v < 1024:
            raise ValueError(f"coordonnée hors bornes : {v}")
    return bytes((x >> 2, ((x & 3) << 6) | (y >> 4), ((y & 15) << 4) | (ex >> 6), ((ex & 63) << 2) | (ey >> 8),
                  ey & 255, cmd))


def read_header(b: bytes) -> tuple[int, int, int, int, int]:
    # Inverse de header : (x, y, ex, ey, code)
    return ((b[0] << 2) | (b[1] >> 6), ((b[1] & 63) << 4) | (b[2] >> 4), ((b[2] & 15) << 6) | (b[3] >> 2),
            ((b[3] & 3) << 8) | b[4], b[5])


def simple(cmd: int) -> bytes:
    return header(0, 0, 0, 0, cmd)


def hello() -> bytes:
    # Six fois le code 69 : le Turing 3,5″ d'origine se tait, ses clones répondent
    return bytes((HELLO,) * 6)


def brightness(percent: int) -> bytes:
    # 0 à 100 % ; l'écran attend la valeur inversée (0 = le plus lumineux)
    percent = max(0, min(100, int(percent)))
    return header(255 - round(percent * 2.55), 0, 0, 0, BRIGHTNESS)


def orientation_portrait() -> bytes:
    # L'écran reste en portrait : la rotation de l'image se fait avant l'envoi
    packet = bytearray(simple(ORIENTATION))
    packet += bytes((PORTRAIT + 100, PANEL_W >> 8, PANEL_W & 255, PANEL_H >> 8, PANEL_H & 255))
    return bytes(packet + bytes(ORIENTATION_PACKET - len(packet)))


def image(x: int, y: int, w: int, h: int, pixels: bytes) -> bytes:
    # Rectangle de w × h pixels posé en (x, y) ; pixels : w × h × 2 octets RGB565
    if len(pixels) != w * h * BYTES_PER_PIXEL:
        raise ValueError("taille des pixels incohérente")
    return header(x, y, x + w - 1, y + h - 1, DISPLAY_BITMAP) + pixels
