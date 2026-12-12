# LVGL 9 素材转换器

[下载 Windows x64 便携版](https://github.com/MikuAiDo/LVGL-Asset-Converter/releases/latest)

便携版适用于 Windows x64。解压整个目录后双击 `LVGL_Asset_Converter.exe`，保留同级的 `_internal` 文件夹。图片和字体转换均在本机完成。

右上角可切换图片和字体，两页会保留本次输入。按 `Ctrl+O` 为当前页面选择图片或字体 .c，按 `Ctrl+Enter` 导出。软件会记住上次成功导出的目录，点击「打开目录」即可查看文件。

## 图片转换

把图片拖进窗口，或点击「选择图片」批量导入。选择 **Color format**、输出目录，点击「导出图片 .c」。默认 **RGB565A8**，也支持 RGB565、RGB888、XRGB8888、ARGB8888。RGB565A8 和 ARGB8888 保留透明度，其他三种格式只输出色彩。

支持 PNG、BMP、JPG、JPEG、WebP、SVG、SVGZ、GIF、TIFF、ICO、PSD。多帧位图导出首帧。每张图最多 1600 万像素，宽高与行步长须符合 LVGL 的图像头部限制。

图片队列右侧的「输出文件名」可逐行编辑。例如输入 `menu_bg` 或 `menu_bg.c`，该图片会导出为 `menu_bg.c`，项目中使用 `LV_IMAGE_DECLARE(menu_bg);`。清空某一行的名称可恢复该图的默认名。默认名根据源图片生成，同批默认名重复时会加上数字后缀。

自定义文件名支持中文和空格。生成 C 变量名时，中文转换为 Unicode 编码，空格和连字符转换为下划线。鼠标停留在文件名上可查看图片声明。同批文件名或 C 名称冲突时，窗口底部会提示修改。选中源图片后按 `Delete` 可移出队列。

批量转换时，队列逐项显示等待、转换中、完成或失败。鼠标停留在「失败」上可查看原因。导出后点击「查看文件」可打开本次输出目录。

批量转换有失败项时，可点击「重试失败项」，只转换失败的图片。修改输出目录后，队列会清除旧目录的转换状态。

## 字体转换

选择 **HarmonyOS_Sans_SC_Bold**、**HarmonyOS_Sans_SC_Medium** 或 **HarmonyOS_Sans_SC_Regular**，填写像素字号和 **Symbols**。直接粘贴实际使用的字符。转换器去除重复项和换行，保留空格，并在转换后提示字体缺少的字形。

输入时可查看去重后的字符数、字形预览及输出文件名。预览区最多按 48 px 显示，导出使用所设字号。

给现有字体加字时，点击「导入字体 .c…」，或把一个由 `lv_font_conv` 生成的字体 `.c` 拖进窗口。每次成功导入都会用该文件的字符替换当前 Symbols，并把光标移到末尾，方便继续加字。识别到内置字体和字号时会自动填入。

如果原字体不属于三款内置 HarmonyOS 字体，导入后需明确选择一款内置字体才能导出。字符会用所选字体重新生成，字形可能与原文件不同。带连字符的字体变量名会转换成合法的 C 标识符。

自定义「导出文件名」会同步设置 C 字体变量名。输入 `menu_font` 或 `menu_font.c` 都会导出 `menu_font.c`，项目中可用 `LV_FONT_DECLARE(menu_font);` 声明。文件名中的空格、连字符等符号在变量名中转为下划线，中文转为 Unicode 编码，数字开头或关键字会加上 `font_` 前缀。导出前可在窗口底部查看实际声明。

清空文件名可恢复默认命名。新建字体按字体名和字号命名，导入字体沿用原文件名及原变量名。每次成功导入另一份字体时也会恢复该文件的名字。

文件写到当前输出目录，遇到同名文件会询问是否覆盖。点击「新建字体」可清空字符并恢复自动命名。

字体文件顶部的 `Opts` 注释记录字体名、字号、输入的 Symbols 和输出文件名。换行及会破坏 C 注释的字符以 Unicode 转义记录。

例如新建字体时选择 Bold、70 px，输出 `HarmonyOS_Sans_SC_Bold_70.c`，C 变量同名。字体使用 4 bpp、非压缩位图，按官网规则生成字偶距表，并省略 `.static_bitmap = 0,` 初始化项。若生成结果提示需要大字体配置，在项目的 `lv_conf.h` 中设置 `LV_FONT_FMT_TXT_LARGE 1`。

将输出加入 LVGL 9 项目后，在调用处用 `LV_IMAGE_DECLARE(my_icon);` 或 `LV_FONT_DECLARE(HarmonyOS_Sans_SC_Bold_70);` 声明资源。图片和字体文件均会自动检测 `lvgl.h`，也支持 `lvgl/lvgl.h` 和项目显式定义的 `LV_LVGL_H_INCLUDE_SIMPLE`。

## 从源码运行或打包

从工作区根目录运行以下命令。源码模式需要 Python 和 Node.js。

```powershell
python -m pip install -r tools/asset_converter/requirements.txt
npm.cmd ci --prefix tools/asset_converter/vendor
python -m tools.asset_converter.app
```

安装 PyInstaller 后运行 `./packaging/build_asset_converter.ps1`，生成 `dist/LVGL_Asset_Converter.zip`。

图片转换采用 [LVGL 官网的 v9 图片转换器](https://lvgl.io/tools/imageconverter) 的 C 文件布局。半透明像素以 Windows Chrome 和 Edge 的默认 sRGB Canvas 2D 输出为参考。`srgb_canvas_readback.bin` 来自一张 256 × 256 的 RGBA PNG，横坐标是输入灰度，纵坐标是输入 Alpha。用 `drawImage` 绘制后，按行取 `getImageData` 返回的红色通道即可重建查表文件。浏览器切换渲染后端时，个别边界值的舍入可能不同。

字体转换使用 [lv_font_conv](https://github.com/lvgl/lv_font_conv) 1.5.3，内置字体来自用户提供的三个 TTF 文件。
