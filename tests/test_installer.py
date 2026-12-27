import unittest
from unittest.mock import patch

import installer


class OfficialSetupHandoffTests(unittest.TestCase):
    def test_supports_windows_x64_only(self):
        self.assertTrue(installer.windows_supported("Windows", "AMD64"))
        self.assertTrue(installer.windows_supported("Windows", "x86_64"))
        self.assertFalse(installer.windows_supported("Windows", "ARM64"))
        self.assertFalse(installer.windows_supported("Linux", "x86_64"))

    @patch("installer.webbrowser.open", return_value=True)
    def test_opens_only_the_configured_official_page(self, open_browser):
        result = installer.open_official_download_page(platform_name="Windows", machine="AMD64")
        open_browser.assert_called_once_with(installer.OFFICIAL_DOWNLOAD_URL, new=2)
        self.assertIn("official download", result)

    @patch("installer.webbrowser.open")
    def test_does_not_open_or_claim_success_on_unsupported_platform(self, open_browser):
        with self.assertRaises(installer.InstallError):
            installer.open_official_download_page(platform_name="Linux", machine="x86_64")
        open_browser.assert_not_called()

    @patch("installer.webbrowser.open", return_value=False)
    def test_browser_failure_is_not_claimed_as_success(self, _open_browser):
        with self.assertRaisesRegex(installer.InstallError, "did not confirm"):
            installer.open_official_download_page(platform_name="Windows", machine="AMD64")


if __name__ == "__main__":
    unittest.main()
