use super::*;

impl DubbingApp {
    pub(super) fn show_graph_tab(&mut self, ui: &mut Ui) {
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
                            let img_path = self
                                .active_project_dir
                                .as_deref()
                                .and_then(|dir| ch.portraits.first().map(|p| dir.join(&p.path)));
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
                                .selectable_label(
                                    false,
                                    format!("↔ {oname} [{}]", rel.relation_type),
                                )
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

                        ScrollArea::vertical()
                            .id_salt("rel_insp_scroll")
                            .show(ui, |ui| {
                                let rel = &mut bible.relationships[idx];
                                right_aligned_row(
                                    ui,
                                    |ui| {
                                        ui.vertical(|ui| {
                                            ui.label(heading(
                                                &format!("{name_a} ↔ {name_b}"),
                                                16.0,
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
                                                    "Đã khóa"
                                                } else {
                                                    "Chưa khóa"
                                                },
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
}
