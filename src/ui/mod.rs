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
    heading,
};
use voices::{Outcome, VoiceDialog};
use worker::{Event, Request, Worker};

pub use theme::window_icon;

#[derive(Clone, Copy, PartialEq, Eq, Hash)]
enum Page {
    Select,
    Process,
    Result,
    History,
}

pub struct DubbingApp {
    page: Page,
    history_return: Page,
    history: Option<Result<Vec<Job>, String>>,
    description_popup: Option<(String, String)>,
    mark: egui::TextureHandle,
    worker: Worker,
    voices: Vec<Voice>,
    preferred_voice: String,
    voice_dialog: Option<VoiceDialog>,
    job: Option<Job>,
    source: Option<PathBuf>,
    use_filename_context: bool,
    use_subtitles: bool,
    translation_profile: TranslationProfile,
    filename_context_manual: bool,
    checking_title: bool,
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
}

impl DubbingApp {
    pub fn new(ctx: &egui::Context) -> Self {
        configure(ctx);
        Self {
            page: Page::Select,
            history_return: Page::Select,
            history: None,
            description_popup: None,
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
            use_filename_context: false,
            use_subtitles: true,
            translation_profile: TranslationProfile::Auto,
            filename_context_manual: false,
            checking_title: false,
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
        }
    }

    fn receive_events(&mut self) {
        while let Ok(event) = self.worker.events.try_recv() {
            match event {
                Event::Ready(job) => {
                    self.job = job;
                    self.initializing = false;
                    self.ready = true;
                }
                Event::Snapshot(job) => self.job = Some(job),
                Event::Stopped(mut job) => {
                    self.working = false;
                    self.pausing = false;
                    match job.status {
                        Status::Complete => self.page = Page::Result,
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
                    self.job = Some(job);
                }
                Event::Error(error) => {
                    self.initializing = false;
                    self.working = false;
                    self.pausing = false;
                    self.error = Some(error);
                }
                Event::BrowseResult(path) => {
                    self.browsing = false;
                    if let Some(path) = path {
                        self.select(path);
                    }
                }
                Event::TitleChecked { path, use_context } => {
                    if self.source.as_ref() == Some(&path) {
                        self.checking_title = false;
                        if !self.filename_context_manual {
                            self.use_filename_context = use_context;
                        }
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
            }
        }
    }

    fn select(&mut self, path: PathBuf) {
        let mp4 = path
            .extension()
            .and_then(|extension| extension.to_str())
            .is_some_and(|extension| extension.eq_ignore_ascii_case("mp4"));
        if mp4 {
            self.source = Some(path.clone());
            self.use_filename_context = false;
            self.filename_context_manual = false;
            self.checking_title = self.worker.send(Request::CheckTitle(path));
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

    fn open_voice_dialog(&mut self) {
        let mut dialog = VoiceDialog::new();
        if !self.worker.send(Request::LoadVoices) {
            dialog.loading = false;
            dialog.error = Some("Không tải được danh sách giọng. Hãy mở lại ứng dụng.".into());
        }
        self.voice_dialog = Some(dialog);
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
        if self.worker.send(request) {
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
                    ui.horizontal(|ui| {
                        let response = ui.checkbox(
                            &mut self.use_filename_context,
                            heading("Dùng tên tệp video làm ngữ cảnh dịch", 15.0),
                        );
                        if response.changed() {
                            self.filename_context_manual = true;
                        }
                        if self.checking_title {
                            ui.spinner();
                            ui.label(copy("Đang phân tích tên tệp…", 13.0));
                        }
                    });
                    ui.label(copy(
                        "Lưu ý: Tên tệp video sẽ ảnh hưởng trực tiếp đến việc nhận diện từ đồng âm và dịch thuật.",
                        13.0,
                    ));
                    egui::ComboBox::from_label("Thể loại dịch")
                        .selected_text(self.translation_profile.label())
                        .show_ui(ui, |ui| {
                            for profile in TranslationProfile::ALL {
                                ui.selectable_value(&mut self.translation_profile, profile, profile.label());
                            }
                        });
                    ui.checkbox(&mut self.use_subtitles, heading("Ưu tiên phụ đề khi dịch", 15.0))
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
                        && button(ui, Icon::Arrow, "Thuyết minh video", true, enabled)
                    {
                        let path = path.clone();
                        let use_filename_context = self.use_filename_context;
                        self.job = None;
                        self.begin(Request::Start {
                            path,
                            use_filename_context,
                            use_subtitles: self.use_subtitles,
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
            if button(ui, Icon::Settings, "Cài đặt nâng cao", false, self.ready) {
                self.open_voice_dialog();
            }
            if button(ui, Icon::Clock, "Lịch sử", false, self.ready) {
                self.open_history();
            }
            if let Some(label) = self.voice_label(&self.preferred_voice) {
                ui.label(copy(&label, 14.0));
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
        ui.label(heading(title, 43.0));
        if let Some(path) = job.map(|job| &job.source).or(self.source.as_ref()) {
            ui.label(copy(&name(path), 16.0))
                .on_hover_text(normal_windows_path(path).display().to_string());
        }
        ui.add_space(22.0);

        let stage = job.map_or(Stage::Preview, |job| job.stage);
        let progress = job.map_or(0.0, |job| job.progress).clamp(0.0, 1.0);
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
                    ui.label(copy(&format!("{:.0}% hoàn thành", progress * 100.0), 15.0));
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
                if button(ui, Icon::Film, "Quay lại chọn video", false, true) {
                    self.cancel_retry();
                    self.page = Page::Select;
                    self.error = None;
                }
            }
        });
    }

    fn result_page(&mut self, ui: &mut Ui) {
        ui.horizontal(|ui| {
            badge(ui, Icon::Check, GOOD);
            ui.label(heading("Video đã sẵn sàng", 43.0));
        });
        ui.label(copy(
            "Mở video để nghe lại bản thuyết minh tiếng Việt.",
            17.0,
        ));
        ui.add_space(28.0);
        let Some(job) = &self.job else {
            return;
        };
        let output = job.output.clone();
        let description = job.description.clone();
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
        if let Some(description) = description {
            ui.add_space(20.0);
            ui.label(heading("Mô tả video", 22.0));
            ui.add(
                egui::Label::new(copy(&description, 17.0))
                    .wrap()
                    .selectable(true),
            );
        }
        ui.add_space(22.0);
        ui.horizontal_wrapped(|ui| {
            if button(ui, Icon::Browse, "Chọn video khác", false, true) {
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
        let mut description_popup = None;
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
                                if let Some(description) = &job.description
                                    && button(ui, Icon::Film, "Xem mô tả", false, true)
                                {
                                    description_popup =
                                        Some((name(&job.source), description.clone()));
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
        if description_popup.is_some() {
            self.description_popup = description_popup;
        }
    }
}

impl eframe::App for DubbingApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.worker.tick();
        self.receive_events();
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
        if self.page == Page::Select && self.ready && self.voice_dialog.is_none() {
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
                Outcome::Close => self.close_voice_dialog(),
                Outcome::Revoice { job, voice } => {
                    self.close_voice_dialog();
                    self.begin(Request::Revoice { id: job, voice });
                }
            }
        }
        if let Some((title, description)) = &self.description_popup {
            let modal = egui::Modal::new(egui::Id::new("video_description")).show(ctx, |ui| {
                ui.set_width((ctx.content_rect().width() - 64.0).clamp(220.0, 580.0));
                ui.label(heading("Mô tả video", 25.0));
                ui.add(egui::Label::new(copy(title, 15.0)).wrap());
                ui.separator();
                egui::ScrollArea::vertical()
                    .max_height(ctx.content_rect().height() * 0.55)
                    .show(ui, |ui| {
                        ui.add(
                            egui::Label::new(copy(description, 17.0))
                                .wrap()
                                .selectable(true),
                        );
                    });
                ui.add_space(12.0);
                button(ui, Icon::Check, "Đóng", true, true)
            });
            if modal.inner || modal.should_close() {
                self.description_popup = None;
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
