# mocap-lite

A lightweight, CPU-first motion-capture prototype written in Rust, with a Blender scene/camera companion. The Rust app processes video with MediaPipe Pose, draws a pose overlay, or renders an animated 3D landmark skeleton. The Blender add-on creates an editable studio around an **already animated 3D actor** and automatically fits/follows that actor with an ordinary editable Blender camera.

This is an MVP—not a replacement for the full RGBMoCap application. It does **not** yet retarget the detected pose onto an arbitrary photorealistic humanoid, nor does the Blender add-on infer original camera calibration from RGB video. For full body-mesh capture and source-camera tracking, use a compatible capture/export workflow such as the original [RGBMoCap project](https://github.com/toyxyz/toyxyz_RGBMoCap), then open its animated Blender/FBX output.

## Quick start

```bash
python3 -m pip install -r requirements-cpu.txt
python3 tools/download_models.py  # no-op when the included model is present
cargo run -- check
cargo run -- download-avatar
cargo run -- process --input /path/to/video.mp4 --output output/result.mp4
cargo run -- render3d --input /path/to/video.mp4 --output output/skeleton-3d.mp4
```

## Blender: editable scene + automatic camera

The repository includes an installable Blender add-on under [`blender/`](blender/README.md). It adds a `MoCap` tab in the 3D View sidebar and can create editable world/background, floor, lights, render settings, camera, and tracking target. It supports **Fit whole clip** (one framing containing the sampled 3D motion) and **Follow motion** (keyframed camera/target from evaluated animated mesh bounds). Original actor and source-camera objects are preserved.

Build the Blender add-on ZIP:

```bash
python3 tools/package_blender_addon.py
```

Install `dist/mocap_blender_director.zip` in Blender via **Edit > Preferences > Add-ons > Install from Disk…**, enable it, select the animated actor, open the 3D View sidebar with `N`, then use **MoCap > Build editable scene + auto camera**. See [`blender/README.md`](blender/README.md) for the full workflow and limits. Claude or another coding agent can adjust `blender/scene_config.json`, the add-on, and scene assets.

The camera follows geometry already present in the Blender scene. An MP4, 2D overlay, or standalone skeleton-render video does not itself provide a rigged character. When the source project has a calibrated animated camera, preserve it and choose which camera to render from.

The repository also includes a Godot viewer for the actual CesiumMan 3D mesh. On a Linux server with Xvfb, render a short model demo with:

```bash
xvfb-run -a -s '-screen 0 1152x648x24' godot --path godot --write-movie output/avatar-demo.avi --quit-after 120
```

This displays the actual GLB mesh with its bundled animation. It is a sample animation, not a retarget of the input video; `render3d` currently renders the tracked skeleton separately.

Windows PowerShell uses the same Cargo commands after installing Rust, Python, and FFmpeg. The app does not require Blender or an NVIDIA GPU for the CPU MVP.

## License and assets

The project code is MIT licensed. The sample avatar is downloaded from the Khronos glTF Sample Models repository; review its asset license before redistribution. The MediaPipe model is downloaded from Google's MediaPipe model registry and remains subject to its terms.

The CPU Pose model is included in this private repository so Claude environments that block `storage.googleapis.com` can run without an external model download. Do not redistribute it outside the terms that apply to the MediaPipe model.

## Claude

See [CLAUDE.md](CLAUDE.md) and [blender/CLAUDE.md](blender/CLAUDE.md). Claude should run `cargo run -- check` first, preserve user files, and use CPU fallback when no CUDA GPU is available. Never upload private footage or model weights to a public repository.
