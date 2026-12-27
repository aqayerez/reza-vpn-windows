"""Shared Reza VPN artwork loading for source runs and frozen PyInstaller apps."""
from __future__ import annotations

import base64
import sys
from io import BytesIO
from pathlib import Path

ASSET_NAME = "reza-vpn-icon"
PNG_FILENAME = f"{ASSET_NAME}.png"
B64_FILENAME = f"{ASSET_NAME}.b64"


def _source_root() -> Path:
    return Path(__file__).resolve().parent


def load_icon_png_bytes() -> bytes:
    """Return the shared PNG bytes from the bundle or decode the source asset."""
    if getattr(sys, "frozen", False):
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        png_path = bundle_root / "assets" / PNG_FILENAME
        try:
            data = png_path.read_bytes()
        except OSError as exc:
            raise FileNotFoundError(f"Bundled Reza VPN icon is missing: {png_path}") from exc
    else:
        encoded_path = _source_root() / "assets" / B64_FILENAME
        try:
            encoded = encoded_path.read_bytes().strip()
            data = base64.b64decode(encoded, validate=True)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Could not decode Reza VPN icon source: {encoded_path}") from exc

    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Reza VPN icon asset is not a PNG")
    return data


def tk_png_data() -> str:
    """Return PNG bytes encoded in the form accepted by Tk PhotoImage."""
    return base64.b64encode(load_icon_png_bytes()).decode("ascii")


def build_icon_files(output_dir: str | Path) -> tuple[Path, Path]:
    """Decode source artwork and write a PNG plus multi-resolution Windows ICO."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Pillow is required to generate Windows icon files") from exc

    png_data = load_icon_png_bytes()
    try:
        with Image.open(BytesIO(png_data)) as source:
            source.load()
            if source.format != "PNG" or source.size != (256, 256):
                raise ValueError(f"Expected a 256x256 PNG icon, got {source.format} {source.size}")
            rgba = source.convert("RGBA")
    except (OSError, ValueError) as exc:
        raise ValueError(f"Invalid Reza VPN icon PNG: {exc}") from exc

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    png_path = destination / PNG_FILENAME
    ico_path = destination / f"{ASSET_NAME}.ico"
    rgba.save(png_path, format="PNG", optimize=True)
    rgba.save(ico_path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return png_path, ico_path
