use std::os::windows::ffi::OsStrExt;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, Sender};
use std::time::{Duration, Instant};

use eframe::egui;
use thuyet_minh::{
    AgyAction, CloudCheck, CloudSettings, Job, RunningJob, Runtime, Stage, TranslationProfile,
    Voice,
};
use windows_sys::Win32::Media::Audio::{PlaySoundW, SND_ASYNC, SND_FILENAME, SND_NODEFAULT};

#[derive(Clone)]
pub enum Request {
    Start {
        path: PathBuf,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
    },
    Resume(String),
    Pause,
    LoadVoices,
    SaveSettings {
        /// None when no voice list loaded: the cloud settings can still be saved.
        voice: Option<String>,
        cloud: Option<(CloudSettings, CloudCheck)>,
    },
    /// Read a finished job again with another voice: only the voice, mix and export steps run.
    Revoice {
        id: String,
        voice: String,
    },
    CheckCloud {
        settings: CloudSettings,
        action: Option<AgyAction>,
        cancel: Arc<AtomicBool>,
    },
    PlayVoice {
        id: String,
        sample: PathBuf,
    },
    StopVoice,
    History,
}

pub struct VoiceOptions {
    pub voices: Vec<Voice>,
    pub preferred: String,
}

#[derive(Clone, PartialEq, Eq)]
pub(super) struct ShellOrigin {
    pub page: super::Page,
    pub job_id: Option<String>,
}

pub enum Event {
    Ready(Option<Job>),
    Snapshot(Job),
    Stopped(Job),
    Error(String),
    StartError {
        job_id: Option<String>,
        error: String,
    },
    StartCancelled,
    BrowseResult(Option<PathBuf>),
    ShellError {
        origin: ShellOrigin,
        error: String,
    },
    VoiceOptions(Result<VoiceOptions, String>),
    VoiceSaved(Result<Option<String>, String>),
    CloudSettings(Result<CloudSettings, String>),
    CloudChecked {
        cancel: Arc<AtomicBool>,
        result: Result<CloudCheck, String>,
    },
    VoicePlayback(String, Result<Duration, String>),
    History(Result<Vec<Job>, String>),
}

pub struct Worker {
    requests: Sender<Request>,
    pub events: Receiver<Event>,
    pub callback: Sender<Event>,
    startup: Instant,
    last_frame: Arc<AtomicU64>,
}

impl Worker {
    pub fn new(ctx: &egui::Context) -> Self {
        let (requests, incoming) = mpsc::channel();
        let (callback, events) = mpsc::channel();
        let startup = Instant::now();
        let last_frame = Arc::new(AtomicU64::new(0));
        let observed_frame = Arc::clone(&last_frame);
        let send = callback.clone();
        let repaint = ctx.clone();
        std::thread::spawn(move || {
            let notify = |event| {
                let _ = send.send(event);
                repaint.request_repaint();
            };
            let runtime = match Runtime::discover() {
                Ok(runtime) => runtime,
                Err(error) => {
                    notify(Event::Error(error.to_string()));
                    return;
                }
            };
            notify(Event::CloudSettings(
                runtime
                    .cloud_settings()
                    .map_err(|error| format!("{error:#}")),
            ));
            match runtime.latest() {
                Ok(job) => notify(Event::Ready(job)),
                Err(error) => {
                    notify(Event::Ready(None));
                    notify(Event::Error(error.to_string()));
                }
            }
            let voice_rt = runtime.clone();
            let voice_send = send.clone();
            let voice_repaint = repaint.clone();
            std::thread::spawn(move || {
                let _ = voice_send.send(Event::VoiceOptions(voice_options(&voice_rt)));
                voice_repaint.request_repaint();
            });
            run(
                &runtime,
                &incoming,
                startup,
                &observed_frame,
                &send,
                &repaint,
                notify,
            );
        });
        Self {
            requests,
            events,
            callback,
            startup,
            last_frame,
        }
    }

    pub fn send(&self, request: Request) -> bool {
        self.requests.send(request).is_ok()
    }

    pub fn tick(&self) {
        self.last_frame
            .store(self.startup.elapsed().as_millis() as u64, Ordering::Relaxed);
    }

    #[cfg(test)]
    pub(super) fn mock() -> (Self, Receiver<Request>, Sender<Event>) {
        let (requests, incoming) = mpsc::channel();
        let (callback, events) = mpsc::channel();
        let worker = Self {
            requests,
            events,
            callback: callback.clone(),
            startup: Instant::now(),
            last_frame: Arc::new(AtomicU64::new(0)),
        };
        (worker, incoming, callback)
    }
}

fn run(
    runtime: &Runtime,
    incoming: &Receiver<Request>,
    startup: Instant,
    last_frame: &AtomicU64,
    send: &Sender<Event>,
    repaint: &egui::Context,
    notify: impl Fn(Event),
) {
    const POLL: Duration = Duration::from_millis(350);
    const HEARTBEAT: Duration = Duration::from_secs(120);
    type PreflightTask = (Arc<AtomicBool>, Receiver<Option<(String, RunningJob)>>);
    let mut active: Option<(String, RunningJob)> = None;
    let mut preflight: Option<PreflightTask> = None;
    let mut heartbeat = Instant::now();
    let mut last_poll = Instant::now();

    loop {
        if let Some((_, rx)) = &preflight {
            match rx.try_recv() {
                Ok(Some((id, running))) => {
                    active = Some((id, running));
                    preflight = None;
                }
                Ok(None) | Err(mpsc::TryRecvError::Disconnected) => {
                    preflight = None;
                }
                Err(mpsc::TryRecvError::Empty) => {}
            }
        }
        match incoming.recv_timeout(POLL) {
            Ok(Request::LoadVoices) => {
                notify(Event::VoiceOptions(voice_options(runtime)));
                notify(Event::CloudSettings(
                    runtime
                        .cloud_settings()
                        .map_err(|error| format!("{error:#}")),
                ));
            }
            Ok(Request::SaveSettings { voice, cloud }) => {
                // Checking the API takes seconds: keep the job poll loop running meanwhile.
                let runtime = runtime.clone();
                let send = send.clone();
                let repaint = repaint.clone();
                std::thread::spawn(move || {
                    let save = || -> anyhow::Result<Option<String>> {
                        if let Some((cloud, check)) = cloud
                            && !cloud.same_connection(&runtime.cloud_settings()?)
                        {
                            let saved = runtime.save_checked_cloud_settings(&cloud, &check)?;
                            let _ = send.send(Event::CloudSettings(Ok(saved)));
                        }
                        if let Some(voice) = &voice {
                            runtime.set_voice_preference(voice)?;
                        }
                        Ok(voice)
                    };
                    let result = save().map_err(|error| format!("{error:#}"));
                    let _ = send.send(Event::VoiceSaved(result));
                    repaint.request_repaint();
                });
            }
            Ok(Request::CheckCloud {
                settings,
                action,
                cancel,
            }) => {
                let runtime = runtime.clone();
                let send = send.clone();
                let repaint = repaint.clone();
                std::thread::spawn(move || {
                    let result = (|| {
                        if let Some(action) = action {
                            runtime.setup_agy(action, &cancel)?;
                        }
                        runtime.check_cloud_cancellable(&settings, &cancel)
                    })()
                    .map_err(|error| format!("{error:#}"));
                    let _ = send.send(Event::CloudChecked { cancel, result });
                    repaint.request_repaint();
                });
            }
            Ok(Request::PlayVoice { id, sample }) => {
                notify(Event::VoicePlayback(id, play_voice(&sample)));
            }
            Ok(Request::StopVoice) => stop_voice(),
            Ok(Request::History) => notify(Event::History(
                runtime.history().map_err(|error| error.to_string()),
            )),
            Ok(Request::Pause) => {
                if let Some((cancel, _)) = &preflight {
                    cancel.store(true, Ordering::Release);
                }
                if let Some((_, running)) = &active {
                    running.pause();
                }
            }
            Ok(Request::Revoice { id, voice }) if active.is_none() && preflight.is_none() => {
                match runtime.start_with_voice(&id, &voice) {
                    Ok((job, running)) => {
                        notify(Event::Snapshot(job));
                        active = Some((id, running));
                    }
                    Err(error) => notify(Event::StartError {
                        job_id: Some(id),
                        error: format!("{error:#}"),
                    }),
                }
            }
            Ok(request @ (Request::Start { .. } | Request::Resume(_)))
                if active.is_none() && preflight.is_none() =>
            {
                let cancel = Arc::new(AtomicBool::new(false));
                let cancel_flag = Arc::clone(&cancel);
                let (tx, rx) = mpsc::channel();
                let rt = runtime.clone();
                let send = send.clone();
                let repaint = repaint.clone();
                std::thread::spawn(move || {
                    let emit = |event| {
                        let _ = send.send(event);
                        repaint.request_repaint();
                    };
                    let outcome = run_start_preflight(&rt, request, &cancel_flag, emit);
                    let _ = tx.send(outcome);
                    repaint.request_repaint();
                });
                preflight = Some((cancel, rx));
            }
            Ok(_) | Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => {
                stop_voice();
                if let Some((cancel, _)) = &preflight {
                    cancel.store(true, Ordering::Release);
                }
                if let Some((_, running)) = &active {
                    running.pause();
                }
                break;
            }
        }
        if let Some((id, running)) = &active {
            let finished = running.is_finished();
            if finished {
                match runtime.load(id) {
                    Ok(job) => notify(Event::Stopped(job)),
                    Err(error) => notify(Event::Error(error.to_string())),
                }
                active = None;
            } else if last_poll.elapsed() >= POLL {
                if let Ok(job) = runtime.load(id) {
                    notify(Event::Snapshot(job));
                }
                last_poll = Instant::now();
            }
        }
        if heartbeat.elapsed() >= HEARTBEAT {
            let frame_age = startup
                .elapsed()
                .saturating_sub(Duration::from_millis(last_frame.load(Ordering::Relaxed)));
            let _ = runtime.ui_heartbeat(active.as_ref().map(|(id, _)| id.as_str()), frame_age);
            heartbeat = Instant::now();
        }
    }
}

fn run_start_preflight(
    runtime: &Runtime,
    request: Request,
    cancel: &AtomicBool,
    mut emit: impl FnMut(Event),
) -> Option<(String, RunningJob)> {
    match request {
        Request::Start {
            path,
            use_subtitles,
            translation_profile,
        } => {
            let readiness = runtime.ensure_cloud_ready_cancellable(cancel);
            if cancel.load(Ordering::Acquire) {
                emit(Event::StartCancelled);
                return None;
            }
            if let Err(error) = readiness {
                emit(Event::StartError {
                    job_id: None,
                    error: format!("{error:#}"),
                });
                return None;
            }
            let job = match runtime.create_with_profile(&path, use_subtitles, translation_profile) {
                Ok(job) => job,
                Err(error) => {
                    emit(Event::StartError {
                        job_id: None,
                        error: format!("{error:#}"),
                    });
                    return None;
                }
            };
            let id = job.id.clone();
            emit(Event::Snapshot(job.clone()));
            if cancel.load(Ordering::Acquire) {
                emit(Event::Stopped(job));
                return None;
            }
            match runtime.start_prechecked(job) {
                Ok(running) => Some((id, running)),
                Err(error) => {
                    emit(Event::StartError {
                        job_id: Some(id),
                        error: format!("{error:#}"),
                    });
                    None
                }
            }
        }
        Request::Resume(id) => {
            let job = match runtime.load(&id) {
                Ok(job) => job,
                Err(error) => {
                    emit(Event::StartError {
                        job_id: Some(id),
                        error: format!("{error:#}"),
                    });
                    return None;
                }
            };
            if job.stage.index() <= Stage::Translate.index() {
                let readiness =
                    runtime.ensure_translation_ready(job.translation_settings.as_ref(), cancel);
                if cancel.load(Ordering::Acquire) {
                    emit(Event::Stopped(job));
                    return None;
                }
                if let Err(error) = readiness {
                    emit(Event::StartError {
                        job_id: Some(id),
                        error: format!("{error:#}"),
                    });
                    return None;
                }
            }
            if cancel.load(Ordering::Acquire) {
                emit(Event::Stopped(job));
                return None;
            }
            match runtime.start_prechecked(job) {
                Ok(running) => Some((id, running)),
                Err(error) => {
                    emit(Event::StartError {
                        job_id: Some(id),
                        error: format!("{error:#}"),
                    });
                    None
                }
            }
        }
        _ => None,
    }
}

fn voice_options(runtime: &Runtime) -> Result<VoiceOptions, String> {
    let load = || -> anyhow::Result<VoiceOptions> {
        Ok(VoiceOptions {
            voices: runtime.voices()?,
            preferred: runtime.voice_preference()?,
        })
    };
    load().map_err(|error| error.to_string())
}

fn play_voice(path: &Path) -> Result<Duration, String> {
    stop_voice();
    let reader = hound::WavReader::open(path)
        .map_err(|error| format!("Không đọc được tệp nghe thử. {error}"))?;
    let seconds = f64::from(reader.duration()) / f64::from(reader.spec().sample_rate);
    let duration = Duration::try_from_secs_f64(seconds)
        .map_err(|_| "Thời lượng tệp nghe thử không hợp lệ.".to_owned())?;
    let path = super::normal_windows_path(path);
    let name: Vec<u16> = path.as_os_str().encode_wide().chain([0]).collect();
    // WinMM plays a filename asynchronously and owns the audio data after this call.
    let played = unsafe {
        PlaySoundW(
            name.as_ptr(),
            std::ptr::null_mut(),
            SND_ASYNC | SND_FILENAME | SND_NODEFAULT,
        )
    };
    if played == 0 {
        return Err("Windows không phát được tệp nghe thử.".into());
    }
    Ok(duration)
}

fn stop_voice() {
    // A null sound stops the one pending asynchronous sound for this process.
    unsafe { PlaySoundW(std::ptr::null(), std::ptr::null_mut(), 0) };
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::TcpListener;
    use std::sync::Mutex;
    use std::sync::atomic::AtomicUsize;

    static ENV_LOCK: Mutex<()> = Mutex::new(());

    fn fake_cloud_server(
        chat_hits: Arc<AtomicUsize>,
        status: &'static str,
        body: &'static str,
        delay: Duration,
    ) -> (String, Arc<AtomicBool>) {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = listener.local_addr().unwrap();
        listener.set_nonblocking(true).unwrap();
        let stop = Arc::new(AtomicBool::new(false));
        let stop_flag = Arc::clone(&stop);
        std::thread::spawn(move || {
            while !stop_flag.load(Ordering::Acquire) {
                match listener.accept() {
                    Ok((mut stream, _)) => {
                        let _ = stream.set_nonblocking(false);
                        let _ = stream.set_read_timeout(Some(Duration::from_secs(2)));
                        let mut buf = [0_u8; 4096];
                        let n = stream.read(&mut buf).unwrap_or(0);
                        let req = String::from_utf8_lossy(&buf[..n]);
                        if req.starts_with("POST ") && req.contains("chat/completions") {
                            chat_hits.fetch_add(1, Ordering::AcqRel);
                        }
                        if !delay.is_zero() {
                            std::thread::sleep(delay);
                        }
                        let resp = format!(
                            "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                            body.len()
                        );
                        let _ = stream.write_all(resp.as_bytes());
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                        std::thread::sleep(Duration::from_millis(10));
                    }
                    Err(_) => break,
                }
            }
        });
        (format!("http://{addr}/v1"), stop)
    }

    struct ScopedEnv {
        root: PathBuf,
        prev_work: Option<std::ffi::OsString>,
        prev_root: Option<std::ffi::OsString>,
        _guard: std::sync::MutexGuard<'static, ()>,
    }

    impl ScopedEnv {
        fn new(name: &str) -> (Self, Runtime, PathBuf) {
            let guard = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
            let root = std::env::temp_dir().join(format!(
                "pha-ngu-worker-test-{name}-{}-{}",
                std::process::id(),
                std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .unwrap()
                    .as_nanos()
            ));
            let _ = std::fs::remove_dir_all(&root);
            let work = root.join("work");
            std::fs::create_dir_all(&work).unwrap();
            let src = root.join("ep.mp4");
            std::fs::write(&src, b"fake-mp4-data").unwrap();
            let prev_work = std::env::var_os("DUB_WORK_DIR");
            let prev_root = std::env::var_os("DUB_ROOT");
            unsafe {
                std::env::set_var("DUB_WORK_DIR", &work);
                std::env::set_var("DUB_ROOT", env!("CARGO_MANIFEST_DIR"));
            }
            let rt = Runtime::discover().unwrap();
            (
                Self {
                    root,
                    prev_work,
                    prev_root,
                    _guard: guard,
                },
                rt,
                src,
            )
        }
    }

    impl Drop for ScopedEnv {
        fn drop(&mut self) {
            unsafe {
                match &self.prev_work {
                    Some(v) => std::env::set_var("DUB_WORK_DIR", v),
                    None => std::env::remove_var("DUB_WORK_DIR"),
                }
                match &self.prev_root {
                    Some(v) => std::env::set_var("DUB_ROOT", v),
                    None => std::env::remove_var("DUB_ROOT"),
                }
            }
            let _ = std::fs::remove_dir_all(&self.root);
        }
    }

    fn write_cloud_db(work: &Path, settings: &CloudSettings) {
        let db = rusqlite::Connection::open(work.join("pha-ngu.sqlite3")).unwrap();
        let json = serde_json::to_string(settings).unwrap();
        db.execute(
            "INSERT INTO settings(name,value) VALUES ('cloud_api',?1)
             ON CONFLICT(name) DO UPDATE SET value=excluded.value",
            [json],
        )
        .unwrap();
    }

    #[test]
    fn preflight_calls_cloud_once_respects_cancel_and_emits_ready_snapshot_on_lock_error() {
        let python = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join(".venv/Scripts/python.exe");
        if !python.is_file() {
            return;
        }
        let (env, rt, src) = ScopedEnv::new("preflight");
        let work = env.root.join("work");
        let fake_py = env.root.join("fake_agy.py");
        let hits_file = env.root.join("agy_hits.txt");
        let mode_file = env.root.join("agy_mode.txt");
        let plain = |p: &std::path::Path| {
            let s = p.to_string_lossy();
            s.strip_prefix(r"\\?\").unwrap_or(&s).to_owned()
        };
        let fake_script = [
            "import json, pathlib, sys, time",
            &format!("hits = pathlib.Path(r'{}')", plain(&hits_file)),
            &format!(
                "mode = pathlib.Path(r'{}').read_text(encoding='utf-8').strip()",
                plain(&mode_file)
            ),
            "args = sys.argv[1:]",
            "if args == ['login', '--status']:",
            "    sys.exit(0)",
            "if args == ['models']:",
            "    with hits.open('a', encoding='utf-8') as f: f.write('models\\n')",
            "    if mode == 'slow': time.sleep(0.25)",
            "    if mode == 'fail':",
            "        sys.stderr.write('authentication required\\n')",
            "        sys.exit(1)",
            "    print('gemini-helium-medium\\tGemini Helium (Medium)')",
            "    sys.exit(0)",
            "if args == ['usage']:",
            "    print('Gemini Models\\tFive Hour Limit Remaining\\t90%\\t2026-12-23T17:00:00Z')",
            "    sys.exit(0)",
            "with hits.open('a', encoding='utf-8') as f: f.write('unexpected-probe\\n')",
            "sys.exit(1)",
        ]
        .join("\n");
        std::fs::write(&fake_py, fake_script).unwrap();
        let fake_cmd = env.root.join("fake_agy.cmd");
        std::fs::write(
            &fake_cmd,
            format!(
                "@echo off\r\n\"{}\" \"{}\" %*\r\n",
                plain(&python),
                plain(&fake_py)
            ),
        )
        .unwrap();
        unsafe {
            std::env::set_var("DUB_AGY_BIN", plain(&fake_cmd));
        }
        let read_hits = || {
            std::fs::read_to_string(&hits_file)
                .map(|s| s.lines().count())
                .unwrap_or(0)
        };
        let reset_hits = || {
            let _ = std::fs::remove_file(&hits_file);
        };

        // Start with failing auth: fails without creating any job.
        std::fs::write(&mode_file, "fail").unwrap();
        write_cloud_db(
            &work,
            &CloudSettings {
                model: "gemini-helium-medium".into(),
                format: thuyet_minh::CloudFormat::Agy,
                max_concurrent: 1,
                autonomous: true,
            },
        );
        let mut fail_events = Vec::new();
        let cancel = AtomicBool::new(false);
        let res = run_start_preflight(
            &rt,
            Request::Start {
                path: src.clone(),
                use_subtitles: true,
                translation_profile: TranslationProfile::Auto,
            },
            &cancel,
            |ev| fail_events.push(ev),
        );
        assert!(res.is_none());
        assert!(
            matches!(
                fail_events.as_slice(),
                [Event::StartError { job_id: None, .. }]
            ),
            "unexpected fail_events len={}",
            fail_events.len()
        );
        if let [Event::StartError { error, .. }] = fail_events.as_slice() {
            assert_eq!(read_hits(), 1, "error={error}");
            assert_eq!(
                thuyet_minh::AgyState::from_failure(error),
                Some(thuyet_minh::AgyState::LoginRequired)
            );
        }

        // Fix agy -> working fake.
        std::fs::write(&mode_file, "ok").unwrap();

        // Hold GPU lock so start_prechecked fails after job creation.
        let lock = std::fs::OpenOptions::new()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(work.join("gpu.lock"))
            .unwrap();
        fs2::FileExt::try_lock_exclusive(&lock).unwrap();

        let mut events = Vec::new();
        reset_hits();
        let res = run_start_preflight(
            &rt,
            Request::Start {
                path: src.clone(),
                use_subtitles: true,
                translation_profile: TranslationProfile::Auto,
            },
            &cancel,
            |ev| events.push(ev),
        );
        assert!(res.is_none());
        assert_eq!(read_hits(), 1, "agy check must run exactly once");
        assert!(matches!(
            events.first(),
            Some(Event::Snapshot(j)) if j.status == thuyet_minh::Status::Ready
        ));
        let created_id = match events.first() {
            Some(Event::Snapshot(j)) => j.id.clone(),
            _ => panic!("expected Snapshot"),
        };
        assert!(matches!(
            events.last(),
            Some(Event::StartError { job_id: Some(id), .. }) if id == &created_id
        ));

        let cp_path = work.join(&created_id).join("job.json");
        let mut checkpoint = rt.load(&created_id).unwrap();
        checkpoint.stage = Stage::Translate;
        checkpoint.status = thuyet_minh::Status::Failed;
        std::fs::write(&cp_path, serde_json::to_vec(&checkpoint).unwrap()).unwrap();
        std::fs::write(&mode_file, "fail").unwrap();
        let mut blocked_events = Vec::new();
        let _ = run_start_preflight(&rt, Request::Resume(created_id.clone()), &cancel, |ev| {
            blocked_events.push(ev);
        });
        assert!(matches!(
            blocked_events.as_slice(),
            [Event::StartError { job_id: Some(id), error }]
                if id == &created_id
                    && thuyet_minh::AgyState::from_failure(error) == Some(thuyet_minh::AgyState::LoginRequired)
        ));
        assert_eq!(rt.load(&created_id).unwrap().stage, Stage::Translate);

        // A fixed account can pass the gate on the same checkpoint.
        std::fs::write(&mode_file, "ok").unwrap();
        let mut translate_events = Vec::new();
        reset_hits();
        let _ = run_start_preflight(&rt, Request::Resume(created_id.clone()), &cancel, |ev| {
            translate_events.push(ev);
        });
        assert_eq!(read_hits(), 1);
        assert!(matches!(
            translate_events.as_slice(),
            [Event::StartError { job_id: Some(id), error }]
                if id == &created_id && thuyet_minh::AgyState::from_failure(error).is_none()
        ));
        assert_eq!(rt.load(&created_id).unwrap().stage, Stage::Translate);

        for stage in [Stage::Voice, Stage::Export] {
            let mut job = rt.load(&created_id).unwrap();
            job.stage = stage;
            std::fs::write(&cp_path, serde_json::to_vec(&job).unwrap()).unwrap();
            std::fs::write(&mode_file, "fail").unwrap();
            reset_hits();
            let _ = run_start_preflight(&rt, Request::Resume(created_id.clone()), &cancel, |_| {});
            assert_eq!(read_hits(), 0, "AGY was contacted from {stage:?}");
        }

        drop(lock);

        // Cancel during slow agy check creates no new job.
        std::fs::write(&mode_file, "slow").unwrap();
        let before_count = rt.history().unwrap().len();
        let cancel_flag = Arc::new(AtomicBool::new(false));
        let cancel_thread = Arc::clone(&cancel_flag);
        std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(40));
            cancel_thread.store(true, Ordering::Release);
        });
        let mut cancel_events = Vec::new();
        let _ = run_start_preflight(
            &rt,
            Request::Start {
                path: src,
                use_subtitles: true,
                translation_profile: TranslationProfile::Auto,
            },
            &cancel_flag,
            |ev| cancel_events.push(ev),
        );
        unsafe {
            std::env::remove_var("DUB_AGY_BIN");
        }
        assert!(matches!(cancel_events.as_slice(), [Event::StartCancelled]));
        assert_eq!(rt.history().unwrap().len(), before_count);
        let _ = fake_cloud_server;
    }
}
