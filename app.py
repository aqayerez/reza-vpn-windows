"""A small consent-first Windows front end for Cloudflare's official WARP CLI."""
from __future__ import annotations

import platform
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import controller
import icon_assets
import installer
from close_lifecycle import CloseLifecycle

APP_TITLE = "Reza VPN"
DISCLAIMER = (
    "This app requests Cloudflare WARP settings and reads the CLI's reported status. "
    "It cannot guarantee that every app, packet, or DNS request on this PC is routed through WARP."
)


def windows_theme_is_light() -> bool:
    """Read the Windows AppsUseLightTheme preference; default safely to light."""
    if platform.system() != "Windows":
        return True
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return bool(value)
    except (OSError, ImportError):
        return True


class RezaVPNApp(CloseLifecycle):
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("620x510")
        self.root.minsize(540, 460)
        self._window_icon = tk.PhotoImage(
            master=self.root, data=icon_assets.tk_png_data(), format="png"
        )
        self.root.iconphoto(True, self._window_icon)
        self.busy = False
        self._buttons: list[ttk.Button] = []
        self._events: queue.Queue = queue.Queue()
        self._tray_icon = None
        self._close_dialog = None
        self._apply_theme()
        self._build_ui()
        self._set_status("Not checked yet. Select Refresh to read Cloudflare WARP status.")
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_close)
        # All Tk calls, including work completion and tray-menu actions, are
        # dispatched by this poll on the Tk main thread.
        self.root.after(100, self._poll_events)

    def _apply_theme(self) -> None:
        light = windows_theme_is_light()
        palette = (
            {"bg": "#f4f6f8", "surface": "#ffffff", "fg": "#17212b", "muted": "#4b5966", "accent": "#1769aa", "button": "#e7edf2"}
            if light else
            {"bg": "#202124", "surface": "#2b2d30", "fg": "#f1f3f4", "muted": "#c2c7cc", "accent": "#8ab4f8", "button": "#3b3e42"}
        )
        self.palette = palette
        active_text = "#ffffff" if light else "#17212b"
        self.root.configure(background=palette["bg"])
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=palette["bg"])
        style.configure("Card.TFrame", background=palette["surface"])
        style.configure("TLabel", background=palette["bg"], foreground=palette["fg"], font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=palette["surface"], foreground=palette["fg"], font=("Segoe UI", 10))
        style.configure("Title.TLabel", background=palette["bg"], foreground=palette["fg"], font=("Segoe UI", 23, "bold"))
        style.configure("Muted.TLabel", background=palette["bg"], foreground=palette["muted"], font=("Segoe UI", 9))
        style.configure("TButton", background=palette["button"], foreground=palette["fg"], padding=(12, 8), font=("Segoe UI", 10))
        style.map("TButton", background=[("disabled", palette["button"]), ("active", palette["accent"])], foreground=[("active", active_text)])

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=(26, 22, 26, 18))
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text=APP_TITLE, style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, text="A simple control panel for Cloudflare WARP on Windows", style="Muted.TLabel").pack(anchor="w", pady=(2, 17))

        card = ttk.Frame(outer, style="Card.TFrame", padding=16)
        card.pack(fill="x")
        ttk.Label(card, text="Connection status", style="Card.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.status_var = tk.StringVar()
        self.status_label = ttk.Label(card, textvariable=self.status_var, style="Card.TLabel", wraplength=530, justify="left")
        self.status_label.pack(fill="x", anchor="w", pady=(7, 0))

        controls = ttk.Frame(outer)
        controls.pack(fill="x", pady=(17, 10))
        self._add_button(controls, "Setup WARP…", self.setup_warp)
        self._add_button(controls, "Register device…", self.register_device)
        self._add_button(controls, "Connect…", self.connect)
        self._add_button(controls, "Disconnect…", self.disconnect)
        self._add_button(controls, "Refresh", self.refresh)

        note = (
            "First use: install Cloudflare WARP from Cloudflare's official site, then return and refresh. "
            "WARP installation may request administrator approval through Windows UAC; this app never elevates or bypasses that prompt."
        )
        ttk.Label(outer, text=note, wraplength=560, justify="left").pack(anchor="w", pady=(7, 9))
        ttk.Separator(outer).pack(fill="x", pady=(5, 10))
        ttk.Label(outer, text=DISCLAIMER, style="Muted.TLabel", wraplength=560, justify="left").pack(anchor="w")
        ttk.Label(outer, text="Uses Cloudflare's installed warp-cli. No account credentials are requested by this app.", style="Muted.TLabel", wraplength=560, justify="left").pack(anchor="w", pady=(8, 0))

    def _add_button(self, parent: ttk.Frame, label: str, command) -> None:
        button = ttk.Button(parent, text=label, command=command)
        button.pack(side="left", padx=(0, 7), pady=2)
        self._buttons.append(button)

    def _set_status(self, text: str) -> None:
        self.status_var.set(text)

    def _poll_events(self) -> None:
        """Handle worker and tray events exclusively on Tk's main thread."""
        while True:
            try:
                event = self._events.get_nowait()
            except queue.Empty:
                break
            kind = event[0]
            if kind == "finished":
                _, action_name, result, error = event
                self._finish(action_name, result, error)
            elif kind == "restore":
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
            elif kind == "tray_exit":
                self._exit_app()
        try:
            self.root.after(100, self._poll_events)
        except tk.TclError:
            pass

    def _run(self, action_name: str, operation) -> None:
        if self.busy:
            return
        self.busy = True
        for button in self._buttons:
            button.configure(state="disabled")
        self._set_status(f"{action_name}… Waiting for Cloudflare's CLI response.")

        def work() -> None:
            try:
                result = operation()
                self._events.put(("finished", action_name, result, None))
            except Exception as exc:
                self._events.put(("finished", action_name, None, exc))

        threading.Thread(target=work, name="RezaVPN-CLI", daemon=True).start()

    def _finish(self, action_name: str, result: str | None, error: Exception | None) -> None:
        self.busy = False
        # _finish is dispatched by _poll_events on Tk's main thread, so the
        # dialog control is updated here without any worker-thread Tk calls.
        self._sync_close_dialog_exit_state()
        for button in self._buttons:
            button.configure(state="normal")
        if error is not None:
            text = f"{action_name} was not confirmed.\n\n{error}"
            self._set_status(text)
            if self.root.state() != "withdrawn":
                messagebox.showerror(f"{APP_TITLE} — not confirmed", str(error), parent=self.root)
        else:
            self._set_status(result or f"{action_name} completed, but no details were returned.")
            if action_name != "Refresh" and self.root.state() != "withdrawn":
                messagebox.showinfo(f"{APP_TITLE} — CLI response", result or "No details returned.", parent=self.root)

    def refresh(self) -> None:
        self._apply_theme()

        def read_status() -> str:
            state, mode, protocol = controller.inspect_status()
            state_text = {
                "connected": "Connected (reported by Cloudflare's CLI)",
                "disconnected": "Disconnected (reported by Cloudflare's CLI)",
                "connecting": "Connecting (reported by Cloudflare's CLI)",
                "disconnecting": "Disconnecting (reported by Cloudflare's CLI)",
                "unknown": "Unknown — Cloudflare's CLI did not report a recognized state",
            }.get(state, "Unknown — Cloudflare's CLI did not report a recognized state")
            return f"{state_text}\nConfigured mode: {mode or 'Unknown / not reported'}\nConfigured tunnel protocol: {protocol or 'Unknown / not reported'}\n\n{DISCLAIMER}"

        self._run("Refresh", read_status)

    def setup_warp(self) -> None:
        if not messagebox.askyesno(
            "Open Cloudflare's official setup page?",
            "This opens Cloudflare's official WARP download instructions in your browser. Reza VPN will not download, launch, or elevate the installer for you. Continue?",
            parent=self.root,
        ):
            return
        try:
            result = installer.open_official_download_page()
        except installer.InstallError as exc:
            messagebox.showerror("WARP setup was not opened", str(exc), parent=self.root)
            return
        self._set_status(result)
        messagebox.showinfo("Continue on Cloudflare's site", result, parent=self.root)

    def register_device(self) -> None:
        if not messagebox.askyesno(
            "Register this device with Cloudflare?",
            "This asks Cloudflare's installed WARP CLI to create a device registration. It then sets WARP + DNS-over-HTTPS mode and requests MASQUE. Continue?",
            parent=self.root,
        ):
            return
        self._run("Registration", controller.register_workflow)

    def connect(self) -> None:
        if not messagebox.askyesno(
            "Connect Cloudflare WARP?",
            "This asks warp-cli to set WARP + DNS-over-HTTPS and MASQUE, then connect. The settings do not guarantee that all system traffic is routed through WARP. Continue?",
            parent=self.root,
        ):
            return
        self._run("Connect", controller.connect_workflow)

    def disconnect(self) -> None:
        if not messagebox.askyesno(
            "Disconnect Cloudflare WARP?",
            "This asks Cloudflare's installed WARP CLI to disconnect. Continue?",
            parent=self.root,
        ):
            return
        self._run("Disconnect", controller.disconnect_workflow)


def main() -> None:
    root = tk.Tk()
    RezaVPNApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
