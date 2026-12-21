use super::*;
use image::{DynamicImage, ImageReader, Limits, codecs::jpeg::JpegEncoder, imageops::FilterType};

pub struct CoverCandidate {
    pub seconds: u64,
    pub jpeg: Vec<u8>,
}

impl Runtime {
    pub fn import_project_cover(&self, id: &str, path: &Path) -> Result<()> {
        let mut reader = ImageReader::open(path)?.with_guessed_format()?;
        ensure!(
            matches!(
                reader.format(),
                Some(image::ImageFormat::Jpeg | image::ImageFormat::Png)
            ),
            "Chọn ảnh JPG hoặc PNG"
        );
        let mut limits = Limits::default();
        limits.max_alloc = Some(128 * 1024 * 1024);
        limits.max_image_width = Some(12000);
        limits.max_image_height = Some(12000);
        reader.limits(limits);
        self.save_project_cover(id, Some(&encode_cover(&reader.decode()?)?))
    }

    pub fn save_project_cover(&self, id: &str, jpeg: Option<&[u8]>) -> Result<()> {
        self.store.set_project_cover(id, jpeg)
    }

    pub fn project_cover_candidates(&self, source: &Path) -> Result<Vec<CoverCandidate>> {
        ensure!(source.is_file(), "Không tìm thấy video nguồn");
        let result = self
            .probe()
            .args([
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "csv=p=0",
            ])
            .arg(source)
            .output()?;
        let duration: f64 = String::from_utf8_lossy(&result.stdout)
            .trim()
            .parse()
            .context("Không đọc được thời lượng video")?;
        ensure!(
            duration.is_finite() && duration > 0.0,
            "Video không có thời lượng hợp lệ"
        );
        let mut candidates = Vec::new();
        for (start, end) in [(0.10, 0.22), (0.32, 0.43), (0.53, 0.64), (0.74, 0.85)] {
            let mut best = None;
            for part in [start, end] {
                let seconds = duration * part;
                let result = hidden(self.tool(&self.settings.ffmpeg, "ffmpeg"))
                    .args([
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-nostdin",
                        "-ss",
                        &format!("{seconds:.3}"),
                        "-threads",
                        "2",
                        "-i",
                    ])
                    .arg(source)
                    .args([
                        "-map",
                        "0:V:0",
                        "-frames:v",
                        "1",
                        "-vf",
                        "scale=640:360:force_original_aspect_ratio=increase,crop=640:360,setsar=1",
                        "-threads",
                        "1",
                        "-f",
                        "image2pipe",
                        "-c:v",
                        "mjpeg",
                        "pipe:1",
                    ])
                    .output()?;
                if !result.status.success() {
                    continue;
                }
                if let Ok(frame) =
                    image::load_from_memory_with_format(&result.stdout, image::ImageFormat::Jpeg)
                {
                    let score = cover_score(&frame);
                    if best.as_ref().is_none_or(|(previous, _)| score > *previous) {
                        best = Some((
                            score,
                            CoverCandidate {
                                seconds: seconds as u64,
                                jpeg: result.stdout,
                            },
                        ));
                    }
                }
            }
            if let Some((_, candidate)) = best {
                candidates.push(candidate);
            }
        }
        ensure!(!candidates.is_empty(), "Không lấy được khung hình từ video");
        Ok(candidates)
    }
}

fn encode_cover(image: &DynamicImage) -> Result<Vec<u8>> {
    let cover = image
        .resize_to_fill(640, 360, FilterType::Triangle)
        .into_rgb8();
    let mut jpeg = Vec::new();
    JpegEncoder::new_with_quality(&mut jpeg, 85).encode_image(&cover)?;
    Ok(jpeg)
}

fn cover_score(image: &DynamicImage) -> u64 {
    let gray = image.thumbnail_exact(128, 72).into_luma8();
    let mut contrast = 0;
    let mut exposed = 0;
    // Skip the subtitle band and black borders when ranking the two frames in each interval.
    for y in 8..56 {
        for x in 10..118 {
            let value = gray[(x, y)].0[0];
            exposed += u64::from((22..235).contains(&value));
            contrast += u64::from(value.abs_diff(gray[(x + 1, y)].0[0]));
            contrast += u64::from(value.abs_diff(gray[(x, y + 1)].0[0]));
        }
    }
    contrast * exposed
}
