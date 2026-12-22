# Blender Scene Director — Claude workflow

Read the root `CLAUDE.md`, this guide, and `blender/README.md` before editing.

## Purpose

This folder includes an installable Blender scene/camera companion and `build_animated_avatar.py`, which creates a stylized procedural humanoid from sparse MediaPipe Pose landmarks. It does not retarget onto arbitrary imported rigs, recover identity/clothing/expressions, or capture true articulated finger motion. The bundled CesiumMan sample has its own demo animation and is not used by `avatar3d`.

## Safe edit loop

1. Inspect the current git status and preserve user changes.
2. Read `blender/scene_config.json` and change only settings requested by the user.
3. Use `python3 tools/package_blender_addon.py` to package the add-on after changes.
4. Run `python3 -m py_compile scripts/export_pose_json.py tools/video_to_avatar.py blender/build_animated_avatar.py blender/mocap_blender_director/__init__.py tools/package_blender_addon.py` and parse the JSON with Python.
5. If Blender is installed, test `avatar3d` on a short video, inspect the MP4 and saved `.blend`, and verify the generated camera, floor, lights, and playback at start/middle/end. Never overwrite the user's source project.
6. Save all generated `.blend` and render files under `output/` with new names. Do not commit user footage, licensed model weights, or generated private motion data.
7. Update the root README and `blender/README.md` when behavior changes.

## Blender editing rules

- Keep actor/armature and source cameras intact. Generated objects belong only to the `MoCap Scene Director` collection.
- The **Follow motion** camera is driven by evaluated 3D mesh bounds sampled across the current Blender frame range. It is not a video-to-3D camera reconstruction algorithm.
- The **Fit whole clip** camera should include the union of the sampled subject bounds. A saved source camera may be preferred when the source application exported calibrated camera tracking.
- Keep scene setup idempotent: running the operator twice may replace only objects within the generated collection.
- Keep materials, stage, cameras, lights, props, and scenes ordinary Blender data so a human or Claude can edit them afterward.
- Preserve existing project files and outputs; use versioned/new output filenames.

## Avoid overclaiming

Never say that `avatar3d` produces a photorealistic human, captures expressions, tracks articulated fingers, or retargets arbitrary rigs. It creates a stylized procedural mesh character animated from Pose landmarks. For accurate full-body video-to-3D capture, use an appropriate model/exporter (for example the original RGBMoCap workflows) and pass its actual animated Blender scene/FBX into the Scene Director.
