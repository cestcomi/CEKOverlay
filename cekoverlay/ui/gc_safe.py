# Ménage de la mémoire de Python (ramasse-miettes) fait à des moments sûrs
#
# Le ramasse-miettes de Python se déclenche de lui-même, n'importe quand et dans n'importe quel fil : au milieu
# d'une reconstruction de la fenêtre des réglages (Défaire, changement de profil), il peut détruire un élément
# de Qt en cours de remplacement et faire planter Python (« access violation »). Ici, le ménage automatique est
# coupé et fait par une minuterie du fil principal, entre deux événements de Qt, avec les mêmes seuils que Python.

import gc
import time

from PySide6.QtCore import QObject, QTimer

GC_CHECK_MS = 1000          # intervalle entre deux vérifications
GC_FULL_EVERY_S = 60.0      # ménage complet au moins toutes les 60 s (au premier seuil dépassé ensuite)


class SafeGarbageCollector(QObject):
    def __init__(self, parent=None, interval_ms: int = GC_CHECK_MS):
        super().__init__(parent)
        self.threshold = gc.get_threshold()
        self.collections = 0                # nombre de ménages faits (pour les tests)
        self._last_full = time.monotonic()
        gc.disable()
        self.timer = QTimer(self)
        self.timer.setInterval(interval_ms)
        self.timer.timeout.connect(self.check)
        self.timer.start()

    def check(self) -> bool:
        # Même règle que Python : la jeune génération dès que son seuil est dépassé, les plus vieilles quand
        # les leurs le sont aussi ; plus un ménage complet de temps en temps. Renvoie True si un ménage a été fait.
        c0, c1, c2 = gc.get_count()
        t0, t1, t2 = self.threshold
        if c0 <= t0:
            return False
        now = time.monotonic()
        if (t1 and c1 > t1 and t2 and c2 > t2) or now - self._last_full >= GC_FULL_EVERY_S:
            gc.collect(2)
            self._last_full = now
        elif t1 and c1 > t1:
            gc.collect(1)
        else:
            gc.collect(0)
        self.collections += 1
        return True
