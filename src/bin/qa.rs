use anyhow::{Context, Result, bail};
use std::{path::Path, time::Duration};
use thuyet_minh::{Job, Runtime, Stage, Status};

fn main() -> Result<()> {
    let mut args = std::env::args_os().skip(1);
    let mode = args.next().unwrap_or_default();
    if mode == "help" || mode == "--help" || mode.is_empty() {
        println!(
            "qa run <mp4> | qa run-subtitles <mp4> | qa preview <mp4> | qa resume <id> | qa recover-subtitles <id> | qa pause-test <mp4> | qa pause-run <mp4> | qa status <id> | qa sync-project <id> | qa voice [voice_id] | qa revoice <id> <voice_id> | qa stage <id> <0..5> | qa project-create <name> [profile] | qa project-run <project_id> <mp4>"
        );
        return Ok(());
    }
    let mut runtime = Runtime::discover()?;
    let command = mode.to_str().context("Invalid mode")?;
    if matches!(
        command,
        "run"
            | "run-subtitles"
            | "preview"
            | "pause-test"
            | "pause-run"
            | "resume"
            | "stage"
            | "revoice"
            | "recover-subtitles"
            | "project-run"
    ) {
        runtime.start_qa_monitor(command)?;
    }
    let result = execute(&runtime, mode, args);
    let measured = runtime.qa_event(serde_json::json!({"event":"finish","ok":result.is_ok()}));
    result.and(measured)
}

fn execute(
    runtime: &Runtime,
    mode: std::ffi::OsString,
    mut args: impl Iterator<Item = std::ffi::OsString>,
) -> Result<()> {
    if mode == "project-create" {
        let name = args.next().context("Missing project name")?;
        let profile = match args.next().and_then(|v| v.into_string().ok()).as_deref() {
            Some("tien-hiep") => thuyet_minh::TranslationProfile::Historical,
            Some("co-trang") => thuyet_minh::TranslationProfile::CoTrang,
            Some("xuyen-khong") => thuyet_minh::TranslationProfile::XuyenKhong,
            Some("hien-dai") => thuyet_minh::TranslationProfile::HienDai,
            _ => thuyet_minh::TranslationProfile::Auto,
        };
        let proj =
            runtime.create_project(&name.to_string_lossy(), profile, None, true, true, "")?;
        println!("project_id={}", proj.id);
        return Ok(());
    }
    if mode == "project-run" {
        let pid = args.next().context("Missing project_id")?;
        let pid = pid.to_str().context("Invalid project_id")?;
        let mp4 = args.next().context("Missing mp4 path")?;
        let proj = runtime.get_project(pid)?.context("Project not found")?;
        let job =
            runtime.create_in_project(pid, Path::new(&mp4), proj.use_subtitles, proj.genre)?;
        return follow(runtime, job, false);
    }
    if mode == "voice" {
        if let Some(id) = args.next() {
            runtime.set_voice_preference(id.to_str().context("Invalid voice ID")?)?;
        }
        println!("voice={}", runtime.voice_preference()?);
        return Ok(());
    }
    let target = args.next().context("Missing input or job ID")?;
    let id = target.to_str().context("Invalid job ID");
    match mode.to_str() {
        Some("run" | "run-subtitles" | "preview" | "pause-test" | "pause-run") => {
            let job = if mode == "preview" || mode == "pause-test" {
                runtime.create_preview(Path::new(&target))?
            } else if mode == "run-subtitles" {
                runtime.create_with_options(Path::new(&target), true)?
            } else {
                runtime.create(Path::new(&target))?
            };
            follow(runtime, job, mode == "pause-test" || mode == "pause-run")
        }
        Some("revoice") => {
            let voice = args.next().context("Missing voice ID")?;
            let job =
                runtime.restart_with_voice(id?, voice.to_str().context("Invalid voice ID")?)?;
            follow(runtime, job, false)
        }
        Some("recover-subtitles") => follow(
            runtime,
            runtime.prepare_mixed_subtitle_recovery(id?)?,
            false,
        ),
        Some("resume") => follow(runtime, runtime.load(id?)?, false),
        Some("sync-project") => runtime.retry_project_sync(id?),
        Some("status") => {
            println!("{}", serde_json::to_string_pretty(&runtime.load(id?)?)?);
            Ok(())
        }
        Some("stage") => {
            let value = args.next().context("Missing stage index or name")?;
            let stage = match value.to_str() {
                Some("5" | "export") => Stage::Export,
                _ => {
                    let index: usize = value.to_string_lossy().parse()?;
                    *Stage::ALL.get(index).context("Invalid stage")?
                }
            };
            println!("{}", runtime.verify_stage(id?, stage)?.display());
            Ok(())
        }
        _ => bail!("Unknown command; use qa --help"),
    }
}

fn follow(runtime: &Runtime, job: Job, pause: bool) -> Result<()> {
    let id = job.id.clone();
    println!("job={id}");
    let running = runtime.start(job)?;
    if pause {
        std::thread::sleep(Duration::from_secs(3));
        running.pause();
    }
    let mut previous = String::new();
    while !running.is_finished() {
        let job = runtime.load(&id)?;
        let current = format!(
            "{:?} {:?} {:.1}% {}",
            job.status,
            job.stage,
            job.progress * 100.0,
            job.message
        );
        if current != previous {
            println!("{current}");
            previous = current;
        }
        std::thread::sleep(Duration::from_millis(500));
    }
    let final_job = runtime.load(&id)?;
    println!("{}", serde_json::to_string_pretty(&final_job)?);
    if pause && final_job.status == Status::Paused {
        runtime.qa_event(serde_json::json!({"event":"paused"}))
    } else if final_job.status == Status::Complete {
        Ok(())
    } else {
        bail!("{}", final_job.message)
    }
}
