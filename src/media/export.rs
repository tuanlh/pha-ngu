mod encode;
mod narration;
mod subtitles;

#[cfg(test)]
pub(super) use narration::read_wav_f32_direct;

use super::*;
use narration::Narration;
use std::io::Write;

impl Runtime {
    #[allow(clippy::too_many_arguments)]
    pub(super) fn export(
        &self,
        video: &Path,
        original: &Path,
        backing: &Path,
        vocals: &Path,
        voice: &Path,
        publication: &Publication<'_>,
        subtitle_base: Option<&Path>,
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
        if let Some(base) = subtitle_base {
            let evidence = base.join("subtitles.json");
            if !evidence.is_file() {
                report.say("Đọc tọa độ phụ đề Trung bằng OCR")?;
                let mut cmd = self.model("subtitles", video, &evidence);
                cmd.env("DUB_BURN_SUBTITLES", "1")
                    .env("DUB_SUBTITLE_FFMPEG", self.ffmpeg().get_program())
                    .env("DUB_SUBTITLE_FFPROBE", self.probe().get_program());
                report.run(&mut cmd, None)?;
            }
        }
        let captions = subtitle_base
            .map(|base| {
                subtitles::Captions::load(
                    base,
                    &read_lines(&base.join("translation.json"), Stage::Translate, end_ms)?,
                    &source_probe,
                    end_ms,
                )
            })
            .transpose()?
            .flatten();
        let uncaptioned = dir.join("mix-master-caption-source.mp4");
        let draft = if captions.is_some() {
            &uncaptioned
        } else {
            &publication.draft
        };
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
        if let Some(captions) = captions {
            captions.render(self, draft, &publication.draft, dir, duration, report)?;
        }
        let draft = &publication.draft;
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
        report.check(Some(0.965), "Kiểm tra giải mã video thành phẩm bằng CUDA")?;
        let windows = decode_check_windows(duration);
        if windows.is_empty() {
            report.run_ranged(
                self.ffmpeg()
                    .args(["-v", "verbose", "-xerror"])
                    .args(DECODE_CHECK_HWACCEL)
                    .arg("-i")
                    .arg(draft)
                    .args(["-map", "0:v:0", "-map", "0:a:0", "-f", "null", "NUL"]),
                Some((duration, 0.965, 0.99)),
            )?;
        } else {
            report.run_ranged(
                self.ffmpeg()
                    .args(["-v", "error", "-xerror", "-i"])
                    .arg(draft)
                    .args([
                        "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-f", "null", "NUL",
                    ]),
                Some((duration, 0.965, 0.975)),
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
}

pub(super) fn decode_check_windows(duration: f64) -> Vec<(f64, f64)> {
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
pub(super) const DECODE_CHECK_HWACCEL: [&str; 2] = ["-hwaccel", "cuda"];
