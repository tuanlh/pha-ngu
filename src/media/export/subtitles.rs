use super::*;
use std::fmt::Write as _;

#[derive(Deserialize)]
struct Evidence {
    #[serde(default)]
    cues: Vec<Cue>,
    burn_cues: Option<Vec<Cue>>,
}

#[derive(Deserialize)]
struct Cue {
    start_ms: u64,
    end_ms: u64,
    rect: Option<[f64; 4]>,
}

#[derive(Deserialize)]
struct Boundaries {
    cues: Vec<Boundary>,
}

#[derive(Deserialize)]
struct Boundary {
    start_ms: u64,
    end_ms: u64,
    mask_start_ms: u64,
    mask_end_ms: u64,
}

impl Boundaries {
    fn mask_interval(&self, start: u64, end: u64, clip_end: u64) -> (u64, u64) {
        self.cues
            .binary_search_by_key(&start, |cue| cue.start_ms)
            .ok()
            .map(|index| &self.cues[index])
            .filter(|cue| cue.end_ms.min(clip_end) == end && cue.mask_start_ms < cue.mask_end_ms)
            // The last presented frame can have a PTS beyond the container's nominal duration.
            .map_or((start, end), |cue| (cue.mask_start_ms, cue.mask_end_ms))
    }
}

pub(super) struct Captions {
    fps: String,
    bitrate: u64,
    ten_bit: bool,
    regions: Vec<(u64, u64, [u32; 4])>,
    text: String,
}

impl Captions {
    pub(super) fn load(
        base: &Path,
        boundaries: &Path,
        lines: &[Line],
        source: &Probe,
        end: u64,
    ) -> Result<Option<Self>> {
        let stream = source.video()?;
        let width = stream.width.context("Thiếu chiều rộng video")?;
        let height = stream.height.context("Thiếu chiều cao video")?;
        let fps = stream
            .avg_frame_rate
            .as_deref()
            .filter(|fps| *fps != "0/0")
            .unwrap_or("30");
        let path = base.join("subtitles.json");
        let evidence = match File::open(&path) {
            Ok(file) => serde_json::from_reader::<_, Evidence>(file)
                .context("Không đọc được tọa độ phụ đề OCR")?,
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => anyhow::bail!(
                "Không có kết quả OCR để làm mờ phụ đề Trung. Hãy thử chạy lại công đoạn đọc phụ đề."
            ),
            Err(error) => return Err(error.into()),
        };
        let mut regions: Vec<_> = evidence
            .burn_cues
            .unwrap_or(evidence.cues)
            .into_iter()
            .filter_map(|cue| {
                let end_ms = cue.end_ms.min(end);
                let bounds = rect_pixels(cue.rect?, width, height)?;
                (cue.start_ms < end_ms).then_some((cue.start_ms, end_ms, bounds))
            })
            .collect();
        regions.sort_by_key(|(start, _, _)| *start);
        let refined: Boundaries = serde_json::from_reader(File::open(boundaries)?)?;
        let mut mask_regions = regions.clone();
        for (start, finish, _) in &mut mask_regions {
            (*start, *finish) = refined.mask_interval(*start, *finish, end);
        }
        let font = (width.min(height) / 25).max(12);
        let mut text = ass_header(width, height, font, false);
        let mut rendered = false;
        let mut first = 0;
        for line in lines {
            let Some(vi) = line
                .vi
                .as_deref()
                .map(str::trim)
                .filter(|vi| !matches!(*vi, "" | "…" | "..."))
            else {
                continue;
            };
            while first < regions.len() && regions[first].1 <= line.start_ms {
                first += 1;
            }
            let area = regions[first..]
                .iter()
                .take_while(|region| region.0 < line.end_ms)
                .max_by_key(|region| {
                    line.end_ms
                        .min(region.1)
                        .saturating_sub(line.start_ms.max(region.0))
                })
                .map(|region| region.2);
            let y = area.map_or(height * 87 / 100, |bounds| (bounds[1] + bounds[3]) / 2);
            let y = y.clamp(
                font.min(height / 2),
                height.saturating_sub(font).max(height / 2),
            );
            let caption = wrap_text(vi, (width * 8 / (font * 6)).max(12) as usize);
            let _ = writeln!(
                text,
                "Dialogue: 0,{},{},Default,,0,0,0,,{{\\pos({},{y})}}{caption}",
                ass_time(line.start_ms),
                ass_time(line.end_ms),
                width / 2
            );
            rendered = true;
        }
        if regions.is_empty() && !rendered {
            return Ok(None);
        }
        let stream_bitrate = |value: &Option<String>| {
            value
                .as_deref()
                .and_then(|value| value.parse::<u64>().ok())
                .filter(|rate| *rate > 0)
        };
        let bitrate = stream_bitrate(&stream.bit_rate)
            .or_else(|| {
                let audio: u64 = source
                    .streams
                    .iter()
                    .filter(|stream| stream.codec_type == "audio")
                    .filter_map(|stream| stream_bitrate(&stream.bit_rate))
                    .sum();
                stream_bitrate(&source.format.bit_rate)
                    .map(|rate| rate.saturating_sub(if audio == 0 { 224_000 } else { audio }))
                    .filter(|rate| *rate > 0)
            })
            .unwrap_or_else(|| u64::from(width) * u64::from(height) * 2);
        Ok(Some(Self {
            fps: fps.to_owned(),
            bitrate,
            ten_bit: stream
                .pix_fmt
                .as_deref()
                .is_some_and(|pix| pix.contains("10") || pix.contains("12")),
            regions: mask_regions,
            text,
        }))
    }

    pub(super) fn command(
        &self,
        runtime: &Runtime,
        input: &Path,
        output: &Path,
        dir: &Path,
        duration: f64,
        with_audio: bool,
    ) -> Result<std::process::Command> {
        const TEXT: &str = "mix-master-caption-vi.ass";
        const MASK: &str = "mix-master-caption-mask.ass";
        fs::write(dir.join(TEXT), &self.text)?;
        let mut cmd = runtime.ffmpeg();
        cmd.current_dir(dir)
            .args(["-copyts", "-start_at_zero", "-hwaccel", "cuda", "-i"])
            .arg(std::path::absolute(input)?);
        let graph = if self.regions.is_empty() {
            format!("[0:v:0]ass={TEXT}[out]")
        } else {
            let [x, y, right, bottom] = self
                .regions
                .iter()
                .map(|(_, _, rect)| *rect)
                .reduce(|a, b| {
                    [
                        a[0].min(b[0]),
                        a[1].min(b[1]),
                        a[2].max(b[2]),
                        a[3].max(b[3]),
                    ]
                })
                .context("Thiếu vùng làm mờ OCR")?;
            let w = right - x;
            let h = bottom - y;
            let mut mask = ass_header(w, h, 20, true);
            for &(start, end, [left, top, right, bottom]) in &self.regions {
                let _ = writeln!(
                    mask,
                    "Dialogue: 0,{},{},Default,,0,0,0,,{{\\an7\\pos({},{})\\blur4\\p1}}m 0 0 l {} 0 {} {} 0 {}",
                    ass_time(start),
                    ass_time(end),
                    left - x,
                    top - y,
                    right - left,
                    right - left,
                    bottom - top,
                    bottom - top
                );
            }
            fs::write(dir.join(MASK), mask)?;
            cmd.args([
                "-f",
                "lavfi",
                "-i",
                &format!(
                    "color=c=black:s={w}x{h}:r={}:d={:.6}",
                    self.fps,
                    duration + 1.0
                ),
            ]);
            let (pix, overlay) = if self.ten_bit {
                ("yuv420p10le", "yuv420p10")
            } else {
                ("yuv420p", "yuv420")
            };
            let sw = (w / 16).max(2) & !1;
            let sh = (h / 8).max(2) & !1;
            format!(
                "[0:v:0]format={pix},split[base][roi];[roi]crop={w}:{h}:{x}:{y},scale={sw}:{sh}:flags=area,scale={w}:{h}:flags=bicubic,gblur=sigma=12[blur];                 [1:v:0]ass={MASK},format=gray[mask];[blur][mask]alphamerge[patch];                 [base][patch]overlay={x}:{y}:shortest=1:format={overlay},ass={TEXT}[out]"
            )
        };
        cmd.args([
            "-filter_complex_threads",
            "4",
            "-filter_complex",
            &graph,
            "-map",
            "[out]",
        ]);
        if with_audio {
            cmd.args(["-map", "0:a:0", "-c:a", "copy"]);
        }
        cmd.args([
            "-fps_mode",
            "passthrough",
            "-c:v",
            if self.ten_bit {
                "hevc_nvenc"
            } else {
                "h264_nvenc"
            },
            "-preset",
            "p4",
            "-rc",
            "vbr",
            "-b:v",
            &self.bitrate.to_string(),
            "-maxrate",
            &self.bitrate.saturating_mul(2).to_string(),
            "-bufsize",
            &self.bitrate.saturating_mul(2).to_string(),
            "-movflags",
            "+faststart",
        ])
        .arg(std::path::absolute(output)?);
        Ok(cmd)
    }
}

fn rect_pixels(rect: [f64; 4], width: u32, height: u32) -> Option<[u32; 4]> {
    if !rect
        .iter()
        .all(|v| v.is_finite() && (0.0..=1.0).contains(v))
        || rect[0] >= rect[2]
        || rect[1] >= rect[3]
    {
        return None;
    }
    let pad = (width.min(height) / 54).max(4);
    let convert = |value: f64, size: u32| (value * f64::from(size)).round() as u32;
    let start = |value, size| convert(value, size).saturating_sub(pad) & !1;
    let end = |value, size| convert(value, size).saturating_add(pad + 1).min(size) & !1;
    let bounds = [
        start(rect[0], width),
        start(rect[1], height),
        end(rect[2], width),
        end(rect[3], height),
    ];
    (bounds[0] < bounds[2] && bounds[1] < bounds[3]).then_some(bounds)
}

fn ass_header(width: u32, height: u32, font: u32, mask: bool) -> String {
    let (align, border, padding, fill) = if mask {
        (7, 1, 0, "&H00000000")
    } else {
        (5, 3, (font / 5).max(2), "&H66000000")
    };
    format!(
        "[Script Info]\nScriptType: v4.00+\nPlayResX: {width}\nPlayResY: {height}\nWrapStyle: 2\n        [V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n        Style: Default,Arial,{font},&H00FFFFFF,&H00FFFFFF,{fill},{fill},0,0,0,0,100,100,0,0,{border},{padding},0,{align},0,0,0,1\n        [Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
}

fn ass_time(ms: u64) -> String {
    let cs = ms / 10;
    format!(
        "{}:{:02}:{:02}.{:02}",
        cs / 360_000,
        cs / 6_000 % 60,
        cs / 100 % 60,
        cs % 100
    )
}

fn wrap_text(text: &str, max_chars: usize) -> String {
    let mut result = String::new();
    let mut columns = 0;
    for word in text.split_whitespace() {
        let word = word
            .replace('\\', "＼")
            .replace('{', "｛")
            .replace('}', "｝");
        let count = word.chars().count();
        if columns != 0 {
            if columns + 1 + count > max_chars {
                result.push_str("\\N");
                columns = 0;
            } else {
                result.push(' ');
                columns += 1;
            }
        }
        result.push_str(&word);
        columns += count;
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bounds_are_padded_even_and_clipped() {
        assert_eq!(
            rect_pixels([0.0, 0.85, 1.0, 0.99], 1920, 1080),
            Some([0, 898, 1920, 1080])
        );
        assert_eq!(rect_pixels([0.8, 0.1, 0.4, 0.5], 1920, 1080), None);
    }

    #[test]
    fn mask_keeps_probed_end_past_nominal_duration() {
        let boundaries = Boundaries {
            cues: vec![Boundary {
                start_ms: 179_333,
                end_ms: 180_333,
                mask_start_ms: 179_250,
                mask_end_ms: 180_166,
            }],
        };
        assert_eq!(
            boundaries.mask_interval(179_333, 180_042, 180_042),
            (179_250, 180_166)
        );
    }

    #[test]
    fn captions_escape_ass_and_retain_vietnamese() {
        assert_eq!(
            wrap_text("Tiếng Việt {a} \\N", 10),
            "Tiếng Việt\\N｛a｝ ＼N"
        );
        assert!(ass_header(1920, 1080, 43, false).contains("&H66000000,&H66000000"));
        assert_eq!(ass_time(3_601_240), "1:00:01.24");
    }
}
