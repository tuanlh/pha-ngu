mod export;

use crate::{Job, PREVIEW_SECONDS, Runtime, Stage, process::Reporter, publish::Publication};
use anyhow::{Context, Result, ensure};
use serde::Deserialize;
use std::{
    fs::{self, File},
    path::{Component, Path, PathBuf},
};

#[derive(Deserialize)]
struct Probe {
    format: Format,
    streams: Vec<Stream>,
}
#[derive(Deserialize)]
struct Format {
    duration: String,
    bit_rate: Option<String>,
}
#[derive(Deserialize)]
struct Stream {
    codec_type: String,
    width: Option<u32>,
    height: Option<u32>,
    avg_frame_rate: Option<String>,
    nb_frames: Option<String>,
    bit_rate: Option<String>,
    pix_fmt: Option<String>,
}
#[derive(Clone, Deserialize)]
struct Line {
    start_ms: u64,
    end_ms: u64,
    zh: String,
    #[serde(default)]
    gender: Option<String>,
    vi: Option<String>,
    audio: Option<PathBuf>,
}

impl Probe {
    fn duration(&self) -> Result<f64> {
        let seconds: f64 = self.format.duration.parse()?;
        ensure!(
            seconds.is_finite() && seconds > 0.0,
            "Thời lượng video không hợp lệ"
        );
        Ok(seconds)
    }
    fn video(&self) -> Result<&Stream> {
        self.streams
            .iter()
            .find(|s| {
                s.codec_type == "video" && s.width.unwrap_or(0) > 0 && s.height.unwrap_or(0) > 0
            })
            .context("Không tìm thấy luồng hình")
    }
    fn has_audio(&self) -> bool {
        self.streams.iter().any(|s| s.codec_type == "audio")
    }
}

fn subtitle_evidence_path(base: &Path, job_id: &str) -> PathBuf {
    let job_subtitles = base.join("subtitles.json");
    if !job_subtitles.is_file() {
        // Older workers wrote OCR next to the backing stem when stems moved to TEMP.
        let cached_subtitles = crate::cleanup::stem_cache_dir(job_id).join("subtitles.json");
        if cached_subtitles.is_file() {
            return cached_subtitles;
        }
    }
    job_subtitles
}

impl Runtime {
    pub(crate) fn process_stage(
        &self,
        job: &Job,
        stage: Stage,
        base: &Path,
        dir: &Path,
        report: &mut Reporter<'_>,
    ) -> Result<()> {
        let preview = base.join("preview.mp4");
        let video = if job.full_source {
            &job.source
        } else {
            &preview
        };
        let original = base.join("original.wav");
        match stage {
            Stage::Preview if job.full_source => {
                let probe = self.read_probe(video, &dir.join("source-probe.json"), report)?;
                probe.video()?;
                ensure!(probe.has_audio(), "MP4 không có kênh âm thanh");
                self.prepare_audio(video, &dir.join("original.wav"), probe.duration()?, report)
            }
            Stage::Preview => self.make_preview(&job.source, dir, report),
            Stage::Separate => {
                let (backing_out, vocals_out) = if base == dir {
                    let stem_dir = crate::cleanup::stem_cache_dir(&job.id);
                    fs::create_dir_all(&stem_dir)?;
                    (stem_dir.join("backing.wav"), stem_dir.join("vocals.wav"))
                } else {
                    (dir.join("backing.wav"), dir.join("vocals.wav"))
                };
                if !original.is_file() {
                    let probe = self.read_probe(video, &dir.join("source-probe.json"), report)?;
                    probe.video()?;
                    ensure!(probe.has_audio(), "MP4 không có kênh âm thanh");
                    self.prepare_audio(video, &original, probe.duration()?, report)?;
                }
                let mut cmd = self.model("separate", &original, &backing_out);
                cmd.arg("--vocals-output").arg(&vocals_out);
                if job.use_subtitles || job.burn_subtitles {
                    cmd.env(
                        "DUB_BURN_SUBTITLES",
                        if job.burn_subtitles { "1" } else { "0" },
                    );
                    cmd.arg("--subtitle-video")
                        .arg(video)
                        .arg("--subtitle-output")
                        .arg(dir.join("subtitles.json"))
                        .env("DUB_SUBTITLE_FFMPEG", self.ffmpeg().get_program())
                        .env("DUB_SUBTITLE_FFPROBE", self.probe().get_program());
                }
                report.run(&mut cmd, None)?;
                for file in [&backing_out, &vocals_out] {
                    let audio = self.read_probe(file, &dir.join("stem-probe.json"), report)?;
                    ensure!(
                        audio.has_audio() && audio.duration()? > 0.0,
                        "Tệp âm thanh bị trống"
                    );
                }
                Ok(())
            }
            Stage::Asr => {
                let (backing, vocals) = self.ensure_stems(job, base, dir, video, report)?;
                let audio = dir.join("asr-input.wav");
                // The isolated vocals reduce the music and effect bleed into timestamps.
                report.run(
                    self.ffmpeg()
                        .arg("-i")
                        .arg(vocals)
                        .args([
                            "-vn",
                            "-ac",
                            "1",
                            "-ar",
                            "16000",
                            "-c:a",
                            "pcm_s16le",
                            "-rf64",
                            "auto",
                        ])
                        .arg(&audio),
                    None,
                )?;
                let output = dir.join("asr.json");
                let mut cmd = self.model("asr", &audio, &output);
                cmd.env("DUB_BACKING_WAV", backing)
                    .env("DUB_JOB_METRICS", dir);
                if job.use_subtitles {
                    cmd.env(
                        "DUB_SUBTITLE_EVIDENCE",
                        subtitle_evidence_path(base, &job.id),
                    );
                }
                if let Some(pid) = &job.project_id
                    && let Ok(proj_dir) = crate::project::project_dir(&self.work, pid)
                {
                    let _ = fs::create_dir_all(proj_dir.join("portraits"));
                    let _ = fs::create_dir_all(proj_dir.join("snapshots"));
                    cmd.env("DUB_PROJECT_DIR", &proj_dir)
                        .env("DUB_PROJECT_ID", pid)
                        .env("DUB_EPISODE_ID", &job.id);
                    if let Some(stem) = job.source.file_stem() {
                        cmd.env("DUB_EPISODE_TITLE", stem);
                    }
                    if let Ok(Some(proj)) = self.store.get_project(pid) {
                        cmd.env("DUB_PROJECT_POLICY", proj.update_policy.as_str());
                        cmd.env(
                            "DUB_PROJECT_VISION_REFS",
                            if proj.use_vision_refs { "1" } else { "0" },
                        );
                    }
                }
                report.run(&mut cmd, None)?;
                let end_ms = self.timeline_end(video, dir, report)?;
                read_lines(&output, Stage::Asr, end_ms)?;
                Ok(())
            }
            Stage::Translate => {
                let end_ms = self.timeline_end(video, dir, report)?;
                let output = dir.join("translation.json");
                if let Some(candidate) = &self.settings.qa_translation {
                    ensure!(job.project_id.is_some() && base == dir, "QA import requires a Project checkpoint");
                    let before = read_lines(&base.join("asr.json"), Stage::Asr, end_ms)?;
                    let contents = fs::read(candidate)?;
                    let after: Vec<Line> = serde_json::from_slice(&contents)?;
                    validate_lines(&after, candidate, Stage::Translate, end_ms)?;
                    verify_continuity(&before, &after)?;
                    if output.exists() {
                        ensure!(fs::read(&output)? == contents, "QA translation differs from existing checkpoint");
                    } else {
                        let temporary = dir.join(format!("qa-translation-{}.tmp", crate::clock().as_nanos()));
                        fs::write(&temporary, contents)?;
                        fs::rename(&temporary, &output)?;
                    }
                    return Ok(());
                }
                let mut cmd = self.model("translate", &base.join("asr.json"), &output);
                cmd.env_remove("DUB_QA_LOCKED");
                if self.settings.qa_locked {
                    cmd.env("DUB_QA_LOCKED", dir.join("qa-input.json"));
                }
                cmd.env("DUB_JOB_METRICS", dir)
                    .env("DUB_VIDEO_END_MS", end_ms.to_string());
                configure_translation(&mut cmd, job);
                cmd.env(
                    "DUB_TRANSLATION_PROFILE",
                    job.translation_profile.env_value(),
                )
                .env("DUB_SUBTITLE_FFMPEG", self.ffmpeg().get_program())
                .env("DUB_CLOUD_VISION_VIDEO", video);
                // Always pass the file name so episodes of one series share names, even when the
                // title is not used as a translation hint.
                if let Some(stem) = job.source.file_stem() {
                    cmd.env("DUB_SERIES_TITLE", stem);
                }
                if job.use_subtitles {
                    cmd.env(
                        "DUB_SUBTITLE_EVIDENCE",
                        subtitle_evidence_path(base, &job.id),
                    );
                }
                cmd.env("DUB_E_DEFER_SYNC", "1")
                    .env_remove("DUB_PROJECT_DIR")
                    .env_remove("DUB_PROJECT_ID")
                    .env_remove("DUB_PROJECT_NOTES")
                    .env_remove("DUB_EPISODE_ID")
                    .env_remove("DUB_PROJECT_POLICY");
                if let Some(pid) = &job.project_id {
                    let proj_dir = crate::project::project_dir(&self.work, pid)?;
                    let proj = self.store.get_project(pid)?.context("Thiếu Project của job")?;
                    ensure!(&proj.id == pid, "Sai Project của job");
                    cmd.env("DUB_PROJECT_DIR", &proj_dir)
                        .env("DUB_PROJECT_ID", pid)
                        .env("DUB_EPISODE_ID", &job.id)
                        .env("DUB_PROJECT_POLICY", proj.update_policy.as_str())
                        .env("DUB_PROJECT_NOTES", proj.notes)
                        .env("DUB_PROJECT_VISION_REFS", if proj.use_vision_refs { "1" } else { "0" });
                    if let Some(stem) = job.source.file_stem() {
                        cmd.env("DUB_EPISODE_TITLE", stem);
                    }
                }
                report.run(&mut cmd, None)?;
                verify_continuity(
                    &read_lines(&base.join("asr.json"), Stage::Asr, end_ms)?,
                    &read_lines(&output, Stage::Translate, end_ms)?,
                )?;
                Ok(())
            }
            Stage::Voice => {
                let output = dir.join(&job.voice_folder);
                fs::create_dir_all(&output)?;
                report.run(
                    self.model("tts", &base.join("translation.json"), &output)
                        .env("DUB_VOICE_ID", &job.voice),
                    None,
                )?;
                let end_ms = self.timeline_end(video, dir, report)?;
                verify_continuity(
                    &read_lines(&base.join("translation.json"), Stage::Translate, end_ms)?,
                    &read_lines(&output.join("manifest.json"), Stage::Voice, end_ms)?,
                )?;
                Ok(())
            }
            Stage::Export => {
                if base == dir && job.recover_mixed_export {
                    let publication = Publication::new(&job.output, dir, &job.id);
                    return self.export_recovered_mix(video, &publication, dir, report);
                }
                let (backing, vocals) = self.ensure_stems(job, base, dir, video, report)?;
                let output = if base == dir {
                    job.output.clone()
                } else {
                    dir.join("result.mp4")
                };
                let publication = Publication::new(&output, dir, &job.id);
                self.export(
                    video,
                    &original,
                    &backing,
                    &vocals,
                    &base.join(&job.voice_folder),
                    &publication,
                    job.burn_subtitles.then_some(base),
                    dir,
                    report,
                )
            }
        }
    }

    fn ensure_stems(
        &self,
        job: &Job,
        base: &Path,
        dir: &Path,
        video: &Path,
        report: &mut Reporter<'_>,
    ) -> Result<(PathBuf, PathBuf)> {
        let legacy_backing = base.join("backing.wav");
        let legacy_vocals = base.join("vocals.wav");
        if legacy_backing.is_file() && legacy_vocals.is_file() {
            return Ok((legacy_backing, legacy_vocals));
        }
        let stem_dir = crate::cleanup::stem_cache_dir(&job.id);
        let backing_out = stem_dir.join("backing.wav");
        let vocals_out = stem_dir.join("vocals.wav");
        if backing_out.is_file() && vocals_out.is_file() {
            return Ok((backing_out, vocals_out));
        }

        report.say("Đang tạo lại tệp tách nhạc trong thư mục tạm...")?;
        fs::create_dir_all(&stem_dir)?;
        let base_original = base.join("original.wav");
        let temp_original = stem_dir.join("original-regen.wav");
        let original_path = if base_original.is_file() {
            base_original
        } else {
            let probe = self.read_probe(video, &dir.join("source-probe.json"), report)?;
            probe.video()?;
            ensure!(probe.has_audio(), "MP4 không có kênh âm thanh");
            self.prepare_audio(video, &temp_original, probe.duration()?, report)?;
            temp_original.clone()
        };

        let mut cmd = self.model("separate", &original_path, &backing_out);
        cmd.arg("--vocals-output").arg(&vocals_out);
        report.run(&mut cmd, None)?;
        for file in [&backing_out, &vocals_out] {
            let audio = self.read_probe(file, &dir.join("stem-probe.json"), report)?;
            ensure!(
                audio.has_audio() && audio.duration()? > 0.0,
                "Tệp âm thanh bị trống"
            );
        }
        if temp_original.is_file() {
            let _ = fs::remove_file(&temp_original);
        }
        Ok((backing_out, vocals_out))
    }

    fn read_probe(&self, video: &Path, json: &Path, report: &mut Reporter<'_>) -> Result<Probe> {
        report.run(
            self.probe()
                .args([
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration,bit_rate:stream=codec_type,width,height,avg_frame_rate,nb_frames,bit_rate,pix_fmt",
                    "-of",
                    "json",
                    "-o",
                ])
                .arg(json)
                .arg(video),
            None,
        )?;
        Ok(serde_json::from_reader(File::open(json)?)?)
    }

    fn timeline_end(&self, video: &Path, dir: &Path, report: &mut Reporter<'_>) -> Result<u64> {
        let probe = self.read_probe(video, &dir.join("timeline-probe.json"), report)?;
        Ok((probe.duration()? * 1000.0).round() as u64)
    }

    fn prepare_audio(
        &self,
        source: &Path,
        output: &Path,
        duration: f64,
        report: &mut Reporter<'_>,
    ) -> Result<()> {
        report.say("Trích âm thanh từ toàn bộ video")?;
        report.run(
            self.ffmpeg()
                .args(["-copyts", "-start_at_zero", "-i"])
                .arg(source)
                .args([
                    "-map",
                    "0:a:0",
                    "-vn",
                    "-af",
                    "aresample=44100:async=1:first_pts=0,apad",
                    "-t",
                    &format!("{duration:.6}"),
                    "-c:a",
                    "pcm_s16le",
                    "-ac",
                    "2",
                    "-rf64",
                    "auto",
                ])
                .arg(output),
            Some(duration),
        )
    }

    fn make_preview(&self, source: &Path, dir: &Path, report: &mut Reporter<'_>) -> Result<()> {
        let source_probe = self.read_probe(source, &dir.join("source-probe.json"), report)?;
        let source_video = source_probe.video()?;
        ensure!(source_probe.has_audio(), "MP4 không có kênh âm thanh");
        let limit = source_probe.duration()?.min(PREVIEW_SECONDS);
        let limit_arg = format!("{limit:.6}");
        let draft = dir.join("preview.partial.mp4");
        let preview = dir.join("preview.mp4");
        report.say("Cắt đầu phim bằng CUDA và NVENC")?;
        report.run(
            self.ffmpeg()
                .args([
                    "-v",
                    "verbose",
                    "-hwaccel",
                    "cuda",
                    "-hwaccel_output_format",
                    "cuda",
                    "-t",
                    &limit_arg,
                    "-i",
                ])
                .arg(source)
                .args([
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a:0",
                    "-t",
                    &limit_arg,
                    "-c:v",
                    "h264_nvenc",
                    "-preset",
                    "p5",
                    "-cq",
                    "20",
                    "-b:v",
                    "0",
                    "-fps_mode",
                    "passthrough",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-movflags",
                    "+faststart",
                ])
                .arg(&draft),
            Some(limit),
        )?;
        let probe = self.read_probe(&draft, &dir.join("preview-probe.json"), report)?;
        let video = probe.video()?;
        ensure!(
            video.width == source_video.width
                && video.height == source_video.height
                && probe.has_audio(),
            "Thông số đoạn mẫu không khớp video nguồn"
        );
        ensure!(
            probe.duration()? <= PREVIEW_SECONDS,
            "Đoạn mẫu vượt giới hạn 180 giây"
        );
        report.run(
            self.ffmpeg()
                .arg("-i")
                .arg(&draft)
                .args([
                    "-t",
                    "180",
                    "-vn",
                    "-c:a",
                    "pcm_s16le",
                    "-ac",
                    "2",
                    "-ar",
                    "44100",
                ])
                .arg(dir.join("original.wav")),
            None,
        )?;
        fs::rename(draft, preview)?;
        Ok(())
    }
}

fn read_lines(path: &Path, stage: Stage, end_ms: u64) -> Result<Vec<Line>> {
    let lines: Vec<Line> =
        serde_json::from_reader(File::open(path).with_context(|| path.display().to_string())?)?;
    validate_lines(&lines, path, stage, end_ms)?;
    Ok(lines)
}

fn validate_lines(lines: &[Line], path: &Path, stage: Stage, end_ms: u64) -> Result<()> {
    let mut prior = 0;
    for line in lines {
        ensure!(
            line.start_ms >= prior
                && line.end_ms > line.start_ms
                && line.end_ms <= end_ms
                && !line.zh.trim().is_empty(),
            "Dòng thoại có mốc thời gian hoặc văn bản không hợp lệ"
        );
        if let Some(gender) = &line.gender {
            ensure!(
                gender == "male" || gender == "female",
                "Nhãn giới tính giọng nói không hợp lệ"
            );
        }
        prior = line.start_ms;
        if stage.index() >= Stage::Translate.index() {
            ensure!(
                line.vi.as_ref().is_some_and(|text| !text.trim().is_empty()),
                "Dòng thoại thiếu nội dung tiếng Việt"
            );
        }
        if stage == Stage::Voice {
            let audio = line.audio.as_ref().context("Dòng thoại thiếu tệp WAV")?;
            ensure!(
                audio
                    .components()
                    .all(|c| matches!(c, Component::Normal(_)))
                    && audio
                        .extension()
                        .is_some_and(|e| e.eq_ignore_ascii_case("wav")),
                "Đường dẫn WAV không hợp lệ"
            );
            let reader =
                hound::WavReader::open(path.parent().context("Thiếu thư mục voice")?.join(audio))?;
            ensure!(reader.duration() > 0, "Dòng thoại có WAV trống");
        }
    }
    Ok(())
}

fn verify_continuity(input: &[Line], output: &[Line]) -> Result<()> {
    ensure!(
        input.len() == output.len()
            && input
                .iter()
                .zip(output)
                .all(|(a, b)| a.start_ms == b.start_ms
                    && a.end_ms == b.end_ms
                    && a.zh == b.zh
                    && a.gender
                        .as_ref()
                        .is_none_or(|g| b.gender.as_ref() == Some(g))
                    && a.vi.as_ref().is_none_or(|vi| b.vi.as_ref() == Some(vi))),
        "Dòng thoại hoặc mốc thời gian thay đổi giữa hai bước"
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    #[test]
    fn decode_check_keeps_frames_off_the_gpu() {
        assert_eq!(super::export::DECODE_CHECK_HWACCEL, ["-hwaccel", "cuda"]);
    }

    use super::export::{decode_check_windows, read_wav_f32_direct};
    use super::*;

    #[test]
    fn subtitle_evidence_prefers_job_and_recovers_from_the_old_stem_location() -> Result<()> {
        let id = format!("subtitle-routing-test-{}", crate::clock().as_nanos());
        let cache = crate::cleanup::stem_cache_dir(&id);
        let base = cache.join("test-job");
        fs::create_dir_all(&base)?;
        let job_evidence = base.join("subtitles.json");
        let cached_evidence = cache.join("subtitles.json");
        assert_eq!(subtitle_evidence_path(&base, &id), job_evidence);
        fs::write(&cached_evidence, "{}")?;
        assert_eq!(subtitle_evidence_path(&base, &id), cached_evidence);
        fs::write(&job_evidence, "{}")?;
        assert_eq!(subtitle_evidence_path(&base, &id), job_evidence);
        fs::remove_file(job_evidence)?;
        fs::remove_file(cached_evidence)?;
        fs::remove_dir(base)?;
        fs::remove_dir(cache)?;
        Ok(())
    }

    fn sample_line() -> Line {
        Line {
            start_ms: 178_000,
            end_ms: 180_000,
            zh: "两分钟".into(),
            gender: Some("male".into()),
            vi: Some("Hai phút".into()),
            audio: None,
        }
    }

    #[test]
    fn validates_timestamp_against_actual_video_duration() {
        let mut line = sample_line();
        let path = Path::new("asr.json");
        assert!(validate_lines(&[line.clone()], path, Stage::Asr, 180_000).is_ok());
        line.end_ms += 1;
        assert!(validate_lines(&[line.clone()], path, Stage::Asr, 180_000).is_err());
        assert!(validate_lines(&[line], path, Stage::Asr, 360_000).is_ok());
    }

    #[test]
    fn rejects_stage_timestamp_changes() {
        let source = sample_line();
        let mut translated = source.clone();
        assert!(
            verify_continuity(
                std::slice::from_ref(&source),
                std::slice::from_ref(&translated)
            )
            .is_ok()
        );
        translated.start_ms += 25;
        assert!(verify_continuity(&[source], &[translated]).is_err());
    }

    #[test]
    fn rejects_voice_path_outside_job() {
        let mut line = sample_line();
        line.audio = Some("../line.wav".into());
        let error = validate_lines(
            &[line],
            Path::new("voice/manifest.json"),
            Stage::Voice,
            180_000,
        )
        .unwrap_err();
        assert!(error.to_string().contains("Đường dẫn WAV"));
    }

    #[test]
    fn validates_gender_and_preserves_across_stages() {
        let mut line = sample_line();
        line.gender = Some("unknown".into());
        assert!(validate_lines(&[line], Path::new("asr.json"), Stage::Asr, 180_000).is_err());

        let source = sample_line();
        let mut mutated = source.clone();
        mutated.gender = Some("female".into());
        assert!(verify_continuity(&[source], &[mutated]).is_err());
    }

    #[test]
    fn decode_check_windows_samples_long_videos_and_skips_short() {
        assert!(decode_check_windows(300.0).is_empty());
        let w = decode_check_windows(1_000.0);
        assert_eq!(w.len(), 3);
        assert_eq!(w[0], (0.0, 15.0));
        assert_eq!(w[1], (492.5, 15.0));
        assert_eq!(w[2], (985.0, 15.0));
    }

    #[test]
    fn read_wav_f32_direct_reads_48k_mono_and_skips_other_formats() {
        let dir = std::env::temp_dir().join(format!(
            "pha-ngu-directwav-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir_all(&dir).unwrap();
        let ok_path = dir.join("mono48.wav");
        let mut w = hound::WavWriter::create(
            &ok_path,
            hound::WavSpec {
                channels: 1,
                sample_rate: 48_000,
                bits_per_sample: 16,
                sample_format: hound::SampleFormat::Int,
            },
        )
        .unwrap();
        w.write_sample(16_384_i16).unwrap();
        w.write_sample(-16_384_i16).unwrap();
        w.finalize().unwrap();
        let direct = read_wav_f32_direct(&ok_path, 10).unwrap().unwrap();
        assert_eq!(direct.len(), 2);
        assert!((direct[0] - 0.5).abs() < 1e-4);
        assert!((direct[1] + 0.5).abs() < 1e-4);

        let stereo_path = dir.join("stereo48.wav");
        let mut ws = hound::WavWriter::create(
            &stereo_path,
            hound::WavSpec {
                channels: 2,
                sample_rate: 48_000,
                bits_per_sample: 16,
                sample_format: hound::SampleFormat::Int,
            },
        )
        .unwrap();
        ws.write_sample(0_i16).unwrap();
        ws.write_sample(0_i16).unwrap();
        ws.finalize().unwrap();
        assert!(read_wav_f32_direct(&stereo_path, 10).unwrap().is_none());
        let _ = fs::remove_dir_all(&dir);
    }
}

pub(crate) fn configure_translation(cmd: &mut std::process::Command, job: &crate::Job) {
    let saved = job.translation_settings.as_ref();
    let mode = if saved.is_some_and(|s| s.autonomous) { "autonomous" } else { "chat" };
    cmd.env("DUB_TRANSLATION_MODE", mode)
        .env("DUB_GRID4", if job.grid4_translation && mode == "autonomous" { "1" } else { "0" });
    if let Some(settings) = saved {
        cmd.env("DUB_AGY_MODEL", &settings.model)
            .env("DUB_AGY_MAX_CONCURRENT", settings.max_concurrent.to_string());
    }
}
