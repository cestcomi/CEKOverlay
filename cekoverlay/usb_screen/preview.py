# Fenêtre « Aperçu de l'écran USB » : ce que l'écran USB montre (ou montrerait), pixel pour pixel, mis à jour chaque
# seconde par la sortie ; elle marche aussi sans écran branché et sans envoi coché

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from cekoverlay.texts import tr
from cekoverlay.ui.theme import INFO_TEXT_STYLE, app_tray_icon

BADGE_STYLE = "background: #E8590C; color: white; font-weight: bold; padding: 2px 8px; border-radius: 4px;"
BEZEL_STYLE = "background: #000000; border: 10px solid #20242C; border-radius: 6px;"


class UsbPreview(QWidget):
    def __init__(self, output):
        super().__init__(None, Qt.Window | Qt.WindowCloseButtonHint | Qt.WindowMinimizeButtonHint)
        self.output = output
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setWindowTitle(tr("usb_preview_title"))
        self.setWindowIcon(app_tray_icon())
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 10, 12, 12)
        v.setSpacing(8)
        head = QHBoxLayout()
        badge = QLabel(tr("usb_badge"))
        badge.setStyleSheet(BADGE_STYLE)
        head.addWidget(badge)
        self.state = QLabel()
        self.state.setStyleSheet(INFO_TEXT_STYLE)
        head.addWidget(self.state, 1)
        v.addLayout(head)
        # Le cadre noir figure le bord de l'écran ; l'image y est à sa taille réelle (480 × 320 ou 320 × 480)
        self.screen_lbl = QLabel()
        self.screen_lbl.setAlignment(Qt.AlignCenter)
        self.screen_lbl.setStyleSheet(BEZEL_STYLE)
        v.addWidget(self.screen_lbl, 0, Qt.AlignCenter)
        self.note = QLabel(tr("usb_preview_note"))
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: #8D99AE; background: transparent;")
        v.addWidget(self.note)

    def show_image(self, img: QImage, state: str) -> None:
        pix = QPixmap.fromImage(img)
        pix.setDevicePixelRatio(self.devicePixelRatioF())     # un pixel de l'écran USB = un pixel du PC
        self.screen_lbl.setPixmap(pix)
        self.state.setText(state)

    def closeEvent(self, e):
        if self.output.preview is self:
            self.output.preview = None
        super().closeEvent(e)
