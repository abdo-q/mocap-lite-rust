# mocap-lite

A lightweight, CPU-first motion-capture prototype written in Rust. It processes a video with MediaPipe Pose and draws motion landmarks over the source. It also downloads an open Khronos glTF sample avatar as the first retargeting asset.

This is an MVP, not the full RGBMoCap application: it creates a pose-overlay MP4 and a CPU-rendered animated 3D skeleton MP4. Full humanoid mesh retargeting, an interactive 3D viewport, and GLB/BVH export are planned next.

## Quick start

```bash
python3 -m pip install -r requirements-cpu.txt
python3 tools/download_models.py  # no-op when the included model is present
cargo run -- check
cargo run -- download-avatar
cargo run -- process --input /path/to/video.mp4 --output output/result.mp4
cargo run -- render3d --input /path/to/video.mp4 --output output/skeleton-3d.mp4
```

The repository also includes a Godot viewer for the actual CesiumMan 3D mesh. On a Linux server with Xvfb, render a short model demo with:

```bash
xvfb-run -a -s '-screen 0 1152x648x24' godot --path godot --write-movie output/avatar-demo.avi --quit-after 120
```

This displays the actual GLB mesh with its bundled animation. Video-to-mesh retargeting is the next integration step; `render3d` currently renders the tracked skeleton separately.

Windows PowerShell uses the same Cargo commands after installing Rust, Python, and FFmpeg. The app does not require Blender or an NVIDIA GPU for the CPU MVP.

## License and assets

The code is MIT licensed. The sample avatar is downloaded from the Khronos glTF Sample Models repository; review its asset license before redistribution. The MediaPipe model is downloaded from Google's MediaPipe model registry and remains subject to its terms.

The CPU Pose model is included in this private repository so Claude environments that block `storage.googleapis.com` can run without an external model download. Do not redistribute it outside the terms that apply to the MediaPipe model.

## Claude

See [CLAUDE.md](CLAUDE.md). Claude should run `cargo run -- check` first, preserve user files, and use CPU fallback when no CUDA GPU is available.
