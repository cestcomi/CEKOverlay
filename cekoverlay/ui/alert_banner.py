# Alerte des sources de capteurs sur l'overlay : un bandeau orange posé par-dessus les blocs (hors mise en page,
# rien ne bouge), une ligne par alerte, avec « Système… » et ×. Une fois écarté (× ou onglet Système ouvert),
# il devient un petit badge ⚠ dans un coin, tant que l'alerte dure.

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout

from cekoverlay.texts import tr

ALERT_COLOR = "#F59E0B"             # toujours orange (choix de l'utilisateur)
ALERT_BG = "rgba(30, 24, 16, 242)"  # brun très sombre, presque opaque (#1E1810)
ALERT_FONT_PT = 9.0
ALERT_MARGIN = 6                    # écart avec le bord de l'overlay
ALERT_MAX_W = 560                   # largeur maximale du bandeau
ALERT_NARROW_W = 260                # overlay plus étroit : textes courts (texte complet en infobulle)
ALERT_VALUE_OFF_COLOR = "#6B7280"   # « — » d'un capteur dont la source est absente

_BTN_STYLE = (
    f"QToolButton {{ color: {ALERT_COLOR}; background: transparent; border: 1px solid {ALERT_COLOR};"
    " border-radius: 5px; padding: 1px 7px; }"
    " QToolButton:hover { background: rgba(245, 158, 11, 45); }"
)
_CLOSE_STYLE = (
    f"QToolButton {{ color: {ALERT_COLOR}; background: transparent; border: none; padding: 0 3px; font-weight: bold; }}"
    " QToolButton:hover { color: #FFFFFF; }"
)


def _font(bold: bool = False) -> QFont:
    f = QFont("Segoe UI")
    f.setPointSizeF(ALERT_FONT_PT)
    f.setBold(bold)
    return f


class AlertBanner(QFrame):
    # Bandeau : une ligne par alerte ; « Système… » ouvre l'onglet Système, × le réduit en badge
    system_requested = Signal()
    dismissed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("alertBanner")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet(f"#alertBanner {{ background-color: {ALERT_BG}; border: 1px solid {ALERT_COLOR};"
                           " border-radius: 8px; }")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 6, 5, 6)
        lay.setSpacing(8)
        self._lines_lay = QVBoxLayout()
        self._lines_lay.setSpacing(3)
        lay.addLayout(self._lines_lay, 1)
        self.btn_system = QToolButton()
        self.btn_system.setText(tr("btn_alert_system"))
        self.btn_system.setToolTip(tr("tip_alert_system"))
        self.btn_system.setFont(_font())
        self.btn_system.setStyleSheet(_BTN_STYLE)
        self.btn_system.setCursor(Qt.PointingHandCursor)
        self.btn_system.setFocusPolicy(Qt.NoFocus)
        self.btn_system.clicked.connect(self.system_requested)
        lay.addWidget(self.btn_system, 0, Qt.AlignVCenter)
        self.btn_close = QToolButton()
        self.btn_close.setText("×")
        self.btn_close.setToolTip(tr("tip_alert_close"))
        self.btn_close.setFont(_font(True))
        self.btn_close.setStyleSheet(_CLOSE_STYLE)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setFocusPolicy(Qt.NoFocus)
        self.btn_close.clicked.connect(self.dismissed)
        lay.addWidget(self.btn_close, 0, Qt.AlignTop)
        self.labels: list[QLabel] = []
        self._shown: tuple = ()
        self.hide()

    def retranslate(self):
        self.btn_system.setText(tr("btn_alert_system"))
        self.btn_system.setToolTip(tr("tip_alert_system"))
        self.btn_close.setToolTip(tr("tip_alert_close"))

    def set_lines(self, lines: list[tuple[str, str]]):
        # lines = [(texte affiché, infobulle)] ; ne refait les étiquettes que si le contenu change
        sig = tuple(lines)
        if sig == self._shown:
            return
        self._shown = sig
        for lbl in self.labels:
            self._lines_lay.removeWidget(lbl)
            lbl.deleteLater()
        self.labels = []
        for text, tip in lines:
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            lbl.setFont(_font())
            lbl.setToolTip(tip if tip != text else "")
            lbl.setStyleSheet(f"color: {ALERT_COLOR}; background: transparent; border: none;")
            self._lines_lay.addWidget(lbl)
            self.labels.append(lbl)

    def texts(self) -> list[str]:
        return [lbl.text() for lbl in self.labels]


class AlertBadge(QToolButton):
    # Badge ⚠ (« ⚠ 2 » s'il y a plusieurs alertes) : détail en infobulle, clic = onglet Système
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("alertBadge")
        self.setFont(_font(True))
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(
            f"#alertBadge {{ color: {ALERT_COLOR}; background-color: {ALERT_BG}; border: 1px solid {ALERT_COLOR};"
            " border-radius: 9px; padding: 1px 7px; }"
            " #alertBadge:hover { background-color: rgba(70, 48, 14, 245); }"
        )
        self.hide()

    def set_alerts(self, details: list[str]):
        # Vide sans alerte : le « ⚠ », absent des polices de l'overlay, fait charger à Qt ses polices de remplacement
        # (≈ 0,3 s), à ne pas payer au lancement pour un badge caché. Rien n'est refait quand rien n'a changé
        # (appelé à chaque relecture des capteurs)
        text = "" if not details else "⚠" if len(details) == 1 else f"⚠ {len(details)}"
        tip = "\n".join(details + ["", tr("tip_alert_badge")]) if details else ""
        if text == self.text() and tip == self.toolTip():
            return
        self.setText(text)
        self.setToolTip(tip)
        self.adjustSize()
