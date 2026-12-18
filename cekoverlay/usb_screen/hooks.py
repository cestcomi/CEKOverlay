# Branchements de l'écran USB dans le reste de l'appli, appelés par usb_optional.usb_hooks : lancement, menus de
# l'overlay, « Gérer ▾ » de l'onglet Overlay, onglet Écran USB. Les modules qui ont besoin de l'interface sont lus au
# premier appel (pas d'import circulaire avec la fenêtre de l'overlay).

from cekoverlay.config import clean_usb_screen, profile_overlays, usb_overlay_ids
from cekoverlay.plan import USB_SCREEN_SIZES
from cekoverlay.texts import tr
from cekoverlay.usb_screen import texts as _texts  # textes et aide de l'écran USB, ajoutés à ceux de l'appli

_OUTPUT: list = []
TEXTS = _texts.USB_TEXTS


def start(host) -> None:
    # Au lancement, une fois l'overlay du PC affiché
    if not _OUTPUT:
        from cekoverlay.usb_screen.output import UsbOutput
        _OUTPUT.append(UsbOutput(host))


def output():
    return _OUTPUT[0] if _OUTPUT else None


def state_text(out=None) -> str:
    out = out or output()
    state = out.state() if out is not None else "off"
    port = out.sender.port if out is not None and out.sender is not None else ""
    return tr("usb_state_" + state, port=port) if state == "connected" else tr("usb_state_" + state)


def fill_menu(host, menu) -> None:
    # Sous-menu « Écran USB (EXPÉRIMENTAL) ▸ » du clic droit et de l'icône : état, overlays de l'écran, allumé /
    # éteint, overlay suivant ; grisé pendant que les réglages sont ouverts (ils ont leur copie des réglages)
    from cekoverlay.ui.theme import MENU_STYLE
    out = output()
    if out is None:
        return
    st = clean_usb_screen(host.config["window"].get("usb_screen"))
    sub = menu.addMenu(tr("usb_menu"))
    sub.setStyleSheet(MENU_STYLE)
    sub.setToolTipsVisible(True)
    info = sub.addAction(state_text(out))
    info.setEnabled(False)
    prev = sub.addAction(tr("usb_preview_open"))
    prev.setToolTip(tr("tip_usb_preview"))
    prev.triggered.connect(out.open_preview)          # toujours possible : l'aperçu ne change aucun réglage
    sub.addSeparator()
    send = sub.addAction(tr("usb_send"))
    send.setCheckable(True)
    send.setChecked(st["on"])
    send.triggered.connect(lambda on: out.set_sending(bool(on)))
    acts = [send]
    if st["on"]:
        ids = usb_overlay_ids(host.config)
        cur = out.current_overlay(st)
        sub.addSeparator()
        for oid, name in profile_overlays(host.config):
            if oid in ids:
                a = sub.addAction(name)
                a.setCheckable(True)
                a.setChecked(oid == cur and not st["screen_off"])
                a.triggered.connect(lambda _c=False, o=oid: out.choose_overlay(o))
                acts.append(a)
        sub.addSeparator()
        a = sub.addAction(tr("usb_menu_screen_on" if st["screen_off"] else "usb_menu_screen_off"))
        a.triggered.connect(out.toggle_screen)
        acts.append(a)
        a = sub.addAction(tr("usb_menu_next"))
        a.setEnabled(len(ids) > 1)
        a.triggered.connect(out.next_overlay)
        acts.append(a)
    dlg = host._settings_dialog
    if dlg is not None and dlg.isVisible():
        for a in acts:
            a.setEnabled(False)
        sub.menuAction().setToolTip(tr("tip_usb_menu_disabled"))


def add_manage_actions(ws, menu) -> list:
    # « Gérer ▾ » de l'onglet Overlay : un nouvel overlay à la taille de l'écran USB, couché ou debout
    acts = []
    for size, key in ((USB_SCREEN_SIZES[0], "usb_overlay_new_land"), (USB_SCREEN_SIZES[1], "usb_overlay_new_port")):
        a = menu.addAction(tr(key))
        a.setToolTip(tr("tip_usb_overlay_new"))
        a.triggered.connect(lambda _c=False, s=size: ws.dlg._overlay_add(False, usb_size=list(s)))
        acts.append(a)
    return acts


def settings_tab(dlg):
    # Onglet « Écran USB » des réglages (après Système) : il part avec le dossier de l'écran USB
    from cekoverlay.usb_screen.settings_page import build_usb_tab
    return build_usb_tab(dlg)
