"""Consent-gated handoff to Cloudflare's official Windows download page.

Reza VPN deliberately does not download or launch a privileged vendor installer.
The user approves opening Cloudflare's own site and completes its installer manually.
"""
from __future__ import annotations

import platform
import webbrowser

OFFICIAL_DOWNLOAD_URL = "https://developers.cloudflare.com/warp-client/get-started/"
OFFICIAL_HOST = "developers.cloudflare.com"


class InstallError(RuntimeError):
    """The official setup handoff could not be opened."""


def windows_supported(platform_name: str | None = None, machine: str | None = None) -> bool:
    """This project's packaged release is Windows x64; tests may inject values."""
    name = platform_name if platform_name is not None else platform.system()
    arch = (machine if machine is not None else platform.machine()).lower()
    return name == "Windows" and arch in {"amd64", "x86_64"}


def open_official_download_page(*, platform_name: str | None = None, machine: str | None = None) -> str:
    """Open only Cloudflare's official documentation/download page in the browser."""
    if not windows_supported(platform_name, machine):
        raise InstallError("This packaged build supports Windows x64. Install Cloudflare WARP from its official site manually.")
    try:
        opened = webbrowser.open(OFFICIAL_DOWNLOAD_URL, new=2)
    except Exception as exc:
        raise InstallError(f"Could not open Cloudflare's official download page: {exc}") from exc
    if not opened:
        raise InstallError("The browser did not confirm opening Cloudflare's official download page. Open it manually from the displayed link.")
    return "Opened Cloudflare's official download instructions. Complete installation there, then return and choose Refresh."
