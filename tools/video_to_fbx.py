#!/usr/bin/env python3
"""Retarget a source video onto an unrigged 2MScaleModel FBX in Blender."""
import argparse, os, shutil, subprocess, sys, tempfile
from pathlib import Path


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True)
    p.add_argument("--model", default="assets/2MScaleModel.fbx")
    p.add_argument("--output", default="output/avatar-2mscale.blend")
    p.add_argument("--video", help="Rendered MP4 path; defaults beside the blend")
    p.add_argument("--blender")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--keep-motion", action="store_true")
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    source = Path(args.input).expanduser().resolve()
    model = Path(args.model).expanduser().resolve()
    blend = Path(args.output).expanduser().resolve()
    if not source.is_file(): p.error(f"Input video not found: {source}")
    if not model.is_file(): p.error(f"FBX model not found: {model}")
    blender_value = args.blender or os.environ.get("BLENDER_BIN") or "blender"
    blender = shutil.which(blender_value) or (str(Path(blender_value).resolve()) if Path(blender_value).is_file() else None)
    if not blender: p.error("Blender 3.6+ was not found")
    blend.parent.mkdir(parents=True, exist_ok=True)
    video = Path(args.video).expanduser().resolve() if args.video else blend.with_suffix(".mp4")
    motion = blend.with_suffix(".motion.json")
    exporter = root / "scripts" / "export_pose_json.py"
    exporter_cmd = [sys.executable, str(exporter), "--input", str(source), "--output", str(motion), "--model", str(root / "models/pose_landmarker_full.task"), "--hand-model", str(root / "models/hand_landmarker.task")]
    subprocess.run(exporter_cmd, cwd=root, check=True)
    try:
        subprocess.run([blender, "-b", "--python", str(root / "blender/fbx_retarget.py"), "--", str(model), str(motion), str(blend), str(video)], cwd=root, check=True)
        print(f"Editable retargeted Blender scene: {blend}")
        print(f"Rendered retargeted video: {video}")
        return 0
    finally:
        if motion.exists() and not args.keep_motion: motion.unlink()


if __name__ == "__main__":
    raise SystemExit(main())
