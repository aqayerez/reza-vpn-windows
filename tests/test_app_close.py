import queue
import unittest
from unittest.mock import Mock, patch

import app


class AppCloseTests(unittest.TestCase):
    def make_app(self, *, busy=False):
        instance = app.RezaVPNApp.__new__(app.RezaVPNApp)
        instance.root = Mock()
        instance.root.state.return_value = "normal"
        instance.busy = busy
        instance._tray_icon = None
        instance._close_dialog = None
        instance._events = queue.Queue()
        instance._buttons = []
        instance.status_var = Mock()
        return instance

    def test_busy_close_dialog_exit_enables_after_operation_finishes(self):
        instance = self.make_app(busy=True)
        dialog = Mock()
        exit_button = Mock()
        background_button = Mock()
        cancel_button = Mock()
        button_factory = Mock(
            side_effect=[exit_button, background_button, cancel_button]
        )
        with (
            patch("app.tk.Toplevel", return_value=dialog),
            patch("app.ttk.Frame", return_value=Mock()),
            patch("app.ttk.Label", return_value=Mock()),
            patch("app.ttk.Button", button_factory),
        ):
            instance._on_window_close()

        self.assertEqual(button_factory.call_args_list[0].kwargs["state"], "disabled")
        # A completion event is applied through Tk's main-thread event poll.
        instance._events.put(("finished", "Refresh", "Done", None))
        instance._poll_events()
        exit_button.configure.assert_called_once_with(state="normal")

    def test_tray_failure_keeps_window_visible(self):
        instance = self.make_app()
        with patch("tray_support.start_tray", side_effect=RuntimeError("startup failed")), \
             patch.object(app.messagebox, "showerror") as showerror:
            instance._choose_background()
        instance.root.withdraw.assert_not_called()
        showerror.assert_called_once()
        self.assertIn("startup failed", showerror.call_args.args[1])

    def test_background_hides_only_after_tray_success(self):
        instance = self.make_app()
        tray = Mock()
        with patch("tray_support.start_tray", return_value=tray) as start:
            instance._choose_background()
        start.assert_called_once()
        instance.root.withdraw.assert_called_once_with()
        self.assertIs(instance._tray_icon, tray)

    def test_busy_exit_is_refused(self):
        instance = self.make_app(busy=True)
        with patch.object(app.messagebox, "showwarning") as warning:
            instance._exit_app()
        instance.root.destroy.assert_not_called()
        warning.assert_called_once()


if __name__ == "__main__":
    unittest.main()
