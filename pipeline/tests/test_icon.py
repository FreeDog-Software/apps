"""Exercise the same project-root entry point used after copying the starter."""
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[2] / "template"
CATALOG = json.loads((TEMPLATE / "brand/FreeDog.json").read_text())


def luminance(hex_color):
    def linear(channel):
        value = channel / 255
        return value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4

    red, green, blue = map(linear, bytes.fromhex(hex_color[1:]))
    return .2126 * red + .7152 * green + .0722 * blue


class Contrast(unittest.TestCase):
    def test_field_and_adaptive_accents(self):
        for name, colors in CATALOG["palette"].items():
            with self.subTest(color=name):
                self.assertGreaterEqual(1.05 / (luminance(colors["top"]) + .05), 3)
                self.assertGreaterEqual(1.05 / (luminance(colors["accentLight"]) + .05), 4.5)
                self.assertGreaterEqual((luminance(colors["accentDark"]) + .05) / (luminance("#1C1C1E") + .05), 4.5)


@unittest.skipUnless(sys.platform == "darwin", "The icon renderer uses AppKit")
class IconRecipe(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = shutil.copytree(TEMPLATE, Path(temp.name) / "app",
                                   ignore=shutil.ignore_patterns("build", ".build", "*.xcodeproj"))
        self.recipe = self.app / "brand/icon.json"
        assets = self.app / "App/Assets.xcassets"
        self.icons = [assets / f"AppIcon.appiconset/icon-{mode}.png" for mode in ("light", "dark", "tinted")]
        self.accent = assets / "AccentColor.colorset/Contents.json"

    def render(self, *args):
        return subprocess.run(["swift", "scripts/make-icon.swift", *args], cwd=self.app, capture_output=True, text=True)

    def outputs(self):
        return [path.read_bytes() for path in [*self.icons, self.accent, self.recipe]]

    def test_saves_and_rebuilds_the_selected_icon_and_accent(self):
        self.render().check_returncode()
        original = self.outputs()
        self.render("--symbol", "WiFi", "--color", "Iris").check_returncode()
        self.assertEqual(json.loads(self.recipe.read_text()), {"symbol": "WiFi", "color": "Iris"})
        selected = self.outputs()
        for before, after in zip(original, selected):
            self.assertNotEqual(before, after)
        for path in self.icons:
            width, height, depth, color_type = struct.unpack(">IIBB", path.read_bytes()[16:26])
            self.assertEqual((width, height, depth, color_type), (1024, 1024, 8, 2))
        for path in [*self.icons, self.accent]:
            path.unlink()
        self.render().check_returncode()
        self.assertEqual(self.outputs(), selected)

    def test_rejects_unknown_or_incomplete_pairs_without_changing_assets(self):
        original = self.outputs()
        for args in [("--symbol", "wifi", "--color", "Iris"), ("--symbol", "WiFi", "--color", "iris"),
                     ("--symbol", "WiFi")]:
            with self.subTest(args=args):
                self.assertNotEqual(self.render(*args).returncode, 0)
                self.assertEqual(self.outputs(), original)
