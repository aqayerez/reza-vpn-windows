"""Windows notification-area icon creation with startup verification."""
from __future__ import annotations

import threading


class TrayStartupError(RuntimeError):
    """The notification-area icon could not be confirmed visible."""


def start_tray(on_restore, on_exit, timeout: float = 5.0):
    """Create and start a real tray icon, returning only after it reports ready."""
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise TrayStartupError(
            "The system-tray support is unavailable. Keep Reza VPN open and reinstall the current app package."
        ) from exc

    image = Image.new("RGBA", (64, 64), (23, 105, 170, 255))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((5, 5, 59, 59), radius=13, fill=(23, 105, 170, 255))
    draw.text((17, 15), "R", fill=(255, 255, 255, 255), stroke_width=1)

    ready = threading.Event()
    startup_error: list[Exception] = []

    def setup(tray_icon) -> None:
        # pystray's custom setup callback must explicitly publish the icon.
        try:
            tray_icon.visible = True
            if not tray_icon.visible:
                raise RuntimeError("the notification-area backend did not show the icon")
        except Exception as exc:
            startup_error.append(exc)
        finally:
            ready.set()

    menu = pystray.Menu(
        pystray.MenuItem("Restore Reza VPN", lambda icon, item: on_restore(), default=True),
        pystray.MenuItem("Exit app", lambda icon, item: on_exit()),
    )
    icon = pystray.Icon("RezaVPN", image, "Reza VPN", menu)
    try:
        icon.run_detached(setup=setup)
        if not ready.wait(timeout):
            raise TrayStartupError(
                "Windows did not confirm the tray icon became available. Reza VPN will stay open."
            )
        if startup_error:
            raise TrayStartupError(
                f"The tray icon could not be shown: {startup_error[0]}. Reza VPN will stay open."
            )
        if not icon.visible:
            raise TrayStartupError(
                "The tray icon did not become visible. Reza VPN will stay open."
            )
    except Exception as exc:
        try:
            icon.stop()
        except Exception:
            pass
        if isinstance(exc, TrayStartupError):
            raise
        raise TrayStartupError(
            f"Could not start the system-tray icon: {exc}. Reza VPN will stay open."
        ) from exc
    return icon
