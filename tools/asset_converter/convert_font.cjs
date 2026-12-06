"use strict";

const fs = require("node:fs");
const path = require("node:path");
const upstream = "./vendor/node_modules/lv_font_conv/lib/";
const collectFont = require(upstream + "collect_font_data");
const writeLvgl = require(upstream + "writers/lvgl");

const LVGL_HEADER = `#ifdef __has_include
    #if __has_include("lvgl.h")
        #ifndef LV_LVGL_H_INCLUDE_SIMPLE
            #define LV_LVGL_H_INCLUDE_SIMPLE
        #endif
    #endif
#endif

#ifdef LV_LVGL_H_INCLUDE_SIMPLE
    #include "lvgl.h"
#else
    #include "lvgl/lvgl.h"
#endif`;

async function main() {
  const { font, size, symbols, requestedSymbols = symbols, output, identifier } = JSON.parse(fs.readFileSync(0, "utf8"));
  const fontName = path.basename(font);
  const outputName = path.basename(output);
  // Keep the original Symbols on one line without letting them close or nest the C comment.
  const commentSymbols = requestedSymbols.replace(
    /\/(?=\*)|(?<=\*)\/|[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g,
    char => "\\u" + char.charCodeAt(0).toString(16).toUpperCase().padStart(4, "0"),
  );
  const args = {
    font: [{
      source_path: fontName,
      source_bin: fs.readFileSync(font),
      ranges: [{ symbols }]
    }],
    size,
    output,
    lv_font_name: identifier,
    bpp: 4,
    no_compress: true,
    opts_string: `--bpp 4 --size ${size} --no-compress --stride 1 --align 1 --font ${fontName}`
      + ` --symbols ${commentSymbols} --format lvgl`
      + (identifier && identifier !== path.parse(outputName).name ? ` --lv-font-name ${identifier}` : "")
      + ` -o ${/\s/.test(outputName) ? JSON.stringify(outputName) : outputName}`
  };
  const fontData = await collectFont(args);
  const available = new Set(fontData.glyphs.map(glyph => glyph.code));
  const missing = Array.from(symbols).filter(char => !available.has(char.codePointAt(0)));
  const files = writeLvgl(args, fontData);
  let source = files[output]
    .replace(/#ifdef LV_LVGL_H_INCLUDE_SIMPLE\n#include "lvgl\.h"\n#else\n#include "lvgl\/lvgl\.h"\n#endif/, LVGL_HEADER)
    .replace(/^[ \t]*\.static_bitmap[ \t]*=[ \t]*0,[ \t]*\r?\n/gm, "")
    .replace(/^(#\s*error "Too large font or glyphs[^"\r\n]*")\)$/m, "$1");
  // The writer uppercases the variable name for its guard. An imported
  // all-caps variable needs a distinct guard to keep its declaration valid.
  if (identifier && identifier === identifier.toUpperCase()) {
    const guard = identifier + "_ENABLED";
    source = source.replace(
      `#ifndef ${identifier}\n#define ${identifier} 1\n#endif\n\n#if ${identifier}\n`,
      `#ifndef ${guard}\n#define ${guard} 1\n#endif\n\n#if ${guard}\n`,
    ).replace(`#endif /*#if ${identifier}*/`, `#endif /*#if ${guard}*/`);
  }
  fs.writeFileSync(output, source, "utf8");
  process.stdout.write(JSON.stringify({ missing, needsLargeFont: source.includes("#if (LV_FONT_FMT_TXT_LARGE == 0)") }));
}

main().catch(error => {
  process.stderr.write(error.message);
  process.exitCode = 1;
});
