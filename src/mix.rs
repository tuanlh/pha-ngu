//! Final-stage mix: dialogue-aware loudness, ducking envelopes, the FFmpeg filter graph and master gain.
//!
//! The Vietnamese narration is the foreground. Everything else (music and effects, original voice) is a bed that
//! must sit a fixed distance below it while the narration speaks, otherwise the listener has to ride the volume
//! (see `specs/001-dubbing-preview/mix.md`). Loudness is ITU-R BS.1770 K-weighted, summed over channels, so a
//! number here means the same thing as an `ebur128` reading of the mixed file.

use anyhow::{Context, Result, bail, ensure};
use std::{
    fs::File,
    io::{BufReader, BufWriter, Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicBool, AtomicUsize, Ordering},
        mpsc,
    },
    time::Duration,
};

/// Sample rate of every stem and of the narration track.
pub(crate) const RATE: u64 = 48_000;
/// Control signals are written at 2 kHz and resampled by FFmpeg: 24x smaller than audio-rate envelopes.
pub(crate) const ENV_RATE: u64 = 2_000;
const ENV_STEP: u64 = RATE / ENV_RATE;

/// Narration loudness before the master gain, dual mono, K-weighted.
pub(crate) const VO_ANCHOR_LUFS: f64 = -18.0;
/// How much of the original voice's level swing the narration follows (whisper softer, shout firmer).
const VO_CONTEXT_ALPHA: f64 = 0.30;
const VO_OFFSET_MIN_DB: f64 = -3.0;
const VO_OFFSET_MAX_DB: f64 = 2.5;
/// 15 ms fades on both ends of every line remove clicks at the joins.
pub(crate) const VO_FADE_FRAMES: usize = 720;
/// Below this amplitude (about -48 dBFS) a narration sample counts as silence when finding where speech starts.
const SPEECH_FLOOR: f32 = 0.004;

/// The original voice sits this far under the narration (German public broadcasters ask 16 to 23 LU for
/// voice over voice) and is darkened by the 2.2 kHz dip and 5.5 kHz low-pass on top of the cut.
pub(crate) const OV_TARGET_DBR: f64 = 18.0;
pub(crate) const OV_MIN_CUT_DB: f64 = 12.0;
pub(crate) const OV_MAX_CUT_DB: f64 = 34.0;
/// The original actor often goes on a little after the subtitle ends; keep the bed down this long after both
/// voices have finished, before the release starts.
pub(crate) const DUCK_HOLD_FRAMES: u64 = 12_000; // 250 ms
pub(crate) const OV_GAP_MERGE_FRAMES: u64 = 24_000; // 500 ms: a breath is not a reason to bring the original back
pub(crate) const ME_GAP_MERGE_FRAMES: u64 = 144_000; // 3.0 s: bridge conversational pauses so music does not pump
pub(crate) const DUCK_ATTACK_FRAMES: u64 = 3_840; // 80 ms: the whole ramp lands before the first syllable
pub(crate) const ME_ATTACK_FRAMES: u64 = 9_600; // 200 ms: gentle onset for music & effects
pub(crate) const OV_RELEASE_FRAMES: u64 = 21_600; // 450 ms
pub(crate) const ME_RELEASE_FRAMES: u64 = 57_600; // 1.2 s: smooth release avoids audible music pumping

/// Carve only a gentle mid-band vocal pocket (300-4500 Hz) in M&E while keeping bass and treble steady.
const ME_TARGET_DBR: f64 = 8.0;
const ME_MIN_CUT_DB: f64 = 0.0;
const ME_MAX_CUT_DB: f64 = 7.5;
const ME_CUT_FACTOR: f64 = 0.85;
const ME_EDGE_SHARE: f64 = 0.25;
const ME_EDGE_MIN_DB: f64 = 0.0;
const ME_EDGE_MAX_DB: f64 = 2.0;

pub(crate) const MASTER_TARGET_LUFS: f64 = -16.0;
/// Narration alone (BS.1770 gated) is never left under this, even when loud action scenes pull the whole film's
/// average up: this is what keeps the voice audible on a phone speaker.
pub(crate) const DIALOGUE_FLOOR_LUFS: f64 = -18.0;
/// Raising the voice may not take the whole film above this.
pub(crate) const MASTER_CEILING_LUFS: f64 = -14.0;
pub(crate) const MASTER_GAIN_MIN_DB: f64 = -6.0;
pub(crate) const MASTER_GAIN_MAX_DB: f64 = 8.0;
/// -2 dBFS at 4x oversampling; AAC may add a dB, the QC after encoding wants true peak at or below -1 dBTP.
pub(crate) const LIMIT_DEFAULT: f64 = 0.794;
const PEAK_CORRECTION_FACTOR: f64 = 0.89;
const HOT_MASTER_PEAK_DB: f64 = 6.0;
pub(crate) const TRUE_PEAK_MAX_DB: f64 = -1.0;

/// Speed-up above this is audible as rushed Vietnamese tones; borrow time before going faster.
pub(crate) const TEMPO_SOFT: f64 = 1.25;
/// Never faster than this. A line that still does not fit runs into the next gap instead of being cut.
pub(crate) const TEMPO_HARD: f64 = 1.6;
pub(crate) const BORROW_MS: u64 = 400;
pub(crate) const OVERFLOW_MS: u64 = 1_500;

// ---------------------------------------------------------------------------------------------------------
// K-weighting

#[derive(Clone, Copy)]
struct Biquad {
    b: [f64; 3],
    a: [f64; 2],
    z: [f64; 2],
}

impl Biquad {
    fn process(&mut self, x: f64) -> f64 {
        let y = self.b[0] * x + self.z[0];
        self.z[0] = self.b[1] * x - self.a[0] * y + self.z[1];
        self.z[1] = self.b[2] * x - self.a[1] * y;
        y
    }
}

/// ITU-R BS.1770 K-weighting (head-shelf then RLB high-pass) for any sample rate.
#[derive(Clone, Copy)]
pub(crate) struct KWeight([Biquad; 2]);

impl KWeight {
    pub fn new(rate: f64) -> Self {
        let (f0, gain, q) = (
            1_681.974_450_955_533,
            3.999_843_853_973_347,
            0.707_175_236_955_419_6,
        );
        let k = (std::f64::consts::PI * f0 / rate).tan();
        let vh = 10_f64.powf(gain / 20.0);
        let vb = vh.powf(0.499_666_774_154_541_6);
        let a0 = 1.0 + k / q + k * k;
        let shelf = Biquad {
            b: [
                (vh + vb * k / q + k * k) / a0,
                2.0 * (k * k - vh) / a0,
                (vh - vb * k / q + k * k) / a0,
            ],
            a: [2.0 * (k * k - 1.0) / a0, (1.0 - k / q + k * k) / a0],
            z: [0.0; 2],
        };
        let (f0, q) = (38.135_470_876_024_44, 0.500_327_037_323_877_3);
        let k = (std::f64::consts::PI * f0 / rate).tan();
        let a0 = 1.0 + k / q + k * k;
        let high = Biquad {
            b: [1.0, -2.0, 1.0],
            a: [2.0 * (k * k - 1.0) / a0, (1.0 - k / q + k * k) / a0],
            z: [0.0; 2],
        };
        Self([shelf, high])
    }

    pub fn process(&mut self, x: f64) -> f64 {
        let y = self.0[0].process(x);
        self.0[1].process(y)
    }
}

pub(crate) fn lufs(mean_square_sum: f64) -> f64 {
    -0.691 + 10.0 * (mean_square_sum + 1e-12).log10()
}

/// Mean square of K-weighted `samples` with BS.1770-style gating: 100 ms blocks, blocks more than 10 dB under
/// the average are ignored, so the pauses inside a spoken line do not make it look quieter than it sounds.
pub(crate) fn gated_mean_square(samples: &[f32], rate: f64) -> f64 {
    if samples.is_empty() {
        return 0.0;
    }
    let mut filter = KWeight::new(rate);
    let squares: Vec<f64> = samples
        .iter()
        .map(|&s| {
            let y = filter.process(f64::from(s));
            y * y
        })
        .collect();
    let mean = squares.iter().sum::<f64>() / squares.len() as f64;
    let block = (rate * 0.1) as usize;
    if squares.len() < block * 4 || mean <= 0.0 {
        return mean;
    }
    let blocks: Vec<f64> = squares
        .chunks(block)
        .filter(|c| c.len() == block)
        .map(|c| c.iter().sum::<f64>() / block as f64)
        .collect();
    let kept: Vec<f64> = blocks
        .iter()
        .copied()
        .filter(|&b| b >= mean * 0.1)
        .collect();
    if kept.is_empty() {
        mean
    } else {
        kept.iter().sum::<f64>() / kept.len() as f64
    }
}

#[derive(Clone, Copy)]
enum WaveSample {
    Pcm16,
    Pcm24,
    Pcm32,
    Float32,
}

struct WaveStream {
    reader: BufReader<File>,
    channels: usize,
    sample_rate: u32,
    sample: WaveSample,
    scale: f64,
    bytes_per_frame: u64,
    data_offset: u64,
    total_frames: u64,
}

fn open_wave(path: &Path) -> Result<WaveStream> {
    let file = File::open(path).with_context(|| path.display().to_string())?;
    let mut reader = BufReader::new(file);
    let mut header = [0_u8; 12];
    reader
        .read_exact(&mut header)
        .with_context(|| path.display().to_string())?;
    ensure!(
        (&header[0..4] == b"RIFF" || &header[0..4] == b"RF64") && &header[8..12] == b"WAVE",
        "{}: không phải tệp WAVE/RF64 hợp lệ",
        path.display()
    );

    let mut ds64_data_size: Option<u64> = None;
    let mut fmt_parsed: Option<(u16, u16, u32, u16)> = None;
    let mut data_offset: Option<u64> = None;
    let mut data_size: Option<u64> = None;

    loop {
        let mut chunk_hdr = [0_u8; 8];
        if reader.read_exact(&mut chunk_hdr).is_err() {
            break;
        }
        let id = &chunk_hdr[0..4];
        let size = u32::from_le_bytes(chunk_hdr[4..8].try_into().unwrap());
        if id == b"ds64" {
            ensure!(size >= 24, "{}: ds64 quá ngắn", path.display());
            let mut buf = [0_u8; 24];
            reader.read_exact(&mut buf)?;
            let dsize = u64::from_le_bytes(buf[8..16].try_into().unwrap());
            ds64_data_size = Some(dsize);
            let skip = i64::from(size - 24) + i64::from(size & 1);
            if skip > 0 {
                reader.seek(SeekFrom::Current(skip))?;
            }
        } else if id == b"fmt " {
            ensure!(size >= 16, "{}: fmt quá ngắn", path.display());
            let mut buf = vec![0_u8; size as usize];
            reader.read_exact(&mut buf)?;
            let mut audio_format = u16::from_le_bytes(buf[0..2].try_into().unwrap());
            let channels = u16::from_le_bytes(buf[2..4].try_into().unwrap());
            let sample_rate = u32::from_le_bytes(buf[4..8].try_into().unwrap());
            let bits_per_sample = u16::from_le_bytes(buf[14..16].try_into().unwrap());
            if audio_format == 0xFFFE && buf.len() >= 40 {
                audio_format = u16::from_le_bytes(buf[24..26].try_into().unwrap());
            }
            fmt_parsed = Some((audio_format, channels, sample_rate, bits_per_sample));
            if (size & 1) != 0 {
                reader.seek(SeekFrom::Current(1))?;
            }
        } else if id == b"data" {
            data_offset = Some(reader.stream_position()?);
            data_size = Some(if size == u32::MAX {
                ds64_data_size
                    .with_context(|| format!("{}: RF64 thiếu ds64 data_size", path.display()))?
            } else {
                u64::from(size)
            });
            break;
        } else {
            ensure!(
                size != u32::MAX,
                "{}: chunk không phải data có kích thước 0xFFFFFFFF",
                path.display()
            );
            reader.seek(SeekFrom::Current(i64::from(size) + i64::from(size & 1)))?;
        }
    }

    let (audio_format, channels, sample_rate, bits_per_sample) =
        fmt_parsed.with_context(|| format!("{}: thiếu chunk fmt", path.display()))?;
    let data_offset =
        data_offset.with_context(|| format!("{}: thiếu chunk data", path.display()))?;
    let data_size = data_size.unwrap_or(0);
    let (sample, scale) = match (audio_format, bits_per_sample) {
        (1, 16) => (WaveSample::Pcm16, (1_i64 << 15) as f64),
        (1, 24) => (WaveSample::Pcm24, (1_i64 << 23) as f64),
        (1, 32) => (WaveSample::Pcm32, (1_i64 << 31) as f64),
        (3, 32) => (WaveSample::Float32, 1.0),
        _ => bail!(
            "{}: định dạng WAVE không hỗ trợ (format={audio_format}, bits={bits_per_sample})",
            path.display()
        ),
    };
    let channels = usize::from(channels.max(1));
    let bytes_per_sample = usize::from(bits_per_sample / 8);
    let bytes_per_frame = (channels * bytes_per_sample) as u64;
    let total_frames = data_size / bytes_per_frame;
    Ok(WaveStream {
        reader,
        channels,
        sample_rate: sample_rate.max(1),
        sample,
        scale,
        bytes_per_frame,
        data_offset,
        total_frames,
    })
}

fn kweighted_energy_slice(
    path: &Path,
    spans: &[(u64, u64)],
    cancel: Option<&AtomicBool>,
    done: Option<&AtomicUsize>,
    tick: &mut dyn FnMut() -> Result<()>,
) -> Result<Vec<f64>> {
    let mut wave = open_wave(path)?;
    let channels = wave.channels;
    let rate = f64::from(wave.sample_rate);
    let total = wave.total_frames;
    let scale = wave.scale;
    let bytes_per_sample = match wave.sample {
        WaveSample::Pcm16 => 2,
        WaveSample::Pcm24 => 3,
        WaveSample::Pcm32 | WaveSample::Float32 => 4,
    };
    let to_stem = |frame: u64| ((frame as f64) * rate / RATE as f64) as u64;
    let run_in = (rate * 0.4) as u64;
    let chunk_frames = 16_384_usize;
    let mut buf = vec![0_u8; chunk_frames * wave.bytes_per_frame as usize];
    let mut out = Vec::with_capacity(spans.len());

    for &(start, end) in spans {
        if cancel.is_some_and(|c| c.load(Ordering::Acquire)) {
            bail!("Đã yêu cầu tạm dừng");
        }
        let (from, to) = (to_stem(start).min(total), to_stem(end).min(total));
        if to <= from {
            out.push(0.0);
            if let Some(done) = done {
                done.fetch_add(1, Ordering::Relaxed);
            }
            continue;
        }
        let warm = from.saturating_sub(run_in);
        wave.reader.seek(SeekFrom::Start(
            wave.data_offset + warm * wave.bytes_per_frame,
        ))?;
        let mut filters = vec![KWeight::new(rate); channels];
        let mut sum = 0.0_f64;
        let mut frame = warm;
        let mut ticks = 0_u32;

        while frame < to {
            let need_frames = usize::try_from(to - frame)
                .unwrap_or(chunk_frames)
                .min(chunk_frames);
            let need_bytes = need_frames * wave.bytes_per_frame as usize;
            let slice = &mut buf[..need_bytes];
            if wave.reader.read_exact(slice).is_err() {
                break;
            }
            for frame_bytes in slice.chunks_exact(wave.bytes_per_frame as usize) {
                for (ch, sbytes) in frame_bytes.chunks_exact(bytes_per_sample).enumerate() {
                    let raw = match wave.sample {
                        WaveSample::Pcm16 => {
                            f64::from(i16::from_le_bytes(sbytes.try_into().unwrap()))
                        }
                        WaveSample::Pcm24 => {
                            let v = i32::from(sbytes[0])
                                | (i32::from(sbytes[1]) << 8)
                                | (i32::from(sbytes[2]) << 16);
                            f64::from((v << 8) >> 8)
                        }
                        WaveSample::Pcm32 => {
                            f64::from(i32::from_le_bytes(sbytes.try_into().unwrap()))
                        }
                        WaveSample::Float32 => {
                            f64::from(f32::from_le_bytes(sbytes.try_into().unwrap()))
                        }
                    };
                    let y = filters[ch].process(raw / scale);
                    if frame >= from {
                        sum += y * y;
                    }
                    ticks += 1;
                    if ticks >= 1 << 20 {
                        ticks = 0;
                        if cancel.is_some_and(|c| c.load(Ordering::Acquire)) {
                            bail!("Đã yêu cầu tạm dừng");
                        }
                        tick()?;
                    }
                }
                frame += 1;
            }
        }
        out.push(sum / (to - from) as f64);
        if let Some(done) = done {
            done.fetch_add(1, Ordering::Relaxed);
        }
    }
    Ok(out)
}

/// K-weighted mean-square energy, summed over channels, of each `[start, end)` interval given in 48 kHz frames.
/// Reads only the intervals (with a short filter run-in), so a three-hour stem costs a fraction of a full read.
pub(crate) fn kweighted_energy(
    path: &Path,
    spans: &[(u64, u64)],
    tick: &mut dyn FnMut() -> Result<()>,
) -> Result<Vec<f64>> {
    let workers = std::thread::available_parallelism()
        .map(usize::from)
        .unwrap_or(1)
        .clamp(1, PARALLEL_MAX_WORKERS);
    if spans.len() < 64 || workers <= 1 {
        return kweighted_energy_slice(path, spans, None, None, tick);
    }

    let chunk_size = spans.len().div_ceil(workers);
    let slices: Vec<&[(u64, u64)]> = spans.chunks(chunk_size).collect();
    let count = slices.len();
    let cancel = AtomicBool::new(false);
    let done = AtomicUsize::new(0);
    let (tx, rx) = mpsc::channel::<(usize, Result<Vec<f64>>)>();
    let mut parts: Vec<Option<Vec<f64>>> = vec![None; count];
    let mut first_error: Option<anyhow::Error> = None;

    let scope_res: Result<()> = std::thread::scope(|scope| {
        for (idx, slice) in slices.into_iter().enumerate() {
            let tx = tx.clone();
            let cancel = &cancel;
            let done = &done;
            scope.spawn(move || {
                let mut noop = || Ok(());
                let res = kweighted_energy_slice(path, slice, Some(cancel), Some(done), &mut noop);
                let _ = tx.send((idx, res));
            });
        }
        drop(tx);

        let mut completed = 0_usize;
        while completed < count {
            match rx.recv_timeout(Duration::from_millis(100)) {
                Ok((idx, Ok(vals))) => {
                    parts[idx] = Some(vals);
                    completed += 1;
                }
                Ok((_, Err(err))) => {
                    completed += 1;
                    if first_error.is_none() {
                        first_error = Some(err);
                    }
                    cancel.store(true, Ordering::Release);
                }
                Err(mpsc::RecvTimeoutError::Timeout) => {
                    if let Err(err) = tick() {
                        cancel.store(true, Ordering::Release);
                        return Err(err);
                    }
                }
                Err(mpsc::RecvTimeoutError::Disconnected) => break,
            }
        }
        Ok(())
    });

    scope_res?;
    if let Some(err) = first_error {
        return Err(err);
    }
    let mut out = Vec::with_capacity(spans.len());
    for part in parts {
        out.extend(part.context("Thiếu kết quả đo độ lớn song song")?);
    }
    Ok(out)
}

// ---------------------------------------------------------------------------------------------------------
// Narration loudness and fit

/// Narration gain in dB so the line lands at the anchor, nudged by how loud the original actor was relative to
/// the film's typical dialogue. `own_lufs` is the line's dual-mono loudness before gain.
pub(crate) fn narration_gain_db(
    own_lufs: f64,
    original_lufs: Option<f64>,
    median_lufs: f64,
) -> f64 {
    let offset = original_lufs
        .map(|l| (VO_CONTEXT_ALPHA * (l - median_lufs)).clamp(VO_OFFSET_MIN_DB, VO_OFFSET_MAX_DB))
        .unwrap_or(0.0);
    (VO_ANCHOR_LUFS + offset - own_lufs).clamp(-30.0, 30.0)
}

/// Median loudness of the original dialogue over the lines that have a usable reading.
pub(crate) fn median_loudness(values: &[Option<f64>]) -> f64 {
    let mut usable: Vec<f64> = values.iter().flatten().copied().collect();
    if usable.is_empty() {
        return -30.0;
    }
    usable.sort_by(|a, b| a.total_cmp(b));
    usable[usable.len() / 2]
}

/// First and last audible sample of a line, so ducking follows the speech and not the silence around it.
pub(crate) fn speech_extent(samples: &[f32]) -> Option<(usize, usize)> {
    let first = samples.iter().position(|s| s.abs() > SPEECH_FLOOR)?;
    let last = samples.iter().rposition(|s| s.abs() > SPEECH_FLOOR)?;
    Some((first, last + 1))
}

/// How a line of `natural` seconds is fitted into `slot` seconds with `borrow` seconds that may be taken from
/// the gap after it. Returns the speed-up and the longest the line may play (`max_seconds`, a hard cap beyond which the line is truncated).
pub(crate) struct Fit {
    pub tempo: f64,
    pub max_seconds: f64,
    pub over_soft: bool,
    pub over_hard: bool,
}

pub(crate) fn plan_fit(natural: f64, slot: f64, borrow: f64, overflow: f64) -> Fit {
    let fits = natural / slot;
    if fits <= TEMPO_SOFT {
        return Fit {
            tempo: fits.max(1.0),
            max_seconds: slot.max(natural),
            over_soft: false,
            over_hard: false,
        };
    }
    let widest = slot + borrow;
    let wanted = natural / widest;
    let tempo = wanted.clamp(TEMPO_SOFT, TEMPO_HARD);
    Fit {
        tempo,
        max_seconds: widest + overflow,
        over_soft: true,
        over_hard: wanted > TEMPO_HARD,
    }
}

// ---------------------------------------------------------------------------------------------------------
// Ducking plan

/// Where narration is audible: `[start, end)` in 48 kHz frames and the K-weighted energy it carries.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Mark {
    pub start: u64,
    pub end: u64,
    pub energy: f64,
}

/// Join marks closer than `gap` frames into spans; `energy` adds up.
pub(crate) fn merge_marks(marks: &[Mark], gap: u64, total_frames: u64) -> Vec<Mark> {
    let mut merged: Vec<Mark> = Vec::new();
    for mark in marks {
        let (start, end) = (mark.start.min(total_frames), mark.end.min(total_frames));
        if end <= start {
            continue;
        }
        if let Some(last) = merged.last_mut()
            && start <= last.end.saturating_add(gap)
        {
            last.end = last.end.max(end);
            last.energy += mark.energy;
            continue;
        }
        merged.push(Mark {
            start,
            end,
            energy: mark.energy,
        });
    }
    merged
}

/// A stretch of the timeline and the linear gain an envelope reaches inside it.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Level {
    pub start: u64,
    pub end: u64,
    pub value: f32,
}

/// dB the 300-4500 Hz band of the music and effects is cut for a stretch where narration has `vo_lufs` and the
/// music `me_lufs`, and the dB the low and high bands are cut. The cut is never zero: even a quiet bed gets out
/// of the voice's way, and never so deep that the film loses its music.
pub(crate) fn music_cut_db(vo_lufs: f64, me_lufs: f64) -> (f64, f64) {
    let needed = me_lufs - (vo_lufs - ME_TARGET_DBR);
    let mid = (needed * ME_CUT_FACTOR).clamp(ME_MIN_CUT_DB, ME_MAX_CUT_DB);
    let edge = (mid * ME_EDGE_SHARE).clamp(ME_EDGE_MIN_DB, ME_EDGE_MAX_DB);
    (mid, edge)
}

/// dB the original voice is cut for a stretch where the narration has `vo_lufs` and the original `ov_lufs`.
pub(crate) fn original_cut_db(vo_lufs: f64, ov_lufs: f64) -> f64 {
    (ov_lufs - (vo_lufs - OV_TARGET_DBR)).clamp(OV_MIN_CUT_DB, OV_MAX_CUT_DB)
}

pub(crate) fn db_to_gain(db: f64) -> f32 {
    10_f64.powf(db / 20.0) as f32
}

/// Raised-cosine activation of one span: 0 before the attack, 1 inside, 0 after the release.
fn activation(frame: u64, start: u64, end: u64, attack: u64, release: u64) -> f32 {
    let from = start.saturating_sub(attack);
    if frame < from || frame >= end.saturating_add(release) {
        0.0
    } else if frame < start {
        let t = (frame - from) as f32 / (start - from).max(1) as f32;
        0.5 * (1.0 - (std::f32::consts::PI * t).cos())
    } else if frame < end {
        1.0
    } else {
        let t = (frame - end) as f32 / release.max(1) as f32;
        0.5 * (1.0 + (std::f32::consts::PI * t).cos())
    }
}

/// Envelope value at `frame` (48 kHz): `outside` away from every span, `Level::value` inside, raised-cosine ramps
/// between. Overlapping ramps keep the deeper duck (`lower`) or the higher bed level.
pub(crate) fn envelope_at(
    frame: u64,
    levels: &[Level],
    cursor: &mut usize,
    outside: f32,
    lower: bool,
    attack: u64,
    release: u64,
) -> f32 {
    while *cursor < levels.len() && frame >= levels[*cursor].end.saturating_add(release) {
        *cursor += 1;
    }
    let mut value = outside;
    for level in &levels[*cursor..] {
        if level.start.saturating_sub(attack) > frame {
            break;
        }
        let a = activation(frame, level.start, level.end, attack, release);
        let candidate = outside + (level.value - outside) * a;
        value = if lower {
            value.min(candidate)
        } else {
            value.max(candidate)
        };
    }
    value
}

/// How an envelope behaves away from and inside its spans.
#[derive(Clone, Copy)]
pub(crate) struct Shape {
    /// Value away from every span.
    pub outside: f32,
    /// A duck (value goes down inside) keeps the lowest of overlapping ramps; a bed keeps the highest.
    pub lower: bool,
    pub attack: u64,
    pub release: u64,
}

/// Write a control signal as mono f32 at `ENV_RATE`, one extra second long so it never ends before the audio.
pub(crate) fn write_envelope(
    path: &Path,
    total_frames: u64,
    levels: &[Level],
    shape: Shape,
    tick: &mut dyn FnMut() -> Result<()>,
) -> Result<()> {
    let mut writer = BufWriter::new(File::create(path)?);
    let count = total_frames / ENV_STEP + ENV_RATE;
    let mut cursor = 0;
    let mut buf = Vec::with_capacity(16_384);
    for i in 0..count {
        if i % 65_536 == 0 {
            tick()?;
        }
        let v = envelope_at(
            i * ENV_STEP,
            levels,
            &mut cursor,
            shape.outside,
            shape.lower,
            shape.attack,
            shape.release,
        );
        buf.extend_from_slice(&v.to_le_bytes());
        if buf.len() >= 16_384 {
            writer.write_all(&buf)?;
            buf.clear();
        }
    }
    writer.write_all(&buf)?;
    writer.flush()?;
    Ok(())
}

// ---------------------------------------------------------------------------------------------------------
// Filter graph

/// Input numbers of the stems in the FFmpeg command line.
#[derive(Clone, Copy)]
pub(crate) struct Inputs {
    pub backing: usize,
    pub vocals: usize,
    pub narration: usize,
    pub ov_open: usize,
    pub ov_bed: usize,
    pub me_mid: usize,
    pub me_edge: usize,
}

impl Inputs {
    pub fn from(first: usize) -> Self {
        Self {
            backing: first,
            vocals: first + 1,
            narration: first + 2,
            ov_open: first + 3,
            ov_bed: first + 4,
            me_mid: first + 5,
            me_edge: first + 6,
        }
    }
}

/// The part of the graph shared by the measuring pass, the encode and the diagnostic render. Leaves `[bed]`
/// (music, effects, original voice) and `[vo]` (narration after its vocal chain), both stereo 48 kHz.
pub(crate) fn stems_graph(i: Inputs) -> String {
    let env =
        |n: usize, label: &str| format!("[{n}:a]aresample=48000,pan=stereo|c0=c0|c1=c0[{label}];");
    let mut g = String::new();
    // Music and effects: protective compressor as before, then three bands so the voice's band gets the deep cut.
    g += &format!(
        "[{}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,acompressor=threshold=0.316:ratio=1.6:attack=25:release=220:knee=4:makeup=1,acrossover=split=300 4500:order=4th[me_lo][me_mid][me_hi];",
        i.backing
    );
    g += &env(i.me_mid, "e_mid");
    g += &format!(
        "[{}:a]aresample=48000,pan=stereo|c0=c0|c1=c0,asplit=2[e_edge_lo][e_edge_hi];",
        i.me_edge
    );
    g += "[me_lo][e_edge_lo]amultiply[me_lo_d];[me_mid][e_mid]amultiply[me_mid_d];[me_hi][e_edge_hi]amultiply[me_hi_d];";
    g += "[me_lo_d][me_mid_d][me_hi_d]amix=inputs=3:duration=longest:normalize=0[me];";
    // Original voice: open outside narration, a darker bed (cut set per span, see `original_cut_db`) under it, cross-faded by two envelopes.
    g += &format!(
        "[{}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asplit=2[ov_a][ov_b];",
        i.vocals
    );
    g += &env(i.ov_open, "e_open");
    g += &env(i.ov_bed, "e_bed");
    g += "[ov_a][e_open]amultiply[ov_open_w];[ov_b]equalizer=f=2200:t=q:w=1.0:g=-5,lowpass=f=5500[ov_dark];[ov_dark][e_bed]amultiply[ov_bed_w];";
    g += "[ov_open_w][ov_bed_w]amix=inputs=2:duration=longest:normalize=0[ov];";
    g += "[me][ov]amix=inputs=2:duration=longest:normalize=0[bed];";
    g += &vo_chain(i.narration);
    g
}

/// Narration: mono to both channels at full level (FFmpeg's own upmix would take 3 dB off), then a light broadcast
/// vocal chain: rumble filter, less boxiness, a little presence, even out the peaks. Leaves `[vo]`.
pub(crate) fn vo_chain(input: usize) -> String {
    format!(
        "[{input}:a]aformat=sample_fmts=fltp,pan=stereo|c0=c0|c1=c0,highpass=f=85:poles=2,equalizer=f=250:t=q:w=1.2:g=-1.5,equalizer=f=3200:t=q:w=1.0:g=1.5,acompressor=threshold=0.2:ratio=2.5:attack=10:release=150:knee=4:makeup=1[vo];"
    )
}

/// Loudness of the narration alone as the listener will hear it (after the vocal chain, before the master gain).
pub(crate) fn narration_measure_graph(input: usize) -> String {
    vo_chain(input) + "[vo]ebur128=peak=true:framelog=quiet[out]"
}

/// Measuring pass: the whole mix through `ebur128`, nothing written.
pub(crate) fn measure_graph(i: Inputs) -> String {
    stems_graph(i)
        + "[bed][vo]amix=inputs=2:duration=longest:normalize=0,ebur128=peak=true:framelog=quiet[out]"
}

/// Encode graph: master gain, then a true-peak limiter run at 4x oversampling, padded to the video length.
pub(crate) fn master_graph(i: Inputs, gain_db: f64, limit: f64) -> String {
    stems_graph(i)
        + &format!(
            "[bed][vo]amix=inputs=2:duration=longest:normalize=0,volume={gain_db:.3}dB,aresample=192000,alimiter=limit={limit:.4}:attack=5:release=50:asc=1:asc_level=0.5:level=0:latency=1,aresample=48000,apad[mix]"
        )
}

/// Diagnostic render: bed and narration as two separate files with the master gain applied, no limiter.
pub(crate) fn diagnostic_graph(i: Inputs, gain_db: f64) -> String {
    stems_graph(i) + &format!("[bed]volume={gain_db:.3}dB[bed_o];[vo]volume={gain_db:.3}dB[vo_o]")
}

pub(crate) const PARALLEL_MIN_SECONDS: u64 = 120;
pub(crate) const PARALLEL_MIN_CHUNK_SECONDS: u64 = 60;
pub(crate) const PARALLEL_MAX_WORKERS: usize = 8;
pub(crate) const PREROLL_SECONDS: u64 = 2;
/// 16 s at 48 kHz = 768,000 samples = 750 * 1024 (exact AAC frame multiple, integer 44.1 kHz & 2 kHz boundary).
pub(crate) const CHUNK_ALIGN_SECONDS: u64 = 16;
pub(crate) const AAC_FRAME_SAMPLES: u64 = 1_024;
pub(crate) const AAC_PREROLL_FRAMES: usize = 2;
pub(crate) const AAC_TAIL_SAMPLES: u64 = 1_024;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct MixChunk {
    pub index: usize,
    pub start_sec: u64,
    pub read_start_sec: u64,
    pub trim_start_samples: u64,
    pub frames: u64,
}

/// Split a long timeline into 16-second-aligned chunks with a short preroll so each parallel worker warms up
/// its filter states before the trimmed chunk boundary, every non-last chunk is an exact AAC-frame multiple,
/// and all chunk frame counts sum exactly to `frames`.
pub(crate) fn plan_chunks(frames: u64, max_workers: usize) -> Vec<MixChunk> {
    let total_whole_secs = frames / RATE;
    if total_whole_secs < PARALLEL_MIN_SECONDS || max_workers <= 1 {
        return Vec::new();
    }
    let count = max_workers
        .clamp(1, PARALLEL_MAX_WORKERS)
        .min((total_whole_secs / PARALLEL_MIN_CHUNK_SECONDS) as usize);
    if count <= 1 {
        return Vec::new();
    }
    let starts: Vec<u64> = (0..count)
        .map(|i| {
            if i == 0 {
                0
            } else {
                (((total_whole_secs * i as u64) / count as u64) / CHUNK_ALIGN_SECONDS)
                    * CHUNK_ALIGN_SECONDS
            }
        })
        .collect();
    let mut chunks = Vec::with_capacity(count);
    for i in 0..count {
        let start_sec = starts[i];
        let end_frames = if i + 1 == count {
            frames
        } else {
            starts[i + 1] * RATE
        };
        let start_frames = start_sec * RATE;
        let preroll_sec = if i == 0 {
            0
        } else {
            PREROLL_SECONDS.min(start_sec)
        };
        chunks.push(MixChunk {
            index: i,
            start_sec,
            read_start_sec: start_sec - preroll_sec,
            trim_start_samples: preroll_sec * RATE,
            frames: end_frames - start_frames,
        });
    }
    chunks
}

pub(crate) const LIMITER_PREROLL_SAMPLES: u64 = 24_000;

pub(crate) fn chunk_premix_graph(i: Inputs, trim_start_samples: u64, frames: u64) -> String {
    let end_sample = trim_start_samples + frames;
    stems_graph(i)
        + &format!(
            "[vo]asplit=2[vo_m][vo_s];[bed][vo_m]amix=inputs=2:duration=longest:normalize=0,apad,atrim=start_sample={trim_start_samples}:end_sample={end_sample},asetpts=PTS-STARTPTS[out];[vo_s]pan=mono|c0=c0,apad,atrim=start_sample={trim_start_samples}:end_sample={end_sample},asetpts=PTS-STARTPTS[vo_out]"
        )
}

fn concat_inputs(first: usize, count: usize) -> String {
    let mut g = String::new();
    for idx in first..first + count {
        g += &format!("[{idx}:a]");
    }
    g
}

pub(crate) fn chunks_measure_graph(first: usize, count: usize) -> String {
    format!(
        "{}concat=n={count}:v=0:a=1,ebur128=peak=true:framelog=quiet[out]",
        concat_inputs(first, count)
    )
}

pub(crate) fn chunks_vo_measure_graph(first: usize, count: usize) -> String {
    format!(
        "{}concat=n={count}:v=0:a=1,pan=stereo|c0=c0|c1=c0,ebur128=peak=true:framelog=quiet[out]",
        concat_inputs(first, count)
    )
}

pub(crate) fn chunk_limit_aac_graph(
    has_preroll: bool,
    has_tail: bool,
    gain_db: f64,
    limit: f64,
    frames: u64,
) -> String {
    let aac_preroll = u64::try_from(AAC_PREROLL_FRAMES).unwrap_or(2) * AAC_FRAME_SAMPLES;
    let (prefix, start, end) = match (has_preroll, has_tail) {
        (false, true) => (
            format!(
                "[1:a]atrim=end_sample={AAC_TAIL_SAMPLES},asetpts=PTS-STARTPTS[tail];[0:a][tail]concat=n=2:v=0:a=1,"
            ),
            0,
            frames + AAC_TAIL_SAMPLES,
        ),
        (true, true) => (
            format!(
                "[2:a]atrim=end_sample={AAC_TAIL_SAMPLES},asetpts=PTS-STARTPTS[tail];[0:a][1:a][tail]concat=n=3:v=0:a=1,"
            ),
            LIMITER_PREROLL_SAMPLES - aac_preroll,
            LIMITER_PREROLL_SAMPLES + frames + AAC_TAIL_SAMPLES,
        ),
        (true, false) => (
            "[0:a][1:a]concat=n=2:v=0:a=1,".to_owned(),
            LIMITER_PREROLL_SAMPLES - aac_preroll,
            LIMITER_PREROLL_SAMPLES + frames,
        ),
        (false, false) => ("[0:a]".to_owned(), 0, frames),
    };
    format!(
        "{prefix}volume={gain_db:.3}dB,aresample=192000,alimiter=limit={limit:.4}:attack=5:release=50:asc=1:asc_level=0.5:level=0:latency=1,aresample=48000,apad,atrim=start_sample={start}:end_sample={end},asetpts=PTS-STARTPTS[out]"
    )
}

fn parse_adts_frames(data: &[u8]) -> Result<Vec<&[u8]>> {
    let mut frames = Vec::new();
    let mut pos = 0_usize;
    while pos + 7 <= data.len() {
        ensure!(
            data[pos] == 0xFF && (data[pos + 1] & 0xF0) == 0xF0,
            "Lỗi đồng bộ khung ADTS tại byte {pos}"
        );
        let flen = ((usize::from(data[pos + 3]) & 0x03) << 11)
            | (usize::from(data[pos + 4]) << 3)
            | ((usize::from(data[pos + 5]) & 0xE0) >> 5);
        ensure!(
            flen >= 7 && pos + flen <= data.len(),
            "Độ dài khung ADTS không hợp lệ ({flen}) tại byte {pos}"
        );
        frames.push(&data[pos..pos + flen]);
        pos += flen;
    }
    ensure!(pos == data.len(), "Dư byte ở cuối luồng ADTS");
    Ok(frames)
}

pub(crate) fn stitch_adts_chunks(
    chunk_aac_paths: &[PathBuf],
    chunks: &[MixChunk],
    output: &Path,
) -> Result<()> {
    ensure!(
        !chunks.is_empty() && chunk_aac_paths.len() == chunks.len(),
        "Số đoạn AAC không khớp kế hoạch chia đoạn"
    );
    let mut writer = BufWriter::new(File::create(output)?);
    let skip_frames = 1 + AAC_PREROLL_FRAMES;
    for (k, (path, chunk)) in chunk_aac_paths.iter().zip(chunks).enumerate() {
        let bytes = std::fs::read(path).with_context(|| path.display().to_string())?;
        let frames = parse_adts_frames(&bytes)?;
        let is_first = k == 0;
        let is_last = k + 1 == chunks.len();
        let slice = if is_first {
            let keep = 1 + (chunk.frames / AAC_FRAME_SAMPLES) as usize;
            ensure!(
                frames.len() >= keep,
                "Đoạn AAC đầu thiếu khung ({} < {keep})",
                frames.len()
            );
            &frames[..keep]
        } else if !is_last {
            let payload = (chunk.frames / AAC_FRAME_SAMPLES) as usize;
            ensure!(
                frames.len() >= skip_frames + payload,
                "Đoạn AAC giữa [{k}] thiếu khung ({} < {})",
                frames.len(),
                skip_frames + payload
            );
            &frames[skip_frames..skip_frames + payload]
        } else {
            ensure!(
                frames.len() > skip_frames,
                "Đoạn AAC cuối [{k}] thiếu khung ({} <= {skip_frames})",
                frames.len()
            );
            &frames[skip_frames..]
        };
        for frame in slice {
            writer.write_all(frame)?;
        }
    }
    writer.flush()?;
    Ok(())
}

// ---------------------------------------------------------------------------------------------------------
// Measurements

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Loudness {
    pub integrated: f64,
    pub true_peak: f64,
}

/// Read the last `ebur128` summary out of an FFmpeg log (`I:` and the `Peak:` under "True peak:").
pub(crate) fn parse_loudness(log: &str) -> Option<Loudness> {
    let summary = &log[log.rfind("Integrated loudness:")?..];
    let value = |key: &str, from: &str| -> Option<f64> {
        let part = &summary[summary.find(from)?..];
        let line = part.lines().find(|l| l.trim_start().starts_with(key))?;
        line.split_whitespace().nth(1)?.parse().ok()
    };
    Some(Loudness {
        integrated: value("I:", "Integrated loudness:")?,
        true_peak: value("Peak:", "True peak:")?,
    })
}

/// Last 128 KiB of a log file, enough to hold the summary of a run that just finished.
pub(crate) fn log_tail(path: &Path) -> Result<String> {
    let mut file = File::open(path)?;
    let length = file.metadata()?.len();
    file.seek(SeekFrom::Start(length.saturating_sub(131_072)))?;
    let mut bytes = Vec::new();
    file.read_to_end(&mut bytes)?;
    Ok(String::from_utf8_lossy(&bytes).into_owned())
}

/// Master gain: bring the whole mix to the target, but never leave the narration under the dialogue floor unless
/// that would push the whole film over the ceiling. Held to a range that cannot turn a quiet bed into noise.
pub(crate) fn master_gain_db(mix_lufs: f64, narration_lufs: f64) -> f64 {
    if mix_lufs <= -60.0 {
        return 0.0;
    }
    let by_film = MASTER_TARGET_LUFS - mix_lufs;
    let by_voice = if narration_lufs > -60.0 {
        DIALOGUE_FLOOR_LUFS - narration_lufs
    } else {
        by_film
    };
    by_film
        .max(by_voice)
        .min(MASTER_CEILING_LUFS - mix_lufs)
        .clamp(MASTER_GAIN_MIN_DB, MASTER_GAIN_MAX_DB)
}

pub(crate) fn initial_master_limit(raw_peak_db: f64, gain_db: f64) -> f64 {
    // For very hot mixes, start with the existing AAC peak correction margin.
    if raw_peak_db + gain_db >= HOT_MASTER_PEAK_DB {
        LIMIT_DEFAULT * PEAK_CORRECTION_FACTOR
    } else {
        LIMIT_DEFAULT
    }
}

/// What to change after an encode that missed the targets, or `None` when it passed or cannot be improved:
/// true peak over the limit lowers the limiter ceiling; a film outside the band is moved just inside it.
pub(crate) fn correction(gain_db: f64, limit: f64, result: Loudness) -> Option<(f64, f64)> {
    let (low, high) = (MASTER_TARGET_LUFS - 2.5, MASTER_CEILING_LUFS);
    let loud_off = if result.integrated > high {
        high - 0.5 - result.integrated
    } else if result.integrated < low {
        low + 0.5 - result.integrated
    } else {
        0.0
    };
    let peak_over = result.true_peak > TRUE_PEAK_MAX_DB;
    let new_limit = if peak_over {
        limit * PEAK_CORRECTION_FACTOR
    } else {
        limit
    };
    let new_gain = (gain_db + loud_off).clamp(MASTER_GAIN_MIN_DB, MASTER_GAIN_MAX_DB);
    ((new_gain - gain_db).abs() > 0.2 || (new_limit - limit).abs() > 1e-6)
        .then_some((new_gain, new_limit))
}

pub(crate) fn ensure_finite(value: f64, what: &str) -> Result<f64> {
    ensure!(value.is_finite(), "Giá trị đo {what} không hợp lệ");
    Ok(value)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sine(frequency: f64, seconds: f64, amplitude: f64) -> Vec<f32> {
        (0..(seconds * RATE as f64) as usize)
            .map(|n| {
                (amplitude
                    * (2.0 * std::f64::consts::PI * frequency * n as f64 / RATE as f64).sin())
                    as f32
            })
            .collect()
    }

    #[test]
    fn k_weighting_reads_a_full_scale_1khz_sine_at_minus_3_lufs() {
        // BS.1770: a 0 dBFS 997 Hz sine on one channel reads -3.01 LUFS.
        let reading = lufs(gated_mean_square(&sine(997.0, 3.0, 1.0), RATE as f64));
        assert!((reading + 3.01).abs() < 0.15, "got {reading}");
    }

    #[test]
    fn k_weighting_works_at_other_sample_rates() {
        let at = |rate: f64| {
            let samples: Vec<f32> = (0..(rate * 3.0) as usize)
                .map(|n| (2.0 * std::f64::consts::PI * 997.0 * n as f64 / rate).sin() as f32)
                .collect();
            lufs(gated_mean_square(&samples, rate))
        };
        assert!((at(44_100.0) - at(48_000.0)).abs() < 0.1);
    }

    #[test]
    fn gating_ignores_pauses_inside_a_line() {
        let mut speech = sine(500.0, 1.0, 0.3);
        speech.extend(vec![0.0; RATE as usize]);
        speech.extend(sine(500.0, 1.0, 0.3));
        let gated = lufs(gated_mean_square(&speech, RATE as f64));
        let solid = lufs(gated_mean_square(&sine(500.0, 1.0, 0.3), RATE as f64));
        assert!(
            (gated - solid).abs() < 0.5,
            "gated {gated} vs solid {solid}"
        );
    }

    #[test]
    fn narration_follows_the_original_actor_within_limits() {
        let own = -24.0;
        let flat = narration_gain_db(own, None, -20.0);
        assert!((flat - (VO_ANCHOR_LUFS - own)).abs() < 1e-9);
        let shout = narration_gain_db(own, Some(-8.0), -20.0) - flat;
        let whisper = narration_gain_db(own, Some(-40.0), -20.0) - flat;
        assert!((shout - VO_OFFSET_MAX_DB).abs() < 1e-9, "shout {shout}");
        assert!(
            (whisper - VO_OFFSET_MIN_DB).abs() < 1e-9,
            "whisper {whisper}"
        );
        let normal = narration_gain_db(own, Some(-20.0), -20.0) - flat;
        assert!(normal.abs() < 1e-9);
    }

    #[test]
    fn median_skips_lines_without_a_reading() {
        assert_eq!(
            median_loudness(&[Some(-20.0), None, Some(-10.0), Some(-30.0)]),
            -20.0
        );
        assert_eq!(median_loudness(&[None]), -30.0);
    }

    #[test]
    fn finds_where_speech_starts_and_stops() {
        let mut line = vec![0.0_f32; 1_000];
        line.extend(vec![0.2; 500]);
        line.extend(vec![0.0; 700]);
        assert_eq!(speech_extent(&line), Some((1_000, 1_500)));
        assert_eq!(speech_extent(&[0.0; 10]), None);
    }

    #[test]
    fn lines_that_fit_are_not_sped_up_and_tight_ones_borrow_before_rushing() {
        let fits = plan_fit(1.0, 2.0, 0.4, 0.8);
        assert_eq!(fits.tempo, 1.0);
        assert!(!fits.over_soft);
        // 2.0 s of speech in a 1.7 s slot: 1.18x, still natural.
        let mild = plan_fit(2.0, 1.7, 0.4, 0.8);
        assert!((mild.tempo - 2.0 / 1.7).abs() < 1e-9 && !mild.over_soft);
        // 2.5 s in 1.7 s needs 1.47x alone, but with 0.4 s borrowed 1.19x, so it is held at the soft ceiling.
        let borrowed = plan_fit(2.5, 1.7, 0.4, 0.8);
        assert!((borrowed.tempo - TEMPO_SOFT).abs() < 1e-9);
        assert!(borrowed.over_soft && !borrowed.over_hard);
        assert!(2.5 / borrowed.tempo <= borrowed.max_seconds);
    }

    #[test]
    fn a_line_that_cannot_fit_is_capped_not_quadrupled() {
        let hopeless = plan_fit(4.0, 1.0, 0.4, OVERFLOW_MS as f64 / 1000.0);
        assert_eq!(hopeless.tempo, TEMPO_HARD);
        assert!(hopeless.over_hard);
        // 4 s / 1.6 = 2.5 s plays, 1.5 s past the slot: inside borrow plus overflow, so nothing is cut.
        assert!(4.0 / hopeless.tempo <= hopeless.max_seconds);
    }

    #[test]
    fn merging_joins_short_gaps_and_adds_energy() {
        let marks = [
            Mark {
                start: 48_000,
                end: 96_000,
                energy: 2.0,
            },
            Mark {
                start: 103_200,
                end: 144_000,
                energy: 3.0,
            },
            Mark {
                start: 300_000,
                end: 310_000,
                energy: 1.0,
            },
        ];
        let merged = merge_marks(&marks, OV_GAP_MERGE_FRAMES, 400_000);
        assert_eq!(
            merged,
            vec![
                Mark {
                    start: 48_000,
                    end: 144_000,
                    energy: 5.0
                },
                Mark {
                    start: 300_000,
                    end: 310_000,
                    energy: 1.0
                }
            ]
        );
        // A 1 s gap keeps the music ducked but is long enough to bring the original voice back.
        let wide = merge_marks(&marks[..2], ME_GAP_MERGE_FRAMES, 400_000);
        assert_eq!(wide.len(), 1);
        let apart = [
            Mark {
                start: 0,
                end: 10_000,
                energy: 1.0,
            },
            Mark {
                start: 50_000,
                end: 60_000,
                energy: 1.0,
            },
        ];
        assert_eq!(merge_marks(&apart, OV_GAP_MERGE_FRAMES, 100_000).len(), 2);
        assert_eq!(merge_marks(&apart, ME_GAP_MERGE_FRAMES, 100_000).len(), 1);
    }

    #[test]
    fn loud_music_is_cut_deeper_than_quiet_music_without_pumping() {
        let (quiet_mid, quiet_edge) = music_cut_db(-18.0, -45.0);
        assert_eq!((quiet_mid, quiet_edge), (0.0, 0.0));
        let (loud_mid, loud_edge) = music_cut_db(-18.0, -12.0);
        assert!(loud_mid > quiet_mid && loud_edge > quiet_edge);
        assert!(loud_edge < loud_mid && loud_edge <= ME_EDGE_MAX_DB);
        let (mid, edge) = music_cut_db(-18.0, 0.0);
        assert_eq!((mid, edge), (ME_MAX_CUT_DB, ME_MAX_CUT_DB * ME_EDGE_SHARE));
        // Music already 8 LU under the voice needs no cut at all.
        assert_eq!(music_cut_db(-18.0, -26.0), (0.0, 0.0));
    }

    #[test]
    fn music_envelope_dips_before_speech_holds_and_returns() {
        let levels = [Level {
            start: 48_000,
            end: 96_000,
            value: db_to_gain(-9.0),
        }];
        let at = |frame: u64| {
            let mut cursor = 0;
            envelope_at(
                frame,
                &levels,
                &mut cursor,
                1.0,
                true,
                DUCK_ATTACK_FRAMES,
                ME_RELEASE_FRAMES,
            )
        };
        assert_eq!(at(0), 1.0);
        assert!((at(48_000 - DUCK_ATTACK_FRAMES) - 1.0).abs() < 1e-6);
        let mid_attack = at(48_000 - DUCK_ATTACK_FRAMES / 2);
        assert!(mid_attack < 1.0 && mid_attack > db_to_gain(-9.0));
        assert!(
            (at(48_000) - db_to_gain(-9.0)).abs() < 1e-6,
            "fully down when speech starts"
        );
        assert!((at(70_000) - db_to_gain(-9.0)).abs() < 1e-6);
        assert!((at(96_000 + ME_RELEASE_FRAMES) - 1.0).abs() < 1e-6);
        assert!(at(96_000 + 2_000) < 0.5);
    }

    #[test]
    fn original_voice_bed_cross_fades_with_the_open_voice() {
        let cut = db_to_gain(-24.0);
        let levels = [Level {
            start: 48_000,
            end: 96_000,
            value: 0.0,
        }];
        let bed = [Level {
            start: 48_000,
            end: 96_000,
            value: cut,
        }];
        let (mut a, mut b) = (0, 0);
        let (attack, release) = (DUCK_ATTACK_FRAMES, OV_RELEASE_FRAMES);
        let open = envelope_at(70_000, &levels, &mut a, 1.0, true, attack, release);
        let dark = envelope_at(70_000, &bed, &mut b, 0.0, false, attack, release);
        assert_eq!(open, 0.0);
        assert!((dark - cut).abs() < 1e-6);
        // Outside: open at unity, bed silent, so the original voice is untouched away from the narration.
        let (mut a, mut b) = (0, 0);
        assert_eq!(
            envelope_at(0, &levels, &mut a, 1.0, true, attack, release),
            1.0
        );
        assert_eq!(
            envelope_at(0, &bed, &mut b, 0.0, false, attack, release),
            0.0
        );
    }

    #[test]
    fn original_voice_is_cut_to_a_fixed_distance_under_the_narration() {
        // A hot separated stem (-8 LUFS) under narration at -20 LUFS needs 30 dB, a quiet one needs the minimum.
        assert!((original_cut_db(-20.0, -8.0) - (OV_TARGET_DBR + 12.0)).abs() < 1e-9);
        assert_eq!(original_cut_db(-20.0, -60.0), OV_MIN_CUT_DB);
        assert_eq!(original_cut_db(-20.0, 10.0), OV_MAX_CUT_DB);
    }

    #[test]
    fn deeper_of_two_overlapping_ducks_wins() {
        let levels = [
            Level {
                start: 10_000,
                end: 20_000,
                value: db_to_gain(-4.0),
            },
            Level {
                start: 30_000,
                end: 40_000,
                value: db_to_gain(-12.0),
            },
        ];
        let mut cursor = 0;
        // 25 ms after the first span ends the release is still running while the second attack has begun.
        let v = envelope_at(
            28_000,
            &levels,
            &mut cursor,
            1.0,
            true,
            DUCK_ATTACK_FRAMES,
            ME_RELEASE_FRAMES,
        );
        let first = outside_release(20_000, 28_000, db_to_gain(-4.0), ME_RELEASE_FRAMES);
        assert!(v <= first + 1e-6);
    }

    fn outside_release(end: u64, frame: u64, depth: f32, release: u64) -> f32 {
        let a = activation(frame, 10_000, end, DUCK_ATTACK_FRAMES, release);
        1.0 + (depth - 1.0) * a
    }

    #[test]
    fn envelope_file_has_one_second_of_margin() {
        let dir = std::env::temp_dir().join(format!("pha-ngu-env-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("env.pcm");
        let shape = Shape {
            outside: 1.0,
            lower: true,
            attack: DUCK_ATTACK_FRAMES,
            release: ME_RELEASE_FRAMES,
        };
        write_envelope(&path, RATE * 3, &[], shape, &mut || Ok(())).unwrap();
        let bytes = std::fs::metadata(&path).unwrap().len();
        assert_eq!(bytes, (3 * ENV_RATE + ENV_RATE) * 4);
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn graph_uses_the_documented_filters_and_never_attenuates_mono_upmix() {
        let i = Inputs::from(1);
        let encode = master_graph(i, 2.5, LIMIT_DEFAULT);
        assert!(encode.contains("acrossover=split=300 4500:order=4th"));
        assert!(encode.contains("volume=2.500dB,aresample=192000,alimiter=limit=0.7940"));
        assert!(encode.contains("level=0:latency=1,aresample=48000,apad[mix]"));
        assert!(encode.contains("[4:a]aresample=48000,pan=stereo|c0=c0|c1=c0[e_open]"));
        assert!(
            encode.contains("[3:a]aformat=sample_fmts=fltp,pan=stereo|c0=c0|c1=c0,highpass=f=85")
        );
        // Plain aformat to stereo would take 3 dB off every mono input.
        assert!(!encode.contains("aformat=channel_layouts=stereo[e_"));
        assert!(narration_measure_graph(2).starts_with("[2:a]aformat=sample_fmts=fltp,pan=stereo"));
        let measure = measure_graph(Inputs::from(0));
        assert!(
            measure.contains("[0:a]aresample=48000") && measure.ends_with("framelog=quiet[out]")
        );
    }

    #[test]
    fn reads_the_ebur128_summary_and_ignores_earlier_runs() {
        let log = "Summary:\n\n  Integrated loudness:\n    I:         -30.0 LUFS\n    Threshold: -40.0 LUFS\n\n  True peak:\n    Peak:       -9.0 dBFS\n\nnoise\nSummary:\n\n  Integrated loudness:\n    I:         -16.8 LUFS\n    Threshold: -26.8 LUFS\n\n  Loudness range:\n    LRA:        11.7 LU\n\n  True peak:\n    Peak:       -0.4 dBFS\n";
        assert_eq!(
            parse_loudness(log),
            Some(Loudness {
                integrated: -16.8,
                true_peak: -0.4
            })
        );
        assert_eq!(parse_loudness("nothing here"), None);
    }

    #[test]
    fn master_gain_targets_16_lufs_but_protects_the_voice() {
        // Narration already at the floor: the whole-film target decides.
        assert!((master_gain_db(-19.0, -18.0) - 3.0).abs() < 1e-9);
        // Loud action scenes pull the film to -15 but the voice sits at -22: raise until the voice reaches -18,
        // stopping at the -14 ceiling for the whole film.
        assert!((master_gain_db(-15.0, -22.0) - 1.0).abs() < 1e-9);
        assert!((master_gain_db(-16.0, -20.0) - 2.0).abs() < 1e-9);
        assert_eq!(master_gain_db(-40.0, -45.0), MASTER_GAIN_MAX_DB);
        assert_eq!(master_gain_db(-5.0, -10.0), MASTER_GAIN_MIN_DB);
        assert_eq!(
            master_gain_db(-70.0, -70.0),
            0.0,
            "silence is not amplified"
        );
        assert!(master_gain_db(-16.0, f64::NEG_INFINITY).abs() < 1e-9);
    }

    #[test]
    fn corrects_once_for_peak_and_for_level() {
        let ok = Loudness {
            integrated: -16.2,
            true_peak: -1.4,
        };
        assert_eq!(correction(2.0, LIMIT_DEFAULT, ok), None);
        let hot = Loudness {
            integrated: -16.0,
            true_peak: -0.2,
        };
        let (gain, limit) = correction(2.0, LIMIT_DEFAULT, hot).unwrap();
        assert_eq!(gain, 2.0);
        assert!(limit < LIMIT_DEFAULT);
        let quiet = Loudness {
            integrated: -20.0,
            true_peak: -3.0,
        };
        let (gain, limit) = correction(2.0, LIMIT_DEFAULT, quiet).unwrap();
        assert!((gain - 4.0).abs() < 1e-9, "moved to just inside the band");
        assert_eq!(limit, LIMIT_DEFAULT);
        let loud = Loudness {
            integrated: -12.0,
            true_peak: -3.0,
        };
        assert!((correction(2.0, LIMIT_DEFAULT, loud).unwrap().0 - -0.5).abs() < 1e-9);
    }

    #[test]
    fn hot_master_starts_with_peak_margin_and_retains_post_aac_correction() {
        let limit = initial_master_limit(4.6, 2.6);
        assert!(limit < LIMIT_DEFAULT);
        assert_eq!(initial_master_limit(1.8, 2.4), LIMIT_DEFAULT);
        let hot = Loudness {
            integrated: -16.0,
            true_peak: -0.5,
        };
        assert!(correction(2.6, limit, hot).unwrap().1 < limit);
    }

    #[test]
    fn kweighted_energy_reads_rf64_and_matches_riff() {
        let frames = 48_000_usize;
        let mut pcm = Vec::with_capacity(frames * 4);
        for n in 0..frames {
            let v = ((2.0 * std::f64::consts::PI * 1000.0 * n as f64 / RATE as f64).sin()
                * 16_000.0) as i16;
            pcm.extend_from_slice(&v.to_le_bytes());
            pcm.extend_from_slice(&v.to_le_bytes());
        }
        let data_bytes = pcm.len() as u32;
        let mut fmt = Vec::new();
        fmt.extend_from_slice(&1_u16.to_le_bytes()); // PCM
        fmt.extend_from_slice(&2_u16.to_le_bytes()); // stereo
        fmt.extend_from_slice(&(RATE as u32).to_le_bytes());
        fmt.extend_from_slice(&((RATE as u32) * 4).to_le_bytes());
        fmt.extend_from_slice(&4_u16.to_le_bytes());
        fmt.extend_from_slice(&16_u16.to_le_bytes());

        let dir = std::env::temp_dir().join(format!(
            "pha-ngu-rf64-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir_all(&dir).unwrap();
        let riff_path = dir.join("riff.wav");
        let rf64_path = dir.join("rf64.wav");

        let mut riff = Vec::new();
        riff.extend_from_slice(b"RIFF");
        riff.extend_from_slice(&(4 + 8 + fmt.len() as u32 + 8 + data_bytes).to_le_bytes());
        riff.extend_from_slice(b"WAVE");
        riff.extend_from_slice(b"fmt ");
        riff.extend_from_slice(&(fmt.len() as u32).to_le_bytes());
        riff.extend_from_slice(&fmt);
        riff.extend_from_slice(b"data");
        riff.extend_from_slice(&data_bytes.to_le_bytes());
        riff.extend_from_slice(&pcm);
        std::fs::write(&riff_path, &riff).unwrap();

        let mut rf64 = Vec::new();
        rf64.extend_from_slice(b"RF64");
        rf64.extend_from_slice(&u32::MAX.to_le_bytes());
        rf64.extend_from_slice(b"WAVE");
        rf64.extend_from_slice(b"ds64");
        rf64.extend_from_slice(&28_u32.to_le_bytes());
        rf64.extend_from_slice(
            &(36 + 28 + 8 + fmt.len() as u64 + 8 + u64::from(data_bytes)).to_le_bytes(),
        );
        rf64.extend_from_slice(&u64::from(data_bytes).to_le_bytes());
        rf64.extend_from_slice(&(frames as u64).to_le_bytes());
        rf64.extend_from_slice(&0_u32.to_le_bytes());
        rf64.extend_from_slice(b"fmt ");
        rf64.extend_from_slice(&(fmt.len() as u32).to_le_bytes());
        rf64.extend_from_slice(&fmt);
        rf64.extend_from_slice(b"data");
        rf64.extend_from_slice(&u32::MAX.to_le_bytes());
        rf64.extend_from_slice(&pcm);
        std::fs::write(&rf64_path, &rf64).unwrap();

        let spans = [(24_000, 48_000)];
        let e_riff = kweighted_energy(&riff_path, &spans, &mut || Ok(())).unwrap();
        let e_rf64 = kweighted_energy(&rf64_path, &spans, &mut || Ok(())).unwrap();
        assert!((e_riff[0] - e_rf64[0]).abs() < 1e-12);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn plan_chunks_skips_short_or_single_worker_and_preserves_exact_frames() {
        assert!(plan_chunks(119 * RATE, 8).is_empty());
        assert!(plan_chunks(1_000 * RATE, 1).is_empty());

        let total_frames = 1_290_820_800; // 26892.1s
        let chunks = plan_chunks(total_frames, 8);
        assert_eq!(chunks.len(), 8);
        assert_eq!(chunks[0].start_sec, 0);
        assert_eq!(chunks[0].read_start_sec, 0);
        assert_eq!(chunks[0].trim_start_samples, 0);
        for chunk in &chunks[1..] {
            assert_eq!(chunk.start_sec % CHUNK_ALIGN_SECONDS, 0);
            assert_eq!(
                chunk.read_start_sec + chunk.trim_start_samples / RATE,
                chunk.start_sec
            );
            assert_eq!(chunk.trim_start_samples, PREROLL_SECONDS * RATE);
        }
        for chunk in &chunks[..chunks.len() - 1] {
            assert_eq!(chunk.frames % AAC_FRAME_SAMPLES, 0);
        }
        let sum_frames: u64 = chunks.iter().map(|c| c.frames).sum();
        assert_eq!(sum_frames, total_frames);
    }

    #[test]
    fn chunk_graphs_include_trim_concat_ebur128_and_limiter() {
        let premix = chunk_premix_graph(Inputs::from(0), 96_000, 480_000);
        assert!(premix.contains("[vo]asplit=2[vo_m][vo_s];"));
        assert!(
            premix.contains("atrim=start_sample=96000:end_sample=576000,asetpts=PTS-STARTPTS[out]")
        );
        assert!(premix.contains("[vo_s]pan=mono|c0=c0,apad,atrim=start_sample=96000:end_sample=576000,asetpts=PTS-STARTPTS[vo_out]"));
        let measure = chunks_measure_graph(0, 8);
        assert!(measure.starts_with("[0:a][1:a]"));
        assert!(measure.contains("concat=n=8:v=0:a=1,ebur128=peak=true:framelog=quiet[out]"));
        let vo_measure = chunks_vo_measure_graph(0, 8);
        assert!(
            vo_measure.contains("pan=stereo|c0=c0|c1=c0,ebur128=peak=true:framelog=quiet[out]")
        );
        let lim0 = chunk_limit_aac_graph(false, true, -1.5, LIMIT_DEFAULT, 768_000);
        assert!(lim0.contains("[1:a]atrim=end_sample=1024"));
        assert!(lim0.contains("atrim=start_sample=0:end_sample=769024"));
        let lim_mid = chunk_limit_aac_graph(true, true, -1.5, LIMIT_DEFAULT, 768_000);
        assert!(lim_mid.contains("[0:a][1:a][tail]concat=n=3:v=0:a=1,volume=-1.500dB"));
        assert!(lim_mid.contains("atrim=start_sample=21952:end_sample=793024"));
        let lim_last = chunk_limit_aac_graph(true, false, -1.5, LIMIT_DEFAULT, 500_000);
        assert!(lim_last.starts_with("[0:a][1:a]concat=n=2:v=0:a=1,volume=-1.500dB"));
        assert!(lim_last.contains("atrim=start_sample=21952:end_sample=524000"));
    }

    #[test]
    fn stitch_adts_chunks_trims_priming_and_overlap_frames_exactly() {
        let make_frame = |tag: u8| -> Vec<u8> {
            let flen = 8_usize;
            let mut f = vec![0_u8; flen];
            f[0] = 0xFF;
            f[1] = 0xF1;
            f[2] = 0x50;
            f[3] = 0x80;
            f[4] = ((flen >> 3) & 0xFF) as u8;
            f[5] = ((flen & 0x07) << 5) as u8;
            f[6] = 0xFC;
            f[7] = tag;
            f
        };
        let dir = std::env::temp_dir().join(format!(
            "pha-ngu-adts-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir_all(&dir).unwrap();
        let chunks = vec![
            MixChunk {
                index: 0,
                start_sec: 0,
                read_start_sec: 0,
                trim_start_samples: 0,
                frames: 2 * AAC_FRAME_SAMPLES,
            },
            MixChunk {
                index: 1,
                start_sec: 16,
                read_start_sec: 14,
                trim_start_samples: 96_000,
                frames: 2 * AAC_FRAME_SAMPLES,
            },
            MixChunk {
                index: 2,
                start_sec: 32,
                read_start_sec: 30,
                trim_start_samples: 96_000,
                frames: 2 * AAC_FRAME_SAMPLES,
            },
        ];
        // c0: priming(1) + payload(2) + tail(1) + pad(1) = tags 10..15
        let c0: Vec<u8> = [10, 11, 12, 13, 14]
            .into_iter()
            .flat_map(make_frame)
            .collect();
        // c1: priming(1) + preroll(2) + payload(2) + tail(1) = tags 20..26
        let c1: Vec<u8> = [20, 21, 22, 23, 24, 25]
            .into_iter()
            .flat_map(make_frame)
            .collect();
        // c2: priming(1) + preroll(2) + payload(2) + pad(1) = tags 30..36
        let c2: Vec<u8> = [30, 31, 32, 33, 34, 35]
            .into_iter()
            .flat_map(make_frame)
            .collect();
        let paths = vec![dir.join("0.aac"), dir.join("1.aac"), dir.join("2.aac")];
        std::fs::write(&paths[0], c0).unwrap();
        std::fs::write(&paths[1], c1).unwrap();
        std::fs::write(&paths[2], c2).unwrap();
        let out_path = dir.join("stitched.aac");
        stitch_adts_chunks(&paths, &chunks, &out_path).unwrap();
        let stitched = std::fs::read(&out_path).unwrap();
        let out_frames = parse_adts_frames(&stitched).unwrap();
        let tags: Vec<u8> = out_frames.iter().map(|f| f[7]).collect();
        assert_eq!(tags, vec![10, 11, 12, 23, 24, 33, 34, 35]);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn kweighted_energy_parallel_matches_sequential() {
        let dir = std::env::temp_dir().join(format!(
            "pha-ngu-kwpar-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir_all(&dir).unwrap();
        let wav_path = dir.join("test.wav");
        let frames = 96_000_usize;
        let spec = hound::WavSpec {
            channels: 2,
            sample_rate: RATE as u32,
            bits_per_sample: 16,
            sample_format: hound::SampleFormat::Int,
        };
        let mut writer = hound::WavWriter::create(&wav_path, spec).unwrap();
        for n in 0..frames {
            let v = ((2.0 * std::f64::consts::PI * 660.0 * n as f64 / RATE as f64).sin() * 12_000.0)
                as i16;
            writer.write_sample(v).unwrap();
            writer.write_sample(-v / 2).unwrap();
        }
        writer.finalize().unwrap();

        let spans: Vec<(u64, u64)> = (0..80)
            .map(|i| {
                let start = (i * 1_000) as u64;
                (start, start + 800)
            })
            .collect();
        let parallel = kweighted_energy(&wav_path, &spans, &mut || Ok(())).unwrap();
        let sequential =
            kweighted_energy_slice(&wav_path, &spans, None, None, &mut || Ok(())).unwrap();
        assert_eq!(parallel.len(), sequential.len());
        for (a, b) in parallel.iter().zip(&sequential) {
            assert!((a - b).abs() < 1e-12, "parallel {a} vs sequential {b}");
        }
        let _ = std::fs::remove_dir_all(&dir);
    }
}
