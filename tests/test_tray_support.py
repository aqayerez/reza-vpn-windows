import sys
import types
import unittest
from unittest.mock import patch

import tray_support


class TraySupportTests(unittest.TestCase):
    def make_modules(self, *, startup=True, visible=True, run_error=None):
        icon_holder = {}

        class Item:
            def __init__(self, text, action, **kwargs):
                self.text = text
                self.action = action
                self.kwargs = kwargs

        class Icon:
            def __init__(self, name, image, title, menu):
                self.name, self.image, self.title, self.menu = name, image, title, menu
                self._visible = False
                self.show_result = visible
                self.stopped = False
                icon_holder["icon"] = self

            @property
            def visible(self):
                return self._visible

            @visible.setter
            def visible(self, value):
                if not value or self.show_result:
                    self._visible = value

            def run_detached(self, setup=None):
                if run_error:
                    raise run_error
                if startup:
                    setup(self)

            def stop(self):
                self.stopped = True

        pystray = types.ModuleType("pystray")
        pystray.MenuItem = Item
        pystray.Menu = lambda *items: items
        pystray.Icon = Icon
        pil = types.ModuleType("PIL")
        pil.__path__ = []
        artwork = object()

        class SourceImage:
            def convert(self, mode):
                self.mode = mode
                return artwork

        pil.Image = types.SimpleNamespace(open=lambda stream: SourceImage())
        self.artwork = artwork
        return pystray, pil, icon_holder

    def test_icon_reports_ready_and_has_restore_and_exit_menu(self):
        pystray, pil, holder = self.make_modules()
        called = []
        with patch.dict(sys.modules, {"pystray": pystray, "PIL": pil}):
            icon = tray_support.start_tray(lambda: called.append("restore"), lambda: called.append("exit"))
        self.assertIs(icon, holder["icon"])
        self.assertIs(icon.image, self.artwork)
        self.assertEqual([item.text for item in icon.menu], ["Restore Reza VPN", "Exit app"])
        for item in icon.menu:
            item.action(icon, item)
        self.assertEqual(called, ["restore", "exit"])

    def test_startup_timeout_stops_icon_and_fails_closed(self):
        pystray, pil, holder = self.make_modules(startup=False)
        with patch.dict(sys.modules, {"pystray": pystray, "PIL": pil}):
            with self.assertRaisesRegex(tray_support.TrayStartupError, "stay open"):
                tray_support.start_tray(lambda: None, lambda: None, timeout=0)
        self.assertTrue(holder["icon"].stopped)

    def test_invisible_icon_is_not_accepted(self):
        pystray, pil, holder = self.make_modules(visible=False)
        with patch.dict(sys.modules, {"pystray": pystray, "PIL": pil}):
            with self.assertRaisesRegex(tray_support.TrayStartupError, "could not be shown"):
                tray_support.start_tray(lambda: None, lambda: None)
        self.assertTrue(holder["icon"].stopped)

    def test_start_exception_is_reported_and_stopped(self):
        pystray, pil, holder = self.make_modules(run_error=OSError("no notification area"))
        with patch.dict(sys.modules, {"pystray": pystray, "PIL": pil}):
            with self.assertRaisesRegex(tray_support.TrayStartupError, "no notification area"):
                tray_support.start_tray(lambda: None, lambda: None)
        self.assertTrue(holder["icon"].stopped)


if __name__ == "__main__":
    unittest.main()
