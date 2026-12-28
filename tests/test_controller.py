import subprocess
import unittest
from unittest.mock import patch

import controller


class ParseTests(unittest.TestCase):
    def test_parses_reported_settings_and_status(self):
        settings = "Mode: WarpWithDnsOverHttps\nTunnel protocol: MASQUE"
        self.assertEqual(controller.parse_mode(settings), controller.EXPECTED_MODE)
        self.assertEqual(controller.parse_protocol(settings), "MASQUE")
        self.assertEqual(controller.parse_connection("Status update: Connected"), "connected")
        self.assertEqual(controller.parse_connection("Status: Disconnected"), "disconnected")
        self.assertEqual(controller.parse_connection("no usable status"), "unknown")

    def test_setting_parser_does_not_infer_unreported_values(self):
        self.assertIsNone(controller.parse_protocol("Tunnel protocol: unsupported"))
        self.assertIsNone(controller.parse_mode("No mode field"))

    def test_registration_requires_anchored_nonempty_device_id_and_no_negative(self):
        self.assertTrue(controller.registration_confirmed("Account type: Free\nDevice ID: abc-123"))
        self.assertTrue(controller.registration_confirmed("  Device ID :  00042  \nAccount type: Free"))
        self.assertFalse(controller.registration_confirmed("Device ID:"))
        self.assertFalse(controller.registration_confirmed("Device ID\n: abc-123"))
        self.assertFalse(controller.registration_confirmed("Registration: active"))
        self.assertFalse(controller.registration_confirmed("prefix Device ID: abc-123"))
        self.assertFalse(controller.registration_confirmed("Device ID: abc-123\nDevice is not registered"))
        self.assertFalse(controller.registration_confirmed("Device ID: abc-123\nNo registration found"))


class CliTests(unittest.TestCase):
    def test_resolve_uses_expected_cloudflare_install_path(self):
        with (
            patch.dict(controller.os.environ, {"ProgramFiles": r"C:\Program Files"}, clear=True),
            patch.object(controller.Path, "is_file", return_value=True),
        ):
            resolved = controller.resolve_cli()
        self.assertIn("Cloudflare", resolved)
        self.assertTrue(resolved.endswith("warp-cli.exe"))

    def test_resolve_does_not_use_path_fallback(self):
        with (
            patch.dict(controller.os.environ, {"PATH": r"C:\untrusted-bin"}, clear=True),
            patch.object(controller.Path, "is_file", return_value=False),
        ):
            self.assertIsNone(controller.resolve_cli())

    def test_resolve_supports_program_files_x86(self):
        with (
            patch.dict(controller.os.environ, {"ProgramFiles(x86)": r"C:\Program Files (x86)"}, clear=True),
            patch.object(controller.Path, "is_file", return_value=True),
        ):
            resolved = controller.resolve_cli()
        self.assertIn("Cloudflare", resolved)
        self.assertTrue(resolved.endswith("warp-cli.exe"))

    @patch("controller.subprocess.run")
    @patch("controller.resolve_cli", return_value="C:\\Cloudflare\\warp-cli.exe")
    def test_cli_uses_argument_list_without_shell_or_elevation(self, _resolve, run):
        run.return_value = subprocess.CompletedProcess([], 0, "ok", "")
        # Model the Windows-only flag on non-Windows test hosts too.
        with patch.object(controller.subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True):
            self.assertEqual(controller.run_cli("status"), "ok")
        args, kwargs = run.call_args
        self.assertEqual(args[0], ["C:\\Cloudflare\\warp-cli.exe", "status"])
        self.assertFalse(kwargs["shell"])
        self.assertEqual(kwargs["creationflags"], 0x08000000)
        self.assertNotIn("runas", args[0])
        self.assertNotIn("sudo", args[0])

    @patch("controller.subprocess.run", side_effect=subprocess.TimeoutExpired("warp-cli", 1))
    @patch("controller.resolve_cli", return_value="warp-cli.exe")
    def test_cli_timeout_fails_clearly(self, _resolve, _run):
        with self.assertRaisesRegex(controller.WarpError, "timed out"):
            controller.run_cli("status", timeout=1)

    @patch("controller.subprocess.run")
    @patch("controller.resolve_cli", return_value="warp-cli.exe")
    def test_cli_failure_is_not_reported_as_success(self, _resolve, run):
        run.return_value = subprocess.CompletedProcess([], 2, "", "denied")
        with self.assertRaisesRegex(controller.WarpError, "failed"):
            controller.run_cli("connect")

    @patch("controller.run_cli")
    def test_connect_confirms_state_and_caveat(self, run):
        settings = "Mode: WarpWithDnsOverHttps\nTunnel protocol: MASQUE"
        run.side_effect = [
            "Device ID: test-id-123",  # registration show; app must not expose this value
            "",  # set mode
            "",  # set protocol
            settings,  # verify configured settings
            "",  # connect command
            settings,  # status settings check
            "Status update: Connected",  # status
        ]
        result = controller.connect_workflow()
        self.assertIn("CLI reports Connected", result)
        self.assertIn("does not independently verify", result)
        self.assertNotIn("test-id-123", result)
        self.assertEqual(run.call_args_list[1].args, ("mode", "warp+doh"))
        self.assertEqual(run.call_args_list[2].args, ("tunnel", "protocol", "set", "MASQUE"))

    @patch("controller.run_cli")
    def test_connect_aborts_when_masque_not_confirmed(self, run):
        run.side_effect = [
            "Device ID: test-id-123", "", "", "Mode: WarpWithDnsOverHttps\\nTunnel protocol: WireGuard"
        ]
        with self.assertRaisesRegex(controller.WarpError, "MASQUE was not confirmed"):
            controller.connect_workflow()
        self.assertFalse(any(call.args == ("connect",) for call in run.call_args_list))


class WorkflowTests(unittest.TestCase):
    @patch("controller.run_cli")
    def test_disconnect_confirms_state_even_when_settings_are_not_preferred(self, run):
        run.side_effect = ["", "Mode: DNSOnly\nTunnel protocol: WireGuard", "Status: Disconnected"]
        result = controller.disconnect_workflow()
        self.assertIn("Disconnected", result)
        self.assertIn("DNSOnly", result)
        self.assertIn("WIREGUARD", result)

    @patch("controller.run_cli")
    def test_disconnect_still_fails_if_cli_reports_connected(self, run):
        run.side_effect = ["", "Mode: DNSOnly", "Status: Connected"]
        with self.assertRaisesRegex(controller.WarpError, "still reports connected"):
            controller.disconnect_workflow()

    @patch("controller.run_cli")
    def test_registration_requires_follow_up_cli_confirmation(self, run):
        run.side_effect = ["", "Device is not registered"]
        with self.assertRaisesRegex(controller.WarpError, "did not confirm"):
            controller.register_workflow()
        self.assertEqual([call.args for call in run.call_args_list], [
            ("registration", "new"), ("registration", "show")
        ])

    @patch("controller.run_cli")
    def test_registration_rejects_unrecognized_show_output(self, run):
        run.side_effect = ["", "Account type: Free"]
        with self.assertRaisesRegex(controller.WarpError, "format may have changed"):
            controller.register_workflow()
        self.assertEqual([call.args for call in run.call_args_list], [
            ("registration", "new"), ("registration", "show")
        ])

    @patch("controller.run_cli")
    def test_connect_rejects_negative_registration_even_with_device_id(self, run):
        run.return_value = "Device ID: private-test-id\\nDevice is not registered"
        with self.assertRaisesRegex(controller.WarpError, "registration was not confirmed") as caught:
            controller.connect_workflow()
        self.assertNotIn("private-test-id", str(caught.exception))
        self.assertEqual(run.call_args_list[0].args, ("registration", "show"))

    @patch("controller.run_cli")
    def test_refresh_can_report_values_without_claiming_expected_settings(self, run):
        run.side_effect = ["Mode: DNSOnly", "Status update: Disconnected"]
        self.assertEqual(controller.inspect_status(), ("disconnected", "DNSOnly", None))


if __name__ == "__main__":
    unittest.main()
