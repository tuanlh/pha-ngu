use crate::{
    Job, PREVIEW_SECONDS, Runtime, Stage,
    mix::{self, BORROW_MS, Level, Mark, OVERFLOW_MS, Shape, VO_FADE_FRAMES},
    process::Reporter,
    publish::Publication,
};
use anyhow::{Context, Result, ensure};
use serde::Deserialize;
use std::{
    fs::{self, File},
    io::{BufWriter, Write},
    path::{Component, Path, PathBuf},
    process::Command,
};

#[derive(Deserialize)]
struct Probe {
    format: Format,
    streams: Vec<Stream>,
}
#[derive(Deserialize)]
struct Format {
    duration: String,
}
#[derive(Deserialize)]
struct Stream {
    codec_type: String,
    width: Option<u32>,
    height: Option<u32>,
    avg_frame_rate: Option<String>,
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
    pub(crate) fn run_stage(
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
                if job.use_subtitles {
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
                let output = dir.join("translation.json");
                let mut cmd = self.model("translate", &base.join("asr.json"), &output);
                cmd.env("DUB_JOB_METRICS", dir);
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
                    "format=duration:stream=codec_type,width,height,avg_frame_rate",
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

    #[allow(clippy::too_many_arguments)]
    fn export(
        &self,
        video: &Path,
        original: &Path,
        backing: &Path,
        vocals: &Path,
        voice: &Path,
        publication: &Publication<'_>,
        dir: &Path,
        report: &mut Reporter<'_>,
    ) -> Result<()> {
        if publication.recover()? {
            return Ok(());
        }
        let source_probe = self.read_probe(video, &dir.join("export-source-probe.json"), report)?;
        let duration = source_probe.duration()?;
        let end_ms = (duration * 1000.0).round() as u64;
        let lines = read_lines(&voice.join("manifest.json"), Stage::Voice, end_ms)?;
        let frames = (duration * 48_000.0).round() as u64;
        let duration_arg = format!("{duration:.6}");
        let draft = &publication.draft;
        if lines.is_empty() || !vocals.is_file() {
            if !original.is_file() {
                self.prepare_audio(video, original, duration, report)?;
            }
            let mix = "[1:a]aresample=48000,aformat=channel_layouts=stereo,apad[mix]";
            report.check(Some(0.83), "Xuất MP4 với âm thanh gốc")?;
            report.run(
                self.ffmpeg()
                    .args(["-copyts", "-start_at_zero", "-i"])
                    .arg(video)
                    .arg("-i")
                    .arg(original)
                    .args([
                        "-filter_complex",
                        mix,
                        "-map",
                        "0:v:0",
                        "-map",
                        "[mix]",
                        "-t",
                        &duration_arg,
                        "-c:v",
                        "copy",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "224k",
                        "-metadata:s:a:0",
                        "language=vie",
                        "-movflags",
                        "+faststart",
                    ])
                    .arg(draft),
                None,
            )?;
        } else {
            let narration =
                self.render_narration(&lines, voice, vocals, dir, end_ms, frames, report)?;
            self.mix_and_encode(
                video,
                backing,
                vocals,
                &narration,
                dir,
                draft,
                frames,
                (&duration_arg, duration),
                report,
            )?;
        }
        let final_probe = self.read_probe(draft, &dir.join("result-probe.json"), report)?;
        let source_video = source_probe.video()?;
        let result_video = final_probe.video()?;
        ensure!(
            result_video.width == source_video.width
                && result_video.height == source_video.height
                && result_video.avg_frame_rate == source_video.avg_frame_rate
                && final_probe.has_audio(),
            "Định dạng MP4 xuất không khớp"
        );
        let output_duration = final_probe.duration()?;
        ensure!(
            (output_duration - duration).abs() <= 0.1,
            "Thời lượng MP4 xuất không khớp"
        );
        // Decode on NVDEC but let frames come back to system memory: keeping them on the GPU makes ffmpeg fail
        // with "Error reinitializing filters" when the stream changes parameters mid-file (e.g. joined clips).
        report.check(Some(0.96), "Kiểm tra giải mã video thành phẩm bằng CUDA")?;
        let windows = decode_check_windows(duration);
        if windows.is_empty() {
            report.run_ranged(
                self.ffmpeg()
                    .args(["-v", "verbose", "-xerror"])
                    .args(DECODE_CHECK_HWACCEL)
                    .arg("-i")
                    .arg(draft)
                    .args(["-map", "0:v:0", "-map", "0:a:0", "-f", "null", "NUL"]),
                Some((duration, 0.96, 0.99)),
            )?;
        } else {
            report.run_ranged(
                self.ffmpeg()
                    .args(["-v", "error", "-xerror", "-i"])
                    .arg(draft)
                    .args([
                        "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-f", "null", "NUL",
                    ]),
                Some((duration, 0.96, 0.975)),
            )?;
            let mut tasks = Vec::with_capacity(windows.len());
            for (start_sec, len_sec) in windows {
                let mut cmd = self.ffmpeg();
                cmd.args(["-v", "verbose", "-xerror"])
                    .args(DECODE_CHECK_HWACCEL)
                    .args([
                        "-ss",
                        &format!("{start_sec:.3}"),
                        "-t",
                        &format!("{len_sec:.3}"),
                        "-i",
                    ])
                    .arg(draft)
                    .args(["-map", "0:v:0", "-map", "0:a:0", "-f", "null", "NUL"]);
                tasks.push((cmd, len_sec));
            }
            report.run_parallel(tasks, (0.975, 0.99))?;
        }
        publication.publish()
    }

    /// Fit every Vietnamese line into its slot, set its loudness and write the narration track (mono s16 at
    /// 48 kHz, one file for the whole video). Returns where narration is audible, for the ducking plan.
    #[allow(clippy::too_many_arguments)]
    fn render_narration(
        &self,
        lines: &[Line],
        voice: &Path,
        vocals: &Path,
        dir: &Path,
        end_ms: u64,
        frames: u64,
        report: &mut Reporter<'_>,
    ) -> Result<Narration> {
        report.check(Some(0.0), "Đo độ lớn giọng gốc từng câu")?;
        let intervals: Vec<(u64, u64)> = lines
            .iter()
            .map(|l| (l.start_ms.saturating_mul(48), l.end_ms.saturating_mul(48)))
            .collect();
        let energies = mix::kweighted_energy(vocals, &intervals, &mut || report.say(""))?;
        // A reading is only trusted for lines long enough to measure and loud enough to be speech; separation
        // leaks into silent stretches and short sounds, which would otherwise swing the narration level.
        let originals: Vec<Option<f64>> = lines
            .iter()
            .zip(&energies)
            .map(|(line, &energy)| {
                let level = mix::lufs(energy);
                (line.end_ms - line.start_ms >= 300 && level > -55.0).then_some(level)
            })
            .collect();
        let median = mix::median_loudness(&originals);
        let track = dir.join("narration.pcm");
        let mut writer = BufWriter::new(File::create(&track)?);
        let mut written: u64 = 0;
        let mut marks = Vec::with_capacity(lines.len());
        let mut fit_stats = FitStats {
            lines: lines.len(),
            ..FitStats::default()
        };
        for (index, line) in lines.iter().enumerate() {
            report.check(
                Some(0.55 * index as f32 / lines.len() as f32),
                "Canh thời gian và cân loudness giọng thuyết minh",
            )?;
            let begin = line.start_ms.saturating_mul(48).max(written).min(frames);
            let start_ms = begin / 48;
            let next = lines.get(index + 1).map_or(end_ms, |line| line.start_ms);
            let slot_end = line
                .end_ms
                .saturating_add(650)
                .min(next)
                .min(end_ms)
                .max(start_ms);
            let slot = ((slot_end - start_ms) as f64 / 1000.0).max(0.10);
            // Time may be borrowed from the gap after the line, never past the end of the video.
            let borrow = BORROW_MS.min(end_ms.saturating_sub(slot_end)) as f64 / 1000.0;
            let source = voice.join(line.audio.as_ref().context("Thiếu tệp giọng")?);
            let reader = hound::WavReader::open(&source)?;
            let seconds = reader.duration() as f64 / reader.spec().sample_rate as f64;
            drop(reader);
            let fit = mix::plan_fit(seconds, slot, borrow, OVERFLOW_MS as f64 / 1000.0);
            fit_stats.over_soft += usize::from(fit.over_soft);
            fit_stats.over_hard += usize::from(fit.over_hard);
            fit_stats.tempo_max = fit_stats.tempo_max.max(fit.tempo);
            let room = frames - begin;
            let allowed = ((fit.max_seconds * 48_000.0) as u64).min(room) as usize;
            let mut saved = if (fit.tempo - 1.0).abs() < 1e-4
                && let Some(direct) = read_wav_f32_direct(&source, allowed.saturating_add(1))?
            {
                direct
            } else {
                let tempo_filter = if fit.tempo <= 2.0 {
                    format!("atempo={:.5}", fit.tempo)
                } else {
                    format!("atempo=2,atempo={:.5}", fit.tempo / 2.0)
                };
                let fitted = dir.join("fit-line.wav");
                report.run(
                    self.ffmpeg()
                        .arg("-i")
                        .arg(&source)
                        .args([
                            "-af",
                            &tempo_filter,
                            "-ar",
                            "48000",
                            "-ac",
                            "1",
                            "-c:a",
                            "pcm_f32le",
                        ])
                        .arg(&fitted),
                    None,
                )?;
                let mut samples = hound::WavReader::open(&fitted)?;
                samples
                    .samples::<f32>()
                    .take(allowed.saturating_add(1))
                    .collect::<std::result::Result<Vec<_>, _>>()?
            };
            if saved.len() > allowed {
                fit_stats.truncated += 1;
                saved.truncate(allowed);
            }
            let length = saved.len();
            if length == 0 {
                continue;
            }
            let peak = saved.iter().fold(0.0_f32, |p, s| p.max(s.abs()));
            let own = mix::gated_mean_square(&saved, 48_000.0);
            // Dual mono: both channels carry the line, so the stereo reading is twice the mono energy.
            let own_lufs = mix::lufs(2.0 * own);
            let mut gain = if peak > 0.001 && own_lufs > -70.0 {
                mix::db_to_gain(mix::narration_gain_db(own_lufs, originals[index], median))
            } else {
                1.0
            };
            if peak * gain > 0.98 {
                gain = 0.98 / peak;
            }
            write_silence(&mut writer, begin - written, report)?;
            for (offset, sample) in saved.iter_mut().enumerate() {
                let fade =
                    (offset.min(length - offset - 1) as f32 / VO_FADE_FRAMES as f32).min(1.0);
                *sample *= gain * fade;
                let pcm = (sample.clamp(-0.98, 0.98) * 32_767.0) as i16;
                writer.write_all(&pcm.to_le_bytes())?;
            }
            written = begin + length as u64;
            if let Some((first, last)) = mix::speech_extent(&saved) {
                // The bed follows the original actor as well as the narration: it goes down when the actor starts
                // (not after the narration's lead-in) and stays down until both have finished.
                marks.push(Mark {
                    start: line.start_ms.saturating_mul(48).min(begin),
                    end: ((begin + last as u64).max(line.end_ms.saturating_mul(48))
                        + mix::DUCK_HOLD_FRAMES)
                        .min(frames),
                    energy: 2.0 * own * f64::from(gain).powi(2) * (last - first) as f64,
                });
            }
        }
        write_silence(&mut writer, frames.saturating_sub(written), report)?;
        writer.flush()?;
        Ok(Narration {
            track,
            marks,
            fit: fit_stats,
        })
    }

    /// Plan the ducking from where narration speaks and how loud the music is under it, measure the mix, set the
    /// master gain, then encode with a true-peak limiter and check the result as a listener's player would see it.
    #[allow(clippy::too_many_arguments)]
    fn mix_and_encode(
        &self,
        video: &Path,
        backing: &Path,
        vocals: &Path,
        narration: &Narration,
        dir: &Path,
        draft: &Path,
        frames: u64,
        (duration_arg, duration): (&str, f64),
        report: &mut Reporter<'_>,
    ) -> Result<()> {
        report.check(Some(0.60), "Đo độ lớn nhạc nền dưới giọng thuyết minh")?;
        let ov_spans = mix::merge_marks(&narration.marks, mix::OV_GAP_MERGE_FRAMES, frames);
        let me_spans = mix::merge_marks(&narration.marks, mix::ME_GAP_MERGE_FRAMES, frames);
        let me_ranges: Vec<(u64, u64)> = me_spans.iter().map(|m| (m.start, m.end)).collect();
        let me_energy = mix::kweighted_energy(backing, &me_ranges, &mut || report.say(""))?;
        let ov_ranges: Vec<(u64, u64)> = ov_spans.iter().map(|m| (m.start, m.end)).collect();
        let ov_energy = mix::kweighted_energy(vocals, &ov_ranges, &mut || report.say(""))?;
        let span_lufs =
            |span: &Mark| mix::lufs(span.energy / (span.end - span.start).max(1) as f64);
        let (mut mid, mut edge, mut cuts) = (Vec::new(), Vec::new(), Vec::new());
        for (span, &me) in me_spans.iter().zip(&me_energy) {
            let (cut_mid, cut_edge) = mix::music_cut_db(span_lufs(span), mix::lufs(me));
            cuts.push(cut_mid);
            mid.push(Level {
                start: span.start,
                end: span.end,
                value: mix::db_to_gain(-cut_mid),
            });
            edge.push(Level {
                start: span.start,
                end: span.end,
                value: mix::db_to_gain(-cut_edge),
            });
        }
        let mut ov_cuts = Vec::new();
        let (mut ov_open, mut ov_bed) = (Vec::new(), Vec::new());
        for (span, &ov) in ov_spans.iter().zip(&ov_energy) {
            let cut = mix::original_cut_db(span_lufs(span), mix::lufs(ov));
            ov_cuts.push(cut);
            ov_open.push(Level {
                start: span.start,
                end: span.end,
                value: 0.0,
            });
            ov_bed.push(Level {
                start: span.start,
                end: span.end,
                value: mix::db_to_gain(-cut),
            });
        }
        report.check(Some(0.63), "Tạo đường bao hạ nhạc nền và giọng gốc")?;
        let envelopes = Envelopes {
            ov_open: dir.join("env-ov-open.pcm"),
            ov_bed: dir.join("env-ov-bed.pcm"),
            me_mid: dir.join("env-me-mid.pcm"),
            me_edge: dir.join("env-me-edge.pcm"),
        };
        let mut tick = || report.say("");
        let open_shape = Shape {
            outside: 1.0,
            lower: true,
            attack: mix::DUCK_ATTACK_FRAMES,
            release: mix::OV_RELEASE_FRAMES,
        };
        let bed_shape = Shape {
            outside: 0.0,
            lower: false,
            ..open_shape
        };
        let music_shape = Shape {
            attack: mix::ME_ATTACK_FRAMES,
            release: mix::ME_RELEASE_FRAMES,
            ..open_shape
        };
        mix::write_envelope(&envelopes.ov_open, frames, &ov_open, open_shape, &mut tick)?;
        mix::write_envelope(&envelopes.ov_bed, frames, &ov_bed, bed_shape, &mut tick)?;
        mix::write_envelope(&envelopes.me_mid, frames, &mid, music_shape, &mut tick)?;
        mix::write_envelope(&envelopes.me_edge, frames, &edge, music_shape, &mut tick)?;

        let chunks = mix::plan_chunks(frames, export_workers());
        let mut chunk_paths = Vec::with_capacity(chunks.len());
        let mut vo_paths = Vec::with_capacity(chunks.len());
        let measured = if !chunks.is_empty() {
            report.check(Some(0.66), "Trộn trước 3-stem song song đa nhân")?;
            let mut tasks = Vec::with_capacity(chunks.len());
            for chunk in &chunks {
                let chunk_path = dir.join(format!("mix-chunk-{:02}.f32", chunk.index));
                let vo_path = dir.join(format!("vo-chunk-{:02}.f32", chunk.index));
                let read_dur_sec =
                    ((chunk.trim_start_samples + chunk.frames) as f64 / mix::RATE as f64) + 0.25;
                let mut cmd = self.ffmpeg();
                add_stems_window(
                    &mut cmd,
                    backing,
                    vocals,
                    narration,
                    &envelopes,
                    chunk.read_start_sec,
                    read_dur_sec,
                );
                cmd.args([
                    "-filter_complex",
                    &mix::chunk_premix_graph(
                        mix::Inputs::from(0),
                        chunk.trim_start_samples,
                        chunk.frames,
                    ),
                ])
                .args([
                    "-map",
                    "[out]",
                    "-f",
                    "f32le",
                    "-c:a",
                    "pcm_f32le",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                ])
                .arg(&chunk_path)
                .args([
                    "-map",
                    "[vo_out]",
                    "-f",
                    "f32le",
                    "-c:a",
                    "pcm_f32le",
                    "-ar",
                    "48000",
                    "-ac",
                    "1",
                ])
                .arg(&vo_path);
                let task_dur = chunk.frames as f64 / mix::RATE as f64;
                chunk_paths.push(chunk_path);
                vo_paths.push(vo_path);
                tasks.push((cmd, task_dur));
            }
            report.run_parallel(tasks, (0.66, 0.73))?;
            for ((chunk, chunk_path), vo_path) in chunks.iter().zip(&chunk_paths).zip(&vo_paths) {
                let expected_bytes = chunk.frames * 2 * 4;
                let actual_bytes = fs::metadata(chunk_path)
                    .with_context(|| format!("Thiếu tệp trộn {}", chunk_path.display()))?
                    .len();
                ensure!(
                    actual_bytes == expected_bytes,
                    "Kích thước tệp trộn {} không khớp ({actual_bytes} != {expected_bytes})",
                    chunk_path.display()
                );
                let expected_vo = chunk.frames * 4;
                let actual_vo = fs::metadata(vo_path)
                    .with_context(|| format!("Thiếu tệp thoại {}", vo_path.display()))?
                    .len();
                ensure!(
                    actual_vo == expected_vo,
                    "Kích thước tệp thoại {} không khớp ({actual_vo} != {expected_vo})",
                    vo_path.display()
                );
            }
            report.check(Some(0.73), "Đo độ lớn toàn bộ bản trộn")?;
            let mut measure = self.ffmpeg();
            add_chunk_inputs(&mut measure, &chunk_paths);
            measure
                .args([
                    "-filter_complex",
                    &mix::chunks_measure_graph(0, chunk_paths.len()),
                ])
                .args(["-map", "[out]", "-t", duration_arg, "-f", "null", "-"]);
            report.run_ranged(&mut measure, Some((duration, 0.73, 0.745)))?;
            mix::parse_loudness(&mix::log_tail(report.log)?)
                .context("Không đọc được độ lớn bản trộn")?
        } else {
            report.check(Some(0.66), "Đo độ lớn toàn bộ bản trộn")?;
            let mut measure = self.ffmpeg();
            add_stems(&mut measure, backing, vocals, narration, &envelopes);
            measure
                .args(["-filter_complex", &mix::measure_graph(mix::Inputs::from(0))])
                .args(["-map", "[out]", "-t", duration_arg, "-f", "null", "-"]);
            report.run_ranged(&mut measure, Some((duration, 0.66, 0.745)))?;
            mix::parse_loudness(&mix::log_tail(report.log)?)
                .context("Không đọc được độ lớn bản trộn")?
        };
        // The narration alone, through its own chain: its gated loudness is what a listener hears as "the voice".
        let mut voice = self.ffmpeg();
        if !vo_paths.is_empty() {
            add_mono_chunk_inputs(&mut voice, &vo_paths);
            voice.args([
                "-filter_complex",
                &mix::chunks_vo_measure_graph(0, vo_paths.len()),
            ]);
        } else {
            voice
                .args(["-f", "s16le", "-ar", "48000", "-ac", "1", "-i"])
                .arg(&narration.track)
                .args(["-filter_complex", &mix::narration_measure_graph(0)]);
        }
        voice.args(["-map", "[out]", "-t", duration_arg, "-f", "null", "-"]);
        report.run_ranged(&mut voice, Some((duration, 0.745, 0.76)))?;
        let narration_level = mix::parse_loudness(&mix::log_tail(report.log)?)
            .context("Không đọc được độ lớn giọng thuyết minh")?;
        let mut gain = mix::master_gain_db(
            mix::ensure_finite(measured.integrated, "độ lớn")?,
            narration_level.integrated,
        );
        let mut limit = mix::LIMIT_DEFAULT;

        let mut result = None;
        let mut final_audio: Option<PathBuf> = None;
        for attempt in 0..2 {
            let (enc_start, enc_end, qc_start, qc_end) = if attempt == 0 {
                (0.76_f32, 0.88_f32, 0.88_f32, 0.91_f32)
            } else {
                (0.86_f32, 0.90_f32, 0.90_f32, 0.92_f32)
            };
            report.check(Some(enc_start), "Trộn 3-stem, chuẩn hóa độ lớn và xuất MP4")?;
            let qc_target = if !chunks.is_empty() {
                let enc_mid = enc_start + (enc_end - enc_start) * 0.90;
                let mut aac_paths = Vec::with_capacity(chunks.len());
                let mut aac_tasks = Vec::with_capacity(chunks.len());
                for (k, chunk) in chunks.iter().enumerate() {
                    let aac_path = dir.join(format!("mix-aac-{attempt}-{:02}.aac", chunk.index));
                    let mut cmd = self.ffmpeg();
                    let has_preroll = k > 0;
                    let has_tail = k + 1 < chunks.len();
                    if has_preroll {
                        cmd.args([
                            "-sseof", "-0.5", "-f", "f32le", "-ar", "48000", "-ac", "2", "-i",
                        ])
                        .arg(&chunk_paths[k - 1]);
                    }
                    cmd.args(["-f", "f32le", "-ar", "48000", "-ac", "2", "-i"])
                        .arg(&chunk_paths[k]);
                    if has_tail {
                        cmd.args(["-t", "0.1", "-f", "f32le", "-ar", "48000", "-ac", "2", "-i"])
                            .arg(&chunk_paths[k + 1]);
                    }
                    cmd.args([
                        "-filter_complex",
                        &mix::chunk_limit_aac_graph(
                            has_preroll,
                            has_tail,
                            gain,
                            limit,
                            chunk.frames,
                        ),
                    ])
                    .args([
                        "-map", "[out]", "-c:a", "aac", "-b:a", "224k", "-ar", "48000", "-ac", "2",
                        "-f", "adts",
                    ])
                    .arg(&aac_path);
                    let task_dur = chunk.frames as f64 / mix::RATE as f64;
                    aac_paths.push(aac_path);
                    aac_tasks.push((cmd, task_dur));
                }
                report.run_parallel(aac_tasks, (enc_start, enc_mid))?;
                let stitched_aac = dir.join(format!("mix-master-{attempt}.aac"));
                mix::stitch_adts_chunks(&aac_paths, &chunks, &stitched_aac)?;
                let audio_draft = dir.join(format!("mix-master-{attempt}.m4a"));
                let mut wrap = self.ffmpeg();
                wrap.arg("-i")
                    .arg(&stitched_aac)
                    .args([
                        "-c:a",
                        "copy",
                        "-bsf:a",
                        "aac_adtstoasc",
                        "-t",
                        duration_arg,
                        "-f",
                        "mp4",
                    ])
                    .arg(&audio_draft);
                report.run_ranged(&mut wrap, Some((duration, enc_mid, enc_end)))?;
                final_audio = Some(audio_draft.clone());
                audio_draft
            } else {
                let mut encode = self.ffmpeg();
                encode.args(["-copyts", "-start_at_zero", "-i"]).arg(video);
                add_stems(&mut encode, backing, vocals, narration, &envelopes);
                encode
                    .args([
                        "-filter_complex",
                        &mix::master_graph(mix::Inputs::from(1), gain, limit),
                    ])
                    .args([
                        "-map",
                        "0:v:0",
                        "-map",
                        "[mix]",
                        "-t",
                        duration_arg,
                        "-c:v",
                        "copy",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "224k",
                        "-ar",
                        "48000",
                        "-ac",
                        "2",
                        "-metadata:s:a:0",
                        "language=vie",
                        "-movflags",
                        "+faststart",
                    ])
                    .arg(draft);
                report.run_ranged(&mut encode, Some((duration, enc_start, enc_end)))?;
                draft.to_path_buf()
            };
            report.check(
                Some(qc_start),
                "Kiểm tra độ lớn và đỉnh thực sau khi nén AAC",
            )?;
            let mut qc = self.ffmpeg();
            qc.arg("-i").arg(&qc_target).args([
                "-vn",
                "-af",
                "ebur128=peak=true:framelog=quiet",
                "-f",
                "null",
                "-",
            ]);
            report.run_ranged(&mut qc, Some((duration, qc_start, qc_end)))?;
            let output = mix::parse_loudness(&mix::log_tail(report.log)?)
                .context("Không đọc được độ lớn thành phẩm")?;
            result = Some((gain, limit, output));
            match mix::correction(gain, limit, output) {
                Some((new_gain, new_limit)) if attempt == 0 => {
                    gain = new_gain;
                    limit = new_limit;
                }
                _ => break,
            }
        }
        let (gain, limit, output) = result.context("Chưa mã hóa được âm thanh")?;

        // Mono fold-down (power-preserving sum): a phone speaker or a mono TV adds the channels, so phase trouble
        // shows up as lost level. Dual-mono narration and centred content read as a gain here, never a loss.
        let mono_target = final_audio.as_deref().unwrap_or(draft);
        let mut mono = self.ffmpeg();
        mono.arg("-i").arg(mono_target).args([
            "-vn",
            "-af",
            "pan=mono|c0=0.7071*FL+0.7071*FR,ebur128=peak=true:framelog=quiet",
            "-f",
            "null",
            "-",
        ]);
        report.run_ranged(&mut mono, Some((duration, 0.92, 0.935)))?;
        let folded = mix::parse_loudness(&mix::log_tail(report.log)?);
        if let Some(audio_path) = &final_audio {
            report.check(Some(0.935), "Ghép âm thanh đã chuẩn hóa vào MP4")?;
            let mut remux = self.ffmpeg();
            remux
                .args(["-copyts", "-start_at_zero", "-i"])
                .arg(video)
                .arg("-i")
                .arg(audio_path)
                .args([
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0",
                    "-t",
                    duration_arg,
                    "-c:v",
                    "copy",
                    "-c:a",
                    "copy",
                    "-metadata:s:a:0",
                    "language=vie",
                    "-movflags",
                    "+faststart",
                ])
                .arg(draft);
            report.run_ranged(&mut remux, Some((duration, 0.935, 0.955)))?;
        }

        if std::env::var_os("DUB_MIX_DIAG").is_some() {
            report.check(Some(0.94), "Xuất bed và giọng thuyết minh riêng để đo")?;
            let mut diag = self.ffmpeg();
            add_stems(&mut diag, backing, vocals, narration, &envelopes);
            diag.args([
                "-filter_complex",
                &mix::diagnostic_graph(mix::Inputs::from(0), gain),
            ])
            .args(["-t", duration_arg])
            .args(["-map", "[bed_o]", "-c:a", "pcm_f32le"])
            .arg(dir.join("bed.wav"))
            .args(["-map", "[vo_o]", "-c:a", "pcm_f32le"])
            .arg(dir.join("vo.wav"));
            report.run(&mut diag, None)?;
        }

        let summary = serde_json::json!({
            "master_gain_db": gain,
            "limit": limit,
            "target_lufs": mix::MASTER_TARGET_LUFS,
            "mix_before_master": { "lufs": measured.integrated, "true_peak_db": measured.true_peak },
            "narration_before_master_lufs": narration_level.integrated,
            "output": { "lufs": output.integrated, "true_peak_db": output.true_peak },
            // Uncorrelated stereo folds 3 dB under its stereo reading by construction; only loss beyond that is phase
            // cancellation. Centred content (the narration) folds up, so negative values are good.
            "mono_fold_extra_loss_lu": folded.map(|f| output.integrated - f.integrated - 3.0103),
            "fit": narration.fit,
            "music_spans": me_spans.len(),
            "music_cut_mid_db": { "median": median(&cuts), "max": cuts.iter().copied().fold(0.0, f64::max) },
            "original_voice_spans": ov_spans.len(),
            "original_voice_cut_db": { "median": median(&ov_cuts), "max": ov_cuts.iter().copied().fold(0.0, f64::max) },
        });
        fs::write(
            dir.join("mix-report.json"),
            serde_json::to_vec_pretty(&summary)?,
        )?;
        report.say("")?;
        let mut log = File::options().append(true).create(true).open(report.log)?;
        writeln!(log, "mix-report {summary}")?;
        Ok(())
    }
}

fn median(values: &[f64]) -> f64 {
    let mut sorted = values.to_vec();
    sorted.sort_by(|a, b| a.total_cmp(b));
    sorted.get(sorted.len() / 2).copied().unwrap_or(0.0)
}

struct Narration {
    track: PathBuf,
    marks: Vec<Mark>,
    fit: FitStats,
}

#[derive(Default, serde::Serialize)]
struct FitStats {
    lines: usize,
    over_soft: usize,
    over_hard: usize,
    truncated: usize,
    tempo_max: f64,
}

struct Envelopes {
    ov_open: PathBuf,
    ov_bed: PathBuf,
    me_mid: PathBuf,
    me_edge: PathBuf,
}

fn export_workers() -> usize {
    let raw = std::env::var("DUB_EXPORT_WORKERS")
        .ok()
        .and_then(|value| value.trim().parse::<usize>().ok())
        .unwrap_or_else(|| {
            std::thread::available_parallelism()
                .map(usize::from)
                .unwrap_or(1)
        });
    raw.clamp(1, mix::PARALLEL_MAX_WORKERS)
}

/// Add the seven stem inputs in the order `mix::Inputs` numbers them.
fn add_stems(
    command: &mut Command,
    backing: &Path,
    vocals: &Path,
    narration: &Narration,
    envelopes: &Envelopes,
) {
    command
        .arg("-i")
        .arg(backing)
        .arg("-i")
        .arg(vocals)
        .args(["-f", "s16le", "-ar", "48000", "-ac", "1", "-i"])
        .arg(&narration.track);
    for envelope in [
        &envelopes.ov_open,
        &envelopes.ov_bed,
        &envelopes.me_mid,
        &envelopes.me_edge,
    ] {
        command
            .args(["-f", "f32le", "-ar", "2000", "-ac", "1", "-i"])
            .arg(envelope);
    }
}

fn add_stems_window(
    command: &mut Command,
    backing: &Path,
    vocals: &Path,
    narration: &Narration,
    envelopes: &Envelopes,
    read_start_sec: u64,
    read_dur_sec: f64,
) {
    let start_arg = read_start_sec.to_string();
    let dur_arg = format!("{read_dur_sec:.6}");
    command
        .args(["-ss", &start_arg, "-t", &dur_arg, "-i"])
        .arg(backing)
        .args(["-ss", &start_arg, "-t", &dur_arg, "-i"])
        .arg(vocals)
        .args([
            "-ss", &start_arg, "-t", &dur_arg, "-f", "s16le", "-ar", "48000", "-ac", "1", "-i",
        ])
        .arg(&narration.track);
    for envelope in [
        &envelopes.ov_open,
        &envelopes.ov_bed,
        &envelopes.me_mid,
        &envelopes.me_edge,
    ] {
        command
            .args([
                "-ss", &start_arg, "-t", &dur_arg, "-f", "f32le", "-ar", "2000", "-ac", "1", "-i",
            ])
            .arg(envelope);
    }
}

fn add_chunk_inputs(command: &mut Command, chunk_paths: &[PathBuf]) {
    for path in chunk_paths {
        command
            .args(["-f", "f32le", "-ar", "48000", "-ac", "2", "-i"])
            .arg(path);
    }
}

fn add_mono_chunk_inputs(command: &mut Command, chunk_paths: &[PathBuf]) {
    for path in chunk_paths {
        command
            .args(["-f", "f32le", "-ar", "48000", "-ac", "1", "-i"])
            .arg(path);
    }
}

fn read_wav_f32_direct(path: &Path, limit: usize) -> Result<Option<Vec<f32>>> {
    let mut reader = hound::WavReader::open(path)?;
    let spec = reader.spec();
    if spec.sample_rate != 48_000 || spec.channels != 1 {
        return Ok(None);
    }
    let samples = match (spec.sample_format, spec.bits_per_sample) {
        (hound::SampleFormat::Float, 32) => reader
            .samples::<f32>()
            .take(limit)
            .collect::<std::result::Result<Vec<_>, _>>()?,
        (hound::SampleFormat::Int, 16) => reader
            .samples::<i16>()
            .take(limit)
            .map(|s| s.map(|v| f32::from(v) / 32_768.0))
            .collect::<std::result::Result<Vec<_>, _>>()?,
        (hound::SampleFormat::Int, 24) => reader
            .samples::<i32>()
            .take(limit)
            .map(|s| s.map(|v| v as f32 / 8_388_608.0))
            .collect::<std::result::Result<Vec<_>, _>>()?,
        (hound::SampleFormat::Int, 32) => reader
            .samples::<i32>()
            .take(limit)
            .map(|s| s.map(|v| v as f32 / 2_147_483_648.0))
            .collect::<std::result::Result<Vec<_>, _>>()?,
        _ => return Ok(None),
    };
    Ok(Some(samples))
}

fn decode_check_windows(duration: f64) -> Vec<(f64, f64)> {
    if duration <= 300.0 || std::env::var_os("DUB_FULL_DECODE_CHECK").is_some() {
        return Vec::new();
    }
    vec![
        (0.0, 15.0),
        ((duration * 0.5 - 7.5).max(0.0), 15.0),
        ((duration - 15.0).max(0.0), 15.0),
    ]
}

/// NVDEC decode without `-hwaccel_output_format cuda`: frames return to system memory, so a stream that
/// changes parameters mid-file does not abort the check with "Error reinitializing filters".
const DECODE_CHECK_HWACCEL: [&str; 2] = ["-hwaccel", "cuda"];

fn write_silence(
    writer: &mut impl Write,
    mut frames: u64,
    report: &mut Reporter<'_>,
) -> Result<()> {
    let block = [0_u8; 32_768];
    while frames > 0 {
        report.say("")?;
        let count = frames.min((block.len() / 2) as u64);
        writer.write_all(&block[..count as usize * 2])?;
        frames -= count;
    }
    Ok(())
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
        assert_eq!(super::DECODE_CHECK_HWACCEL, ["-hwaccel", "cuda"]);
    }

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
