# Reza VPN for Windows

A small English-language GUI that asks **Cloudflare's official WARP CLI** to register a consumer WARP device, request WARP + DNS-over-HTTPS mode with the MASQUE tunnel protocol, connect/disconnect, and report what the CLI says. It does not implement a VPN tunnel itself.

> **Routing caveat:** a CLI-reported connection and configured settings are not an independent packet-path test and do not guarantee that every application, packet, or DNS request on the computer is routed through WARP. Reza VPN does not change Windows routing/firewall settings to assert otherwise.

## First use

1. On a supported Windows x64 computer, choose **Setup WARP…**. After confirmation, the app opens Cloudflare's official consumer WARP documentation: <https://developers.cloudflare.com/warp-client/get-started/>.
2. Read Cloudflare's instructions and install WARP yourself from its official page. The vendor installer may show Windows UAC; review and approve that prompt yourself if you choose. Reza VPN does not download or launch the vendor installer, request elevation, suppress UAC, or bypass it.
3. Return to Reza VPN and select **Refresh**. Reza VPN looks only for `warp-cli.exe` in Cloudflare's expected `Program Files` / `Program Files (x86)` install location; it deliberately does not run a same-named executable found elsewhere on `PATH`. Custom install locations are not currently supported. Finding a file at the expected path does **not** verify its Authenticode signature or prove its publisher; this app does not perform that signature check.
4. Choose **Register device…** and confirm. Then choose **Connect…** and confirm. Reza VPN requests `warp-cli mode warp+doh`, `warp-cli tunnel protocol set MASQUE`, verifies the reported settings, and then issues `warp-cli connect`.
5. Use **Refresh** to read CLI status/settings, or **Disconnect…** to request a disconnect.
6. Closing the window offers **Exit app**, **Run in background**, or **Cancel**. Background mode places a working icon in the Windows notification area; its menu restores the window or exits the app. The window is only hidden after the tray icon reports ready. If tray startup fails, the app stays open and displays the error. Exiting closes this control panel; it does **not** disconnect WARP. An in-progress GUI operation prevents exit until it finishes.

Register, connect, and disconnect each require an explicit confirmation in the GUI. A command failure, timeout, missing CLI, unrecognized status, or unconfirmed setting is shown as unconfirmed—not as success. Registration here is for the consumer WARP client; this app does not enroll a device into an organization's Zero Trust team.

Cloudflare may change its CLI output or commands. Device registration is treated as confirmed only when `warp-cli registration show` includes a non-empty `Device ID` field and no negative registration message; the app does not display or log the identifier. If the expected field is missing or the output format changes, registration is treated as unconfirmed. If the app cannot recognize a value or command, check Cloudflare's current documentation and the installed client's own `warp-cli --help`; do not infer a connected state from this app's window alone.

## Windows build and installer

A GitHub Actions workflow at `.github/workflows/windows-build.yml` runs the portable unit tests on `windows-latest`, builds a one-file GUI executable with PyInstaller, compiles `setup.iss` with Inno Setup, and runs an isolated installer smoke test before uploading two **unsigned** artifacts: `RezaVPN.exe` and `RezaVPN-Setup.exe`. The smoke test silently installs per-user into a unique directory under the runner's temporary folder (without creating shortcuts), checks the installed executable, starts it briefly to detect immediate exit, stops only that test process, silently uninstalls, and checks that the executable and install directory were removed. It does not publish a release automatically or sign the files.

The Inno Setup wizard installs the standalone GUI per-user under Local AppData (no administrator rights required for the GUI itself), offers an optional desktop shortcut, and can launch the GUI after setup. Installing Cloudflare WARP remains a separate, manual step on Cloudflare's official site.

For a local Windows x64 build, with Python 3.12 and Inno Setup installed:

```powershell
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python build_icon.py --output-dir build-assets
python -m PyInstaller --noconfirm --clean --onefile --windowed --collect-submodules pystray --add-data "build-assets/reza-vpn-icon.png;assets" --icon "build-assets/reza-vpn-icon.ico" --name RezaVPN app.py
iscc /Qp setup.iss
```

The checked-in base64 PNG is the single artwork source. The build helper decodes it into the PNG bundled for runtime window/tray use and creates the multi-resolution ICO used by the executable and installer. Source runs decode the base64 asset directly; the frozen one-file executable reads the binary PNG from PyInstaller's extraction directory.

The standalone exe is produced under `dist\RezaVPN.exe`; Inno Setup creates `dist\RezaVPN-Setup.exe`.

## Tests and verification status

The tests are platform-portable and can be run on Linux with:

```sh
python -m unittest discover -s tests -v
python -m py_compile app.py controller.py installer.py tray_support.py
```

Linux tests check parsers, fail-closed controller behavior, argument-list/no-shell execution, status confirmation, the consent-gated official-site handoff, and mocked tray startup/failure and close behavior. They do **not** exercise a live WARP service, a real Windows notification-area icon, real Windows UAC, Windows Defender, Windows theme behavior, PyInstaller on Windows, or the Inno Setup compiler. The Windows Actions job additionally compiles the installer and smoke-tests a temporary per-user install, brief process startup, and uninstall/removal. That smoke test is not a full end-user installation check: it does not verify WARP, GUI behavior or appearance, real Windows UAC, Defender/SmartScreen, or behavior on a user's machine. A successful Linux test run alone is not a Windows build or installation test.

## Windows appearance

The GUI reads Windows' `AppsUseLightTheme` preference and applies a matching light/dark control palette. **Refresh** rereads that preference. If the Windows setting cannot be read, the app falls back to light.

## Defender, SmartScreen, and signing

This project does not disable, suppress, evade, or reconfigure Windows Defender, SmartScreen, UAC, or other security controls. It has no obfuscation, Defender exclusions, or installer-side security exceptions. The GitHub build artifacts are **unsigned**; no signature, publisher reputation, or Defender/SmartScreen verification is claimed. Unsigned or newly built executables may trigger warnings or be blocked according to the machine's policy.

For a public release, the publisher should obtain an appropriate code-signing certificate from a trusted certificate authority and Authenticode-sign both the application and installer, with a trusted timestamp, while protecting the signing key. Signing does not guarantee that SmartScreen or antivirus warnings will disappear. This repository currently has no signing certificate or signing workflow.
