from __future__ import annotations

from pathlib import Path
from struct import iter_unpack

from PIL import Image


PIXEL_BYTES = {"RGB565A8": 3, "RGB565": 2, "RGB888": 3, "XRGB8888": 4, "ARGB8888": 4}

# Recorded by drawing an RGBA PNG into the default sRGB Canvas 2D context in
# Windows Chrome and Edge. Each row is one alpha value, indexed by source RGB
# channel. Keep the browser's round trip so offline exports use the same bytes.
_CANVAS_READBACK = Path(__file__).with_name("srgb_canvas_readback.bin").read_bytes()
CANVAS_CHANNELS = tuple(_CANVAS_READBACK[start:start + 256] for start in range(0, 256 * 256, 256))


def _pixel_data(image: Image.Image, color: str) -> tuple[bytearray, bytearray]:
    pixels = iter_unpack("4B", image.tobytes())
    rgb = bytearray()
    alpha_plane = bytearray()
    if color in ("RGB565A8", "RGB565"):
        keep_alpha = color == "RGB565A8"
        for red, green, blue, alpha in pixels:
            channels = CANVAS_CHANNELS[alpha]
            r5 = min(31, (channels[red] + 4) // 8)
            g6 = min(63, (channels[green] + 2) // 4)
            b5 = min(31, (channels[blue] + 4) // 8)
            pixel = (r5 << 11) | (g6 << 5) | b5
            rgb.extend((pixel & 0xff, pixel >> 8))
            if keep_alpha:
                alpha_plane.append(alpha)
    else:
        for red, green, blue, alpha in pixels:
            channels = CANVAS_CHANNELS[alpha]
            rgb.extend((channels[blue], channels[green], channels[red]))
            if color != "RGB888":
                rgb.append(alpha if color == "ARGB8888" else 255)
    return rgb, alpha_plane


def write_image_c(image: Image.Image, destination: Path, color: str, name: str | None = None) -> None:
    name = name or destination.stem
    attribute = f"LV_ATTRIBUTE_IMAGE_{name.upper()}"
    width, height = image.size
    pixels, alpha = _pixel_data(image, color)
    row_bytes = width * (2 if alpha else PIXEL_BYTES[color])

    with destination.open("w", encoding="ascii", newline="\n") as output:
        output.write(f"""#ifdef __has_include
    #if __has_include("lvgl.h")
        #ifndef LV_LVGL_H_INCLUDE_SIMPLE
            #define LV_LVGL_H_INCLUDE_SIMPLE
        #endif
    #endif
#endif

#if defined(LV_LVGL_H_INCLUDE_SIMPLE)
    #include "lvgl.h"
#else
    #include "lvgl/lvgl.h"
#endif


#ifndef LV_ATTRIBUTE_MEM_ALIGN
#define LV_ATTRIBUTE_MEM_ALIGN
#endif

#ifndef {attribute}
#define {attribute}
#endif

const LV_ATTRIBUTE_MEM_ALIGN LV_ATTRIBUTE_LARGE_CONST {attribute} uint8_t {name}_map[] = {{
""")
        for offset in range(0, len(pixels), row_bytes):
            row = pixels[offset:offset + row_bytes]
            output.write("  0x" + row.hex(" ").replace(" ", ", 0x") + ", \n")
        if alpha:
            output.write("\n")
            for offset in range(0, len(alpha), width):
                row = alpha[offset:offset + width]
                output.write("  0x" + row.hex(" ").replace(" ", ", 0x") + ", \n")
        output.write(f"""}};

const lv_image_dsc_t {name} = {{
  .header.cf = LV_COLOR_FORMAT_{color},
  .header.magic = LV_IMAGE_HEADER_MAGIC,
  .header.w = {width},
  .header.h = {height},
  .data_size = {width * height} * {PIXEL_BYTES[color]},
  .data = {name}_map,
}};
""")
