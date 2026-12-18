# Minuterie commune des modèles animés. Chaque dessin animé (jauge, graphique, jauge linéaire, cadre d'un bloc,
# horloge, image GIF, vignette survolée de la fenêtre des modèles) s'inscrit avec sa propre cadence ; la minuterie
# s'arrête quand rien n'est inscrit, passe au ralenti (2 coups d'œil par seconde) quand aucun dessin inscrit n'est
# visible, et sa cadence baisse toute seule quand le processus dépasse le plafond de processeur.
import time
from contextlib import contextmanager

from PySide6.QtCore import QObject, Qt, QTimer

ANIM_BASE_FPS = 15                          # cadence la plus haute
ANIM_CPU_CAP = 0.10                         # plafond : part d'un cœur pour tout le processus
ANIM_LEVELS = (1.0, 2 / 3, 1 / 3, 2 / 15)   # 15, 10, 5, 2 images par seconde au plus
ANIM_CPU_LOW = 0.55                         # sous 55 % du plafond, la cadence remonte d'un cran
ANIM_WINDOW_S = 2.0                         # durée de chaque mesure du processeur
ANIM_IDLE_MS = 500                          # dessins inscrits mais cachés : un coup d'œil deux fois par seconde

# Modèles animés de chaque sorte de dessin et leur cadence (images par seconde) ; chaque fichier de modèles y
# inscrit les siens
ANIMATED_MODELS: dict[str, dict[str, float]] = {"gauge": {}, "graph": {}, "linear": {}, "frame": {},
                                                    "clock": {}}


class AnimationClock(QObject):
    def __init__(self):
        super().__init__()
        self._items: dict[int, list] = {}          # id -> [widget, cadence, instant du dernier dessin]
        self._hooked: set[int] = set()             # dessins dont la destruction est déjà suivie
        self.enabled = True
        self.level = 0                             # rang dans ANIM_LEVELS
        self._t0 = time.perf_counter()
        self._c0 = time.process_time()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def register(self, w, fps: float):
        key = id(w)
        if key not in self._hooked:              # une seule fois par dessin, même retiré puis réinscrit
            self._hooked.add(key)
            w.destroyed.connect(lambda *_a, k=key: self._forget(k))
        self._items[key] = [w, float(fps), 0.0]
        if self.enabled and not self._timer.isActive():
            self._t0, self._c0 = time.perf_counter(), time.process_time()
            self._timer.start(int(1000 / ANIM_BASE_FPS))

    def _forget(self, key: int):
        self._items.pop(key, None)
        self._hooked.discard(key)

    def unregister(self, w):
        self._items.pop(id(w), None)

    def follow(self, w, kind: str, style: str):
        # Inscrit le dessin si son modèle est animé, le retire sinon
        fps = ANIMATED_MODELS.get(kind, {}).get(style)
        if fps:
            self.register(w, fps)
        else:
            self.unregister(w)

    def registered(self) -> int:
        return len(self._items)

    def running(self) -> bool:
        return self._timer.isActive()

    def set_enabled(self, on: bool):
        on = bool(on)
        if on == self.enabled:
            return
        self.enabled = on
        if not on:
            self._timer.stop()
        elif self._items:
            self._timer.start(int(1000 / ANIM_BASE_FPS))
        for w, _f, _l in list(self._items.values()):
            try:
                w.update()                         # image figée, ou reprise du mouvement
            except RuntimeError:
                pass

    def fps_cap(self) -> float:
        return ANIM_BASE_FPS * ANIM_LEVELS[self.level]

    def note_cpu(self, cpu: float):
        # Une mesure de plus : la cadence baisse d'un cran au-dessus du plafond, remonte bien en dessous
        if cpu > ANIM_CPU_CAP and self.level < len(ANIM_LEVELS) - 1:
            self.level += 1
        elif cpu < ANIM_CPU_CAP * ANIM_CPU_LOW and self.level > 0:
            self.level -= 1

    def _measure(self, now: float):
        dt = now - self._t0
        if dt < ANIM_WINDOW_S:
            return
        cpu = (time.process_time() - self._c0) / dt
        self._t0, self._c0 = now, time.process_time()
        self.note_cpu(cpu)

    def _tick(self):
        if not self.enabled or not self._items:
            self._timer.stop()                     # plus rien d'animé : la minuterie s'arrête
            return
        now = time.perf_counter()
        self._measure(now)
        busy = False
        factor = ANIM_LEVELS[self.level]
        for item in list(self._items.values()):
            w, fps, last = item
            try:
                # Fenêtre jamais montrée (overlay de l'écran USB) : elle est dessinée à la demande, pas ici
                if not w.isVisible() or not w.window().isVisible() \
                        or w.window().testAttribute(Qt.WA_DontShowOnScreen):
                    continue
            except RuntimeError:
                continue
            busy = True
            period = 1.0 / max(0.5, fps * factor)
            if now - last >= period - 0.004:
                # Prochaine image comptée depuis l'image prévue (pas depuis ce tic) : une cadence qui ne tombe pas sur
                # les tics de la minuterie (10 images/s sur des tics de 66 ms) garde sa moyenne
                item[2] = last + period if now - last < 2 * period else now
                upd = getattr(w, "anim_update", None)
                upd() if callable(upd) else w.update()
        want = int(1000 / ANIM_BASE_FPS) if busy else ANIM_IDLE_MS
        if self._timer.interval() != want:
            self._timer.setInterval(want)


_CLOCK: list = []
_FROZEN: list = []


def anim_clock() -> AnimationClock:
    if not _CLOCK:
        _CLOCK.append(AnimationClock())
    return _CLOCK[0]


def anim_time() -> float:
    # Instant des dessins animés ; figé à 0 quand les animations sont coupées (chaque modèle a son image fixe)
    return time.monotonic() if anim_clock().enabled and not _FROZEN else 0.0


@contextmanager
def frozen_animations(on: bool = True):
    # Dessin fait pendant ce bloc avec l'image fixe de chaque modèle animé (écran USB sans animations)
    if on:
        _FROZEN.append(True)
    try:
        yield
    finally:
        if on:
            _FROZEN.pop()
