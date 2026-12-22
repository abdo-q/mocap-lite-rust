# Blender Scene Director — Claude workflow

Read the root `CLAUDE.md`, this guide, and `blender/README.md` before editing.

## Purpose

This folder adds an installable Blender companion for scene dressing and camera framing of an already animated 3D mesh/armature. It does not claim automatic retargeting of MediaPipe landmarks onto arbitrary human rigs. The current Rust/MediaPipe pipeline outputs pose overlays or an animated 3D skeleton render; the bundled CesiumMan sample has its own demo animation.

## Safe edit loop

1. Inspect the current git status and preserve user changes.
2. Read `blender/scene_config.json` and change only settings requested by the user.
3. Use `python3 tools/package_blender_addon.py` to package the add-on after changes.
4. Run `python3 -m py_compile blender/mocap_blender_director/__init__.py tools/package_blender_addon.py` and parse the JSON with Python.
5. If Blender is installed, run the add-on in a temporary copy of a test `.blend`; never overwrite the user's source project. Verify the generated camera, target, floor, lights, render dimensions, and playback at the first/middle/last frames.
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

Never say that the app produces a photorealistic human, finger/face capture, or universal rig retargeting unless that code is implemented and tested. For accurate full-body video-to-3D capture, use an appropriate model/exporter (for example the original RGBMoCap workflows) and pass its actual animated Blender scene/FBX into the Scene Director.
