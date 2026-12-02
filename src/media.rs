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
                report.run(
                    self.model("separate", &original, &backing_out)
                        .arg("--vocals-output")
                        .arg(&vocals_out),
                    None,
                )?;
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
                report.run(&mut self.model("asr", &audio, &output), None)?;
                let end_ms = self.timeline_end(video, dir, report)?;
                read_lines(&output, Stage::Asr, end_ms)?;
                Ok(())
            }
            Stage::Translate => {
                let output = dir.join("translation.json");
                report.run(
                    &mut self.model("translate", &base.join("asr.json"), &output),
                    None,
                )?;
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
        let voice_track = dir.join("narration.pcm");
        let frames = (duration * 48_000.0).round() as u64;
        let mut writer = BufWriter::new(File::create(&voice_track)?);
        let mut written = 0;
        let mut last_end = 0;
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
                "Canh thời gian giọng thuyết minh",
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
            let peak = saved.iter().copied().map(f32::abs).fold(0.0, f32::max);
            let gain = if peak > 0.001 {
                (0.74 / peak).clamp(0.65, 2.0)
            } else {
                1.0
            };
            write_silence(&mut writer, begin - written, report)?;
            for (offset, sample) in saved.drain(..).enumerate() {
                let fade = ((offset.min(length - offset - 1) as f32) / 240.0).min(1.0);
                let sample = ((sample * gain * fade).clamp(-0.87, 0.87) * 32767.0) as i16;
                writer.write_all(&sample.to_le_bytes())?;
            }
            written = begin + length as u64;
        }
        write_silence(&mut writer, frames - written, report)?;
        writer.flush()?;
        drop(writer);
        let duration_arg = format!("{duration:.6}");
        let draft = &publication.draft;
        let background = if lines.is_empty() { original } else { backing };
        let mix = "[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.64[bg];[2:a]aformat=channel_layouts=stereo,asplit=2[control][voice];[bg][control]sidechaincompress=threshold=0.085:ratio=3.2:attack=18:release=180[ducked];[ducked][voice]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95:level=0,apad[mix]";
        report.check(Some(0.83), "Trộn nền đã tách với giọng Việt và xuất MP4")?;
        report.run(
            self.ffmpeg()
                .args(["-copyts", "-start_at_zero", "-i"])
                .arg(video)
                .arg("-i")
                .arg(background)
                .args(["-f", "s16le", "-ar", "48000", "-ac", "1", "-i"])
                .arg(&voice_track)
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
        report.check(Some(0.94), "Kiểm tra giải mã video thành phẩm bằng CUDA")?;
        report.run(
            self.ffmpeg()
                .args([
                    "-v",
                    "verbose",
                    "-xerror",
                    "-hwaccel",
                    "cuda",
                    "-hwaccel_output_format",
                    "cuda",
                    "-i",
                ])
                .arg(draft)
                .args(["-map", "0:v:0", "-map", "0:a:0", "-f", "null", "NUL"]),
            Some(duration),
        )?;
        publication.publish()
    }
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
                    && a.vi.as_ref().is_none_or(|vi| b.vi.as_ref() == Some(vi))),
        "Dòng thoại hoặc mốc thời gian thay đổi giữa hai bước"
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample_line() -> Line {
        Line {
            start_ms: 178_000,
            end_ms: 180_000,
            zh: "两分钟".into(),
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
}
