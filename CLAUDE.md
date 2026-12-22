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
7. To create a standalone animated 3D humanoid video and an editable Blender project, install Blender 3.6+ and run `cargo run -- avatar3d --input video.mp4 --output output/avatar-3d.mp4`. Use a short input and `--width 640 --height 360` for a first render test.
8. To verify the actual sample GLB avatar renders, use Godot with Xvfb: `xvfb-run -a -s '-screen 0 1152x648x24' godot --path godot --write-movie output/avatar-demo.avi --quit-after 120`.

## Blender Scene Director

For Blender scene editing, read `blender/README.md` and `blender/CLAUDE.md`. The add-on works on an already animated 3D mesh/armature in Blender, creates editable stage objects, and fits or follows the actor with a camera based on evaluated 3D bounds. Package it with `python3 tools/package_blender_addon.py`; validate with `python3 -m py_compile blender/mocap_blender_director/__init__.py tools/package_blender_addon.py` and parse `blender/scene_config.json` before delivery.

`avatar3d` auto-rigs `assets/low-poly-male.glb` (credit in `assets/CREDITS.md`) and drives it from sparse MediaPipe Pose landmarks; `--model procedural` selects the older built-in figure. It does not recover a person's likeness/clothing/expression or retarget arbitrary rigs: only models with a joint profile in `blender/retarget_model.py` are supported. Do not claim photorealistic video-to-mesh capture or real articulated finger tracking. The CesiumMan sample uses its own bundled animation. If Blender is available, test on a short video, inspect the rendered MP4, and open the saved `.blend`; save new projects under `output/` and never overwrite the user's original project.

Never delete user videos, models, projects, or output files. Do not put secrets in source files. The avatar URL must remain an open sample asset and its license must be checked before redistribution.
