use anyhow::{Context, Result};
use clap::{Parser, Subcommand};
use std::{fs, path::{Path, PathBuf}, process::Command};

const AVATAR_URL: &str = "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Models/main/2.0/CesiumMan/glTF-Binary/CesiumMan.glb";

#[derive(Parser, Debug)]
#[command(name = "mocap-lite", about = "CPU-first lightweight mocap pipeline")]
struct Cli {
    #[command(subcommand)] command: Commands,
}

#[derive(Subcommand, Debug)]
enum Commands {
    Check,
    DownloadAvatar { #[arg(short, long, default_value = "assets/CesiumMan.glb")] output: PathBuf },
    Process { #[arg(short, long)] input: PathBuf, #[arg(short, long, default_value = "output/pose-demo.mp4")] output: PathBuf },
    Render3d { #[arg(short, long)] input: PathBuf, #[arg(short, long, default_value = "output/skeleton-3d.mp4")] output: PathBuf },
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    match cli.command {
        Commands::Check => check(),
        Commands::DownloadAvatar { output } => download_avatar(&output),
        Commands::Process { input, output } => process(&input, &output),
        Commands::Render3d { input, output } => render3d(&input, &output),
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
    Command::new(name).arg("--version").output().map(|x| x.status.success()).unwrap_or(false)
        || Command::new(name).arg("-version").output().map(|x| x.status.success()).unwrap_or(false)
}

fn download_avatar(output: &Path) -> Result<()> {
    if let Some(parent) = output.parent() { fs::create_dir_all(parent)?; }
    println!("Downloading open glTF sample avatar to {}", output.display());
    let bytes = reqwest::blocking::get(AVATAR_URL)?.error_for_status()?.bytes()?;
    fs::write(output, &bytes)?;
    println!("Downloaded {} bytes", bytes.len());
    Ok(())
}

fn process(input: &Path, output: &Path) -> Result<()> {
    anyhow::ensure!(input.exists(), "input video does not exist: {}", input.display());
    if let Some(parent) = output.parent() { fs::create_dir_all(parent)?; }
    let script = PathBuf::from("scripts/pose_cpu.py");
    anyhow::ensure!(script.exists(), "run this command from the repository root");
    let status = Command::new("python3")
        .arg(&script).arg("--input").arg(input).arg("--output").arg(output)
        .status().context("failed to start Python CPU backend")?;
    anyhow::ensure!(status.success(), "CPU pose backend failed");
    println!("Created {}", output.display());
    Ok(())
}

fn render3d(input: &Path, output: &Path) -> Result<()> {
    anyhow::ensure!(input.exists(), "input video does not exist: {}", input.display());
    if let Some(parent) = output.parent() { fs::create_dir_all(parent)?; }
    let script = PathBuf::from("scripts/render_3d.py");
    anyhow::ensure!(script.exists(), "run this command from the repository root");
    let status = Command::new("python3").arg(&script).arg("--input").arg(input).arg("--output").arg(output)
        .status().context("failed to start 3D CPU backend")?;
    anyhow::ensure!(status.success(), "3D renderer failed");
    println!("Created {}", output.display());
    Ok(())
}
