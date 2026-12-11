mod cleanup;
pub mod cloud;
pub mod layout;
mod media;
mod process;
mod publish;
pub mod setup;
mod store;

use anyhow::{Context, Result, ensure};
pub use cloud::{CloudCheck, CloudFormat, CloudSettings};
pub use layout::Layout;
use process::{Reporter, hidden};
use serde::{Deserialize, Serialize};
use std::{
    fs::{self, File, OpenOptions},
    io::Write,
    path::{Path, PathBuf},
    sync::{
        Arc,
        atomic::{AtomicBool, Ordering},
    },
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

pub const CHECKPOINT_INTERVAL: Duration = Duration::from_secs(120);
pub const PREVIEW_SECONDS: f64 = 180.0;

pub fn default_male_voice() -> String {
    "hai-dang".into()
}

pub fn default_female_voice() -> String {
    "truc-ly".into()
}

#[derive(Debug, Copy, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum VoiceGender {
    Male,
    Female,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Voice {
    pub id: String,
    pub name: String,
    pub gender: VoiceGender,
    pub sample: PathBuf,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct VoicePreferences {
    pub male: String,
    pub female: String,
}

#[derive(Debug, Copy, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum Stage {
    Preview,
    Separate,
    Asr,
    Translate,
    Voice,
    Describe,
    Export,
}
impl Stage {
    pub const ALL: [Self; 7] = [
        Self::Preview,
        Self::Separate,
        Self::Asr,
        Self::Translate,
        Self::Voice,
        Self::Describe,
        Self::Export,
    ];
    pub fn index(self) -> usize {
        self as usize
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Preview => "Chuẩn bị âm thanh",
            Self::Separate => "Tách 3-stem âm thanh",
            Self::Asr => "Nhận dạng tiếng Trung & Nam/Nữ",
            Self::Translate => "Dịch sang tiếng Việt",
            Self::Voice => "Tạo giọng thuyết minh Nam/Nữ",
            Self::Describe => "Tạo mô tả video",
            Self::Export => "Trộn 3-stem và xuất MP4",
        }
    }
    fn slug(self) -> &'static str {
        [
            "preview",
            "separate",
            "asr",
            "translate",
            "voice",
            "describe",
            "export",
        ][self.index()]
    }
}
#[derive(Debug, Copy, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum Status {
    Ready,
    Running,
    Paused,
    Failed,
    Complete,
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum TranslationProfile {
    #[default]
    Auto,
    /// Tiên hiệp / tu tiên. Serialized as "historical", the value jobs saved before genre profiles.
    Historical,
    CoTrang,
    XuyenKhong,
    HienDai,
}

impl TranslationProfile {
    pub const ALL: [Self; 5] = [
        Self::Auto,
        Self::Historical,
        Self::CoTrang,
        Self::XuyenKhong,
        Self::HienDai,
    ];

    pub fn label(self) -> &'static str {
        match self {
            Self::Auto => "Tự động",
            Self::Historical => "Tiên hiệp / Tu tiên",
            Self::CoTrang => "Cổ trang",
            Self::XuyenKhong => "Xuyên không",
            Self::HienDai => "Hiện đại",
        }
    }

    /// Value of DUB_TRANSLATION_PROFILE understood by backend/profiles.py.
    pub fn env_value(self) -> &'static str {
        match self {
            Self::Auto => "auto",
            Self::Historical => "tien-hiep",
            Self::CoTrang => "co-trang",
            Self::XuyenKhong => "xuyen-khong",
            Self::HienDai => "hien-dai",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Job {
    pub id: String,
    pub source: PathBuf,
    pub output: PathBuf,
    pub status: Status,
    pub stage: Stage,
    pub progress: f32,
    pub message: String,
    pub checkpoint_at: u64,
    #[serde(default)]
    pub elapsed_ms: Option<u64>,
    #[serde(default)]
    pub elapsed_estimated: bool,
    #[serde(default)]
    pub full_source: bool,
    #[serde(default = "default_male_voice")]
    pub voice: String,
    #[serde(default = "default_male_voice")]
    pub male_voice: String,
    #[serde(default = "default_female_voice")]
    pub female_voice: String,
    #[serde(default)]
    pub use_filename_context: bool,
    #[serde(default)]
    pub use_subtitles: bool,
    #[serde(default)]
    pub translation_profile: TranslationProfile,
    #[serde(default)]
    pub description: Option<String>,
    source_length: u64,
    source_modified: u128,
}

#[derive(Debug, Clone)]
pub struct Runtime {
    root: PathBuf,
    work: PathBuf,
    layout: Layout,
    settings: Settings,
    store: store::Store,
}

#[derive(Debug, Clone, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Settings {
    python: Option<PathBuf>,
    /// Ignored: translation no longer runs on a local llama.cpp server. Kept so older config files still load.
    #[allow(dead_code)]
    llama_server: Option<PathBuf>,
    separator_models: Option<PathBuf>,
    ffmpeg: Option<PathBuf>,
    ffprobe: Option<PathBuf>,
}

pub struct RunningJob {
    pause: Arc<AtomicBool>,
    worker: thread::JoinHandle<()>,
}
impl RunningJob {
    pub fn pause(&self) {
        self.pause.store(true, Ordering::Release);
    }
    pub fn is_finished(&self) -> bool {
        self.worker.is_finished()
    }
}

fn clock() -> Duration {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
}

struct JobTimer {
    previous_ms: u64,
    started: Instant,
}

impl JobTimer {
    fn record(&self, job: &mut Job) {
        let current_ms = u64::try_from(self.started.elapsed().as_millis()).unwrap_or(u64::MAX);
        job.elapsed_ms = Some(self.previous_ms.saturating_add(current_ms));
    }
}

fn estimate_elapsed(log: &str) -> Option<u64> {
    let mut times = [None; Stage::ALL.len()];
    for line in log.lines() {
        let mut fields = line.split_whitespace();
        if let (Some(_), Some("finished"), Some(stage), Some(seconds)) =
            (fields.next(), fields.next(), fields.next(), fields.next())
            && let Some(stage) = Stage::ALL.into_iter().find(|item| item.slug() == stage)
            && let Some(seconds) = seconds
                .strip_suffix('s')
                .and_then(|value| value.parse::<f64>().ok())
            && seconds.is_finite()
            && seconds >= 0.0
        {
            times[stage.index()] = Some((seconds * 1000.0).round() as u64);
        }
    }
    // Older logs contain all the original stages but no description stage.
    times[Stage::Describe.index()].get_or_insert(0);
    times
        .into_iter()
        .try_fold(0_u64, |sum, time| Some(sum.saturating_add(time?)))
}

fn fingerprint(source: &Path) -> Result<(u64, u128)> {
    let info = fs::metadata(source).context("Không đọc được video nguồn")?;
    ensure!(
        info.is_file() && info.len() > 0,
        "Tệp video trống hoặc không hợp lệ"
    );
    let modified = info.modified()?.duration_since(UNIX_EPOCH)?.as_nanos();
    Ok((info.len(), modified))
}

/// The folder holding `backend/worker.py`: `DUB_ROOT`, or the nearest one above the working directory or the exe.
pub fn discover_root() -> Result<PathBuf> {
    let root = if let Some(root) = std::env::var_os("DUB_ROOT") {
        PathBuf::from(root)
    } else {
        let cwd = std::env::current_dir()?;
        let exe = std::env::current_exe()?;
        cwd.ancestors()
            .chain(exe.ancestors())
            .find(|path| path.join("backend/worker.py").is_file())
            .map(Path::to_path_buf)
            .context("Không tìm thấy backend/worker.py trong thư mục ứng dụng")?
    };
    Ok(root.canonicalize()?)
}

/// True when an installed copy has to download its runtime and models before it can run a job.
pub fn first_run_pending() -> bool {
    if std::env::var_os("DUB_PYTHON").is_some() {
        return false;
    }
    discover_root().is_ok_and(|root| !setup::is_ready(&root, &Layout::from_environment(&root)))
}

/// Translation and the description only call the cloud model; every other stage can use the GPU.
fn stage_uses_gpu(stage: Stage) -> bool {
    !matches!(stage, Stage::Preview | Stage::Translate | Stage::Describe)
}

fn gpu_pipeline_enabled(value: Option<&std::ffi::OsStr>) -> bool {
    value == Some(std::ffi::OsStr::new("1"))
}

/// Cleaning finished jobs is the default; only `DUB_CLEANUP_COMPLETED=0` turns it off.
fn cleanup_enabled(value: Option<&std::ffi::OsStr>) -> bool {
    value != Some(std::ffi::OsStr::new("0"))
}

impl Runtime {
    pub fn discover() -> Result<Self> {
        let root = discover_root()?;
        let local = root.join("local-runtime.json");
        let settings = if local.is_file() {
            serde_json::from_reader(File::open(&local)?)
                .context("Cấu hình local-runtime.json không hợp lệ")?
        } else {
            Settings::default()
        };
        let layout = Layout::from_environment(&root);
        let work = layout.work.clone();
        fs::create_dir_all(&work)?;
        let work = work.canonicalize()?;
        let store = store::Store::initialize(&work)?;
        let runtime = Self {
            root,
            work,
            layout,
            settings,
            store,
        };
        runtime.import_checkpoints()?;
        for job in runtime.store.history()? {
            if job.status == Status::Complete {
                runtime.clean_completed(&job);
            }
        }
        Ok(runtime)
    }

    fn import_checkpoints(&self) -> Result<()> {
        let mut jobs = Vec::new();
        for entry in fs::read_dir(&self.work)? {
            let entry = entry?;
            let id = entry.file_name();
            if let Some(id) = id.to_str()
                && entry.path().join("job.json").is_file()
                && let Ok(job) = self.load_checkpoint(id)
            {
                jobs.push(job);
            }
        }
        self.store.import(&jobs)
    }

    pub fn voices(&self) -> Result<Vec<Voice>> {
        let folder = self.root.join("assets/voices");
        let mut entries: Vec<Voice> = serde_json::from_reader(
            File::open(folder.join("catalog.json"))
                .context("Không tìm thấy danh mục giọng tiếng Việt")?,
        )?;
        for voice in &mut entries {
            ensure!(
                voice.sample.file_name() == Some(voice.sample.as_os_str())
                    && voice
                        .sample
                        .extension()
                        .is_some_and(|extension| extension.eq_ignore_ascii_case("wav")),
                "Đường dẫn mẫu giọng không hợp lệ"
            );
            voice.sample = folder.join(&voice.sample);
        }
        Ok(entries)
    }

    pub fn voice_preferences(&self) -> Result<VoicePreferences> {
        let voices = self.voices()?;
        let legacy = self.store.voice()?;
        let male = self
            .store
            .setting("voice_male")?
            .or_else(|| {
                legacy
                    .as_ref()
                    .filter(|id| {
                        voices
                            .iter()
                            .any(|v| v.id == **id && v.gender == VoiceGender::Male)
                    })
                    .cloned()
            })
            .filter(|id| {
                voices
                    .iter()
                    .any(|v| v.id == *id && v.gender == VoiceGender::Male)
            })
            .unwrap_or_else(default_male_voice);
        let female = self
            .store
            .setting("voice_female")?
            .or_else(|| {
                legacy
                    .as_ref()
                    .filter(|id| {
                        voices
                            .iter()
                            .any(|v| v.id == **id && v.gender == VoiceGender::Female)
                    })
                    .cloned()
            })
            .filter(|id| {
                voices
                    .iter()
                    .any(|v| v.id == *id && v.gender == VoiceGender::Female)
            })
            .unwrap_or_else(default_female_voice);
        Ok(VoicePreferences { male, female })
    }

    pub fn set_voice_preferences(&self, male: &str, female: &str) -> Result<()> {
        let voices = self.voices()?;
        ensure!(
            voices
                .iter()
                .any(|voice| voice.id == male && voice.gender == VoiceGender::Male),
            "Giọng nam tiếng Việt không hợp lệ"
        );
        ensure!(
            voices
                .iter()
                .any(|voice| voice.id == female && voice.gender == VoiceGender::Female),
            "Giọng nữ tiếng Việt không hợp lệ"
        );
        self.store.set_voices(male, female)
    }

    pub fn voice_preference(&self) -> Result<String> {
        Ok(self.voice_preferences()?.male)
    }

    pub fn set_voice_preference(&self, id: &str) -> Result<()> {
        let voices = self.voices()?;
        let selected = voices
            .iter()
            .find(|voice| voice.id == id)
            .context("Giọng tiếng Việt không hợp lệ")?;
        let mut prefs = self.voice_preferences()?;
        match selected.gender {
            VoiceGender::Male => prefs.male = selected.id.clone(),
            VoiceGender::Female => prefs.female = selected.id.clone(),
        }
        self.store.set_voices(&prefs.male, &prefs.female)
    }

    pub fn use_filename_context(&self) -> Result<bool> {
        Ok(self.store.setting("use_filename_context")?.as_deref() == Some("1"))
    }

    pub fn set_use_filename_context(&self, enabled: bool) -> Result<()> {
        self.store
            .set_setting("use_filename_context", if enabled { "1" } else { "0" })
    }

    /// The saved cloud API settings, or blank defaults.
    pub fn cloud_settings(&self) -> Result<CloudSettings> {
        match self.store.setting(cloud::SETTING_NAME)? {
            Some(value) => {
                serde_json::from_str(&value).context("Cấu hình dịch cloud đã lưu không hợp lệ")
            }
            None => Ok(CloudSettings::default()),
        }
    }

    /// Check that the API answers (detecting its format), then save the settings with that format.
    pub fn save_cloud_settings(&self, settings: &CloudSettings) -> Result<CloudSettings> {
        let check = self.check_cloud(settings)?;
        ensure!(check.ok, "API chưa dùng được, chưa lưu: {}", check.message);
        let saved = CloudSettings {
            format: CloudFormat::from_detected(&check.format),
            ..settings.normalized()
        };
        self.store
            .set_setting(cloud::SETTING_NAME, &serde_json::to_string(&saved)?)?;
        Ok(saved)
    }

    /// Detect the API format, send one tiny request and list the models, with settings that may not be
    /// saved yet. The key reaches the worker through its environment, never its command line.
    pub fn check_cloud(&self, settings: &CloudSettings) -> Result<CloudCheck> {
        let settings = settings.normalized();
        settings.validate()?;
        let out = self.work.join(format!(
            "cloud-check-{}-{}.json",
            clock().as_nanos(),
            std::process::id()
        ));
        let python = self.python();
        let status = hidden(python)
            .current_dir(&self.root)
            .args(["-u", "backend/worker.py", "cloud-check", "--output"])
            .arg(&out)
            .env("PYTHONUTF8", "1")
            .env("DUB_SETTINGS_DB", self.store.path())
            .env("DUB_CLOUD_FORMAT", "auto")
            .env("DUB_CLOUD_BASE_URL", &settings.base_url)
            .env("DUB_CLOUD_API_KEY", &settings.api_key)
            .env("DUB_CLOUD_MODEL", &settings.model)
            .env(
                "DUB_CLOUD_MAX_CONCURRENT",
                settings.max_concurrent.to_string(),
            )
            .output();
        let result = match status {
            Ok(output) if output.status.success() && out.is_file() => {
                serde_json::from_reader(File::open(&out)?)
                    .context("Kết quả kiểm tra cloud không hợp lệ")
            }
            Ok(output) => {
                let stderr = String::from_utf8_lossy(&output.stderr);
                let detail = stderr
                    .trim()
                    .lines()
                    .last()
                    .unwrap_or("")
                    .replace(&settings.api_key, "***");
                Err(anyhow::anyhow!(
                    "Không chạy được bước kiểm tra kết nối cloud{}",
                    if detail.is_empty() {
                        String::new()
                    } else {
                        format!(": {detail}")
                    }
                ))
            }
            Err(error) => Err(error).context("Không chạy được Python"),
        };
        let _ = fs::remove_file(&out);
        result
    }

    /// Before a job uses the cloud: settings must exist and the API must answer now.
    fn ensure_cloud_ready(&self) -> Result<()> {
        let settings = self.cloud_settings()?;
        ensure!(
            settings.is_configured(),
            "Chưa cấu hình dịch cloud. Mở Cài đặt nâng cao để nhập Base URL, API key và model."
        );
        let check = self.check_cloud(&settings)?;
        ensure!(check.ok, "API dịch cloud chưa dùng được: {}", check.message);
        let detected = CloudFormat::from_detected(&check.format);
        if detected != settings.format {
            let updated = CloudSettings {
                format: detected,
                ..settings
            };
            self.store
                .set_setting(cloud::SETTING_NAME, &serde_json::to_string(&updated)?)?;
        }
        Ok(())
    }

    pub fn classify_filename_context(&self, source: &Path) -> Result<bool> {
        let Some(title) = media::source_title_hint(source) else {
            return Ok(false);
        };
        if !self
            .cloud_settings()
            .is_ok_and(|settings| settings.is_configured())
        {
            return Ok(false);
        }
        let out = self.work.join(format!(
            "title-check-{}-{}.json",
            clock().as_nanos(),
            std::process::id()
        ));
        let python = self.python();
        let mut command = hidden(python);
        command
            .current_dir(&self.root)
            .args(["-u", "backend/worker.py", "check-title", "--title"])
            .arg(&title)
            .arg("--output")
            .arg(&out)
            .env("PYTHONUTF8", "1")
            .env("HF_HUB_OFFLINE", "1")
            .env("DUB_SETTINGS_DB", self.store.path());
        let status = command.status();
        let result = if status.is_ok_and(|s| s.success()) && out.is_file() {
            let parsed: serde_json::Value = serde_json::from_reader(File::open(&out)?)?;
            parsed
                .get("use_title")
                .and_then(serde_json::Value::as_bool)
                .unwrap_or(false)
        } else {
            false
        };
        let _ = fs::remove_file(&out);
        Ok(result)
    }

    pub fn history(&self) -> Result<Vec<Job>> {
        let mut jobs = self.store.history()?;
        for job in &mut jobs {
            if let Ok(checkpoint) = self.load_checkpoint(&job.id) {
                *job = checkpoint;
            }
        }
        Ok(jobs)
    }

    pub fn create(&self, source: &Path) -> Result<Job> {
        self.create_with_options(source, self.use_filename_context()?, true)
    }

    pub fn create_with_options(
        &self,
        source: &Path,
        use_filename_context: bool,
        use_subtitles: bool,
    ) -> Result<Job> {
        self.create_with_profile(
            source,
            use_filename_context,
            use_subtitles,
            TranslationProfile::Auto,
        )
    }

    pub fn create_with_profile(
        &self,
        source: &Path,
        use_filename_context: bool,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
    ) -> Result<Job> {
        self.create_job(
            source,
            true,
            use_filename_context,
            use_subtitles,
            translation_profile,
        )
    }

    pub fn create_preview(&self, source: &Path) -> Result<Job> {
        self.create_job(source, false, false, false, TranslationProfile::Auto)
    }

    fn create_job(
        &self,
        source: &Path,
        full_source: bool,
        use_filename_context: bool,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
    ) -> Result<Job> {
        ensure!(
            source
                .extension()
                .is_some_and(|ext| ext.eq_ignore_ascii_case("mp4")),
            "Hãy chọn tệp MP4"
        );
        let filename = source.file_name().context("Thiếu tên video nguồn")?;
        let parent = source
            .parent()
            .filter(|path| !path.as_os_str().is_empty())
            .unwrap_or_else(|| Path::new("."))
            .canonicalize()
            .context("Không tìm thấy thư mục video nguồn")?;
        let source = parent.join(filename);
        let (source_length, source_modified) = fingerprint(&source)?;
        let id = format!("{:032}-{}", clock().as_nanos(), std::process::id());
        let dir = self.workspace(&id)?;
        let output = if full_source {
            let output = publish::output_path(&source)?;
            publish::ensure_available(&output)?;
            output
        } else {
            dir.join("Thuyet-minh-tieng-Viet-3-phut.mp4")
        };
        let prefs = if full_source {
            self.voice_preferences()?
        } else {
            VoicePreferences {
                male: default_male_voice(),
                female: default_female_voice(),
            }
        };
        let voice = prefs.male.clone();
        let male_voice = prefs.male;
        let female_voice = prefs.female;
        fs::create_dir(&dir)?;
        let job = Job {
            id,
            source,
            output,
            voice,
            male_voice,
            female_voice,
            use_filename_context,
            use_subtitles,
            translation_profile,
            description: None,
            status: Status::Ready,
            stage: Stage::Preview,
            progress: 0.0,
            message: "Sẵn sàng xử lý video".into(),
            checkpoint_at: clock().as_secs(),
            elapsed_ms: Some(0),
            elapsed_estimated: false,
            full_source,
            source_length,
            source_modified,
        };
        self.save(&job)?;
        Ok(job)
    }

    pub fn workspace(&self, id: &str) -> Result<PathBuf> {
        ensure!(
            !id.is_empty() && id.bytes().all(|byte| byte.is_ascii_digit() || byte == b'-'),
            "Mã công việc không hợp lệ"
        );
        Ok(self.work.join(id))
    }

    pub fn load(&self, id: &str) -> Result<Job> {
        match self.load_checkpoint(id) {
            Ok(job) => Ok(job),
            Err(error) => self.store.job(id)?.ok_or(error),
        }
    }

    fn load_checkpoint(&self, id: &str) -> Result<Job> {
        let path = self.workspace(id)?.join("job.json");
        let mut job: Job = serde_json::from_reader(
            File::open(&path).with_context(|| path.display().to_string())?,
        )?;
        ensure!(job.id == id, "Mã checkpoint không khớp");
        if job.elapsed_ms.is_none()
            && job.status == Status::Complete
            && let Ok(log) = fs::read_to_string(path.with_file_name("health.log"))
        {
            job.elapsed_ms = estimate_elapsed(&log);
            job.elapsed_estimated = job.elapsed_ms.is_some();
        }
        Ok(job)
    }

    pub fn latest(&self) -> Result<Option<Job>> {
        Ok(self
            .history()?
            .into_iter()
            .find(|job| job.full_source || job.status == Status::Complete))
    }

    fn save(&self, job: &Job) -> Result<()> {
        let dir = self.workspace(&job.id)?;
        let tmp = dir.join("job.json.tmp");
        let mut file = File::create(&tmp)?;
        serde_json::to_writer_pretty(&mut file, job)?;
        file.write_all(b"\n")?;
        file.sync_all()?;
        drop(file);
        fs::rename(&tmp, dir.join("job.json")).context("Không thể lưu checkpoint")?;
        self.store.save(job).context("Không thể lưu lịch sử chạy")
    }

    fn open_gpu_lock(&self) -> Result<File> {
        Ok(OpenOptions::new()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(self.work.join("gpu.lock"))?)
    }

    /// With `DUB_GPU_PIPELINE=1` a job holds `gpu.lock` only while a GPU stage runs, so several jobs may be
    /// started and one can translate on the cloud while another uses the GPU. Without it a job keeps the
    /// lock from start to finish (the default, and what the GUI relies on).
    fn gpu_pipeline() -> bool {
        gpu_pipeline_enabled(std::env::var_os("DUB_GPU_PIPELINE").as_deref())
    }

    /// Waits for the GPU lock, polling so that a pause request is honoured while queued.
    fn wait_for_gpu(&self, pause: &AtomicBool) -> Result<File> {
        let lock = self.open_gpu_lock()?;
        while fs2::FileExt::try_lock_exclusive(&lock).is_err() {
            ensure!(!pause.load(Ordering::Acquire), "Đã tạm dừng khi chờ GPU");
            thread::sleep(Duration::from_millis(500));
        }
        Ok(lock)
    }

    pub fn start(&self, job: Job) -> Result<RunningJob> {
        let lock = if Self::gpu_pipeline() {
            None
        } else {
            let lock = self.open_gpu_lock()?;
            fs2::FileExt::try_lock_exclusive(&lock).context("Đang có một công việc sử dụng GPU")?;
            Some(lock)
        };
        let job = self.load(&job.id)?;
        ensure!(job.status != Status::Complete, "Công việc đã hoàn tất");
        // Translation and the description run on the cloud model: check before hours of GPU work.
        if job.stage.index() <= Stage::Describe.index() {
            self.ensure_cloud_ready()?;
        }
        if job.stage != Stage::Export {
            publish::ensure_available(&job.output)?;
        }
        ensure!(
            fingerprint(&job.source)? == (job.source_length, job.source_modified),
            "Video nguồn đã đổi. Hãy tạo công việc mới"
        );
        let runtime = self.clone();
        let pause = Arc::new(AtomicBool::new(false));
        let signal = pause.clone();
        let worker = thread::Builder::new()
            .name("dubbing-worker".into())
            .spawn(move || {
                let _lock = lock;
                runtime.execute(job, &signal);
            })?;
        Ok(RunningJob { pause, worker })
    }

    /// Run an isolated stage against artifacts in an existing job, without changing its checkpoint.
    pub fn verify_stage(&self, id: &str, stage: Stage) -> Result<PathBuf> {
        let lock = OpenOptions::new()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(self.work.join("gpu.lock"))?;
        fs2::FileExt::try_lock_exclusive(&lock).context("Đang có một công việc sử dụng GPU")?;
        let job = self.load(id)?;
        let base = self.workspace(id)?;
        let dir = base.join(format!("verify-{}-{}", stage.slug(), clock().as_nanos()));
        fs::create_dir(&dir)?;
        let pause = AtomicBool::new(false);
        let mut observer = |p: Option<f32>, text: &str| {
            if p.is_some() || !text.is_empty() {
                println!("{p:?} {text}");
            }
            Ok(())
        };
        let log = dir.join("verify.log");
        self.run_stage(
            &job,
            stage,
            &base,
            &dir,
            &mut Reporter {
                pause: &pause,
                log: &log,
                notify: &mut observer,
            },
        )?;
        Ok(dir)
    }

    fn execute(&self, mut job: Job, pause: &AtomicBool) {
        job.elapsed_estimated |= job.elapsed_ms.is_none() && job.status != Status::Ready;
        let timer = JobTimer {
            previous_ms: job.elapsed_ms.unwrap_or(0),
            started: Instant::now(),
        };
        let result = self.execute_inner(&mut job, pause, &timer);
        if let Err(error) = result {
            let paused = pause.load(Ordering::Acquire);
            job.status = if paused {
                Status::Paused
            } else {
                Status::Failed
            };
            job.message = if paused {
                "Đã tạm dừng. Có thể tiếp tục từ bước hiện tại.".into()
            } else {
                format!("{error:#}")
            };
            job.checkpoint_at = clock().as_secs();
            timer.record(&mut job);
            if let Err(save_error) = self.save(&job) {
                eprintln!("Checkpoint: {save_error:#}. Job: {error:#}");
            }
        } else {
            self.clean_completed(&job);
        }
    }

    fn clean_completed(&self, job: &Job) {
        // Runs only after every stage finished and the MP4 is published: a paused or failed job keeps its
        // intermediates. Set DUB_CLEANUP_COMPLETED=0 to keep them while debugging quality.
        if !cleanup_enabled(std::env::var_os("DUB_CLEANUP_COMPLETED").as_deref()) {
            return;
        }
        if job.full_source
            && publish::output_path(&job.source).is_ok_and(|path| path == job.output)
            && job.output.is_file()
            && let Err(error) = self
                .workspace(&job.id)
                .and_then(|dir| cleanup::completed(&dir))
        {
            let _ = self.health(Some(&job.id), &format!("cleanup pending: {error:#}"));
        }
    }

    fn execute_inner(&self, job: &mut Job, pause: &AtomicBool, timer: &JobTimer) -> Result<()> {
        let dir = self.workspace(&job.id)?;
        for stage in Stage::ALL.into_iter().skip(job.stage.index()) {
            job.stage = stage;
            let _gpu = if Self::gpu_pipeline() && stage_uses_gpu(stage) {
                job.message = "Đang chờ GPU".into();
                self.save(job)?;
                Some(self.wait_for_gpu(pause)?)
            } else {
                None
            };
            job.status = Status::Running;
            job.progress = stage.index() as f32 / Stage::ALL.len() as f32;
            job.message = stage.label().into();
            job.checkpoint_at = clock().as_secs();
            timer.record(job);
            self.save(job)?;
            let started = Instant::now();
            let mut last_save = started;
            let mut checkpoint = started;
            let mut last_activity = started;
            let mut last_message = job.message.clone();
            let snapshot = job.clone();
            let log = dir.join(format!("{}.log", stage.slug()));
            let mut notify = |fraction: Option<f32>, message: &str| -> Result<()> {
                if let Some(progress) = fraction {
                    job.progress = job.progress.max(
                        (stage.index() as f32 + progress.clamp(0.0, 0.99))
                            / Stage::ALL.len() as f32,
                    );
                    last_activity = Instant::now();
                }
                if !message.is_empty() {
                    last_message = message.to_owned();
                    last_activity = Instant::now();
                }
                let stale = last_activity.elapsed() >= CHECKPOINT_INTERVAL;
                job.message = if stale {
                    format!(
                        "Chưa có tiến độ mới trong {} giây. Có thể tạm dừng rồi thử lại.",
                        last_activity.elapsed().as_secs()
                    )
                } else {
                    last_message.clone()
                };
                if checkpoint.elapsed() >= CHECKPOINT_INTERVAL {
                    job.checkpoint_at = clock().as_secs();
                    self.health(
                        Some(&job.id),
                        &format!(
                            "process stage={} elapsed={}s no_progress={}s stale={stale}",
                            stage.slug(),
                            started.elapsed().as_secs(),
                            last_activity.elapsed().as_secs()
                        ),
                    )?;
                    checkpoint = Instant::now();
                }
                if last_save.elapsed() >= Duration::from_secs(1) {
                    timer.record(job);
                    self.save(job)?;
                    last_save = Instant::now();
                }
                Ok(())
            };
            let mut reporter = Reporter {
                pause,
                log: &log,
                notify: &mut notify,
            };
            reporter.say("")?;
            self.run_stage(&snapshot, stage, &dir, &dir, &mut reporter)
                .with_context(|| stage.label())?;
            if stage == Stage::Describe {
                job.description = Some(media::read_description(&dir.join("description.json"))?);
            }
            self.health(
                Some(&job.id),
                &format!(
                    "finished {} {:.3}s",
                    stage.slug(),
                    started.elapsed().as_secs_f64()
                ),
            )?;
        }
        job.status = Status::Complete;
        job.progress = 1.0;
        job.message = "Video thuyết minh đã sẵn sàng".into();
        job.checkpoint_at = clock().as_secs();
        timer.record(job);
        self.save(job)
    }

    fn health(&self, id: Option<&str>, message: &str) -> Result<()> {
        let dir = id
            .map(|id| self.workspace(id))
            .transpose()?
            .unwrap_or_else(|| self.work.clone());
        let line = format!("{} {message}\n", clock().as_secs());
        let mut log = OpenOptions::new()
            .create(true)
            .append(true)
            .open(dir.join("health.log"))?;
        log.write_all(line.as_bytes())?;
        Ok(())
    }

    pub fn ui_heartbeat(&self, id: Option<&str>, frame_age: Duration) -> Result<()> {
        self.health(
            id,
            &format!(
                "ui frame_age_ms={} stale={}",
                frame_age.as_millis(),
                frame_age >= CHECKPOINT_INTERVAL
            ),
        )
    }

    fn ffmpeg(&self) -> std::process::Command {
        let mut command = hidden(self.tool(&self.settings.ffmpeg, "ffmpeg"));
        command.args([
            "-hide_banner",
            "-nostdin",
            "-y",
            "-nostats",
            "-progress",
            "pipe:1",
        ]);
        command
    }

    fn probe(&self) -> std::process::Command {
        hidden(self.tool(&self.settings.ffprobe, "ffprobe"))
    }

    /// `DUB_PYTHON`, `local-runtime.json`, the runtime the first-run setup made, then a checkout's `.venv`.
    fn python(&self) -> PathBuf {
        std::env::var_os("DUB_PYTHON")
            .map(PathBuf::from)
            .or_else(|| self.settings.python.clone())
            .unwrap_or_else(|| self.layout.python())
    }

    /// Where an installed copy keeps the models its workers read offline.
    fn model_environment(&self, command: &mut std::process::Command) {
        if let Some(home) = self.layout.hf_home() {
            command.env("HF_HOME", home);
        }
        if self.layout.installed {
            // Everything that grows stays out of the install folder, so an update replaces only code.
            command.env("DUB_SERIES_DIR", self.work.join("series"));
            if let Some(models) = &self.layout.models {
                command.env("DUB_OCR_KEYS_DIR", models.join("ocr-keys"));
            }
        }
        if let Some(models) = self
            .settings
            .separator_models
            .clone()
            .or_else(|| self.layout.separator_models())
        {
            command.env("DUB_SEPARATOR_MODELS", models);
        }
    }

    /// A tool named in `local-runtime.json`, else the one the installer put in `bin/`, else the one on PATH.
    fn tool(&self, configured: &Option<PathBuf>, name: &str) -> PathBuf {
        configured.clone().unwrap_or_else(|| {
            let bundled = self.root.join("bin").join(format!("{name}.exe"));
            if bundled.is_file() {
                bundled
            } else {
                PathBuf::from(name)
            }
        })
    }

    fn model(&self, mode: &str, input: &Path, output: &Path) -> std::process::Command {
        let python = self.python();
        let mut command = hidden(python);
        command
            .current_dir(&self.root)
            .args(["-u", "backend/worker.py", mode, "--input"])
            .arg(input)
            .arg("--output")
            .arg(output)
            .env("PYTHONUTF8", "1")
            .env("HF_HUB_OFFLINE", "1")
            .env("DUB_SETTINGS_DB", self.store.path());
        self.model_environment(&mut command);
        command
    }
}
#[cfg(test)]
mod gpu_pipeline_tests {
    use super::{Stage, gpu_pipeline_enabled, stage_uses_gpu};
    use std::ffi::OsStr;

    #[test]
    fn pipeline_is_opt_in() {
        assert!(!gpu_pipeline_enabled(None));
        assert!(!gpu_pipeline_enabled(Some(OsStr::new("0"))));
        assert!(gpu_pipeline_enabled(Some(OsStr::new("1"))));
    }

    #[test]
    fn only_cloud_and_light_stages_release_the_gpu() {
        let cloud: Vec<_> = Stage::ALL
            .into_iter()
            .filter(|s| !stage_uses_gpu(*s))
            .collect();
        assert_eq!(cloud, [Stage::Preview, Stage::Translate, Stage::Describe]);
    }
}
#[cfg(test)]
mod cleanup_default_tests {
    use super::cleanup_enabled;
    use std::ffi::OsStr;

    #[test]
    fn finished_jobs_are_cleaned_unless_switched_off() {
        assert!(cleanup_enabled(None));
        assert!(cleanup_enabled(Some(OsStr::new("1"))));
        assert!(cleanup_enabled(Some(OsStr::new(""))));
        assert!(!cleanup_enabled(Some(OsStr::new("0"))));
    }
}
#[cfg(test)]
mod profile_tests {
    use super::*;

    #[test]
    fn reads_legacy_job_and_round_trips_explicit_profile() {
        let legacy = serde_json::json!({
            "id": "sample", "source": "sample.mp4", "output": "result.mp4",
            "status": "Ready", "stage": "Preview", "progress": 0,
            "message": "", "checkpoint_at": 0, "source_length": 1024, "source_modified": 0
        });
        let mut job: Job = serde_json::from_value(legacy).unwrap();
        assert_eq!(job.translation_profile, TranslationProfile::Auto);
        job.translation_profile = TranslationProfile::Historical;
        let restored: Job = serde_json::from_str(&serde_json::to_string(&job).unwrap()).unwrap();
        assert_eq!(restored.translation_profile, TranslationProfile::Historical);
        assert!(
            serde_json::to_string(&job)
                .unwrap()
                .contains("\"translation_profile\":\"historical\"")
        );
    }

    #[test]
    fn every_profile_round_trips_and_maps_to_a_backend_profile() {
        let backend = ["auto", "tien-hiep", "co-trang", "xuyen-khong", "hien-dai"];
        for (profile, expected) in TranslationProfile::ALL.into_iter().zip(backend) {
            let text = serde_json::to_string(&profile).unwrap();
            assert_eq!(
                serde_json::from_str::<TranslationProfile>(&text).unwrap(),
                profile
            );
            assert_eq!(profile.env_value(), expected);
            assert!(!profile.label().is_empty());
        }
    }
}
