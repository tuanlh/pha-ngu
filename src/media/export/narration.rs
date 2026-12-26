use super::*;
use crate::mix::{self, BORROW_MS, Mark, OVERFLOW_MS, VO_FADE_FRAMES};
use std::io::BufWriter;

impl Runtime {
    /// Fit every Vietnamese line into its slot, set its loudness and write the narration track (mono s16 at
    /// 48 kHz, one file for the whole video). Returns where narration is audible, for the ducking plan.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn render_narration(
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
        let mut final_start = None;
        for (index, line) in lines.iter().enumerate() {
            report.check(
                Some(0.55 * index as f32 / lines.len() as f32),
                "Canh thời gian và cân loudness giọng thuyết minh",
            )?;
            let last = index + 1 == lines.len();
            let source = voice.join(line.audio.as_ref().context("Thiếu tệp giọng")?);
            let seconds = wav_seconds(&source)?;
            if last && index == 0 {
                final_start = advance_closing_cue(line.start_ms, seconds, end_ms, 0, 0.0);
            }
            let begin = if last {
                final_start.unwrap_or(line.start_ms)
            } else {
                line.start_ms
            }
            .saturating_mul(48)
            .max(written)
            .min(frames);
            let start_ms = begin / 48;
            let mut hard_end = frames;
            let mut next = lines.get(index + 1).map_or(end_ms, |line| line.start_ms);
            if index + 2 == lines.len() {
                let tail = &lines[index + 1];
                let tail_source = voice.join(tail.audio.as_ref().context("Thiếu tệp giọng")?);
                final_start = advance_closing_cue(
                    tail.start_ms,
                    wav_seconds(&tail_source)?,
                    end_ms,
                    start_ms,
                    seconds,
                );
                if let Some(reserved_start) = final_start {
                    next = reserved_start;
                    hard_end = reserved_start.saturating_mul(48).min(frames);
                }
            }
            let slot_end = line
                .end_ms
                .saturating_add(650)
                .min(next)
                .min(end_ms)
                .max(start_ms);
            let slot = ((slot_end - start_ms) as f64 / 1000.0).max(0.10);
            // Time may be borrowed from the gap after the line, never past the end of the video.
            let hard_end_ms = if index + 2 == lines.len() {
                final_start.unwrap_or(end_ms)
            } else {
                end_ms
            };
            let borrow = BORROW_MS.min(hard_end_ms.saturating_sub(slot_end)) as f64 / 1000.0;
            let planning_slot =
                closing_slot(seconds, slot, slot_end == hard_end_ms || slot_end == end_ms);
            let fit = mix::plan_fit(seconds, planning_slot, borrow, OVERFLOW_MS as f64 / 1000.0);
            fit_stats.over_soft += usize::from(fit.over_soft);
            if fit.over_hard {
                fit_stats.over_hard += 1;
                fit_stats.over_hard_start_ms.push(line.start_ms);
            }
            fit_stats.tempo_max = fit_stats.tempo_max.max(fit.tempo);
            if last {
                fit_stats.advanced_final_ms = line.start_ms.saturating_sub(start_ms);
            }
            let room = hard_end.saturating_sub(begin);
            let allowed = allowed_samples(fit.max_seconds, room);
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
                fit_stats.truncated_start_ms.push(line.start_ms);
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
}

pub(super) struct Narration {
    pub(super) track: PathBuf,
    pub(super) marks: Vec<Mark>,
    pub(super) fit: FitStats,
}

#[derive(Default, serde::Serialize)]
pub(super) struct FitStats {
    lines: usize,
    over_soft: usize,
    over_hard: usize,
    over_hard_start_ms: Vec<u64>,
    truncated: usize,
    truncated_start_ms: Vec<u64>,
    advanced_final_ms: u64,
    tempo_max: f64,
}

fn allowed_samples(seconds: f64, room: u64) -> usize {
    ((seconds * 48_000.0).round() as u64).min(room) as usize
}

fn wav_seconds(path: &Path) -> Result<f64> {
    let reader = hound::WavReader::open(path)?;
    Ok(reader.duration() as f64 / reader.spec().sample_rate as f64)
}

// FFmpeg's tempo filter operates in blocks. Reserve a little room when a sped-up
// cue reaches the hard end of the movie, while leaving cues which already fit alone.
const TEMPO_HEADROOM_SECONDS: f64 = 0.040;

fn closing_slot(natural: f64, slot: f64, at_video_end: bool) -> f64 {
    if at_video_end && natural > slot {
        (slot - TEMPO_HEADROOM_SECONDS).max(0.100)
    } else {
        slot
    }
}

fn advance_closing_cue(
    start_ms: u64,
    natural: f64,
    end_ms: u64,
    preceding_start_ms: u64,
    preceding_natural: f64,
) -> Option<u64> {
    let needed_at_max_tempo = |seconds: f64| {
        ((seconds / mix::TEMPO_HARD + TEMPO_HEADROOM_SECONDS) * 1000.0).ceil() as u64
    };
    let latest = end_ms.checked_sub(needed_at_max_tempo(natural))?;
    if latest >= start_ms
        || natural * 1000.0 <= end_ms.saturating_sub(start_ms) as f64
        || start_ms - latest > BORROW_MS
        || latest < preceding_start_ms
        || (preceding_natural > 0.0
            && latest - preceding_start_ms < needed_at_max_tempo(preceding_natural))
    {
        return None;
    }
    Some(latest)
}

pub(in crate::media) fn read_wav_f32_direct(path: &Path, limit: usize) -> Result<Option<Vec<f32>>> {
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

#[cfg(test)]
mod tests {
    use super::{advance_closing_cue, allowed_samples, closing_slot};

    #[test]
    fn exact_pcm_durations_keep_the_last_sample_and_respect_the_hard_end() {
        let seconds = 111_360.0 / 48_000.0;
        assert_eq!(allowed_samples(seconds, 200_000), 111_360);
        assert_eq!(allowed_samples(seconds, 100_000), 100_000);
    }

    #[test]
    fn tempo_headroom_applies_only_to_an_overlong_closing_cue() {
        assert_eq!(closing_slot(0.6, 0.7, true), 0.7);
        assert_eq!(closing_slot(0.8, 0.7, false), 0.7);
        assert!((closing_slot(0.8, 0.7, true) - 0.66).abs() < 1e-9);
        assert_eq!(closing_slot(0.2, 0.11, true), 0.1);
    }

    #[test]
    fn advances_last_cue_only_when_both_lines_fit_within_the_video() {
        assert_eq!(
            advance_closing_cue(1900, 0.400, 2000, 1400, 0.400),
            Some(1710)
        );
        assert_eq!(advance_closing_cue(1900, 0.400, 2000, 1500, 0.400), None);
        assert_eq!(advance_closing_cue(1900, 0.070, 2000, 1400, 0.400), None);
        assert_eq!(advance_closing_cue(1900, 0.900, 2000, 0, 0.0), None);
    }
}
