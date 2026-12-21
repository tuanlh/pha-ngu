use std::collections::{HashMap, HashSet};
use std::path::Path;

use eframe::egui::{
    self, Align2, Color32, CornerRadius, FontId, Pos2, Rect, Sense, Stroke, StrokeKind, Ui, Vec2,
};
use thuyet_minh::project::{Hierarchy, ProjectBible, ProjectCharacter, detect_hierarchy_inversion};

use super::theme::{
    ALERT, AMBER, BACKDROP, BORDER, MUTED, PortraitCache, SURFACE, SURFACE_ALT, TEXT, faction_color,
};

#[derive(Clone, PartialEq, Eq)]
pub enum GraphSelection {
    None,
    Character(String),
    Relationship(String),
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum GraphLayout {
    ByFaction,
    Circle,
}

pub struct GraphState {
    pub positions: HashMap<String, Vec2>,
    pub pan: Vec2,
    pub zoom: f32,
    pub layout: GraphLayout,
    pub search: String,
    pub faction_filter: String,
    pub selection: GraphSelection,
    pub dragging_node: Option<String>,
    seeded_project_id: String,
    seeded_char_count: usize,
}

impl GraphState {
    pub fn new() -> Self {
        Self {
            positions: HashMap::new(),
            pan: Vec2::ZERO,
            zoom: 0.86,
            layout: GraphLayout::ByFaction,
            search: String::new(),
            faction_filter: "Tất cả".into(),
            selection: GraphSelection::None,
            dragging_node: None,
            seeded_project_id: String::new(),
            seeded_char_count: 0,
        }
    }

    pub fn ensure_layout(&mut self, bible: &ProjectBible) {
        if self.seeded_project_id != bible.project_id
            || self.seeded_char_count != bible.characters.len()
        {
            self.apply_layout(bible, self.layout);
            self.seeded_project_id = bible.project_id.clone();
            self.seeded_char_count = bible.characters.len();
        }
    }

    pub fn apply_layout(&mut self, bible: &ProjectBible, layout: GraphLayout) {
        self.layout = layout;
        self.positions.clear();
        let chars = &bible.characters;
        if chars.is_empty() {
            return;
        }
        match layout {
            GraphLayout::Circle => {
                let n = chars.len().max(1);
                // Place nodes in concentric rings of at most 12 so large casts stay compact.
                let mut placed = 0usize;
                let mut ring = 0usize;
                while placed < n {
                    let cap = if ring == 0 && n > 12 {
                        1
                    } else {
                        10 + ring * 6
                    };
                    let count = (n - placed).min(cap);
                    let radius = if count == 1 && ring == 0 {
                        0.0
                    } else {
                        170.0 + (ring as f32) * 145.0
                    };
                    for i in 0..count {
                        let angle = (i as f32 / count as f32) * std::f32::consts::TAU
                            - std::f32::consts::FRAC_PI_2;
                        self.positions.insert(
                            chars[placed + i].id.clone(),
                            Vec2::new(angle.cos() * radius, angle.sin() * radius * 0.78),
                        );
                    }
                    placed += count;
                    ring += 1;
                }
            }
            GraphLayout::ByFaction => {
                let mut degree: HashMap<&str, usize> = HashMap::new();
                for rel in &bible.relationships {
                    *degree.entry(rel.char_a_id.as_str()).or_insert(0) += 1;
                    *degree.entry(rel.char_b_id.as_str()).or_insert(0) += 1;
                }
                let mut groups: Vec<(String, Vec<&ProjectCharacter>)> = Vec::new();
                for ch in chars {
                    let f = if ch.faction.trim().is_empty() {
                        "Trung lập".to_string()
                    } else {
                        ch.faction.clone()
                    };
                    if let Some((_, list)) = groups.iter_mut().find(|(g, _)| g == &f) {
                        list.push(ch);
                    } else {
                        groups.push((f, vec![ch]));
                    }
                }
                let g_count = groups.len().max(1) as f32;
                let group_radius = if groups.len() <= 1 { 0.0 } else { 280.0 };
                for (gi, (_, mut members)) in groups.into_iter().enumerate() {
                    members.sort_by(|a, b| {
                        let da = degree.get(a.id.as_str()).copied().unwrap_or(0);
                        let db = degree.get(b.id.as_str()).copied().unwrap_or(0);
                        db.cmp(&da)
                    });
                    let g_angle =
                        (gi as f32 / g_count) * std::f32::consts::TAU - std::f32::consts::FRAC_PI_2;
                    let center = Vec2::new(
                        g_angle.cos() * group_radius,
                        g_angle.sin() * group_radius * 0.72,
                    );
                    let m_count = members.len();
                    if m_count <= 8 {
                        for (mi, ch) in members.into_iter().enumerate() {
                            let offset = if m_count == 1 {
                                Vec2::ZERO
                            } else {
                                let ma = (mi as f32 / m_count as f32) * std::f32::consts::TAU;
                                let mr = 108.0 + (m_count as f32 * 10.0);
                                Vec2::new(ma.cos() * mr, ma.sin() * mr * 0.88)
                            };
                            self.positions.insert(ch.id.clone(), center + offset);
                        }
                    } else {
                        // Hub-and-ring layout: highest-degree character in center, neighbors in rings
                        self.positions.insert(members[0].id.clone(), center);
                        let mut placed = 1usize;
                        let mut ring = 1usize;
                        while placed < m_count {
                            let cap = 6 + ring * 6;
                            let count = (m_count - placed).min(cap);
                            let mr = (ring as f32) * 185.0;
                            for i in 0..count {
                                let ma = (i as f32 / count as f32) * std::f32::consts::TAU
                                    - std::f32::consts::FRAC_PI_2;
                                self.positions.insert(
                                    members[placed + i].id.clone(),
                                    center + Vec2::new(ma.cos() * mr, ma.sin() * mr * 0.78),
                                );
                            }
                            placed += count;
                            ring += 1;
                        }
                    }
                }
            }
        }
    }

    pub fn reset_view(&mut self) {
        self.pan = Vec2::ZERO;
        self.zoom = 0.86;
    }
}

pub fn show_relationship_graph(
    ui: &mut Ui,
    bible: &ProjectBible,
    project_dir: Option<&Path>,
    state: &mut GraphState,
    portraits: &mut PortraitCache,
) {
    state.ensure_layout(bible);

    let (rect, canvas_resp) = ui.allocate_at_least(ui.available_size(), Sense::click_and_drag());
    let painter = ui.painter_at(rect);

    painter.rect_filled(rect, CornerRadius::same(12), BACKDROP);
    painter.rect_stroke(
        rect,
        CornerRadius::same(12),
        Stroke::new(1.0_f32, BORDER),
        StrokeKind::Middle,
    );

    let step = (28.0 * state.zoom).clamp(16.0, 56.0);
    let center = rect.center() + state.pan;
    let ox = (center.x - rect.left()).rem_euclid(step);
    let oy = (center.y - rect.top()).rem_euclid(step);
    let mut gx = rect.left() + ox;
    while gx < rect.right() {
        let mut gy = rect.top() + oy;
        while gy < rect.bottom() {
            painter.circle_filled(Pos2::new(gx, gy), 1.0, Color32::from_rgb(36, 52, 66));
            gy += step;
        }
        gx += step;
    }

    if canvas_resp.hovered() {
        let scroll = ui.input(|i| i.smooth_scroll_delta.y);
        if scroll.abs() > 0.1 {
            let factor = (1.0 + scroll * 0.0018).clamp(0.85, 1.15);
            state.zoom = (state.zoom * factor).clamp(0.30, 1.85);
        }
    }

    let to_screen = |world: Vec2| -> Pos2 { center + world * state.zoom };

    let query = state.search.trim().to_lowercase();
    let has_filter = !query.is_empty() || state.faction_filter != "Tất cả";
    let mut primary_matches: HashSet<String> = HashSet::new();
    for ch in &bible.characters {
        let q_ok = query.is_empty()
            || ch.vi.to_lowercase().contains(&query)
            || ch.zh.to_lowercase().contains(&query)
            || ch.aliases.iter().any(|a| a.to_lowercase().contains(&query));
        let f_ok = state.faction_filter == "Tất cả" || ch.faction == state.faction_filter;
        if q_ok && f_ok {
            primary_matches.insert(ch.id.clone());
        }
    }
    let mut active_nodes = primary_matches.clone();
    if has_filter {
        for rel in &bible.relationships {
            if primary_matches.contains(&rel.char_a_id) {
                active_nodes.insert(rel.char_b_id.clone());
            }
            if primary_matches.contains(&rel.char_b_id) {
                active_nodes.insert(rel.char_a_id.clone());
            }
        }
    }

    let mut clicked_edge: Option<String> = None;
    for rel in &bible.relationships {
        let (Some(&pos_a_w), Some(&pos_b_w)) = (
            state.positions.get(&rel.char_a_id),
            state.positions.get(&rel.char_b_id),
        ) else {
            continue;
        };
        let pa = to_screen(pos_a_w);
        let pb = to_screen(pos_b_w);
        let selected =
            matches!(&state.selection, GraphSelection::Relationship(id) if id == &rel.id);
        let inverted = detect_hierarchy_inversion(rel).is_some();
        let edge_active = !has_filter
            || (active_nodes.contains(&rel.char_a_id) && active_nodes.contains(&rel.char_b_id));

        let base_color = if inverted {
            ALERT
        } else if selected {
            AMBER
        } else if rel.locked {
            Color32::from_rgb(104, 152, 178)
        } else {
            MUTED
        };
        let alpha = if edge_active { 235 } else { 45 };
        let line_color =
            Color32::from_rgba_unmultiplied(base_color.r(), base_color.g(), base_color.b(), alpha);
        let width = if selected || inverted {
            2.4_f32
        } else {
            1.5_f32
        };

        painter.line_segment([pa, pb], Stroke::new(width, line_color));

        let dir_vec = pb - pa;
        let len = dir_vec.length().max(1.0);
        let dir = dir_vec / len;
        let perp = Vec2::new(-dir.y, dir.x);
        let draw_arrow = |tip: Pos2, forward: Vec2| {
            let wing = 8.0 * state.zoom.clamp(0.75, 1.25);
            let p1 = tip - forward * (wing * 1.4) + perp * (wing * 0.65);
            let p2 = tip - forward * (wing * 1.4) - perp * (wing * 0.65);
            painter.add(egui::Shape::convex_polygon(
                vec![tip, p1, p2],
                line_color,
                Stroke::NONE,
            ));
        };
        let node_offset = 40.0 * state.zoom;
        if len > node_offset * 2.2 {
            match rel.hierarchy {
                Hierarchy::AAboveB => draw_arrow(pb - dir * node_offset, dir),
                Hierarchy::BAboveA => draw_arrow(pa + dir * node_offset, -dir),
                Hierarchy::Equal => {}
            }
        }

        let mid = pa.lerp(pb, 0.5);
        let label = if rel.relation_type.trim().is_empty() {
            "Xưng hô"
        } else {
            rel.relation_type.as_str()
        };
        let pill_w = (label.chars().count() as f32 * 6.5 + 18.0).clamp(64.0, 158.0);
        let pill_rect = Rect::from_center_size(mid, Vec2::new(pill_w, 22.0));
        let pill_resp = ui.interact(
            pill_rect,
            ui.id().with(("edge_pill", &rel.id)),
            Sense::click(),
        );
        let pill_fill = if selected {
            SURFACE_ALT
        } else {
            Color32::from_rgba_unmultiplied(24, 37, 48, if edge_active { 240 } else { 90 })
        };
        let pill_stroke = if selected || pill_resp.hovered() {
            AMBER
        } else if inverted {
            ALERT
        } else {
            BORDER
        };
        painter.rect_filled(pill_rect, CornerRadius::same(11), pill_fill);
        painter.rect_stroke(
            pill_rect,
            CornerRadius::same(11),
            Stroke::new(
                if selected || inverted {
                    1.5_f32
                } else {
                    1.0_f32
                },
                pill_stroke,
            ),
            StrokeKind::Middle,
        );
        let label_color = if !edge_active {
            Color32::from_rgba_unmultiplied(MUTED.r(), MUTED.g(), MUTED.b(), 80)
        } else if inverted {
            ALERT
        } else if selected {
            AMBER
        } else {
            TEXT
        };
        painter.text(
            mid,
            Align2::CENTER_CENTER,
            label,
            FontId::proportional(11.0),
            label_color,
        );

        if pill_resp.clicked() {
            clicked_edge = Some(rel.id.clone());
        }
        if pill_resp.hovered() {
            let a_name = bible.character_name(&rel.char_a_id);
            let b_name = bible.character_name(&rel.char_b_id);
            pill_resp.on_hover_text(format!(
                "{} -> {}: tự xưng '{}', gọi '{}'\n{} -> {}: tự xưng '{}', gọi '{}'",
                a_name,
                b_name,
                rel.a_to_b.self_vi,
                rel.a_to_b.other_vi,
                b_name,
                a_name,
                rel.b_to_a.self_vi,
                rel.b_to_a.other_vi
            ));
        }
    }

    if let Some(edge_id) = clicked_edge {
        state.selection = GraphSelection::Relationship(edge_id);
    }

    let mut node_interacted = false;
    let node_r = 28.0 * state.zoom.clamp(0.75, 1.35);
    let card_w = (146.0 * state.zoom.clamp(0.85, 1.2)).max(122.0);
    let card_h = node_r * 2.0 + 34.0;

    for ch in &bible.characters {
        let Some(&world_pos) = state.positions.get(&ch.id) else {
            continue;
        };
        let pos = to_screen(world_pos);
        let hit_rect =
            Rect::from_center_size(pos + Vec2::new(0.0, 12.0), Vec2::new(card_w, card_h));
        let resp = ui.interact(
            hit_rect,
            ui.id().with(("node", &ch.id)),
            Sense::click_and_drag(),
        );

        if resp.drag_started() {
            state.dragging_node = Some(ch.id.clone());
            state.selection = GraphSelection::Character(ch.id.clone());
            node_interacted = true;
        }
        if resp.dragged() && state.dragging_node.as_deref() == Some(&ch.id) {
            let delta = resp.drag_delta() / state.zoom;
            if let Some(p) = state.positions.get_mut(&ch.id) {
                *p += delta;
            }
            node_interacted = true;
        }
        if resp.drag_stopped() && state.dragging_node.as_deref() == Some(&ch.id) {
            state.dragging_node = None;
        }
        if resp.clicked() {
            state.selection = GraphSelection::Character(ch.id.clone());
            node_interacted = true;
        }

        let is_selected = matches!(&state.selection, GraphSelection::Character(id) if id == &ch.id);
        let node_active = !has_filter || active_nodes.contains(&ch.id);
        let f_color = faction_color(&ch.faction);
        let ring_color = if is_selected {
            AMBER
        } else if resp.hovered() {
            TEXT
        } else if node_active {
            f_color
        } else {
            BORDER
        };

        let name_color = if node_active { TEXT } else { MUTED };
        let vi = if ch.vi.trim().is_empty() {
            &ch.zh
        } else {
            &ch.vi
        };
        let vi_width = painter
            .layout_no_wrap(vi.to_owned(), FontId::proportional(12.5), name_color)
            .size()
            .x;
        let zh_width = painter
            .layout_no_wrap(ch.zh.clone(), FontId::proportional(10.5), MUTED)
            .size()
            .x;
        let plate_w = card_w.max(vi_width.max(zh_width) + 22.0);
        let plate = Rect::from_center_size(
            pos + Vec2::new(0.0, node_r + 18.0),
            Vec2::new(plate_w, 34.0),
        );
        let plate_alpha = if node_active { 235 } else { 90 };
        painter.rect_filled(
            plate,
            CornerRadius::same(8),
            Color32::from_rgba_unmultiplied(SURFACE.r(), SURFACE.g(), SURFACE.b(), plate_alpha),
        );
        painter.rect_stroke(
            plate,
            CornerRadius::same(8),
            Stroke::new(if is_selected { 1.6_f32 } else { 1.0_f32 }, ring_color),
            StrokeKind::Middle,
        );

        let avatar_rect = Rect::from_center_size(pos, Vec2::splat(node_r * 2.0));
        let img_path = project_dir.and_then(|dir| ch.portraits.first().map(|p| dir.join(&p.path)));
        let tex = portraits.get_or_create(
            ui.ctx(),
            &ch.id,
            img_path.as_deref(),
            &ch.faction,
            ch.gender == "female",
        );
        let tint = if node_active {
            Color32::WHITE
        } else {
            Color32::from_rgba_unmultiplied(180, 180, 180, 90)
        };
        painter.image(
            tex.id(),
            avatar_rect,
            Rect::from_min_max(Pos2::ZERO, Pos2::new(1.0, 1.0)),
            tint,
        );
        painter.rect_stroke(
            avatar_rect,
            CornerRadius::same(10),
            Stroke::new(if is_selected { 2.6_f32 } else { 1.8_f32 }, ring_color),
            StrokeKind::Middle,
        );

        if ch.locked {
            let dot_pos = avatar_rect.right_top() + Vec2::new(-5.0, 5.0);
            painter.circle_filled(dot_pos, 5.5, BACKDROP);
            painter.circle_filled(dot_pos, 3.8, AMBER);
        }

        painter.text(
            plate.center() + Vec2::new(0.0, -6.0),
            Align2::CENTER_CENTER,
            vi,
            FontId::proportional(12.5),
            name_color,
        );
        painter.text(
            plate.center() + Vec2::new(0.0, 8.0),
            Align2::CENTER_CENTER,
            &ch.zh,
            FontId::proportional(10.5),
            if node_active { f_color } else { MUTED },
        );
    }

    if !node_interacted && state.dragging_node.is_none() && canvas_resp.dragged() {
        state.pan += canvas_resp.drag_delta();
    }
    if !node_interacted && canvas_resp.clicked() {
        state.selection = GraphSelection::None;
    }
}
