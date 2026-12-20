use anyhow::{Context, Result};
use std::{
    fs::{self, Metadata},
    io::ErrorKind,
    os::windows::fs::MetadataExt,
    path::{Path, PathBuf},
};
use windows_sys::Win32::Storage::FileSystem::FILE_ATTRIBUTE_REPARSE_POINT;

/// Automatic Group 2A cleanup is enabled after a full-source job finishes.
/// Group 1 debug JSONs and logs are always preserved; Group 2B stems live in the user temp cache.
pub(crate) const LOCKED: bool = false;

pub(crate) fn stem_cache_dir(job_id: &str) -> PathBuf {
    let root = std::env::var_os("DUB_STEM_CACHE_DIR")
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir().join("pha-ngu").join("stems"));
    root.join(job_id)
}

const GROUP_2A_FILES: &[&str] = &[
    "preview.mp4",
    "preview.partial.mp4",
    "original.wav",
    "asr-input.wav",
    "backing.wav.tmp",
    "backing.wav.model-vocals.tmp",
    "vocals.wav.tmp",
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
    "result.partial.mp4",
    "asr.json.tmp",
    "subtitles.json.tmp",
    "translation.json.tmp",
    "translation.json.checkpoint.json",
    "translation.json.checkpoint.json.tmp",
    "translation.json.cloud-checkpoint.json",
    "translation.json.cloud-checkpoint.json.tmp",
    "translation.json.bible.json.tmp",
    "translation.json.refined.json.tmp",
    "description.json.tmp",
    "description.checkpoint.json",
    "description.checkpoint.json.tmp",
];

fn is_mix_or_export_temp(name: &str) -> bool {
    (name.starts_with("mix-chunk-") && name.ends_with(".f32"))
        || (name.starts_with("vo-chunk-") && name.ends_with(".f32"))
        || (name.starts_with("mix-aac-") && name.ends_with(".aac"))
        || matches!(
            name,
            "mix-master-caption-source.mp4"
                | "mix-master-caption-video.mp4"
                | "mix-master-caption-vi.ass"
                | "mix-master-caption-mask.ass"
        )
        || (name.starts_with("mix-master-") && (name.ends_with(".aac") || name.ends_with(".m4a")))
}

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
    for name in GROUP_2A_FILES {
        remove_generated_file(&work.join(name))?;
    }
    for entry in fs::read_dir(work)? {
        let entry = entry?;
        let path = entry.path();
        let Some(name) = entry.file_name().to_str().map(str::to_owned) else {
            continue;
        };
        let Some(meta) = metadata(&path)? else {
            continue;
        };
        if meta.is_file() {
            if is_mix_or_export_temp(&name) {
                remove_generated_file(&path)?;
            }
        } else if meta.is_dir() {
            if name == "voice" || name.starts_with("voice-") {
                for sub in fs::read_dir(&path)? {
                    let sub = sub?;
                    if sub.file_name().to_str().is_some_and(is_voice_artifact) {
                        remove_generated_file(&sub.path())?;
                    }
                }
                if fs::read_dir(&path)?.next().is_none() {
                    fs::remove_dir(&path)?;
                }
            } else if name == "vision-frames" && !crate::project::sync_pending(work).unwrap_or(true)
            {
                for sub in fs::read_dir(&path)? {
                    let sub = sub?;
                    if sub
                        .file_name()
                        .to_str()
                        .is_some_and(|f| f.ends_with(".jpg") || f.ends_with(".png"))
                    {
                        remove_generated_file(&sub.path())?;
                    }
                }
                if fs::read_dir(&path)?.next().is_none() {
                    fs::remove_dir(&path)?;
                }
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pending_or_unreadable_sync_keeps_frames_until_synced() {
        let dir = std::env::temp_dir().join(format!("pha-ngu-sync-{}", std::process::id()));
        let frame = dir.join("vision-frames/000000010.jpg");
        fs::create_dir_all(frame.parent().unwrap()).unwrap();
        fs::write(&frame, b"fixture").unwrap();
        let record = dir.join("project-sync.json");
        for raw in [r#"{"state":"pending"}"#, "{", r#"{"state":"unknown"}"#] {
            fs::write(&record, raw).unwrap();
            completed(&dir).unwrap();
            assert!(frame.exists());
        }
        fs::write(&record, r#"{"state":"synced"}"#).unwrap();
        completed(&dir).unwrap();
        assert!(!frame.exists() && record.exists());
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn cleanup_removes_group_2a_and_keeps_debug_files() {
        const { assert!(!LOCKED) };
        let dir = std::env::temp_dir().join(format!("pha-ngu-cleanup-2a-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join("voice-hai-dang")).unwrap();
        std::fs::create_dir_all(dir.join("vision-frames")).unwrap();
        for name in [
            // Group 2A (must be deleted)
            "original.wav",
            "asr-input.wav",
            "narration.pcm",
            "env-ov-open.pcm",
            "env-me-mid.pcm",
            "fit-line.wav",
            "mix-chunk-00.f32",
            "vo-chunk-00.f32",
            "mix-aac-0-00.aac",
            "mix-master-0.m4a",
            "translation.json.cloud-checkpoint.json",
            "voice-hai-dang/000001.wav",
            "voice-hai-dang/manifest.json",
            "vision-frames/000001000.jpg",
            // Group 1 debug + Group 2B legacy (must be kept)
            "translation.json",
            "asr.json",
            "subtitles.json",
            "translation.json.vision-labels.json",
            "mix-report.json",
            "translate.log",
            "job.json",
            "source-probe.json",
            "backing.wav",
            "vocals.wav",
        ] {
            std::fs::write(dir.join(name), b"x").unwrap();
        }
        completed(&dir).unwrap();
        for deleted in [
            "original.wav",
            "asr-input.wav",
            "narration.pcm",
            "env-ov-open.pcm",
            "env-me-mid.pcm",
            "fit-line.wav",
            "mix-chunk-00.f32",
            "vo-chunk-00.f32",
            "mix-aac-0-00.aac",
            "mix-master-0.m4a",
            "translation.json.cloud-checkpoint.json",
        ] {
            assert!(!dir.join(deleted).exists(), "{deleted} should be deleted");
        }
        assert!(!dir.join("voice-hai-dang").exists());
        assert!(!dir.join("vision-frames").exists());
        for kept in [
            "translation.json",
            "asr.json",
            "subtitles.json",
            "translation.json.vision-labels.json",
            "mix-report.json",
            "translate.log",
            "job.json",
            "source-probe.json",
            "backing.wav",
            "vocals.wav",
        ] {
            assert!(dir.join(kept).is_file(), "{kept} should be kept");
        }
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn mix_and_export_temp_patterns_match() {
        for name in [
            "mix-chunk-00.f32",
            "vo-chunk-07.f32",
            "mix-aac-0-03.aac",
            "mix-master-0.aac",
            "mix-master-0.m4a",
        ] {
            assert!(is_mix_or_export_temp(name), "{name}");
        }
        for name in ["mix-report.json", "translation.json", "backing.wav"] {
            assert!(!is_mix_or_export_temp(name), "{name}");
        }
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
