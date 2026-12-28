mod encode;
mod narration;
mod subtitles;

#[cfg(test)]
pub(super) use narration::read_wav_f32_direct;

use super::*;
use narration::Narration;
use std::{
    io::Write,
    sync::atomic::{AtomicBool, Ordering},
    thread,
    time::Duration,
};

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
        let parallel_requested =
            std::env::var_os("DUB_PARALLEL_CAPTION_EXPORT").is_none_or(|value| value == "1");
        let parallel_base =
            subtitle_base.filter(|_| parallel_requested && !lines.is_empty() && vocals.is_file());
        let captions = match (subtitle_base, parallel_base) {
            (Some(base), None) => {
                self.prepare_export_captions(video, base, dir, &source_probe, end_ms, report)?
            }
            _ => None,
        };
        let uncaptioned = dir.join("mix-master-caption-source.mp4");
        let draft = if captions.is_some() {
            &uncaptioned
        } else {
            &publication.draft
        };
        if let Some(base) = parallel_base {
            let encoded_video = dir.join("mix-master-caption-video.mp4");
            let encoded_audio = dir.join("mix-master-caption-audio.m4a");
            report.check(Some(0.01), "Làm mờ chữ Trung và ghi phụ đề Việt lên MP4")?;
            let pause = report.pause;
            let audio_log = report.log;
            let video_log = dir.join("caption-video.log");
            let cancel_video = AtomicBool::new(false);
            let video_failed = AtomicBool::new(false);
            let video_encoded = thread::scope(|scope| {
                let background = scope.spawn(|| {
                    let mut notify = |_: Option<f32>, _: &str| {
                        ensure!(!cancel_video.load(Ordering::Acquire), "Đã dừng mã hóa hình");
                        Ok(())
                    };
                    let mut video_report = Reporter {
                        pause,
                        log: &video_log,
                        notify: &mut notify,
                    };
                    let result: Result<bool> = (|| {
                        let Some(captions) = self.prepare_export_captions(
                            video,
                            base,
                            dir,
                            &source_probe,
                            end_ms,
                            &mut video_report,
                        )?
                        else {
                            return Ok(false);
                        };
                        let mut command =
                            captions.command(self, video, &encoded_video, dir, duration, false)?;
                        video_report.run(&mut command, Some(duration))?;
                        Ok(true)
                    })();
                    if result.is_err() {
                        video_failed.store(true, Ordering::Release);
                    }
                    result
                });
                let audio: Result<()> = (|| {
                    let mut notify = |progress, message: &str| {
                        ensure!(!video_failed.load(Ordering::Acquire), "Mã hóa hình gặp lỗi");
                        report.check(progress, message)
                    };
                    let mut audio_report = Reporter {
                        pause,
                        log: audio_log,
                        notify: &mut notify,
                    };
                    let narration = self.render_narration(
                        &lines,
                        voice,
                        vocals,
                        dir,
                        end_ms,
                        frames,
                        &mut audio_report,
                    )?;
                    self.mix_and_encode(
                        None,
                        backing,
                        vocals,
                        &narration,
                        dir,
                        &encoded_audio,
                        frames,
                        (&duration_arg, duration),
                        &mut audio_report,
                    )?;
                    while !background.is_finished() {
                        report.say("")?;
                        thread::sleep(Duration::from_millis(100));
                    }
                    Ok(())
                })();
                let failed_first = video_failed.load(Ordering::Acquire);
                if audio.is_err() {
                    cancel_video.store(true, Ordering::Release);
                }
                let video = background
                    .join()
                    .map_err(|_| anyhow::anyhow!("Tiến trình mã hóa hình bị gián đoạn"))?;
                if failed_first {
                    let encoded = video?;
                    audio?;
                    Ok(encoded)
                } else {
                    audio?;
                    video
                }
            })?;
            report.check(Some(0.955), "Ghép âm thanh đã chuẩn hóa vào MP4")?;
            let mut mux = self.ffmpeg();
            mux.args(["-copyts", "-start_at_zero", "-i"])
                .arg(if video_encoded { &encoded_video } else { video })
                .arg("-i")
                .arg(&encoded_audio);
            if !video_encoded {
                mux.args(["-t", &duration_arg]);
            }
            mux.args([
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c",
                "copy",
                "-metadata:s:a:0",
                "language=vie",
                "-movflags",
                "+faststart",
            ])
            .arg(&publication.draft);
            report.run_ranged(&mut mux, Some((duration, 0.955, 0.965)))?;
        } else if lines.is_empty() || !vocals.is_file() {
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
                Some(video),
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
            let mut command =
                captions.command(self, draft, &publication.draft, dir, duration, true)?;
            report.check(Some(0.955), "Làm mờ chữ Trung và ghi phụ đề Việt lên MP4")?;
            report.run_ranged(&mut command, Some((duration, 0.955, 0.965)))?;
        }
        self.verify_and_publish_export(&source_probe, publication, dir, report)
    }

    pub(super) fn export_recovered_mix(
        &self,
        video: &Path,
        publication: &Publication<'_>,
        dir: &Path,
        report: &mut Reporter<'_>,
    ) -> Result<()> {
        if publication.recover()? {
            return Ok(());
        }
        let source = self.read_probe(video, &dir.join("recovery-source-probe.json"), report)?;
        let duration = source.duration()?;
        let mixed = publication.mixed_recovery();
        let previous = self.read_probe(&mixed, &dir.join("recovery-mix-probe.json"), report)?;
        validate_export(&source, &previous)?;
        let end_ms = (duration * 1000.0).round() as u64;
        let captions = self
            .prepare_export_captions(video, dir, dir, &source, end_ms, report)?
            .context("Không có dữ liệu để ghi phụ đề Việt khi phục hồi MP4")?;
        let mut cmd = captions.command(self, &mixed, &publication.draft, dir, duration, true)?;
        report.check(Some(0.01), "Làm mờ chữ Trung và ghi phụ đề Việt lên MP4")?;
        report.run_ranged(&mut cmd, Some((duration, 0.01, 0.965)))?;
        self.verify_and_publish_export(&source, publication, dir, report)
    }

    fn verify_and_publish_export(
        &self,
        source: &Probe,
        publication: &Publication<'_>,
        dir: &Path,
        report: &mut Reporter<'_>,
    ) -> Result<()> {
        let draft = &publication.draft;
        let final_probe = self.read_probe(draft, &dir.join("result-probe.json"), report)?;
        validate_export(source, &final_probe)?;
        let duration = source.duration()?;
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

    fn prepare_export_captions(
        &self,
        video: &Path,
        base: &Path,
        dir: &Path,
        source: &Probe,
        end_ms: u64,
        report: &mut Reporter<'_>,
    ) -> Result<Option<subtitles::Captions>> {
        let evidence = base.join("subtitles.json");
        if !evidence.is_file() {
            report.say("Đọc tọa độ phụ đề Trung bằng OCR")?;
            let mut cmd = self.model("subtitles", video, &evidence);
            cmd.env("DUB_BURN_SUBTITLES", "1")
                .env("DUB_SUBTITLE_FFMPEG", self.ffmpeg().get_program())
                .env("DUB_SUBTITLE_FFPROBE", self.probe().get_program());
            report.run(&mut cmd, None)?;
        }
        let boundaries = dir.join("subtitle-boundaries.json");
        let mut cmd = self.model("subtitle_boundaries", video, &boundaries);
        cmd.arg("--evidence").arg(&evidence);
        report.run(&mut cmd, None)?;
        subtitles::Captions::load(
            base,
            &boundaries,
            &read_lines(&base.join("translation.json"), Stage::Translate, end_ms)?,
            source,
            end_ms,
        )
    }
}

fn parse_frame_rate(rate: Option<&str>) -> Option<f64> {
    let (num, den) = rate?.split_once('/')?;
    let num = num.parse::<u64>().ok()?;
    let den = den.parse::<u64>().ok()?;
    if num == 0 || den == 0 {
        return None;
    }
    Some(num as f64 / den as f64)
}

fn compatible_frame_rates(source: Option<&str>, result: Option<&str>, seconds: f64) -> bool {
    match (parse_frame_rate(source), parse_frame_rate(result)) {
        (Some(source), Some(result)) => (source - result).abs() * seconds <= 0.5,
        _ => false,
    }
}

fn validate_export(source: &Probe, result: &Probe) -> Result<()> {
    let duration = source.duration()?;
    let source_video = source.video()?;
    let result_video = result.video()?;
    let frame_counts_match = match (&source_video.nb_frames, &result_video.nb_frames) {
        (Some(a), Some(b)) => match (a.parse::<u64>(), b.parse::<u64>()) {
            (Ok(a), Ok(b)) => a == b,
            _ => true,
        },
        _ => true,
    };
    ensure!(
        result_video.width == source_video.width
            && result_video.height == source_video.height
            && frame_counts_match
            && compatible_frame_rates(
                source_video.avg_frame_rate.as_deref(),
                result_video.avg_frame_rate.as_deref(),
                duration,
            )
            && result.has_audio(),
        "Định dạng MP4 xuất không khớp"
    );
    ensure!(
        (result.duration()? - duration).abs() <= 0.1,
        "Thời lượng MP4 xuất không khớp"
    );
    Ok(())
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

#[cfg(test)]
mod frame_rate_tests {
    use super::*;

    #[test]
    fn roundoff_after_remux_preserves_frame_rate_but_real_drift_does_not() {
        assert!(compatible_frame_rates(
            Some("62701000/2090033"),
            Some("1924350691/64145016"),
            6270.177234,
        ));
        assert!(compatible_frame_rates(
            Some("30000/1001"),
            Some("60000/2002"),
            600.0
        ));
        assert!(!compatible_frame_rates(
            Some("30/1"),
            Some("30000/1001"),
            180.0
        ));
        assert!(!compatible_frame_rates(Some("30/1"), Some("0/0"), 180.0));
    }

    #[test]
    fn rejects_changed_frame_count_even_when_fps_is_the_same() {
        let probe = |frames| -> Probe {
            serde_json::from_value(serde_json::json!({
                "format": {"duration": "10"},
                "streams": [
                    {"codec_type": "video", "width": 1920, "height": 1080, "avg_frame_rate": "30/1", "nb_frames": frames},
                    {"codec_type": "audio"}
                ]
            })).unwrap()
        };
        assert!(validate_export(&probe("300"), &probe("300")).is_ok());
        assert!(validate_export(&probe("300"), &probe("299")).is_err());
    }
}
