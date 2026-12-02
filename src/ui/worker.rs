use std::path::PathBuf;
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, Sender};
use std::time::{Duration, Instant};

use eframe::egui;
use thuyet_minh::{Job, RunningJob, Runtime};

pub enum Request {
    Start(PathBuf),
    Resume(String),
    Pause,
}

pub enum Event {
    Ready(Option<Job>),
    Snapshot(Job),
    Stopped(Job),
    Error(String),
    BrowseResult(Option<PathBuf>),
    ShellError(String),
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
            run(&runtime, &incoming, startup, &observed_frame, notify);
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
    notify: impl Fn(Event),
) {
    const POLL: Duration = Duration::from_millis(350);
    const HEARTBEAT: Duration = Duration::from_secs(120);
    let mut active: Option<(String, RunningJob)> = None;
    let mut heartbeat = Instant::now();
    let mut last_poll = Instant::now();

    loop {
        match incoming.recv_timeout(POLL) {
            Ok(Request::Pause) => {
                if let Some((_, running)) = &active {
                    running.pause();
                }
            }
            Ok(request) if active.is_none() => {
                let job = match request {
                    Request::Start(path) => runtime.create(&path),
                    Request::Resume(id) => runtime.load(&id),
                    Request::Pause => unreachable!(),
                };
                match job {
                    Ok(job) => {
                        let id = job.id.clone();
                        notify(Event::Snapshot(job.clone()));
                        match runtime.start(job) {
                            Ok(running) => active = Some((id, running)),
                            Err(error) => notify(Event::Error(error.to_string())),
                        }
                    }
                    Err(error) => notify(Event::Error(error.to_string())),
                }
            }
            Ok(_) | Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => {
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
