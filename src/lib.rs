pub mod auto_resume;
mod cleanup;
pub mod cloud;
pub mod layout;
mod media;
mod mix;
mod process;
pub mod project;
mod publish;
pub mod setup;
mod store;

use anyhow::{Context, Result, ensure};
pub use cloud::{CloudCheck, CloudFormat, CloudSettings};
pub use layout::Layout;
use process::{Reporter, hidden};
use serde::{Deserialize, Serialize};
use std::{
    collections::BTreeMap,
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
pub const PENDING_SYNC_MESSAGE: &str = "Đã xuất video, chưa đồng bộ hồ sơ phim";
pub const PREVIEW_SECONDS: f64 = 180.0;

/// The narrator every line is read with unless the user picks another: Hải Đăng, a deep warm male
/// preset (see `backend/voices.py`, which must name the same one).
pub fn default_voice() -> String {
    "hai-dang".into()
}

/// Folder of a job that holds the voice files of `voice`. Each voice keeps its own, so choosing another voice
/// never overwrites the audio of the earlier one.
pub fn voice_folder(voice: &str) -> String {
    format!("voice-{voice}")
}

/// Jobs made before the voice folder carried the voice name wrote to `voice`.
fn legacy_voice_folder() -> String {
    "voice".into()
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

#[derive(Debug, Copy, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum Stage {
    Preview,
    Separate,
    Asr,
    Translate,
    Voice,
    #[serde(alias = "Describe")]
    Export,
}
impl Stage {
    pub const ALL: [Self; 6] = [
        Self::Preview,
        Self::Separate,
        Self::Asr,
        Self::Translate,
        Self::Voice,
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
            Self::Voice => "Tạo giọng thuyết minh",
            Self::Export => "Trộn 3-stem và xuất MP4",
        }
    }
    fn slug(self) -> &'static str {
        ["preview", "separate", "asr", "translate", "voice", "export"][self.index()]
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
    pub stage_elapsed_ms: BTreeMap<String, u64>,
    #[serde(default)]
    pub elapsed_estimated: bool,
    #[serde(default)]
    pub full_source: bool,
    /// The one narrator voice of every line. Jobs saved with a male and a female voice keep the male one here.
    #[serde(default = "default_voice")]
    pub voice: String,
    #[serde(default = "legacy_voice_folder")]
    pub voice_folder: String,
    /// Videos exported earlier from the same job with another voice, oldest first.
    #[serde(default)]
    pub earlier_outputs: Vec<PathBuf>,
    #[serde(default)]
    pub use_subtitles: bool,
    #[serde(default)]
    pub translation_profile: TranslationProfile,
    #[serde(default)]
    pub description: Option<String>,
    #[serde(default)]
    pub project_id: Option<String>,
    #[serde(default)]
    pub episode_order: Option<u32>,
    #[serde(default)]
    pub project_sync_pending: bool,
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

fn parse_stage_elapsed(log: &str) -> BTreeMap<String, u64> {
    let mut times = BTreeMap::new();
    for line in log.lines() {
        let mut fields = line.split_whitespace();
        if let (Some(_), Some("finished"), Some(stage), Some(seconds)) =
            (fields.next(), fields.next(), fields.next(), fields.next())
            && Stage::ALL.into_iter().any(|item| item.slug() == stage)
            && let Some(seconds) = seconds
                .strip_suffix('s')
                .and_then(|value| value.parse::<f64>().ok())
            && seconds.is_finite()
            && seconds >= 0.0
        {
            times.insert(stage.to_string(), (seconds * 1000.0).round() as u64);
        }
    }
    times
}

fn estimate_elapsed(log: &str) -> Option<u64> {
    let parsed = parse_stage_elapsed(log);
    let mut times = [None; Stage::ALL.len()];
    for stage in Stage::ALL {
        times[stage.index()] = parsed.get(stage.slug()).copied();
    }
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

/// Translation only calls the cloud model; every other stage can use the GPU.
fn stage_uses_gpu(stage: Stage) -> bool {
    !matches!(stage, Stage::Preview | Stage::Translate)
}

fn gpu_pipeline_enabled(value: Option<&std::ffi::OsStr>) -> bool {
    value == Some(std::ffi::OsStr::new("1"))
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

    /// The narrator voice for the next video: the one chosen in the settings, or the default.
    pub fn voice_preference(&self) -> Result<String> {
        let voices = self.voices()?;
        Ok(self
            .store
            .narrator()?
            .filter(|id| voices.iter().any(|voice| voice.id == *id))
            .unwrap_or_else(default_voice))
    }

    pub fn set_voice_preference(&self, id: &str) -> Result<()> {
        ensure!(
            self.voices()?.iter().any(|voice| voice.id == id),
            "Giọng tiếng Việt không hợp lệ"
        );
        self.store.set_narrator(id)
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
    pub fn ensure_cloud_ready(&self) -> Result<()> {
        let settings = self.cloud_settings()?;
        ensure!(
            settings.is_configured(),
            "Chưa cấu hình dịch cloud. Mở File → Cài đặt để nhập Base URL, API key và model."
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
        self.create_with_options(source, true)
    }

    pub fn create_with_options(&self, source: &Path, use_subtitles: bool) -> Result<Job> {
        self.create_with_profile(source, use_subtitles, TranslationProfile::Auto)
    }

    pub fn create_with_profile(
        &self,
        source: &Path,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
    ) -> Result<Job> {
        self.create_job(source, true, use_subtitles, translation_profile, None, None)
    }

    pub fn create_in_project(
        &self,
        project_id: &str,
        source: &Path,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
    ) -> Result<Job> {
        let project = self
            .store
            .get_project(project_id)?
            .context("Không tìm thấy Project")?;
        let mut existing = self.store.jobs_for_project(project_id)?;
        existing.sort_by_key(|j| j.episode_order);
        for prior in existing.iter().filter(|j| j.status == Status::Complete) {
            if project::sync_pending(&self.workspace(&prior.id)?)? {
                self.retry_project_sync(&prior.id).with_context(|| {
                    format!(
                        "Chưa đồng bộ hồ sơ tập {}. Thử lại trước khi dịch tập mới",
                        prior.id
                    )
                })?;
            }
        }
        let order = u32::try_from(existing.len() + 1).unwrap_or(u32::MAX);
        self.create_job(
            source,
            true,
            use_subtitles,
            translation_profile,
            Some(project.id),
            Some(order),
        )
    }

    pub fn list_projects(&self) -> Result<Vec<project::Project>> {
        self.store.list_projects()
    }

    pub fn get_project(&self, id: &str) -> Result<Option<project::Project>> {
        self.store.get_project(id)
    }

    pub fn create_project(
        &self,
        name: &str,
        genre: TranslationProfile,
        default_voice: Option<&str>,
        use_subtitles: bool,
        use_vision_refs: bool,
        notes: &str,
    ) -> Result<project::Project> {
        let trimmed = name.trim();
        ensure!(!trimmed.is_empty(), "Tên Project không được để trống");
        let now = clock().as_secs();
        let id = format!("proj-{}-{}", clock().as_nanos(), std::process::id());
        let voice = default_voice
            .map(ToOwned::to_owned)
            .unwrap_or_else(|| self.voice_preference().unwrap_or_else(|_| crate::default_voice()));
        let proj = project::Project {
            id: id.clone(),
            name: trimmed.to_string(),
            genre,
            default_voice: voice,
            update_policy: project::ProjectUpdatePolicy::AutoMergeSafe,
            use_subtitles,
            use_vision_refs,
            notes: notes.trim().to_string(),
            created_at: now,
            updated_at: now,
        };
        self.store.save_project(&proj)?;
        let mut bible = project::ProjectBible::empty(&id);
        if !proj.notes.is_empty() {
            bible.story_memory.rolling_summary = proj.notes.clone();
        }
        let expected = bible.advance_revision();
        project::save_bible(&self.work, &id, &bible, &expected)?;
        Ok(proj)
    }

    pub fn update_project(&self, mut proj: project::Project) -> Result<project::Project> {
        proj.updated_at = clock().as_secs();
        self.store.save_project(&proj)?;
        Ok(proj)
    }

    pub fn project_jobs(&self, project_id: &str) -> Result<Vec<Job>> {
        self.store.jobs_for_project(project_id)
    }

    pub fn load_project_bible(&self, project_id: &str) -> Result<project::ProjectBible> {
        project::load_bible(&self.work, project_id)
    }

    pub fn project_dir(&self, project_id: &str) -> Result<PathBuf> {
        project::project_dir(&self.work, project_id)
    }

    pub fn save_project_bible(
        &self,
        project_id: &str,
        bible: &project::ProjectBible,
        expected: &str,
    ) -> Result<()> {
        project::save_bible(&self.work, project_id, bible, expected)?;
        if let Some(mut proj) = self.store.get_project(project_id)? {
            proj.updated_at = clock().as_secs();
            self.store.save_project(&proj)?;
        }
        Ok(())
    }

    pub fn create_preview(&self, source: &Path) -> Result<Job> {
        self.create_job(source, false, false, TranslationProfile::Auto, None, None)
    }

    fn create_job(
        &self,
        source: &Path,
        full_source: bool,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
        project_id: Option<String>,
        episode_order: Option<u32>,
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
        let voice = if full_source {
            self.voice_preference()?
        } else {
            default_voice()
        };
        fs::create_dir(&dir)?;
        let job = Job {
            id,
            source,
            output,
            voice_folder: voice_folder(&voice),
            voice,
            earlier_outputs: Vec::new(),
            use_subtitles,
            translation_profile,
            description: None,
            project_id,
            episode_order,
            project_sync_pending: false,
            status: Status::Ready,
            stage: Stage::Preview,
            progress: 0.0,
            message: "Sẵn sàng xử lý video".into(),
            checkpoint_at: clock().as_secs(),
            elapsed_ms: Some(0),
            stage_elapsed_ms: BTreeMap::new(),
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
        if (job.elapsed_ms.is_none() || job.stage_elapsed_ms.is_empty())
            && job.status == Status::Complete
            && let Ok(log) = fs::read_to_string(path.with_file_name("health.log"))
        {
            if job.stage_elapsed_ms.is_empty() {
                job.stage_elapsed_ms = parse_stage_elapsed(&log);
            }
            if job.elapsed_ms.is_none() {
                job.elapsed_ms = estimate_elapsed(&log);
                job.elapsed_estimated = job.elapsed_ms.is_some();
            }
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
        // Translation runs on the cloud model: check before hours of GPU work.
        if job.stage.index() <= Stage::Translate.index() {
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

    /// Makes a finished job read with another voice: the next run starts at the voice step and goes on through
    /// the mix to a new MP4. The translation, the stems and the old video stay as they are; the old video is
    /// listed in `earlier_outputs`. Returns the job ready to `start`.
    pub fn restart_with_voice(&self, id: &str, voice: &str) -> Result<Job> {
        ensure!(
            self.voices()?.iter().any(|item| item.id == voice),
            "Giọng tiếng Việt không hợp lệ"
        );
        let mut job = self.load(id)?;
        ensure!(
            job.status == Status::Complete,
            "Chỉ đổi giọng được khi video đã xuất xong"
        );
        ensure!(
            job.voice != voice,
            "Video này đã đọc bằng giọng đó. Hãy chọn giọng khác"
        );
        let dir = self.workspace(id)?;
        // `translation.json` is preserved in Group 1 debug files. Stems live in the user temp cache
        // (or legacy job dir) and are auto-regenerated from `job.source` if the temp folder was cleared.
        ensure!(
            dir.join("translation.json").is_file(),
            "Công việc không còn translation.json (đã bị dọn hoặc xóa), nên không đọc lại bằng giọng khác được. Hãy thuyết minh lại video"
        );
        let stem_dir = cleanup::stem_cache_dir(id);
        let has_stems = (dir.join("backing.wav").is_file() && dir.join("vocals.wav").is_file())
            || (stem_dir.join("backing.wav").is_file() && stem_dir.join("vocals.wav").is_file());
        if !has_stems {
            ensure!(
                job.source.is_file(),
                "Không còn tệp tách nhạc trong thư mục tạm và cũng không tìm thấy video nguồn {}, nên không đọc lại bằng giọng khác được.",
                job.source.display()
            );
        }
        let first_output = if job.full_source {
            publish::output_path(&job.source)?
        } else {
            dir.join("Thuyet-minh-tieng-Viet-3-phut.mp4")
        };
        let output = publish::variant_path(&first_output, voice)?;
        if job.output.is_file() && !job.earlier_outputs.contains(&job.output) {
            job.earlier_outputs.push(job.output.clone());
        }
        job.output = output;
        job.voice = voice.into();
        job.voice_folder = voice_folder(voice);
        job.stage = Stage::Voice;
        job.status = Status::Ready;
        job.progress = Stage::Voice.index() as f32 / Stage::ALL.len() as f32;
        job.message = "Sẵn sàng đọc lại bằng giọng mới".into();
        job.checkpoint_at = clock().as_secs();
        self.save(&job)?;
        self.health(Some(id), &format!("restart from voice stage voice={voice}"))?;
        Ok(job)
    }

    /// `restart_with_voice` and `start` in one step. When the run cannot start (another job holds the GPU, the
    /// source video changed, the cloud is not set up) the finished job is put back as it was.
    pub fn start_with_voice(&self, id: &str, voice: &str) -> Result<(Job, RunningJob)> {
        let before = self.load(id)?;
        let job = self.restart_with_voice(id, voice)?;
        match self.start(job.clone()) {
            Ok(running) => Ok((job, running)),
            Err(error) => {
                self.save(&before)?;
                Err(error)
            }
        }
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

    fn sync_episode(&self, job: &Job) -> Result<()> {
        let dir = self.workspace(&job.id)?;
        if !project::sync_pending(&dir)? {
            return Ok(());
        }
        let pid = job.project_id.as_deref().context("Thiếu mã Project")?;
        let project = project::project_dir(&self.work, pid)?;
        let output = self
            .model("sync-project", &dir.join("project-sync.json"), &project)
            .env("DUB_PROJECT_ID", pid)
            .env("DUB_EPISODE_ID", &job.id)
            .output()?;
        ensure!(
            output.status.success(),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        ensure!(!project::sync_pending(&dir)?, "Đồng bộ chưa hoàn tất");
        Ok(())
    }

    pub fn retry_project_sync(&self, id: &str) -> Result<()> {
        let mut job = self.load(id)?;
        ensure!(job.status == Status::Complete, "Hãy chờ xuất video xong");
        ensure!(
            self.workspace(id)?.join("project-sync.json").is_file(),
            "Không có yêu cầu đồng bộ"
        );
        self.sync_episode(&job)?;
        job.project_sync_pending = false;
        job.message = "Video thuyết minh đã sẵn sàng".into();
        self.save(&job)
    }

    fn clean_completed(&self, job: &Job) {
        if cleanup::LOCKED {
            return;
        }
        if job.full_source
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
                    job.progress = job.progress.max(stage_progress(stage, progress));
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
            let stage_ms = u64::try_from(started.elapsed().as_millis()).unwrap_or(u64::MAX);
            job.stage_elapsed_ms.insert(stage.slug().into(), stage_ms);
            job.checkpoint_at = clock().as_secs();
            timer.record(job);
            self.save(job)?;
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
        job.project_sync_pending = false;
        job.message = match self.sync_episode(job) {
            Ok(()) => "Video thuyết minh đã sẵn sàng".into(),
            Err(error) => {
                let _ = self.health(Some(&job.id), &format!("Project Bible pending: {error:#}"));
                job.project_sync_pending = true;
                PENDING_SYNC_MESSAGE.into()
            }
        };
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

fn stage_progress(stage: Stage, fraction: f32) -> f32 {
    ((stage.index() as f32 + fraction.clamp(0.0, 0.99)) / Stage::ALL.len() as f32).min(0.99)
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
        assert_eq!(cloud, [Stage::Preview, Stage::Translate]);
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
#[cfg(test)]
mod voice_tests {
    use super::*;

    const CATALOG: &str = r#"[
        {"id":"hai-dang","name":"Hải Đăng","gender":"male","sample":"a.wav"},
        {"id":"mai-anh","name":"Mai Anh","gender":"female","sample":"b.wav"},
        {"id":"quang-son","name":"Quang Sơn","gender":"male","sample":"c.wav"}
    ]"#;

    struct Fixture {
        root: PathBuf,
        runtime: Runtime,
    }

    impl Fixture {
        fn new(name: &str) -> Self {
            let root =
                std::env::temp_dir().join(format!("pha-ngu-voice-{name}-{}", std::process::id()));
            let _ = fs::remove_dir_all(&root);
            fs::create_dir_all(root.join("assets/voices")).unwrap();
            fs::write(root.join("assets/voices/catalog.json"), CATALOG).unwrap();
            let work = root.join("work");
            fs::create_dir_all(&work).unwrap();
            let layout = Layout::resolve(&root, Some(work.clone().into_os_string()), None);
            let runtime = Runtime {
                root: root.clone(),
                work: work.clone(),
                layout,
                settings: Settings::default(),
                store: store::Store::initialize(&work).unwrap(),
            };
            Self { root, runtime }
        }

        /// A finished full-length job whose video sits beside `phim.mp4`.
        fn finished_job(&self, id: &str) -> Job {
            let source = self.root.join("phim.mp4");
            fs::write(&source, b"source").unwrap();
            let output = publish::output_path(&source).unwrap();
            fs::write(&output, b"first video").unwrap();
            let dir = self.runtime.workspace(id).unwrap();
            fs::create_dir_all(dir.join("voice")).unwrap();
            for file in [
                "translation.json",
                "original.wav",
                "backing.wav",
                "vocals.wav",
            ] {
                fs::write(dir.join(file), "[]").unwrap();
            }
            fs::write(dir.join("description.json"), r#"{"description":"Mô tả"}"#).unwrap();
            let job = Job {
                id: id.into(),
                source,
                output,
                status: Status::Complete,
                stage: Stage::Export,
                progress: 1.0,
                message: "xong".into(),
                checkpoint_at: 1,
                elapsed_ms: Some(1000),
                stage_elapsed_ms: BTreeMap::new(),
                elapsed_estimated: false,
                full_source: true,
                voice: "hai-dang".into(),
                voice_folder: voice_folder("hai-dang"),
                earlier_outputs: Vec::new(),
                use_subtitles: false,
                translation_profile: TranslationProfile::Auto,
                project_id: None,
                episode_order: None,
                project_sync_pending: false,
                description: Some("Mô tả".into()),
                source_length: 6,
                source_modified: 0,
            };
            self.runtime.save(&job).unwrap();
            job
        }
    }

    impl Drop for Fixture {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.root);
        }
    }

    #[test]
    fn legacy_job_with_filename_context_still_loads() {
        let legacy = serde_json::json!({
            "id": "legacy-1",
            "source": "sample.mp4",
            "output": "result.mp4",
            "status": "Complete",
            "stage": "Export",
            "progress": 1.0,
            "message": "xong",
            "checkpoint_at": 1,
            "use_filename_context": true,
            "source_length": 6,
            "source_modified": 0
        });
        let job: Job = serde_json::from_value(legacy).unwrap();
        assert_eq!(job.id, "legacy-1");
    }

    #[test]
    fn one_voice_is_the_default_and_only_catalogue_voices_can_be_chosen() {
        let fixture = Fixture::new("choice");
        let runtime = &fixture.runtime;
        assert_eq!(runtime.voice_preference().unwrap(), "hai-dang");
        // A stored two-voice setting from the old design is ignored, not read as a choice.
        runtime.store.set_setting("voice", "mai-anh").unwrap();
        assert_eq!(runtime.voice_preference().unwrap(), "hai-dang");
        runtime.set_voice_preference("quang-son").unwrap();
        assert_eq!(runtime.voice_preference().unwrap(), "quang-son");
        assert!(runtime.set_voice_preference("không-có").is_err());
        runtime.store.set_narrator("đã-bị-xóa").unwrap();
        assert_eq!(runtime.voice_preference().unwrap(), "hai-dang");
    }

    #[test]
    fn a_job_saved_with_two_voices_still_loads_and_keeps_its_old_voice_folder() {
        let old = serde_json::json!({
            "id": "1", "source": "a.mp4", "output": "b.mp4", "status": "Complete", "stage": "Export",
            "progress": 1, "message": "", "checkpoint_at": 0, "source_length": 1, "source_modified": 0,
            "voice": "hai-dang", "male_voice": "hai-dang", "female_voice": "truc-ly"
        });
        let job: Job = serde_json::from_value(old).unwrap();
        assert_eq!(job.voice, "hai-dang");
        assert_eq!(job.voice_folder, "voice");
        assert!(job.earlier_outputs.is_empty());
    }

    #[test]
    fn a_new_voice_restarts_a_finished_job_at_the_voice_step_and_keeps_the_first_video() {
        let fixture = Fixture::new("restart");
        let job = fixture.finished_job("1");
        let first = job.output.clone();

        let restarted = fixture
            .runtime
            .restart_with_voice("1", "quang-son")
            .unwrap();
        assert_eq!(restarted.stage, Stage::Voice);
        assert_eq!(restarted.status, Status::Ready);
        assert_eq!(restarted.voice, "quang-son");
        assert_eq!(restarted.voice_folder, "voice-quang-son");
        assert_eq!(restarted.earlier_outputs, vec![first.clone()]);
        assert_ne!(restarted.output, first);
        assert!(
            restarted
                .output
                .to_string_lossy()
                .ends_with("_thuyetminh_quang-son.mp4")
        );
        assert_eq!(fs::read(&first).unwrap(), b"first video");
        // The earlier voice folder is untouched and the saved checkpoint is what the worker will load.
        assert!(
            fixture
                .runtime
                .workspace("1")
                .unwrap()
                .join("voice")
                .is_dir()
        );
        let saved = fixture.runtime.load("1").unwrap();
        assert_eq!((saved.stage, saved.status), (Stage::Voice, Status::Ready));
    }

    #[test]
    fn a_job_without_its_intermediate_files_cannot_be_read_again_and_stays_finished() {
        let fixture = Fixture::new("cleaned");
        fixture.finished_job("1");
        let dir = fixture.runtime.workspace("1").unwrap();
        fs::remove_file(dir.join("translation.json")).unwrap();
        let error = fixture
            .runtime
            .restart_with_voice("1", "quang-son")
            .unwrap_err();
        assert!(format!("{error:#}").contains("translation.json"));
        let saved = fixture.runtime.load("1").unwrap();
        assert_eq!(
            (saved.status, saved.voice.as_str()),
            (Status::Complete, "hai-dang")
        );
    }

    #[test]
    fn revoice_allows_missing_temp_stems_when_source_and_translation_exist() {
        let fixture = Fixture::new("regen-stems");
        fixture.finished_job("1");
        let dir = fixture.runtime.workspace("1").unwrap();
        for f in ["original.wav", "backing.wav", "vocals.wav"] {
            fs::remove_file(dir.join(f)).unwrap();
        }
        let restarted = fixture.runtime.restart_with_voice("1", "quang-son").unwrap();
        assert_eq!(
            (restarted.stage, restarted.status, restarted.voice.as_str()),
            (Stage::Voice, Status::Ready, "quang-son")
        );
    }

    #[test]
    fn a_run_that_cannot_start_leaves_the_finished_job_as_it_was() {
        let fixture = Fixture::new("rollback");
        // The fixture's source fingerprint does not match the file, so `start` refuses after the restart.
        let job = fixture.finished_job("1");
        assert!(fixture.runtime.start_with_voice("1", "quang-son").is_err());
        let saved = fixture.runtime.load("1").unwrap();
        assert_eq!(saved.status, Status::Complete);
        assert_eq!(saved.stage, Stage::Export);
        assert_eq!(saved.voice, "hai-dang");
        assert_eq!(saved.output, job.output);
        assert!(saved.earlier_outputs.is_empty());
    }

    #[test]
    fn restarting_is_refused_for_the_same_voice_an_unknown_voice_or_a_job_that_is_not_finished() {
        let fixture = Fixture::new("refuse");
        let mut job = fixture.finished_job("1");
        assert!(fixture.runtime.restart_with_voice("1", "hai-dang").is_err());
        assert!(fixture.runtime.restart_with_voice("1", "không-có").is_err());
        job.status = Status::Paused;
        fixture.runtime.save(&job).unwrap();
        assert!(fixture.runtime.restart_with_voice("1", "mai-anh").is_err());
    }

    #[test]
    fn stage_progress_caps_final_stage_at_ninety_nine_percent() {
        assert!(stage_progress(Stage::Export, 0.99) <= 0.99);
        assert!(stage_progress(Stage::Export, 1.0) <= 0.99);
        let start = stage_progress(Stage::Preview, 0.0);
        let mid = stage_progress(Stage::Translate, 0.5);
        assert!((0.0..=0.99).contains(&start));
        assert!(mid > start && mid < 0.99);
    }

    #[test]
    fn parse_stage_elapsed_reads_health_log_and_legacy_job_loads() {
        let log = "100 finished preview 1.250s\n101 finished separate 42.500s\n102 ignored line\n";
        let parsed = parse_stage_elapsed(log);
        assert_eq!(parsed.get("preview").copied(), Some(1250));
        assert_eq!(parsed.get("separate").copied(), Some(42500));
        assert!(!parsed.contains_key("translate"));

        let legacy = serde_json::json!({
            "id": "legacy-1", "source": "a.mp4", "output": "b.mp4",
            "status": "Complete", "stage": "Export", "progress": 1.0,
            "message": "done", "checkpoint_at": 1, "source_length": 1, "source_modified": 1
        });
        let job: Job = serde_json::from_value(legacy).unwrap();
        assert!(job.stage_elapsed_ms.is_empty());
    }
}
