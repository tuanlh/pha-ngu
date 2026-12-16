use std::time::{Duration, Instant};

use eframe::egui::{self, Align, Color32, Frame, Layout, Margin, Stroke};
use thuyet_minh::{CloudCheck, CloudFormat, CloudSettings, Voice, VoiceGender};

use super::copy;
use super::theme::{ALERT, AMBER, BACKDROP, BORDER, GOOD, Icon, SURFACE, button, heading};
use super::worker::{Request, Worker};

enum Playback {
    Starting(String),
    Playing { id: String, until: Instant },
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Section {
    Voices,
    Cloud,
}

#[derive(Clone, PartialEq, Eq)]
enum CloudPrompt {
    Required,
    Error(String),
}

/// What the dialog is for: the settings page, or choosing another voice for a finished video.
enum Purpose {
    Settings,
    Revoice { job: String, current: String },
}

/// What the caller does after a frame of the dialog.
pub enum Outcome {
    Open,
    Close,
    /// Close the dialog and run the finished job again from the voice step with this voice.
    Revoice {
        job: String,
        voice: String,
    },
}

pub struct VoiceDialog {
    pub loading: bool,
    /// Cloud translation settings being edited; None until loaded.
    pub cloud: Option<CloudSettings>,
    pub cloud_error: Option<String>,
    pub checking: bool,
    pub check: Option<Result<CloudCheck, String>>,
    section: Section,
    cloud_prompt: Option<CloudPrompt>,
    show_key: bool,
    pub saving: bool,
    pub selection: Option<String>,
    pub error: Option<String>,
    playback: Option<Playback>,
    reveal_selection: bool,
    purpose: Purpose,
}

impl VoiceDialog {
    pub fn new() -> Self {
        Self::with_purpose(Purpose::Settings)
    }

    pub fn cloud() -> Self {
        let mut dialog = Self::with_purpose(Purpose::Settings);
        dialog.section = Section::Cloud;
        dialog
    }

    pub fn cloud_required() -> Self {
        let mut dialog = Self::cloud();
        dialog.cloud_prompt = Some(CloudPrompt::Required);
        dialog
    }

    pub fn cloud_error(detail: String) -> Self {
        let mut dialog = Self::cloud();
        dialog.cloud_prompt = Some(CloudPrompt::Error(detail));
        dialog
    }

    /// Choosing another narrator for the finished job `job`, which is read with `current` now.
    pub fn revoice(job: String, current: String) -> Self {
        let mut dialog = Self::with_purpose(Purpose::Revoice {
            job,
            current: current.clone(),
        });
        dialog.selection = Some(current);
        dialog
    }

    fn with_purpose(purpose: Purpose) -> Self {
        Self {
            loading: true,
            cloud: None,
            cloud_error: None,
            checking: false,
            check: None,
            section: Section::Voices,
            cloud_prompt: None,
            show_key: false,
            saving: false,
            selection: None,
            error: None,
            playback: None,
            reveal_selection: true,
            purpose,
        }
    }

    pub fn is_revoice(&self) -> bool {
        matches!(self.purpose, Purpose::Revoice { .. })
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

    pub fn show(&mut self, ctx: &egui::Context, voices: &[Voice], worker: &Worker) -> Outcome {
        if let Some(Playback::Playing { until, .. }) = &self.playback {
            if let Some(remaining) = until.checked_duration_since(Instant::now()) {
                ctx.request_repaint_after(remaining);
            } else {
                self.playback = None;
            }
        }
        let mut outcome = Outcome::Open;
        let revoice = self.is_revoice();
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
                ui.label(heading(
                    if revoice {
                        "Đổi giọng đọc"
                    } else if self.cloud_prompt.is_some() {
                        "Cấu hình API dịch cloud"
                    } else {
                        "Cài đặt"
                    },
                    31.0,
                ));
                if !revoice {
                    ui.horizontal(|ui| {
                        for (section, title) in [
                            (Section::Voices, "Giọng đọc"),
                            (Section::Cloud, "Dịch bằng cloud"),
                        ] {
                            let text = if self.section == section {
                                heading(title, 17.0).color(AMBER)
                            } else {
                                heading(title, 17.0)
                            };
                            if ui
                                .add_enabled(
                                    !self.saving,
                                    egui::Button::selectable(self.section == section, text),
                                )
                                .clicked()
                            {
                                self.section = section;
                            }
                        }
                    });
                }
                ui.add_space(8.0);

                if self.section == Section::Cloud && !revoice {
                    let max_height = (ctx.content_rect().height() - 250.0).clamp(180.0, 440.0);
                    self.cloud_section(ui, worker, max_height);
                } else if self.loading {
                    ui.horizontal(|ui| {
                        ui.spinner();
                        ui.label(copy("Đang tải danh sách giọng…", 15.0));
                    });
                } else if voices.is_empty() && self.error.is_none() {
                    ui.label(copy("Chưa có giọng thuyết minh để chọn.", 15.0));
                } else {
                    ui.label(copy(
                        if revoice {
                            "Chọn giọng khác để đọc lại. Chỉ bước giọng đọc, trộn âm và xuất video chạy lại; \
                             bản dịch và các bước trước được giữ nguyên, video cũ vẫn còn."
                        } else {
                            "Chọn một giọng đọc tiếng Việt cho cả phim. App vẫn nhận diện nam và nữ để dịch \
                             đúng cách xưng hô."
                        },
                        15.0,
                    ));
                    ui.add_space(8.0);
                    egui::ScrollArea::vertical()
                        .id_salt("voice_rows")
                        .max_height((ctx.content_rect().height() - 340.0).clamp(120.0, 320.0))
                        .show(ui, |ui| {
                            ui.spacing_mut().item_spacing.y = 6.0;
                            for (gender, title) in [
                                (VoiceGender::Male, "Giọng nam"),
                                (VoiceGender::Female, "Giọng nữ"),
                            ] {
                                if !voices.iter().any(|voice| voice.gender == gender) {
                                    continue;
                                }
                                ui.label(heading(title, 15.0));
                                for voice in voices.iter().filter(|voice| voice.gender == gender) {
                                    ui.push_id(&voice.id, |ui| self.row(ui, voice, worker));
                                }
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
                    if let Purpose::Revoice { job, current } = &self.purpose {
                        let chosen = self
                            .selection
                            .clone()
                            .filter(|voice| voice != current && !self.loading);
                        if button(ui, Icon::Arrow, "Tạo lại với giọng này", true, chosen.is_some())
                            && let Some(voice) = chosen
                        {
                            outcome = Outcome::Revoice {
                                job: job.clone(),
                                voice,
                            };
                        }
                        button(ui, Icon::Close, "Hủy", false, true)
                    } else {
                        let save = if self.saving {
                            "Đang kiểm tra & lưu…"
                        } else if self.cloud_prompt.is_some() {
                            "Lưu & tiếp tục"
                        } else {
                            "Lưu cài đặt"
                        };
                        // Without a voice list (e.g. TTS assets missing) the cloud settings can still be saved.
                        let enabled = !self.loading
                            && !self.saving
                            && self.cloud.is_some()
                            && (self.selection.is_some() || voices.is_empty());
                        if button(ui, Icon::Check, save, true, enabled)
                            && let Some(cloud) = self.cloud.clone()
                        {
                            self.error = None;
                            let force_cloud_check = self.cloud_prompt.is_some();
                            if force_cloud_check
                                && let Err(err) = cloud.normalized().validate()
                            {
                                self.error = Some(err.to_string());
                            } else {
                                self.saving = worker.send(Request::SaveSettings {
                                    voice: self.selection.clone(),
                                    cloud,
                                    force_cloud_check,
                                });
                                if !self.saving {
                                    self.error =
                                        Some("Không lưu được cài đặt. Hãy mở lại ứng dụng.".into());
                                }
                            }
                        }
                        button(ui, Icon::Close, "Hủy", false, !self.saving)
                    }
                })
                .inner
            });
        match outcome {
            Outcome::Open if !self.saving && (modal.inner || modal.should_close()) => {
                Outcome::Close
            }
            other => other,
        }
    }

    fn cloud_section(&mut self, ui: &mut egui::Ui, worker: &Worker, max_height: f32) {
        egui::ScrollArea::vertical()
            .id_salt("cloud_section")
            .max_height(max_height)
            .show(ui, |ui| {
                self.cloud_section_body(ui, worker);
            });
    }

    fn cloud_section_body(&mut self, ui: &mut egui::Ui, worker: &Worker) {
        if let Some(prompt) = &self.cloud_prompt {
            let (stroke_color, title, body) = match prompt {
                CloudPrompt::Required => (
                    AMBER,
                    "Bắt buộc cấu hình API dịch cloud trước khi thuyết minh".to_owned(),
                    "Hãy nhập Base URL, API key và tên model bên dưới rồi bấm Lưu & tiếp tục."
                        .to_owned(),
                ),
                CloudPrompt::Error(detail) => (
                    ALERT,
                    "API dịch cloud gặp lỗi hoặc đã hết hạn mức".to_owned(),
                    format!(
                        "{detail}\nHãy kiểm tra lại hoặc đổi sang API key / nhà cung cấp khác rồi bấm Lưu & tiếp tục."
                    ),
                ),
            };
            Frame::new()
                .fill(BACKDROP)
                .stroke(Stroke::new(1.0_f32, stroke_color))
                .corner_radius(8.0)
                .inner_margin(Margin::symmetric(12, 10))
                .show(ui, |ui| {
                    ui.label(heading(&title, 15.0).color(stroke_color));
                    ui.label(copy(&body, 13.5));
                });
            ui.add_space(8.0);
        }
        Frame::new()
            .fill(BACKDROP)
            .stroke(Stroke::new(1.0_f32, BORDER))
            .corner_radius(8.0)
            .inner_margin(Margin::symmetric(12, 10))
            .show(ui, |ui| {
                ui.label(heading("Tại sao không dùng model nhỏ chạy trên máy?", 14.0));
                ui.label(copy(
                    "Model nhỏ 7B–14B chạy local thường giới hạn ngữ cảnh, dễ loạn xưng hô, lệch tên nhân vật \
                     và dịch thô (~21% lỗi nặng/trung bình). Dịch bằng cloud với Film Bible và đọc khung hình \
                     giảm lỗi xuống ~1,3%, chi phí rất thấp (~0,22–0,28 USD mỗi tập 30 phút với DeepSeek V4.1 Flash). \
                     Chỉ lời thoại dạng chữ (và khung hình tĩnh 768px khi nhận diện người nói) được gửi đi; \
                     video và âm thanh gốc ở lại máy.",
                    13.5,
                ));
            });
        ui.add_space(8.0);
        ui.label(copy(
            "Bước dịch và nhận diện người nói chạy trên model cloud (tương thích OpenAI hoặc Anthropic).",
            14.0,
        ));
        ui.add_space(8.0);
        let Some(cloud) = self.cloud.as_mut() else {
            if let Some(error) = &self.cloud_error {
                ui.label(egui::RichText::new(error).size(15.0).color(ALERT));
            } else {
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label(copy("Đang đọc cấu hình…", 15.0));
                });
            }
            return;
        };
        let editable = !self.saving && !self.checking;
        egui::Grid::new("cloud_settings")
            .num_columns(2)
            .spacing([12.0, 9.0])
            .show(ui, |ui| {
                ui.label(heading("Base URL", 15.0));
                ui.add_enabled(
                    editable,
                    egui::TextEdit::singleline(&mut cloud.base_url)
                        .hint_text("https://api.example.com")
                        .desired_width(300.0),
                );
                ui.end_row();

                ui.label(heading("API key", 15.0));
                ui.horizontal(|ui| {
                    ui.add_enabled(
                        editable,
                        egui::TextEdit::singleline(&mut cloud.api_key)
                            .password(!self.show_key)
                            .desired_width(232.0),
                    );
                    ui.checkbox(&mut self.show_key, "Hiện");
                });
                ui.end_row();

                ui.label(heading("Model", 15.0));
                ui.horizontal(|ui| {
                    ui.add_enabled(
                        editable,
                        egui::TextEdit::singleline(&mut cloud.model).desired_width(232.0),
                    );
                    let models = match &self.check {
                        Some(Ok(check)) => check.models.as_slice(),
                        _ => &[],
                    };
                    if !models.is_empty() {
                        ui.add_enabled_ui(editable, |ui| {
                            egui::ComboBox::from_id_salt("cloud_models")
                                .selected_text("Chọn")
                                .width(60.0)
                                .show_ui(ui, |ui| {
                                    for model in models {
                                        ui.selectable_value(&mut cloud.model, model.clone(), model);
                                    }
                                });
                        });
                    }
                });
                ui.end_row();

                ui.label(heading("Request đồng thời", 15.0));
                ui.add_enabled(
                    editable,
                    egui::DragValue::new(&mut cloud.max_concurrent)
                        .range(1..=thuyet_minh::cloud::MAX_CONCURRENT_LIMIT),
                )
                .on_hover_text("Giới hạn số request gửi cùng lúc trên cả máy.");
                ui.end_row();
            });
        ui.add_space(10.0);
        ui.horizontal(|ui| {
            let title = if self.checking {
                "Đang kiểm tra…"
            } else {
                "Kiểm tra kết nối"
            };
            if button(ui, Icon::Wave, title, false, editable) {
                let settings = cloud.normalized();
                match settings.validate() {
                    Ok(()) => {
                        self.checking = worker.send(Request::CheckCloud(settings));
                        self.check = None;
                    }
                    Err(error) => self.check = Some(Err(error.to_string())),
                }
            }
            if self.checking {
                ui.spinner();
            }
        });
        let format = match &self.check {
            Some(Ok(check)) if check.ok => CloudFormat::from_detected(&check.format),
            _ => cloud.format,
        };
        ui.label(copy(
            &format!(
                "Định dạng API: {} (tự nhận diện khi kiểm tra). Khi lưu, app kiểm tra API trước rồi mới lưu.",
                format.label()
            ),
            13.0,
        ));
        match &self.check {
            Some(Ok(check)) => {
                let color = if check.ok { GOOD } else { ALERT };
                ui.label(egui::RichText::new(&check.message).size(14.0).color(color));
            }
            Some(Err(error)) => {
                ui.label(egui::RichText::new(error).size(14.0).color(ALERT));
            }
            None => {}
        }
    }

    fn row(&mut self, ui: &mut egui::Ui, voice: &Voice, worker: &Worker) {
        let selected = self.selection.as_deref() == Some(&voice.id);
        let current =
            matches!(&self.purpose, Purpose::Revoice { current, .. } if *current == voice.id);
        Frame::new()
            .fill(BACKDROP)
            .stroke(Stroke::new(1.0_f32, if selected { AMBER } else { BORDER }))
            .corner_radius(8.0)
            .inner_margin(Margin::symmetric(12, 3))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    let label = if current {
                        format!("{} (đang dùng)", voice.name)
                    } else {
                        voice.name.clone()
                    };
                    let radio = ui.add_enabled(
                        !self.saving,
                        egui::RadioButton::new(selected, heading(&label, 17.0)),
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn voice_dialog_constructors_set_expected_section_and_prompt() {
        let voices = VoiceDialog::new();
        assert!(voices.section == Section::Voices);
        assert!(voices.cloud_prompt.is_none());

        let cloud = VoiceDialog::cloud();
        assert!(cloud.section == Section::Cloud);
        assert!(cloud.cloud_prompt.is_none());

        let required = VoiceDialog::cloud_required();
        assert!(required.section == Section::Cloud);
        assert!(matches!(required.cloud_prompt, Some(CloudPrompt::Required)));

        let err = VoiceDialog::cloud_error("HTTP 402: quota".into());
        assert!(err.section == Section::Cloud);
        assert!(matches!(
            err.cloud_prompt,
            Some(CloudPrompt::Error(ref msg)) if msg == "HTTP 402: quota"
        ));
    }
}
