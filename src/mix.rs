//! Final-stage mix: dialogue-aware loudness, ducking envelopes, the FFmpeg filter graph and master gain.
//!
//! The Vietnamese narration is the foreground. Everything else (music and effects, original voice) is a bed that
//! must sit a fixed distance below it while the narration speaks, otherwise the listener has to ride the volume
//! (see `specs/001-dubbing-preview/mix.md`). Loudness is ITU-R BS.1770 K-weighted, summed over channels, so a
//! number here means the same thing as an `ebur128` reading of the mixed file.

use anyhow::{Context, Result, ensure};
use std::{
    fs::File,
    io::{BufWriter, Read, Seek, SeekFrom, Write},
    path::Path,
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
pub(crate) const ME_GAP_MERGE_FRAMES: u64 = 48_000; // 1 s: music stays under a conversation
pub(crate) const DUCK_ATTACK_FRAMES: u64 = 3_840; // 80 ms: the whole ramp lands before the first syllable
pub(crate) const OV_RELEASE_FRAMES: u64 = 21_600; // 450 ms
pub(crate) const ME_RELEASE_FRAMES: u64 = 26_400; // 550 ms

/// The narration should sit this far above the music and effects (Fraunhofer IIS: at least 10 LU over music).
const ME_TARGET_DBR: f64 = 12.0;
const ME_MIN_CUT_DB: f64 = 3.0;
const ME_MAX_CUT_DB: f64 = 26.0;
/// The cut is applied to 300-4500 Hz, which is where K-weighted energy and the voice both live, so the full-band
/// loudness drops by less than the cut; the factor makes up for it.
const ME_CUT_FACTOR: f64 = 1.5;
const ME_EDGE_SHARE: f64 = 0.8;
const ME_EDGE_MIN_DB: f64 = 2.0;
const ME_EDGE_MAX_DB: f64 = 20.0;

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

/// K-weighted mean-square energy, summed over channels, of each `[start, end)` interval given in 48 kHz frames.
/// Reads only the intervals (with a short filter run-in), so a three-hour stem costs a fraction of a full read.
pub(crate) fn kweighted_energy(
    path: &Path,
    spans: &[(u64, u64)],
    tick: &mut dyn FnMut() -> Result<()>,
) -> Result<Vec<f64>> {
    let mut reader = hound::WavReader::open(path).with_context(|| path.display().to_string())?;
    let spec = reader.spec();
    let channels = usize::from(spec.channels.max(1));
    let rate = f64::from(spec.sample_rate.max(1));
    let total = u64::from(reader.duration());
    let scale = match spec.sample_format {
        hound::SampleFormat::Int => {
            (1_i64 << spec.bits_per_sample.saturating_sub(1).min(62)) as f64
        }
        hound::SampleFormat::Float => 1.0,
    };
    let to_stem = |frame: u64| ((frame as f64) * rate / RATE as f64) as u64;
    let run_in = (rate * 0.4) as u64;
    let mut out = Vec::with_capacity(spans.len());
    for &(start, end) in spans {
        let (from, to) = (to_stem(start).min(total), to_stem(end).min(total));
        if to <= from {
            out.push(0.0);
            continue;
        }
        let warm = from.saturating_sub(run_in);
        reader.seek(warm as u32)?;
        let mut filters = vec![KWeight::new(rate); channels];
        let mut sum = 0.0_f64;
        let mut frame = warm;
        let mut channel = 0;
        let mut ticks = 0_u32;
        let mut visit = |value: f64, frame: &mut u64, channel: &mut usize| {
            let y = filters[*channel].process(value / scale);
            if *frame >= from {
                sum += y * y;
            }
            *channel += 1;
            if *channel == channels {
                *channel = 0;
                *frame += 1;
            }
        };
        match spec.sample_format {
            hound::SampleFormat::Int => {
                for sample in reader.samples::<i32>() {
                    visit(f64::from(sample?), &mut frame, &mut channel);
                    if frame >= to {
                        break;
                    }
                    ticks += 1;
                    if ticks >= 1 << 20 {
                        ticks = 0;
                        tick()?;
                    }
                }
            }
            hound::SampleFormat::Float => {
                for sample in reader.samples::<f32>() {
                    visit(f64::from(sample?), &mut frame, &mut channel);
                    if frame >= to {
                        break;
                    }
                    ticks += 1;
                    if ticks >= 1 << 20 {
                        ticks = 0;
                        tick()?;
                    }
                }
            }
        }
        out.push(sum / (to - from) as f64);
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
    let new_limit = if peak_over { limit * 0.89 } else { limit };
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
    fn loud_music_is_cut_deeper_than_quiet_music_and_always_a_little() {
        let (quiet_mid, quiet_edge) = music_cut_db(-18.0, -45.0);
        assert_eq!(quiet_mid, ME_MIN_CUT_DB);
        assert!(quiet_edge >= ME_EDGE_MIN_DB && quiet_edge <= quiet_mid);
        let (loud_mid, loud_edge) = music_cut_db(-18.0, -12.0);
        assert!(loud_mid > quiet_mid && loud_edge > quiet_edge);
        assert!(loud_edge < loud_mid);
        let (mid, edge) = music_cut_db(-18.0, 0.0);
        assert_eq!((mid, edge), (ME_MAX_CUT_DB, ME_EDGE_MAX_DB));
        // Music already 11 LU under the voice needs only the minimum.
        assert_eq!(music_cut_db(-18.0, -29.0).0, ME_MIN_CUT_DB);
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
}
