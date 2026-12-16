use std::os::windows::ffi::OsStrExt;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, Sender};
use std::time::{Duration, Instant};

use eframe::egui;
use thuyet_minh::{CloudCheck, CloudSettings, Job, RunningJob, Runtime, TranslationProfile, Voice};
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
        cloud: CloudSettings,
        /// When true, always verify and save cloud settings even if unchanged on disk.
        force_cloud_check: bool,
    },
    /// Read a finished job again with another voice: only the voice, mix and export steps run.
    Revoice {
        id: String,
        voice: String,
    },
    CheckCloud(CloudSettings),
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

pub enum Event {
    Ready(Option<Job>),
    Snapshot(Job),
    Stopped(Job),
    Error(String),
    BrowseResult(Option<PathBuf>),
    ShellError(String),
    VoiceOptions(Result<VoiceOptions, String>),
    VoiceSaved(Result<Option<String>, String>),
    CloudSettings(Result<CloudSettings, String>),
    CloudChecked(Result<CloudCheck, String>),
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
            match runtime.latest() {
                Ok(job) => notify(Event::Ready(job)),
                Err(error) => {
                    notify(Event::Ready(None));
                    notify(Event::Error(error.to_string()));
                }
            }
            notify(Event::VoiceOptions(voice_options(&runtime)));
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
    let mut active: Option<(String, RunningJob)> = None;
    let mut heartbeat = Instant::now();
    let mut last_poll = Instant::now();

    loop {
        match incoming.recv_timeout(POLL) {
            Ok(Request::LoadVoices) => {
                notify(Event::VoiceOptions(voice_options(runtime)));
                notify(Event::CloudSettings(
                    runtime
                        .cloud_settings()
                        .map_err(|error| format!("{error:#}")),
                ));
            }
            Ok(Request::SaveSettings {
                voice,
                cloud,
                force_cloud_check,
            }) => {
                // Checking the API takes seconds: keep the job poll loop running meanwhile.
                let runtime = runtime.clone();
                let send = send.clone();
                let repaint = repaint.clone();
                std::thread::spawn(move || {
                    let save = || -> anyhow::Result<Option<String>> {
                        let stored = runtime.cloud_settings().unwrap_or_default();
                        if force_cloud_check
                            || (!cloud.is_blank() && !cloud.same_connection(&stored))
                        {
                            runtime.save_cloud_settings(&cloud)?;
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
            Ok(Request::CheckCloud(settings)) => {
                let runtime = runtime.clone();
                let send = send.clone();
                let repaint = repaint.clone();
                std::thread::spawn(move || {
                    let result = runtime
                        .check_cloud(&settings)
                        .map_err(|error| format!("{error:#}"));
                    let _ = send.send(Event::CloudChecked(result));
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
                if let Some((_, running)) = &active {
                    running.pause();
                }
            }
            Ok(Request::Revoice { id, voice }) if active.is_none() => {
                match runtime.start_with_voice(&id, &voice) {
                    Ok((job, running)) => {
                        notify(Event::Snapshot(job));
                        active = Some((id, running));
                    }
                    Err(error) => notify(Event::Error(format!("{error:#}"))),
                }
            }
            Ok(request @ (Request::Start { .. } | Request::Resume(_))) if active.is_none() => {
                let is_start = matches!(request, Request::Start { .. });
                let ready = if is_start {
                    runtime.ensure_cloud_ready()
                } else {
                    Ok(())
                };
                match ready {
                    Err(error) => notify(Event::Error(format!("{error:#}"))),
                    Ok(()) => {
                        let job = match request {
                            Request::Start {
                                path,
                                use_subtitles,
                                translation_profile,
                            } => runtime.create_with_profile(
                                &path,
                                use_subtitles,
                                translation_profile,
                            ),
                            Request::Resume(id) => runtime.load(&id),
                            _ => unreachable!(),
                        };
                        match job {
                            Ok(job) => {
                                let id = job.id.clone();
                                notify(Event::Snapshot(job.clone()));
                                match runtime.start(job) {
                                    Ok(running) => active = Some((id, running)),
                                    Err(error) => notify(Event::Error(format!("{error:#}"))),
                                }
                            }
                            Err(error) => notify(Event::Error(format!("{error:#}"))),
                        }
                    }
                }
            }
            Ok(_) | Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => {
                stop_voice();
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
