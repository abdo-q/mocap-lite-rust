#!/usr/bin/env python3
"""Turn a video into an editable Blender scene and a rendered stylized 3D avatar video."""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Source person video")
    parser.add_argument("--output", default="output/avatar-3d.mp4", help="Rendered avatar video")
    parser.add_argument("--blend", help="Editable Blender project path (defaults beside the video)")
    parser.add_argument("--blender", help="Blender executable (or set BLENDER_BIN / add blender to PATH)")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=int, default=30, help="Output frame rate; high-FPS source videos are downsampled")
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--no-audio", action="store_true", help="Do not copy source audio to the output")
    parser.add_argument("--keep-motion", action="store_true", help="Keep the intermediate motion JSON")
    parser.add_argument("--model", default="assets/low-poly-male.glb", dest="avatar",
                        help="Human model to animate, or 'procedural' for the built-in figure")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    source = Path(args.input).expanduser().resolve()
    output = Path(args.output).expanduser().resolve()
    blend = Path(args.blend).expanduser().resolve() if args.blend else output.with_suffix(".blend")
    if not source.is_file():
        parser.error(f"Input video not found: {source}")
    blender_value = args.blender or os.environ.get("BLENDER_BIN") or "blender"
    blender = shutil.which(blender_value)
    if not blender and Path(blender_value).is_file():
        blender = str(Path(blender_value).expanduser().resolve())
    if not blender:
        parser.error("Blender executable not found. Install Blender 3.6+ and put it on PATH, set BLENDER_BIN, or pass --blender /path/to/blender.")

    output.parent.mkdir(parents=True, exist_ok=True)
    blend.parent.mkdir(parents=True, exist_ok=True)
    fd, motion_name = tempfile.mkstemp(prefix="mocap-lite-", suffix=".json", dir=str(output.parent))
    os.close(fd)
    motion = Path(motion_name)
    silent_output = output.with_name(f".{output.stem}.render.mp4")
    render_pattern = f"{silent_output.stem}*.mp4"
    try:
        for stale in output.parent.glob(render_pattern):
            stale.unlink()
        exporter = root / "scripts" / "export_pose_json.py"
        model = root / "models" / "pose_landmarker_full.task"
        hand_model = root / "models" / "hand_landmarker.task"
        subprocess.run(
            [sys.executable, str(exporter), "--input", str(source), "--output", str(motion), "--model", str(model), "--hand-model", str(hand_model)],
            cwd=root, check=True,
        )
        if args.avatar == "procedural":
            builder = root / "blender" / "build_animated_avatar.py"
            model_args = ["--repo", str(root)]
        else:
            avatar = Path(args.avatar).expanduser()
            avatar = avatar.resolve() if avatar.is_file() else root / args.avatar
            if not avatar.is_file():
                raise RuntimeError(f"Avatar model not found: {args.avatar}")
            builder = root / "blender" / "retarget_model.py"
            model_args = ["--model", str(avatar)]
        subprocess.run(
            [blender, "-b", "--python-exit-code", "1", "--python", str(builder), "--", "--motion", str(motion), "--video", str(silent_output),
             "--blend", str(blend), *model_args, "--width", str(args.width), "--height", str(args.height),
             "--fps", str(args.fps), "--samples", str(args.samples)],
            cwd=root, check=True,
        )
        render_candidates = list(output.parent.glob(render_pattern))
        if not render_candidates and silent_output.is_file():
            render_candidates = [silent_output]
        if not render_candidates:
            raise RuntimeError(f"Blender finished without creating an MP4 matching {render_pattern}")
        rendered = max(render_candidates, key=lambda path: path.stat().st_mtime)
        ffmpeg = shutil.which("ffmpeg")
        if not args.no_audio and ffmpeg:
            muxed = output.with_name(f".{output.stem}.muxed.mp4")
            result = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(rendered), "-i", str(source),
                 "-map", "0:v:0", "-map", "1:a?", "-c:v", "copy", "-c:a", "aac", "-shortest", str(muxed)],
                check=False,
            )
            if result.returncode == 0 and muxed.is_file():
                os.replace(muxed, output)
            else:
                print("Warning: audio mux failed; keeping the silent rendered avatar video.", file=sys.stderr)
                if muxed.exists():
                    muxed.unlink()
                shutil.copy2(rendered, output)
        else:
            shutil.copy2(rendered, output)
        print(f"3D avatar video: {output}")
        print(f"Editable Blender scene: {blend}")
        if args.keep_motion:
            print(f"Pose JSON: {motion}")
        return 0
    finally:
        for rendered_temp in output.parent.glob(render_pattern):
            rendered_temp.unlink()
        if silent_output.exists():
            silent_output.unlink()
        if motion.exists() and not args.keep_motion:
            motion.unlink()
        muxed_tmp = output.with_name(f".{output.stem}.muxed.mp4")
        if muxed_tmp.exists():
            muxed_tmp.unlink()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode or 1)
    except RuntimeError as exc:
        raise SystemExit(str(exc))
