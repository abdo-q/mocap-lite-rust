# Claude instructions for mocap-lite

Read this file before changing or running the project.

## Goal
mocap-lite is a small CPU-first motion-capture prototype. It is not the full RGBMoCap application and must not claim Blender-quality retargeting.

## Safe workflow
1. Run `cargo run -- check`.
2. Install the CPU dependencies with `python3 -m pip install -r requirements-cpu.txt`.
3. Confirm `models/pose_landmarker_full.task` is present. The repository includes a copy so the workflow does not depend on storage.googleapis.com. If it is missing, run `python3 tools/download_models.py`.
4. Download the open Khronos glTF sample with `cargo run -- download-avatar`.
5. Process a user-provided video with `cargo run -- process --input video.mp4 --output output/result.mp4`.
6. To create a standalone animated 3D skeleton video, run `cargo run -- render3d --input video.mp4 --output output/skeleton-3d.mp4`.
7. To verify the actual GLB avatar renders, use Godot with Xvfb: `xvfb-run -a -s '-screen 0 1152x648x24' godot --path godot --write-movie output/avatar-demo.avi --quit-after 120`.

Never delete user videos, models, projects, or output files. Do not put secrets in source files. The avatar URL must remain an open sample asset and its license must be checked before redistribution.
