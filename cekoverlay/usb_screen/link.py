# Lien vers l'écran : un port COM (Windows reconnaît l'écran avec son propre pilote) ou le simulateur des essais
# (connexion réseau locale). pyserial ouvre les deux.

try:
    import serial
    from serial.tools import list_ports
except ImportError:                     # pyserial absent : l'écran USB dit qu'il ne peut pas s'ouvrir
    serial = list_ports = None

SIMULATOR_URL = "socket://localhost:5722"
CHUNK = 2560                            # octets par écriture : une grande écriture d'un coup fige le vrai écran
WRITE_TIMEOUT_S = 10                    # écran qui n'avale plus rien pendant 10 s : figé
SCREEN_VID, SCREEN_PID = 0x1A86, 0x5722
SERIAL_PREFIX = "USB35INCHIPS"          # numéro de série de la révision A (la révision B a le même VID / PID)


class LinkBusy(Exception):
    """Port pris par un autre programme (le logiciel du fabricant, le plus souvent)."""


def available() -> bool:
    return serial is not None


def find_screens() -> list[str]:
    # Ports des écrans Turing 3,5″ révision A branchés (« COM3 »…)
    if list_ports is None:
        return []
    try:
        return sorted(p.device for p in list_ports.comports()
                      if p.vid == SCREEN_VID and p.pid == SCREEN_PID
                      and (p.serial_number or "").upper().startswith(SERIAL_PREFIX))
    except Exception:
        return []


def port_list() -> list[dict]:
    # Tous les ports COM de Windows, pour le rapport (un écran d'une autre révision s'y reconnaît)
    if list_ports is None:
        return []
    try:
        return [{"device": p.device, "description": p.description or "", "vid": p.vid, "pid": p.pid,
                 "serial": p.serial_number or "", "maker": p.manufacturer or ""}
                for p in sorted(list_ports.comports(), key=lambda p: p.device)]
    except Exception:
        return []


def open_link(port: str):
    # port : « COM3 » ou « sim » ; 115 200 bauds, RTS / CTS et DTR comme le veut l'écran (en USB la vitesse n'est
    # qu'une étiquette)
    if serial is None:
        raise RuntimeError("pyserial manque")
    url = SIMULATOR_URL if port == "sim" else port
    try:
        ln = serial.serial_for_url(url, baudrate=115200, rtscts=True, timeout=1, write_timeout=WRITE_TIMEOUT_S)
    except serial.SerialException as e:
        text = str(e).lower()
        if any(w in text for w in ("denied", "refus", "permission", "errno 13", "(5,")):
            raise LinkBusy(str(e)) from e
        raise
    if port != "sim":
        ln.dtr = True
    return ln


def write(ln, data: bytes) -> None:
    # Une commande, par petits morceaux, puis attendre que tout soit parti
    for i in range(0, len(data), CHUNK):
        ln.write(data[i:i + CHUNK])
    ln.flush()


def is_timeout(e: Exception) -> bool:
    return serial is not None and isinstance(e, serial.SerialTimeoutException)
