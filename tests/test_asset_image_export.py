import re
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from PIL import Image

from tools.asset_converter.conversion import convert_image, image_exports
from tools.asset_converter.image_c import CANVAS_CHANNELS


class ImageExportTests(unittest.TestCase):
    def test_batch_custom_names_stay_with_their_sources(self):
        sources = [Path("a/bg.png"), Path("b/bg.png"), Path("icon.png")]
        names = {sources[0]: "menu_bg", sources[2]: "菜单 图.c"}
        self.assertEqual(image_exports(sources, Path("out"), names), [
            (sources[0], Path("out/menu_bg.c")),
            (sources[1], Path("out/bg_2.c")),
            (sources[2], Path("out/菜单 图.c")),
        ])

    def test_conflicting_or_invalid_image_names(self):
        first, second = Path("one.png"), Path("two.png")
        for a, b in [("icon", "Icon.C"), ("icon 1", "icon-1"), ("icon_map", "icon"),
                     ("icon", "../bad"), ("icon", "NUL")]:
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                image_exports([first, second], Path("out"), {first: a, second: b})

    def test_canvas_rounding_matches_windows_browser_readback(self):
        self.assertEqual(
            sha256(b"".join(CANVAS_CHANNELS)).hexdigest(),
            "b7e15b3d51e1379d2b0fce9f24e5a6c083ed466487989b4c85f4f22c358ebb1e",
        )

    def test_matches_online_rgb565a8_sample(self):
        docs = Path(__file__).resolve().parents[1] / "docs"
        with tempfile.TemporaryDirectory() as work:
            output = Path(work) / "compress_tips_bg.c"
            convert_image(docs / "compress_tips_bg.png", output, "RGB565A8")
            self.assertTrue(
                output.read_bytes() == (docs / "compress_tips_bg (1).c").read_bytes(),
                "The exported C file differs from the LVGL online reference.",
            )

    def test_color_layouts_and_transparency(self):
        expected = {
            "RGB565": "a6 31 a7 39 00 00 00 f8",
            "RGB565A8": "a6 31 a7 39 00 00 00 f8 ff 80 00 ff",
            "RGB888": "33 33 33 34 34 34 00 00 00 00 00 ff",
            "XRGB8888": "33 33 33 ff 34 34 34 ff 00 00 00 ff 00 00 ff ff",
            "ARGB8888": "33 33 33 ff 34 34 34 80 00 00 00 00 00 00 ff ff",
        }
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            source = folder / "sample.png"
            image = Image.new("RGBA", (2, 2))
            image.putdata([(51, 51, 51, 255), (51, 51, 51, 128), (255, 255, 255, 0), (255, 0, 0, 255)])
            image.save(source)
            for color, hex_data in expected.items():
                with self.subTest(color=color):
                    output = folder / "sample.c"
                    convert_image(source, output, color)
                    text = output.read_text(encoding="ascii")
                    data = bytes(int(value, 16) for value in re.findall(r"0x([0-9a-f]{2})", text))
                    self.assertEqual(data, bytes.fromhex(hex_data))
                    self.assertIn(f".header.cf = LV_COLOR_FORMAT_{color},", text)
                    self.assertIn(f".data_size = 4 * {len(data) // 4},", text)
