use super::*;

impl DubbingApp {
    pub(super) fn show_bible_tab(&mut self, ui: &mut Ui) {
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
                let Some(bible) = &mut self.active_bible else {
                    return;
                };
                let mut changed = false;
                ScrollArea::vertical().show(ui, |ui| {
                    let summary_label = ui.label(heading("Tóm tắt tích lũy toàn phim", 16.0));
                    ui.add_space(4.0);
                    if ui
                        .add(
                            egui::TextEdit::multiline(&mut bible.story_memory.rolling_summary)
                                .desired_rows(4)
                                .desired_width(f32::INFINITY),
                        )
                        .labelled_by(summary_label.id)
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
                        !self.new_gloss_zh.trim().is_empty()
                            && !self.new_gloss_vi.trim().is_empty(),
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
}
