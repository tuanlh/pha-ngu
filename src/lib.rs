mod cleanup;
mod media;
mod process;
mod publish;
mod store;

use anyhow::{Context, Result, ensure};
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

fn default_voice() -> String {
    "hai-dang".into()
}

#[derive(Debug, Clone, Deserialize)]
pub struct Voice {
    pub id: String,
    pub name: String,
    pub sample: PathBuf,
}

#[derive(Debug, Copy, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum Stage {
    Preview,
    Separate,
    Asr,
    Translate,
    Voice,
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
            Self::Separate => "Tách lời thoại",
            Self::Asr => "Nhận dạng tiếng Trung",
            Self::Translate => "Dịch sang tiếng Việt",
            Self::Voice => "Tạo giọng thuyết minh",
            Self::Export => "Trộn âm và xuất MP4",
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
    #[serde(default = "default_voice")]
    pub voice: String,
    source_length: u64,
    source_modified: u128,
}

#[derive(Debug, Clone)]
pub struct Runtime {
    root: PathBuf,
    work: PathBuf,
    settings: Settings,
    store: store::Store,
}

#[derive(Debug, Clone, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Settings {
    python: Option<PathBuf>,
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

impl Runtime {
    pub fn discover() -> Result<Self> {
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
        let root = root.canonicalize()?;
        let local = root.join("local-runtime.json");
        let settings = if local.is_file() {
            serde_json::from_reader(File::open(&local)?)
                .context("Cấu hình local-runtime.json không hợp lệ")?
        } else {
            Settings::default()
        };
        let work = std::env::var_os("DUB_WORK_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|| root.join("work"));
        fs::create_dir_all(&work)?;
        let work = work.canonicalize()?;
        let store = store::Store::initialize(&work)?;
        let runtime = Self {
            root,
            work,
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

    pub fn voice_preference(&self) -> Result<String> {
        Ok(self.store.voice()?.unwrap_or_else(default_voice))
    }

    pub fn set_voice_preference(&self, id: &str) -> Result<()> {
        ensure!(
            self.voices()?.iter().any(|voice| voice.id == id),
            "Giọng tiếng Việt không hợp lệ"
        );
        self.store.set_voice(id)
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
        self.create_job(source, true)
    }

    pub fn create_preview(&self, source: &Path) -> Result<Job> {
        self.create_job(source, false)
    }

    fn create_job(&self, source: &Path, full_source: bool) -> Result<Job> {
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
            voice,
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

    pub fn start(&self, job: Job) -> Result<RunningJob> {
        let lock = OpenOptions::new()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(self.work.join("gpu.lock"))?;
        fs2::FileExt::try_lock_exclusive(&lock).context("Đang có một công việc sử dụng GPU")?;
        let job = self.load(&job.id)?;
        ensure!(job.status != Status::Complete, "Công việc đã hoàn tất");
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
        let program = self
            .settings
            .ffmpeg
            .clone()
            .unwrap_or_else(|| PathBuf::from("ffmpeg"));
        let mut command = hidden(program);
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
        hidden(
            self.settings
                .ffprobe
                .clone()
                .unwrap_or_else(|| "ffprobe".into()),
        )
    }

    fn model(&self, mode: &str, input: &Path, output: &Path) -> std::process::Command {
        let python = std::env::var_os("DUB_PYTHON")
            .map(PathBuf::from)
            .or_else(|| self.settings.python.clone())
            .unwrap_or_else(|| self.root.join(".venv/Scripts/python.exe"));
        let mut command = hidden(python);
        command
            .current_dir(&self.root)
            .args(["-u", "backend/worker.py", mode, "--input"])
            .arg(input)
            .arg("--output")
            .arg(output)
            .env("PYTHONUTF8", "1")
            .env("HF_HUB_OFFLINE", "1");
        if let Some(server) = &self.settings.llama_server {
            command.env("DUB_LLAMA_SERVER", server);
        } else {
            let server = self.root.join("vendor/llama.cpp/llama-server.exe");
            if server.is_file() && std::env::var_os("DUB_LLAMA_SERVER").is_none() {
                command.env("DUB_LLAMA_SERVER", server);
            }
        }
        if let Some(models) = &self.settings.separator_models {
            command.env("DUB_SEPARATOR_MODELS", models);
        }
        command
    }
}
