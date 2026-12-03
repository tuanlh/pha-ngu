use std::time::{Duration, Instant};

use eframe::egui::{self, Align, Color32, Frame, Layout, Margin, Stroke};
use thuyet_minh::{Voice, VoiceGender, VoicePreferences};

use super::copy;
use super::theme::{ALERT, AMBER, BACKDROP, BORDER, Icon, SURFACE, button, heading};
use super::worker::{Request, Worker};

enum Playback {
    Starting(String),
    Playing { id: String, until: Instant },
}

pub struct VoiceDialog {
    pub loading: bool,
    pub saving: bool,
    pub male_selection: Option<String>,
    pub female_selection: Option<String>,
    pub error: Option<String>,
    active_tab: VoiceGender,
    playback: Option<Playback>,
    reveal_selection: bool,
}

impl VoiceDialog {
    pub fn new() -> Self {
        Self {
            loading: true,
            saving: false,
            male_selection: None,
            female_selection: None,
            error: None,
            active_tab: VoiceGender::Male,
            playback: None,
            reveal_selection: true,
        }
    }

    pub fn preview_started(&mut self, id: String, outcome: Result<Duration, String>) {
        if !matches!(&self.playback, Some(Playback::Starting(active)) if *active == id) {
            return;
        }
        self.playback = match outcome {
            Ok(duration) => Some(Playback::Playing {
                id,
                until: Instant::now() + duration,
            }),
            Err(error) => {
                self.error = Some(error);
                None
            }
        };
    }

    pub fn show(&mut self, ctx: &egui::Context, voices: &[Voice], worker: &Worker) -> bool {
        if let Some(Playback::Playing { until, .. }) = &self.playback {
            if let Some(remaining) = until.checked_duration_since(Instant::now()) {
                ctx.request_repaint_after(remaining);
            } else {
                self.playback = None;
            }
        }
        let modal = egui::Modal::new(egui::Id::new("voice_settings"))
            .backdrop_color(Color32::from_black_alpha(155))
            .frame(
                Frame::new()
                    .fill(SURFACE)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .corner_radius(15.0)
                    .inner_margin(Margin::same(23)),
            )
            .show(ctx, |ui| {
                let width = (ctx.content_rect().width() - 84.0).clamp(260.0, 535.0);
                ui.set_width(width);
                ui.label(heading("Cài đặt nâng cao", 31.0));
                ui.label(copy(
                    "Chọn riêng giọng nam và giọng nữ tiếng Việt cho phim Trung Quốc.",
                    16.0,
                ));
                ui.add_space(11.0);

                if self.loading {
                    ui.horizontal(|ui| {
                        ui.spinner();
                        ui.label(copy("Đang tải danh sách giọng…", 15.0));
                    });
                } else if voices.is_empty() && self.error.is_none() {
                    ui.label(copy("Chưa có giọng thuyết minh để chọn.", 15.0));
                } else {
                    let male_name = self
                        .male_selection
                        .as_deref()
                        .and_then(|id| voices.iter().find(|v| v.id == id))
                        .map_or("Chưa chọn", |v| v.name.as_str());
                    let female_name = self
                        .female_selection
                        .as_deref()
                        .and_then(|id| voices.iter().find(|v| v.id == id))
                        .map_or("Chưa chọn", |v| v.name.as_str());

                    ui.columns(2, |columns| {
                        self.gender_tab(&mut columns[0], VoiceGender::Male, "Giọng Nam", male_name);
                        self.gender_tab(
                            &mut columns[1],
                            VoiceGender::Female,
                            "Giọng Nữ",
                            female_name,
                        );
                    });
                    ui.add_space(10.0);

                    let filtered: Vec<&Voice> = voices
                        .iter()
                        .filter(|voice| voice.gender == self.active_tab)
                        .collect();
                    if filtered.is_empty() {
                        let empty_msg = match self.active_tab {
                            VoiceGender::Male => "Chưa có giọng nam để chọn.",
                            VoiceGender::Female => "Chưa có giọng nữ để chọn.",
                        };
                        ui.label(copy(empty_msg, 15.0));
                    } else {
                        egui::ScrollArea::vertical()
                            .id_salt(("voice_rows", self.active_tab as u8))
                            .max_height((ctx.content_rect().height() - 340.0).clamp(120.0, 300.0))
                            .show(ui, |ui| {
                                ui.spacing_mut().item_spacing.y = 6.0;
                                for voice in filtered {
                                    ui.push_id(&voice.id, |ui| self.row(ui, voice, worker));
                                }
                                self.reveal_selection = false;
                            });
                    }
                }

                if let Some(error) = &self.error {
                    ui.add_space(5.0);
                    ui.label(egui::RichText::new(error).size(15.0).color(ALERT));
                }
                ui.add_space(12.0);
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let save = if self.saving {
                        "Đang lưu…"
                    } else {
                        "Lưu cài đặt"
                    };
                    let enabled = !self.loading
                        && !self.saving
                        && self.male_selection.is_some()
                        && self.female_selection.is_some();
                    if button(ui, Icon::Check, save, true, enabled)
                        && let (Some(male), Some(female)) =
                            (self.male_selection.clone(), self.female_selection.clone())
                    {
                        self.error = None;
                        self.saving =
                            worker.send(Request::SaveVoices(VoicePreferences { male, female }));
                        if !self.saving {
                            self.error =
                                Some("Không lưu được cài đặt. Hãy mở lại ứng dụng.".into());
                        }
                    }
                    button(ui, Icon::Close, "Hủy", false, !self.saving)
                })
                .inner
            });
        !self.saving && (modal.inner || modal.should_close())
    }

    fn gender_tab(
        &mut self,
        ui: &mut egui::Ui,
        gender: VoiceGender,
        title: &str,
        selected_name: &str,
    ) {
        let active = self.active_tab == gender;
        let stroke = if active {
            Stroke::new(1.5_f32, AMBER)
        } else {
            Stroke::new(1.0_f32, BORDER)
        };
        let response = Frame::new()
            .fill(BACKDROP)
            .stroke(stroke)
            .corner_radius(8.0)
            .inner_margin(Margin::symmetric(12, 8))
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.vertical(|ui| {
                    ui.spacing_mut().item_spacing.y = 2.0;
                    let title_text = if active {
                        heading(title, 16.0).color(AMBER)
                    } else {
                        heading(title, 16.0)
                    };
                    ui.label(title_text);
                    ui.label(copy(selected_name, 13.0));
                });
            })
            .response;
        let click = ui.interact(
            response.rect,
            ui.id().with(("voice_tab", gender as u8)),
            egui::Sense::click(),
        );
        if !self.saving && click.hovered() {
            ui.ctx().set_cursor_icon(egui::CursorIcon::PointingHand);
        }
        if !self.saving && click.clicked() && self.active_tab != gender {
            self.active_tab = gender;
            self.reveal_selection = true;
        }
    }

    fn row(&mut self, ui: &mut egui::Ui, voice: &Voice, worker: &Worker) {
        let selected = match voice.gender {
            VoiceGender::Male => self.male_selection.as_deref() == Some(&voice.id),
            VoiceGender::Female => self.female_selection.as_deref() == Some(&voice.id),
        };
        Frame::new()
            .fill(BACKDROP)
            .stroke(Stroke::new(1.0_f32, if selected { AMBER } else { BORDER }))
            .corner_radius(8.0)
            .inner_margin(Margin::symmetric(12, 3))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    let radio = ui.add_enabled(
                        !self.saving,
                        egui::RadioButton::new(selected, heading(&voice.name, 17.0)),
                    );
                    if self.reveal_selection && selected {
                        radio.scroll_to_me(Some(Align::Center));
                    }
                    if radio.clicked() {
                        match voice.gender {
                            VoiceGender::Male => self.male_selection = Some(voice.id.clone()),
                            VoiceGender::Female => self.female_selection = Some(voice.id.clone()),
                        }
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let playing = matches!(&self.playback, Some(Playback::Playing { id, .. }) if *id == voice.id);
                        let starting = matches!(&self.playback, Some(Playback::Starting(id)) if *id == voice.id);
                        let (icon, title) = if playing {
                            (Icon::Stop, "Dừng")
                        } else if starting {
                            (Icon::Wave, "Đang mở…")
                        } else {
                            (Icon::Play, "Nghe thử")
                        };
                        if button(ui, icon, title, false, !self.saving && !starting) {
                            self.error = None;
                            if playing {
                                self.playback = None;
                                let _ = worker.send(Request::StopVoice);
                            } else if worker.send(Request::PlayVoice {
                                id: voice.id.clone(),
                                sample: voice.sample.clone(),
                            }) {
                                self.playback = Some(Playback::Starting(voice.id.clone()));
                            } else {
                                self.error = Some("Không phát được giọng nghe thử.".into());
                            }
                        }
                    });
                });
            });
    }
}
