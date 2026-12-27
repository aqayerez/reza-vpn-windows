import base64
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import icon_assets


class IconAssetTests(unittest.TestCase):
    def test_source_artwork_decodes_as_expected_png(self):
        png = icon_assets.load_icon_png_bytes()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        with Image.open(__import__("io").BytesIO(png)) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.size, (256, 256))
        self.assertEqual(base64.b64decode(icon_assets.tk_png_data()), png)

    def test_frozen_runtime_reads_binary_png_from_pyinstaller_bundle(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            asset_dir = Path(temp_dir) / "assets"
            asset_dir.mkdir()
            expected = icon_assets.load_icon_png_bytes()
            (asset_dir / icon_assets.PNG_FILENAME).write_bytes(expected)
            with patch.object(icon_assets.sys, "frozen", True, create=True), patch.object(
                icon_assets.sys, "_MEIPASS", temp_dir, create=True
            ):
                self.assertEqual(icon_assets.load_icon_png_bytes(), expected)

    def test_build_outputs_png_and_multi_size_windows_ico(self):
        expected_png = icon_assets.load_icon_png_bytes()
        with tempfile.TemporaryDirectory() as temp_dir:
            png_path, ico_path = icon_assets.build_icon_files(temp_dir)
            self.assertEqual(png_path.name, "reza-vpn-icon.png")
            self.assertEqual(ico_path.name, "reza-vpn-icon.ico")
            with Image.open(png_path) as png:
                self.assertEqual(png.size, (256, 256))
                self.assertEqual(png.format, "PNG")
            with Image.open(ico_path) as ico:
                self.assertEqual(ico.format, "ICO")
                expected_sizes = {(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)}
                self.assertTrue(expected_sizes.issubset(ico.ico.sizes()))
            with Image.open(png_path) as generated, Image.open(
                __import__("io").BytesIO(expected_png)
            ) as source:
                self.assertEqual(generated.convert("RGBA").tobytes(), source.convert("RGBA").tobytes())


if __name__ == "__main__":
    unittest.main()
