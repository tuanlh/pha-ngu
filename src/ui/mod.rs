mod graph;
mod logo;
mod project_views;
mod theme;
mod voices;
mod worker;

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use eframe::egui::{
    self, Align, Color32, Frame, Key, Layout, Margin, Rect, Stroke, StrokeKind, Ui, Vec2,
};
use thuyet_minh::auto_resume::{self, AutoResume, Decision, MAX_ATTEMPTS, Reason};
use thuyet_minh::project::{Project, ProjectBible};
use thuyet_minh::{Job, Stage, Status, TranslationProfile, Voice};

use graph::GraphState;
use project_views::{
    AddCharModal, AddRelModal, BibleSubTab, CreateProjectModal, PortraitLightbox, WorkspaceTab,
};
use theme::{
    ALERT, AMBER, BACKDROP, BORDER, GOOD, Icon, MUTED, PortraitCache, SURFACE, TEXT, button,
    configure, draw_icon, draw_loading_spinner, draw_success_check, heading,
};
use voices::{Outcome, VoiceDialog};
use worker::{Event, ProjectSummary, Request, Worker};

pub use theme::window_icon;

#[derive(Clone, Copy, PartialEq, Eq, Hash)]
enum Page {
    Hub,
    Workspace,
    Select,
    Process,
    Result,
    History,
}

pub struct DubbingApp {
    page: Page,
    history_return: Page,
    history: Option<Result<Vec<Job>, String>>,
    mark: egui::TextureHandle,
    worker: Worker,
    voices: Vec<Voice>,
    preferred_voice: String,
    voice_dialog: Option<VoiceDialog>,
    job: Option<Job>,
    source: Option<PathBuf>,
    use_subtitles: bool,
    burn_subtitles: bool,
    translation_profile: TranslationProfile,
    error: Option<String>,
    initializing: bool,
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
    /// Page to return to if `Request::Start` fails on cloud preflight before a job starts running.
    return_page_on_start_error: Option<Page>,
    projects: Option<Result<Vec<ProjectSummary>, String>>,
    active_project: Option<Project>,
    active_bible: Option<ProjectBible>,
    active_project_dir: Option<PathBuf>,
    active_project_jobs: Vec<Job>,
    char_portrait_slot: HashMap<String, usize>,
    portrait_lightbox: Option<PortraitLightbox>,
    pending_cli_open: Option<(String, Option<WorkspaceTab>)>,
    pending_cli_lightbox: Option<String>,
    pending_screenshot: Option<(PathBuf, PathBuf)>,
    workspace_tab: WorkspaceTab,
    bible_tab: BibleSubTab,
    bible_dirty: bool,
    hub_search: String,
    hub_genre_filter: Option<TranslationProfile>,
    char_search: String,
    char_faction_filter: String,
    char_lock_only: bool,
    selected_char_id: Option<String>,
    new_alias_input: String,
    glossary_search: String,
    new_gloss_zh: String,
    new_gloss_vi: String,
    new_gloss_meaning: String,
    new_gloss_proper: bool,
    new_fix_wrong: String,
    new_fix_right: String,
    graph_state: GraphState,
    portraits: PortraitCache,
    create_modal: Option<CreateProjectModal>,
    add_char_modal: Option<AddCharModal>,
    add_rel_modal: Option<AddRelModal>,
    toast: Option<(String, Color32, Instant)>,
}

impl DubbingApp {
    pub fn new(ctx: &egui::Context) -> Self {
        configure(ctx);
        let mut pending_cli_open: Option<(String, Option<WorkspaceTab>)> = None;
        let mut pending_cli_lightbox: Option<String> = None;
        let mut cli_proj: Option<String> = None;
        let mut cli_tab: Option<WorkspaceTab> = None;
        let mut args = std::env::args().skip(1);
        while let Some(arg) = args.next() {
            match arg.as_str() {
                "--open-project" => cli_proj = args.next(),
                "--open-lightbox" => pending_cli_lightbox = args.next(),
                "--tab" => {
                    cli_tab = args.next().and_then(|v| match v.as_str() {
                        "episodes" => Some(WorkspaceTab::Episodes),
                        "characters" => Some(WorkspaceTab::Characters),
                        "graph" => Some(WorkspaceTab::Graph),
                        "bible" => Some(WorkspaceTab::Bible),
                        "settings" => Some(WorkspaceTab::Settings),
                        _ => None,
                    });
                }
                _ => {}
            }
        }
        if let Some(pid) = cli_proj {
            pending_cli_open = Some((pid, cli_tab));
        }

        Self {
            page: Page::Hub,
            history_return: Page::Hub,
            history: None,
            mark: ctx.load_texture(
                "pha_ngu_mark",
                egui::ColorImage::from_rgba_unmultiplied([96, 96], &logo::raster_rgba(96)),
                egui::TextureOptions::LINEAR,
            ),
            worker: Worker::new(ctx),
            voices: Vec::new(),
            preferred_voice: String::new(),
            voice_dialog: None,
            job: None,
            source: None,
            use_subtitles: true,
            burn_subtitles: false,
            translation_profile: TranslationProfile::Auto,
            error: None,
            initializing: true,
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
            return_page_on_start_error: None,
            projects: None,
            active_project: None,
            active_bible: None,
            active_project_dir: None,
            active_project_jobs: Vec::new(),
            char_portrait_slot: HashMap::new(),
            portrait_lightbox: None,
            pending_cli_open,
            pending_cli_lightbox,
            pending_screenshot: std::env::var_os("DUB_QA_SCREENSHOT_SOURCE")
                .zip(std::env::var_os("DUB_QA_SCREENSHOT_OUTPUT"))
                .map(|(source, output)| (source.into(), output.into())),
            workspace_tab: WorkspaceTab::Episodes,
            bible_tab: BibleSubTab::Summary,
            bible_dirty: false,
            hub_search: String::new(),
            hub_genre_filter: None,
            char_search: String::new(),
            char_faction_filter: "Tất cả".into(),
            char_lock_only: false,
            selected_char_id: None,
            new_alias_input: String::new(),
            glossary_search: String::new(),
            new_gloss_zh: String::new(),
            new_gloss_vi: String::new(),
            new_gloss_meaning: String::new(),
            new_gloss_proper: true,
            new_fix_wrong: String::new(),
            new_fix_right: String::new(),
            graph_state: GraphState::new(),
            portraits: PortraitCache::new(),
            create_modal: None,
            add_char_modal: None,
            add_rel_modal: None,
            toast: None,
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
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        }
        if self.ready
            && self.pending_cli_open.is_none()
            && let Some((source, output)) = self.pending_screenshot.take()
        {
            if self.page != Page::Workspace {
                self.page = Page::Select;
            }
            self.select(source);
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
                    self.initializing = false;
                    self.ready = true;
                    if let Some((pid, _)) = &self.pending_cli_open {
                        let _ = self.worker.send(Request::OpenProject(pid.clone()));
                    }
                }
                Event::Snapshot(job) => {
                    if job.status == Status::Running {
                        self.return_page_on_start_error = None;
                    }
                    upgrade_start_to_resume(&mut self.last_start, &job.id);
                    self.job = Some(job);
                }
                Event::Stopped(mut job) => {
                    self.working = false;
                    self.pausing = false;
                    self.return_page_on_start_error = None;
                    match job.status {
                        Status::Complete => {
                            if job.project_sync_pending {
                                self.error = Some(job.message.clone());
                            }
                            if let Some(pid) = &job.project_id {
                                let _ = self.worker.send(Request::OpenProject(pid.clone()));
                                let _ = self.worker.send(Request::LoadProjects);
                            }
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
                Event::Error(error) => {
                    self.initializing = false;
                    self.working = false;
                    self.pausing = false;
                    if is_cloud_config_or_quota_error(&error) {
                        self.error = None;
                        if let Some(prev_page) = self.return_page_on_start_error.take()
                            && self.job.is_none()
                        {
                            self.page = prev_page;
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
                        self.return_page_on_start_error = None;
                        self.error = Some(error);
                    }
                }
                Event::BrowseResult(path) => {
                    self.browsing = false;
                    if let Some(path) = path {
                        self.select(path);
                    }
                }
                Event::ShellError(error) => {
                    if matches!(self.page, Page::Result | Page::History) {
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
                    if let Some(dialog) = &mut self.voice_dialog {
                        match result {
                            Ok(settings) => dialog.cloud = Some(settings),
                            Err(error) => dialog.cloud_error = Some(error),
                        }
                    }
                }
                Event::CloudChecked(result) => {
                    if let Some(dialog) = &mut self.voice_dialog {
                        dialog.checking = false;
                        dialog.check = Some(result);
                    }
                }
                Event::VoicePlayback(id, result) => {
                    if let Some(dialog) = &mut self.voice_dialog {
                        dialog.preview_started(id, result);
                    }
                }
                Event::History(result) => self.history = Some(result),
                Event::ProjectsLoaded(result) => self.projects = Some(result),
                Event::ProjectOpened(result) => match result {
                    Ok((proj, bible, jobs, dir)) => {
                        self.selected_char_id = bible.characters.first().map(|c| c.id.clone());
                        self.active_project = Some(proj);
                        self.active_bible = Some(bible);
                        self.active_project_dir = Some(dir);
                        self.active_project_jobs = jobs;
                        self.char_portrait_slot.clear();
                        self.bible_dirty = false;
                        self.char_faction_filter = "Tất cả".into();
                        self.graph_state.faction_filter = "Tất cả".into();
                        self.graph_state.selection = graph::GraphSelection::None;
                        if let Some((_, tab)) = self.pending_cli_open.take() {
                            self.page = Page::Workspace;
                            self.workspace_tab = tab.unwrap_or(WorkspaceTab::Episodes);
                        } else if self.page == Page::Hub {
                            self.page = Page::Workspace;
                            self.workspace_tab = WorkspaceTab::Episodes;
                        }
                        if let Some(target) = self.pending_cli_lightbox.take()
                            && let Some(bible) = &self.active_bible
                        {
                            let found = if target == "first" {
                                bible.characters.iter().find(|c| !c.portraits.is_empty())
                            } else {
                                bible
                                    .characters
                                    .iter()
                                    .find(|c| c.id == target && !c.portraits.is_empty())
                            };
                            if let Some(ch) = found {
                                self.selected_char_id = Some(ch.id.clone());
                                self.portrait_lightbox = Some(PortraitLightbox {
                                    char_id: ch.id.clone(),
                                    slot: 0,
                                });
                            }
                        }
                    }
                    Err(err) => self.error = Some(err),
                },
                Event::ProjectSynced(result) => match result {
                    Ok((job, bible)) => {
                        if self.job.as_ref().is_some_and(|j| j.id == job.id) {
                            self.job = Some(job.clone());
                        }
                        if let Some(row) =
                            self.active_project_jobs.iter_mut().find(|j| j.id == job.id)
                        {
                            *row = job;
                            if !self.bible_dirty
                                && self
                                    .active_project
                                    .as_ref()
                                    .is_some_and(|p| p.id == bible.project_id)
                            {
                                self.active_bible = Some(bible);
                            }
                        }
                        self.error = None;
                        self.push_toast("Đã đồng bộ hồ sơ phim.", GOOD);
                    }
                    Err(error) => self.error = Some(error),
                },
                Event::ProjectSaved(result) => match result {
                    Ok(proj) => self.active_project = Some(proj),
                    Err(err) => self.error = Some(err),
                },
                Event::ProjectBibleSaved(id, revision, result) => {
                    if self
                        .active_bible
                        .as_ref()
                        .is_some_and(|b| b.project_id == id && b.revision == revision)
                        && result.is_err()
                    {
                        self.bible_dirty = true;
                    }
                    if let Err(err) = result {
                        self.error = Some(err);
                    }
                }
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
        let callback = self.worker.callback.clone();
        let ctx = ctx.clone();
        std::thread::spawn(move || {
            if let Err(error) = open_in_windows(&path) {
                let _ = callback.send(Event::ShellError(error));
                ctx.request_repaint();
            }
        });
    }

    /// A start the user asked for. The job is theirs again: its stop mark and its retry count are cleared.
    fn burn_subtitles_control(&mut self, ui: &mut egui::Ui) {
        ui.checkbox(
            &mut self.burn_subtitles,
            heading("Ghi phụ đề Việt lên MP4", 15.0),
        )
        .on_hover_text("Làm mờ chữ Trung nhận dạng trên hình và ghi chữ Việt chồng lên.");
    }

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
                    "{} Ứng dụng sẽ tự thử lại sau {} giây (lần {attempt}/{MAX_ATTEMPTS}). Bấm Tạm dừng hoặc Quay lại chọn video để dừng việc này.",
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
        if self.worker.send(request) {
            if let Some(tracked) = tracked {
                self.last_start = Some(tracked);
            }
            self.return_page_on_start_error = Some(previous_page);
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

    fn select_page(&mut self, ui: &mut Ui) {
        ui.label(heading("Chọn phim tiếng Trung", 44.0));
        ui.label(copy(
            "Thuyết minh thông minh phim Trung Quốc, tự động phân biệt giọng nam và nữ.",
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
                    egui::ComboBox::from_label("Thể loại dịch")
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
                    ui.checkbox(
                        &mut self.use_subtitles,
                        heading("Ưu tiên phụ đề khi dịch", 15.0),
                    )
                    .on_hover_text("Đọc track chữ hoặc nhận dạng phụ đề trên hình bằng CPU.");
                    self.burn_subtitles_control(ui);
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
                        && button(ui, Icon::Arrow, "Thuyết minh video", true, enabled)
                    {
                        let path = path.clone();
                        self.job = None;
                        self.begin(Request::Start {
                            path,
                            use_subtitles: self.use_subtitles,
                            burn_subtitles: self.burn_subtitles,
                            translation_profile: self.translation_profile,
                        });
                    }
                });
            });

        if self.initializing {
            ui.add_space(18.0);
            ui.horizontal(|ui| {
                ui.spinner();
                ui.label(copy("Đang nạp trạng thái trên máy…", 15.0));
            });
        }
        ui.add_space(18.0);
        ui.horizontal_wrapped(|ui| {
            let voice_text = self
                .voice_label(&self.preferred_voice)
                .unwrap_or_else(|| "Giọng đọc".into());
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
        ui.horizontal(|ui| {
            if self.working {
                let (rect, _) = ui.allocate_exact_size(Vec2::new(38.0, 56.0), egui::Sense::hover());
                let center = egui::Pos2::new(rect.center().x, rect.top() + 33.0);
                draw_loading_spinner(ui, center, 34.0, AMBER);
                ui.add_space(4.0);
            }
            ui.label(heading(title, 43.0));
        });
        if let Some(path) = job.map(|job| &job.source).or(self.source.as_ref()) {
            ui.label(copy(&name(path), 16.0))
                .on_hover_text(normal_windows_path(path).display().to_string());
        }
        ui.add_space(22.0);

        let stage = job.map_or(Stage::Preview, |job| job.stage);
        let (progress, percent) = process_progress(job.map_or(0.0, |job| job.progress));
        Frame::new()
            .fill(SURFACE)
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
                if button(ui, Icon::Play, title, true, id.is_some())
                    && let Some(id) = id
                {
                    self.begin(Request::Resume(id));
                }
                if button(ui, Icon::Film, "Quay lại", false, true) {
                    self.cancel_retry();
                    self.page = if self.active_project.is_some() {
                        Page::Workspace
                    } else {
                        Page::Select
                    };
                    self.error = None;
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
                        if let Some(folder) = output.parent() {
                            ui.label(copy(
                                &normal_windows_path(folder).display().to_string(),
                                14.0,
                            ));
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
            if self.active_project.is_some()
                && button(ui, Icon::Folder, "Quay lại Project", true, true)
            {
                self.page = Page::Workspace;
                self.workspace_tab = WorkspaceTab::Episodes;
                self.source = None;
                self.error = None;
            }
            if button(ui, Icon::Browse, "Chọn video khác", false, true) {
                self.page = if self.active_project.is_some() {
                    Page::Workspace
                } else {
                    Page::Select
                };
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
        ui.label(copy("Mở lại video đã xuất hoặc thư mục chứa video.", 17.0));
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
                        }
                    });
            });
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
        self.screenshot_fixture(ctx);
        self.portraits.poll_decoded(ctx);
        self.tick_toast();
        if ctx.input(|i| i.key_pressed(Key::Escape)) {
            self.portrait_lightbox = None;
            self.create_modal = None;
            self.add_char_modal = None;
            self.add_rel_modal = None;
        }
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
        if matches!(self.page, Page::Select | Page::Workspace)
            && self.ready
            && self.voice_dialog.is_none()
        {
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
                    ui.menu_button("File", |ui| {
                        let can_browse = self.ready && !self.browsing && !self.working;
                        if ui
                            .add_enabled(can_browse, egui::Button::new("Mở video…"))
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
                                egui::Button::new("Cấu hình API dịch cloud…"),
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
                    ui.menu_button("Help", |ui| {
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

        if self.page == Page::Workspace {
            self.show_workspace_shell(ctx);
        } else if self.page == Page::Hub {
            egui::CentralPanel::default()
                .frame(
                    Frame::new()
                        .fill(BACKDROP)
                        .inner_margin(Margin::symmetric(28, 22)),
                )
                .show(ctx, |ui| self.show_hub_page(ui));
        } else {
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
                                        Page::Select => self.select_page(ui),
                                        Page::Process => self.process_page(ui),
                                        Page::Result => self.result_page(ui),
                                        Page::History => self.history_page(ui),
                                        Page::Hub | Page::Workspace => {}
                                    }
                                    if let Some(error) = &self.error {
                                        ui.add_space(18.0);
                                        ui.label(
                                            egui::RichText::new(error).size(16.0).color(ALERT),
                                        );
                                    }
                                });
                            });
                        });
                });
        }
        self.show_project_modals(ctx);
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
        return Err("Tệp hoặc thư mục đã được di chuyển. Hãy chọn lại video nguồn.".into());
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
    message.to_lowercase().contains("chưa cấu hình dịch cloud")
}

fn is_cloud_config_or_quota_error(message: &str) -> bool {
    let lower = message.to_lowercase();
    const PATTERNS: [&str; 17] = [
        "chưa cấu hình dịch cloud",
        "api từ chối khóa",
        "api dịch cloud chưa dùng được",
        "không chạy được bước kiểm tra kết nối cloud",
        "không tìm thấy endpoint",
        "yêu cầu dịch cloud bị từ chối",
        "dịch cloud thất bại",
        "http 401",
        "http 402",
        "http 403",
        "http 429",
        "quota",
        "token_package_exhausted",
        "insufficient balance",
        "insufficient_quota",
        "hết hạn mức",
        "credit",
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
            burn_subtitles: false,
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
            "Chưa cấu hình dịch cloud. Mở File → Cài đặt để nhập Base URL, API key và model.";
        assert!(is_missing_cloud_config(missing));
        assert!(is_cloud_config_or_quota_error(missing));

        for err in [
            "API từ chối khóa truy cập (401). Kiểm tra API key trong File → Cài đặt.",
            "API dịch cloud chưa dùng được: HTTP 402: TOKEN_PACKAGE_EXHAUSTED",
            "Yêu cầu dịch cloud bị từ chối: HTTP 402: insufficient balance",
            "Dịch cloud thất bại sau 5 lần thử: HTTP 429: rate limit / quota",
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
}
