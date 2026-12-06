from pathlib import Path

root = Path(SPECPATH).parent
assets = root / "tools" / "asset_converter"
node = root / "build" / "asset-converter-node"
app_dir = "tools/asset_converter"
name = "LVGL_Asset_Converter"

a = Analysis(
    [str(root / "packaging" / "asset_converter_launcher.py")],
    pathex=[str(root)],
    datas=[
        (str(assets / "asset_converter.ico"), app_dir),
        (str(assets / "fonts"), f"{app_dir}/fonts"),
        (str(assets / "convert_font.cjs"), app_dir),
        (str(assets / "srgb_canvas_readback.bin"), app_dir),
        (str(assets / "vendor" / "node_modules" / "lv_font_conv"), f"{app_dir}/vendor/node_modules/lv_font_conv"),
        (str(assets / "vendor" / "LVGL-LICENSE.txt"), f"{app_dir}/vendor"),
        (str(node / "node.exe"), f"{app_dir}/runtime"),
        (str(node / "LICENSE.txt"), f"{app_dir}/runtime"),
    ],
    excludes=["numpy"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=False,
          icon=str(assets / "asset_converter.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name=name)
