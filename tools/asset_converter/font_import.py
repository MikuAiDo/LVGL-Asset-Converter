from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .conversion import FONTS, clean_symbols, font_identifier


CMAP = re.compile(r"\blv_font_fmt_txt_cmap_t\s+\w+\s*\[\s*\d*\s*\]\s*=\s*\{(.*?)\}\s*;",
                  re.DOTALL)
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL)
FONT_NAME = re.compile(rf"\b({'|'.join(FONTS)})(?:_(\d{{1,3}}))?(?!\w)", re.IGNORECASE)
FONT_DECLARATION = re.compile(r"\blv_font_t\s+([\w]+(?:-[\w]+)*)\s*=")
SIZE_HEADER = re.compile(r"^[ \t]*\*[ \t]*Size:[ \t]*(\d{1,3})[ \t]+px\b", re.MULTILINE)
INVALID_CMAP = "字体文件的字符映射表不完整，或使用了不支持的格式。"


@dataclass(frozen=True)
class ImportedFont:
    symbols: str
    font: str | None
    size: int | None
    identifier: str
    source_font: str | None = None


def _number(value: str) -> int:
    value = value.rstrip("uUlL")
    return int(value, 16 if value.lower().startswith("0x") else 10)


def _offsets(source: str, name: str, length: int) -> list[int]:
    if not re.fullmatch(r"[A-Za-z_]\w*", name, re.ASCII):
        raise ValueError(INVALID_CMAP)
    definition = re.search(
        rf"\buint(?:8|16)_t\s+{name}\s*\[\s*\d*\s*\]\s*=\s*\{{([^}}]*)\}}",
        source,
    )
    if definition is None:
        raise ValueError(INVALID_CMAP)
    items = COMMENT.sub("", definition[1]).strip().rstrip(",").split(",")
    if len(items) != length:
        raise ValueError(INVALID_CMAP)
    return [_number(item.strip()) for item in items]


def _codepoints(source: str, entries: str) -> set[int]:
    result = set()
    for entry in re.findall(r"\{([^{}]*)\}", COMMENT.sub("", entries)):
        fields = dict(re.findall(r"\.(\w+)\s*=\s*([^,]+)", entry))
        start = _number(fields["range_start"].strip())
        length = _number(fields["range_length"].strip())
        kind = fields["type"].strip()
        if not 0 <= start < start + length <= 0x110000 or length > 65536:
            raise ValueError(INVALID_CMAP)
        if kind == "LV_FONT_FMT_TXT_CMAP_FORMAT0_TINY":
            offsets = range(length)
        elif kind == "LV_FONT_FMT_TXT_CMAP_FORMAT0_FULL":
            glyph_offsets = _offsets(source, fields["glyph_id_ofs_list"].strip(), length)
            # lv_font_conv uses zero for both the first glyph and holes in a dense range.
            offsets = [index for index, offset in enumerate(glyph_offsets) if index == 0 or offset]
        elif kind in ("LV_FONT_FMT_TXT_CMAP_SPARSE_TINY", "LV_FONT_FMT_TXT_CMAP_SPARSE_FULL"):
            count = _number(fields["list_length"].strip())
            if not 0 < count <= length:
                raise ValueError(INVALID_CMAP)
            offsets = _offsets(source, fields["unicode_list"].strip(), count)
            if not all(0 <= offset < length for offset in offsets):
                raise ValueError(INVALID_CMAP)
        else:
            raise ValueError(INVALID_CMAP)
        result.update(start + offset for offset in offsets)
    return result


def read_font_c(path: Path) -> ImportedFont:
    # Only the C identifiers and integers are parsed, so legacy Chinese comment encodings are fine.
    source = path.read_text(encoding="utf-8-sig", errors="replace")
    mapping = CMAP.search(source)
    declaration = FONT_DECLARATION.search(COMMENT.sub(" ", source))
    if mapping is None or declaration is None:
        raise ValueError("未找到 LVGL 字体的字符映射表。请导入 lv_font_conv 生成的字体 .c 文件。")
    try:
        symbols = clean_symbols("".join(chr(code) for code in sorted(_codepoints(source, mapping[1]))))
    except (KeyError, ValueError) as error:
        raise ValueError(INVALID_CMAP) from error
    if not symbols:
        raise ValueError("这份字体文件里没有可导入的字符。")

    header = source[:4096]
    name = FONT_NAME.fullmatch(declaration[1]) or FONT_NAME.fullmatch(path.stem) or FONT_NAME.search(header)
    # The original identifier can survive a later change to the typeface.
    option = re.search(r"""--font\s+(?:"([^"]+)"|'([^']+)'|(\S+))""", header)
    source_font = next((part for part in option.groups() if part is not None), None) if option else None
    family = Path(source_font.replace("\\", "/")).stem if source_font else name[1] if name else ""
    font = next((font for font in FONTS if font.casefold() == family.casefold()), None)
    size_header = SIZE_HEADER.search(header)
    size_text = size_header[1] if size_header else name[2] if name else None
    size = int(size_text) if size_text else None
    identifier = declaration[1]
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", identifier):
        identifier = font_identifier(identifier)
    return ImportedFont(symbols, font, size if size and 1 <= size <= 255 else None, identifier, source_font)
