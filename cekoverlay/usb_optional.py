# Écran USB (EXPÉRIMENTAL) : le dossier usb_screen est facultatif. Retiré, usb_hooks vaut None et l'appli marche
# sans écran USB ; toute autre erreur d'import reste visible
try:
    from cekoverlay.usb_screen import hooks as usb_hooks
except ModuleNotFoundError as e:
    if not (e.name or "").startswith("cekoverlay.usb_screen"):
        raise
    usb_hooks = None
    from cekoverlay.plan import USB_SCREEN_PRESENT
    USB_SCREEN_PRESENT["on"] = False
