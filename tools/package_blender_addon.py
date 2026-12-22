#!/usr/bin/env python3
"""Package the Blender add-on as a zip Blender can install from Preferences."""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "blender" / "mocap_blender_director" / "__init__.py"
CONFIG = ROOT / "blender" / "scene_config.json"
OUTPUT = ROOT / "dist" / "mocap_blender_director.zip"


def main() -> None:
    if not SOURCE.is_file():
        raise SystemExit(f"Add-on source not found: {SOURCE}")
    if not CONFIG.is_file():
        raise SystemExit(f"Scene settings not found: {CONFIG}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.write(SOURCE, "mocap_blender_director/__init__.py")
        archive.write(CONFIG, "mocap_blender_director/scene_config.json")
    print(f"Created Blender add-on: {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
