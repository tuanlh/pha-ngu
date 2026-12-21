mod bible;
mod characters;
mod relationships;

use std::time::{Duration, Instant};

use eframe::egui::{
    self, Align, Color32, Frame, Layout, Margin, RichText, ScrollArea, Stroke, Ui, Vec2,
};
use thuyet_minh::project::{
    AddressTerms, Hierarchy, PendingConflict, Project, ProjectBible, ProjectCharacter,
    ProjectGlossary, ProjectHomophoneFix, ProjectRelationship, ProjectUpdatePolicy,
    detect_hierarchy_inversion,
};
use thuyet_minh::{Status, TranslationProfile};

use super::graph::{GraphLayout, GraphSelection, show_relationship_graph};
use super::theme::{
    ALERT, AMBER, BACKDROP, BORDER, CYAN, GOOD, Icon, MUTED, SUCCESS, SURFACE, SURFACE_ALT, TEXT,
    action_button, draw_icon, draw_loading_spinner, faction_color, heading, icon_button, muted,
    pill_badge, right_aligned_row, slim_banner, stat_chip, truncate_chars,
};
use super::worker::Request;
use super::{DubbingApp, Page, name, normal_windows_path};

#[derive(Clone, Copy, PartialEq, Eq, Hash)]
pub enum WorkspaceTab {
    Episodes,
    Characters,
    Graph,
    Bible,
    Settings,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum BibleSubTab {
    Summary,
    Glossary,
    Fixes,
    Conflicts,
}

pub struct CreateProjectModal {
    pub name: String,
    pub genre: TranslationProfile,
    pub use_subtitles: bool,
    pub use_vision_refs: bool,
    pub notes: String,
}

#[derive(Clone)]
pub(crate) struct PortraitLightbox {
    pub char_id: String,
    pub slot: usize,
}

pub struct AddCharModal {
    pub vi: String,
    pub zh: String,
    pub gender: String,
    pub faction: String,
    pub tier: String,
    pub role: String,
}

pub struct AddRelModal {
    pub char_a_idx: usize,
    pub char_b_idx: usize,
    pub relation_type: String,
    pub hierarchy: Hierarchy,
    pub a_to_b_self: String,
    pub a_to_b_other: String,
    pub b_to_a_self: String,
    pub b_to_a_other: String,
}

impl DubbingApp {
    pub(super) fn push_toast(&mut self, msg: impl Into<String>, color: Color32) {
        self.toast = Some((msg.into(), color, Instant::now()));
    }

    pub(super) fn tick_toast(&mut self) {
        if let Some((_, _, at)) = &self.toast
            && at.elapsed() > Duration::from_secs(6)
        {
            self.toast = None;
        }
    }

    pub(super) fn save_active_bible(&mut self) -> bool {
        if self.saving_bible.is_some() {
            return true;
        }
        let (Some(proj), Some(bible)) = (&self.active_project, &mut self.active_bible) else {
            return true;
        };
        let expected = bible.advance_revision();
        let revision = bible.revision.clone();
        if !self.worker.send(Request::SaveProjectBible {
            expected: expected.clone(),
            project_id: proj.id.clone(),
            bible: bible.clone(),
        }) {
            bible.revision = expected;
            self.bible_dirty = true;
            self.error = Some("Không gửi được yêu cầu lưu Project Bible.".into());
            false
        } else {
            self.saving_bible = Some(super::PendingBibleSave {
                project_id: proj.id.clone(),
                expected,
                revision,
            });
            self.bible_dirty = false;
            true
        }
    }

    pub(super) fn request_project_transition(
        &mut self,
        transition: super::PendingProjectTransition,
    ) {
        if self.active_project.is_some() && (self.bible_dirty || self.saving_bible.is_some()) {
            self.pending_transition = Some(transition);
            self.bible_save_failed_transition = None;
            if self.saving_bible.is_none() && !self.save_active_bible() {
                self.bible_save_failed_transition = self.pending_transition.take();
            }
        } else {
            self.execute_project_transition(transition);
        }
    }

    pub(super) fn execute_project_transition(
        &mut self,
        transition: super::PendingProjectTransition,
    ) {
        match transition {
            super::PendingProjectTransition::LeaveToHub => self.force_leave_project(),
            super::PendingProjectTransition::OpenProject(id) => {
                self.error = None;
                self.toast = None;
                let _ = self.worker.send(Request::OpenProject(id));
            }
            super::PendingProjectTransition::CreateProject {
                name,
                genre,
                use_subtitles,
                use_vision_refs,
                notes,
            } => {
                self.error = None;
                let _ = self.worker.send(Request::CreateProject {
                    name,
                    genre,
                    use_subtitles,
                    use_vision_refs,
                    notes,
                });
            }
        }
    }

    pub(super) fn show_workspace_shell(&mut self, ctx: &egui::Context) {
        let Some(proj) = self.active_project.clone() else {
            self.page = Page::Hub;
            return;
        };
        let bible = self
            .active_bible
            .clone()
            .unwrap_or_else(|| ProjectBible::empty(&proj.id));
        let ep_count = self.active_project_jobs.len();
        let in_workflow = matches!(self.page, Page::Process | Page::Result);

        egui::SidePanel::left("project_sidebar")
            .resizable(false)
            .exact_width(210.0)
            .frame(
                Frame::new()
                    .fill(SURFACE)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .inner_margin(Margin::symmetric(12, 14)),
            )
            .show(ctx, |ui| {
                ui.set_width(186.0);
                if action_button(
                    ui,
                    Icon::Back,
                    "Thư viện",
                    false,
                    !self.working && !self.browsing && self.saving_bible.is_none(),
                ) {
                    self.leave_project();
                }
                ui.add_space(10.0);
                Frame::new()
                    .fill(SURFACE_ALT)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .corner_radius(10.0)
                    .inner_margin(Margin::symmetric(10, 9))
                    .show(ui, |ui| {
                        ui.set_width(164.0);
                        ui.add(egui::Label::new(heading(&proj.name, 16.0)).truncate())
                            .on_hover_text(&proj.name);
                        ui.add_space(4.0);
                        pill_badge(ui, proj.genre.label(), CYAN);
                    });

                ui.add_space(14.0);
                let conf_count = bible.pending_conflicts.len();
                let nav_items = [
                    (
                        WorkspaceTab::Episodes,
                        Icon::Film,
                        "Tập phim",
                        Some(ep_count),
                        false,
                    ),
                    (
                        WorkspaceTab::Characters,
                        Icon::Users,
                        "Nhân vật",
                        Some(bible.characters.len()),
                        false,
                    ),
                    (
                        WorkspaceTab::Graph,
                        Icon::Graph,
                        "Sơ đồ",
                        Some(bible.relationships.len()),
                        false,
                    ),
                    (
                        WorkspaceTab::Bible,
                        Icon::Book,
                        "Bible",
                        if conf_count > 0 {
                            Some(conf_count)
                        } else {
                            None
                        },
                        conf_count > 0,
                    ),
                    (
                        WorkspaceTab::Settings,
                        Icon::Settings,
                        "Cài đặt",
                        None,
                        false,
                    ),
                ];

                for (tab, icon, label, badge_num, is_alert) in nav_items {
                    let active = if in_workflow {
                        tab == WorkspaceTab::Episodes
                    } else {
                        self.workspace_tab == tab
                    };
                    let fill = if active {
                        Color32::from_rgba_unmultiplied(AMBER.r(), AMBER.g(), AMBER.b(), 26)
                    } else {
                        Color32::TRANSPARENT
                    };
                    let stroke = if active {
                        Stroke::new(1.0_f32, AMBER)
                    } else {
                        Stroke::NONE
                    };
                    let resp = Frame::new()
                        .fill(fill)
                        .stroke(stroke)
                        .corner_radius(8.0)
                        .inner_margin(Margin::symmetric(10, 8))
                        .show(ui, |ui| {
                            ui.set_width(164.0);
                            right_aligned_row(
                                ui,
                                |ui| {
                                    ui.horizontal(|ui| {
                                        let (irect, _) = ui.allocate_exact_size(
                                            Vec2::splat(18.0),
                                            egui::Sense::hover(),
                                        );
                                        draw_icon(
                                            ui,
                                            icon,
                                            irect.center(),
                                            16.0,
                                            if active { AMBER } else { MUTED },
                                        );
                                        ui.add_space(4.0);
                                        ui.label(
                                            RichText::new(label).size(14.0).color(if active {
                                                TEXT
                                            } else {
                                                MUTED
                                            }),
                                        );
                                    });
                                },
                                |ui| {
                                    if let Some(n) = badge_num {
                                        pill_badge(
                                            ui,
                                            &n.to_string(),
                                            if is_alert { ALERT } else { MUTED },
                                        );
                                    }
                                },
                            );
                        })
                        .response
                        .interact(egui::Sense::click());
                    let can_switch = !self.working && !self.browsing;
                    resp.widget_info(|| {
                        egui::WidgetInfo::labeled(egui::WidgetType::Button, can_switch, label)
                    });
                    if resp.clicked() && can_switch {
                        if self.bible_dirty {
                            self.save_active_bible();
                        }
                        if in_workflow {
                            self.cancel_retry();
                            self.page = Page::Workspace;
                            self.source = None;
                        }
                        self.error = None;
                        self.workspace_tab = tab;
                    }
                    ui.add_space(4.0);
                }
            });

        egui::CentralPanel::default()
            .frame(
                Frame::new()
                    .fill(BACKDROP)
                    .inner_margin(Margin::symmetric(22, 16)),
            )
            .show(ctx, |ui| {
                super::theme::glass_background(
                    ui,
                    self.page == Page::Process
                        && self.working
                        && !self.pausing
                        && self.effective_animate_background(),
                );
                self.show_workspace_top_bar(ui, &proj);
                ui.add_space(12.0);
                if in_workflow {
                    ScrollArea::vertical().id_salt(self.page).show(ui, |ui| {
                        ui.set_max_width(ui.available_width().min(1000.0));
                        if self.page == Page::Process {
                            self.process_page(ui);
                        } else if self.page == Page::Result {
                            self.result_page(ui);
                        }
                        if let Some(error) = &self.error {
                            ui.label(RichText::new(error).size(14.0).color(ALERT));
                        }
                    });
                } else {
                    match self.workspace_tab {
                        WorkspaceTab::Episodes => self.show_episodes_tab(ui, &proj),
                        WorkspaceTab::Characters => self.show_characters_tab(ui),
                        WorkspaceTab::Graph => self.show_graph_tab(ui),
                        WorkspaceTab::Bible => self.show_bible_tab(ui),
                        WorkspaceTab::Settings => self.show_settings_tab(ui),
                    }
                }
            });
    }

    fn show_workspace_top_bar(&mut self, ui: &mut Ui, proj: &Project) {
        let tab_name = match self.workspace_tab {
            _ if matches!(self.page, Page::Process | Page::Result) => "Tập phim",
            WorkspaceTab::Episodes => "Tập phim",
            WorkspaceTab::Characters => "Nhân vật",
            WorkspaceTab::Graph => "Sơ đồ quan hệ",
            WorkspaceTab::Bible => "Film Bible",
            WorkspaceTab::Settings => "Cài đặt Project",
        };
        right_aligned_row(
            ui,
            |ui| {
                ui.horizontal(|ui| {
                    ui.label(muted(&truncate_chars(&proj.name, 36), 14.0))
                        .on_hover_text(&proj.name);
                    ui.label(muted("/", 14.0));
                    ui.label(heading(tab_name, 18.0));
                });
            },
            |ui| {
                if self.saving_bible.is_some() {
                    ui.label(muted("Đang lưu Bible…", 13.0));
                } else if self.bible_dirty
                    && action_button(ui, Icon::Check, "Lưu Bible", true, true)
                {
                    let _ = self.save_active_bible();
                }
            },
        );
        if self.bible_save_failed_transition.is_some() && self.page == Page::Workspace {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(
                        "Không lưu được Film Bible nên chưa chuyển Project. Bản nháp vẫn được giữ.",
                    )
                    .color(ALERT),
                );
                if action_button(
                    ui,
                    Icon::Refresh,
                    "Thử lưu lại",
                    false,
                    self.saving_bible.is_none(),
                ) && let Some(transition) = self.bible_save_failed_transition.take()
                {
                    self.request_project_transition(transition);
                }
                if action_button(ui, Icon::Close, "Hủy chuyển", false, true) {
                    self.bible_save_failed_transition = None;
                }
            });
        }
        if let Some(error) = &self.error
            && self.page == Page::Workspace
        {
            ui.label(RichText::new(error).color(ALERT));
        } else if let Some((msg, color, _)) = &self.toast {
            ui.label(RichText::new(msg).color(*color));
        }
    }

    fn show_episodes_tab(&mut self, ui: &mut Ui, proj: &Project) {
        let completed = self
            .active_project_jobs
            .iter()
            .filter(|job| job.status == Status::Complete)
            .count();
        let total = self.active_project_jobs.len();
        let src_snapshot = self.source.clone();
        let enabled = self.ready && !self.browsing && !self.working;
        let can_start = enabled && self.saving_project_settings.as_deref() != Some(&proj.id);
        let mut do_browse = false;
        let mut clear_source = false;
        let mut start_path = None;

        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(24, 37, 58, 225))
            .stroke(Stroke::new(
                1.0_f32,
                if src_snapshot.is_some() {
                    AMBER
                } else {
                    BORDER
                },
            ))
            .corner_radius(16)
            .inner_margin(Margin::symmetric(20, 18))
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                if let Some(src) = &src_snapshot {
                    ui.label(heading("Sẵn sàng thuyết minh", 20.0));
                    ui.add(egui::Label::new(muted(&name(src), 15.0)).truncate())
                        .on_hover_text(normal_windows_path(src).display().to_string());
                    self.burn_subtitles_control(ui);
                    ui.add_space(6.0);
                    ui.horizontal_wrapped(|ui| {
                        if action_button(ui, Icon::Arrow, "Bắt đầu thuyết minh", true, can_start)
                        {
                            start_path = Some(src.clone());
                        }
                        do_browse = action_button(ui, Icon::Browse, "Đổi video", false, enabled);
                        if action_button(ui, Icon::Film, "Chọn ảnh bìa", false, enabled) {
                            self.edit_cover(proj.clone());
                        }
                        clear_source =
                            icon_button(ui, Icon::Close, "Bỏ chọn video", false, false, enabled);
                    });
                } else {
                    ui.label(heading("Thêm tập phim", 20.0));
                    ui.label(muted("Thả hoặc chọn video MP4 thuộc bộ phim này.", 14.0));
                    ui.add_space(5.0);
                    do_browse = action_button(ui, Icon::Browse, "Chọn video", true, enabled);
                }
            });

        if clear_source {
            self.source = None;
        }
        if do_browse {
            self.browse(ui.ctx());
        }
        if let Some(path) = start_path {
            self.job = None;
            self.begin(Request::StartInProject {
                project_id: proj.id.clone(),
                path,
                use_subtitles: proj.use_subtitles,
                burn_subtitles: self.burn_subtitles,
                translation_profile: proj.genre,
            });
        }

        ui.add_space(15.0);
        ui.label(heading("Các tập trong Project", 20.0));
        ui.label(muted(&format!("{completed}/{total} tập đã xuất"), 14.0));
        let jobs = self.active_project_jobs.clone();
        let mut resume_id = None;
        let mut open_path: Option<std::path::PathBuf> = None;
        let mut show_result = None;

        ScrollArea::vertical().show(ui, |ui| {
            if jobs.is_empty() {
                slim_banner(
                    ui,
                    Icon::Film,
                    MUTED,
                    "Chưa có tập phim",
                    "Chọn video MP4 để bắt đầu.",
                );
                return;
            }
            for job in jobs {
                Frame::new()
                    .fill(SURFACE)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .corner_radius(10.0)
                    .inner_margin(Margin::symmetric(14, 10))
                    .show(ui, |ui| {
                        ui.set_min_width(ui.available_width());
                        right_aligned_row(
                            ui,
                            |ui| {
                                ui.vertical(|ui| {
                                    ui.horizontal_wrapped(|ui| {
                                        ui.label(heading(
                                            &truncate_chars(&name(&job.source), 44),
                                            15.0,
                                        ))
                                        .on_hover_text(name(&job.source));
                                        let (st_icon, st_label, st_col) = match job.status {
                                            Status::Complete if job.project_sync_pending => {
                                                (Icon::Warning, "Chờ đồng bộ", AMBER)
                                            }
                                            Status::Complete => (Icon::Check, "Xong", SUCCESS),
                                            Status::Paused => (Icon::Pause, "Tạm dừng", AMBER),
                                            Status::Failed => (Icon::Warning, "Lỗi", ALERT),
                                            Status::Ready => (Icon::Clock, "Chờ", MUTED),
                                            Status::Running => (Icon::Refresh, "Đang chạy", CYAN),
                                        };
                                        stat_chip(ui, st_icon, st_label, &job.message, st_col);
                                    });
                                    ui.label(muted(&truncate_chars(&job.message, 94), 12.5))
                                        .on_hover_text(&job.message);
                                });
                            },
                            |ui| {
                                ui.horizontal(|ui| {
                                    if job.status == Status::Complete {
                                        if action_button(ui, Icon::Film, "Kết quả", false, true)
                                        {
                                            show_result = Some(job.clone());
                                        }
                                        if icon_button(
                                            ui,
                                            Icon::Play,
                                            "Phát video đã xuất",
                                            false,
                                            true,
                                            true,
                                        ) {
                                            open_path = Some(job.output.clone());
                                        }
                                        if job.project_sync_pending
                                            && action_button(
                                                ui,
                                                Icon::Refresh,
                                                "Đồng bộ lại",
                                                false,
                                                self.ready && !self.working && !self.bible_dirty,
                                            )
                                        {
                                            self.worker.send(Request::RetrySync(job.id.clone()));
                                        }
                                        if let Some(dir) = job.output.parent()
                                            && icon_button(
                                                ui,
                                                Icon::Folder,
                                                "Mở thư mục chứa video",
                                                false,
                                                false,
                                                true,
                                            )
                                        {
                                            open_path = Some(dir.to_path_buf());
                                        }
                                    } else if action_button(
                                        ui,
                                        Icon::Play,
                                        "Tiếp tục",
                                        true,
                                        self.ready && !self.working,
                                    ) {
                                        resume_id = Some(job.clone());
                                    }
                                });
                            },
                        );
                    });
                ui.add_space(6.0);
            }
        });

        if let Some(job) = resume_id {
            let id = job.id.clone();
            self.job = Some(job);
            self.begin(Request::Resume(id));
        }
        if let Some(job) = show_result {
            self.job = Some(job);
            self.page = Page::Result;
            self.source = None;
        }
        if let Some(path) = open_path {
            self.open_result(ui.ctx(), &path);
        }
    }

    fn show_settings_tab(&mut self, ui: &mut Ui) {
        let Some(project) = self.active_project.as_ref() else {
            return;
        };
        let saving = self.saving_project_settings.as_deref() == Some(&project.id);
        let draft = self
            .project_settings_draft
            .get_or_insert_with(|| project.clone());
        let mut edit_cover = false;
        let mut save = false;
        let mut reset = false;
        Frame::new()
            .fill(SURFACE)
            .stroke(Stroke::new(1.0_f32, BORDER))
            .corner_radius(12.0)
            .inner_margin(Margin::symmetric(20, 18))
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.label(heading("Thiết lập Project", 17.5));
                ui.add_space(10.0);
                ui.add_enabled_ui(!saving, |ui| {
                    let name_label = ui.label(muted("Tên Project", 12.5));
                    ui.text_edit_singleline(&mut draft.name)
                        .labelled_by(name_label.id);

                    ui.label(muted("Thể loại", 12.5));
                    egui::ComboBox::from_id_salt("set_proj_genre")
                        .selected_text(draft.genre.label())
                        .show_ui(ui, |ui| {
                            for genre in TranslationProfile::ALL {
                                ui.selectable_value(&mut draft.genre, genre, genre.label());
                            }
                        });

                    ui.label(muted("Chính sách cập nhật Bible", 12.5));
                    egui::ComboBox::from_id_salt("set_proj_policy")
                        .selected_text(draft.update_policy.label())
                        .width(420.0)
                        .show_ui(ui, |ui| {
                            for policy in ProjectUpdatePolicy::ALL {
                                ui.selectable_value(
                                    &mut draft.update_policy,
                                    policy,
                                    policy.label(),
                                );
                            }
                        });

                    ui.checkbox(&mut draft.use_subtitles, "Ưu tiên đọc phụ đề");
                    ui.checkbox(
                        &mut draft.use_vision_refs,
                        "Gửi ảnh chân dung nhân vật cho Vision",
                    );
                });

                let dirty = project_settings_changed(project, draft);
                let valid = !draft.name.trim().is_empty();
                if !valid {
                    ui.label(RichText::new("Tên Project không được để trống.").color(ALERT));
                } else if saving {
                    ui.label(muted("Đang lưu cài đặt…", 13.0));
                } else if dirty {
                    ui.label(muted("Thay đổi chưa lưu", 13.0));
                }
                ui.add_space(6.0);
                ui.horizontal_wrapped(|ui| {
                    save = action_button(
                        ui,
                        Icon::Check,
                        "Lưu cài đặt Project",
                        true,
                        dirty && valid && !saving,
                    );
                    if dirty {
                        reset = action_button(ui, Icon::Close, "Bỏ thay đổi", false, !saving);
                    }
                    edit_cover = action_button(ui, Icon::Film, "Đổi ảnh bìa", false, !saving);
                });
            });
        if save {
            self.error = None;
            self.toast = None;
            if self.worker.send(Request::SaveProject(draft.clone())) {
                self.saving_project_settings = Some(project.id.clone());
            } else {
                self.error = Some("Không gửi được yêu cầu lưu cài đặt Project.".into());
            }
        }
        if reset {
            self.project_settings_draft = None;
            self.error = None;
        }
        if edit_cover {
            self.edit_cover(project.clone());
        }
    }

    pub(super) fn show_project_modals(&mut self, ctx: &egui::Context) {
        self.show_portrait_lightbox(ctx);
        if let Some(mut modal) = self.create_modal.take() {
            let mut keep = true;
            let mut create_now = false;
            egui::Window::new("Tạo Project mới")
                .collapsible(false)
                .resizable(false)
                .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
                .fixed_size(Vec2::new(500.0, 0.0))
                .show(ctx, |ui| {
                    ui.label(muted(
                        "Dùng một Project cho các tập của cùng bộ phim.",
                        14.0,
                    ));
                    ui.add_space(8.0);
                    let name_label = ui.label(muted("Tên Project", 13.0));
                    ui.add(
                        egui::TextEdit::singleline(&mut modal.name)
                            .hint_text("Ví dụ: Linh Hồ Tiên Duyên - Phần 1")
                            .desired_width(f32::INFINITY),
                    )
                    .labelled_by(name_label.id);
                    ui.add_space(8.0);
                    ui.label(muted("Thể loại", 12.5));
                    egui::ComboBox::from_id_salt("new_proj_genre")
                        .selected_text(modal.genre.label())
                        .show_ui(ui, |ui| {
                            for g in TranslationProfile::ALL {
                                ui.selectable_value(&mut modal.genre, g, g.label());
                            }
                        });
                    ui.add_space(8.0);
                    ui.checkbox(&mut modal.use_subtitles, "Ưu tiên đọc phụ đề trên video");
                    ui.checkbox(
                        &mut modal.use_vision_refs,
                        "Bật nhận diện người nói bằng ảnh chân dung (Vision)",
                    );
                    ui.add_space(6.0);
                    let notes_label = ui.label(muted("Ghi chú bối cảnh ban đầu (tùy chọn)", 12.5));
                    ui.add(
                        egui::TextEdit::multiline(&mut modal.notes)
                            .desired_rows(2)
                            .desired_width(f32::INFINITY),
                    )
                    .labelled_by(notes_label.id);
                    ui.add_space(12.0);
                    ui.horizontal(|ui| {
                        if action_button(
                            ui,
                            Icon::Plus,
                            "Tạo & Mở",
                            true,
                            !modal.name.trim().is_empty(),
                        ) {
                            create_now = true;
                            keep = false;
                        }
                        if action_button(ui, Icon::Back, "Hủy", false, true) {
                            keep = false;
                        }
                    });
                });
            if create_now {
                self.request_project_transition(super::PendingProjectTransition::CreateProject {
                    name: modal.name.trim().to_string(),
                    genre: modal.genre,
                    use_subtitles: modal.use_subtitles,
                    use_vision_refs: modal.use_vision_refs,
                    notes: modal.notes.trim().to_string(),
                });
            } else if keep {
                self.create_modal = Some(modal);
            }
        }

        if let Some(mut modal) = self.add_char_modal.take() {
            let mut keep = true;
            let mut save_char = false;
            egui::Window::new("Thêm nhân vật vào Project")
                .collapsible(false)
                .resizable(false)
                .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
                .fixed_size(Vec2::new(420.0, 0.0))
                .show(ctx, |ui| {
                    ui.label(muted("Tên tiếng Việt *", 12.0));
                    ui.text_edit_singleline(&mut modal.vi);
                    ui.label(muted("Tên chữ Hán *", 12.0));
                    ui.text_edit_singleline(&mut modal.zh);
                    ui.label(muted("Phe phái", 12.0));
                    ui.text_edit_singleline(&mut modal.faction);
                    ui.label(muted("Cấp bậc / Tu vi", 12.0));
                    ui.text_edit_singleline(&mut modal.tier);
                    ui.label(muted("Vai trò", 12.0));
                    ui.text_edit_singleline(&mut modal.role);
                    ui.horizontal(|ui| {
                        ui.label(muted("Giới tính:", 12.0));
                        ui.radio_value(&mut modal.gender, "male".into(), "Nam");
                        ui.radio_value(&mut modal.gender, "female".into(), "Nữ");
                    });
                    ui.add_space(10.0);
                    ui.horizontal(|ui| {
                        if action_button(
                            ui,
                            Icon::Check,
                            "Lưu",
                            true,
                            !modal.vi.trim().is_empty() && !modal.zh.trim().is_empty(),
                        ) {
                            save_char = true;
                            keep = false;
                        }
                        if action_button(ui, Icon::Back, "Hủy", false, true) {
                            keep = false;
                        }
                    });
                });
            if save_char && let Some(bible) = &mut self.active_bible {
                let id = format!("char-manual-{}", bible.characters.len() + 1);
                bible.characters.push(ProjectCharacter {
                    id: id.clone(),
                    zh: modal.zh.trim().to_string(),
                    vi: modal.vi.trim().to_string(),
                    gender: modal.gender,
                    faction: modal.faction.trim().to_string(),
                    tier: modal.tier.trim().to_string(),
                    role: modal.role.trim().to_string(),
                    locked: true,
                    ..Default::default()
                });
                self.selected_char_id = Some(id);
                self.bible_dirty = true;
                self.save_active_bible();
            } else if keep {
                self.add_char_modal = Some(modal);
            }
        }

        if let Some(mut modal) = self.add_rel_modal.take() {
            let mut keep = true;
            let mut save_rel = false;
            let chars = self
                .active_bible
                .as_ref()
                .map(|b| b.characters.clone())
                .unwrap_or_default();
            if chars.len() >= 2 {
                egui::Window::new("Thêm quan hệ xưng hô 2 chiều")
                    .collapsible(false)
                    .resizable(false)
                    .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
                    .fixed_size(Vec2::new(450.0, 0.0))
                    .show(ctx, |ui| {
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                ui.label(muted("Nhân vật A", 12.0));
                                egui::ComboBox::from_id_salt("add_rel_a")
                                    .selected_text(&chars[modal.char_a_idx.min(chars.len() - 1)].vi)
                                    .show_ui(ui, |ui| {
                                        for (i, c) in chars.iter().enumerate() {
                                            ui.selectable_value(&mut modal.char_a_idx, i, &c.vi);
                                        }
                                    });
                            });
                            ui.vertical(|ui| {
                                ui.label(muted("Nhân vật B", 12.0));
                                egui::ComboBox::from_id_salt("add_rel_b")
                                    .selected_text(&chars[modal.char_b_idx.min(chars.len() - 1)].vi)
                                    .show_ui(ui, |ui| {
                                        for (i, c) in chars.iter().enumerate() {
                                            ui.selectable_value(&mut modal.char_b_idx, i, &c.vi);
                                        }
                                    });
                            });
                        });
                        ui.label(muted("Loại quan hệ", 12.0));
                        ui.text_edit_singleline(&mut modal.relation_type);
                        ui.label(muted("Thứ bậc", 12.0));
                        egui::ComboBox::from_id_salt("add_rel_hier")
                            .selected_text(modal.hierarchy.label())
                            .show_ui(ui, |ui| {
                                ui.selectable_value(
                                    &mut modal.hierarchy,
                                    Hierarchy::AAboveB,
                                    "A trên B",
                                );
                                ui.selectable_value(
                                    &mut modal.hierarchy,
                                    Hierarchy::Equal,
                                    "Ngang hàng",
                                );
                                ui.selectable_value(
                                    &mut modal.hierarchy,
                                    Hierarchy::BAboveA,
                                    "B trên A",
                                );
                            });
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                ui.label(muted("A tự xưng / gọi B", 12.0));
                                ui.text_edit_singleline(&mut modal.a_to_b_self);
                                ui.text_edit_singleline(&mut modal.a_to_b_other);
                            });
                            ui.vertical(|ui| {
                                ui.label(muted("B tự xưng / gọi A", 12.0));
                                ui.text_edit_singleline(&mut modal.b_to_a_self);
                                ui.text_edit_singleline(&mut modal.b_to_a_other);
                            });
                        });
                        ui.add_space(10.0);
                        ui.horizontal(|ui| {
                            if action_button(
                                ui,
                                Icon::Check,
                                "Lưu",
                                true,
                                modal.char_a_idx != modal.char_b_idx
                                    && !modal.relation_type.trim().is_empty(),
                            ) {
                                save_rel = true;
                                keep = false;
                            }
                            if action_button(ui, Icon::Back, "Hủy", false, true) {
                                keep = false;
                            }
                        });
                    });
            } else {
                keep = false;
            }
            if save_rel && let Some(bible) = &mut self.active_bible {
                let rid = format!("rel-manual-{}", bible.relationships.len() + 1);
                bible.relationships.push(ProjectRelationship {
                    id: rid.clone(),
                    char_a_id: chars[modal.char_a_idx].id.clone(),
                    char_b_id: chars[modal.char_b_idx].id.clone(),
                    relation_type: modal.relation_type.trim().to_string(),
                    hierarchy: modal.hierarchy,
                    a_to_b: AddressTerms {
                        self_vi: modal.a_to_b_self.trim().to_string(),
                        other_vi: modal.a_to_b_other.trim().to_string(),
                    },
                    b_to_a: AddressTerms {
                        self_vi: modal.b_to_a_self.trim().to_string(),
                        other_vi: modal.b_to_a_other.trim().to_string(),
                    },
                    locked: true,
                    evidence_episodes: vec!["Thủ công".into()],
                });
                self.graph_state.selection = GraphSelection::Relationship(rid);
                self.bible_dirty = true;
                self.save_active_bible();
            } else if keep {
                self.add_rel_modal = Some(modal);
            }
        }
    }

    fn show_portrait_lightbox(&mut self, ctx: &egui::Context) {
        let Some(mut lb) = self.portrait_lightbox.clone() else {
            return;
        };
        let Some(bible) = &self.active_bible else {
            self.portrait_lightbox = None;
            return;
        };
        let Some(ch) = bible.characters.iter().find(|c| c.id == lb.char_id) else {
            self.portrait_lightbox = None;
            return;
        };
        if ch.portraits.is_empty() {
            self.portrait_lightbox = None;
            return;
        }

        let total = ch.portraits.len();
        let slot = lb.slot % total;
        let portrait = ch.portraits[slot].clone();
        let vi_name = if ch.vi.trim().is_empty() {
            ch.zh.clone()
        } else {
            ch.vi.clone()
        };
        let zh_name = ch.zh.clone();
        let faction = ch.faction.clone();
        let full_path = self
            .active_project_dir
            .as_deref()
            .map(|dir| dir.join(&portrait.path));

        let mut close_now = false;
        let mut remove_current = false;
        if total > 1 {
            if ctx.input(|i| i.key_pressed(egui::Key::ArrowLeft)) {
                lb.slot = (slot + total - 1) % total;
            } else if ctx.input(|i| i.key_pressed(egui::Key::ArrowRight)) {
                lb.slot = (slot + 1) % total;
            }
        }

        let screen = ctx.content_rect();
        egui::Area::new(egui::Id::new("portrait_lightbox_backdrop"))
            .order(egui::Order::Middle)
            .fixed_pos(screen.min)
            .show(ctx, |ui| {
                let (rect, resp) = ui.allocate_exact_size(screen.size(), egui::Sense::click());
                ui.painter().rect_filled(
                    rect,
                    0.0,
                    Color32::from_rgba_unmultiplied(6, 10, 14, 185),
                );
                if resp.clicked() {
                    close_now = true;
                }
            });

        let max_w = (screen.width() * 0.78).clamp(360.0, 960.0);
        let max_h = (screen.height() * 0.65).clamp(240.0, 540.0);

        egui::Window::new("portrait_lightbox_win")
            .title_bar(false)
            .collapsible(false)
            .resizable(false)
            .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
            .order(egui::Order::Foreground)
            .frame(
                Frame::new()
                    .fill(SURFACE)
                    .stroke(Stroke::new(1.2_f32, BORDER))
                    .corner_radius(14.0)
                    .inner_margin(Margin::same(16)),
            )
            .show(ctx, |ui| {
                right_aligned_row(
                    ui,
                    |ui| {
                        ui.horizontal(|ui| {
                            ui.label(heading(&vi_name, 18.0));
                            if !zh_name.is_empty() && zh_name != vi_name {
                                ui.label(muted(&zh_name, 14.0));
                            }
                            if !faction.trim().is_empty() {
                                pill_badge(ui, &faction, faction_color(&faction));
                            }
                        });
                    },
                    |ui| {
                        if icon_button(ui, Icon::Close, "Đóng (Esc)", false, false, true) {
                            close_now = true;
                        }
                    },
                );

                ui.add_space(10.0);

                let pending_full = full_path
                    .as_deref()
                    .is_some_and(|p| self.portraits.is_full_pending(p));
                let loaded = full_path
                    .as_deref()
                    .and_then(|p| self.portraits.get_or_create_full(ctx, p))
                    .map(|(tex, dims)| (tex.id(), dims));

                ui.vertical_centered(|ui| {
                    Frame::new()
                        .fill(BACKDROP)
                        .stroke(Stroke::new(1.0_f32, BORDER))
                        .corner_radius(10.0)
                        .inner_margin(Margin::same(6))
                        .show(ui, |ui| {
                            if let Some((tex_id, [iw, ih])) = loaded {
                                let scale = (max_w / (iw.max(1) as f32))
                                    .min(max_h / (ih.max(1) as f32))
                                    .min(1.5);
                                let disp = Vec2::new(iw as f32 * scale, ih as f32 * scale);
                                ui.add(egui::Image::new((tex_id, disp)).corner_radius(8.0));
                            } else if pending_full
                                || full_path
                                    .as_deref()
                                    .is_some_and(|p| self.portraits.is_full_pending(p))
                            {
                                ui.allocate_ui(Vec2::new(480.0, 270.0), |ui| {
                                    ui.centered_and_justified(|ui| {
                                        ui.vertical_centered(|ui| {
                                            ui.add_space(95.0);
                                            let (r, _) = ui.allocate_exact_size(
                                                Vec2::splat(36.0),
                                                egui::Sense::hover(),
                                            );
                                            draw_loading_spinner(ui, r.center(), 32.0, AMBER);
                                            ui.add_space(10.0);
                                            ui.label(muted("Đang tải ảnh gốc...", 14.0));
                                        });
                                    });
                                });
                            } else {
                                ui.allocate_ui(Vec2::new(480.0, 270.0), |ui| {
                                    ui.centered_and_justified(|ui| {
                                        ui.label(muted(
                                            "Không tìm thấy tệp ảnh gốc trên đĩa.",
                                            14.0,
                                        ));
                                    });
                                });
                            }
                        });
                });

                ui.add_space(10.0);

                let total_sec = portrait.timestamp_ms / 1000;
                let mins = total_sec / 60;
                let secs = total_sec % 60;
                let mut meta = format!(
                    "Tập: {}  •  Mốc: {:02}:{:02}  •  Nguồn: {}",
                    if portrait.episode_id.trim().is_empty() {
                        "—"
                    } else {
                        &portrait.episode_id
                    },
                    mins,
                    secs,
                    if portrait.source.trim().is_empty() {
                        "vision"
                    } else {
                        &portrait.source
                    },
                );
                if total > 1 {
                    meta.push_str(&format!("  •  Ảnh {}/{}", slot + 1, total));
                }

                right_aligned_row(
                    ui,
                    |ui| {
                        ui.label(muted(&meta, 12.5));
                    },
                    |ui| {
                        ui.horizontal(|ui| {
                            if action_button(ui, Icon::Back, "Đóng", false, true) {
                                close_now = true;
                            }
                            if icon_button(
                                ui,
                                Icon::Trash,
                                "Xóa ảnh sai (gỡ khỏi hồ sơ nhân vật)",
                                false,
                                true,
                                true,
                            ) {
                                remove_current = true;
                            }
                            if total > 1 {
                                if icon_button(ui, Icon::Arrow, "Ảnh sau", false, false, true) {
                                    lb.slot = (slot + 1) % total;
                                }
                                if icon_button(ui, Icon::Back, "Ảnh trước", false, false, true)
                                {
                                    lb.slot = (slot + total - 1) % total;
                                }
                            }
                        });
                    },
                );
            });

        if remove_current {
            if let Some(bible) = &mut self.active_bible
                && let Some(ch) = bible.characters.iter_mut().find(|c| c.id == lb.char_id)
                && slot < ch.portraits.len()
            {
                ch.portraits.remove(slot);
                let remaining = ch.portraits.len();
                self.bible_dirty = true;
                self.save_active_bible();
                self.push_toast("Đã gỡ ảnh khỏi hồ sơ nhân vật.", MUTED);
                if remaining == 0 {
                    self.portrait_lightbox = None;
                } else {
                    lb.slot = slot % remaining;
                    self.char_portrait_slot.insert(lb.char_id.clone(), lb.slot);
                    self.portrait_lightbox = Some(lb);
                }
            }
            return;
        }

        self.portrait_lightbox = if close_now { None } else { Some(lb) };
    }
}

fn project_settings_changed(saved: &Project, draft: &Project) -> bool {
    saved.name != draft.name.trim()
        || saved.genre != draft.genre
        || saved.update_policy != draft.update_policy
        || saved.use_subtitles != draft.use_subtitles
        || saved.use_vision_refs != draft.use_vision_refs
}
