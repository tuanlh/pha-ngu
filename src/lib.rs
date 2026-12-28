pub mod auto_resume;
mod cleanup;
pub mod cloud;
pub mod layout;
mod media;
mod mix;
mod process;
mod publish;
mod qa_monitor;
mod runtime_jobs;
mod runtime_settings;
pub mod setup;
mod store;

use anyhow::{Context, Result, ensure};
pub use cloud::{AgyAction, AgyState, CloudCheck, CloudFormat, CloudSettings};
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
    /// Historical export state for recovery of old mixed drafts only.
    #[serde(default, rename = "burn_subtitles")]
    captioned_export: bool,
    #[serde(default)]
    recover_mixed_export: bool,
    #[serde(default)]
    pub translation_profile: TranslationProfile,
    /// None keeps jobs created before autonomous translation on their existing route.
    #[serde(default)]
    pub translation_settings: Option<CloudSettings>,
    #[serde(default)]
    pub grid4_translation: bool,
    #[serde(default)]
    pub description: Option<String>,
    #[serde(default)]
    pub project_id: Option<String>,
    #[serde(default)]
    pub episode_order: Option<u32>,
    source_length: u64,
    source_modified: u128,
}

impl Job {
    fn writes_captions(&self) -> bool {
        self.full_source
    }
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
    #[serde(skip)]
    monitor: Option<Arc<std::sync::Mutex<qa_monitor::Monitor>>>,
    #[serde(skip)]
    qa_through: Option<Stage>,
    #[serde(skip)]
    qa_translation: Option<PathBuf>,
    #[serde(skip)]
    qa_locked: bool,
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

    pub fn history(&self) -> Result<Vec<Job>> {
        let mut jobs = self.store.history()?;
        for job in &mut jobs {
            if let Ok(checkpoint) = self.load_checkpoint(&job.id) {
                *job = checkpoint;
            }
        }
        Ok(jobs)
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
        if self.layout.installed
            && let Some(models) = &self.layout.models
        {
            command.env("DUB_OCR_KEYS_DIR", models.join("ocr-keys"));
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
        assert!(job.translation_settings.is_none());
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

    #[test]
    fn full_exports_always_caption_even_with_legacy_flags_or_asr_only() {
        let fixture = Fixture::new("fixed-captions");
        let rt = &fixture.runtime;
        let source = fixture.root.join("source.mp4");
        fs::write(&source, b"synthetic").unwrap();
        let job = rt.create_with_options(&source, false).unwrap();
        let job = rt.load(&job.id).unwrap();
        assert!(!job.use_subtitles);
        assert!(job.writes_captions());
        assert!(job.captioned_export);
        let mut old = serde_json::to_value(&job).unwrap();
        old["burn_subtitles"] = false.into();
        let legacy: Job = serde_json::from_value(old).unwrap();
        assert!(!legacy.captioned_export);
        assert!(legacy.writes_captions());
        let no_ocr = rt.create_with_options(&source, false).unwrap();
        assert!(!no_ocr.use_subtitles && no_ocr.writes_captions());
        assert!(!rt.create_preview(&source).unwrap().writes_captions());
    }

    #[test]
    fn autonomous_job_route() {
        let fixture = Fixture::new("autonomous-route");
        let rt = &fixture.runtime;
        let source = fixture.root.join("fake.mp4");
        fs::write(&source, b"synthetic").unwrap();
        let job = rt.create(&source).unwrap();
        assert!(job.project_id.is_none());
        let job = rt.load(&job.id).unwrap();
        assert!(job.translation_settings.as_ref().unwrap().autonomous);
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        let python = std::env::var_os("DUB_PYTHON")
            .map(PathBuf::from)
            .unwrap_or_else(|| root.join(".venv/Scripts/python.exe"));
        if python.is_file() {
            let dir = rt.workspace(&job.id).unwrap();
            let fake = dir.join("fake.cmd");
            fs::write(
                &fake,
                format!(
                    "@echo off\r\n\"{}\" \"{}\" %*\r\n",
                    python.display(),
                    root.join("qa/fake_autonomous_cli.py").display()
                ),
            )
            .unwrap();
            let input = dir.join("asr.json");
            let output = dir.join("translation.json");
            fs::write(
                &input,
                r#"[{"start_ms":1,"end_ms":1000,"zh":"你好","gender":"male"}]"#,
            )
            .unwrap();
            let mut cmd = std::process::Command::new(&python);
            crate::media::configure_translation(&mut cmd, &job);
            let result = cmd
                .current_dir(&root)
                .args(["-B", "backend/worker.py", "translate", "--input"])
                .arg(&input)
                .arg("--output")
                .arg(&output)
                .env("DUB_AGY_BIN", &fake)
                .env("DUB_CLOUD_VISION", "0")
                .env("DUB_SETTINGS_DB", rt.store.path())
                .env("DUB_CLOUD_LOG", dir.join("usage.log"))
                .env("DUB_JOB_METRICS", &dir)
                .output()
                .unwrap();
            assert!(
                result.status.success(),
                "{}",
                String::from_utf8_lossy(&result.stderr)
            );
            let rows: serde_json::Value =
                serde_json::from_slice(&fs::read(output).unwrap()).unwrap();
            assert_eq!(rows[0]["vi"], "Xin chào.");
            assert!(rows[0].get("speaker_guess").is_none());
            assert!(!dir.join("project-sync.json").exists());
            assert!(job.grid4_translation);
            assert_eq!(
                job.translation_settings.as_ref().unwrap().model,
                "gemini-helium-high"
            );
            let mut old = serde_json::to_value(&job).unwrap();
            old.as_object_mut().unwrap().remove("grid4_translation");
            assert!(
                !serde_json::from_value::<Job>(old)
                    .unwrap()
                    .grid4_translation
            );
        }
        let chat = CloudSettings {
            autonomous: false,
            ..Default::default()
        };
        rt.store
            .set_setting(cloud::SETTING_NAME, &serde_json::to_string(&chat).unwrap())
            .unwrap();
        let next = rt.create(&source).unwrap();
        assert!(!next.translation_settings.unwrap().autonomous);
        assert!(
            rt.load(&job.id)
                .unwrap()
                .translation_settings
                .unwrap()
                .autonomous
        );
    }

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
                captioned_export: false,
                recover_mixed_export: false,
                translation_profile: TranslationProfile::Auto,
                translation_settings: None,
                grid4_translation: false,
                project_id: None,
                episode_order: None,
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
        let restarted = fixture
            .runtime
            .restart_with_voice("1", "quang-son")
            .unwrap();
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

    #[test]
    fn discover_keeps_v4_and_checkpoint_only_legacy_jobs_unassigned() {
        let base = std::env::temp_dir().join(format!(
            "pha-ngu-legacy-adopt-{}-{}",
            std::process::id(),
            clock().as_nanos()
        ));
        let _ = fs::remove_dir_all(&base);
        let make_runtime = |work: &Path| -> Result<Runtime> {
            fs::create_dir_all(work)?;
            let work = work.canonicalize()?;
            let store = store::Store::initialize(&work)?;
            let runtime = Runtime {
                root: base.clone(),
                work: work.clone(),
                layout: Layout::resolve(&base, Some(work.into_os_string()), None),
                settings: Settings::default(),
                store,
            };
            runtime.import_checkpoints()?;
            Ok(runtime)
        };

        let snapshot = serde_json::json!({
            "id": "500-1",
            "source": "Tap le dang do.mp4",
            "output": "Tap le thuyet minh.mp4",
            "status": "Paused",
            "stage": "Translate",
            "progress": 0.5,
            "checkpoint_at": 1,
            "full_source": true,
            "source_length": 1,
            "source_modified": 1,
            "message": "Đã tạm dừng"
        })
        .to_string();

        // Fixture 1: SQLite v4 DB with orphan paused job
        let v4_work = base.join("v4");
        fs::create_dir_all(v4_work.join("500-1")).unwrap();
        fs::write(v4_work.join("500-1/job.json"), &snapshot).unwrap();
        {
            let db = rusqlite::Connection::open(v4_work.join("pha-ngu.sqlite3")).unwrap();
            db.execute_batch(
                "CREATE TABLE settings(name TEXT PRIMARY KEY,value TEXT NOT NULL);
                 CREATE TABLE jobs(id TEXT PRIMARY KEY,source TEXT NOT NULL,output TEXT NOT NULL,voice TEXT NOT NULL,status TEXT NOT NULL,checkpoint_at INTEGER NOT NULL,snapshot TEXT NOT NULL,elapsed_ms INTEGER,stage_elapsed_ms TEXT,project_id TEXT,episode_order INTEGER);
                 CREATE TABLE projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,genre TEXT NOT NULL,default_voice TEXT NOT NULL,update_policy TEXT NOT NULL,use_subtitles INTEGER NOT NULL,use_vision_refs INTEGER NOT NULL,notes TEXT NOT NULL,created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL);
                 PRAGMA user_version=4;",
            )
            .unwrap();
            db.execute(
                "INSERT INTO jobs(id,source,output,voice,status,checkpoint_at,snapshot) VALUES('500-1','Tap le dang do.mp4','Tap le thuyet minh.mp4','hai-dang','Paused',1,?1)",
                [&snapshot],
            )
            .unwrap();
        }
        // Fixture 2: checkpoint-only directory (no SQLite DB)
        let cp_work = base.join("checkpoint-only");
        fs::create_dir_all(cp_work.join("500-1")).unwrap();
        fs::write(cp_work.join("500-1/job.json"), &snapshot).unwrap();

        for work in [&v4_work, &cp_work] {
            for _ in 0..2 {
                let rt = make_runtime(work).unwrap();
                let jobs = rt.history().unwrap();
                assert!(jobs[0].project_id.is_none());
                assert_eq!(jobs.len(), 1);
                assert_eq!(jobs[0].id, "500-1");
                assert_eq!(jobs[0].status, Status::Paused);
                assert_eq!(jobs[0].source, PathBuf::from("Tap le dang do.mp4"));
                assert_eq!(jobs[0].output, PathBuf::from("Tap le thuyet minh.mp4"));
            }
        }
        let _ = fs::remove_dir_all(&base);
    }
}
