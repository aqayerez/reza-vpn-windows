"""Window close and system-tray lifecycle."""
import tkinter as tk
from tkinter import messagebox, ttk


class CloseLifecycle:
    def _on_window_close(self) -> None:
        if self._close_dialog is not None:
            self._close_dialog.lift()
            return
        dialog = tk.Toplevel(self.root)
        self._close_dialog = dialog
        dialog.title("Close Reza VPN")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.protocol("WM_DELETE_WINDOW", self._cancel_close)
        body = ttk.Frame(dialog, padding=18)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="What would you like to do?", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(
            body,
            text=("Run in background keeps this control panel available from the system tray. "
                  "Exiting closes Reza VPN but does not disconnect Cloudflare WARP."),
            wraplength=390, justify="left",
        ).pack(anchor="w", pady=(8, 14))
        row = ttk.Frame(body)
        row.pack(fill="x")
        self._close_exit_button = ttk.Button(
            row,
            text="Exit app",
            command=self._choose_exit,
            state="disabled" if self.busy else "normal",
        )
        self._close_exit_button.pack(side="left", padx=(0, 8))
        ttk.Button(row, text="Run in background", command=self._choose_background).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="Cancel", command=self._cancel_close).pack(side="right")
        if self.busy:
            ttk.Label(body, text="An operation is still running. Exit is disabled until it finishes.", wraplength=390).pack(anchor="w", pady=(12, 0))
        dialog.grab_set()
        dialog.focus_set()

    def _sync_close_dialog_exit_state(self) -> None:
        """Keep the open close dialog's Exit control in sync with operation state."""
        button = getattr(self, "_close_exit_button", None)
        if button is not None:
            button.configure(state="disabled" if self.busy else "normal")

    def _close_dialog_done(self) -> None:
        dialog, self._close_dialog = self._close_dialog, None
        self._close_exit_button = None
        if dialog is not None:
            try:
                dialog.grab_release()
                dialog.destroy()
            except tk.TclError:
                pass

    def _cancel_close(self) -> None:
        self._close_dialog_done()

    def _choose_background(self) -> None:
        self._close_dialog_done()
        if self._tray_icon is None:
            try:
                from tray_support import start_tray

                self._tray_icon = start_tray(
                    on_restore=lambda: self._events.put(("restore",)),
                    on_exit=lambda: self._events.put(("tray_exit",)),
                )
            except Exception as exc:
                messagebox.showerror(
                    "System tray unavailable",
                    f"Could not confirm a working tray icon. Reza VPN will stay open.\n\n{exc}",
                    parent=self.root,
                )
                return
        self.root.withdraw()

    def _choose_exit(self) -> None:
        self._close_dialog_done()
        self._exit_app()

    def _exit_app(self) -> None:
        if self.busy:
            if self.root.state() == "withdrawn":
                self.root.deiconify()
            messagebox.showwarning(
                "Operation still running",
                "Reza VPN will remain open until its current operation finishes. You can choose Exit app again afterward.",
                parent=self.root,
            )
            return
        icon, self._tray_icon = self._tray_icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass
        self.root.destroy()

