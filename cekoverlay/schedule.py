# Programmation des overlays : à une heure et des jours donnés, le profil affiche un de ses overlays

import re
from datetime import datetime, time, timedelta

from cekoverlay.texts import WEEKDAY_NAMES, get_language, tr

SCHEDULE_MAX = 48                       # alarmes d'un profil, au plus
SCHEDULE_TICK_MS = 15_000               # vérification toutes les 15 s (et donc au plus 15 s après un réveil)
SCHEDULE_FIRST_MS = 3_000               # première vérification, une fois l'overlay posé : rattrape l'alarme manquée
ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]        # lundi = 0, comme datetime.weekday()
_TIME_RE = re.compile(r"(\d{1,2}):(\d{2})", re.ASCII)      # chiffres latins seulement
_ID_RE = re.compile(r"[a-z0-9]{1,16}")  # identifiant d'un overlay (OVERLAY_ID_RE de config.py)
USB_OFF = "off"                         # alarme de l'écran USB qui l'éteint (jamais l'identifiant d'un overlay)
SEEN_KEYS = ("seen", "seen_usb")        # dernière alarme faite : écran du PC, écran USB


def clean_schedule(raw) -> dict:
    # Programmation d'un profil : {"alarms": [{time « HH:MM », days, overlay, on}], "seen": « AAAA-MM-JJTHH:MM »,
    # "seen_usb": idem}. « seen » est l'heure de la dernière alarme prise en compte : une alarme plus ancienne n'est
    # jamais rejouée. Une alarme vers un overlay de l'écran USB (ou USB_OFF) agit sur l'écran USB (« seen_usb »)
    src = raw if isinstance(raw, dict) else {}
    alarms = []
    for e in src.get("alarms") if isinstance(src.get("alarms"), list) else []:
        if not isinstance(e, dict):
            continue
        m = _TIME_RE.fullmatch(str(e.get("time", "")))
        oid = e.get("overlay")
        if m is None or int(m[1]) > 23 or int(m[2]) > 59 or not isinstance(oid, str) or not _ID_RE.fullmatch(oid):
            continue
        days = e.get("days") if isinstance(e.get("days"), list) else []
        alarms.append({"time": f"{int(m[1]):02d}:{m[2]}",
                       "days": sorted({d for d in days if type(d) is int and 0 <= d <= 6}),
                       "overlay": oid, "on": bool(e.get("on", True))})
        if len(alarms) >= SCHEDULE_MAX:
            break
    out = {"alarms": alarms}
    for key in SEEN_KEYS:
        seen = src.get(key)
        try:
            # Heure locale du PC, sans fuseau : une heure avec fuseau ne se compare pas à maintenant
            out[key] = datetime.fromisoformat(seen).replace(tzinfo=None).isoformat(timespec="minutes") \
                if isinstance(seen, str) and seen else ""
        except ValueError:
            out[key] = ""
    return out


def settle_seen(old: dict, new: dict, overlay_ids, now: datetime | None = None, key: str = "seen") -> None:
    # Alarmes changées : les alarmes passées sont tenues pour faites (une alarme réglée sur une heure déjà passée ne
    # joue pas), sauf celle qui attendait déjà (arrivée réglages ouverts) et qui est encore la dernière passée
    now = now or datetime.now()
    old_seen = (old or {}).get(key) or ""
    keep = False
    before = last_alarm((old or {}).get("alarms") or [], overlay_ids, now)
    if before is not None and old_seen and before[0].isoformat(timespec="minutes") > old_seen:
        after = last_alarm(new.get("alarms") or [], overlay_ids, now)
        keep = after is not None and after[0] == before[0] and after[1]["overlay"] == before[1]["overlay"]
    new[key] = old_seen if keep else now.isoformat(timespec="minutes")


def settle_all(old: dict, new: dict, pc_ids, usb_ids, now: datetime | None = None) -> None:
    # settle_seen pour les deux écrans : celui du PC (ses overlays), l'écran USB (ses overlays et USB_OFF)
    settle_seen(old, new, set(pc_ids), now)
    settle_seen(old, new, set(usb_ids) | {USB_OFF}, now, "seen_usb")


def seen_not_ahead(sched: dict, now: datetime, key: str = "seen") -> str:
    # « seen » plus tard que maintenant (horloge du PC reculée) vaut maintenant : les alarmes rejouent dès demain.
    # Une heure de recul au plus (passage à l'heure d'hiver) le laisse tel quel : les alarmes de l'heure qui se
    # répète ne rejouent pas
    now_s = now.isoformat(timespec="minutes")
    seen = sched.get(key) or ""
    if seen > now_s:
        try:
            ahead = datetime.fromisoformat(seen) - now
        except ValueError:
            ahead = None
        if ahead is None or ahead > timedelta(hours=1):
            sched[key] = now_s
    return sched.get(key) or ""


def _when(entry: dict, day) -> datetime:
    h, m = entry["time"].split(":")
    return datetime.combine(day, time(int(h), int(m)))


def _usable(entry: dict, overlay_ids) -> bool:
    return entry.get("on") and entry.get("days") and entry.get("overlay") in overlay_ids


def alarm_when_text(when: datetime, now: datetime) -> str:
    # « aujourd'hui à 20:00 », « demain à 07:30 », « mardi à 20:00 »
    hm = when.strftime("%H:%M")
    delta = (when.date() - now.date()).days
    if delta == 0:
        return tr("sched_today_at", time=hm)
    if delta == 1:
        return tr("sched_tomorrow_at", time=hm)
    names = WEEKDAY_NAMES.get(get_language(), WEEKDAY_NAMES["en"])
    return tr("sched_day_at", day=names[when.weekday()], time=hm)


def drop_overlay_alarms(sched, oid: str) -> int:
    # Overlay supprimé : ses alarmes partent avec lui ; renvoie leur nombre
    if not isinstance(sched, dict) or not isinstance(sched.get("alarms"), list):
        return 0
    kept = [a for a in sched["alarms"] if not (isinstance(a, dict) and a.get("overlay") == oid)]
    n = len(sched["alarms"]) - len(kept)
    sched["alarms"] = kept
    return n


def overlay_alarm_count(sched, oid: str) -> int:
    alarms = sched.get("alarms") if isinstance(sched, dict) else None
    return sum(1 for a in alarms or [] if isinstance(a, dict) and a.get("overlay") == oid)


def last_alarm(alarms: list, overlay_ids, now: datetime) -> tuple[datetime, dict] | None:
    # Dernière alarme active passée (sur 8 jours) : (son heure, l'alarme) ; à la même heure, la première de la liste
    best = None
    for e in alarms:
        if not _usable(e, overlay_ids):
            continue
        for back in range(8):
            day = now.date() - timedelta(days=back)
            t = _when(e, day)
            if day.weekday() in e["days"] and t <= now:
                if best is None or t > best[0]:
                    best = (t, e)
                break
    return best


def next_alarm(alarms: list, overlay_ids, now: datetime) -> tuple[datetime, dict] | None:
    # Prochaine alarme active (sur 8 jours) : (son heure, l'alarme)
    best = None
    for e in alarms:
        if not _usable(e, overlay_ids):
            continue
        for ahead in range(8):
            day = now.date() + timedelta(days=ahead)
            t = _when(e, day)
            if day.weekday() in e["days"] and t > now:
                if best is None or t < best[0]:
                    best = (t, e)
                break
    return best
