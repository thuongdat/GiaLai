#!/usr/bin/env python3
"""Đóng gói plugin thành dist/river_cross_section_plugin_v<version>.zip (cài bằng Install from ZIP)."""
import configparser
import pathlib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
PLUGIN = ROOT / "river_cross_section"
INCLUDE = {".py", ".txt", ".png", ".md"}

meta = configparser.ConfigParser()
meta.read(PLUGIN / "metadata.txt", encoding="utf-8")
version = meta["general"]["version"]
out = ROOT / "dist" / f"river_cross_section_plugin_v{version}.zip"
out.parent.mkdir(exist_ok=True)

with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(PLUGIN.rglob("*")):
        if f.is_file() and f.suffix in INCLUDE and "__pycache__" not in f.parts:
            z.write(f, f.relative_to(ROOT).as_posix())
print(out)
