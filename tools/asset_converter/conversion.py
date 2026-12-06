from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path, PureWindowsPath

from PIL import Image, ImageOps
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from .image_c import PIXEL_BYTES, write_image_c


APP_DIR = Path(__file__).resolve().parent
FONTS = tuple(f"HarmonyOS_Sans_SC_{weight}" for weight in ("Bold", "Medium", "Regular"))
COLOR_FORMATS = tuple(PIXEL_BYTES)
SVG_SUFFIXES = {".svg", ".svgz"}
IMAGE_SUFFIXES = SVG_SUFFIXES | {
    ".png", ".bmp", ".jpg", ".jpeg", ".webp", ".gif", ".tif", ".tiff", ".ico", ".psd",
}
C_KEYWORDS = set((
    "alignas alignof auto bool break case char const constexpr continue default do double else "
    "enum extern false float for goto if inline int long nullptr register restrict return short "
    "signed sizeof static static_assert struct switch thread_local true typedef typeof typeof_unqual "
    "union unsigned void volatile while NULL"
).split())
FONT_TABLE_NAMES = {
    "font_dsc", "glyph_dsc", "glyph_bitmap", "cmaps", "cache", "kern_pairs",
    "kern_classes", "kern_pair_glyph_ids", "kern_pair_values", "kern_class_values",
    "kern_left_class_mapping", "kern_right_class_mapping",
}


def image_exports(sources: list[Path], folder: Path, names: dict[Path, str] | None = None) -> list[tuple[Path, Path]]:
    used = set()
    filenames = set()
    symbols = {}
    exports = []
    for source in sources:
        stem = unicodedata.normalize("NFKC", source.stem)
        stem = re.sub(r"[^a-zA-Z0-9_]+", "_", stem).strip("_") or "image"
        stem = stem[:80]
        if (stem[0].isdigit() or stem in C_KEYWORDS or stem.lower().startswith("lv_")
                or PureWindowsPath(f"{stem}.c").is_reserved()):
            stem = f"img_{stem}"
        name = stem
        number = 2
        while name.casefold() in used or (name + "_map").casefold() in used:
            name = f"{stem}_{number}"
            number += 1
        used.update((name.casefold(), (name + "_map").casefold()))
        filename = f"{name}.c"
        if names and names.get(source):
            try:
                filename = output_filename(names[source])
            except ValueError as error:
                raise ValueError(f"{source.name}：{error}") from error
        if filename.casefold() in filenames:
            raise ValueError(f"队列中有重复的输出文件名 {filename}，请修改后导出。")
        filenames.add(filename.casefold())
        identifier = image_identifier(Path(filename).stem)
        for symbol in (identifier, identifier + "_map"):
            key = symbol.casefold()
            if key in symbols:
                raise ValueError(f"{filename} 与 {symbols[key]} 的 C 名称冲突，请修改文件名。")
            symbols[key] = filename
        exports.append((source, folder / filename))
    return exports


def _check_size(width: int, height: int, color: str) -> None:
    bytes_per_pixel = 2 if color == "RGB565A8" else PIXEL_BYTES[color]
    if not (0 < width <= 65535 and 0 < height <= 65535 and width * bytes_per_pixel <= 65535):
        raise ValueError(f"图片尺寸 {width} × {height} 超出 LVGL 图像头部可表示的范围。")
    if width * height > 16_000_000:
        raise ValueError("单张图片最多支持 1600 万像素。")


def _read_rgba(source: Path, color: str) -> Image.Image:
    if source.suffix.lower() in SVG_SUFFIXES:
        renderer = QSvgRenderer(str(source))
        if not renderer.isValid():
            raise ValueError("无法读取 SVG 图片。")
        size = renderer.defaultSize()
        _check_size(size.width(), size.height(), color)
        surface = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
        surface.fill(Qt.GlobalColor.transparent)
        painter = QPainter(surface)
        try:
            if not painter.isActive():
                raise ValueError("无法创建 SVG 绘制画布。")
            renderer.render(painter)
        finally:
            painter.end()
        rgba = surface.convertToFormat(QImage.Format.Format_RGBA8888)
        if rgba.isNull():
            raise ValueError("无法读取 SVG 的像素数据。")
        return Image.frombytes("RGBA", (rgba.width(), rgba.height()), bytes(rgba.constBits()))

    with Image.open(source) as original:
        _check_size(*original.size, color)
        image = ImageOps.exif_transpose(original)
        _check_size(*image.size, color)
        return image.convert("RGBA")


def convert_image(source: Path, destination: Path, color: str) -> None:
    if color not in COLOR_FORMATS:
        raise ValueError("不支持此 Color format。")
    image = _read_rgba(source, color)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        staged = Path(work) / destination.name
        write_image_c(image, staged, color, image_identifier(destination.stem))
        staged.replace(destination)


def clean_symbols(text: str) -> str:
    # Text pasted into the editor often contains line breaks used to group glyphs.
    return "".join(dict.fromkeys(char for char in text if unicodedata.category(char) not in {
        "Cc", "Cs", "Zl", "Zp",
    }))


def output_filename(name: str) -> str:
    if re.search(r'[<>:"/\\|?*\x00-\x1f]', name):
        raise ValueError("请只填写文件名，移除路径分隔符或 Windows 文件名禁用字符。")
    has_suffix = name.lower().endswith(".c")
    stem = name[:-2] if has_suffix else name
    if name.endswith((" ", ".")) or not stem.strip(". "):
        raise ValueError("请填写有效的文件名，末尾不能是空格或句点。")
    filename = name if has_suffix else name + ".c"
    if PureWindowsPath(filename.split(".")[0].rstrip(" ")).is_reserved():
        raise ValueError("此名称为 Windows 保留名称，请换一个文件名。")
    if len(filename.encode("utf-16-le")) > 510:
        raise ValueError("文件名过长，请缩短后再导出。")
    return filename


font_output_filename = output_filename


def _identifier_stem(stem: str) -> str:
    name = "".join(
        char if char.isascii() else f"u{ord(char):04X}"
        for char in unicodedata.normalize("NFKC", stem)
    )
    return re.sub(r"[^A-Za-z0-9_]+", "_", name)


def image_identifier(stem: str) -> str:
    name = _identifier_stem(stem)
    if name[0].isdigit() or name.startswith("_") or name.lower().startswith("lv_") or name in C_KEYWORDS:
        return "img_" + name
    return name


def font_identifier(stem: str) -> str:
    name = _identifier_stem(stem)
    numbered_table = re.fullmatch(r"(?:unicode_list|glyph_id_ofs_list)_\d+", name)
    if name[0].isdigit() or name.startswith("_") or name in C_KEYWORDS or name in FONT_TABLE_NAMES or numbered_table:
        name = "font_" + name
    return name


def convert_font(font: str, size: int, symbols: str, destination: Path, identifier: str | None = None) -> dict:
    glyphs = clean_symbols(symbols)
    if font not in FONTS or not 1 <= size <= 255 or not glyphs:
        raise ValueError("请选择内置字体，设置 1–255 px 字号，并输入有效的 Symbols。")
    runtime = APP_DIR / "runtime" / "node.exe"
    node = str(runtime) if runtime.is_file() else shutil.which("node")
    if not node:
        raise RuntimeError("找不到 Node.js。可运行便携版，或为源码运行环境安装 Node.js。")

    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        staged = Path(work) / destination.name
        request = {"font": str(APP_DIR / "fonts" / f"{font}.ttf"), "size": size,
                   "symbols": glyphs, "requestedSymbols": symbols, "output": str(staged),
                   "identifier": identifier or font_identifier(destination.stem)}
        result = subprocess.run(
            [node, str(APP_DIR / "convert_font.cjs")],
            input=json.dumps(request),
            encoding="utf-8",
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            detail = result.stderr.strip()
            if "doesn't have any characters included" in detail:
                raise ValueError("这款字体没有包含输入的字符。")
            raise RuntimeError(detail or f"字体转换失败（退出代码 {result.returncode}）。")
        report = json.loads(result.stdout)
        staged.replace(destination)
        return report
