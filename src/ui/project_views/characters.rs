use super::*;

impl DubbingApp {
    pub(super) fn show_characters_tab(&mut self, ui: &mut Ui) {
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

                ScrollArea::vertical()
                    .id_salt("char_inspector_scroll")
                    .show(ui, |ui| {
                        let portraits = &mut self.portraits;
                        let new_alias_input = &mut self.new_alias_input;
                        let proj_dir = self.active_project_dir.clone();
                        let portrait_slots = &mut self.char_portrait_slot;
                        let Some(bible) = &mut self.active_bible else {
                            return;
                        };
                        let Some(ch) = bible.characters.iter_mut().find(|c| c.id == selected_id)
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
                                    if ch.vi.trim().is_empty() {
                                        &ch.zh
                                    } else {
                                        &ch.vi
                                    },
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
                                        portrait_slots
                                            .insert(ch.id.clone(), (slot + 1) % ch.portraits.len());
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
                                    .add(
                                        egui::TextEdit::singleline(&mut ch.vi).desired_width(155.0),
                                    )
                                    .changed()
                                {
                                    changed = true;
                                }
                            });
                            ui.vertical(|ui| {
                                ui.label(muted("Chữ Hán", 11.5));
                                if ui
                                    .add(
                                        egui::TextEdit::singleline(&mut ch.zh).desired_width(145.0),
                                    )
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
                                    .add(
                                        egui::TextEdit::singleline(&mut ch.faction)
                                            .desired_width(155.0),
                                    )
                                    .changed()
                                {
                                    changed = true;
                                }
                            });
                            ui.vertical(|ui| {
                                ui.label(muted("Cấp bậc", 11.5));
                                if ui
                                    .add(
                                        egui::TextEdit::singleline(&mut ch.tier)
                                            .desired_width(145.0),
                                    )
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
}
