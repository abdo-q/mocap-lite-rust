use anyhow::{Context, Result};
use clap::{Parser, Subcommand};
use std::{
    fs,
    path::{Path, PathBuf},
    process::Command,
};

const AVATAR_URL: &str = "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Models/main/2.0/CesiumMan/glTF-Binary/CesiumMan.glb";

#[derive(Parser, Debug)]
#[command(name = "mocap-lite", about = "CPU-first lightweight mocap pipeline")]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand, Debug)]
enum Commands {
    Check,
    DownloadAvatar {
        #[arg(short, long, default_value = "assets/CesiumMan.glb")]
        output: PathBuf,
    },
    Process {
        #[arg(short, long)]
        input: PathBuf,
        #[arg(short, long, default_value = "output/pose-demo.mp4")]
        output: PathBuf,
    },
    Render3d {
        #[arg(short, long)]
        input: PathBuf,
        #[arg(short, long, default_value = "output/skeleton-3d.mp4")]
        output: PathBuf,
    },
    Avatar3d {
        #[arg(short, long)]
        input: PathBuf,
        #[arg(short, long, default_value = "output/avatar-3d.mp4")]
        output: PathBuf,
        #[arg(long)]
        blender: Option<PathBuf>,
        #[arg(long)]
        blend: Option<PathBuf>,
        #[arg(long, default_value_t = 1280)]
        width: u32,
        #[arg(long, default_value_t = 720)]
        height: u32,
        #[arg(long, default_value_t = 30)]
        fps: u32,
        #[arg(long, default_value_t = 8)]
        samples: u32,
        #[arg(long, default_value_t = false)]
        no_audio: bool,
        /// Human model to animate (default: assets/low-poly-male.glb), or "procedural"
        #[arg(long)]
        model: Option<PathBuf>,
    },
    RetargetFbx {
        #[arg(short, long)]
        input: PathBuf,
        #[arg(short, long, default_value = "assets/2MScaleModel.fbx")]
        model: PathBuf,
        #[arg(short, long, default_value = "output/avatar-2mscale.blend")]
        output: PathBuf,
        #[arg(long)]
        blender: Option<PathBuf>,
        #[arg(long, default_value_t = 30)]
        fps: u32,
        #[arg(long)]
        export_fbx: Option<PathBuf>,
        #[arg(long)]
        export_glb: Option<PathBuf>,
        #[arg(long, default_value_t = false)]
        transparent: bool,
        #[arg(long, default_value_t = false)]
        vertical: bool,
    },
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    match cli.command {
        Commands::Check => check(),
        Commands::DownloadAvatar { output } => download_avatar(&output),
        Commands::Process { input, output } => process(&input, &output),
        Commands::Render3d { input, output } => render3d(&input, &output),
        Commands::Avatar3d {
            input,
            output,
            blender,
            blend,
            width,
            height,
            fps,
            samples,
            no_audio,
            model,
        } => avatar3d(
            &input,
            &output,
            blender.as_deref(),
            blend.as_deref(),
            width,
            height,
            fps,
            samples,
            no_audio,
            model.as_deref(),
        ),
        Commands::RetargetFbx {
            input,
            model,
            output,
            blender,
            fps,
            export_fbx,
            export_glb,
            transparent,
            vertical,
        } => retarget_fbx(
            &input,
            &model,
            &output,
            blender.as_deref(),
            fps,
            export_fbx.as_deref(),
            export_glb.as_deref(),
            transparent,
            vertical,
        ),
    }
}

fn check() -> Result<()> {
    println!("mocap-lite CPU mode");
    println!("ffmpeg: {}", command_exists("ffmpeg"));
    println!("python3: {}", command_exists("python3"));
    println!("GPU is optional; CPU fallback is the default.");
    Ok(())
}

fn command_exists(name: &str) -> bool {
    Command::new(name)
        .arg("--version")
        .output()
        .map(|x| x.status.success())
        .unwrap_or(false)
        || Command::new(name)
            .arg("-version")
            .output()
            .map(|x| x.status.success())
            .unwrap_or(false)
}

fn download_avatar(output: &Path) -> Result<()> {
    if let Some(parent) = output.parent() {
        fs::create_dir_all(parent)?;
    }
    println!(
        "Downloading open glTF sample avatar to {}",
        output.display()
    );
    let bytes = reqwest::blocking::get(AVATAR_URL)?
        .error_for_status()?
        .bytes()?;
    fs::write(output, &bytes)?;
    println!("Downloaded {} bytes", bytes.len());
    Ok(())
}

fn process(input: &Path, output: &Path) -> Result<()> {
    anyhow::ensure!(
        input.exists(),
        "input video does not exist: {}",
        input.display()
    );
    if let Some(parent) = output.parent() {
        fs::create_dir_all(parent)?;
    }
    let script = PathBuf::from("scripts/pose_cpu.py");
    anyhow::ensure!(script.exists(), "run this command from the repository root");
    let status = Command::new("python3")
        .arg(&script)
        .arg("--input")
        .arg(input)
        .arg("--output")
        .arg(output)
        .status()
        .context("failed to start Python CPU backend")?;
    anyhow::ensure!(status.success(), "CPU pose backend failed");
    println!("Created {}", output.display());
    Ok(())
}

fn render3d(input: &Path, output: &Path) -> Result<()> {
    anyhow::ensure!(
        input.exists(),
        "input video does not exist: {}",
        input.display()
    );
    if let Some(parent) = output.parent() {
        fs::create_dir_all(parent)?;
    }
    let script = PathBuf::from("scripts/render_3d.py");
    anyhow::ensure!(script.exists(), "run this command from the repository root");
    let status = Command::new("python3")
        .arg(&script)
        .arg("--input")
        .arg(input)
        .arg("--output")
        .arg(output)
        .status()
        .context("failed to start 3D CPU backend")?;
    anyhow::ensure!(status.success(), "3D renderer failed");
    println!("Created {}", output.display());
    Ok(())
}

fn retarget_fbx(
    input: &Path,
    model: &Path,
    output: &Path,
    blender: Option<&Path>,
    fps: u32,
    export_fbx: Option<&Path>,
    export_glb: Option<&Path>,
    transparent: bool,
    vertical: bool,
) -> Result<()> {
    anyhow::ensure!(
        input.exists(),
        "input video does not exist: {}",
        input.display()
    );
    anyhow::ensure!(
        model.exists(),
        "FBX model does not exist: {}",
        model.display()
    );
    if let Some(parent) = output.parent() {
        fs::create_dir_all(parent)?;
    }
    let script = PathBuf::from("tools/video_to_fbx.py");
    anyhow::ensure!(script.exists(), "run this command from the repository root");
    let python = if cfg!(windows) { "python" } else { "python3" };
    let mut command = Command::new(python);
    command
        .arg(&script)
        .arg("--input")
        .arg(input)
        .arg("--model")
        .arg(model)
        .arg("--output")
        .arg(output)
        .arg("--fps")
        .arg(fps.to_string());
    if let Some(path) = export_fbx {
        command.arg("--export-fbx").arg(path);
    }
    if let Some(path) = export_glb {
        command.arg("--export-glb").arg(path);
    }
    if transparent {
        command.arg("--transparent");
    }
    if vertical {
        command.arg("--vertical");
    }
    if let Some(blender) = blender {
        command.arg("--blender").arg(blender);
    }
    let status = command
        .status()
        .context("failed to start FBX retarget pipeline")?;
    anyhow::ensure!(status.success(), "FBX retarget pipeline failed");
    println!("Created retargeted Blender scene {}", output.display());
    Ok(())
}

fn avatar3d(
    input: &Path,
    output: &Path,
    blender: Option<&Path>,
    blend: Option<&Path>,
    width: u32,
    height: u32,
    fps: u32,
    samples: u32,
    no_audio: bool,
    model: Option<&Path>,
) -> Result<()> {
    anyhow::ensure!(
        input.exists(),
        "input video does not exist: {}",
        input.display()
    );
    if let Some(parent) = output.parent() {
        fs::create_dir_all(parent)?;
    }
    let script = PathBuf::from("tools/video_to_avatar.py");
    anyhow::ensure!(script.exists(), "run this command from the repository root");
    let python = if cfg!(windows) { "python" } else { "python3" };
    let mut command = Command::new(python);
    command
        .arg(&script)
        .arg("--input")
        .arg(input)
        .arg("--output")
        .arg(output)
        .arg("--width")
        .arg(width.to_string())
        .arg("--height")
        .arg(height.to_string())
        .arg("--fps")
        .arg(fps.to_string())
        .arg("--samples")
        .arg(samples.to_string());
    if let Some(blender) = blender {
        command.arg("--blender").arg(blender);
    }
    if let Some(blend) = blend {
        command.arg("--blend").arg(blend);
    }
    if no_audio {
        command.arg("--no-audio");
    }
    if let Some(model) = model {
        command.arg("--model").arg(model);
    }
    let status = command
        .status()
        .context("failed to start 3D avatar pipeline")?;
    anyhow::ensure!(status.success(), "3D avatar pipeline failed");
    println!(
        "Created 3D avatar video {} and editable Blender scene",
        output.display()
    );
    Ok(())
}
