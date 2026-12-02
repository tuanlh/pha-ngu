mod theme;
mod worker;

use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use eframe::egui::{
    self, Align, Color32, Frame, Layout, Margin, Rect, Stroke, StrokeKind, Ui, Vec2,
};
use thuyet_minh::{Job, Stage, Status};

use theme::{
    ALERT, AMBER, BACKDROP, BORDER, GOOD, Icon, MUTED, SURFACE, TEXT, button, configure, draw_icon,
    heading,
};
use worker::{Event, Request, Worker};

pub use theme::window_icon;

#[derive(Clone, Copy, PartialEq, Eq)]
enum Page {
    Select,
    Process,
    Result,
}

pub struct DubbingApp {
    page: Page,
    worker: Worker,
    job: Option<Job>,
    source: Option<PathBuf>,
    error: Option<String>,
    initializing: bool,
    ready: bool,
    browsing: bool,
    working: bool,
    pausing: bool,
    closing: bool,
}

impl DubbingApp {
    pub fn new(ctx: &egui::Context) -> Self {
        configure(ctx);
        Self {
            page: Page::Select,
            worker: Worker::new(ctx),
            job: None,
            source: None,
            error: None,
            initializing: true,
            ready: false,
            browsing: false,
            working: false,
            pausing: false,
            closing: false,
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
                Event::ShellError(error) => {
                    if self.page == Page::Result {
                        self.error = Some(error);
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

    fn begin(&mut self, request: Request) {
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
        self.pausing = self.worker.send(Request::Pause);
        if !self.pausing {
            self.error = Some("Không gửi được yêu cầu tạm dừng.".into());
            self.closing = false;
        }
    }

    fn select_page(&mut self, ui: &mut Ui) {
        ui.label(heading("Chọn phim tiếng Trung", 44.0));
        ui.label(copy(
            "Ứng dụng sẽ thuyết minh ba phút đầu bằng một giọng tiếng Việt.",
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
                            ui.label(copy("Sẵn sàng tạo bản mẫu", 15.0));
                        } else {
                            ui.label(heading("Thả video MP4 vào đây", 22.0));
                            ui.label(copy("Hoặc chọn tệp từ máy tính.", 15.0));
                        }
                    });
                });
                ui.add_space(13.0);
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
                        && button(ui, Icon::Arrow, "Tạo bản mẫu", true, enabled)
                    {
                        let path = path.clone();
                        self.job = None;
                        self.begin(Request::Start(path));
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
        if let Some(job) = &self.job {
            ui.add_space(22.0);
            if job.status == Status::Complete {
                if button(ui, Icon::Film, "Mở kết quả gần nhất", false, true) {
                    self.page = Page::Result;
                    self.error = None;
                }
            } else if button(ui, Icon::Play, "Tiếp tục phiên trước", false, self.ready) {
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
            (false, false, Some(Status::Failed)) => "Cần xử lý lỗi",
            _ => "Chuẩn bị bản mẫu",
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
                    self.page = Page::Select;
                    self.error = None;
                }
            }
        });
    }

    fn result_page(&mut self, ui: &mut Ui) {
        ui.horizontal(|ui| {
            badge(ui, Icon::Check, GOOD);
            ui.label(heading("Bản mẫu đã sẵn sàng", 43.0));
        });
        ui.label(copy(
            "Mở video để nghe lại bản thuyết minh tiếng Việt.",
            17.0,
        ));
        ui.add_space(28.0);
        let Some(output) = self.job.as_ref().map(|job| job.output.clone()) else {
            return;
        };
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
                });
            });
        ui.add_space(22.0);
        if button(ui, Icon::Browse, "Chọn video khác", false, true) {
            self.page = Page::Select;
            self.source = None;
            self.error = None;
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
        if self.page == Page::Select && self.ready {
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

        egui::TopBottomPanel::top("workflow")
            .frame(
                Frame::new()
                    .fill(SURFACE)
                    .inner_margin(Margin::symmetric(28, 13))
                    .stroke(Stroke::new(1.0_f32, BORDER)),
            )
            .show(ctx, |ui| workflow_header(ui, self.page));

        egui::CentralPanel::default()
            .frame(
                Frame::new()
                    .fill(BACKDROP)
                    .inner_margin(Margin::symmetric(28, 24)),
            )
            .show(ctx, |ui| {
                egui::ScrollArea::vertical().show(ui, |ui| {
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
                            }
                            if let Some(error) = &self.error {
                                ui.add_space(18.0);
                                ui.label(egui::RichText::new(error).size(16.0).color(ALERT));
                            }
                        });
                    });
                });
            });
    }
}

fn workflow_header(ui: &mut Ui, page: Page) {
    ui.horizontal(|ui| {
        badge(ui, Icon::Wave, AMBER);
        ui.label(heading("Phòng Thuyết Minh", 22.0));
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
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
        });
    });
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
