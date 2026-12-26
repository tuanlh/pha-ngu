use super::*;
use crate::mix::{self, Level, Mark, Shape};
use std::process::Command;

impl Runtime {
    /// Plan the ducking from where narration speaks and how loud the music is under it, measure the mix, set the
    /// master gain, then encode with a true-peak limiter and check the result as a listener's player would see it.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn mix_and_encode(
        &self,
        video: Option<&Path>,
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
        let mut limit = mix::initial_master_limit(measured.true_peak, gain);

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
                if let Some(video) = video {
                    encode.args(["-copyts", "-start_at_zero", "-i"]).arg(video);
                }
                add_stems(&mut encode, backing, vocals, narration, &envelopes);
                encode.args([
                    "-filter_complex",
                    &mix::master_graph(
                        mix::Inputs::from(usize::from(video.is_some())),
                        gain,
                        limit,
                    ),
                ]);
                if video.is_some() {
                    encode.args(["-map", "0:v:0", "-c:v", "copy"]);
                }
                encode
                    .args([
                        "-map",
                        "[mix]",
                        "-t",
                        duration_arg,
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
        if let (Some(video), Some(audio_path)) = (video, &final_audio) {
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
        } else if let Some(audio_path) = &final_audio {
            fs::copy(audio_path, draft)?;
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

fn median(values: &[f64]) -> f64 {
    let mut sorted = values.to_vec();
    sorted.sort_by(|a, b| a.total_cmp(b));
    sorted.get(sorted.len() / 2).copied().unwrap_or(0.0)
}
