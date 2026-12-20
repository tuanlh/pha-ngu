use std::time::{Duration, Instant};

use eframe::egui::{
    self, Align, Color32, Frame, Layout, Margin, Pos2, RichText, ScrollArea, Stroke, StrokeKind,
    Ui, Vec2,
};
use thuyet_minh::project::{
    AddressTerms, Hierarchy, PendingConflict, Project, ProjectBible, ProjectCharacter,
    ProjectGlossary, ProjectHomophoneFix, ProjectRelationship, ProjectUpdatePolicy,
    detect_hierarchy_inversion,
};
use thuyet_minh::{Status, TranslationProfile};

use super::graph::{GraphLayout, GraphSelection, show_relationship_graph};
use super::theme::{
    ALERT, AMBER, AMBER_HOVER, BACKDROP, BORDER, CYAN, GOOD, Icon, MUTED, SUCCESS, SURFACE,
    SURFACE_ALT, TEXT, action_button, compact_kpi, draw_icon, draw_loading_spinner, faction_color,
    heading, icon_button, muted, pill_badge, right_aligned_row, slim_banner, stat_chip,
    truncate_chars,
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

    pub(super) fn save_active_bible(&mut self) {
        if let (Some(proj), Some(bible)) = (&self.active_project, &mut self.active_bible) {
            let expected = bible.advance_revision();
            if !self.worker.send(Request::SaveProjectBible {
                expected: expected.clone(),
                project_id: proj.id.clone(),
                bible: bible.clone(),
            }) {
                bible.revision = expected;
                self.bible_dirty = true;
                self.error = Some("Không gửi được yêu cầu lưu Project Bible.".into());
            } else {
                self.bible_dirty = false;
            }
        }
    }

    pub(super) fn show_hub_page(&mut self, ui: &mut Ui) {
        right_aligned_row(
            ui,
            |ui| {
                ui.horizontal(|ui| {
                    ui.label(heading("Phá Ngữ", 28.0));
                    pill_badge(ui, "Project", AMBER);
                    ui.label(muted("• Quản lý phim & trí nhớ nhân vật theo Project", 13.5));
                });
            },
            |ui| {
                ui.horizontal(|ui| {
                    if action_button(ui, Icon::Plus, "Project mới", true, self.ready) {
                        self.create_modal = Some(CreateProjectModal {
                            name: String::new(),
                            genre: TranslationProfile::Auto,
                            use_subtitles: true,
                            use_vision_refs: true,
                            notes: String::new(),
                        });
                    }
                    if action_button(ui, Icon::Clock, "Lịch sử", false, self.ready) {
                        self.open_history();
                    }
                    if action_button(ui, Icon::Film, "Phim lẻ", false, self.ready) {
                        self.page = Page::Select;
                    }
                });
            },
        );

        ui.add_space(10.0);
        slim_banner(
            ui,
            Icon::Sparkles,
            CYAN,
            "1 Project = 1 bộ phim — Các video cùng Project phải thuộc cùng một phim để dùng chung nhân vật & xưng hô.",
            "Nhờ dùng chung hồ sơ nhân vật, ảnh chân dung Vision và sơ đồ xưng hô, ngay cả một tập ngắn cũng sẽ được dịch mượt mà và đúng vai vế.",
        );

        ui.add_space(12.0);
        ui.horizontal(|ui| {
            let (rect, _) = ui.allocate_exact_size(Vec2::splat(18.0), egui::Sense::hover());
            draw_icon(ui, Icon::Search, rect.center(), 15.0, MUTED);
            ui.add(
                egui::TextEdit::singleline(&mut self.hub_search)
                    .hint_text("Tìm tên bộ phim...")
                    .desired_width(260.0),
            );
            ui.add_space(10.0);
            ui.label(muted("Thể loại:", 13.0));
            if ui
                .selectable_label(self.hub_genre_filter.is_none(), "Tất cả")
                .clicked()
            {
                self.hub_genre_filter = None;
            }
            for g in TranslationProfile::ALL {
                if g == TranslationProfile::Auto {
                    continue;
                }
                if ui
                    .selectable_label(self.hub_genre_filter == Some(g), g.label())
                    .clicked()
                {
                    self.hub_genre_filter = Some(g);
                }
            }
        });

        ui.add_space(12.0);
        let projects = match &self.projects {
            None => {
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label(muted("Đang tải danh sách Project…", 14.0));
                });
                return;
            }
            Some(Err(err)) => {
                ui.label(RichText::new(err).size(14.0).color(ALERT));
                return;
            }
            Some(Ok(list)) => list.clone(),
        };

        if projects.is_empty() {
            slim_banner(
                ui,
                Icon::Folder,
                AMBER,
                "Chưa có Project nào. Bấm '+ Project mới' ở góc trên để tạo bộ phim đầu tiên.",
                "Mỗi Project tương ứng một bộ phim/series.",
            );
            return;
        }

        let q = self.hub_search.trim().to_lowercase();
        let mut open_id: Option<String> = None;
        ScrollArea::vertical().show(ui, |ui| {
            for (idx, sum) in projects.iter().enumerate() {
                if let Some(gf) = self.hub_genre_filter
                    && sum.project.genre != gf
                {
                    continue;
                }
                if !q.is_empty() && !sum.project.name.to_lowercase().contains(&q) {
                    continue;
                }
                Frame::new()
                    .fill(SURFACE)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .corner_radius(12.0)
                    .inner_margin(Margin::symmetric(18, 14))
                    .show(ui, |ui| {
                        ui.set_min_width(ui.available_width());
                        right_aligned_row(
                            ui,
                            |ui| {
                                ui.horizontal(|ui| {
                                    let (mrect, _) = ui.allocate_exact_size(
                                        Vec2::new(48.0, 48.0),
                                        egui::Sense::hover(),
                                    );
                                    ui.painter().rect_filled(mrect, 10.0, SURFACE_ALT);
                                    ui.painter().rect_stroke(
                                        mrect,
                                        10.0,
                                        Stroke::new(1.2_f32, AMBER),
                                        egui::StrokeKind::Middle,
                                    );
                                    let initials: String = sum
                                        .project
                                        .name
                                        .split_whitespace()
                                        .filter_map(|w| w.chars().next())
                                        .take(2)
                                        .collect();
                                    ui.painter().text(
                                        mrect.center(),
                                        egui::Align2::CENTER_CENTER,
                                        initials.to_uppercase(),
                                        egui::FontId::proportional(18.0),
                                        AMBER,
                                    );
                                    ui.add_space(8.0);
                                    ui.vertical(|ui| {
                                        ui.horizontal(|ui| {
                                            ui.label(heading(&sum.project.name, 18.0));
                                            pill_badge(ui, sum.project.genre.label(), CYAN);
                                            stat_chip(
                                                ui,
                                                Icon::Film,
                                                &sum.episode_count.to_string(),
                                                "Số tập / đoạn video",
                                                MUTED,
                                            );
                                            stat_chip(
                                                ui,
                                                Icon::Users,
                                                &sum.character_count.to_string(),
                                                "Nhân vật đã lưu",
                                                CYAN,
                                            );
                                            stat_chip(
                                                ui,
                                                Icon::Graph,
                                                &sum.relationship_count.to_string(),
                                                "Quan hệ xưng hô",
                                                GOOD,
                                            );
                                            if sum.conflict_count > 0 {
                                                stat_chip(
                                                    ui,
                                                    Icon::Warning,
                                                    &sum.conflict_count.to_string(),
                                                    "Xung đột chờ duyệt",
                                                    ALERT,
                                                );
                                            }
                                        });
                                        if !sum.rolling_summary.trim().is_empty() {
                                            ui.label(muted(
                                                &truncate_chars(&sum.rolling_summary, 115),
                                                12.5,
                                            ));
                                        }
                                    });
                                });
                            },
                            |ui| {
                                if action_button(ui, Icon::Folder, "Mở", idx == 0, self.ready) {
                                    open_id = Some(sum.project.id.clone());
                                }
                            },
                        );
                    });
                ui.add_space(8.0);
            }
        });

        if let Some(pid) = open_id {
            let _ = self.worker.send(Request::OpenProject(pid));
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

        egui::SidePanel::left("project_sidebar")
            .resizable(false)
            .exact_width(238.0)
            .frame(
                Frame::new()
                    .fill(SURFACE)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .inner_margin(Margin::symmetric(12, 14)),
            )
            .show(ctx, |ui| {
                ui.set_width(214.0);
                if action_button(ui, Icon::Back, "Dự án", false, true) {
                    if self.bible_dirty {
                        self.save_active_bible();
                    }
                    self.page = Page::Hub;
                }
                ui.add_space(10.0);
                Frame::new()
                    .fill(SURFACE_ALT)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .corner_radius(10.0)
                    .inner_margin(Margin::symmetric(10, 9))
                    .show(ui, |ui| {
                        ui.set_width(192.0);
                        ui.label(heading(&proj.name, 15.0));
                        ui.add_space(4.0);
                        pill_badge(ui, proj.genre.label(), CYAN);
                    });

                ui.add_space(14.0);
                let conf_count = bible.pending_conflicts.len();
                let nav_items = [
                    (WorkspaceTab::Episodes, Icon::Film, "Tập phim", Some(ep_count), false),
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
                        if conf_count > 0 { Some(conf_count) } else { None },
                        conf_count > 0,
                    ),
                    (WorkspaceTab::Settings, Icon::Settings, "Cài đặt", None, false),
                ];

                for (tab, icon, label, badge_num, is_alert) in nav_items {
                    let active = self.workspace_tab == tab;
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
                            ui.set_width(192.0);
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
                                            RichText::new(label)
                                                .size(14.0)
                                                .color(if active { TEXT } else { MUTED }),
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
                    if resp.clicked() {
                        if self.bible_dirty {
                            self.save_active_bible();
                        }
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
                self.show_workspace_top_bar(ui, &proj, &bible);
                ui.add_space(10.0);
                match self.workspace_tab {
                    WorkspaceTab::Episodes => self.show_episodes_tab(ui, &proj, &bible),
                    WorkspaceTab::Characters => self.show_characters_tab(ui),
                    WorkspaceTab::Graph => self.show_graph_tab(ui),
                    WorkspaceTab::Bible => self.show_bible_tab(ui),
                    WorkspaceTab::Settings => self.show_settings_tab(ui),
                }
            });
    }

    fn show_workspace_top_bar(&mut self, ui: &mut Ui, proj: &Project, bible: &ProjectBible) {
        let tab_name = match self.workspace_tab {
            WorkspaceTab::Episodes => "Tập phim",
            WorkspaceTab::Characters => "Nhân vật & Ảnh",
            WorkspaceTab::Graph => "Sơ đồ quan hệ",
            WorkspaceTab::Bible => "Film Bible",
            WorkspaceTab::Settings => "Cài đặt",
        };
        right_aligned_row(
            ui,
            |ui| {
                ui.horizontal(|ui| {
                    ui.label(muted(&proj.name, 14.0));
                    ui.label(muted("/", 14.0));
                    ui.label(heading(tab_name, 18.0));
                });
            },
            |ui| {
                ui.horizontal(|ui| {
                    if self.bible_dirty
                        && action_button(ui, Icon::Check, "Lưu Bible", true, true)
                    {
                        self.save_active_bible();
                        self.push_toast("Đã lưu thay đổi Project Bible.", SUCCESS);
                    }
                    stat_chip(
                        ui,
                        Icon::Users,
                        &bible.characters.len().to_string(),
                        "Nhân vật sẵn sàng tiêm vào tập mới",
                        CYAN,
                    );
                    stat_chip(
                        ui,
                        Icon::Graph,
                        &bible.relationships.len().to_string(),
                        "Cặp xưng hô",
                        GOOD,
                    );
                    if proj.use_vision_refs {
                        stat_chip(
                            ui,
                            Icon::Eye,
                            "Vision",
                            "Bật nhận diện người nói bằng ảnh chân dung Project",
                            AMBER,
                        );
                    }
                    if proj.use_subtitles {
                        stat_chip(ui, Icon::Subtitles, "OCR", "Ưu tiên đọc phụ đề", MUTED);
                    }
                });
            },
        );
        if let Some((msg, color, _)) = &self.toast {
            ui.add_space(6.0);
            slim_banner(ui, Icon::Check, *color, msg, msg);
        }
    }

    fn show_episodes_tab(&mut self, ui: &mut Ui, proj: &Project, bible: &ProjectBible) {
        let completed = self
            .active_project_jobs
            .iter()
            .filter(|j| j.status == Status::Complete)
            .count();
        let total = self.active_project_jobs.len();

        ui.horizontal_top(|ui| {
            ui.spacing_mut().item_spacing.x = 10.0;
            compact_kpi(ui, Icon::Film, &format!("{completed}/{total}"), "Tập phim", AMBER);
            compact_kpi(
                ui,
                Icon::Users,
                &bible.characters.len().to_string(),
                "Nhân vật",
                CYAN,
            );
            compact_kpi(
                ui,
                Icon::Graph,
                &bible.relationships.len().to_string(),
                "Xưng hô",
                GOOD,
            );
            compact_kpi(
                ui,
                Icon::Warning,
                &bible.pending_conflicts.len().to_string(),
                "Xung đột",
                if bible.pending_conflicts.is_empty() {
                    SUCCESS
                } else {
                    ALERT
                },
            );
        });

        ui.add_space(12.0);
        let src_snapshot = self.source.clone();
        let enabled = self.ready && !self.browsing && !self.working;
        let mut do_browse = false;
        let mut clear_source = false;
        let mut start_path: Option<std::path::PathBuf> = None;

        if let Some(src) = &src_snapshot {
            ui.ctx().request_repaint_after(Duration::from_millis(50));
            let t = ui.ctx().input(|i| i.time);
            let pulse = (t * 2.6).sin() as f32 * 0.5 + 0.5;
            let fill = Color32::from_rgb(
                (38.0 + pulse * 10.0) as u8,
                (39.0 + pulse * 8.0) as u8,
                (34.0 + pulse * 2.0) as u8,
            );
            let border_color = Color32::from_rgb(
                (AMBER.r() as f32 + (AMBER_HOVER.r() - AMBER.r()) as f32 * pulse) as u8,
                (AMBER.g() as f32 + (AMBER_HOVER.g() - AMBER.g()) as f32 * pulse) as u8,
                (AMBER.b() as f32 + (AMBER_HOVER.b() - AMBER.b()) as f32 * pulse) as u8,
            );
            let card_resp = Frame::new()
                .fill(fill)
                .stroke(Stroke::new(2.0_f32, border_color))
                .corner_radius(14.0)
                .inner_margin(Margin::symmetric(20, 18))
                .show(ui, |ui| {
                    ui.set_min_width(ui.available_width());
                    right_aligned_row(
                        ui,
                        |ui| {
                            let left_max = (ui.available_width() - 390.0).max(240.0);
                            ui.vertical(|ui| {
                                ui.set_max_width(left_max);
                                ui.spacing_mut().item_spacing.y = 6.0;
                                ui.horizontal_wrapped(|ui| {
                                    stat_chip(
                                        ui,
                                        Icon::Sparkles,
                                        "Đã chọn video — sẵn sàng thuyết minh",
                                        "Video đã sẵn sàng để bắt đầu thuyết minh ngay",
                                        AMBER_HOVER,
                                    );
                                    stat_chip(
                                        ui,
                                        Icon::Users,
                                        &bible.characters.len().to_string(),
                                        "Nhân vật sẽ được tiêm sẵn",
                                        CYAN,
                                    );
                                    stat_chip(
                                        ui,
                                        Icon::Graph,
                                        &bible.relationships.len().to_string(),
                                        "Quan hệ xưng hô sẽ được tiêm sẵn",
                                        GOOD,
                                    );
                                });
                                let full_name = name(src);
                                let display_name = truncate_chars(&full_name, 72);
                                ui.label(heading(&display_name, 17.5).color(TEXT))
                                    .on_hover_text(normal_windows_path(src).display().to_string());
                                ui.label(
                                    RichText::new(
                                        "Bước tiếp theo: Bấm \"Bắt đầu thuyết minh\" để chạy bằng hồ sơ Project.",
                                    )
                                    .size(13.0)
                                    .color(AMBER),
                                );
                            });
                        },
                        |ui| {
                            ui.horizontal(|ui| {
                                ui.spacing_mut().item_spacing.x = 8.0;
                                if icon_button(
                                    ui,
                                    Icon::Close,
                                    "Bỏ chọn video",
                                    false,
                                    false,
                                    enabled,
                                ) {
                                    clear_source = true;
                                }
                                if action_button(ui, Icon::Browse, "Đổi video", false, enabled) {
                                    do_browse = true;
                                }
                                if action_button(
                                    ui,
                                    Icon::Arrow,
                                    "Bắt đầu thuyết minh",
                                    true,
                                    enabled,
                                ) {
                                    start_path = Some(src.clone());
                                }
                            });
                        },
                    );
                });

            let rect = card_resp.response.rect;
            let painter = ui.painter();
            let glow_alpha_outer = (22.0 + pulse * 24.0) as u8;
            let glow_alpha_inner = (48.0 + pulse * 42.0) as u8;
            painter.rect_stroke(
                rect.expand(4.0),
                17.0,
                Stroke::new(
                    3.0_f32,
                    Color32::from_rgba_unmultiplied(
                        AMBER_HOVER.r(),
                        AMBER_HOVER.g(),
                        AMBER_HOVER.b(),
                        glow_alpha_outer,
                    ),
                ),
                StrokeKind::Outside,
            );
            painter.rect_stroke(
                rect.expand(1.5),
                15.0,
                Stroke::new(
                    1.5_f32,
                    Color32::from_rgba_unmultiplied(
                        AMBER_HOVER.r(),
                        AMBER_HOVER.g(),
                        AMBER_HOVER.b(),
                        glow_alpha_inner,
                    ),
                ),
                StrokeKind::Outside,
            );
            // Animated sweeping golden highlight segment along the top border edge
            let sweep = ((t * 0.45).fract()) as f32;
            let bar_w = rect.width() * 0.24;
            let left = (rect.left() + 14.0).max(rect.left() + sweep * rect.width() - bar_w * 0.5);
            let right = (rect.right() - 14.0).min(rect.left() + sweep * rect.width() + bar_w * 0.5);
            if right > left {
                let sweep_alpha = (110.0 + pulse * 95.0) as u8;
                painter.line_segment(
                    [Pos2::new(left, rect.top() + 0.5), Pos2::new(right, rect.top() + 0.5)],
                    Stroke::new(
                        2.5_f32,
                        Color32::from_rgba_unmultiplied(255, 236, 179, sweep_alpha),
                    ),
                );
            }
            // Subtle twinkling 4-point sparkles on the card border
            let sparkles = [
                (Pos2::new(rect.left() + 24.0, rect.top()), 0.0_f64, 7.0_f32),
                (Pos2::new(rect.right() - 28.0, rect.top()), 1.4, 8.5),
                (Pos2::new(rect.right() - 24.0, rect.bottom()), 2.7, 6.5),
                (Pos2::new(rect.left() + 36.0, rect.bottom()), 4.1, 6.0),
            ];
            for (pos, phase, max_r) in sparkles {
                let s = ((t * 3.1 + phase).sin() as f32 * 0.5 + 0.5).powf(2.0);
                let r = max_r * (0.45 + 0.55 * s);
                let a = (70.0 + 185.0 * s) as u8;
                let col = Color32::from_rgba_unmultiplied(255, 232, 163, a);
                let stroke = Stroke::new(1.5_f32, col);
                painter.line_segment(
                    [Pos2::new(pos.x - r, pos.y), Pos2::new(pos.x + r, pos.y)],
                    stroke,
                );
                painter.line_segment(
                    [Pos2::new(pos.x, pos.y - r), Pos2::new(pos.x, pos.y + r)],
                    stroke,
                );
                painter.circle_filled(pos, 1.4 + s * 1.2, col);
            }
        } else {
            Frame::new()
                .fill(SURFACE)
                .stroke(Stroke::new(1.0_f32, BORDER))
                .corner_radius(12.0)
                .inner_margin(Margin::symmetric(16, 12))
                .show(ui, |ui| {
                    ui.set_min_width(ui.available_width());
                    right_aligned_row(
                        ui,
                        |ui| {
                            ui.vertical(|ui| {
                                ui.horizontal(|ui| {
                                    ui.label(heading("Thêm tập / trích đoạn vào Project", 15.5));
                                    stat_chip(
                                        ui,
                                        Icon::Users,
                                        &bible.characters.len().to_string(),
                                        "Nhân vật sẽ được tiêm sẵn",
                                        CYAN,
                                    );
                                    stat_chip(
                                        ui,
                                        Icon::Graph,
                                        &bible.relationships.len().to_string(),
                                        "Quan hệ xưng hô sẽ được tiêm sẵn",
                                        GOOD,
                                    );
                                });
                                ui.label(muted("Thả hoặc chọn tệp MP4 cùng bộ phim.", 12.5));
                            });
                        },
                        |ui| {
                            if action_button(ui, Icon::Browse, "Chọn video", true, enabled) {
                                do_browse = true;
                            }
                        },
                    );
                });
        }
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
                translation_profile: proj.genre,
            });
        }

        ui.add_space(10.0);
        let jobs = self.active_project_jobs.clone();
        let mut resume_id: Option<String> = None;
        let mut open_path: Option<std::path::PathBuf> = None;

        ScrollArea::vertical().show(ui, |ui| {
            if jobs.is_empty() {
                slim_banner(
                    ui,
                    Icon::Film,
                    MUTED,
                    "Chưa có tập video nào trong Project này. Chọn video MP4 ở trên để bắt đầu.",
                    "Mỗi tập chạy xong sẽ tự cập nhật nhân vật và xưng hô vào Project Bible.",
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
                                    ui.horizontal(|ui| {
                                        ui.label(heading(&name(&job.source), 15.0));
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
                                    ui.label(muted(&job.message, 12.5));
                                });
                            },
                            |ui| {
                                ui.horizontal(|ui| {
                                    if job.status == Status::Complete {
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
                                        resume_id = Some(job.id.clone());
                                    }
                                });
                            },
                        );
                    });
                ui.add_space(6.0);
            }
        });

        if let Some(id) = resume_id {
            self.begin(Request::Resume(id));
        }
        if let Some(path) = open_path {
            self.open_result(ui.ctx(), &path);
        }
    }

    fn show_characters_tab(&mut self, ui: &mut Ui) {
        let Some(bible) = &self.active_bible else {
            return;
        };
        let mut factions = vec!["Tất cả".to_string()];
        for ch in &bible.characters {
            let f = if ch.faction.trim().is_empty() {
                "Trung lập"
            } else {
                ch.faction.as_str()
            };
            if !factions.iter().any(|x| x == f) {
                factions.push(f.to_string());
            }
        }
        let lock_only = self.char_lock_only;
        let mut toggle_lock_only = false;
        let mut open_add_char = false;

        right_aligned_row(
            ui,
            |ui| {
                ui.horizontal(|ui| {
                    let (rect, _) = ui.allocate_exact_size(Vec2::splat(18.0), egui::Sense::hover());
                    draw_icon(ui, Icon::Search, rect.center(), 15.0, MUTED);
                    ui.add(
                        egui::TextEdit::singleline(&mut self.char_search)
                            .hint_text("Tìm nhân vật...")
                            .desired_width(210.0),
                    );
                    egui::ComboBox::from_id_salt("char_faction_cb")
                        .selected_text(&self.char_faction_filter)
                        .show_ui(ui, |ui| {
                            for f in &factions {
                                ui.selectable_value(&mut self.char_faction_filter, f.clone(), f);
                            }
                        });
                    if icon_button(
                        ui,
                        Icon::Lock,
                        "Lọc nhân vật đã khóa hồ sơ",
                        lock_only,
                        false,
                        true,
                    ) {
                        toggle_lock_only = true;
                    }
                });
            },
            |ui| {
                if action_button(ui, Icon::Plus, "Thêm", true, true) {
                    open_add_char = true;
                }
            },
        );
        if toggle_lock_only {
            self.char_lock_only = !self.char_lock_only;
        }
        if open_add_char {
            self.add_char_modal = Some(AddCharModal {
                vi: String::new(),
                zh: String::new(),
                gender: "male".into(),
                faction: "Trung lập".into(),
                tier: String::new(),
                role: String::new(),
            });
        }

        ui.add_space(10.0);
        let avail_w = ui.available_width();
        let inspector_w = 350.0;
        let list_w = (avail_w - inspector_w - 14.0).max(300.0);

        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(
                Vec2::new(list_w, ui.available_height()),
                Layout::top_down(Align::Min),
                |ui| {
                    ScrollArea::vertical().id_salt("char_list_scroll").show(ui, |ui| {
                        let q = self.char_search.trim().to_lowercase();
                        let faction_f = self.char_faction_filter.clone();
                        let chars = self
                            .active_bible
                            .as_ref()
                            .map(|b| b.characters.clone())
                            .unwrap_or_default();

                        if chars.is_empty() {
                            slim_banner(
                                ui,
                                Icon::Users,
                                MUTED,
                                "Chưa có nhân vật nào. Chạy thuyết minh tập đầu hoặc bấm '+ Thêm'.",
                                "Hệ thống sẽ tự động trích xuất nhân vật sau mỗi tập.",
                            );
                            return;
                        }

                        for ch in chars {
                            let ch_faction = if ch.faction.trim().is_empty() {
                                "Trung lập"
                            } else {
                                ch.faction.as_str()
                            };
                            if faction_f != "Tất cả" && ch_faction != faction_f {
                                continue;
                            }
                            if self.char_lock_only && !ch.locked {
                                continue;
                            }
                            if !q.is_empty()
                                && !ch.vi.to_lowercase().contains(&q)
                                && !ch.zh.contains(&q)
                                && !ch.aliases.iter().any(|a| a.to_lowercase().contains(&q))
                            {
                                continue;
                            }
                            let selected = self.selected_char_id.as_deref() == Some(&ch.id);
                            let f_col = faction_color(ch_faction);
                            let resp = Frame::new()
                                .fill(if selected { SURFACE_ALT } else { SURFACE })
                                .stroke(Stroke::new(
                                    if selected { 1.6_f32 } else { 1.0_f32 },
                                    if selected { AMBER } else { BORDER },
                                ))
                                .corner_radius(10.0)
                                .inner_margin(Margin::symmetric(12, 10))
                                .show(ui, |ui| {
                                    ui.set_min_width(ui.available_width());
                                    ui.horizontal(|ui| {
                                        let slot = self
                                            .char_portrait_slot
                                            .get(&ch.id)
                                            .copied()
                                            .unwrap_or(0);
                                        let img_path = self.active_project_dir.as_deref().and_then(|dir| {
                                            ch.portraits
                                                .get(slot % ch.portraits.len().max(1))
                                                .map(|p| dir.join(&p.path))
                                        });
                                        let tex = self.portraits.get_or_create(
                                            ui.ctx(),
                                            &ch.id,
                                            img_path.as_deref(),
                                            ch_faction,
                                            ch.gender == "female",
                                        );
                                        let mut img_resp = ui.add(
                                            egui::Image::new((tex.id(), Vec2::splat(52.0)))
                                                .corner_radius(8.0)
                                                .sense(egui::Sense::click()),
                                        );
                                        if !ch.portraits.is_empty() {
                                            img_resp = img_resp
                                                .on_hover_text("Bấm để phóng to ảnh")
                                                .on_hover_cursor(egui::CursorIcon::PointingHand);
                                            if img_resp.clicked() {
                                                self.selected_char_id = Some(ch.id.clone());
                                                self.portrait_lightbox = Some(PortraitLightbox {
                                                    char_id: ch.id.clone(),
                                                    slot,
                                                });
                                            }
                                        }
                                        ui.add_space(6.0);
                                        ui.vertical(|ui| {
                                            ui.horizontal(|ui| {
                                                let title = if ch.vi.trim().is_empty() {
                                                    &ch.zh
                                                } else {
                                                    &ch.vi
                                                };
                                                ui.label(heading(title, 15.5));
                                                ui.label(muted(&ch.zh, 13.5));
                                                let (grect, _) = ui.allocate_exact_size(
                                                    Vec2::splat(14.0),
                                                    egui::Sense::hover(),
                                                );
                                                let (g_icon, g_col) = if ch.gender == "female" {
                                                    (Icon::Female, ALERT)
                                                } else {
                                                    (Icon::Male, CYAN)
                                                };
                                                draw_icon(ui, g_icon, grect.center(), 13.0, g_col);
                                                pill_badge(ui, ch_faction, f_col);
                                                if ch.locked {
                                                    let (lrect, lresp) = ui.allocate_exact_size(
                                                        Vec2::splat(15.0),
                                                        egui::Sense::hover(),
                                                    );
                                                    draw_icon(
                                                        ui,
                                                        Icon::Lock,
                                                        lrect.center(),
                                                        13.0,
                                                        AMBER,
                                                    );
                                                    lresp.on_hover_text("Hồ sơ đã khóa");
                                                }
                                            });
                                            let sub = [ch.tier.as_str(), ch.role.as_str()]
                                                .into_iter()
                                                .filter(|s| !s.trim().is_empty())
                                                .collect::<Vec<_>>()
                                                .join(" • ");
                                            if !sub.is_empty() {
                                                ui.label(muted(&sub, 12.5));
                                            }
                                            if !ch.aliases.is_empty() {
                                                ui.label(
                                                    RichText::new(ch.aliases.join(", "))
                                                        .size(12.0)
                                                        .color(GOOD),
                                                );
                                            }
                                        });
                                    });
                                })
                                .response
                                .interact(egui::Sense::click());
                            if resp.clicked() {
                                self.selected_char_id = Some(ch.id.clone());
                            }
                            ui.add_space(6.0);
                        }
                    });
                },
            );

            ui.add_space(10.0);
            ui.allocate_ui_with_layout(
                Vec2::new(inspector_w, ui.available_height()),
                Layout::top_down(Align::Min),
                |ui| self.show_character_inspector(ui),
            );
        });
    }

    fn show_character_inspector(&mut self, ui: &mut Ui) {
        Frame::new()
            .fill(SURFACE)
            .stroke(Stroke::new(1.0_f32, BORDER))
            .corner_radius(12.0)
            .inner_margin(Margin::symmetric(14, 14))
            .show(ui, |ui| {
                ui.set_min_size(Vec2::new(ui.available_width(), ui.available_height()));
                let Some(selected_id) = self.selected_char_id.clone() else {
                    ui.label(muted("Chọn nhân vật để xem và chỉnh sửa.", 13.5));
                    return;
                };
                let rels: Vec<(String, String, String)> = self
                    .active_bible
                    .as_ref()
                    .map(|b| {
                        b.relationships
                            .iter()
                            .filter(|r| r.char_a_id == selected_id || r.char_b_id == selected_id)
                            .map(|r| {
                                let other_id = if r.char_a_id == selected_id {
                                    &r.char_b_id
                                } else {
                                    &r.char_a_id
                                };
                                (
                                    r.id.clone(),
                                    b.character_name(other_id),
                                    r.relation_type.clone(),
                                )
                            })
                            .collect()
                    })
                    .unwrap_or_default();

                let mut jump_to_rel: Option<String> = None;
                let mut open_lightbox: Option<PortraitLightbox> = None;
                let mut changed = false;

                ScrollArea::vertical().id_salt("char_inspector_scroll").show(ui, |ui| {
                    let portraits = &mut self.portraits;
                    let new_alias_input = &mut self.new_alias_input;
                    let proj_dir = self.active_project_dir.clone();
                    let portrait_slots = &mut self.char_portrait_slot;
                    let Some(bible) = &mut self.active_bible else {
                        return;
                    };
                    let Some(ch) = bible
                        .characters
                        .iter_mut()
                        .find(|c| c.id == selected_id)
                    else {
                        return;
                    };

                    let slot = portrait_slots.get(&ch.id).copied().unwrap_or(0);
                    let img_path = proj_dir.as_deref().and_then(|dir| {
                        ch.portraits
                            .get(slot % ch.portraits.len().max(1))
                            .map(|p| dir.join(&p.path))
                    });
                    let tex_id = portraits
                        .get_or_create(
                            ui.ctx(),
                            &ch.id,
                            img_path.as_deref(),
                            &ch.faction,
                            ch.gender == "female",
                        )
                        .id();
                    ui.horizontal(|ui| {
                        let mut img_resp = ui.add(
                            egui::Image::new((tex_id, Vec2::splat(68.0)))
                                .corner_radius(10.0)
                                .sense(egui::Sense::click()),
                        );
                        if !ch.portraits.is_empty() {
                            img_resp = img_resp
                                .on_hover_text("Bấm để phóng to ảnh chân dung")
                                .on_hover_cursor(egui::CursorIcon::PointingHand);
                            if img_resp.clicked() {
                                open_lightbox = Some(PortraitLightbox {
                                    char_id: ch.id.clone(),
                                    slot,
                                });
                            }
                        }
                        ui.vertical(|ui| {
                            ui.label(heading(
                                if ch.vi.trim().is_empty() { &ch.zh } else { &ch.vi },
                                17.0,
                            ));
                            ui.label(muted(&ch.zh, 12.0));
                            ui.horizontal(|ui| {
                                if icon_button(
                                    ui,
                                    if ch.locked { Icon::Lock } else { Icon::Unlock },
                                    if ch.locked {
                                        "Đã khóa (bấm để mở khóa)"
                                    } else {
                                        "Chưa khóa (bấm để khóa)"
                                    },
                                    ch.locked,
                                    false,
                                    true,
                                ) {
                                    ch.locked = !ch.locked;
                                    changed = true;
                                }
                                if !ch.portraits.is_empty()
                                    && icon_button(
                                        ui,
                                        Icon::ZoomIn,
                                        "Phóng to ảnh chân dung",
                                        false,
                                        false,
                                        true,
                                    )
                                {
                                    open_lightbox = Some(PortraitLightbox {
                                        char_id: ch.id.clone(),
                                        slot,
                                    });
                                }
                                if ch.portraits.len() > 1
                                    && icon_button(
                                        ui,
                                        Icon::Image,
                                        &format!(
                                            "Đổi ảnh chân dung ({}/{})",
                                            (slot % ch.portraits.len()) + 1,
                                            ch.portraits.len()
                                        ),
                                        false,
                                        false,
                                        true,
                                    )
                                {
                                    portrait_slots.insert(ch.id.clone(), (slot + 1) % ch.portraits.len());
                                }
                                if icon_button(
                                    ui,
                                    if ch.gender == "female" {
                                        Icon::Female
                                    } else {
                                        Icon::Male
                                    },
                                    "Đổi giới tính",
                                    false,
                                    false,
                                    true,
                                ) {
                                    ch.gender = if ch.gender == "female" {
                                        "male".into()
                                    } else {
                                        "female".into()
                                    };
                                    changed = true;
                                }
                            });
                        });
                    });

                    ui.add_space(8.0);
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            ui.label(muted("Tên Việt", 11.5));
                            if ui
                                .add(egui::TextEdit::singleline(&mut ch.vi).desired_width(155.0))
                                .changed()
                            {
                                changed = true;
                            }
                        });
                        ui.vertical(|ui| {
                            ui.label(muted("Chữ Hán", 11.5));
                            if ui
                                .add(egui::TextEdit::singleline(&mut ch.zh).desired_width(145.0))
                                .changed()
                            {
                                changed = true;
                            }
                        });
                    });
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            ui.label(muted("Phe phái", 11.5));
                            if ui
                                .add(egui::TextEdit::singleline(&mut ch.faction).desired_width(155.0))
                                .changed()
                            {
                                changed = true;
                            }
                        });
                        ui.vertical(|ui| {
                            ui.label(muted("Cấp bậc", 11.5));
                            if ui
                                .add(egui::TextEdit::singleline(&mut ch.tier).desired_width(145.0))
                                .changed()
                            {
                                changed = true;
                            }
                        });
                    });

                    ui.label(muted("Vai trò", 11.5));
                    if ui.text_edit_singleline(&mut ch.role).changed() {
                        changed = true;
                    }
                    ui.label(muted("Mô tả ngoại hình (Vision)", 11.5));
                    if ui
                        .add(
                            egui::TextEdit::multiline(&mut ch.visual_description)
                                .desired_rows(2)
                                .desired_width(f32::INFINITY),
                        )
                        .changed()
                    {
                        changed = true;
                    }

                    ui.label(muted("Biệt danh", 11.5));
                    let mut remove_alias: Option<usize> = None;
                    ui.horizontal_wrapped(|ui| {
                        for (i, al) in ch.aliases.iter().enumerate() {
                            if ui.small_button(format!("{al} ×")).clicked() {
                                remove_alias = Some(i);
                            }
                        }
                    });
                    if let Some(i) = remove_alias {
                        ch.aliases.remove(i);
                        changed = true;
                    }
                    ui.horizontal(|ui| {
                        ui.add(
                            egui::TextEdit::singleline(new_alias_input)
                                .hint_text("Thêm biệt danh...")
                                .desired_width(250.0),
                        );
                        if icon_button(
                            ui,
                            Icon::Plus,
                            "Thêm biệt danh",
                            false,
                            false,
                            !new_alias_input.trim().is_empty(),
                        ) {
                            ch.aliases.push(new_alias_input.trim().to_string());
                            new_alias_input.clear();
                            changed = true;
                        }
                    });

                    ui.add_space(8.0);
                    ui.label(heading(&format!("Quan hệ ({})", rels.len()), 14.0));
                    for (rel_id, other_name, rtype) in &rels {
                        if ui
                            .selectable_label(false, format!("→ {other_name} ({rtype})"))
                            .clicked()
                        {
                            jump_to_rel = Some(rel_id.clone());
                        }
                    }
                });

                if changed {
                    self.bible_dirty = true;
                }
                if let Some(lb) = open_lightbox {
                    self.portrait_lightbox = Some(lb);
                }
                if let Some(rel_id) = jump_to_rel {
                    self.workspace_tab = WorkspaceTab::Graph;
                    self.graph_state.selection = GraphSelection::Relationship(rel_id);
                }
            });
    }

    fn show_graph_tab(&mut self, ui: &mut Ui) {
        let Some(bible) = &self.active_bible else {
            return;
        };
        let mut factions = vec!["Tất cả".to_string()];
        for ch in &bible.characters {
            if !ch.faction.trim().is_empty() && !factions.contains(&ch.faction) {
                factions.push(ch.faction.clone());
            }
        }
        let can_add_rel = bible.characters.len() >= 2;
        let current_layout = self.graph_state.layout;
        let mut open_add_rel = false;
        let mut apply_layout_choice: Option<GraphLayout> = None;
        let mut zoom_delta = 0.0_f32;
        let mut do_reset = false;

        right_aligned_row(
            ui,
            |ui| {
                ui.horizontal(|ui| {
                    let (rect, _) = ui.allocate_exact_size(Vec2::splat(18.0), egui::Sense::hover());
                    draw_icon(ui, Icon::Search, rect.center(), 15.0, MUTED);
                    ui.add(
                        egui::TextEdit::singleline(&mut self.graph_state.search)
                            .hint_text("Tìm nhân vật...")
                            .desired_width(190.0),
                    );
                    egui::ComboBox::from_id_salt("graph_faction_cb")
                        .selected_text(&self.graph_state.faction_filter)
                        .show_ui(ui, |ui| {
                            for f in &factions {
                                ui.selectable_value(
                                    &mut self.graph_state.faction_filter,
                                    f.clone(),
                                    f,
                                );
                            }
                        });
                    if icon_button(
                        ui,
                        Icon::LayoutGrid,
                        "Bố cục theo phe phái",
                        current_layout == GraphLayout::ByFaction,
                        false,
                        true,
                    ) {
                        apply_layout_choice = Some(GraphLayout::ByFaction);
                    }
                    if icon_button(
                        ui,
                        Icon::LayoutCircle,
                        "Bố cục vòng tròn",
                        current_layout == GraphLayout::Circle,
                        false,
                        true,
                    ) {
                        apply_layout_choice = Some(GraphLayout::Circle);
                    }
                });
            },
            |ui| {
                ui.horizontal(|ui| {
                    if icon_button(ui, Icon::ZoomOut, "Thu nhỏ", false, false, true) {
                        zoom_delta = -0.15;
                    }
                    if icon_button(ui, Icon::ZoomIn, "Phóng to", false, false, true) {
                        zoom_delta = 0.15;
                    }
                    if icon_button(ui, Icon::Center, "Căn giữa sơ đồ", false, false, true) {
                        do_reset = true;
                    }
                    if action_button(ui, Icon::Plus, "Quan hệ", true, can_add_rel) {
                        open_add_rel = true;
                    }
                });
            },
        );

        if zoom_delta != 0.0 {
            self.graph_state.zoom = (self.graph_state.zoom + zoom_delta).clamp(0.30, 1.85);
        }
        if do_reset {
            self.graph_state.reset_view();
        }
        if let Some(layout) = apply_layout_choice
            && let Some(bible) = &self.active_bible
        {
            self.graph_state.apply_layout(bible, layout);
        }
        if open_add_rel {
            self.add_rel_modal = Some(AddRelModal {
                char_a_idx: 0,
                char_b_idx: 1,
                relation_type: "Đồng môn".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "ta".into(),
                a_to_b_other: "ngươi".into(),
                b_to_a_self: "đệ tử".into(),
                b_to_a_other: "sư huynh".into(),
            });
        }

        ui.add_space(10.0);
        let avail_w = ui.available_width();
        let inspector_w = 345.0;
        let canvas_w = (avail_w - inspector_w - 14.0).max(340.0);

        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(
                Vec2::new(canvas_w, ui.available_height()),
                Layout::top_down(Align::Min),
                |ui| {
                    if let Some(bible) = &self.active_bible {
                        show_relationship_graph(
                            ui,
                            bible,
                            self.active_project_dir.as_deref(),
                            &mut self.graph_state,
                            &mut self.portraits,
                        );
                    }
                },
            );
            ui.add_space(10.0);
            ui.allocate_ui_with_layout(
                Vec2::new(inspector_w, ui.available_height()),
                Layout::top_down(Align::Min),
                |ui| self.show_graph_inspector(ui),
            );
        });
    }

    fn show_graph_inspector(&mut self, ui: &mut Ui) {
        Frame::new()
            .fill(SURFACE)
            .stroke(Stroke::new(1.0_f32, BORDER))
            .corner_radius(12.0)
            .inner_margin(Margin::symmetric(14, 14))
            .show(ui, |ui| {
                ui.set_min_size(Vec2::new(ui.available_width(), ui.available_height()));
                match self.graph_state.selection.clone() {
                    GraphSelection::None => {
                        ui.label(heading("Thao tác nhanh", 16.0));
                        ui.add_space(8.0);
                        for (ic, hint) in [
                            (Icon::Users, "Kéo thả nhân vật để sắp xếp"),
                            (Icon::ZoomIn, "Cuộn chuột để phóng to / thu nhỏ"),
                            (Icon::Edit, "Bấm nhãn trên đường nối để sửa xưng hô"),
                        ] {
                            ui.horizontal(|ui| {
                                let (r, _) =
                                    ui.allocate_exact_size(Vec2::splat(18.0), egui::Sense::hover());
                                draw_icon(ui, ic, r.center(), 15.0, AMBER);
                                ui.label(muted(hint, 13.0));
                            });
                            ui.add_space(4.0);
                        }
                    }
                    GraphSelection::Character(cid) => {
                        let Some(bible) = self.active_bible.clone() else {
                            return;
                        };
                        let Some(ch) = bible.characters.iter().find(|c| c.id == cid) else {
                            return;
                        };
                        ui.horizontal(|ui| {
                            let img_path = self.active_project_dir.as_deref().and_then(|dir| {
                                ch.portraits.first().map(|p| dir.join(&p.path))
                            });
                            let tex = self.portraits.get_or_create(
                                ui.ctx(),
                                &ch.id,
                                img_path.as_deref(),
                                &ch.faction,
                                ch.gender == "female",
                            );
                            let mut img_resp = ui.add(
                                egui::Image::new((tex.id(), Vec2::splat(58.0)))
                                    .corner_radius(8.0)
                                    .sense(egui::Sense::click()),
                            );
                            if !ch.portraits.is_empty() {
                                img_resp = img_resp
                                    .on_hover_text("Bấm để phóng to ảnh chân dung")
                                    .on_hover_cursor(egui::CursorIcon::PointingHand);
                                if img_resp.clicked() {
                                    self.portrait_lightbox = Some(PortraitLightbox {
                                        char_id: ch.id.clone(),
                                        slot: 0,
                                    });
                                }
                            }
                            ui.vertical(|ui| {
                                ui.label(heading(&ch.vi, 16.5));
                                ui.label(muted(&format!("{} • {}", ch.zh, ch.faction), 12.5));
                            });
                        });
                        ui.add_space(8.0);
                        if action_button(ui, Icon::Edit, "Mở hồ sơ", false, true) {
                            self.selected_char_id = Some(ch.id.clone());
                            self.workspace_tab = WorkspaceTab::Characters;
                        }
                        ui.add_space(10.0);
                        ui.label(heading("Các đường nối", 14.0));
                        for rel in &bible.relationships {
                            if rel.char_a_id != cid && rel.char_b_id != cid {
                                continue;
                            }
                            let other_id = if rel.char_a_id == cid {
                                &rel.char_b_id
                            } else {
                                &rel.char_a_id
                            };
                            let oname = bible.character_name(other_id);
                            if ui
                                .selectable_label(false, format!("↔ {oname} [{}]", rel.relation_type))
                                .clicked()
                            {
                                self.graph_state.selection =
                                    GraphSelection::Relationship(rel.id.clone());
                            }
                        }
                    }
                    GraphSelection::Relationship(rid) => {
                        let Some(bible) = &mut self.active_bible else {
                            return;
                        };
                        let Some(idx) = bible.relationships.iter().position(|r| r.id == rid) else {
                            return;
                        };
                        let name_a = bible.character_name(&bible.relationships[idx].char_a_id);
                        let name_b = bible.character_name(&bible.relationships[idx].char_b_id);
                        let mut deleted = false;
                        let mut changed = false;

                        ScrollArea::vertical().id_salt("rel_insp_scroll").show(ui, |ui| {
                            let rel = &mut bible.relationships[idx];
                            right_aligned_row(
                                ui,
                                |ui| {
                                    ui.vertical(|ui| {
                                        ui.label(heading(&format!("{name_a} ↔ {name_b}"), 16.0));
                                        ui.label(muted(&rel.evidence_episodes.join(", "), 12.0));
                                    });
                                },
                                |ui| {
                                    ui.horizontal(|ui| {
                                        if icon_button(
                                            ui,
                                            Icon::Trash,
                                            "Xóa quan hệ này",
                                            false,
                                            false,
                                            true,
                                        ) {
                                            deleted = true;
                                        }
                                        if icon_button(
                                            ui,
                                            if rel.locked { Icon::Lock } else { Icon::Unlock },
                                            if rel.locked { "Đã khóa" } else { "Chưa khóa" },
                                            rel.locked,
                                            false,
                                            true,
                                        ) {
                                            rel.locked = !rel.locked;
                                            changed = true;
                                        }
                                    });
                                },
                            );
                            ui.add_space(8.0);
                            if let Some(warn) = detect_hierarchy_inversion(rel) {
                                slim_banner(ui, Icon::Warning, ALERT, &warn, &warn);
                                ui.add_space(8.0);
                            }
                            ui.label(muted("Loại quan hệ", 11.5));
                            if ui.text_edit_singleline(&mut rel.relation_type).changed() {
                                changed = true;
                            }
                            ui.label(muted("Vai vế", 11.5));
                            egui::ComboBox::from_id_salt("rel_hierarchy_cb")
                                .selected_text(rel.hierarchy.label())
                                .show_ui(ui, |ui| {
                                    if ui
                                        .selectable_value(
                                            &mut rel.hierarchy,
                                            Hierarchy::AAboveB,
                                            format!("{name_a} trên {name_b}"),
                                        )
                                        .changed()
                                    {
                                        changed = true;
                                    }
                                    if ui
                                        .selectable_value(
                                            &mut rel.hierarchy,
                                            Hierarchy::Equal,
                                            "Ngang hàng",
                                        )
                                        .changed()
                                    {
                                        changed = true;
                                    }
                                    if ui
                                        .selectable_value(
                                            &mut rel.hierarchy,
                                            Hierarchy::BAboveA,
                                            format!("{name_b} trên {name_a}"),
                                        )
                                        .changed()
                                    {
                                        changed = true;
                                    }
                                });

                            ui.add_space(8.0);
                            Frame::new()
                                .fill(SURFACE_ALT)
                                .corner_radius(8.0)
                                .inner_margin(Margin::symmetric(10, 8))
                                .show(ui, |ui| {
                                    ui.label(
                                        RichText::new(format!("{name_a} → {name_b}"))
                                            .size(13.0)
                                            .color(CYAN),
                                    );
                                    ui.horizontal(|ui| {
                                        ui.vertical(|ui| {
                                            ui.label(muted("Tự xưng", 11.0));
                                            if ui
                                                .add(
                                                    egui::TextEdit::singleline(
                                                        &mut rel.a_to_b.self_vi,
                                                    )
                                                    .desired_width(135.0),
                                                )
                                                .changed()
                                            {
                                                changed = true;
                                            }
                                        });
                                        ui.vertical(|ui| {
                                            ui.label(muted("Gọi", 11.0));
                                            if ui
                                                .add(
                                                    egui::TextEdit::singleline(
                                                        &mut rel.a_to_b.other_vi,
                                                    )
                                                    .desired_width(135.0),
                                                )
                                                .changed()
                                            {
                                                changed = true;
                                            }
                                        });
                                    });
                                });

                            ui.add_space(8.0);
                            Frame::new()
                                .fill(SURFACE_ALT)
                                .corner_radius(8.0)
                                .inner_margin(Margin::symmetric(10, 8))
                                .show(ui, |ui| {
                                    ui.label(
                                        RichText::new(format!("{name_b} → {name_a}"))
                                            .size(13.0)
                                            .color(AMBER),
                                    );
                                    ui.horizontal(|ui| {
                                        ui.vertical(|ui| {
                                            ui.label(muted("Tự xưng", 11.0));
                                            if ui
                                                .add(
                                                    egui::TextEdit::singleline(
                                                        &mut rel.b_to_a.self_vi,
                                                    )
                                                    .desired_width(135.0),
                                                )
                                                .changed()
                                            {
                                                changed = true;
                                            }
                                        });
                                        ui.vertical(|ui| {
                                            ui.label(muted("Gọi", 11.0));
                                            if ui
                                                .add(
                                                    egui::TextEdit::singleline(
                                                        &mut rel.b_to_a.other_vi,
                                                    )
                                                    .desired_width(135.0),
                                                )
                                                .changed()
                                            {
                                                changed = true;
                                            }
                                        });
                                    });
                                });
                        });

                        if deleted {
                            bible.relationships.remove(idx);
                            self.graph_state.selection = GraphSelection::None;
                            self.bible_dirty = true;
                            self.push_toast("Đã xóa quan hệ xưng hô.", MUTED);
                        } else if changed {
                            self.bible_dirty = true;
                        }
                    }
                }
            });
    }

    fn show_bible_tab(&mut self, ui: &mut Ui) {
        let conf_n = self
            .active_bible
            .as_ref()
            .map(|b| b.pending_conflicts.len())
            .unwrap_or(0);
        ui.horizontal(|ui| {
            for (sub, icon, label) in [
                (BibleSubTab::Summary, Icon::Book, "Tóm tắt"),
                (BibleSubTab::Glossary, Icon::Sparkles, "Thuật ngữ"),
                (BibleSubTab::Fixes, Icon::Edit, "Sửa OCR"),
                (
                    BibleSubTab::Conflicts,
                    Icon::Warning,
                    if conf_n > 0 { "Xung đột (!)" } else { "Xung đột" },
                ),
            ] {
                if action_button(ui, icon, label, self.bible_tab == sub, true) {
                    self.bible_tab = sub;
                }
            }
        });
        ui.add_space(10.0);

        match self.bible_tab {
            BibleSubTab::Summary => {
                let Some(bible) = &mut self.active_bible else {
                    return;
                };
                let mut changed = false;
                ScrollArea::vertical().show(ui, |ui| {
                    ui.label(heading("Tóm tắt tích lũy toàn phim", 16.0));
                    ui.add_space(4.0);
                    if ui
                        .add(
                            egui::TextEdit::multiline(&mut bible.story_memory.rolling_summary)
                                .desired_rows(4)
                                .desired_width(f32::INFINITY),
                        )
                        .changed()
                    {
                        changed = true;
                    }
                    ui.add_space(14.0);
                    ui.label(heading("Dòng thời gian từng tập", 16.0));
                    ui.add_space(6.0);
                    for ep in &bible.story_memory.episode_summaries {
                        Frame::new()
                            .fill(SURFACE)
                            .stroke(Stroke::new(1.0_f32, BORDER))
                            .corner_radius(8.0)
                            .inner_margin(Margin::symmetric(14, 10))
                            .show(ui, |ui| {
                                ui.set_min_width(ui.available_width());
                                ui.label(heading(&ep.title, 14.5));
                                ui.label(muted(&ep.summary, 13.0));
                            });
                        ui.add_space(6.0);
                    }
                });
                if changed {
                    self.bible_dirty = true;
                }
            }
            BibleSubTab::Glossary => {
                ui.horizontal(|ui| {
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(16.0), egui::Sense::hover());
                    draw_icon(ui, Icon::Search, r.center(), 14.0, MUTED);
                    ui.add(
                        egui::TextEdit::singleline(&mut self.glossary_search)
                            .hint_text("Tìm...")
                            .desired_width(180.0),
                    );
                    ui.add(
                        egui::TextEdit::singleline(&mut self.new_gloss_zh)
                            .hint_text("Chữ Hán")
                            .desired_width(100.0),
                    );
                    ui.add(
                        egui::TextEdit::singleline(&mut self.new_gloss_vi)
                            .hint_text("Tiếng Việt")
                            .desired_width(135.0),
                    );
                    ui.add(
                        egui::TextEdit::singleline(&mut self.new_gloss_meaning)
                            .hint_text("Nghĩa")
                            .desired_width(160.0),
                    );
                    ui.checkbox(&mut self.new_gloss_proper, "Tên riêng");
                    if icon_button(
                        ui,
                        Icon::Plus,
                        "Thêm thuật ngữ",
                        false,
                        true,
                        !self.new_gloss_zh.trim().is_empty() && !self.new_gloss_vi.trim().is_empty(),
                    ) && let Some(bible) = &mut self.active_bible
                    {
                        bible.glossary.push(ProjectGlossary {
                            zh: self.new_gloss_zh.trim().to_string(),
                            vi: self.new_gloss_vi.trim().to_string(),
                            proper: self.new_gloss_proper,
                            meaning: self.new_gloss_meaning.trim().to_string(),
                            locked: true,
                        });
                        self.new_gloss_zh.clear();
                        self.new_gloss_vi.clear();
                        self.new_gloss_meaning.clear();
                        self.bible_dirty = true;
                    }
                });
                ui.add_space(10.0);
                let mut changed = false;
                ScrollArea::vertical().show(ui, |ui| {
                    let q = self.glossary_search.trim().to_lowercase();
                    let Some(bible) = &mut self.active_bible else {
                        return;
                    };
                    for item in &mut bible.glossary {
                        if !q.is_empty()
                            && !item.zh.contains(&q)
                            && !item.vi.to_lowercase().contains(&q)
                        {
                            continue;
                        }
                        Frame::new()
                            .fill(SURFACE)
                            .stroke(Stroke::new(1.0_f32, BORDER))
                            .corner_radius(8.0)
                            .inner_margin(Margin::symmetric(12, 8))
                            .show(ui, |ui| {
                                ui.set_min_width(ui.available_width());
                                let prev_lock = item.locked;
                                right_aligned_row(
                                    ui,
                                    |ui| {
                                        ui.horizontal(|ui| {
                                            ui.label(heading(&item.zh, 14.5));
                                            ui.label("→");
                                            if ui
                                                .add(
                                                    egui::TextEdit::singleline(&mut item.vi)
                                                        .desired_width(155.0),
                                                )
                                                .changed()
                                            {
                                                changed = true;
                                            }
                                            pill_badge(
                                                ui,
                                                if item.proper { "Riêng" } else { "Chung" },
                                                if item.proper { CYAN } else { MUTED },
                                            );
                                            ui.label(muted(&item.meaning, 12.5));
                                        });
                                    },
                                    |ui| {
                                        if icon_button(
                                            ui,
                                            if item.locked { Icon::Lock } else { Icon::Unlock },
                                            if item.locked { "Đã khóa" } else { "Chưa khóa" },
                                            item.locked,
                                            false,
                                            true,
                                        ) {
                                            item.locked = !item.locked;
                                        }
                                    },
                                );
                                if item.locked != prev_lock {
                                    changed = true;
                                }
                            });
                        ui.add_space(5.0);
                    }
                });
                if changed {
                    self.bible_dirty = true;
                }
            }
            BibleSubTab::Fixes => {
                ui.horizontal(|ui| {
                    ui.add(
                        egui::TextEdit::singleline(&mut self.new_fix_wrong)
                            .hint_text("Chữ OCR sai")
                            .desired_width(150.0),
                    );
                    ui.label("→");
                    ui.add(
                        egui::TextEdit::singleline(&mut self.new_fix_right)
                            .hint_text("Chữ đúng")
                            .desired_width(150.0),
                    );
                    if icon_button(
                        ui,
                        Icon::Plus,
                        "Thêm quy tắc sửa OCR/ASR",
                        false,
                        true,
                        !self.new_fix_wrong.trim().is_empty()
                            && !self.new_fix_right.trim().is_empty(),
                    ) && let Some(bible) = &mut self.active_bible
                    {
                        bible.homophone_fixes.push(ProjectHomophoneFix {
                            wrong: self.new_fix_wrong.trim().to_string(),
                            right: self.new_fix_right.trim().to_string(),
                            count: 1,
                            evidence_episodes: Vec::new(),
                            locked: true,
                        });
                        self.new_fix_wrong.clear();
                        self.new_fix_right.clear();
                        self.bible_dirty = true;
                    }
                });
                ui.add_space(10.0);
                let mut changed = false;
                ScrollArea::vertical().show(ui, |ui| {
                    let Some(bible) = &mut self.active_bible else {
                        return;
                    };
                    for fix in &mut bible.homophone_fixes {
                        Frame::new()
                            .fill(SURFACE)
                            .stroke(Stroke::new(1.0_f32, BORDER))
                            .corner_radius(8.0)
                            .inner_margin(Margin::symmetric(12, 8))
                            .show(ui, |ui| {
                                ui.set_min_width(ui.available_width());
                                right_aligned_row(
                                    ui,
                                    |ui| {
                                        ui.horizontal(|ui| {
                                            ui.label(
                                                RichText::new(&fix.wrong).color(ALERT).size(15.0),
                                            );
                                            ui.label("→");
                                            ui.label(
                                                RichText::new(&fix.right).color(GOOD).size(15.0),
                                            );
                                            pill_badge(ui, &format!("×{}", fix.count), MUTED);
                                        });
                                    },
                                    |ui| {
                                        if icon_button(
                                            ui,
                                            if fix.locked { Icon::Lock } else { Icon::Unlock },
                                            if fix.locked { "Đã khóa" } else { "Chưa khóa" },
                                            fix.locked,
                                            false,
                                            true,
                                        ) {
                                            fix.locked = !fix.locked;
                                            changed = true;
                                        }
                                    },
                                );
                            });
                        ui.add_space(5.0);
                    }
                });
                if changed {
                    self.bible_dirty = true;
                }
            }
            BibleSubTab::Conflicts => {
                let conflicts: Vec<PendingConflict> = self
                    .active_bible
                    .as_ref()
                    .map(|b| b.pending_conflicts.clone())
                    .unwrap_or_default();
                if conflicts.is_empty() {
                    slim_banner(
                        ui,
                        Icon::Check,
                        SUCCESS,
                        "Không có xung đột — toàn bộ nhân vật & xưng hô đang nhất quán.",
                        "Mọi tập trong Project đều đồng bộ.",
                    );
                    return;
                }
                let mut resolved: Option<(usize, bool)> = None;
                ScrollArea::vertical().show(ui, |ui| {
                    for (idx, conf) in conflicts.iter().enumerate() {
                        Frame::new()
                            .fill(SURFACE)
                            .stroke(Stroke::new(1.2_f32, ALERT))
                            .corner_radius(10.0)
                            .inner_margin(Margin::symmetric(16, 12))
                            .show(ui, |ui| {
                                ui.set_min_width(ui.available_width());
                                ui.horizontal(|ui| {
                                    ui.label(heading(&conf.target_label, 16.0));
                                    pill_badge(ui, &conf.episode_id, AMBER);
                                });
                                ui.add_space(4.0);
                                ui.label(
                                    RichText::new(format!("Cũ: {}", conf.old_value)).color(GOOD),
                                );
                                ui.label(
                                    RichText::new(format!("Mới: {}", conf.new_value)).color(ALERT),
                                );
                                ui.add_space(8.0);
                                ui.horizontal(|ui| {
                                    if action_button(ui, Icon::Lock, "Giữ cũ", true, true) {
                                        resolved = Some((idx, true));
                                    }
                                    if action_button(ui, Icon::Check, "Dùng mới", false, true) {
                                        resolved = Some((idx, false));
                                    }
                                });
                            });
                        ui.add_space(8.0);
                    }
                });
                if let Some((idx, keep_old)) = resolved
                    && let Some(bible) = &mut self.active_bible
                {
                    bible.resolve_conflict(idx, keep_old);
                    self.bible_dirty = true;
                    self.save_active_bible();
                    self.push_toast(
                        if keep_old {
                            "Đã giữ nguyên trí nhớ cũ."
                        } else {
                            "Đã chấp nhận cập nhật mới."
                        },
                        SUCCESS,
                    );
                }
            }
        }
    }

    fn show_settings_tab(&mut self, ui: &mut Ui) {
        let Some(proj) = &mut self.active_project else {
            return;
        };
        let mut save_proj = false;
        Frame::new()
            .fill(SURFACE)
            .stroke(Stroke::new(1.0_f32, BORDER))
            .corner_radius(12.0)
            .inner_margin(Margin::symmetric(20, 18))
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.label(heading("Thiết lập Project", 17.5));
                ui.add_space(10.0);

                ui.label(muted("Tên Project", 12.5));
                ui.text_edit_singleline(&mut proj.name);
                ui.add_space(6.0);

                ui.label(muted("Thể loại", 12.5));
                egui::ComboBox::from_id_salt("set_proj_genre")
                    .selected_text(proj.genre.label())
                    .show_ui(ui, |ui| {
                        for g in TranslationProfile::ALL {
                            ui.selectable_value(&mut proj.genre, g, g.label());
                        }
                    });

                ui.add_space(8.0);
                ui.label(muted("Chính sách cập nhật Bible", 12.5));
                egui::ComboBox::from_id_salt("set_proj_policy")
                    .selected_text(proj.update_policy.label())
                    .width(420.0)
                    .show_ui(ui, |ui| {
                        for p in ProjectUpdatePolicy::ALL {
                            ui.selectable_value(&mut proj.update_policy, p, p.label());
                        }
                    });

                ui.add_space(10.0);
                ui.checkbox(&mut proj.use_subtitles, "Ưu tiên đọc phụ đề");
                ui.checkbox(
                    &mut proj.use_vision_refs,
                    "Gửi ảnh chân dung nhân vật cho Vision",
                );

                ui.add_space(14.0);
                if action_button(ui, Icon::Check, "Lưu cài đặt Project", true, true) {
                    save_proj = true;
                }
            });
        if save_proj && let Some(proj) = self.active_project.clone() {
            let _ = self.worker.send(Request::SaveProject(proj));
            self.push_toast("Đã lưu cài đặt Project.", SUCCESS);
        }
    }

    pub(super) fn show_project_modals(&mut self, ctx: &egui::Context) {
        self.show_portrait_lightbox(ctx);
        if let Some(mut modal) = self.create_modal.take() {
            let mut keep = true;
            let mut create_now = false;
            egui::Window::new("Tạo Project mới (Theo bộ phim)")
                .collapsible(false)
                .resizable(false)
                .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
                .fixed_size(Vec2::new(500.0, 0.0))
                .show(ctx, |ui| {
                    slim_banner(
                        ui,
                        Icon::Warning,
                        AMBER,
                        "Mỗi Project chỉ nên chứa các tập hoặc trích đoạn của CÙNG MỘT BỘ PHIM.",
                        "Tránh gộp nhiều phim khác nhau vào cùng Project để không bị lẫn nhân vật và sai xưng hô.",
                    );
                    ui.add_space(10.0);
                    ui.label(muted("Tên bộ phim / Project *", 12.5));
                    ui.add(
                        egui::TextEdit::singleline(&mut modal.name)
                            .hint_text("Ví dụ: Linh Hồ Tiên Duyên - Phần 1")
                            .desired_width(f32::INFINITY),
                    );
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
                    ui.label(muted("Ghi chú bối cảnh ban đầu (tùy chọn)", 12.5));
                    ui.add(
                        egui::TextEdit::multiline(&mut modal.notes)
                            .desired_rows(2)
                            .desired_width(f32::INFINITY),
                    );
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
                let _ = self.worker.send(Request::CreateProject {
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
                ui.painter()
                    .rect_filled(rect, 0.0, Color32::from_rgba_unmultiplied(6, 10, 14, 185));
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
                                if icon_button(ui, Icon::Back, "Ảnh trước", false, false, true) {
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
