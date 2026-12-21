use std::os::windows::ffi::OsStrExt;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, Sender};
use std::time::{Duration, Instant};

use eframe::egui;
use thuyet_minh::project::{Project, ProjectBible};
use thuyet_minh::{CloudCheck, CloudSettings, Job, RunningJob, Runtime, TranslationProfile, Voice};
use windows_sys::Win32::Media::Audio::{PlaySoundW, SND_ASYNC, SND_FILENAME, SND_NODEFAULT};

#[derive(Clone)]
pub struct ProjectSummary {
    pub project: Project,
    pub episode_count: usize,
    pub conflict_count: usize,
    pub cover: Option<Arc<egui::ColorImage>>,
}

#[derive(Clone)]
pub enum Request {
    StartInProject {
        project_id: String,
        path: PathBuf,
        use_subtitles: bool,
        burn_subtitles: bool,
        translation_profile: TranslationProfile,
    },
    Resume(String),
    RetrySync(String),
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
    LoadProjects,
    CreateProject {
        name: String,
        genre: TranslationProfile,
        use_subtitles: bool,
        use_vision_refs: bool,
        notes: String,
    },
    OpenProject(String),
    RenameProject {
        id: String,
        name: String,
    },
    InspectArchive(String),
    ArchiveProject(String),
    CoverSources(String),
    FindCovers {
        ticket: u64,
        path: PathBuf,
    },
    ImportCover {
        id: String,
        path: PathBuf,
    },
    SaveCover {
        id: String,
        jpeg: Option<Vec<u8>>,
    },
    SaveProject(Project),
    SaveProjectBible {
        expected: String,
        project_id: String,
        bible: ProjectBible,
    },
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
    ProjectsLoaded(Result<Vec<ProjectSummary>, String>),
    ProjectOpened(Result<(Project, ProjectBible, Vec<Job>, PathBuf), String>),
    ProjectSaved(Result<Project, String>),
    ProjectSettingsSaved(String, Result<Project, String>),
    ArchiveInspected(String, Result<usize, String>),
    ProjectArchived(Result<String, String>),
    CoverSources(String, Result<Vec<PathBuf>, String>),
    CoverCandidates(u64, Result<Vec<super::library::Candidate>, String>),
    CoverImported(String, Option<PathBuf>),
    CoverSaved(String, Result<(), String>),
    ProjectSynced(Result<(Job, ProjectBible), String>),
    ProjectBibleSaved(String, String, Result<(), String>),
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
            notify(Event::ProjectsLoaded(load_project_summaries(&runtime)));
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
            Ok(Request::LoadProjects) => {
                notify(Event::ProjectsLoaded(load_project_summaries(runtime)));
            }
            Ok(Request::CreateProject {
                name,
                genre,
                use_subtitles,
                use_vision_refs,
                notes,
            }) => {
                let res = runtime
                    .create_project(&name, genre, None, use_subtitles, use_vision_refs, &notes)
                    .and_then(|proj| {
                        let bible = runtime.load_project_bible(&proj.id)?;
                        let jobs = runtime.project_jobs(&proj.id)?;
                        let dir = runtime.project_dir(&proj.id)?;
                        Ok((proj, bible, jobs, dir))
                    })
                    .map_err(|error| format!("{error:#}"));
                notify(Event::ProjectOpened(res));
                notify(Event::ProjectsLoaded(load_project_summaries(runtime)));
            }
            Ok(Request::OpenProject(id)) => {
                notify(Event::ProjectOpened(
                    open_project_bundle(runtime, &id).map_err(|error| format!("{error:#}")),
                ));
            }
            Ok(Request::RenameProject { id, name }) => {
                let res = runtime
                    .rename_project(&id, &name)
                    .map_err(|e| format!("{e:#}"));
                notify(Event::ProjectSaved(res));
                notify(Event::ProjectsLoaded(load_project_summaries(runtime)));
            }
            Ok(Request::InspectArchive(id)) => {
                let result = runtime
                    .project_jobs(&id)
                    .map(|jobs| {
                        jobs.iter()
                            .filter(|job| job.status != thuyet_minh::Status::Complete)
                            .count()
                    })
                    .map_err(|error| format!("{error:#}"));
                notify(Event::ArchiveInspected(id, result));
            }
            Ok(Request::ArchiveProject(id)) => {
                let result = if active.is_none() {
                    runtime
                        .archive_project(&id)
                        .map(|()| id)
                        .map_err(|e| format!("{e:#}"))
                } else {
                    Err("Đợi lượt thuyết minh hiện tại kết thúc trước khi xóa Project.".into())
                };
                notify(Event::ProjectArchived(result));
                notify(Event::ProjectsLoaded(load_project_summaries(runtime)));
            }
            Ok(Request::CoverSources(id)) => {
                let result = runtime
                    .project_jobs(&id)
                    .map(|jobs| {
                        let mut seen = std::collections::HashSet::new();
                        jobs.into_iter()
                            .rev()
                            .map(|job| job.source)
                            .filter(|path| path.is_file() && seen.insert(path.clone()))
                            .collect()
                    })
                    .map_err(|e| format!("{e:#}"));
                notify(Event::CoverSources(id, result));
            }
            Ok(Request::FindCovers { ticket, path }) => {
                let runtime = runtime.clone();
                let send = send.clone();
                let repaint = repaint.clone();
                std::thread::spawn(move || {
                    let result = runtime
                        .project_cover_candidates(&path)
                        .map(|frames| {
                            frames
                                .into_iter()
                                .filter_map(|frame| {
                                    Some(super::library::Candidate {
                                        seconds: frame.seconds,
                                        image: decode_cover(&frame.jpeg)?,
                                        jpeg: frame.jpeg,
                                    })
                                })
                                .collect()
                        })
                        .map_err(|e| format!("{e:#}"));
                    let _ = send.send(Event::CoverCandidates(ticket, result));
                    repaint.request_repaint();
                });
            }
            Ok(Request::ImportCover { id, path }) => {
                let res = runtime
                    .import_project_cover(&id, &path)
                    .map_err(|e| format!("{e:#}"));
                notify(Event::CoverSaved(id, res));
                notify(Event::ProjectsLoaded(load_project_summaries(runtime)));
            }
            Ok(Request::SaveCover { id, jpeg }) => {
                let res = runtime
                    .save_project_cover(&id, jpeg.as_deref())
                    .map_err(|e| format!("{e:#}"));
                notify(Event::CoverSaved(id, res));
                notify(Event::ProjectsLoaded(load_project_summaries(runtime)));
            }
            Ok(Request::SaveProject(proj)) => {
                let id = proj.id.clone();
                let res = runtime
                    .update_project(proj)
                    .map_err(|error| format!("{error:#}"));
                notify(Event::ProjectSettingsSaved(id, res));
                notify(Event::ProjectsLoaded(load_project_summaries(runtime)));
            }
            Ok(Request::SaveProjectBible {
                project_id,
                bible,
                expected,
            }) => {
                let res = runtime
                    .save_project_bible(&project_id, &bible, &expected)
                    .map_err(|error| format!("{error:#}"));
                notify(Event::ProjectBibleSaved(project_id, bible.revision, res));
                notify(Event::ProjectsLoaded(load_project_summaries(runtime)));
            }
            Ok(Request::RetrySync(id)) if active.is_none() => {
                let result = runtime.retry_project_sync(&id).and_then(|()| {
                    let job = runtime.load(&id)?;
                    let bible = runtime
                        .load_project_bible(job.project_id.as_deref().unwrap_or_default())?;
                    Ok((job, bible))
                });
                notify(Event::ProjectSynced(
                    result.map_err(|err| format!("{err:#}")),
                ));
                notify(Event::ProjectsLoaded(load_project_summaries(runtime)));
            }
            Ok(Request::Pause) => {
                if let Some((_, running)) = &active {
                    running.pause();
                }
            }
            Ok(Request::Revoice { id, voice }) if active.is_none() => {
                if let Ok(job) = runtime.load(&id)
                    && let Ok(bundle) = open_project_bundle(
                        runtime,
                        job.project_id
                            .as_deref()
                            .unwrap_or(thuyet_minh::project::LEGACY_PROJECT_ID),
                    )
                {
                    notify(Event::ProjectOpened(Ok(bundle)));
                }
                match runtime.start_with_voice(&id, &voice) {
                    Ok((job, running)) => {
                        notify(Event::Snapshot(job));
                        active = Some((id, running));
                    }
                    Err(error) => notify(Event::Error(format!("{error:#}"))),
                }
            }
            Ok(request @ (Request::StartInProject { .. } | Request::Resume(_)))
                if active.is_none() =>
            {
                let is_start = !matches!(request, Request::Resume(_));
                let ready = if is_start {
                    runtime.ensure_cloud_ready()
                } else {
                    Ok(())
                };
                match ready {
                    Err(error) => notify(Event::Error(format!("{error:#}"))),
                    Ok(()) => {
                        let job = match request {
                            Request::StartInProject {
                                project_id,
                                path,
                                use_subtitles,
                                translation_profile,
                                burn_subtitles,
                            } => runtime.create_in_project_with_export_options(
                                &project_id,
                                &path,
                                use_subtitles,
                                translation_profile,
                                burn_subtitles,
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

fn load_project_summaries(runtime: &Runtime) -> Result<Vec<ProjectSummary>, String> {
    let projects = runtime.list_projects().map_err(|e| format!("{e:#}"))?;
    let mut out = Vec::with_capacity(projects.len());
    for project in projects {
        let jobs = runtime.project_jobs(&project.id).unwrap_or_default();
        let bible = runtime
            .load_project_bible(&project.id)
            .unwrap_or_else(|_| ProjectBible::empty(&project.id));
        out.push(ProjectSummary {
            episode_count: jobs.len(),
            conflict_count: bible.pending_conflicts.len(),
            cover: runtime
                .project_cover(&project.id)
                .ok()
                .flatten()
                .and_then(|jpeg| decode_cover(&jpeg))
                .map(Arc::new),
            project,
        });
    }
    Ok(out)
}

pub(super) fn decode_cover(jpeg: &[u8]) -> Option<egui::ColorImage> {
    let image = image::load_from_memory_with_format(jpeg, image::ImageFormat::Jpeg)
        .ok()?
        .into_rgba8();
    Some(egui::ColorImage::from_rgba_unmultiplied(
        [image.width() as usize, image.height() as usize],
        image.as_raw(),
    ))
}

fn open_project_bundle(
    runtime: &Runtime,
    id: &str,
) -> anyhow::Result<(Project, ProjectBible, Vec<Job>, PathBuf)> {
    let project = runtime
        .get_project(id)?
        .ok_or_else(|| anyhow::anyhow!("Không tìm thấy Project"))?;
    let bible = runtime.load_project_bible(id)?;
    let jobs = runtime.project_jobs(id)?;
    let dir = runtime.project_dir(id)?;
    Ok((project, bible, jobs, dir))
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
