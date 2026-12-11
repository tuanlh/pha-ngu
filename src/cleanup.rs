use anyhow::{Context, Result};
use std::{
    fs::{self, Metadata},
    io::ErrorKind,
    os::windows::fs::MetadataExt,
    path::Path,
};
use windows_sys::Win32::Storage::FileSystem::FILE_ATTRIBUTE_REPARSE_POINT;

/// Deleting intermediate files of finished jobs is switched off for good until the owner re-enables it by
/// editing this constant. There is deliberately no environment variable, setting or command-line flag, so
/// nothing (a QA tool, a stray build, a different checkout) can trigger a sweep by accident.
pub(crate) const LOCKED: bool = true;

const STAGE_FILES: &[&str] = &[
    "preview.mp4",
    "preview.partial.mp4",
    "source-probe.json",
    "preview-probe.json",
    "original.wav",
    "backing.wav",
    "backing.wav.tmp",
    "backing.wav.model-vocals.tmp",
    "vocals.wav",
    "vocals.wav.tmp",
    "stem-probe.json",
    "asr-input.wav",
    "asr.json",
    "asr.json.tmp",
    "timeline-probe.json",
    "subtitles.json",
    "subtitles.json.tmp",
    "translation.json",
    "translation.json.tmp",
    "translation.json.checkpoint.json",
    "translation.json.checkpoint.json.tmp",
    "translation.json.bible.json",
    "translation.json.bible.json.tmp",
    "translation.json.refined.json",
    "translation.json.refined.json.tmp",
    "description.json",
    "description.json.tmp",
    "description.checkpoint.json",
    "description.checkpoint.json.tmp",
    "narration.pcm",
    "narration.wav",
    "vocal-duck-env.pcm",
    "env-ov-open.pcm",
    "env-ov-bed.pcm",
    "env-me-mid.pcm",
    "env-me-edge.pcm",
    "bed.wav",
    "vo.wav",
    "fit-line.wav",
    "export-source-probe.json",
    "result.partial.mp4",
];

fn metadata(path: &Path) -> Result<Option<Metadata>> {
    match fs::symlink_metadata(path) {
        Ok(metadata) if metadata.file_attributes() & FILE_ATTRIBUTE_REPARSE_POINT == 0 => {
            Ok(Some(metadata))
        }
        Ok(_) => Ok(None),
        Err(error) if error.kind() == ErrorKind::NotFound => Ok(None),
        Err(error) => Err(error.into()),
    }
}

fn remove_generated_file(path: &Path) -> Result<()> {
    if metadata(path)?.is_some_and(|metadata| metadata.is_file()) {
        match fs::remove_file(path) {
            Err(error) if error.kind() == ErrorKind::NotFound => (),
            result => result.with_context(|| format!("Không thể dọn {}", path.display()))?,
        }
    }
    Ok(())
}

fn is_voice_artifact(name: &str) -> bool {
    matches!(
        name,
        "checkpoint.json" | "checkpoint.json.tmp" | "manifest.json" | "manifest.json.tmp"
    ) || name
        .strip_suffix(".wav")
        .or_else(|| name.strip_suffix(".wav.tmp"))
        .is_some_and(|stem| stem.len() >= 6 && stem.bytes().all(|byte| byte.is_ascii_digit()))
}

pub(crate) fn completed(work: &Path) -> Result<()> {
    if LOCKED {
        return Ok(());
    }
    if !metadata(work)?.is_some_and(|metadata| metadata.is_dir()) {
        return Ok(());
    }
    let marker = work.join("cleanup.done");
    if fs::symlink_metadata(&marker).is_ok() {
        return Ok(());
    }
    for name in STAGE_FILES {
        remove_generated_file(&work.join(name))?;
    }
    let voice = work.join("voice");
    if metadata(&voice)?.is_some_and(|metadata| metadata.is_dir()) {
        for entry in fs::read_dir(&voice)? {
            let entry = entry?;
            if entry.file_name().to_str().is_some_and(is_voice_artifact) {
                remove_generated_file(&entry.path())?;
            }
        }
        if fs::read_dir(&voice)?.next().is_none() {
            fs::remove_dir(&voice)?;
        }
    }
    match fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(marker)
    {
        Ok(_) => Ok(()),
        Err(error) if error.kind() == ErrorKind::AlreadyExists => Ok(()),
        Err(error) => Err(error.into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cleanup_is_locked_and_deletes_nothing() {
        const { assert!(LOCKED) };
        let dir = std::env::temp_dir().join(format!("pha-ngu-cleanup-lock-{}", std::process::id()));
        std::fs::create_dir_all(dir.join("voice")).unwrap();
        for name in [
            "backing.wav",
            "vocals.wav",
            "narration.pcm",
            "translation.json",
            "voice/000001.wav",
        ] {
            std::fs::write(dir.join(name), b"x").unwrap();
        }
        completed(&dir).unwrap();
        for name in [
            "backing.wav",
            "vocals.wav",
            "narration.pcm",
            "translation.json",
            "voice/000001.wav",
        ] {
            assert!(dir.join(name).is_file(), "{name} was deleted");
        }
        assert!(!dir.join("cleanup.done").exists());
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn only_managed_voice_filenames_match() {
        for name in [
            "000001.wav",
            "1000000.wav.tmp",
            "manifest.json",
            "checkpoint.json.tmp",
        ] {
            assert!(is_voice_artifact(name));
        }
        for name in [
            "README.md",
            "take.wav",
            "1.wav",
            "mix000001.wav",
            "checkpoint.backup",
        ] {
            assert!(!is_voice_artifact(name));
        }
    }
}
