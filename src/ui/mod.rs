mod logo;
mod theme;
mod voices;
mod worker;

use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use eframe::egui::{
    self, Align, Color32, Frame, Layout, Margin, Rect, Stroke, StrokeKind, Ui, Vec2,
};
use thuyet_minh::auto_resume::{self, AutoResume, Decision, MAX_ATTEMPTS, Reason};
use thuyet_minh::{Job, Stage, Status, TranslationProfile, Voice};

use theme::{
    ALERT, AMBER, BACKDROP, BORDER, GOOD, Icon, MUTED, SURFACE, TEXT, button, configure, draw_icon,
    draw_success_check, heading,
};
use voices::{Outcome, VoiceDialog};
use worker::{Event, Request, ShellOrigin, Worker};

pub use theme::window_icon;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
enum Page {
    Select,
    Process,
    Result,
    History,
}

#[derive(Clone, Debug)]
struct PendingRun {
    target_job_id: Option<String>,
    is_revoice: bool,
    return_page: Page,
}

pub struct DubbingApp {
    page: Page,
    history_return: Page,
    history: Option<Result<Vec<Job>, String>>,
    mark: egui::TextureHandle,
    worker: Worker,
    voices: Vec<Voice>,
    preferred_voice: String,
    autonomous: Option<bool>,
    voice_dialog: Option<VoiceDialog>,
    job: Option<Job>,
    source: Option<PathBuf>,
    error: Option<String>,
    ready: bool,
    browsing: bool,
    working: bool,
    pausing: bool,
    closing: bool,
    /// The user pressed Pause for the job that is running now. Kept apart from the job id, which a new video
    /// does not have until its first snapshot arrives.
    stop_requested: bool,
    /// Which jobs the user stopped and how many automatic retries each failed step has had.
    auto: AutoResume,
    /// A failed job that resumes by itself at this time unless the user acts first.
    retry_at: Option<(String, Instant)>,
    /// Most recent start/resume request, so a cloud error can re-run it after the user fixes settings.
    last_start: Option<Request>,
    /// Queued start/resume to run automatically once the Cloud API dialog saves a working key.
    pending_start: Option<Request>,
    /// Active start/resume/revoice request waiting for its first snapshot or failure.
    pending_run: Option<PendingRun>,
    use_subtitles: bool,
    translation_profile: TranslationProfile,
    pending_screenshot: Option<(PathBuf, PathBuf)>,
    system_animations: bool,
    animate_override: Option<bool>,
    last_animation_check: Instant,
}

impl DubbingApp {
    pub fn new(ctx: &egui::Context) -> Self {
        configure(ctx);

        Self {
            page: Page::Select,
            history_return: Page::Select,
            history: None,
            mark: ctx.load_texture(
                "pha_ngu_mark",
                egui::ColorImage::from_rgba_unmultiplied([96, 96], &logo::raster_rgba(96)),
                egui::TextureOptions::LINEAR,
            ),
            worker: Worker::new(ctx),
            voices: Vec::new(),
            preferred_voice: String::new(),
            autonomous: None,
            voice_dialog: None,
            job: None,
            source: None,
            error: None,
            ready: false,
            browsing: false,
            working: false,
            pausing: false,
            closing: false,
            stop_requested: false,
            auto: AutoResume::default(),
            retry_at: None,
            last_start: None,
            pending_start: None,
            pending_run: None,
            use_subtitles: true,
            translation_profile: TranslationProfile::Auto,
            pending_screenshot: std::env::var_os("DUB_QA_SCREENSHOT_SOURCE")
                .zip(std::env::var_os("DUB_QA_SCREENSHOT_OUTPUT"))
                .map(|(source, output)| (source.into(), output.into())),
            system_animations: theme::system_animations(),
            animate_override: None,
            last_animation_check: Instant::now(),
        }
    }

    fn screenshot_fixture(&mut self, ctx: &egui::Context) {
        let captured = ctx.input(|input| {
            input.events.iter().find_map(|event| {
                if let egui::Event::Screenshot {
                    user_data, image, ..
                } = event
                {
                    Some((
                        user_data.data.as_ref()?.downcast_ref::<PathBuf>()?.clone(),
                        image.clone(),
                    ))
                } else {
                    None
                }
            })
        });
        if let Some((path, image)) = captured {
            let _ = image::save_buffer(
                path,
                image.as_raw(),
                image.width() as u32,
                image.height() as u32,
                image::ColorType::Rgba8,
            );
            self.working = false;
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        }
        if self.ready
            && let Some((source, output)) = self.pending_screenshot.take()
        {
            if std::env::var("DUB_QA_SCREENSHOT_VIEW").as_deref() == Ok("process")
                && let Some(mut job) = self.job.clone()
            {
                job.status = Status::Running;
                job.stage = Stage::Translate;
                job.progress = 0.57;
                job.checkpoint_at = SystemTime::now()
                    .duration_since(UNIX_EPOCH)
                    .unwrap_or_default()
                    .as_secs();
                job.message = "Đang dịch và biên tập lời thoại.".into();
                self.job = Some(job);
                self.working = true;
                self.page = Page::Process;
            } else {
                match std::env::var("DUB_QA_SCREENSHOT_VIEW").as_deref() {
                    Ok("home") => (),
                    Ok(view @ ("voices" | "revoice")) => {
                        if self.voice_dialog.is_none() {
                            if view == "revoice" {
                                if let Some(job) = self.job.clone() {
                                    self.page = Page::Result;
                                    self.open_revoice_dialog(&job.id, &job.voice);
                                }
                            } else {
                                self.open_voice_dialog();
                            }
                        }
                        // Capture the settled modal after its opening animation.
                        let opened = ctx.data_mut(|data| {
                            *data.get_temp_mut_or_insert_with(
                                egui::Id::new("demo_voice_opened"),
                                Instant::now,
                            )
                        });
                        if opened.elapsed() < Duration::from_millis(350)
                            || self
                                .voice_dialog
                                .as_ref()
                                .is_some_and(|dialog| dialog.loading)
                        {
                            self.pending_screenshot = Some((source, output));
                            ctx.request_repaint();
                            return;
                        }
                    }
                    Ok(view @ ("agy" | "recovery"))
                        if std::env::var_os("PHA_NGU_AGY_FIXTURE").is_some() =>
                    {
                        if self.voice_dialog.is_none() {
                            if view == "recovery" {
                                self.open_cloud_error_dialog(
                                    "Phiên đăng nhập Antigravity đã hết hạn.".into(),
                                );
                            } else {
                                self.open_cloud_dialog();
                            }
                        }
                        if !self
                            .voice_dialog
                            .as_ref()
                            .is_some_and(|dialog| dialog.check.is_some())
                        {
                            self.pending_screenshot = Some((source, output));
                            ctx.request_repaint();
                            return;
                        }
                    }
                    Ok("result") => self.page = Page::Result,
                    Ok("history") => {
                        if self.page != Page::History {
                            self.open_history();
                        }
                        if self.history.is_none() {
                            self.pending_screenshot = Some((source, output));
                            ctx.request_repaint();
                            return;
                        }
                    }
                    _ => self.select(source),
                }
            }
            ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(egui::UserData::new(
                output,
            )));
        }
    }

    fn receive_events(&mut self) {
        while let Ok(event) = self.worker.events.try_recv() {
            match event {
                Event::Ready(job) => {
                    self.job = job;
                    self.ready = true;
                }
                Event::Snapshot(job) => {
                    self.pending_run = None;
                    upgrade_start_to_resume(&mut self.last_start, &job.id);
                    self.job = Some(job);
                }
                Event::Stopped(mut job) => {
                    self.working = false;
                    self.pausing = false;
                    self.pending_run = None;
                    match job.status {
                        Status::Complete => {
                            self.page = Page::Result;
                        }
                        Status::Ready | Status::Running => {
                            self.error = Some(
                                "Tiến trình đã dừng đột ngột. Hãy thử lại từ điểm lưu gần nhất."
                                    .into(),
                            );
                            job.status = Status::Failed;
                        }
                        Status::Paused | Status::Failed => {}
                    }
                    self.plan_retry(&job);
                    if job.status == Status::Failed
                        && !self.closing
                        && !self.stop_requested
                        && self.retry_at.is_none()
                        && is_cloud_config_or_quota_error(&job.message)
                        && self.voice_dialog.is_none()
                    {
                        self.pending_start = Some(Request::Resume(job.id.clone()));
                        self.open_cloud_error_dialog(job.message.clone());
                    }
                    self.job = Some(job);
                }
                Event::StartError { job_id, error } => {
                    self.working = false;
                    self.pausing = false;
                    let matches_pending = self.pending_run.as_ref().is_some_and(|p| {
                        p.target_job_id.is_none() || job_id.is_none() || p.target_job_id == job_id
                    });
                    let pending = if matches_pending {
                        self.pending_run.take()
                    } else {
                        None
                    };
                    if is_cloud_config_or_quota_error(&error) {
                        self.error = None;
                        if let Some(prev) = pending
                            && self.job.is_none()
                        {
                            self.page = prev.return_page;
                        }
                        if let Some(req) = self.last_start.take() {
                            self.pending_start = Some(req);
                        }
                        if is_missing_cloud_config(&error) {
                            self.open_cloud_required_dialog();
                        } else {
                            self.open_cloud_error_dialog(error);
                        }
                    } else {
                        if let Some(prev) = pending
                            && (prev.is_revoice || self.job.is_none())
                        {
                            self.page = prev.return_page;
                        }
                        self.error = Some(error);
                    }
                }
                Event::StartCancelled => {
                    self.working = false;
                    self.pausing = false;
                    if let Some(prev) = self.pending_run.take()
                        && self.job.is_none()
                    {
                        self.page = prev.return_page;
                    }
                }
                Event::Error(error) => {
                    self.working = false;
                    self.pausing = false;
                    if is_cloud_config_or_quota_error(&error) {
                        self.error = None;
                        if is_missing_cloud_config(&error) {
                            self.open_cloud_required_dialog();
                        } else {
                            self.open_cloud_error_dialog(error);
                        }
                    } else {
                        self.error = Some(error);
                    }
                }
                Event::BrowseResult(path) => {
                    self.browsing = false;
                    if let Some(path) = path {
                        self.select(path);
                    }
                }
                Event::ShellError { origin, error } => {
                    if self.current_shell_origin() == origin {
                        self.error = Some(error);
                    }
                }
                Event::VoiceOptions(result) => match result {
                    Ok(options) => {
                        self.preferred_voice = options.preferred;
                        self.voices = options.voices;
                        if let Some(dialog) =
                            self.voice_dialog.as_mut().filter(|dialog| dialog.loading)
                        {
                            dialog.loading = false;
                            if !dialog.is_revoice() {
                                dialog.selection = self
                                    .voices
                                    .iter()
                                    .find(|voice| voice.id == self.preferred_voice)
                                    .or_else(|| self.voices.first())
                                    .map(|voice| voice.id.clone());
                            }
                        }
                    }
                    Err(error) => {
                        if let Some(dialog) =
                            self.voice_dialog.as_mut().filter(|dialog| dialog.loading)
                        {
                            dialog.loading = false;
                            dialog.error = Some(error);
                        }
                    }
                },
                Event::VoiceSaved(result) => match result {
                    Ok(voice) => {
                        if let Some(voice) = voice {
                            self.preferred_voice = voice;
                        }
                        self.close_voice_dialog();
                        if let Some(pending) = self.pending_start.take() {
                            self.begin(pending);
                        }
                    }
                    Err(error) => {
                        if let Some(dialog) = &mut self.voice_dialog {
                            dialog.saving = false;
                            dialog.error = Some(error);
                        }
                    }
                },
                Event::CloudSettings(result) => {
                    self.autonomous = result.as_ref().ok().map(|settings| settings.autonomous);
                    if let Some(dialog) = &mut self.voice_dialog {
                        match result {
                            Ok(settings) => dialog.cloud = Some(settings),
                            Err(error) => dialog.cloud_error = Some(error),
                        }
                    }
                }
                Event::CloudChecked { cancel, result } => {
                    if let Some(dialog) = &mut self.voice_dialog {
                        dialog.finish_check(&cancel, result);
                    }
                }
                Event::VoicePlayback(id, result) => {
                    if let Some(dialog) = &mut self.voice_dialog {
                        dialog.preview_started(id, result);
                    }
                }
                Event::History(result) => self.history = Some(result),
            }
        }
    }

    fn select(&mut self, path: PathBuf) {
        let mp4 = path
            .extension()
            .and_then(|extension| extension.to_str())
            .is_some_and(|extension| extension.eq_ignore_ascii_case("mp4"));
        if mp4 {
            self.source = Some(path);
            self.error = None;
        } else {
            self.error = Some("Hãy chọn một tệp video có đuôi .mp4.".into());
        }
    }

    fn effective_animate_background(&self) -> bool {
        self.animate_override.unwrap_or(self.system_animations)
    }

    fn refresh_system_animations(&mut self, force: bool) {
        if force || self.last_animation_check.elapsed() >= Duration::from_secs(2) {
            self.system_animations = theme::system_animations();
            self.last_animation_check = Instant::now();
        }
    }

    fn current_shell_origin(&self) -> ShellOrigin {
        ShellOrigin {
            page: self.page,
            job_id: self.job.as_ref().map(|j| j.id.clone()),
        }
    }

    fn can_resume_current_job(&self) -> bool {
        let Some(job) = &self.job else {
            return false;
        };
        if job.status == Status::Complete {
            return false;
        }
        self.pending_run
            .as_ref()
            .is_none_or(|p| !p.is_revoice && p.target_job_id.as_deref() == Some(job.id.as_str()))
    }

    fn browse(&mut self, ctx: &egui::Context) {
        self.browsing = true;
        let callback = self.worker.callback.clone();
        let ctx = ctx.clone();
        std::thread::spawn(move || {
            let path = rfd::FileDialog::new()
                .set_title("Chọn phim tiếng Trung")
                .add_filter("Video MP4", &["mp4"])
                .pick_file();
            let _ = callback.send(Event::BrowseResult(path));
            ctx.request_repaint();
        });
    }

    fn voice_name(&self, id: &str) -> Option<&str> {
        self.voices
            .iter()
            .find(|voice| voice.id == id)
            .map(|voice| voice.name.as_str())
    }

    fn voice_label(&self, id: &str) -> Option<String> {
        self.voice_name(id).map(|name| format!("Giọng đọc: {name}"))
    }

    fn open_settings_dialog(&mut self, mut dialog: VoiceDialog) {
        if !self.worker.send(Request::LoadVoices) {
            dialog.loading = false;
            dialog.error = Some("Không tải được danh sách giọng. Hãy mở lại ứng dụng.".into());
        }
        self.voice_dialog = Some(dialog);
    }

    fn open_voice_dialog(&mut self) {
        self.open_settings_dialog(VoiceDialog::new());
    }

    fn open_cloud_dialog(&mut self) {
        self.open_settings_dialog(VoiceDialog::cloud());
    }

    fn open_cloud_required_dialog(&mut self) {
        self.open_settings_dialog(VoiceDialog::cloud_required());
    }

    fn open_cloud_error_dialog(&mut self, detail: String) {
        self.open_settings_dialog(VoiceDialog::cloud_error(detail));
    }

    /// Choose another voice for the finished job `id`, read with `current` now.
    fn open_revoice_dialog(&mut self, id: &str, current: &str) {
        let mut dialog = VoiceDialog::revoice(id.to_owned(), current.to_owned());
        if self.voices.is_empty() {
            if !self.worker.send(Request::LoadVoices) {
                dialog.loading = false;
                dialog.error = Some("Không tải được danh sách giọng. Hãy mở lại ứng dụng.".into());
            }
        } else {
            dialog.loading = false;
        }
        self.voice_dialog = Some(dialog);
    }

    fn close_voice_dialog(&mut self) {
        let _ = self.worker.send(Request::StopVoice);
        self.voice_dialog = None;
    }

    fn open_history(&mut self) {
        if self.page == Page::History {
            return;
        }
        self.history_return = self.page;
        self.page = Page::History;
        self.error = None;
        self.history = None;
        if !self.worker.send(Request::History) {
            self.history = Some(Err("Không mở được lịch sử. Hãy mở lại ứng dụng.".into()));
        }
    }

    fn open_result(&mut self, ctx: &egui::Context, path: &Path) {
        self.error = None;
        let path = path.to_path_buf();
        let origin = self.current_shell_origin();
        let callback = self.worker.callback.clone();
        let ctx = ctx.clone();
        std::thread::spawn(move || {
            if let Err(error) = open_in_windows(&path) {
                let _ = callback.send(Event::ShellError { origin, error });
                ctx.request_repaint();
            }
        });
    }

    /// A start the user asked for. The job is theirs again: its stop mark and its retry count are cleared.
    fn begin(&mut self, request: Request) {
        if let Request::Resume(id) | Request::Revoice { id, .. } = &request {
            self.auto.user_started(id);
        }
        self.retry_at = None;
        self.stop_requested = false;
        self.send_start(request);
    }

    /// The resume the app itself starts after a failure. It keeps the retry count.
    fn begin_auto(&mut self, id: String) {
        self.send_start(Request::Resume(id));
    }

    /// After a job ends in `Failed`: resume it by itself a few times, unless the user stopped it.
    fn plan_retry(&mut self, job: &Job) {
        self.retry_at = None;
        if self.closing || self.stop_requested {
            self.auto.user_stopped(&job.id);
            return;
        }
        match self.auto.failed(job) {
            Decision::Retry { after, attempt } => {
                self.retry_at = Some((job.id.clone(), Instant::now() + after));
                self.error = Some(format!(
                    "{} Ứng dụng sẽ tự thử lại sau {} giây (lần {attempt}/{MAX_ATTEMPTS}). Bấm Tạm dừng hoặc Quay lại danh sách tập để dừng việc này.",
                    job.message,
                    after.as_secs()
                ));
            }
            Decision::Leave(Reason::NotFailed | Reason::StoppedByUser) => {}
            Decision::Leave(reason) => {
                self.error = Some(format!("{} {}", job.message, auto_resume::explain(reason)));
            }
        }
    }

    /// The user left a failed job: nothing is resumed behind their back.
    fn cancel_retry(&mut self) {
        if let Some((id, _)) = self.retry_at.take() {
            self.auto.user_stopped(&id);
        }
    }

    fn send_start(&mut self, request: Request) {
        self.error = None;
        let previous_page = self.page;
        let tracked =
            matches!(request, Request::Start { .. } | Request::Resume(_)).then(|| request.clone());
        let pending = match &request {
            Request::Revoice { id, .. } => PendingRun {
                target_job_id: Some(id.clone()),
                is_revoice: true,
                return_page: previous_page,
            },
            Request::Start { .. } => PendingRun {
                target_job_id: None,
                is_revoice: false,
                return_page: previous_page,
            },
            Request::Resume(id) => PendingRun {
                target_job_id: Some(id.clone()),
                is_revoice: false,
                return_page: previous_page,
            },
            _ => PendingRun {
                target_job_id: None,
                is_revoice: false,
                return_page: previous_page,
            },
        };
        if self.worker.send(request) {
            if pending.is_revoice
                || pending.target_job_id.is_none()
                || self.job.as_ref().map(|j| j.id.as_str()) != pending.target_job_id.as_deref()
            {
                self.job = None;
            }
            if let Some(tracked) = tracked {
                self.last_start = Some(tracked);
            }
            self.pending_run = Some(pending);
            self.page = Page::Process;
            self.working = true;
            self.pausing = false;
        } else {
            self.error = Some("Tiến trình đã dừng. Hãy mở lại ứng dụng.".into());
        }
    }

    fn pause(&mut self) {
        self.stop_requested = true;
        if let Some(job) = &self.job {
            self.auto.user_stopped(&job.id);
        }
        self.retry_at = None;
        self.pausing = self.worker.send(Request::Pause);
        if !self.pausing {
            self.error = Some("Không gửi được yêu cầu tạm dừng.".into());
            self.closing = false;
        }
    }
    fn translation_label(&self) -> &'static str {
        match self.autonomous {
            Some(true) => voices::SELF_EDIT,
            Some(false) => voices::CHAT,
            None => "Cài đặt dịch",
        }
    }

    fn select_page(&mut self, ui: &mut Ui) {
        ui.label(heading("Chọn phim tiếng Trung", 44.0));
        ui.label(copy(
            "Dịch và đọc lời thoại bằng tiếng Việt. Phụ đề Việt được gắn trực tiếp lên hình.",
            17.0,
        ));
        ui.add_space(30.0);

        let hovering = ui.input(|input| !input.raw.hovered_files.is_empty());
        let fill = if hovering { BORDER } else { SURFACE };
        let stroke = if hovering { AMBER } else { BORDER };
        Frame::new()
            .fill(fill)
            .stroke(Stroke::new(1.0_f32, stroke))
            .corner_radius(13.0)
            .inner_margin(Margin::symmetric(25, 20))
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.horizontal(|ui| {
                    badge(ui, Icon::Film, AMBER);
                    ui.add_space(8.0);
                    ui.vertical(|ui| {
                        if let Some(path) = &self.source {
                            ui.label(heading(&name(path), 22.0))
                                .on_hover_text(normal_windows_path(path).display().to_string());
                            ui.label(copy("Sẵn sàng thuyết minh", 15.0));
                        } else {
                            ui.label(heading("Thả video MP4 vào đây", 22.0));
                            ui.label(copy("Hoặc chọn tệp từ máy tính.", 15.0));
                        }
                    });
                });
                ui.add_space(13.0);
                if self.source.is_some() {
                    if self.autonomous == Some(false) {
                        egui::ComboBox::from_label("Thể loại")
                            .selected_text(self.translation_profile.label())
                            .show_ui(ui, |ui| {
                                for profile in TranslationProfile::ALL {
                                    ui.selectable_value(
                                        &mut self.translation_profile,
                                        profile,
                                        profile.label(),
                                    );
                                }
                            });
                    }
                    ui.checkbox(
                        &mut self.use_subtitles,
                        heading("Ưu tiên phụ đề khi dịch", 15.0),
                    )
                    .on_hover_text("Đọc track chữ hoặc nhận dạng phụ đề trên hình bằng CPU.");
                    ui.add_space(12.0);
                }
                ui.horizontal_wrapped(|ui| {
                    let enabled = self.ready && !self.browsing;
                    let title = match (self.source.is_some(), self.browsing) {
                        (_, true) => "Đang mở hộp thoại…",
                        (true, false) => "Đổi video",
                        (false, false) => "Chọn video",
                    };
                    if button(ui, Icon::Browse, title, self.source.is_none(), enabled) {
                        self.browse(ui.ctx());
                    }
                    if let Some(path) = &self.source
                        && button(ui, Icon::Arrow, "Bắt đầu thuyết minh", true, enabled)
                    {
                        let path = path.clone();
                        self.job = None;
                        self.begin(Request::Start {
                            path,
                            use_subtitles: self.use_subtitles,
                            translation_profile: self.translation_profile,
                        });
                    }
                });
            });

        ui.add_space(18.0);
        ui.horizontal_wrapped(|ui| {
            let voice_text = self
                .voice_label(&self.preferred_voice)
                .unwrap_or_else(|| "Giọng đọc".into());
            if button(
                ui,
                Icon::Settings,
                self.translation_label(),
                false,
                self.ready,
            ) {
                self.open_cloud_dialog();
            }
            if button(ui, Icon::Wave, &voice_text, false, self.ready) {
                self.open_voice_dialog();
            }
            if button(ui, Icon::Clock, "Lịch sử", false, self.ready) {
                self.open_history();
            }
        });
        if let Some(job) = self
            .job
            .as_ref()
            .filter(|job| job.status != Status::Complete)
        {
            ui.add_space(8.0);
            if button(ui, Icon::Play, "Tiếp tục phiên trước", false, self.ready) {
                self.begin(Request::Resume(job.id.clone()));
            }
        }
    }
    fn process_page(&mut self, ui: &mut Ui) {
        let motion = self.working && !self.pausing && self.effective_animate_background();
        let job = self.job.as_ref();
        let title = match (self.working, self.pausing, job.map(|job| job.status)) {
            (_, true, _) => "Đang lưu điểm dừng",
            (true, false, _) => "Đang thuyết minh",
            (false, false, Some(Status::Paused | Status::Running)) => "Đã tạm dừng",
            (false, false, Some(Status::Failed)) if self.retry_at.is_some() => {
                "Gặp lỗi, sắp tự thử lại"
            }
            (false, false, Some(Status::Failed)) => "Cần xử lý lỗi",
            _ => "Chuẩn bị thuyết minh",
        };
        ui.label(heading(title, 35.0));
        if let Some(path) = job.map(|job| &job.source).or(self.source.as_ref()) {
            ui.add(egui::Label::new(copy(&name(path), 16.0)).truncate())
                .on_hover_text(normal_windows_path(path).display().to_string());
        }
        theme::process_wave(ui, motion);

        let stage = job.map_or(Stage::Preview, |job| job.stage);
        let (progress, percent) = process_progress(job.map_or(0.0, |job| job.progress));
        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(23, 33, 54, 220))
            .stroke(Stroke::new(1.0_f32, BORDER))
            .corner_radius(13.0)
            .inner_margin(Margin::symmetric(22, 20))
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.horizontal(|ui| {
                    badge(ui, Icon::Wave, AMBER);
                    ui.add_space(7.0);
                    ui.vertical(|ui| {
                        ui.label(copy(
                            &format!("Bước {} trên {}", stage.index() + 1, Stage::ALL.len()),
                            14.0,
                        ));
                        ui.label(heading(stage.label(), 23.0));
                    });
                });
                ui.add_space(13.0);
                ui.add(
                    egui::ProgressBar::new(progress)
                        .fill(AMBER)
                        .desired_height(15.0),
                );
                ui.horizontal(|ui| {
                    ui.label(copy(&format!("{percent}% hoàn thành"), 15.0));
                    if let Some(clock) = job.filter(|job| job.checkpoint_at != 0) {
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            let age = checkpoint_age(clock.checkpoint_at).as_secs();
                            ui.label(copy(&checkpoint_text(age), 13.0));
                            let (rect, _) =
                                ui.allocate_exact_size(Vec2::splat(15.0), egui::Sense::hover());
                            draw_icon(ui, Icon::Clock, rect.center(), 15.0, MUTED);
                        });
                    }
                });
                if let Some(job) =
                    job.filter(|job| !job.message.is_empty() && job.message != stage.label())
                {
                    ui.label(copy(&job.message, 15.0));
                }
                if let Some(job) = job.filter(|job| self.working && job.checkpoint_at > 0)
                    && checkpoint_age(job.checkpoint_at) > Duration::from_secs(135)
                {
                    ui.label(
                        egui::RichText::new("Đã quá 2 phút kể từ lần lưu gần nhất.")
                            .size(15.0)
                            .color(ALERT),
                    );
                }
            });

        ui.add_space(11.0);
        stage_line(ui, stage);
        ui.add_space(19.0);

        let id = job.map(|job| job.id.clone());
        ui.horizontal_wrapped(|ui| {
            if self.working {
                let label = if self.pausing {
                    "Đang tạm dừng…"
                } else {
                    "Tạm dừng"
                };
                if button(ui, Icon::Pause, label, true, !self.pausing) {
                    self.pause();
                }
            } else {
                let retry = job_status_is_failed(self.job.as_ref());
                let title = if retry { "Thử lại" } else { "Tiếp tục" };
                let can_resume = self.can_resume_current_job();
                if button(ui, Icon::Play, title, true, can_resume)
                    && let Some(id) = id
                {
                    self.begin(Request::Resume(id));
                }
                if button(ui, Icon::Film, "Quay lại", false, true) {
                    self.cancel_retry();
                    self.page = Page::Select;
                    self.error = None;
                }
            }
            if self.working {
                let mut enabled = self.effective_animate_background();
                if ui.checkbox(&mut enabled, "Hiệu ứng nền").changed() {
                    self.animate_override = Some(enabled);
                }
            }
        });
    }

    fn result_page(&mut self, ui: &mut Ui) {
        ui.horizontal(|ui| {
            let (rect, _) = ui.allocate_exact_size(Vec2::splat(66.0), egui::Sense::hover());
            draw_success_check(ui, rect.center(), 64.0);
            ui.add_space(10.0);
            ui.vertical(|ui| {
                ui.label(heading("Video đã sẵn sàng", 43.0));
                ui.label(copy(
                    "Mở video để nghe lại bản thuyết minh tiếng Việt.",
                    17.0,
                ));
            });
        });
        ui.add_space(28.0);
        let Some(job) = &self.job else {
            return;
        };
        let output = job.output.clone();
        let voices = self.voice_label(&job.voice);
        let job_id = job.id.clone();
        let current_voice = job.voice.clone();
        let earlier = job.earlier_outputs.clone();
        Frame::new()
            .fill(SURFACE)
            .stroke(Stroke::new(1.0_f32, BORDER))
            .corner_radius(13.0)
            .inner_margin(Margin::symmetric(24, 20))
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.horizontal(|ui| {
                    badge(ui, Icon::Film, AMBER);
                    ui.add_space(8.0);
                    ui.vertical(|ui| {
                        ui.label(heading(&name(&output), 22.0));
                        if let Some(voices) = &voices {
                            ui.label(copy(voices, 14.0));
                        }
                    });
                });
                ui.add_space(16.0);
                ui.horizontal_wrapped(|ui| {
                    if button(ui, Icon::Play, "Phát video", true, true) {
                        self.open_result(ui.ctx(), &output);
                    }
                    if let Some(folder) = output.parent()
                        && button(ui, Icon::Folder, "Mở thư mục", false, true)
                    {
                        self.open_result(ui.ctx(), folder);
                    }
                    if button(
                        ui,
                        Icon::Wave,
                        "Đổi giọng đọc",
                        false,
                        self.voice_dialog.is_none(),
                    ) {
                        self.open_revoice_dialog(&job_id, &current_voice);
                    }
                });
                for old in &earlier {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(copy(&format!("Bản trước: {}", name(old)), 14.0));
                        if old.is_file() && button(ui, Icon::Play, "Phát", false, true) {
                            self.open_result(ui.ctx(), old);
                        }
                    });
                }
            });
        ui.add_space(22.0);
        ui.horizontal_wrapped(|ui| {
            if button(ui, Icon::Film, "Chọn video khác", true, true) {
                self.page = Page::Select;
                self.source = None;
                self.error = None;
            }
            if button(ui, Icon::Clock, "Lịch sử", false, true) {
                self.open_history();
            }
        });
    }

    fn history_page(&mut self, ui: &mut Ui) {
        ui.label(heading("Lịch sử thuyết minh", 43.0));
        ui.label(copy(
            "Tiếp tục xử lý, đổi giọng đọc hoặc mở lại video đã xuất.",
            17.0,
        ));
        ui.add_space(18.0);

        let jobs = match &self.history {
            None => {
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label(copy("Đang tải lịch sử…", 15.0));
                });
                return;
            }
            Some(Err(error)) => {
                ui.label(egui::RichText::new(error).size(15.0).color(ALERT));
                return;
            }
            Some(Ok(jobs)) if jobs.is_empty() => {
                ui.label(copy("Chưa có lần thuyết minh nào.", 16.0));
                return;
            }
            Some(Ok(jobs)) => jobs,
        };
        let mut resume = None;
        let mut open = None;
        let mut revoice = None;
        for job in jobs {
            ui.push_id(&job.id, |ui| {
                Frame::new()
                    .fill(SURFACE)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .corner_radius(10.0)
                    .inner_margin(Margin::symmetric(17, 12))
                    .show(ui, |ui| {
                        ui.set_min_width(ui.available_width());
                        ui.label(heading(&name(&job.source), 19.0))
                            .on_hover_text(normal_windows_path(&job.source).display().to_string());
                        ui.horizontal_wrapped(|ui| {
                            let (status, color) = match job.status {
                                Status::Complete => ("Đã xuất", GOOD),
                                Status::Paused => ("Tạm dừng", AMBER),
                                Status::Failed => ("Gặp lỗi", ALERT),
                                Status::Ready => ("Đang chờ", MUTED),
                                Status::Running => ("Chưa hoàn tất", MUTED),
                            };
                            ui.label(egui::RichText::new(status).size(14.0).color(color));
                            if let Some(voices) = self.voice_label(&job.voice) {
                                ui.label(copy(&voices, 14.0));
                            }
                            ui.label(copy(
                                &processing_time(job.elapsed_ms, job.elapsed_estimated),
                                14.0,
                            ));
                            if job.checkpoint_at != 0 {
                                ui.label(copy(&history_age(job.checkpoint_at), 14.0));
                            }
                        });
                        if job.status == Status::Complete {
                            ui.add_space(4.0);
                            ui.horizontal_wrapped(|ui| {
                                if button(ui, Icon::Play, "Phát video", false, true) {
                                    open = Some(job.output.clone());
                                }
                                if let Some(folder) = job.output.parent()
                                    && button(ui, Icon::Folder, "Mở thư mục", false, true)
                                {
                                    open = Some(folder.to_path_buf());
                                }
                                if button(
                                    ui,
                                    Icon::Wave,
                                    "Đổi giọng đọc",
                                    false,
                                    self.voice_dialog.is_none(),
                                ) {
                                    revoice = Some((job.id.clone(), job.voice.clone()));
                                }
                            });
                        } else if button(ui, Icon::Play, "Tiếp tục", false, !self.working) {
                            resume = Some(job.id.clone());
                        }
                    });
            });
        }
        if let Some(id) = resume {
            self.begin(Request::Resume(id));
        }
        if let Some(path) = open {
            self.open_result(ui.ctx(), &path);
        }
        if let Some((id, voice)) = revoice {
            self.open_revoice_dialog(&id, &voice);
        }
    }
}

impl eframe::App for DubbingApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.worker.tick();
        self.receive_events();
        let focused = ctx.input(|i| i.focused);
        self.refresh_system_animations(focused);
        self.screenshot_fixture(ctx);
        if self.working && ctx.input(|input| input.viewport().close_requested()) {
            ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
            self.closing = true;
            self.pause();
        }
        if self.closing && !self.working {
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        }
        if let Some((id, due)) = self.retry_at.clone() {
            if !self.auto.may_run(&id) || self.closing {
                self.retry_at = None;
            } else if !self.working && self.page == Page::Process && Instant::now() >= due {
                self.retry_at = None;
                self.begin_auto(id);
            }
        }
        if self.page == Page::Select && self.ready && !self.working && self.voice_dialog.is_none() {
            let dropped = ctx.input(|input| {
                input
                    .raw
                    .dropped_files
                    .iter()
                    .find_map(|file| file.path.clone())
            });
            if let Some(path) = dropped {
                self.select(path);
            }
        }
        ctx.request_repaint_after(Duration::from_secs(1));

        egui::TopBottomPanel::top("menu_bar")
            .frame(
                Frame::new()
                    .fill(BACKDROP)
                    .inner_margin(Margin::symmetric(16, 4))
                    .stroke(Stroke::new(1.0_f32, BORDER)),
            )
            .show(ctx, |ui| {
                egui::MenuBar::new().ui(ui, |ui| {
                    ui.menu_button("Tệp", |ui| {
                        if ui
                            .add_enabled(
                                self.ready && !self.browsing && !self.working,
                                egui::Button::new("Chọn video…"),
                            )
                            .clicked()
                        {
                            ui.close();
                            self.page = Page::Select;
                            self.browse(ctx);
                        }
                        let can_settings = self.ready && self.voice_dialog.is_none();
                        if ui
                            .add_enabled(can_settings, egui::Button::new("Cài đặt…"))
                            .clicked()
                        {
                            ui.close();
                            self.open_voice_dialog();
                        }
                        if ui
                            .add_enabled(
                                can_settings,
                                egui::Button::new("Cấu hình Antigravity (agy)…"),
                            )
                            .clicked()
                        {
                            ui.close();
                            self.open_cloud_dialog();
                        }
                        if ui
                            .add_enabled(self.ready && !self.working, egui::Button::new("Lịch sử"))
                            .clicked()
                        {
                            ui.close();
                            self.open_history();
                        }
                        ui.separator();
                        if ui.button("Thoát").clicked() {
                            ui.close();
                            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                        }
                    });
                    ui.menu_button("Trợ giúp", |ui| {
                        if ui.button("GitHub — tuanlh/pha-ngu").clicked() {
                            ui.close();
                            ctx.open_url(egui::OpenUrl::new_tab(
                                "https://github.com/tuanlh/pha-ngu",
                            ));
                        }
                        if ui.button("Bản phát hành (Releases)").clicked() {
                            ui.close();
                            ctx.open_url(egui::OpenUrl::new_tab(
                                "https://github.com/tuanlh/pha-ngu/releases",
                            ));
                        }
                        if ui.button("Trang giới thiệu").clicked() {
                            ui.close();
                            ctx.open_url(egui::OpenUrl::new_tab(
                                "https://tuanlh.github.io/pha-ngu/",
                            ));
                        }
                    });
                });
            });

        let go_back = egui::TopBottomPanel::top("workflow")
            .frame(
                Frame::new()
                    .fill(SURFACE)
                    .inner_margin(Margin::symmetric(28, 13))
                    .stroke(Stroke::new(1.0_f32, BORDER)),
            )
            .show(ctx, |ui| workflow_header(ui, self.page, &self.mark))
            .inner;
        if go_back {
            self.page = self.history_return;
            self.error = None;
        }

        egui::CentralPanel::default()
            .frame(
                Frame::new()
                    .fill(BACKDROP)
                    .inner_margin(Margin::symmetric(28, 24)),
            )
            .show(ctx, |ui| {
                theme::glass_background(
                    ui,
                    self.page == Page::Process
                        && self.working
                        && self.effective_animate_background(),
                );
                egui::ScrollArea::vertical()
                    .id_salt(self.page)
                    .show(ui, |ui| {
                        let width = ui.available_width().clamp(0.0, 832.0);
                        let inset = ((ui.available_width() - width) / 2.0).max(0.0);
                        ui.horizontal_top(|ui| {
                            ui.add_space(inset);
                            ui.vertical(|ui| {
                                ui.set_width(width);
                                ui.add_space(23.0);
                                match self.page {
                                    Page::Process => self.process_page(ui),
                                    Page::Result => self.result_page(ui),
                                    Page::History => self.history_page(ui),
                                    Page::Select => self.select_page(ui),
                                }
                                if let Some(error) = &self.error {
                                    ui.add_space(18.0);
                                    ui.label(egui::RichText::new(error).size(16.0).color(ALERT));
                                }
                            });
                        });
                    });
            });
        if let Some(dialog) = &mut self.voice_dialog {
            match dialog.show(ctx, &self.voices, &self.worker) {
                Outcome::Open => {}
                Outcome::Close => {
                    self.pending_start = None;
                    self.close_voice_dialog();
                }
                Outcome::Revoice { job, voice } => {
                    self.close_voice_dialog();
                    self.begin(Request::Revoice { id: job, voice });
                }
            }
        }
    }
}

fn workflow_header(ui: &mut Ui, page: Page, mark: &egui::TextureHandle) -> bool {
    ui.horizontal(|ui| {
        ui.add(egui::Image::from_texture((mark.id(), Vec2::splat(53.0))));
        ui.vertical(|ui| {
            ui.spacing_mut().item_spacing.y = 0.0;
            ui.label(heading("Phá Ngữ", 25.0));
            ui.label(copy("Phá rào ngôn ngữ, trọn vẹn thước phim", 13.0));
        });
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            if page == Page::History {
                return button(ui, Icon::Close, "Quay lại", false, true);
            }
            let steps = [
                (Page::Select, "1  Chọn video"),
                (Page::Process, "2  Xử lý"),
                (Page::Result, "3  Kết quả"),
            ];
            for (index, (step, label)) in steps.into_iter().enumerate().rev() {
                if index < 2 {
                    let (rect, _) =
                        ui.allocate_exact_size(Vec2::new(14.0, 1.0), egui::Sense::hover());
                    ui.painter().hline(
                        rect.x_range(),
                        rect.center().y,
                        Stroke::new(1.0_f32, BORDER),
                    );
                }
                ui.label(
                    egui::RichText::new(label)
                        .size(14.0)
                        .color(if page == step { AMBER } else { MUTED }),
                );
            }
            false
        })
        .inner
    })
    .inner
}

fn stage_line(ui: &mut Ui, stage: Stage) {
    let width = ui.available_width();
    let number = Stage::ALL.len();
    let cell_width = (width - ui.spacing().item_spacing.x * (number - 1) as f32) / number as f32;
    ui.horizontal(|ui| {
        for item in Stage::ALL {
            ui.vertical(|ui| {
                ui.set_width(cell_width);
                let (track, _) =
                    ui.allocate_exact_size(Vec2::new(cell_width, 4.0), egui::Sense::hover());
                let color = if item.index() <= stage.index() {
                    AMBER
                } else {
                    BORDER
                };
                ui.painter().rect_filled(track, 2.0, color);
                ui.label(
                    egui::RichText::new(item.label())
                        .size(13.0)
                        .color(if item == stage { TEXT } else { MUTED }),
                );
            });
        }
    });
}

fn badge(ui: &mut Ui, icon: Icon, color: Color32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(43.0), egui::Sense::hover());
    ui.painter().rect(
        Rect::from_center_size(rect.center(), Vec2::splat(41.0)),
        10.0,
        BACKDROP,
        Stroke::new(1.0_f32, BORDER),
        StrokeKind::Inside,
    );
    draw_icon(ui, icon, rect.center(), 24.0, color);
}

fn copy(text: &str, size: f32) -> egui::RichText {
    egui::RichText::new(text).size(size).color(MUTED)
}

fn name(path: &Path) -> String {
    path.file_name()
        .unwrap_or(path.as_os_str())
        .to_string_lossy()
        .into_owned()
}

fn job_status_is_failed(job: Option<&Job>) -> bool {
    job.is_some_and(|job| job.status == Status::Failed)
}

fn checkpoint_age(timestamp: u64) -> Duration {
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default();
    now.saturating_sub(Duration::from_secs(timestamp))
}

fn checkpoint_text(age: u64) -> String {
    match age {
        0..=9 => "Vừa lưu tiến trình".into(),
        10..=59 => format!("Đã lưu {age} giây trước"),
        _ => format!("Đã lưu {} phút trước", age / 60),
    }
}

fn history_age(timestamp: u64) -> String {
    let age = checkpoint_age(timestamp).as_secs();
    match age {
        0..=59 => "Vừa cập nhật".into(),
        60..=3599 => format!("{} phút trước", age / 60),
        3600..=86399 => format!("{} giờ trước", age / 3600),
        _ => format!("{} ngày trước", age / 86400),
    }
}

fn processing_time(elapsed_ms: Option<u64>, estimated: bool) -> String {
    let Some(elapsed_ms) = elapsed_ms else {
        return "Chưa có thời gian xử lý".into();
    };
    if elapsed_ms < 1_000 {
        return if estimated {
            "Ước tính xử lý dưới 1 giây".into()
        } else {
            "Xử lý dưới 1 giây".into()
        };
    }
    let seconds = elapsed_ms / 1_000;
    let clock = match seconds {
        0..=3599 => format!("{}:{:02}", seconds / 60, seconds % 60),
        _ => format!(
            "{}:{:02}:{:02}",
            seconds / 3_600,
            seconds / 60 % 60,
            seconds % 60
        ),
    };
    let estimate = if estimated { "≈ " } else { "" };
    format!("Thời gian xử lý {estimate}{clock}")
}

fn normal_windows_path(path: &Path) -> PathBuf {
    use std::path::{Component, Prefix};

    let mut components = path.components();
    match components.next() {
        Some(Component::Prefix(prefix)) => match prefix.kind() {
            Prefix::VerbatimDisk(drive) => {
                let mut drive = PathBuf::from(format!("{}:", char::from(drive)));
                drive.extend(components);
                drive
            }
            Prefix::VerbatimUNC(server, share) => {
                let mut unc = std::ffi::OsString::from(r"\\");
                unc.push(server);
                unc.push(r"\");
                unc.push(share);
                let mut unc = PathBuf::from(unc);
                if matches!(components.clone().next(), Some(Component::RootDir)) {
                    components.next();
                }
                unc.extend(components);
                unc
            }
            _ => path.into(),
        },
        _ => path.into(),
    }
}

fn open_in_windows(path: &Path) -> Result<(), String> {
    let shell_path = normal_windows_path(path);
    if !shell_path.exists() {
        return Err("Tệp hoặc thư mục đã được di chuyển hoặc không còn tồn tại.".into());
    }
    let explorer = std::env::var_os("WINDIR").map_or_else(
        || PathBuf::from("explorer.exe"),
        |dir| PathBuf::from(dir).join("explorer.exe"),
    );
    Command::new(explorer)
        .arg(shell_path)
        .spawn()
        .map(|_| ())
        .map_err(|error| format!("Windows không mở được tệp hoặc thư mục. {error}"))
}

fn process_progress(raw: f32) -> (f32, u32) {
    let bar = if raw.is_finite() {
        raw.clamp(0.0, 0.99)
    } else {
        0.0
    };
    let percent = (bar * 100.0).round().min(99.0) as u32;
    (bar, percent)
}

fn upgrade_start_to_resume(last_start: &mut Option<Request>, job_id: &str) {
    if matches!(last_start, Some(Request::Start { .. })) {
        *last_start = Some(Request::Resume(job_id.to_owned()));
    }
}

fn is_missing_cloud_config(message: &str) -> bool {
    let lower = message.to_lowercase();
    lower.contains("chưa chọn model antigravity") || lower.contains("chưa cấu hình dịch cloud")
}

fn is_cloud_config_or_quota_error(message: &str) -> bool {
    if thuyet_minh::AgyState::from_failure(message).is_some() {
        return true;
    }
    let lower = message.to_lowercase();
    const PATTERNS: [&str; 16] = [
        "chưa chọn model antigravity",
        "antigravity cli (agy) chưa sẵn sàng",
        "antigravity cli (agy) chưa đăng nhập",
        "không chạy được bước kiểm tra antigravity cli",
        "dịch qua antigravity cli (agy) thất bại",
        "chưa cấu hình dịch cloud",
        "api dịch cloud chưa dùng được",
        "agy login",
        "http 401",
        "http 402",
        "http 403",
        "http 429",
        "quota",
        "hết hạn mức",
        "tos_violation",
        "resource_exhausted",
    ];
    PATTERNS.iter().any(|pattern| lower.contains(pattern))
}

#[cfg(test)]
mod tests {
    use std::path::PathBuf;

    use thuyet_minh::TranslationProfile;

    use super::{
        Request, is_cloud_config_or_quota_error, is_missing_cloud_config, process_progress,
        upgrade_start_to_resume,
    };

    #[test]
    fn upgrades_start_request_to_resume_after_job_snapshot() {
        let mut last_start = Some(Request::Start {
            path: PathBuf::from("phim.mp4"),
            use_subtitles: true,
            translation_profile: TranslationProfile::Auto,
        });
        upgrade_start_to_resume(&mut last_start, "job-123");
        assert!(matches!(last_start, Some(Request::Resume(ref id)) if id == "job-123"));

        let mut already_resume = Some(Request::Resume("job-123".into()));
        upgrade_start_to_resume(&mut already_resume, "job-999");
        assert!(matches!(already_resume, Some(Request::Resume(ref id)) if id == "job-123"));

        let mut none = None;
        upgrade_start_to_resume(&mut none, "job-123");
        assert!(none.is_none());
    }

    #[test]
    fn process_progress_never_shows_100_percent() {
        assert_eq!(process_progress(0.0), (0.0, 0));
        assert_eq!(process_progress(0.43), (0.43, 43));
        assert_eq!(process_progress(0.995), (0.99, 99));
        assert_eq!(process_progress(0.99857), (0.99, 99));
        assert_eq!(process_progress(1.0), (0.99, 99));
        assert_eq!(process_progress(-0.1), (0.0, 0));
        assert_eq!(process_progress(f32::NAN), (0.0, 0));
    }

    #[test]
    fn detects_missing_cloud_config_and_quota_errors() {
        let missing =
            "Chưa chọn model Antigravity CLI (agy). Mở File → Cài đặt → Antigravity (agy).";
        assert!(is_missing_cloud_config(missing));
        assert!(is_cloud_config_or_quota_error(missing));

        for err in [
            "Antigravity CLI (agy) chưa đăng nhập. Hãy chạy `agy login` trong terminal rồi thử lại.",
            "Antigravity CLI (agy) chưa sẵn sàng: quota exceeded",
            "Dịch qua Antigravity CLI (agy) thất bại sau 3 lần thử: HTTP 429",
            "API hết hạn mức sử dụng",
        ] {
            assert!(!is_missing_cloud_config(err), "{err}");
            assert!(is_cloud_config_or_quota_error(err), "{err}");
        }

        for non_cloud in [
            "Không đọc được tệp nghe thử.",
            "Video nguồn đã thay đổi",
            "Tiến trình trả về exit code: 1",
        ] {
            assert!(!is_cloud_config_or_quota_error(non_cloud), "{non_cloud}");
        }
    }

    fn mock_app() -> (
        super::DubbingApp,
        std::sync::mpsc::Receiver<Request>,
        std::sync::mpsc::Sender<super::Event>,
    ) {
        let ctx = eframe::egui::Context::default();
        let (worker, rx, tx) = super::Worker::mock();
        let app = super::DubbingApp {
            page: super::Page::Select,
            history_return: super::Page::Select,
            history: None,
            mark: ctx.load_texture(
                "mock_mark",
                eframe::egui::ColorImage::filled([1, 1], eframe::egui::Color32::WHITE),
                eframe::egui::TextureOptions::LINEAR,
            ),
            worker,
            voices: Vec::new(),
            preferred_voice: String::new(),
            autonomous: None,
            voice_dialog: None,
            job: None,
            source: None,
            error: None,
            ready: true,
            browsing: false,
            working: false,
            pausing: false,
            closing: false,
            stop_requested: false,
            auto: thuyet_minh::auto_resume::AutoResume::default(),
            retry_at: None,
            last_start: None,
            pending_start: None,
            pending_run: None,
            use_subtitles: true,
            translation_profile: TranslationProfile::Auto,
            pending_screenshot: None,
            system_animations: true,
            animate_override: None,
            last_animation_check: std::time::Instant::now(),
        };
        (app, rx, tx)
    }

    fn sample_job(id: &str, pid: &str, status: thuyet_minh::Status) -> thuyet_minh::Job {
        serde_json::from_value(serde_json::json!({
            "id": id,
            "project_id": pid,
            "source": format!("{id}.mp4"),
            "output": format!("{id}-out.mp4"),
            "status": status,
            "stage": "Translate",
            "progress": 0.5,
            "message": "ok",
            "checkpoint_at": 1,
            "source_length": 1,
            "source_modified": 1,
            "full_source": true,
            "burn_subtitles": false
        }))
        .unwrap()
    }

    #[test]
    fn video_page_shows_saved_mode_until_changes_are_saved() {
        let (mut app, _rx, tx) = mock_app();
        let mut settings = thuyet_minh::CloudSettings::default();
        tx.send(super::Event::CloudSettings(Ok(settings.clone())))
            .unwrap();
        app.receive_events();
        assert_eq!(app.translation_label(), "Dịch và tự biên tập");
        app.open_cloud_dialog();
        settings.autonomous = false;
        app.voice_dialog.as_mut().unwrap().cloud = Some(settings.clone());
        assert_eq!(app.translation_label(), "Dịch và tự biên tập");
        tx.send(super::Event::CloudSettings(Ok(settings))).unwrap();
        tx.send(super::Event::VoiceSaved(Ok(None))).unwrap();
        app.receive_events();
        assert_eq!(app.translation_label(), "Chat nhiều lượt");
        assert!(app.voice_dialog.is_none());
    }

    #[test]
    fn direct_video_start_and_legacy_resume() {
        let (mut app, rx, tx) = mock_app();
        tx.send(super::Event::Ready(Some(sample_job(
            "old",
            "archived",
            thuyet_minh::Status::Paused,
        ))))
        .unwrap();
        app.receive_events();
        assert_eq!(app.page, super::Page::Select);
        app.select("new.mp4".into());
        assert!(app.use_subtitles);
        app.begin(Request::Resume("old".into()));
        assert!(matches!(rx.try_recv().unwrap(),Request::Resume(id) if id=="old"));
        assert_eq!(app.page, super::Page::Process);
    }
    #[test]
    fn revoice_error_clears_stale_job_disables_resume_and_returns_to_history() {
        let (mut app, rx, tx) = mock_app();
        app.page = super::Page::History;
        app.job = Some(sample_job("job-b", "proj-b", thuyet_minh::Status::Paused));
        app.begin(Request::Revoice {
            id: "job-a".into(),
            voice: "mai-anh".into(),
        });
        assert!(matches!(rx.try_recv().unwrap(), Request::Revoice { id, .. } if id == "job-a"));
        assert!(app.job.is_none(), "stale job B must be cleared on revoice");
        assert!(!app.can_resume_current_job());

        tx.send(super::Event::StartError {
            job_id: Some("job-a".into()),
            error: "Thiếu translation.json".into(),
        })
        .unwrap();
        app.receive_events();
        assert_eq!(app.page, super::Page::History);
        assert!(!app.working);
        assert!(!app.can_resume_current_job());
        assert_eq!(app.error.as_deref(), Some("Thiếu translation.json"));
    }

    #[test]
    fn shell_error_ignored_after_navigation_and_animation_follows_system() {
        let (mut app, _rx, tx) = mock_app();
        app.page = super::Page::Result;
        app.job = Some(sample_job("job-1", "proj-a", thuyet_minh::Status::Complete));
        let origin = app.current_shell_origin();

        app.page = super::Page::History;
        tx.send(super::Event::ShellError {
            origin,
            error: "stale error".into(),
        })
        .unwrap();
        app.receive_events();
        assert!(app.error.is_none());

        app.system_animations = true;
        assert!(app.effective_animate_background());
        app.system_animations = false;
        assert!(!app.effective_animate_background());
        app.animate_override = Some(true);
        assert!(app.effective_animate_background());
    }
}
