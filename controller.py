"""Conservative workflows for Cloudflare's official Windows WARP CLI."""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

APP_NAME = "Reza VPN"
TIMEOUT_SECONDS = 25
EXPECTED_MODE = "WarpWithDnsOverHttps"


class WarpError(RuntimeError):
    """A CLI error or a WARP state that could not be verified."""


def resolve_cli() -> str | None:
    """Resolve only the expected install path; this does not verify Authenticode."""
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(variable)
        if root:
            candidate = Path(root) / "Cloudflare" / "Cloudflare WARP" / "warp-cli.exe"
            if candidate.is_file():
                return str(candidate)
    return None


def parse_protocol(settings: str) -> str | None:
    """Read the configured tunnel protocol, not a claim about a negotiated tunnel."""
    for line in settings.splitlines():
        match = re.search(r"\b(?:tunnel\s+)?protocol\s*[:=]\s*(MASQUE|WireGuard)\b", line, re.I)
        if match:
            return match.group(1).upper()
    return None


def parse_mode(settings: str) -> str | None:
    for line in settings.splitlines():
        match = re.search(r"\bmode\s*[:=]\s*([A-Za-z][A-Za-z0-9_-]*)\b", line, re.I)
        if match:
            return match.group(1)
    return None


def parse_connection(status: str) -> str:
    for line in status.splitlines():
        match = re.search(
            r"\b(?:status\s+update|status)\s*:\s*(connected|disconnected|connecting|disconnecting)\b",
            line,
            re.I,
        )
        if match:
            return match.group(1).lower()
    return "unknown"


def registration_confirmed(output: str) -> bool:
    """Require a non-empty Device ID field and no explicit negative response.

    Cloudflare documents Device ID in `registration show`. This checks the
    anchored field without returning or logging its value. Unknown output
    formats are deliberately treated as unconfirmed.
    """
    negative = r"not registered|registration (?:not found|does not exist)|no registration"
    if not output.strip() or re.search(negative, output, re.I):
        return False
    return bool(re.search(r"^[ \t]*Device[ \t]+ID[ \t]*:[ \t]*\S[^\r\n]*$", output, re.I | re.M))


def run_cli(*args: str, timeout: float = TIMEOUT_SECONDS) -> str:
    """Run the vendor CLI without a shell or implicit elevation."""
    executable = resolve_cli()
    if not executable:
        raise WarpError(
            "Cloudflare's warp-cli was not found in its expected Program Files location. "
            "This app does not search PATH; use Setup WARP to open Cloudflare's official download page."
        )
    try:
        result = subprocess.run(
            [executable, *args], check=False, capture_output=True, text=True,
            timeout=timeout, shell=False,
            # The GUI is built with PyInstaller's --windowed flag. Prevent
            # launching warp-cli from creating a transient console window on
            # Windows; the fallback keeps non-Windows tests portable.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise WarpError("The WARP command timed out. Check the Cloudflare client and try again.") from exc
    except OSError as exc:
        raise WarpError(f"Could not run warp-cli: {exc}") from exc
    output = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    if result.returncode:
        detail = output[-900:] or f"exit code {result.returncode}"
        raise WarpError(f"warp-cli {args[0] if args else ''} failed.\n{detail}")
    return output


def get_settings(timeout: float = TIMEOUT_SECONDS) -> tuple[str, str]:
    settings = run_cli("settings", timeout=timeout)
    mode, protocol = parse_mode(settings), parse_protocol(settings)
    if mode != EXPECTED_MODE:
        raise WarpError("Full WARP + DNS-over-HTTPS mode was not confirmed in CLI settings; connection aborted.")
    if protocol != "MASQUE":
        raise WarpError("MASQUE was not confirmed as the configured protocol in CLI settings; connection aborted.")
    return mode, protocol


def ensure_configuration() -> tuple[str, str]:
    """Set requested defaults, then fail closed unless CLI settings report them."""
    run_cli("mode", "warp+doh")
    run_cli("tunnel", "protocol", "set", "MASQUE")
    return get_settings()


def status_report(timeout: float = TIMEOUT_SECONDS) -> tuple[str, str, str]:
    """Return CLI status only when the requested mode and protocol are verified."""
    state, mode, protocol = inspect_status(timeout=timeout)
    if mode != EXPECTED_MODE:
        raise WarpError("Full WARP + DNS-over-HTTPS mode was not confirmed in CLI settings.")
    if protocol != "MASQUE":
        raise WarpError("MASQUE was not confirmed as the configured protocol in CLI settings.")
    return state, mode, protocol


def inspect_status(timeout: float = TIMEOUT_SECONDS) -> tuple[str, str | None, str | None]:
    """Read CLI status and configured values without inferring unknown values."""
    deadline = time.monotonic() + timeout
    settings = run_cli("settings", timeout=max(0.05, deadline - time.monotonic()))
    mode, protocol = parse_mode(settings), parse_protocol(settings)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise WarpError("The connection status check timed out.")
    state = parse_connection(run_cli("status", timeout=remaining))
    return state, mode, protocol


def connect_workflow() -> str:
    registration = run_cli("registration", "show")
    if not registration_confirmed(registration):
        raise WarpError(
            "Device registration was not confirmed: expected a non-empty Device ID in CLI output "
            "with no negative registration message. The output format may have changed; "
            "choose Register device first or check Cloudflare's current CLI output."
        )
    ensure_configuration()
    run_cli("connect")
    deadline = time.monotonic() + 15
    state = "unknown"
    while time.monotonic() < deadline:
        state, mode, protocol = status_report(timeout=max(0.05, deadline - time.monotonic()))
        if mode != EXPECTED_MODE or protocol != "MASQUE":
            raise WarpError("The requested WARP mode and configured MASQUE setting were not confirmed after connecting.")
        if state == "connected":
            return (
                "Cloudflare's CLI reports Connected. Its settings report WARP + DNS-over-HTTPS mode and MASQUE configured. "
                "This does not independently verify the active negotiated protocol or every packet's route."
            )
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(1.0, remaining))
    raise WarpError(f"Connection was not confirmed after 15 seconds (CLI state: {state}).")


def register_workflow() -> str:
    run_cli("registration", "new")
    registration = run_cli("registration", "show")
    if not registration_confirmed(registration):
        raise WarpError(
            "The CLI did not confirm device registration: expected a non-empty Device ID and no negative "
            "registration message. The output format may have changed; check Cloudflare WARP and try again."
        )
    mode, protocol = ensure_configuration()
    return (
        "The Cloudflare CLI completed device registration. Its settings report WARP + DNS-over-HTTPS mode "
        f"and {protocol} configured. Choose Connect when ready."
    )


def disconnect_workflow() -> str:
    run_cli("disconnect")
    # Disconnect is a safety action and must not depend on the currently
    # configured mode/protocol being the app's preferred values.
    state, mode, protocol = inspect_status()
    if state not in ("disconnected", "unknown"):
        raise WarpError(f"Disconnect was requested; the CLI still reports {state}.")
    if state == "unknown":
        return (
            "Disconnect command sent, but the CLI's final connection state is unknown. "
            f"Its settings report {mode} mode and {protocol} configured."
        )
    return f"Cloudflare's CLI reports Disconnected. Settings report {mode} mode and {protocol} configured."
