use std::collections::HashMap;
use std::path::PathBuf;

use eframe::egui::{
    self, Align, CornerRadius, Frame, Layout, Margin, Rect, RichText, Sense, Stroke, StrokeKind,
    Ui, Vec2,
};
use thuyet_minh::TranslationProfile;
use thuyet_minh::project::Project;

use super::project_views::CreateProjectModal;
use super::theme::{
    self, ALERT, AMBER, BORDER, Icon, MUTED, SURFACE, action_button, draw_icon, heading, muted,
};
use super::worker::{ProjectSummary, Request};
use super::{DubbingApp, Page, name};

pub(super) struct Candidate {
    pub seconds: u64,
    pub jpeg: Vec<u8>,
    pub image: egui::ColorImage,
}

#[derive(Default)]
pub(super) struct Library {
    pub textures: HashMap<String, egui::TextureHandle>,
    dialog: Option<Edit>,
    ticket: u64,
}

enum Edit {
    Rename {
        project: Project,
        name: String,
    },
    Archive {
        project: Project,
        unfinished: Option<Result<usize, String>>,
    },
    Cover(CoverPicker),
}

struct CoverPicker {
    project: Project,
    sources: Option<Vec<PathBuf>>,
    chosen: usize,
    candidates: Vec<(Candidate, Option<egui::TextureHandle>)>,
    loading: Option<u64>,
    saving: bool,
    error: Option<String>,
}

impl Library {
    pub fn is_editing(&self) -> bool {
        self.dialog.is_some()
    }

    pub fn receive_covers(&mut self, ticket: u64, result: Result<Vec<Candidate>, String>) {
        if let Some(Edit::Cover(picker)) = &mut self.dialog
            && picker.loading == Some(ticket)
        {
            picker.loading = None;
            match result {
                Ok(frames) => {
                    picker.candidates = frames.into_iter().map(|frame| (frame, None)).collect()
                }
                Err(error) => picker.error = Some(error),
            }
        }
    }

    pub fn cancel_cover_import(&mut self, id: &str) {
        if let Some(Edit::Cover(picker)) = &mut self.dialog
            && picker.project.id == id
        {
            picker.saving = false;
        }
    }

    pub fn close_cover(&mut self, id: &str) {
        if matches!(&self.dialog, Some(Edit::Cover(picker)) if picker.project.id == id) {
            self.dialog = None;
        }
    }

    pub fn cover_error(&mut self, id: &str, error: String) {
        if let Some(Edit::Cover(picker)) = &mut self.dialog
            && picker.project.id == id
        {
            picker.saving = false;
            picker.error = Some(error);
        }
    }
}

impl DubbingApp {
    pub(super) fn new_project_dialog(&mut self) {
        self.create_modal = Some(CreateProjectModal {
            name: String::new(),
            genre: TranslationProfile::Auto,
            use_subtitles: true,
            use_vision_refs: true,
            notes: String::new(),
        });
    }

    pub(super) fn leave_project(&mut self) {
        self.request_project_transition(super::PendingProjectTransition::LeaveToHub);
    }

    pub(super) fn force_leave_project(&mut self) {
        self.cancel_retry();
        self.page = Page::Hub;
        self.source = None;
        self.burn_subtitles = true;
        self.error = None;
        self.active_project = None;
        self.project_settings_draft = None;
        self.active_bible = None;
        self.saving_bible = None;
        self.bible_dirty = false;
        self.pending_transition = None;
        self.bible_save_failed_transition = None;
        self.active_project_dir = None;
        self.active_project_jobs.clear();
        self.portrait_lightbox = None;
    }

    pub(super) fn workflow_project_matches(&self) -> bool {
        self.active_project.as_ref().is_some_and(|p| {
            self.job.as_ref().is_none_or(|j| {
                j.project_id
                    .as_deref()
                    .unwrap_or(thuyet_minh::project::LEGACY_PROJECT_ID)
                    == p.id
            })
        })
    }

    pub(super) fn show_hub_page(&mut self, ui: &mut Ui) {
        theme::glass_background(ui, false);
        ui.horizontal(|ui| {
            ui.add(egui::Image::from_texture((
                self.mark.id(),
                Vec2::splat(42.0),
            )));
            ui.label(heading("Phá Ngữ", 21.0));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if action_button(ui, Icon::Clock, "Lịch sử", false, self.ready) {
                    self.open_history();
                }
                if action_button(ui, Icon::Settings, "Cài đặt", false, self.ready) {
                    self.open_voice_dialog();
                }
            });
        });
        ui.add_space(17.0);
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(heading("Thư viện Project", 39.0));
                ui.label(muted("Quản lý phim và các tập thuyết minh.", 15.0));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if action_button(ui, Icon::Plus, "Project mới", true, self.ready) {
                    self.new_project_dialog();
                }
            });
        });
        ui.add_space(14.0);
        ui.horizontal(|ui| {
            let (rect, _) = ui.allocate_exact_size(Vec2::splat(18.0), Sense::hover());
            draw_icon(ui, Icon::Search, rect.center(), 17.0, MUTED);
            ui.add(
                egui::TextEdit::singleline(&mut self.hub_search)
                    .hint_text("Tìm Project…")
                    .desired_width(240.0),
            );
            egui::ComboBox::from_id_salt("filter_project_genre")
                .selected_text(
                    self.hub_genre_filter
                        .map_or("Mọi thể loại", TranslationProfile::label),
                )
                .show_ui(ui, |ui| {
                    ui.selectable_value(&mut self.hub_genre_filter, None, "Mọi thể loại");
                    for profile in TranslationProfile::ALL {
                        ui.selectable_value(
                            &mut self.hub_genre_filter,
                            Some(profile),
                            profile.label(),
                        );
                    }
                });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(muted("Nhấp đúp hoặc Enter để vào Project", 13.0));
            });
        });
        ui.add_space(12.0);
        if let Some(error) = &self.error {
            ui.label(RichText::new(error).color(ALERT));
        } else if let Some((message, color, _)) = &self.toast {
            ui.label(RichText::new(message).color(*color));
        }
        let Some(projects) = &self.projects else {
            ui.spinner();
            return;
        };
        let projects = match projects {
            Ok(projects) => projects,
            Err(error) => {
                ui.label(RichText::new(error).color(ALERT));
                return;
            }
        };
        let query = self.hub_search.trim().to_lowercase();
        let visible: Vec<_> = projects
            .iter()
            .filter(|item| {
                self.hub_genre_filter
                    .is_none_or(|genre| item.project.genre == genre)
                    && item.project.name.to_lowercase().contains(&query)
            })
            .collect();
        if visible.is_empty() {
            Frame::new()
                .fill(SURFACE)
                .stroke(Stroke::new(1.0_f32, BORDER))
                .corner_radius(18)
                .inner_margin(Margin::symmetric(24, 26))
                .show(ui, |ui| {
                    ui.set_min_width(ui.available_width());
                    if projects.is_empty() {
                        ui.label(heading("Chưa có Project", 20.0));
                        ui.label(muted("Tạo một Project cho mỗi bộ phim để bắt đầu.", 15.0));
                    } else {
                        ui.label(heading("Không tìm thấy Project", 20.0));
                        if ui.button("Xóa bộ lọc").clicked() {
                            self.hub_search.clear();
                            self.hub_genre_filter = None;
                        }
                    }
                });
            return;
        }

        let mut open = None;
        let mut edit = None;
        egui::ScrollArea::vertical()
            .id_salt("project_library")
            .show(ui, |ui| {
                let columns = if ui.available_width() >= 1050.0 { 3 } else { 2 };
                let gap = 16.0;
                let width = ((ui.available_width() - gap * (columns - 1) as f32 - 2.0)
                    / columns as f32)
                    .floor();
                for row in visible.chunks(columns) {
                    ui.horizontal_top(|ui| {
                        ui.spacing_mut().item_spacing.x = gap;
                        for item in row {
                            ui.push_id(&item.project.id, |ui| {
                                let (selected, operation) =
                                    project_card(ui, item, width, &mut self.library.textures);
                                if selected {
                                    open = Some(item.project.id.clone());
                                }
                                if operation.is_some() {
                                    edit = operation;
                                }
                            });
                        }
                    });
                    ui.add_space(8.0);
                }
            });
        if let Some(id) = open {
            self.request_project_transition(super::PendingProjectTransition::OpenProject(id));
        }
        if let Some(mut edit) = edit {
            if let Edit::Archive {
                project,
                unfinished,
            } = &mut edit
                && !self
                    .worker
                    .send(Request::InspectArchive(project.id.clone()))
            {
                *unfinished = Some(Err("Không kiểm tra được các tập trong Project.".into()));
            }
            self.library.dialog = Some(edit);
        }
    }

    pub(super) fn receive_archive_inspection(&mut self, id: String, result: Result<usize, String>) {
        if let Some(Edit::Archive {
            project,
            unfinished,
        }) = &mut self.library.dialog
            && project.id == id
        {
            *unfinished = Some(result);
        }
    }

    pub(super) fn edit_cover(&mut self, project: Project) {
        self.library.dialog = Some(cover_dialog(project));
    }

    pub(super) fn show_library_modal(&mut self, ctx: &egui::Context) {
        let Some(mut edit) = self.library.dialog.take() else {
            return;
        };
        let mut close = false;
        let modal = egui::Modal::new(egui::Id::new("edit_project"))
            .frame(Frame::new().fill(SURFACE).stroke(Stroke::new(1.0_f32, BORDER))
                .corner_radius(16).inner_margin(Margin::same(18)))
            .show(ctx, |ui| {
            ui.set_width(520.0);
            match &mut edit {
                Edit::Rename { project, name } => {
                    ui.label(heading("Đổi tên Project", 24.0));
                    ui.label(muted("Tên Project", 14.0));
                    let input = ui.add(egui::TextEdit::singleline(name).desired_width(f32::INFINITY));
                    if ui.memory(|memory| memory.focused().is_none()) {
                        input.request_focus();
                    }
                    let enter = input.lost_focus() && ctx.input(|i| i.key_pressed(egui::Key::Enter));
                    ui.add_space(6.0);
                    ui.horizontal(|ui| {
                        if action_button(ui, Icon::Check, "Lưu tên", true, !name.trim().is_empty())
                            || (enter && !name.trim().is_empty())
                        {
                            self.worker.send(Request::RenameProject { id: project.id.clone(), name: name.clone() });
                            close = true;
                        }
                        close |= ui.button("Hủy").clicked();
                    });
                }
                Edit::Archive { project, unfinished } => {
                    ui.label(heading("Xóa Project?", 24.0));
                    ui.label(heading(&project.name, 17.0));
                    ui.label(muted("Project sẽ biến mất khỏi thư viện. Video đã xuất vẫn có trong Lịch sử. Các tệp nguồn và dữ liệu xử lý được giữ lại.", 14.0));
                    match unfinished {
                        Some(Ok(count)) => {
                            if let Some(warning) = archive_warning(*count) {
                                ui.label(RichText::new(warning).size(14.0).color(AMBER));
                            }
                        }
                        Some(Err(error)) => { ui.label(RichText::new(error.as_str()).color(ALERT)); }
                        None => { ui.label(muted("Đang kiểm tra các tập trong Project…", 14.0)); }
                    }
                    ui.add_space(8.0);
                    ui.horizontal(|ui| {
                        close |= ui.button("Hủy").clicked();
                        if ui.add_enabled(matches!(unfinished, Some(Ok(_))),
                            egui::Button::new(RichText::new("Xóa Project").color(ALERT))
                                .stroke(Stroke::new(1.0_f32, ALERT))).clicked()
                        {
                            self.worker.send(Request::ArchiveProject(project.id.clone()));
                            close = true;
                        }
                    });
                }
                Edit::Cover(picker) => self.show_cover_picker(ui, picker, &mut close),
            }
        });
        let saving = matches!(&edit, Edit::Cover(picker) if picker.saving);
        if !close && (saving || !modal.should_close()) {
            self.library.dialog = Some(edit);
        }
    }

    fn show_cover_picker(&mut self, ui: &mut Ui, picker: &mut CoverPicker, close: &mut bool) {
        ui.label(heading("Ảnh bìa Project", 24.0));
        ui.label(muted(&picker.project.name, 14.0));
        if picker.sources.is_none() {
            self.worker
                .send(Request::CoverSources(picker.project.id.clone()));
            picker.sources = Some(Vec::new());
        }
        let sources = picker.sources.get_or_insert_with(Vec::new);
        ui.add_space(8.0);
        ui.add_enabled_ui(!picker.saving, |ui| {
            if !sources.is_empty() {
                ui.label(muted("Khung hình từ tập phim", 14.0));
                let previous = picker.chosen;
                egui::ComboBox::from_id_salt("cover_source")
                    .width(350.0)
                    .selected_text(theme::truncate_chars(&name(&sources[picker.chosen]), 42))
                    .show_ui(ui, |ui| {
                        for (index, path) in sources.iter().enumerate() {
                            ui.selectable_value(&mut picker.chosen, index, name(path));
                        }
                    });
                if previous != picker.chosen {
                    picker.loading = None;
                    picker.candidates.clear();
                    picker.error = None;
                }
                if action_button(
                    ui,
                    Icon::Film,
                    "Gợi ý khung hình",
                    false,
                    picker.loading.is_none(),
                ) {
                    self.library.ticket = self.library.ticket.wrapping_add(1);
                    picker.loading = Some(self.library.ticket);
                    picker.error = None;
                    picker.candidates.clear();
                    self.worker.send(Request::FindCovers {
                        ticket: self.library.ticket,
                        path: sources[picker.chosen].clone(),
                    });
                }
            } else {
                ui.label(muted(
                    "Chọn một video trong Tập phim để lấy khung hình làm bìa.",
                    14.0,
                ));
            }
            if picker.loading.is_some() {
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label("Đang chọn khung hình…");
                });
            }
            for (row, frames) in picker.candidates.chunks_mut(2).enumerate() {
                ui.horizontal(|ui| {
                    for (column, (candidate, texture)) in frames.iter_mut().enumerate() {
                        ui.push_id((row, column), |ui| {
                            let texture = texture.get_or_insert_with(|| {
                                ui.ctx().load_texture(
                                    "cover_candidate",
                                    candidate.image.clone(),
                                    egui::TextureOptions::LINEAR,
                                )
                            });
                            ui.vertical(|ui| {
                                let label = format!(
                                    "Dùng khung {:02}:{:02}",
                                    candidate.seconds / 60,
                                    candidate.seconds % 60
                                );
                                let preview = ui
                                    .add(
                                        egui::Image::from_texture((
                                            texture.id(),
                                            Vec2::new(248.0, 139.5),
                                        ))
                                        .corner_radius(8)
                                        .sense(Sense::click()),
                                    )
                                    .on_hover_text(&label);
                                let use_cover = ui.button(label).clicked();
                                if preview.clicked() || use_cover {
                                    picker.saving = true;
                                    self.worker.send(Request::SaveCover {
                                        id: picker.project.id.clone(),
                                        jpeg: Some(candidate.jpeg.clone()),
                                    });
                                }
                            });
                        });
                    }
                });
            }
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                if action_button(ui, Icon::Browse, "Chọn JPG / PNG", true, true) {
                    picker.saving = true;
                    picker.error = None;
                    let id = picker.project.id.clone();
                    let reply = self.worker.callback.clone();
                    let ctx = ui.ctx().clone();
                    std::thread::spawn(move || {
                        let path = rfd::FileDialog::new()
                            .set_title("Chọn ảnh bìa Project")
                            .add_filter("Ảnh", &["jpg", "jpeg", "png"])
                            .pick_file();
                        let _ = reply.send(super::worker::Event::CoverImported(id, path));
                        ctx.request_repaint();
                    });
                }
                if self
                    .projects
                    .as_ref()
                    .and_then(|result| result.as_ref().ok())
                    .is_some_and(|projects| {
                        projects
                            .iter()
                            .any(|p| p.project.id == picker.project.id && p.cover.is_some())
                    })
                    && ui.button("Bỏ ảnh bìa").clicked()
                {
                    picker.saving = true;
                    self.worker.send(Request::SaveCover {
                        id: picker.project.id.clone(),
                        jpeg: None,
                    });
                }
                *close |= ui.button("Đóng").clicked();
            });
        });
        if picker.saving {
            ui.label(muted("Đang chọn hoặc lưu ảnh…", 14.0));
        }
        if let Some(error) = &picker.error {
            ui.label(RichText::new(error).color(ALERT));
        }
    }

    pub(super) fn receive_cover_sources(
        &mut self,
        id: String,
        result: Result<Vec<PathBuf>, String>,
    ) {
        if let Some(Edit::Cover(picker)) = &mut self.library.dialog
            && picker.project.id == id
        {
            match result {
                Ok(mut sources) => {
                    if self
                        .active_project
                        .as_ref()
                        .is_some_and(|project| project.id == id)
                        && let Some(source) = &self.source
                    {
                        sources.retain(|path| path != source);
                        sources.insert(0, source.clone());
                    }
                    picker.sources = Some(sources);
                }
                Err(error) => picker.error = Some(error),
            }
        }
    }
}

fn archive_warning(unfinished: usize) -> Option<String> {
    (unfinished > 0).then(|| format!(
        "Project còn {unfinished} tập chưa hoàn tất. Sau khi xóa, bạn không thể tiếp tục các tập này trong ứng dụng, kể cả tập đang tạm dừng. Điểm lưu tiến độ vẫn được giữ."
    ))
}

fn cover_dialog(project: Project) -> Edit {
    Edit::Cover(CoverPicker {
        project,
        sources: None,
        chosen: 0,
        candidates: Vec::new(),
        loading: None,
        saving: false,
        error: None,
    })
}

fn project_card(
    ui: &mut Ui,
    item: &ProjectSummary,
    width: f32,
    textures: &mut HashMap<String, egui::TextureHandle>,
) -> (bool, Option<Edit>) {
    let image_height = (width * 9.0 / 16.0).min(168.0);
    let (_, rect) = ui.allocate_space(Vec2::new(width, image_height + 69.0));
    let poster = Rect::from_min_size(rect.min, Vec2::new(width, image_height));
    let menu = Rect::from_min_size(
        rect.right_bottom() - Vec2::new(48.0, 50.0),
        Vec2::new(36.0, 32.0),
    );
    let response = ui.interact(rect, ui.id().with("project_card"), Sense::click());
    response.widget_info(|| {
        egui::WidgetInfo::labeled(egui::WidgetType::Button, true, &item.project.name)
    });
    let accessible_activation =
        response.clicked() && !response.clicked_by(egui::PointerButton::Primary);
    let active = response.hovered() || response.has_focus();
    if ui.is_rect_visible(rect) {
        ui.painter()
            .rect_filled(rect, 17, if active { theme::SURFACE_ALT } else { SURFACE });
        if let Some(image) = &item.cover {
            let texture = textures.entry(item.project.id.clone()).or_insert_with(|| {
                ui.ctx().load_texture(
                    "project_cover",
                    (**image).clone(),
                    egui::TextureOptions::LINEAR,
                )
            });
            let fraction = image_height * 16.0 / (9.0 * width);
            let crop = Rect::from_min_max(
                egui::pos2(0.0, (1.0 - fraction) / 2.0),
                egui::pos2(1.0, (1.0 + fraction) / 2.0),
            );
            egui::Image::from_texture((texture.id(), poster.size()))
                .uv(crop)
                .corner_radius(CornerRadius {
                    nw: 17,
                    ne: 17,
                    sw: 0,
                    se: 0,
                })
                .paint_at(ui, poster);
        } else {
            theme::placeholder_cover(ui, poster, &item.project.id);
        }
        ui.painter().rect_stroke(
            rect,
            17,
            Stroke::new(
                if active { 1.5_f32 } else { 1.0 },
                if active { AMBER } else { BORDER },
            ),
            StrokeKind::Inside,
        );
        let title = Rect::from_min_max(
            poster.left_bottom() + Vec2::new(14.0, 9.0),
            egui::pos2(menu.left() - 8.0, rect.bottom() - 31.0),
        );
        ui.put(
            title,
            egui::Label::new(heading(&item.project.name, 18.0))
                .truncate()
                .halign(Align::Min),
        )
        .on_hover_text(&item.project.name);
        let mut meta = format!(
            "{}  ·  {} tập",
            item.project.genre.label(),
            item.episode_count
        );
        if item.conflict_count > 0 {
            meta.push_str(&format!("  ·  {} cần duyệt", item.conflict_count));
        }
        ui.put(
            title.translate(Vec2::new(0.0, 24.0)),
            egui::Label::new(muted(&meta, 13.0))
                .truncate()
                .halign(Align::Min),
        );
    }
    let mut edit = None;
    let menu_state = ui
        .scope_builder(egui::UiBuilder::new().max_rect(menu), |ui| {
            ui.menu_button("•••", |ui| {
                if ui.button("Đổi tên").clicked() {
                    edit = Some(Edit::Rename {
                        project: item.project.clone(),
                        name: item.project.name.clone(),
                    });
                    ui.close();
                }
                if ui.button("Đổi ảnh bìa").clicked() {
                    edit = Some(cover_dialog(item.project.clone()));
                    ui.close();
                }
                ui.separator();
                if ui
                    .button(RichText::new("Xóa Project…").color(ALERT))
                    .clicked()
                {
                    edit = Some(Edit::Archive {
                        project: item.project.clone(),
                        unfinished: None,
                    });
                    ui.close();
                }
            })
            .response
        })
        .inner;
    menu_state.widget_info(|| {
        egui::WidgetInfo::labeled(egui::WidgetType::Button, true, "Tùy chọn Project")
    });
    menu_state.on_hover_text("Tùy chọn Project");
    let menu_hit = ui.input(|i| i.pointer.interact_pos().is_some_and(|pt| menu.contains(pt)));
    if response.clicked_by(egui::PointerButton::Primary) && !menu_hit {
        response.request_focus();
    }
    if response.hovered() && !menu_hit {
        ui.ctx().set_cursor_icon(egui::CursorIcon::PointingHand);
    }
    (
        accessible_activation || (response.double_clicked() && !menu_hit),
        edit,
    )
}

#[cfg(test)]
mod tests {
    use super::archive_warning;

    #[test]
    fn archive_confirmation_explains_what_happens_to_unfinished_episodes() {
        assert!(archive_warning(0).is_none());
        let warning = archive_warning(2).unwrap();
        assert!(warning.contains("2 tập chưa hoàn tất"));
        assert!(warning.contains("không thể tiếp tục"));
        assert!(warning.contains("Điểm lưu tiến độ vẫn được giữ"));
    }
}
