mod data;
mod graph;
mod theme;

use std::time::{Duration, Instant};

use eframe::egui::{
    self, Align, Color32, Frame, Key, Layout, Margin, RichText, ScrollArea, Stroke, Ui, Vec2,
};

use data::{
    EpisodeStatus, Hierarchy, MockCharacter, MockGlossary, MockHomophoneFix, MockProject,
    MockRelationship, UpdatePolicy, apply_short_episode_simulation, detect_hierarchy_inversion,
    seed_projects,
};
use graph::{GraphLayout, GraphSelection, GraphState, show_relationship_graph};
use theme::{
    ALERT, AMBER, BACKDROP, BORDER, CYAN, GOOD, Icon, MUTED, PortraitCache, SUCCESS, SURFACE,
    SURFACE_ALT, TEXT, action_button, callout_banner, compact_kpi, configure, draw_icon,
    faction_color, heading, icon_button, muted, pill_badge, right_aligned_row, slim_banner,
    stat_chip, truncate_chars,
};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Screen {
    Hub,
    Workspace,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum WorkspaceTab {
    Episodes,
    Characters,
    Graph,
    Bible,
    Settings,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum BibleSubTab {
    Summary,
    Glossary,
    Fixes,
    Conflicts,
}

struct CreateProjectModal {
    name: String,
    genre: String,
    voice: String,
    use_subtitles: bool,
    use_vision_refs: bool,
    notes: String,
}

struct AddCharModal {
    vi: String,
    zh: String,
    gender: String,
    faction: String,
    tier: String,
    role: String,
}

struct AddRelModal {
    char_a_idx: usize,
    char_b_idx: usize,
    relation_type: String,
    hierarchy: Hierarchy,
    a_to_b_self: String,
    a_to_b_other: String,
    b_to_a_self: String,
    b_to_a_other: String,
}

struct ProjectPreviewApp {
    screen: Screen,
    tab: WorkspaceTab,
    bible_tab: BibleSubTab,
    projects: Vec<MockProject>,
    active_project_idx: usize,
    hub_search: String,
    hub_genre_filter: String,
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
    simulating_ep: bool,
    sim_started: Option<Instant>,
}

#[derive(Clone, Copy)]
struct InitialView {
    screen: Screen,
    tab: WorkspaceTab,
    bible_tab: BibleSubTab,
}

impl Default for InitialView {
    fn default() -> Self {
        Self {
            screen: Screen::Hub,
            tab: WorkspaceTab::Episodes,
            bible_tab: BibleSubTab::Summary,
        }
    }
}

impl ProjectPreviewApp {
    fn new(ctx: &egui::Context, initial: InitialView) -> Self {
        configure(ctx);
        let projects = seed_projects();
        let first_char = projects
            .first()
            .and_then(|p| p.characters.first())
            .map(|c| c.id.clone());
        Self {
            screen: initial.screen,
            tab: initial.tab,
            bible_tab: initial.bible_tab,
            projects,
            active_project_idx: 0,
            hub_search: String::new(),
            hub_genre_filter: "Tất cả".into(),
            char_search: String::new(),
            char_faction_filter: "Tất cả".into(),
            char_lock_only: false,
            selected_char_id: first_char,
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
            simulating_ep: false,
            sim_started: None,
        }
    }

    fn push_toast(&mut self, msg: impl Into<String>, color: Color32) {
        self.toast = Some((msg.into(), color, Instant::now()));
    }

    fn active_project(&self) -> &MockProject {
        &self.projects[self.active_project_idx]
    }

    fn active_project_mut(&mut self) -> &mut MockProject {
        &mut self.projects[self.active_project_idx]
    }

    fn open_project(&mut self, idx: usize) {
        self.active_project_idx = idx;
        self.screen = Screen::Workspace;
        self.tab = WorkspaceTab::Episodes;
        self.selected_char_id = self.projects[idx].characters.first().map(|c| c.id.clone());
        self.graph_state.selection = GraphSelection::None;
        self.char_faction_filter = "Tất cả".into();
        self.graph_state.faction_filter = "Tất cả".into();
    }

    fn tick_simulation(&mut self, ctx: &egui::Context) {
        if !self.simulating_ep {
            return;
        }
        let Some(started) = self.sim_started else {
            self.simulating_ep = false;
            return;
        };
        let elapsed = started.elapsed().as_secs_f32();
        let frac = (elapsed / 2.2).clamp(0.0, 1.0);
        if let Some(ep) = self
            .active_project_mut()
            .episodes
            .iter_mut()
            .find(|e| e.status == EpisodeStatus::Simulating)
        {
            ep.sim_progress = frac;
        }
        if frac >= 1.0 {
            self.simulating_ep = false;
            self.sim_started = None;
            let msg = apply_short_episode_simulation(self.active_project_mut());
            self.push_toast(msg, SUCCESS);
        } else {
            ctx.request_repaint_after(Duration::from_millis(33));
        }
    }
}

impl eframe::App for ProjectPreviewApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.tick_simulation(ctx);

        if ctx.input(|i| i.key_pressed(Key::Escape)) {
            self.create_modal = None;
            self.add_char_modal = None;
            self.add_rel_modal = None;
        }

        if let Some((_, _, at)) = &self.toast
            && at.elapsed() > Duration::from_secs(7)
        {
            self.toast = None;
        }

        match self.screen {
            Screen::Hub => {
                egui::CentralPanel::default()
                    .frame(
                        Frame::new()
                            .fill(BACKDROP)
                            .inner_margin(Margin::symmetric(30, 24)),
                    )
                    .show(ctx, |ui| self.show_hub(ui));
            }
            Screen::Workspace => {
                self.show_workspace(ctx);
            }
        }

        self.show_modals(ctx);
    }
}

impl ProjectPreviewApp {
    fn show_hub(&mut self, ui: &mut Ui) {
        // Header row
        right_aligned_row(
            ui,
            |ui| {
                ui.horizontal(|ui| {
                    ui.label(heading("Phá Ngữ", 28.0));
                    pill_badge(ui, "Preview", AMBER);
                    ui.label(muted(
                        "• Quản lý phim & trí nhớ nhân vật theo Project",
                        13.5,
                    ));
                });
            },
            |ui| {
                if action_button(ui, Icon::Plus, "Project mới", true, true) {
                    self.create_modal = Some(CreateProjectModal {
                        name: String::new(),
                        genre: "Tiên hiệp".into(),
                        voice: "Hải Đăng (Nam trầm)".into(),
                        use_subtitles: true,
                        use_vision_refs: true,
                        notes: String::new(),
                    });
                }
            },
        );

        ui.add_space(12.0);
        slim_banner(
            ui,
            Icon::Sparkles,
            CYAN,
            "1 Project = 1 bộ phim — Các video cùng Project phải thuộc cùng một phim để dùng chung nhân vật & xưng hô.",
            "Nhờ dùng chung hồ sơ nhân vật, ảnh chân dung Vision và sơ đồ xưng hô, ngay cả một tập ngắn 3 phút cũng sẽ được dịch mượt mà và đúng vai vế.",
        );

        ui.add_space(16.0);
        // Filter & Search bar
        ui.horizontal(|ui| {
            let (rect, _) = ui.allocate_exact_size(Vec2::splat(20.0), egui::Sense::hover());
            draw_icon(ui, Icon::Search, rect.center(), 16.0, MUTED);
            ui.add(
                egui::TextEdit::singleline(&mut self.hub_search)
                    .hint_text("Tìm tên bộ phim hoặc nhân vật...")
                    .desired_width(280.0),
            );
            ui.add_space(12.0);
            ui.label(muted("Thể loại:", 13.5));
            for g in ["Tất cả", "Tiên hiệp", "Cổ trang", "Hiện đại"] {
                let selected = self.hub_genre_filter == g;
                if ui.selectable_label(selected, g).clicked() {
                    self.hub_genre_filter = g.into();
                }
            }
        });

        ui.add_space(14.0);
        ScrollArea::vertical().show(ui, |ui| {
            let q = self.hub_search.trim().to_lowercase();
            let mut open_idx: Option<usize> = None;

            for (idx, proj) in self.projects.iter().enumerate() {
                if self.hub_genre_filter != "Tất cả" && proj.genre != self.hub_genre_filter {
                    continue;
                }
                if !q.is_empty()
                    && !proj.name.to_lowercase().contains(&q)
                    && !proj
                        .characters
                        .iter()
                        .any(|c| c.vi.to_lowercase().contains(&q) || c.zh.contains(&q))
                {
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
                                    // Monogram badge
                                    let (mrect, _) = ui.allocate_exact_size(
                                        Vec2::new(50.0, 50.0),
                                        egui::Sense::hover(),
                                    );
                                    ui.painter().rect_filled(mrect, 10.0, SURFACE_ALT);
                                    ui.painter().rect_stroke(
                                        mrect,
                                        10.0,
                                        Stroke::new(1.2_f32, AMBER),
                                        egui::StrokeKind::Middle,
                                    );
                                    let initials: String = proj
                                        .name
                                        .split_whitespace()
                                        .filter_map(|w| w.chars().next())
                                        .take(2)
                                        .collect();
                                    ui.painter().text(
                                        mrect.center(),
                                        egui::Align2::CENTER_CENTER,
                                        initials.to_uppercase(),
                                        egui::FontId::proportional(19.0),
                                        AMBER,
                                    );
                                    ui.add_space(10.0);
                                    ui.vertical(|ui| {
                                        ui.horizontal(|ui| {
                                            ui.label(heading(&proj.name, 18.5));
                                            pill_badge(ui, &proj.genre, CYAN);
                                            stat_chip(
                                                ui,
                                                Icon::Film,
                                                &proj.episodes.len().to_string(),
                                                "Số tập / đoạn video",
                                                MUTED,
                                            );
                                            stat_chip(
                                                ui,
                                                Icon::Users,
                                                &proj.characters.len().to_string(),
                                                "Số nhân vật đã lưu",
                                                CYAN,
                                            );
                                            stat_chip(
                                                ui,
                                                Icon::Graph,
                                                &proj.relationships.len().to_string(),
                                                "Số quan hệ xưng hô",
                                                GOOD,
                                            );
                                            if !proj.conflicts.is_empty() {
                                                stat_chip(
                                                    ui,
                                                    Icon::Warning,
                                                    &proj.conflicts.len().to_string(),
                                                    "Xung đột chờ duyệt",
                                                    ALERT,
                                                );
                                            }
                                            stat_chip(
                                                ui,
                                                Icon::Clock,
                                                &proj.updated_label,
                                                "Cập nhật gần nhất",
                                                MUTED,
                                            );
                                        });
                                        ui.add_space(2.0);
                                        ui.label(
                                            RichText::new(truncate_chars(
                                                &proj.rolling_summary,
                                                115,
                                            ))
                                            .size(12.5)
                                            .color(MUTED),
                                        );
                                    });
                                });
                            },
                            |ui| {
                                if action_button(ui, Icon::Folder, "Mở", idx == 0, true) {
                                    open_idx = Some(idx);
                                }
                            },
                        );
                    });
                ui.add_space(10.0);
            }

            if let Some(idx) = open_idx {
                self.open_project(idx);
            }
        });
    }

    fn show_workspace(&mut self, ctx: &egui::Context) {
        // Left Sidebar
        egui::SidePanel::left("project_sidebar")
            .resizable(false)
            .exact_width(210.0)
            .frame(
                Frame::new()
                    .fill(SURFACE)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .inner_margin(Margin::symmetric(14, 16)),
            )
            .show(ctx, |ui| {
                if action_button(ui, Icon::Back, "Dự án", false, true) {
                    self.screen = Screen::Hub;
                }
                ui.add_space(12.0);
                let proj = self.active_project();
                Frame::new()
                    .fill(SURFACE_ALT)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .corner_radius(10.0)
                    .inner_margin(Margin::symmetric(12, 10))
                    .show(ui, |ui| {
                        ui.set_min_width(ui.available_width());
                        ui.label(heading(&proj.name, 16.0));
                        ui.add_space(4.0);
                        ui.horizontal(|ui| {
                            pill_badge(ui, &proj.genre, CYAN);
                            stat_chip(
                                ui,
                                Icon::Users,
                                &proj.characters.len().to_string(),
                                "Nhân vật",
                                CYAN,
                            );
                            stat_chip(
                                ui,
                                Icon::Graph,
                                &proj.relationships.len().to_string(),
                                "Quan hệ",
                                GOOD,
                            );
                        });
                    });

                ui.add_space(14.0);
                let ep_count = proj.episodes.len();
                let char_count = proj.characters.len();
                let rel_count = proj.relationships.len();
                let conf_count = proj.conflicts.len();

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
                        Some(char_count),
                        false,
                    ),
                    (
                        WorkspaceTab::Graph,
                        Icon::Graph,
                        "Sơ đồ",
                        Some(rel_count),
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
                    let active = self.tab == tab;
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
                            ui.set_min_width(ui.available_width());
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
                    if resp.clicked() {
                        self.tab = tab;
                    }
                    ui.add_space(4.0);
                }
            });

        // Main Workspace Area
        egui::CentralPanel::default()
            .frame(
                Frame::new()
                    .fill(BACKDROP)
                    .inner_margin(Margin::symmetric(22, 16)),
            )
            .show(ctx, |ui| {
                self.show_top_bar(ui);
                ui.add_space(12.0);
                match self.tab {
                    WorkspaceTab::Episodes => self.show_episodes_tab(ui),
                    WorkspaceTab::Characters => self.show_characters_tab(ui),
                    WorkspaceTab::Graph => self.show_graph_tab(ui),
                    WorkspaceTab::Bible => self.show_bible_tab(ui),
                    WorkspaceTab::Settings => self.show_settings_tab(ui),
                }
            });
    }

    fn show_top_bar(&mut self, ui: &mut Ui) {
        let proj = self.active_project();
        let tab_name = match self.tab {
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
                    stat_chip(
                        ui,
                        Icon::Users,
                        &proj.characters.len().to_string(),
                        "Nhân vật sẵn sàng tiêm vào tập mới",
                        CYAN,
                    );
                    stat_chip(
                        ui,
                        Icon::Graph,
                        &proj.relationships.len().to_string(),
                        "Cặp xưng hô đã khóa",
                        GOOD,
                    );
                    if proj.use_vision_refs {
                        stat_chip(
                            ui,
                            Icon::Eye,
                            "Vision",
                            "Đang bật nhận diện người nói bằng ảnh chân dung Project",
                            AMBER,
                        );
                    }
                    if proj.use_subtitles {
                        stat_chip(
                            ui,
                            Icon::Subtitles,
                            "OCR",
                            "Ưu tiên đọc phụ đề video",
                            MUTED,
                        );
                    }
                });
            },
        );
        if let Some((msg, color, _)) = &self.toast {
            ui.add_space(8.0);
            slim_banner(ui, Icon::Check, *color, msg, msg);
        }
    }

    fn show_episodes_tab(&mut self, ui: &mut Ui) {
        let proj = self.active_project();
        let completed = proj
            .episodes
            .iter()
            .filter(|e| e.status == EpisodeStatus::Complete)
            .count();
        let total = proj.episodes.len();
        let char_n = proj.characters.len();
        let rel_n = proj.relationships.len();
        let conf_n = proj.conflicts.len();

        ui.horizontal_wrapped(|ui| {
            compact_kpi(
                ui,
                Icon::Film,
                &format!("{completed}/{total}"),
                "Tập phim",
                AMBER,
            );
            compact_kpi(ui, Icon::Users, &char_n.to_string(), "Nhân vật", CYAN);
            compact_kpi(ui, Icon::Graph, &rel_n.to_string(), "Xưng hô", GOOD);
            compact_kpi(
                ui,
                Icon::Warning,
                &conf_n.to_string(),
                "Xung đột",
                if conf_n > 0 { ALERT } else { SUCCESS },
            );
        });

        ui.add_space(12.0);
        // Add episode / injection preview card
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
                        ui.horizontal(|ui| {
                            ui.label(heading("Thêm tập / trích đoạn", 15.5));
                            stat_chip(
                                ui,
                                Icon::Users,
                                &char_n.to_string(),
                                "Nhân vật sẽ được tiêm sẵn",
                                CYAN,
                            );
                            stat_chip(
                                ui,
                                Icon::Graph,
                                &rel_n.to_string(),
                                "Quan hệ xưng hô sẽ được tiêm sẵn",
                                GOOD,
                            );
                        });
                    },
                    |ui| {
                        if action_button(ui, Icon::Plus, "Thêm video", true, true) {
                            let next_num = self.active_project().episodes.len() + 1;
                            self.active_project_mut().episodes.push(data::MockEpisode {
                                id: format!("ep-new-{next_num}"),
                                title: format!("Tập {next_num} - Trích đoạn mới (02:50)"),
                                duration: "02:50".into(),
                                status: EpisodeStatus::Ready,
                                is_short_clip: true,
                                summary: "Đoạn video ngắn kế thừa trí nhớ toàn Project.".into(),
                                delta_summary: "Sẵn sàng tiêm trí nhớ Project".into(),
                                sim_progress: 0.0,
                            });
                            self.push_toast(format!("Đã thêm Tập {next_num} vào Project."), CYAN);
                        }
                    },
                );
            });

        ui.add_space(10.0);
        ScrollArea::vertical().show(ui, |ui| {
            let mut trigger_sim: Option<usize> = None;
            let episodes = self.active_project().episodes.clone();
            for (idx, ep) in episodes.iter().enumerate() {
                Frame::new()
                    .fill(SURFACE)
                    .stroke(Stroke::new(
                        1.0_f32,
                        if ep.is_short_clip && ep.status != EpisodeStatus::Complete {
                            AMBER
                        } else {
                            BORDER
                        },
                    ))
                    .corner_radius(10.0)
                    .inner_margin(Margin::symmetric(16, 12))
                    .show(ui, |ui| {
                        ui.set_min_width(ui.available_width());
                        right_aligned_row(
                            ui,
                            |ui| {
                                ui.vertical(|ui| {
                                    ui.horizontal(|ui| {
                                        ui.label(heading(&ep.title, 15.5));
                                        stat_chip(ui, Icon::Clock, &ep.duration, "Thời lượng", MUTED);
                                        match ep.status {
                                            EpisodeStatus::Complete => {
                                                stat_chip(ui, Icon::Check, "Xong", "Đã hoàn tất", SUCCESS);
                                            }
                                            EpisodeStatus::Ready => {
                                                stat_chip(ui, Icon::Play, "Chờ", "Sẵn sàng chạy", AMBER);
                                            }
                                            EpisodeStatus::Simulating => {
                                                stat_chip(ui, Icon::Refresh, "Đang chạy", "Đang mô phỏng", CYAN);
                                            }
                                        }
                                        if ep.is_short_clip {
                                            stat_chip(ui, Icon::Sparkles, "Ngắn", "Tập/trích đoạn ngắn", CYAN);
                                        }
                                    });
                                    ui.label(muted(&ep.summary, 13.0));
                                    ui.label(
                                        RichText::new(&ep.delta_summary)
                                            .size(12.0)
                                            .color(if ep.status == EpisodeStatus::Complete {
                                                GOOD
                                            } else {
                                                AMBER
                                            }),
                                    );
                                    if ep.status == EpisodeStatus::Simulating {
                                        ui.add_space(6.0);
                                        ui.add(
                                            egui::ProgressBar::new(ep.sim_progress)
                                                .fill(AMBER)
                                                .text("Tiêm Bible & Vision -> Dịch -> Cập nhật trí nhớ..."),
                                        );
                                    }
                                });
                            },
                            |ui| {
                                if ep.status == EpisodeStatus::Ready
                                    && action_button(
                                        ui,
                                        Icon::Play,
                                        "Chạy thử",
                                        true,
                                        !self.simulating_ep,
                                    )
                                {
                                    trigger_sim = Some(idx);
                                }
                            },
                        );
                    });
                ui.add_space(8.0);
            }
            if let Some(idx) = trigger_sim
                && let Some(ep) = self.active_project_mut().episodes.get_mut(idx) {
                    ep.status = EpisodeStatus::Simulating;
                    ep.sim_progress = 0.05;
                    self.simulating_ep = true;
                    self.sim_started = Some(Instant::now());
                }
        });
    }

    fn show_characters_tab(&mut self, ui: &mut Ui) {
        let mut factions = vec!["Tất cả".to_string()];
        for ch in &self.active_project().characters {
            if !factions.contains(&ch.faction) {
                factions.push(ch.faction.clone());
            }
        }
        let mut open_add_char = false;
        // Toolbar
        let lock_only = self.char_lock_only;
        let mut toggle_lock_only = false;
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
                faction: "Thanh Vân Tông".into(),
                tier: String::new(),
                role: String::new(),
            });
        }

        ui.add_space(10.0);
        let avail_w = ui.available_width();
        let inspector_w = 350.0;
        let list_w = (avail_w - inspector_w - 14.0).max(320.0);

        ui.horizontal_top(|ui| {
            // Left: Character Grid
            ui.allocate_ui_with_layout(
                Vec2::new(list_w, ui.available_height()),
                Layout::top_down(Align::Min),
                |ui| {
                    ScrollArea::vertical()
                        .id_salt("char_list_scroll")
                        .show(ui, |ui| {
                            let q = self.char_search.trim().to_lowercase();
                            let faction_f = self.char_faction_filter.clone();
                            let lock_only = self.char_lock_only;
                            let chars = self.active_project().characters.clone();

                            for ch in chars {
                                if faction_f != "Tất cả" && ch.faction != faction_f {
                                    continue;
                                }
                                if lock_only && !ch.locked {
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
                                let f_col = faction_color(&ch.faction);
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
                                            let tex = self.portraits.get_or_create(
                                                ui.ctx(),
                                                &ch.id,
                                                ch.portrait_variant,
                                                &ch.faction,
                                                ch.gender == "female",
                                            );
                                            ui.add(
                                                egui::Image::new((tex.id(), Vec2::splat(54.0)))
                                                    .corner_radius(8.0),
                                            );
                                            ui.add_space(6.0);
                                            ui.vertical(|ui| {
                                                ui.horizontal(|ui| {
                                                    ui.label(heading(&ch.vi, 15.5));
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
                                                    draw_icon(
                                                        ui,
                                                        g_icon,
                                                        grect.center(),
                                                        13.0,
                                                        g_col,
                                                    );
                                                    pill_badge(ui, &ch.faction, f_col);
                                                    if ch.locked {
                                                        let (lrect, lresp) = ui
                                                            .allocate_exact_size(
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
                                                ui.label(muted(
                                                    &format!("{}  •  {}", ch.tier, ch.role),
                                                    12.5,
                                                ));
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
            // Right: Character Inspector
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
                    ui.label(muted(
                        "Chọn một nhân vật để xem và chỉnh sửa chi tiết.",
                        13.5,
                    ));
                    return;
                };

                // Collect relationships involving this character first
                let rels: Vec<(String, String, String)> = self
                    .active_project()
                    .relationships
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
                            self.active_project().character_name(other_id),
                            r.relation_type.clone(),
                        )
                    })
                    .collect();

                let mut jump_to_rel: Option<String> = None;
                let mut open_portrait_toast = false;

                ScrollArea::vertical()
                    .id_salt("char_inspector_scroll")
                    .show(ui, |ui| {
                        let portraits = &mut self.portraits;
                        let new_alias_input = &mut self.new_alias_input;
                        let Some(ch) = self.projects[self.active_project_idx]
                            .characters
                            .iter_mut()
                            .find(|c| c.id == selected_id)
                        else {
                            return;
                        };

                        let tex_id = portraits
                            .get_or_create(
                                ui.ctx(),
                                &ch.id,
                                ch.portrait_variant,
                                &ch.faction,
                                ch.gender == "female",
                            )
                            .id();
                        ui.horizontal(|ui| {
                            ui.add(
                                egui::Image::new((tex_id, Vec2::splat(68.0))).corner_radius(10.0),
                            );
                            ui.vertical(|ui| {
                                ui.label(heading(&ch.vi, 17.0));
                                ui.label(muted(
                                    &format!("{} • {}", ch.zh, ch.portrait_label),
                                    12.0,
                                ));
                                ui.horizontal(|ui| {
                                    if icon_button(
                                        ui,
                                        if ch.locked { Icon::Lock } else { Icon::Unlock },
                                        if ch.locked {
                                            "Đã khóa (bấm để mở khóa)"
                                        } else {
                                            "Chưa khóa (bấm để khóa bảo vệ)"
                                        },
                                        ch.locked,
                                        false,
                                        true,
                                    ) {
                                        ch.locked = !ch.locked;
                                    }
                                    if icon_button(
                                        ui,
                                        Icon::Image,
                                        "Đổi khung hình chân dung Vision",
                                        false,
                                        false,
                                        true,
                                    ) {
                                        ch.portrait_variant = (ch.portrait_variant + 1) % 3;
                                        open_portrait_toast = true;
                                    }
                                    if icon_button(
                                        ui,
                                        if ch.gender == "female" {
                                            Icon::Female
                                        } else {
                                            Icon::Male
                                        },
                                        if ch.gender == "female" {
                                            "Giới tính: Nữ (bấm để đổi)"
                                        } else {
                                            "Giới tính: Nam (bấm để đổi)"
                                        },
                                        false,
                                        false,
                                        true,
                                    ) {
                                        ch.gender = if ch.gender == "female" {
                                            "male".into()
                                        } else {
                                            "female".into()
                                        };
                                    }
                                });
                            });
                        });

                        ui.add_space(8.0);
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                ui.label(muted("Tên Việt", 11.5));
                                ui.add(egui::TextEdit::singleline(&mut ch.vi).desired_width(155.0));
                            });
                            ui.vertical(|ui| {
                                ui.label(muted("Chữ Hán", 11.5));
                                ui.add(egui::TextEdit::singleline(&mut ch.zh).desired_width(145.0));
                            });
                        });
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                ui.label(muted("Phe phái", 11.5));
                                ui.add(
                                    egui::TextEdit::singleline(&mut ch.faction)
                                        .desired_width(155.0),
                                );
                            });
                            ui.vertical(|ui| {
                                ui.label(muted("Cấp bậc", 11.5));
                                ui.add(
                                    egui::TextEdit::singleline(&mut ch.tier).desired_width(145.0),
                                );
                            });
                        });

                        ui.label(muted("Vai trò", 11.5));
                        ui.text_edit_singleline(&mut ch.role);

                        ui.label(muted("Mô tả ngoại hình (Vision)", 11.5));
                        ui.add(
                            egui::TextEdit::multiline(&mut ch.visual_description)
                                .desired_rows(2)
                                .desired_width(f32::INFINITY),
                        );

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
                            }
                        });

                        ui.add_space(10.0);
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

                if open_portrait_toast {
                    self.push_toast(
                        "Đã chuyển ảnh chân dung tham chiếu Vision cho nhân vật.",
                        CYAN,
                    );
                }
                if let Some(rel_id) = jump_to_rel {
                    self.tab = WorkspaceTab::Graph;
                    self.graph_state.selection = GraphSelection::Relationship(rel_id);
                }
            });
    }

    fn show_graph_tab(&mut self, ui: &mut Ui) {
        let mut factions = vec!["Tất cả".to_string()];
        for ch in &self.active_project().characters {
            if !factions.contains(&ch.faction) {
                factions.push(ch.faction.clone());
            }
        }
        let can_add_rel = self.active_project().characters.len() >= 2;
        let current_layout = self.graph_state.layout;
        let mut open_add_rel = false;
        let mut apply_layout_choice: Option<GraphLayout> = None;
        let mut zoom_delta = 0.0_f32;
        let mut do_reset = false;

        // Graph Toolbar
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
            self.graph_state.zoom = (self.graph_state.zoom + zoom_delta).clamp(0.55, 1.85);
        }
        if do_reset {
            self.graph_state.reset_view();
        }
        if let Some(layout) = apply_layout_choice {
            let proj = self.projects[self.active_project_idx].clone();
            self.graph_state.apply_layout(&proj, layout);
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
        let canvas_w = (avail_w - inspector_w - 14.0).max(360.0);

        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(
                Vec2::new(canvas_w, ui.available_height()),
                Layout::top_down(Align::Min),
                |ui| {
                    let proj = &self.projects[self.active_project_idx];
                    show_relationship_graph(ui, proj, &mut self.graph_state, &mut self.portraits);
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
                        let Some(ch) = self
                            .active_project()
                            .characters
                            .iter()
                            .find(|c| c.id == cid)
                            .cloned()
                        else {
                            return;
                        };
                        ui.horizontal(|ui| {
                            let tex = self.portraits.get_or_create(
                                ui.ctx(),
                                &ch.id,
                                ch.portrait_variant,
                                &ch.faction,
                                ch.gender == "female",
                            );
                            ui.add(
                                egui::Image::new((tex.id(), Vec2::splat(60.0))).corner_radius(8.0),
                            );
                            ui.vertical(|ui| {
                                ui.label(heading(&ch.vi, 17.0));
                                ui.label(muted(&format!("{} • {}", ch.zh, ch.faction), 12.5));
                                ui.label(muted(&ch.tier, 12.0));
                            });
                        });
                        ui.add_space(8.0);
                        ui.label(RichText::new(&ch.role).size(13.0).color(TEXT));
                        ui.add_space(8.0);
                        if action_button(ui, Icon::Edit, "Mở hồ sơ chi tiết", false, true) {
                            self.selected_char_id = Some(ch.id.clone());
                            self.tab = WorkspaceTab::Characters;
                        }
                        ui.add_space(10.0);
                        ui.label(heading("Các đường nối của nhân vật", 14.0));
                        let rels: Vec<(String, String, String)> = self
                            .active_project()
                            .relationships
                            .iter()
                            .filter(|r| r.char_a_id == cid || r.char_b_id == cid)
                            .map(|r| {
                                let other = if r.char_a_id == cid {
                                    &r.char_b_id
                                } else {
                                    &r.char_a_id
                                };
                                (
                                    r.id.clone(),
                                    self.active_project().character_name(other),
                                    r.relation_type.clone(),
                                )
                            })
                            .collect();
                        for (rid, oname, rtype) in rels {
                            if ui
                                .selectable_label(false, format!("↔ {oname}  [{rtype}]"))
                                .clicked()
                            {
                                self.graph_state.selection = GraphSelection::Relationship(rid);
                            }
                        }
                    }
                    GraphSelection::Relationship(rid) => {
                        let proj = &mut self.projects[self.active_project_idx];
                        let Some(idx) = proj.relationships.iter().position(|r| r.id == rid) else {
                            return;
                        };
                        let name_a = proj.character_name(&proj.relationships[idx].char_a_id);
                        let name_b = proj.character_name(&proj.relationships[idx].char_b_id);
                        let mut deleted = false;

                        ScrollArea::vertical()
                            .id_salt("rel_insp_scroll")
                            .show(ui, |ui| {
                                let rel = &mut proj.relationships[idx];
                                right_aligned_row(
                                    ui,
                                    |ui| {
                                        ui.vertical(|ui| {
                                            ui.label(heading(
                                                &format!("{name_a} ↔ {name_b}"),
                                                16.5,
                                            ));
                                            ui.label(muted(
                                                &rel.evidence_episodes.join(", "),
                                                12.0,
                                            ));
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
                                                if rel.locked {
                                                    "Đã khóa (bấm để mở khóa)"
                                                } else {
                                                    "Chưa khóa (bấm để khóa)"
                                                },
                                                rel.locked,
                                                false,
                                                true,
                                            ) {
                                                rel.locked = !rel.locked;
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
                                ui.text_edit_singleline(&mut rel.relation_type);

                                ui.label(muted("Vai vế", 11.5));
                                egui::ComboBox::from_id_salt("rel_hierarchy_cb")
                                    .selected_text(rel.hierarchy.label())
                                    .show_ui(ui, |ui| {
                                        ui.selectable_value(
                                            &mut rel.hierarchy,
                                            Hierarchy::AAboveB,
                                            format!("{name_a} trên {name_b}"),
                                        );
                                        ui.selectable_value(
                                            &mut rel.hierarchy,
                                            Hierarchy::Equal,
                                            "Ngang hàng",
                                        );
                                        ui.selectable_value(
                                            &mut rel.hierarchy,
                                            Hierarchy::BAboveA,
                                            format!("{name_b} trên {name_a}"),
                                        );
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
                                                ui.add(
                                                    egui::TextEdit::singleline(
                                                        &mut rel.a_to_b_self,
                                                    )
                                                    .desired_width(135.0),
                                                );
                                            });
                                            ui.vertical(|ui| {
                                                ui.label(muted("Gọi", 11.0));
                                                ui.add(
                                                    egui::TextEdit::singleline(
                                                        &mut rel.a_to_b_other,
                                                    )
                                                    .desired_width(135.0),
                                                );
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
                                                ui.add(
                                                    egui::TextEdit::singleline(
                                                        &mut rel.b_to_a_self,
                                                    )
                                                    .desired_width(135.0),
                                                );
                                            });
                                            ui.vertical(|ui| {
                                                ui.label(muted("Gọi", 11.0));
                                                ui.add(
                                                    egui::TextEdit::singleline(
                                                        &mut rel.b_to_a_other,
                                                    )
                                                    .desired_width(135.0),
                                                );
                                            });
                                        });
                                    });
                            });

                        if deleted {
                            proj.relationships.remove(idx);
                            self.graph_state.selection = GraphSelection::None;
                            self.push_toast("Đã xóa quan hệ xưng hô.", MUTED);
                        }
                    }
                }
            });
    }

    fn show_bible_tab(&mut self, ui: &mut Ui) {
        let conf_n = self.active_project().conflicts.len();
        ui.horizontal(|ui| {
            for (sub, icon, label) in [
                (BibleSubTab::Summary, Icon::Book, "Tóm tắt"),
                (BibleSubTab::Glossary, Icon::Sparkles, "Thuật ngữ"),
                (BibleSubTab::Fixes, Icon::Edit, "Sửa OCR"),
                (
                    BibleSubTab::Conflicts,
                    Icon::Warning,
                    if conf_n > 0 {
                        "Xung đột (!)"
                    } else {
                        "Xung đột"
                    },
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
                ScrollArea::vertical().show(ui, |ui| {
                    ui.label(heading("Tóm tắt tích lũy toàn phim", 16.0));
                    ui.add_space(4.0);
                    let proj = self.active_project_mut();
                    ui.add(
                        egui::TextEdit::multiline(&mut proj.rolling_summary)
                            .desired_rows(4)
                            .desired_width(f32::INFINITY),
                    );
                    ui.add_space(14.0);
                    ui.label(heading("Dòng thời gian từng tập", 16.0));
                    ui.add_space(6.0);
                    for ep in &proj.episodes {
                        Frame::new()
                            .fill(SURFACE)
                            .stroke(Stroke::new(1.0_f32, BORDER))
                            .corner_radius(8.0)
                            .inner_margin(Margin::symmetric(14, 10))
                            .show(ui, |ui| {
                                ui.set_min_width(ui.available_width());
                                ui.label(heading(&ep.title, 14.5));
                                ui.label(muted(&ep.summary, 13.0));
                                ui.label(RichText::new(&ep.delta_summary).size(12.0).color(GOOD));
                            });
                        ui.add_space(6.0);
                    }
                });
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
                            .desired_width(170.0),
                    );
                    ui.checkbox(&mut self.new_gloss_proper, "Tên riêng");
                    if icon_button(
                        ui,
                        Icon::Plus,
                        "Thêm thuật ngữ vào Project Bible",
                        false,
                        true,
                        !self.new_gloss_zh.trim().is_empty()
                            && !self.new_gloss_vi.trim().is_empty(),
                    ) {
                        let item = MockGlossary {
                            zh: self.new_gloss_zh.trim().to_string(),
                            vi: self.new_gloss_vi.trim().to_string(),
                            proper: self.new_gloss_proper,
                            meaning: self.new_gloss_meaning.trim().to_string(),
                            locked: true,
                        };
                        self.active_project_mut().glossary.push(item);
                        self.new_gloss_zh.clear();
                        self.new_gloss_vi.clear();
                        self.new_gloss_meaning.clear();
                        self.push_toast("Đã thêm thuật ngữ mới.", SUCCESS);
                    }
                });
                ui.add_space(10.0);
                ScrollArea::vertical().show(ui, |ui| {
                    let q = self.glossary_search.trim().to_lowercase();
                    let proj = self.active_project_mut();
                    for item in &mut proj.glossary {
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
                                right_aligned_row(
                                    ui,
                                    |ui| {
                                        ui.horizontal(|ui| {
                                            ui.label(heading(&item.zh, 14.5));
                                            ui.label("→");
                                            ui.add(
                                                egui::TextEdit::singleline(&mut item.vi)
                                                    .desired_width(155.0),
                                            );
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
                                            if item.locked {
                                                Icon::Lock
                                            } else {
                                                Icon::Unlock
                                            },
                                            if item.locked {
                                                "Đã khóa"
                                            } else {
                                                "Chưa khóa"
                                            },
                                            item.locked,
                                            false,
                                            true,
                                        ) {
                                            item.locked = !item.locked;
                                        }
                                    },
                                );
                            });
                        ui.add_space(5.0);
                    }
                });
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
                    ) {
                        let fix = MockHomophoneFix {
                            wrong: self.new_fix_wrong.trim().to_string(),
                            right: self.new_fix_right.trim().to_string(),
                            count: 1,
                            locked: true,
                        };
                        self.active_project_mut().homophone_fixes.push(fix);
                        self.new_fix_wrong.clear();
                        self.new_fix_right.clear();
                    }
                });
                ui.add_space(10.0);
                ScrollArea::vertical().show(ui, |ui| {
                    for fix in &mut self.active_project_mut().homophone_fixes {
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
                                            if fix.locked {
                                                "Đã khóa"
                                            } else {
                                                "Chưa khóa"
                                            },
                                            fix.locked,
                                            false,
                                            true,
                                        ) {
                                            fix.locked = !fix.locked;
                                        }
                                    },
                                );
                            });
                        ui.add_space(5.0);
                    }
                });
            }
            BibleSubTab::Conflicts => {
                ScrollArea::vertical().show(ui, |ui| {
                    let conflicts = self.active_project().conflicts.clone();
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
                                    pill_badge(ui, &conf.episode_label, AMBER);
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
                    if let Some((idx, keep_old)) = resolved {
                        self.active_project_mut().conflicts.remove(idx);
                        let msg = if keep_old {
                            "Đã giữ nguyên trí nhớ cũ và khóa bảo vệ."
                        } else {
                            "Đã cập nhật theo gợi ý từ tập mới."
                        };
                        self.push_toast(msg, SUCCESS);
                    }
                });
            }
        }
    }

    fn show_settings_tab(&mut self, ui: &mut Ui) {
        let mut toast_msg: Option<&'static str> = None;
        Frame::new()
            .fill(SURFACE)
            .stroke(Stroke::new(1.0_f32, BORDER))
            .corner_radius(12.0)
            .inner_margin(Margin::symmetric(20, 18))
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                let proj = self.active_project_mut();
                ui.label(heading("Thiết lập Project", 17.5));
                ui.add_space(10.0);

                ui.label(muted("Tên Project", 12.5));
                ui.text_edit_singleline(&mut proj.name);
                ui.add_space(6.0);

                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(muted("Thể loại", 12.5));
                        egui::ComboBox::from_id_salt("set_genre")
                            .selected_text(&proj.genre)
                            .show_ui(ui, |ui| {
                                for g in
                                    ["Tiên hiệp", "Cổ trang", "Xuyên không", "Hiện đại", "Khác"]
                                {
                                    ui.selectable_value(&mut proj.genre, g.into(), g);
                                }
                            });
                    });
                    ui.add_space(20.0);
                    ui.vertical(|ui| {
                        ui.label(muted("Giọng thuyết minh", 12.5));
                        egui::ComboBox::from_id_salt("set_voice")
                            .selected_text(&proj.default_voice)
                            .show_ui(ui, |ui| {
                                for v in [
                                    "Hải Đăng (Nam trầm)",
                                    "Minh Quân (Nam chuẩn)",
                                    "Thu Hà (Nữ ấm)",
                                ] {
                                    ui.selectable_value(&mut proj.default_voice, v.into(), v);
                                }
                            });
                    });
                });

                ui.add_space(10.0);
                ui.label(muted("Chính sách cập nhật Bible", 12.5));
                egui::ComboBox::from_id_salt("set_policy")
                    .selected_text(proj.update_policy.label())
                    .width(420.0)
                    .show_ui(ui, |ui| {
                        for p in [
                            UpdatePolicy::AutoMergeSafe,
                            UpdatePolicy::AskBeforeOverwrite,
                            UpdatePolicy::StrictLock,
                        ] {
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
                ui.horizontal(|ui| {
                    if action_button(ui, Icon::Export, "Xuất JSON", false, true) {
                        toast_msg = Some("Đã xuất thử Project Bible v2 (giả lập).");
                    }
                    if action_button(ui, Icon::Refresh, "Đồng bộ ảnh Vision", false, true) {
                        toast_msg = Some("Đã đồng bộ lại ảnh chân dung Vision.");
                    }
                });
            });
        if let Some(msg) = toast_msg {
            self.push_toast(msg, CYAN);
        }
    }

    fn show_modals(&mut self, ctx: &egui::Context) {
        // Create Project Modal
        if let Some(mut modal) = self.create_modal.take() {
            let mut keep = true;
            let mut create_now = false;
            egui::Window::new("Tạo Project mới (Theo bộ phim)")
                .collapsible(false)
                .resizable(false)
                .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
                .fixed_size(Vec2::new(520.0, 0.0))
                .show(ctx, |ui| {
                    callout_banner(
                        ui,
                        Icon::Warning,
                        AMBER,
                        "Quy tắc gom Project",
                        "Mỗi Project chỉ nên chứa các tập hoặc trích đoạn của CÙNG MỘT BỘ PHIM. Tránh gộp nhiều phim khác nhau vào cùng Project để không bị lẫn nhân vật và sai xưng hô.",
                    );
                    ui.add_space(10.0);
                    ui.label(muted("Tên bộ phim / Project *", 12.5));
                    ui.add(
                        egui::TextEdit::singleline(&mut modal.name)
                            .hint_text("Ví dụ: Phàm Nhân Tu Tiên - Phần 3")
                            .desired_width(f32::INFINITY),
                    );
                    ui.add_space(8.0);
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            ui.label(muted("Thể loại", 12.5));
                            egui::ComboBox::from_id_salt("new_proj_genre")
                                .selected_text(&modal.genre)
                                .show_ui(ui, |ui| {
                                    for g in ["Tiên hiệp", "Cổ trang", "Xuyên không", "Hiện đại"] {
                                        ui.selectable_value(&mut modal.genre, g.into(), g);
                                    }
                                });
                        });
                        ui.add_space(16.0);
                        ui.vertical(|ui| {
                            ui.label(muted("Giọng thuyết minh mặc định", 12.5));
                            egui::ComboBox::from_id_salt("new_proj_voice")
                                .selected_text(&modal.voice)
                                .show_ui(ui, |ui| {
                                    for v in [
                                        "Hải Đăng (Nam trầm)",
                                        "Minh Quân (Nam chuẩn)",
                                        "Thu Hà (Nữ ấm)",
                                    ] {
                                        ui.selectable_value(&mut modal.voice, v.into(), v);
                                    }
                                });
                        });
                    });
                    ui.add_space(8.0);
                    ui.checkbox(&mut modal.use_subtitles, "Ưu tiên đọc phụ đề trên video");
                    ui.checkbox(
                        &mut modal.use_vision_refs,
                        "Bật nhận diện người nói bằng ảnh chân dung nhân vật (Vision)",
                    );
                    ui.add_space(6.0);
                    ui.label(muted("Ghi chú bối cảnh ban đầu (tuỳ chọn)", 12.5));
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
                            "Tạo & Mở Project",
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
                let id = format!("proj-{}", self.projects.len() + 1);
                let new_proj = MockProject {
                    id,
                    name: modal.name.trim().to_string(),
                    genre: modal.genre,
                    default_voice: modal.voice,
                    use_subtitles: modal.use_subtitles,
                    use_vision_refs: modal.use_vision_refs,
                    update_policy: UpdatePolicy::AutoMergeSafe,
                    updated_label: "Vừa tạo".into(),
                    rolling_summary: if modal.notes.trim().is_empty() {
                        "Chưa có tóm tắt. Sẽ tự động tổng hợp khi thuyết minh tập đầu tiên.".into()
                    } else {
                        modal.notes.trim().to_string()
                    },
                    episodes: Vec::new(),
                    characters: Vec::new(),
                    relationships: Vec::new(),
                    glossary: Vec::new(),
                    homophone_fixes: Vec::new(),
                    conflicts: Vec::new(),
                    sim_applied: false,
                };
                self.projects.insert(0, new_proj);
                self.open_project(0);
                self.push_toast("Đã tạo Project mới. Hãy thêm tập video đầu tiên!", SUCCESS);
            } else if keep {
                self.create_modal = Some(modal);
            }
        }

        // Add Character Modal
        if let Some(mut modal) = self.add_char_modal.take() {
            let mut keep = true;
            let mut save_char = false;
            egui::Window::new("Thêm nhân vật vào Project")
                .collapsible(false)
                .resizable(false)
                .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
                .fixed_size(Vec2::new(430.0, 0.0))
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
                            "Lưu nhân vật",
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
            if save_char {
                let id = format!("char-custom-{}", self.active_project().characters.len() + 1);
                let ch = MockCharacter {
                    id: id.clone(),
                    zh: modal.zh.trim().to_string(),
                    vi: modal.vi.trim().to_string(),
                    aliases: Vec::new(),
                    gender: modal.gender,
                    faction: if modal.faction.trim().is_empty() {
                        "Trung lập".into()
                    } else {
                        modal.faction.trim().to_string()
                    },
                    tier: modal.tier.trim().to_string(),
                    role: modal.role.trim().to_string(),
                    visual_description: String::new(),
                    portrait_label: "Thêm thủ công".into(),
                    portrait_variant: 0,
                    first_episode: "Thủ công".into(),
                    last_episode: "Thủ công".into(),
                    locked: true,
                    notes: String::new(),
                };
                self.active_project_mut().characters.push(ch);
                self.selected_char_id = Some(id);
                self.push_toast("Đã thêm nhân vật mới và khóa hồ sơ.", SUCCESS);
            } else if keep {
                self.add_char_modal = Some(modal);
            }
        }

        // Add Relationship Modal
        if let Some(mut modal) = self.add_rel_modal.take() {
            let mut keep = true;
            let mut save_rel = false;
            let chars = self.active_project().characters.clone();
            if chars.len() >= 2 {
                egui::Window::new("Thêm quan hệ xưng hô 2 chiều")
                    .collapsible(false)
                    .resizable(false)
                    .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
                    .fixed_size(Vec2::new(460.0, 0.0))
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
                                "Lưu quan hệ",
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
            if save_rel {
                let rid = format!(
                    "rel-custom-{}",
                    self.active_project().relationships.len() + 1
                );
                let rel = MockRelationship {
                    id: rid.clone(),
                    char_a_id: chars[modal.char_a_idx].id.clone(),
                    char_b_id: chars[modal.char_b_idx].id.clone(),
                    relation_type: modal.relation_type.trim().to_string(),
                    hierarchy: modal.hierarchy,
                    a_to_b_self: modal.a_to_b_self.trim().to_string(),
                    a_to_b_other: modal.a_to_b_other.trim().to_string(),
                    b_to_a_self: modal.b_to_a_self.trim().to_string(),
                    b_to_a_other: modal.b_to_a_other.trim().to_string(),
                    locked: true,
                    evidence_episodes: vec!["Thủ công".into()],
                };
                self.active_project_mut().relationships.push(rel);
                self.graph_state.selection = GraphSelection::Relationship(rid);
                self.push_toast("Đã thêm quan hệ mới lên sơ đồ.", SUCCESS);
            } else if keep {
                self.add_rel_modal = Some(modal);
            }
        }
    }
}

fn parse_initial_view() -> InitialView {
    let mut view = InitialView::default();
    let mut args = std::env::args().skip(1);
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--tab" => {
                if let Some(val) = args.next() {
                    match val.as_str() {
                        "hub" => view.screen = Screen::Hub,
                        "episodes" => {
                            view.screen = Screen::Workspace;
                            view.tab = WorkspaceTab::Episodes;
                        }
                        "characters" => {
                            view.screen = Screen::Workspace;
                            view.tab = WorkspaceTab::Characters;
                        }
                        "graph" => {
                            view.screen = Screen::Workspace;
                            view.tab = WorkspaceTab::Graph;
                        }
                        "bible" => {
                            view.screen = Screen::Workspace;
                            view.tab = WorkspaceTab::Bible;
                            view.bible_tab = BibleSubTab::Glossary;
                        }
                        "settings" => {
                            view.screen = Screen::Workspace;
                            view.tab = WorkspaceTab::Settings;
                        }
                        _ => {}
                    }
                }
            }
            "--subtab" => {
                if let Some(val) = args.next() {
                    view.bible_tab = match val.as_str() {
                        "glossary" => BibleSubTab::Glossary,
                        "fixes" => BibleSubTab::Fixes,
                        "conflicts" => BibleSubTab::Conflicts,
                        _ => BibleSubTab::Summary,
                    };
                }
            }
            _ => {}
        }
    }
    view
}

fn main() -> eframe::Result {
    let initial = parse_initial_view();
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([1280.0, 820.0])
            .with_min_inner_size([980.0, 660.0]),
        ..Default::default()
    };
    eframe::run_native(
        "Phá Ngữ — Bản xem trước giao diện Project (Dữ liệu giả)",
        options,
        Box::new(move |cc| Ok(Box::new(ProjectPreviewApp::new(&cc.egui_ctx, initial)))),
    )
}
