use std::time::{Duration, Instant};

use eframe::egui::{self, Align, Color32, Frame, Layout, Margin, Stroke};
use thuyet_minh::Voice;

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
    pub selection: Option<String>,
    pub error: Option<String>,
    playback: Option<Playback>,
    reveal_selection: bool,
}

impl VoiceDialog {
    pub fn new() -> Self {
        Self {
            loading: true,
            saving: false,
            selection: None,
            error: None,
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
                    "Chọn một giọng tiếng Việt cho các video tiếp theo.",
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
                    egui::ScrollArea::vertical()
                        .id_salt("voice_rows")
                        .max_height((ctx.content_rect().height() - 290.0).clamp(120.0, 340.0))
                        .show(ui, |ui| {
                            ui.spacing_mut().item_spacing.y = 6.0;
                            for voice in voices {
                                ui.push_id(&voice.id, |ui| self.row(ui, voice, worker));
                            }
                            self.reveal_selection = false;
                        });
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
                    let enabled = !self.loading && !self.saving && self.selection.is_some();
                    if button(ui, Icon::Check, save, true, enabled)
                        && let Some(selection) = self.selection.clone()
                    {
                        self.error = None;
                        self.saving = worker.send(Request::SaveVoice(selection));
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

    fn row(&mut self, ui: &mut egui::Ui, voice: &Voice, worker: &Worker) {
        let selected = self.selection.as_deref() == Some(&voice.id);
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
                        self.selection = Some(voice.id.clone());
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
