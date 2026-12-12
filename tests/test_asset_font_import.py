import tempfile
import unittest
from pathlib import Path

from tools.asset_converter.font_import import ImportedFont, read_font_c


class FontImportTests(unittest.TestCase):
    def read(self, source, name="renamed.c"):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / name
            path.write_text(source, encoding="utf-8-sig")
            return read_font_c(path)

    def test_reads_unicode_mapping_without_bitmap_comments(self):
        source = """
/* Old font export
 * Size: 70 px
 */
static const uint8_t glyph_id_ofs_list_1[] = {0, 0, 1};
static const uint16_t unicode_list_2[] = {0x0, 0x2};
static const uint16_t unicode_list_3[] = {0, 2};
static const uint16_t glyph_id_ofs_list_3[] = {1, 0};
static const lv_font_fmt_txt_cmap_t cmaps[] = {
    {.range_start = 32, .range_length = 1, .type = LV_FONT_FMT_TXT_CMAP_FORMAT0_TINY},
    {.range_start = 65, .range_length = 3, .glyph_id_ofs_list = glyph_id_ofs_list_1,
     .type = LV_FONT_FMT_TXT_CMAP_FORMAT0_FULL},
    {.range_start = 0x4e00, .range_length = 3, .unicode_list = unicode_list_2, .list_length = 2,
     .type = LV_FONT_FMT_TXT_CMAP_SPARSE_TINY},
    {.range_start = 0x20000, .range_length = 3, .unicode_list = unicode_list_3, .list_length = 2,
     .glyph_id_ofs_list = glyph_id_ofs_list_3, .type = LV_FONT_FMT_TXT_CMAP_SPARSE_FULL},
};
const lv_font_t HarmonyOS_Sans_SC_Bold_70 = {.static_bitmap = 0,};
"""
        self.assertEqual(self.read(source), ImportedFont(" AC一丂𠀀𠀂", "HarmonyOS_Sans_SC_Bold", 70,
                                                        "HarmonyOS_Sans_SC_Bold_70"))

    def test_recovers_settings_from_filename_when_symbol_was_renamed(self):
        source = """
static const lv_font_fmt_txt_cmap_t cmaps[] = {
    {.range_start = 48, .range_length = 2, .type = LV_FONT_FMT_TXT_CMAP_FORMAT0_TINY}
};
const lv_font_t my_font = {0};
"""
        self.assertEqual(self.read(source), ImportedFont("01", None, None, "my_font"))
        self.assertEqual(self.read(source, "HarmonyOS_Sans_SC_Medium_36.c"),
                         ImportedFont("01", "HarmonyOS_Sans_SC_Medium", 36, "my_font"))

    def test_rejects_non_font_and_missing_mapping_data(self):
        with self.assertRaisesRegex(ValueError, "未找到 LVGL 字体"):
            self.read("const lv_image_dsc_t icon = {0};")
        with self.assertRaisesRegex(ValueError, "字符映射表不完整"):
            self.read("""
static const lv_font_fmt_txt_cmap_t cmaps[] = {
    {.range_start = 48, .range_length = 2, .unicode_list = missing, .list_length = 2,
     .type = LV_FONT_FMT_TXT_CMAP_SPARSE_TINY}
};
const lv_font_t my_font = {0};
""")

    def test_imports_hyphenated_declaration_without_claiming_a_builtin_font(self):
        source = """
/*
 * Size: 50 px
 * Opts: --font DINPro-Medium.ttf --symbols AB --format lvgl
 */
static const lv_font_fmt_txt_cmap_t cmaps[] = {
    {.range_start = 65, .range_length = 2, .type = LV_FONT_FMT_TXT_CMAP_FORMAT0_TINY}
};
const lv_font_t DINPro-Medium_50 = {0};
"""
        self.assertEqual(self.read(source),
                         ImportedFont("AB", None, 50, "DINPro_Medium_50", "DINPro-Medium.ttf"))

    def test_explicit_unknown_source_takes_priority_over_a_matching_filename(self):
        source = """
/*
 * Size: 16 px
 * Opts: --font "Other Font.ttf" --symbols 0
 */
static const lv_font_fmt_txt_cmap_t cmaps[] = {
    {.range_start = 48, .range_length = 1, .type = LV_FONT_FMT_TXT_CMAP_FORMAT0_TINY}
};
const lv_font_t HarmonyOS_Sans_SC_Bold_16 = {0};
"""
        self.assertEqual(self.read(source).font, None)
