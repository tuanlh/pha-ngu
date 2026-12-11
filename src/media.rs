use crate::{Job, PREVIEW_SECONDS, Runtime, Stage, process::Reporter, publish::Publication};
use anyhow::{Context, Result, ensure};
use serde::Deserialize;
use std::{
    fs::{self, File},
    io::{BufWriter, Write},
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

pub(crate) fn read_description(path: &Path) -> Result<String> {
    #[derive(Deserialize)]
    struct Description {
        description: String,
    }
    let result: Description = serde_json::from_reader(File::open(path)?)?;
    let text = result.description.trim();
    ensure!(
        !text.is_empty() && text.len() <= 10_000 && text.split_whitespace().count() <= 500,
        "Mô tả video phải có nội dung và dài tối đa 500 từ"
    );
    Ok(text.to_owned())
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
        let backing = base.join("backing.wav");
        let vocals = base.join("vocals.wav");
        match stage {
            Stage::Preview if job.full_source => {
                let probe = self.read_probe(video, &dir.join("source-probe.json"), report)?;
                probe.video()?;
                ensure!(probe.has_audio(), "MP4 không có kênh âm thanh");
                self.prepare_audio(video, &dir.join("original.wav"), probe.duration()?, report)
            }
            Stage::Preview => self.make_preview(&job.source, dir, report),
            Stage::Separate => {
                let backing_out = dir.join("backing.wav");
                let vocals_out = dir.join("vocals.wav");
                let mut cmd = self.model("separate", &original, &backing_out);
                cmd.arg("--vocals-output").arg(&vocals_out);
                if job.use_subtitles {
                    cmd.arg("--subtitle-video")
                        .arg(video)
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
                if job.use_subtitles {
                    cmd.env("DUB_SUBTITLE_EVIDENCE", base.join("subtitles.json"));
                }
                report.run(&mut cmd, None)?;
                let end_ms = self.timeline_end(video, dir, report)?;
                read_lines(&output, Stage::Asr, end_ms)?;
                Ok(())
            }
            Stage::Translate => {
                let output = dir.join("translation.json");
                let mut cmd = self.model("translate", &base.join("asr.json"), &output);
                cmd.env(
                    "DUB_TRANSLATION_PROFILE",
                    job.translation_profile.env_value(),
                );
                // Always pass the file name so episodes of one series share names, even when the
                // title is not used as a translation hint.
                if let Some(stem) = job.source.file_stem() {
                    cmd.env("DUB_SERIES_TITLE", stem);
                }
                if job.use_filename_context
                    && let Some(title) = source_title_hint(&job.source)
                {
                    cmd.env("DUB_SOURCE_TITLE", title);
                }
                if job.use_subtitles {
                    cmd.env("DUB_SUBTITLE_EVIDENCE", base.join("subtitles.json"));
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
                let output = dir.join("voice");
                fs::create_dir_all(&output)?;
                report.run(
                    self.model("tts", &base.join("translation.json"), &output)
                        .env("DUB_VOICE_ID", &job.voice)
                        .env("DUB_MALE_VOICE_ID", &job.male_voice)
                        .env("DUB_FEMALE_VOICE_ID", &job.female_voice),
                    None,
                )?;
                let end_ms = self.timeline_end(video, dir, report)?;
                verify_continuity(
                    &read_lines(&base.join("translation.json"), Stage::Translate, end_ms)?,
                    &read_lines(&output.join("manifest.json"), Stage::Voice, end_ms)?,
                )?;
                Ok(())
            }
            Stage::Describe => {
                let output = dir.join("description.json");
                report.run(
                    &mut self.model("describe", &base.join("translation.json"), &output),
                    None,
                )?;
                read_description(&output)?;
                Ok(())
            }
            Stage::Export => {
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
                    &base.join("voice"),
                    &publication,
                    dir,
                    report,
                )
            }
        }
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
        let target_rms = measure_vocal_rms(vocals, &lines);
        let voice_track = dir.join("narration.pcm");
        let frames = (duration * 48_000.0).round() as u64;
        let mut writer = BufWriter::new(File::create(&voice_track)?);
        let mut written = 0;
        let mut last_end = 0;
        let mut active_spans = Vec::with_capacity(lines.len());
        for (index, line) in lines.iter().enumerate() {
            let start = line.start_ms.max(last_end);
            let next = lines.get(index + 1).map_or(end_ms, |line| line.start_ms);
            let end = line
                .end_ms
                .saturating_add(650)
                .min(next)
                .min(end_ms)
                .max(start);
            last_end = end;
            let begin = start.saturating_mul(48).min(frames);
            let limit = end.saturating_mul(48).min(frames);
            if limit <= begin {
                continue;
            }
            report.check(
                Some(0.70 * index as f32 / lines.len() as f32),
                "Canh thời gian và cân loudness giọng thuyết minh",
            )?;
            let slot = ((end - start) as f64 / 1000.0).max(0.10);
            let source = voice.join(line.audio.as_ref().context("Thiếu tệp giọng")?);
            let reader = hound::WavReader::open(&source)?;
            let seconds = reader.duration() as f64 / reader.spec().sample_rate as f64;
            drop(reader);
            let tempo = (seconds / slot).clamp(1.0, 4.0);
            let tempo_filter = if tempo <= 2.0 {
                format!("atempo={tempo:.5}")
            } else {
                format!("atempo=2,atempo={:.5}", tempo / 2.0)
            };
            let fit = dir.join("fit-line.wav");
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
                    .arg(&fit),
                None,
            )?;
            let mut samples = hound::WavReader::open(&fit)?;
            let length = (limit - begin).min(u64::from(samples.duration())) as usize;
            if length == 0 {
                continue;
            }
            let mut saved = samples
                .samples::<f32>()
                .take(length)
                .collect::<std::result::Result<Vec<_>, _>>()?;
            let (sum_sq, peak) = saved
                .iter()
                .copied()
                .fold((0.0_f64, 0.0_f32), |(acc, p), s| {
                    (acc + f64::from(s) * f64::from(s), p.max(s.abs()))
                });
            let line_rms = (sum_sq / saved.len() as f64).sqrt() as f32;
            let mut gain = if line_rms > 0.001 {
                (target_rms / line_rms).clamp(0.35, 3.0)
            } else {
                1.0
            };
            if peak > 0.001 && peak * gain > 0.85 {
                gain = 0.85 / peak;
            }
            write_silence(&mut writer, begin - written, report)?;
            for (offset, sample) in saved.drain(..).enumerate() {
                let fade = ((offset.min(length - offset - 1) as f32) / 240.0).min(1.0);
                let sample = ((sample * gain * fade).clamp(-0.87, 0.87) * 32767.0) as i16;
                writer.write_all(&sample.to_le_bytes())?;
            }
            written = begin + length as u64;
            active_spans.push((begin, written));
        }
        write_silence(&mut writer, frames - written, report)?;
        writer.flush()?;
        drop(writer);
        let duration_arg = format!("{duration:.6}");
        let draft = &publication.draft;
        report.check(Some(0.83), "Trộn 3-stem (Vocal-Only Ducking) và xuất MP4")?;
        if lines.is_empty() || !vocals.is_file() {
            let mix = "[1:a]aresample=48000,aformat=channel_layouts=stereo,apad[mix]";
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
            let duck_env = dir.join("vocal-duck-env.pcm");
            write_vocal_duck_envelope(&duck_env, frames, &active_spans, report)?;
            // Non-destructive 3-Stem Architecture + Vocal-Only Ducking:
            // - Stem 1 (backing.wav / M&E): 0 dB unity gain throughout; gentle protective
            //   compression (max ~2-3 dB) only when M&E itself exceeds -10 dBFS (0.316).
            // - Stem 2 (vocals.wav / Original Vocals): 0 dB in silence, smoothly ducked to
            //   -16.5 dB (0.1496) via vocal-duck-env.pcm while VN TTS is speaking.
            // - Stem 3 (narration.pcm / VN TTS): RMS-matched to Original Vocals dialogue level.
            let mix = "[1:a]aresample=48000,aformat=channel_layouts=stereo,acompressor=threshold=0.316:ratio=1.6:attack=25:release=220:knee=4:makeup=1[me];[2:a]aresample=48000,aformat=channel_layouts=stereo[orig_v];[4:a]aformat=channel_layouts=stereo[duck_env];[orig_v][duck_env]amultiply[ducked_v];[3:a]aformat=channel_layouts=stereo[tts_v];[me][ducked_v][tts_v]amix=inputs=3:duration=longest:normalize=0,alimiter=limit=0.95:level=0,apad[mix]";
            report.run(
                self.ffmpeg()
                    .args(["-copyts", "-start_at_zero", "-i"])
                    .arg(video)
                    .arg("-i")
                    .arg(backing)
                    .arg("-i")
                    .arg(vocals)
                    .args(["-f", "s16le", "-ar", "48000", "-ac", "1", "-i"])
                    .arg(&voice_track)
                    .args(["-f", "f32le", "-ar", "48000", "-ac", "1", "-i"])
                    .arg(&duck_env)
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
        report.check(Some(0.94), "Kiểm tra giải mã video thành phẩm bằng CUDA")?;
        report.run(
            self.ffmpeg()
                .args(["-v", "verbose", "-xerror"])
                .args(DECODE_CHECK_HWACCEL)
                .arg("-i")
                .arg(draft)
                .args(["-map", "0:v:0", "-map", "0:a:0", "-f", "null", "NUL"]),
            Some(duration),
        )?;
        publication.publish()
    }
}

/// NVDEC decode without `-hwaccel_output_format cuda`: frames return to system memory, so a stream that
/// changes parameters mid-file does not abort the check with "Error reinitializing filters".
const DECODE_CHECK_HWACCEL: [&str; 2] = ["-hwaccel", "cuda"];

// -16.5 dB linear gain (within the -15 dB to -18 dB Vocal-Only Ducking target).
const VOCAL_DUCK_GAIN: f32 = 0.1496;
const DUCK_ATTACK_FRAMES: u64 = 1_440; // 30 ms at 48 kHz
const DUCK_RELEASE_FRAMES: u64 = 9_600; // 200 ms at 48 kHz
const DUCK_GAP_MERGE_FRAMES: u64 = 12_000; // 250 ms at 48 kHz
const DEFAULT_VOCAL_RMS: f32 = 0.14;

fn measure_vocal_rms(vocals: &Path, lines: &[Line]) -> f32 {
    if lines.is_empty() || !vocals.is_file() {
        return DEFAULT_VOCAL_RMS;
    }
    let Ok(mut reader) = hound::WavReader::open(vocals) else {
        return DEFAULT_VOCAL_RMS;
    };
    let spec = reader.spec();
    let channels = usize::from(spec.channels.max(1));
    let rate = u64::from(spec.sample_rate.max(1));
    let intervals: Vec<(u64, u64)> = lines
        .iter()
        .map(|l| {
            (
                l.start_ms.saturating_mul(rate) / 1000,
                l.end_ms.saturating_mul(rate) / 1000,
            )
        })
        .collect();
    let mut sum_sq = 0.0_f64;
    let mut count = 0_u64;
    let mut idx = 0_usize;
    let mut frame = 0_u64;

    let mut accumulate = |frame: u64, sample_norm: f32| {
        while idx < intervals.len() && frame >= intervals[idx].1 {
            idx += 1;
        }
        if idx < intervals.len() && frame >= intervals[idx].0 && sample_norm.abs() > 0.002 {
            sum_sq += f64::from(sample_norm) * f64::from(sample_norm);
            count += 1;
        }
    };

    match spec.sample_format {
        hound::SampleFormat::Int => {
            let scale =
                ((1_i64 << (spec.bits_per_sample.saturating_sub(1).min(30))) as f32).max(1.0);
            let mut ch = 0_usize;
            for sample in reader.samples::<i32>().flatten() {
                accumulate(frame, sample as f32 / scale);
                ch += 1;
                if ch == channels {
                    ch = 0;
                    frame += 1;
                }
            }
        }
        hound::SampleFormat::Float => {
            let mut ch = 0_usize;
            for sample in reader.samples::<f32>().flatten() {
                accumulate(frame, sample);
                ch += 1;
                if ch == channels {
                    ch = 0;
                    frame += 1;
                }
            }
        }
    }

    if count < 480 {
        return DEFAULT_VOCAL_RMS;
    }
    ((sum_sq / count as f64).sqrt() as f32).clamp(0.06, 0.25)
}

fn merge_duck_spans(spans: &[(u64, u64)], total_frames: u64) -> Vec<(u64, u64)> {
    let mut merged: Vec<(u64, u64)> = Vec::new();
    for &(start, end) in spans {
        let s = start.min(total_frames);
        let e = end.min(total_frames);
        if e <= s {
            continue;
        }
        if let Some(last) = merged.last_mut()
            && s <= last.1.saturating_add(DUCK_GAP_MERGE_FRAMES)
        {
            last.1 = last.1.max(e);
            continue;
        }
        merged.push((s, e));
    }
    merged
}

fn envelope_gain_at(frame: u64, merged: &[(u64, u64)], cursor: &mut usize) -> f32 {
    while *cursor < merged.len() && frame >= merged[*cursor].1.saturating_add(DUCK_RELEASE_FRAMES) {
        *cursor += 1;
    }
    let mut gain = 1.0_f32;
    for &(start, end) in merged.iter().skip(*cursor).take(2) {
        let attack_start = start.saturating_sub(DUCK_ATTACK_FRAMES);
        let release_end = end.saturating_add(DUCK_RELEASE_FRAMES);
        let g = if frame < attack_start || frame >= release_end {
            1.0
        } else if frame < start {
            let t = (frame - attack_start) as f32 / (start - attack_start).max(1) as f32;
            let smooth = 0.5 * (1.0 - (std::f32::consts::PI * t).cos());
            1.0 + (VOCAL_DUCK_GAIN - 1.0) * smooth
        } else if frame < end {
            VOCAL_DUCK_GAIN
        } else {
            let t = (frame - end) as f32 / DUCK_RELEASE_FRAMES as f32;
            let smooth = 0.5 * (1.0 - (std::f32::consts::PI * t).cos());
            VOCAL_DUCK_GAIN + (1.0 - VOCAL_DUCK_GAIN) * smooth
        };
        gain = gain.min(g);
    }
    gain
}

fn write_vocal_duck_envelope(
    path: &Path,
    total_frames: u64,
    spans: &[(u64, u64)],
    report: &mut Reporter<'_>,
) -> Result<()> {
    let merged = merge_duck_spans(spans, total_frames);
    let mut writer = BufWriter::new(File::create(path)?);
    let mut cursor = 0_usize;
    let mut buf = Vec::with_capacity(8_192 * 4);
    for frame in 0..total_frames {
        if frame % 65_536 == 0 {
            report.say("")?;
        }
        let gain = envelope_gain_at(frame, &merged, &mut cursor);
        buf.extend_from_slice(&gain.to_le_bytes());
        if buf.len() >= 8_192 * 4 {
            writer.write_all(&buf)?;
            buf.clear();
        }
    }
    if !buf.is_empty() {
        writer.write_all(&buf)?;
    }
    writer.flush()?;
    Ok(())
}

pub(crate) fn source_title_hint(source: &Path) -> Option<String> {
    let mut stem = source.file_stem()?.to_string_lossy().trim().to_owned();
    // Strip common trailing resolution / sample-cut / part tags while keeping the real title.
    loop {
        let lower = stem.to_ascii_lowercase();
        let trimmed = [
            "_2160p",
            "-2160p",
            "_1080p",
            "-1080p",
            "_720p",
            "-720p",
            "_480p",
            "-480p",
            "_4k",
            "-4k",
            "_5min",
            "-5min",
            "_3min",
            "-3min",
            "_thuyetminh",
            "-thuyetminh",
        ]
        .into_iter()
        .find_map(|suffix| {
            lower
                .ends_with(suffix)
                .then(|| stem[..stem.len() - suffix.len()].trim_end().to_owned())
        });
        if let Some(next) = trimmed {
            stem = next;
        } else {
            break;
        }
    }
    let cleaned = stem
        .replace('_', " ")
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ");
    (!cleaned.is_empty()).then_some(cleaned)
}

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
    fn vocal_duck_envelope_hits_target_db_and_bridges_short_gaps() {
        let total = 240_000_u64; // 5 seconds at 48 kHz
        // Two spans separated by 150 ms (< 250 ms merge threshold)
        let spans = [(48_000, 96_000), (103_200, 144_000)];
        let merged = merge_duck_spans(&spans, total);
        assert_eq!(merged, vec![(48_000, 144_000)]);

        let mut cursor = 0;
        // Outside speech: exact 0 dB (1.0)
        assert!((envelope_gain_at(0, &merged, &mut cursor) - 1.0).abs() < 1e-6);
        // Inside speech: exact -16.5 dB (0.1496)
        let inside = envelope_gain_at(72_000, &merged, &mut cursor);
        assert!((inside - VOCAL_DUCK_GAIN).abs() < 1e-6);
        let db = 20.0 * inside.log10();
        assert!(
            (-18.0..=-15.0).contains(&db),
            "expected -18..-15 dB, got {db}"
        );
        // After release ramp: back to 0 dB (1.0)
        assert!((envelope_gain_at(200_000, &merged, &mut cursor) - 1.0).abs() < 1e-6);
    }

    #[test]
    fn cleans_source_title_hint_from_filename() {
        let path = Path::new(
            "samples/Cứu Tượng Cóc Vàng Trong Tuyết, Giếng Khô 12 Năm Bỗng Đẻ Ra Bạc_5min_1080p.mp4",
        );
        assert_eq!(
            source_title_hint(path).as_deref(),
            Some("Cứu Tượng Cóc Vàng Trong Tuyết, Giếng Khô 12 Năm Bỗng Đẻ Ra Bạc")
        );
    }
}
