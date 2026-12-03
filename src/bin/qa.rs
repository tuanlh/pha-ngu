use anyhow::{Context, Result, bail};
use std::{path::Path, time::Duration};
use thuyet_minh::{Job, Runtime, Stage, Status};

fn main() -> Result<()> {
    let mut args = std::env::args_os().skip(1);
    let mode = args.next().unwrap_or_default();
    if mode == "help" || mode == "--help" || mode.is_empty() {
        println!(
            "qa run <mp4> | qa run-subtitles <mp4> | qa preview <mp4> | qa resume <id> | qa pause-test <mp4> | qa pause-run <mp4> | qa status <id> | qa voice [male_id] [female_id] | qa stage <id> <0..5|describe>"
        );
        return Ok(());
    }
    let runtime = Runtime::discover()?;
    if mode == "voice" {
        if let Some(first) = args.next() {
            let first = first.to_str().context("Invalid voice ID")?;
            if let Some(second) = args.next() {
                let second = second.to_str().context("Invalid female voice ID")?;
                runtime.set_voice_preferences(first, second)?;
            } else {
                runtime.set_voice_preference(first)?;
            }
        }
        let prefs = runtime.voice_preferences()?;
        println!("male={} female={}", prefs.male, prefs.female);
        return Ok(());
    }
    let target = args.next().context("Missing input or job ID")?;
    let id = target.to_str().context("Invalid job ID");
    match mode.to_str() {
        Some("run" | "run-subtitles" | "preview" | "pause-test" | "pause-run") => {
            let job = if mode == "preview" || mode == "pause-test" {
                runtime.create_preview(Path::new(&target))?
            } else if mode == "run-subtitles" {
                runtime.create_with_options(Path::new(&target), false, true)?
            } else {
                runtime.create(Path::new(&target))?
            };
            follow(&runtime, job, mode == "pause-test" || mode == "pause-run")
        }
        Some("resume") => follow(&runtime, runtime.load(id?)?, false),
        Some("status") => {
            println!("{}", serde_json::to_string_pretty(&runtime.load(id?)?)?);
            Ok(())
        }
        Some("stage") => {
            let value = args.next().context("Missing stage index or name")?;
            let stage = match value.to_str() {
                Some("describe") => Stage::Describe,
                Some("5" | "export") => Stage::Export,
                _ => {
                    let index: usize = value.to_string_lossy().parse()?;
                    *Stage::ALL
                        .get(..Stage::Describe.index())
                        .and_then(|stages| stages.get(index))
                        .context("Invalid stage")?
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
    if final_job.status == Status::Complete || (pause && final_job.status == Status::Paused) {
        Ok(())
    } else {
        bail!("{}", final_job.message)
    }
}
