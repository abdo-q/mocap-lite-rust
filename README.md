# mocap-lite

A lightweight, CPU-first motion-capture prototype written in Rust, with a Blender scene/camera companion. The Rust app processes video with MediaPipe Pose, optionally detects hands with MediaPipe Hand Landmarker, draws a pose overlay, renders an animated 3D landmark skeleton, or builds a **neutral-gray human silhouette made of editable mesh parts** animated from the detected motion. Blender can then render a standalone MP4 and save the scene for editing.

This is an MVP—not a replacement for the full RGBMoCap application. `avatar3d` generates a neutral-gray procedural human; it does not reconstruct the person's identity, clothing, photorealistic face, or original camera calibration, and it does not retarget onto arbitrary imported rigs. When `models/hand_landmarker.task` is present, it uses detected 21-point hand landmarks; otherwise it falls back to the sparse Pose hand points. This is hand-shape tracking, not a guarantee of accurate articulated finger capture in every video. For full body-mesh capture and calibrated camera tracking, use a compatible capture/export workflow such as the original [RGBMoCap project](https://github.com/toyxyz/toyxyz_RGBMoCap), then open its animated Blender/FBX output.

## Quick start

```bash
python3 -m pip install -r requirements-cpu.txt
python3 tools/download_models.py  # downloads Pose, Hand, and Face Landmarker models
cargo run -- check
cargo run -- download-avatar
cargo run -- process --input /path/to/video.mp4 --output output/result.mp4
cargo run -- render3d --input /path/to/video.mp4 --output output/skeleton-3d.mp4
cargo run -- avatar3d --input /path/to/video.mp4 --output output/avatar-3d.mp4
```

## Generate a standalone 3D humanoid video

Install Blender 3.6+ and make its executable available on `PATH` (or set `BLENDER_BIN`). Then run:

```bash
cargo run -- avatar3d --input /path/to/video.mp4 --output output/avatar-3d.mp4
# Optional: specify a Blender executable or save the editable project elsewhere
cargo run -- avatar3d --input video.mp4 --output output/avatar-3d.mp4 --blender /path/to/blender --blend output/avatar-3d.blend
```

The command extracts MediaPipe Pose plus optional 21-point hand landmarks, builds a neutral-gray human silhouette from separate animated 3D meshes, creates an editable Blender studio/camera scene, and renders an MP4. It also copies source audio when FFmpeg is available; use `--no-audio` to omit it. The generated `.blend` is saved beside the requested video by default. The model is a procedural approximation—not photorealistic reconstruction or a copy of the person in the input—and its hand details are approximate. Keep the person visible head-to-toe in a well-lit video for best tracking. See [`blender/README.md`](blender/README.md) for details.

## Blender: editable scene + automatic camera

The repository includes an installable Blender add-on under [`blender/`](blender/README.md). It adds a `MoCap` tab in the 3D View sidebar and can create editable world/background, floor, lights, render settings, camera, and tracking target. It supports **Fit whole clip** (one framing containing the sampled 3D motion) and **Follow motion** (keyframed camera/target from evaluated animated mesh bounds). Original actor and source-camera objects are preserved.

Build the Blender add-on ZIP:

```bash
python3 tools/package_blender_addon.py
```

Install `dist/mocap_blender_director.zip` in Blender via **Edit > Preferences > Add-ons > Install from Disk…**, enable it, select the animated actor, open the 3D View sidebar with `N`, then use **MoCap > Build editable scene + auto camera**. See [`blender/README.md`](blender/README.md) for the full workflow and limits. Claude or another coding agent can adjust `blender/scene_config.json`, the add-on, and scene assets.

The add-on camera follows actual 3D geometry in the Blender scene, including the generated procedural avatar. A source MP4 does not itself provide a rigged character; `avatar3d` builds a stylized mesh representation from detected landmarks. When the source project has a calibrated animated camera, preserve it and choose which camera to render from.

The repository also includes a Godot viewer for the actual CesiumMan 3D mesh. On a Linux server with Xvfb, render a short model demo with:

```bash
xvfb-run -a -s '-screen 0 1152x648x24' godot --path godot --write-movie output/avatar-demo.avi --quit-after 120
```

This displays the actual GLB mesh with its bundled animation. It is a sample animation, not a retarget of the input video; `render3d` currently renders the tracked skeleton separately.

Windows PowerShell uses the same Cargo commands after installing Rust, Python, Blender 3.6+, and FFmpeg. The CPU-only overlay and skeleton commands do not require Blender or an NVIDIA GPU; `avatar3d` requires Blender for scene creation and rendering.

## License and assets

The project code is MIT licensed. The sample avatar is downloaded from the Khronos glTF Sample Models repository; review its asset license before redistribution. The MediaPipe model is downloaded from Google's MediaPipe model registry and remains subject to its terms.

The CPU Pose model is included in this private repository so Claude environments that block `storage.googleapis.com` can run without an external model download. Do not redistribute it outside the terms that apply to the MediaPipe model.

## Claude

See [CLAUDE.md](CLAUDE.md) and [blender/CLAUDE.md](blender/CLAUDE.md). Claude should run `cargo run -- check` first, preserve user files, and use CPU fallback when no CUDA GPU is available. Never upload private footage or model weights to a public repository.

## Retarget `2MScaleModel.fbx`

The repository also includes the supplied `assets/2MScaleModel.fbx` and an auto-rig/retarget path. It creates an editable armature with automatic weights, applies a uniform gray material, and drives the model from the exported MediaPipe Pose motion:

```bash
cargo run -- retarget-fbx \
  --input examples/person-video.mp4 \
  --model assets/2MScaleModel.fbx \
  --output output/avatar-2mscale.blend
```

On Windows PowerShell, use the same command with Windows paths. Blender 3.6+ is required; pass `--blender C:\\Path\\to\\blender.exe` when Blender is not on `PATH`. The supplied FBX is an unrigged A-pose mesh, so this path creates the armature and automatic weights before retargeting. Automatic weighting should be checked visually in Blender for any mesh-specific gaps.

## Avatar model

`avatar3d` now animates `assets/low-poly-male.glb` (CC BY 4.0, see [assets/CREDITS.md](assets/CREDITS.md)). The script rigs it at run time.

```bash
cargo run --release -- avatar3d --input video.mp4 --output output/avatar.mp4
```

- `--model assets/2MScaleModel.fbx` uses the other bundled model.
- `--model procedural` uses the earlier built-in figure.
- Waist-up footage is detected automatically: legs stay still and the camera frames the upper body.
- Fingers and facial expressions are not tracked by these avatar models.

Optional delivery modes:

```bash
# Vertical 9:16 MP4 plus editable scene
cargo run -- retarget-fbx --input examples/person-video.mp4 --vertical --output output/reels.blend

# Transparent WebM with alpha (use this for compositing over another video)
cargo run -- retarget-fbx --input examples/person-video.mp4 --transparent --output output/overlay.blend

# Export the animated result for Unity / Unreal / other DCC tools
cargo run -- retarget-fbx --input examples/person-video.mp4 --output output/avatar.blend \
  --export-fbx output/avatar.fbx --export-glb output/avatar.glb
```

The transparent mode uses WebM/VP9 because ordinary H.264 MP4 does not carry an alpha channel. The exporter now optionally stores MediaPipe Face Landmarker BlendShapes (including mouth/jaw controls) and up to four detected body poses per frame in the motion JSON. Face expressions can only be applied when the target model has compatible facial blendshapes; full sign-language fingers require a hand/finger armature and weights. `2MScaleModel.fbx` is a body mesh without those controls, so the current Blender retarget renders the first detected person and does not yet build multiple animated avatars. The retargeter applies conservative quaternion low-pass smoothing to reduce rotation jitter, but MediaPipe Pose alone is not a cinema/game-grade calibrated tracker; difficult turns, occlusion, and fast motion still need a stronger tracker and cleanup/calibration pass.

For an explicit multi-person capture file, pass `--num-poses 2` (up to 4) to `scripts/export_pose_json.py`; the resulting `poses_world` and `poses_2d` arrays preserve each detected person. The existing `retarget-fbx` command intentionally uses the first pose until a multi-avatar Blender scene builder is added.
