use std::sync::{
    Arc,
    atomic::{AtomicBool, Ordering},
};
use std::time::{Duration, Instant};

use eframe::egui::{self, Align, Color32, Frame, Layout, Margin, Stroke};
use thuyet_minh::{AgyAction, AgyState, CloudCheck, CloudSettings, Voice, VoiceGender};

use super::copy;
use super::theme::{ALERT, AMBER, BACKDROP, BORDER, GOOD, Icon, SURFACE, button, heading};
use super::worker::{Request, Worker};

pub(super) const SELF_EDIT: &str = "Dịch và tự biên tập";
pub(super) const CHAT: &str = "Chat nhiều lượt";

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

impl Drop for VoiceDialog {
    fn drop(&mut self) {
        if let Some((cancel, _)) = &self.check_task {
            cancel.store(true, Ordering::Release);
        }
    }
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
    check_task: Option<(Arc<AtomicBool>, Option<AgyAction>)>,
    pub(super) check: Option<Result<CloudCheck, String>>,
    checked_mode: Option<(String, bool)>,
    section: Section,
    cloud_prompt: Option<CloudPrompt>,
    auto_checked_agy: bool,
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
            check_task: None,
            check: None,
            checked_mode: None,
            section: Section::Voices,
            cloud_prompt: None,
            auto_checked_agy: false,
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
                        "Khôi phục kết nối Antigravity"
                    } else {
                        "Cài đặt"
                    },
                    31.0,
                ));
                if !revoice && self.cloud_prompt.is_none() {
                    ui.horizontal(|ui| {
                        for (section, title) in [
                            (Section::Voices, "Giọng đọc"),
                            (Section::Cloud, "Antigravity (agy)"),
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
                        let checking_cloud = self.section == Section::Cloud;
                        let saving_recovery = self.cloud_prompt.is_some();
                        let enabled = !self.loading
                            && !self.saving
                            && (!saving_recovery || checking_cloud)
                            && (!checking_cloud || self.current_model_is_ready())
                            && (self.selection.is_some() || voices.is_empty());
                        if button(ui, Icon::Check, save, true, enabled)
                        {
                            self.error = None;
                                let cloud = match (checking_cloud, &self.cloud, &self.check) {
                                    (true, Some(settings), Some(Ok(check))) => {
                                        Some((settings.clone(), check.clone()))
                                    }
                                    _ => None,
                                };
                                self.saving = worker.send(Request::SaveSettings {
                                    voice: self.selection.clone(),
                                    cloud,
                                });
                                if !self.saving {
                                    self.error =
                                        Some("Không lưu được cài đặt. Hãy mở lại ứng dụng.".into());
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
        if self.cloud.is_none() {
            if let Some(error) = &self.cloud_error {
                ui.label(egui::RichText::new(error).size(15.0).color(ALERT));
            } else {
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label(copy("Đang đọc cấu hình…", 15.0));
                });
            }
            return;
        }
        if !self.auto_checked_agy {
            self.auto_checked_agy = true;
            self.start_check(worker, None);
        }
        self.connection_card(ui, worker);
        ui.add_space(8.0);
        let editable = !self.saving && self.check_task.is_none();
        let cloud = self.cloud.as_mut().unwrap();
        let model_labels: Vec<(String, String)> = match &self.check {
            Some(Ok(check)) if !check.model_labels.is_empty() => check.model_labels.clone(),
            Some(Ok(check)) if !check.models.is_empty() => check
                .models
                .iter()
                .map(|m| (m.clone(), m.clone()))
                .collect(),
            _ => vec![(cloud.model.clone(), cloud.model.clone())],
        };
        let current_label = model_labels
            .iter()
            .find(|(slug, _)| slug == &cloud.model)
            .map(|(_, label)| label.clone())
            .unwrap_or_else(|| cloud.model.clone());

        egui::Grid::new("cloud_settings")
            .num_columns(2)
            .spacing([12.0, 9.0])
            .show(ui, |ui| {
                ui.label(heading("Model", 15.0));
                ui.add_enabled_ui(editable, |ui| {
                    egui::ComboBox::from_id_salt("agy_models")
                        .selected_text(&current_label)
                        .width(290.0)
                        .show_ui(ui, |ui| {
                            for (slug, label) in &model_labels {
                                ui.selectable_value(&mut cloud.model, slug.clone(), label);
                            }
                        });
                });
                ui.end_row();

                ui.label(heading("Cách dịch", 15.0));
                ui.add_enabled_ui(editable, |ui| {
                    ui.selectable_value(&mut cloud.autonomous, true, SELF_EDIT);
                    ui.selectable_value(&mut cloud.autonomous, false, CHAT);
                });
                ui.end_row();
                if !cloud.autonomous {
                    ui.label(heading("Luồng Chat", 15.0));
                    ui.add_enabled_ui(editable, |ui| {
                        ui.add(
                            egui::DragValue::new(&mut cloud.max_concurrent)
                                .range(1..=thuyet_minh::cloud::MAX_CONCURRENT_LIMIT),
                        );
                        ui.label(copy("1–4 luồng song song, mặc định 2", 14.0));
                    });
                    ui.end_row();
                }
            });
        ui.add_space(6.0);
        if cloud.autonomous {
            ui.label(copy("AGY dịch rồi đọc lại toàn bộ lời thoại trong cùng một phiên. Khi bật Vision, AGY tự chọn bảng ảnh 4×4 để đối chiếu từng cảnh.", 14.0));
            ui.add_space(3.0);
            ui.label(copy("AGY có toàn quyền tài khoản Windows hiện tại, kể cả chạy lệnh và truy cập tệp ngoài thư mục video.", 13.0).color(AMBER));
        } else {
            ui.label(copy("Chat có thể dịch nhiều đoạn song song. Bạn có thể chọn thể loại trên màn hình chọn video.", 14.0));
        }
        if let Some(Ok(check)) = &self.check
            && !check.usage.is_empty()
        {
            ui.add_space(6.0);
            Frame::new()
                .fill(BACKDROP)
                .stroke(Stroke::new(1.0_f32, BORDER))
                .corner_radius(8.0)
                .inner_margin(Margin::symmetric(12, 8))
                .show(ui, |ui| {
                    ui.set_min_width(ui.available_width());
                    ui.label(heading("Hạn mức Antigravity còn lại", 13.5));
                    for item in &check.usage {
                        let pool = match item.pool.as_str() {
                            "Gemini Models" => "Các model Gemini",
                            "Claude and GPT models" => "Các model Claude và GPT",
                            other => other,
                        };
                        let period = match item.label.as_str() {
                            "Five Hour Limit Remaining" => "Trong 5 giờ",
                            "Weekly Limit Remaining" => "Trong tuần",
                            other => other,
                        };
                        ui.label(copy(
                            &format!(
                                "{} · {}: {:.0}%{}",
                                pool,
                                period,
                                item.remaining_pct,
                                if item.reset_at.is_empty() {
                                    String::new()
                                } else {
                                    format!(" · Đặt lại {}", item.reset_at)
                                },
                            ),
                            13.0,
                        ));
                    }
                });
        }
    }

    fn current_model_is_ready(&self) -> bool {
        self.check_task.is_none()
            && self
                .cloud
                .as_ref()
                .zip(self.checked_mode.as_ref())
                .is_some_and(|(cloud, (model, autonomous))| {
                    &cloud.model == model && cloud.autonomous == *autonomous
                })
            && matches!(&self.check, Some(Ok(check)) if check.ok)
    }

    fn start_check(&mut self, worker: &Worker, action: Option<AgyAction>) {
        let Some(settings) = self.cloud.as_ref().map(CloudSettings::normalized) else {
            return;
        };
        self.checked_mode = Some((settings.model.clone(), settings.autonomous));
        self.error = None;
        let cancel = Arc::new(AtomicBool::new(false));
        if worker.send(Request::CheckCloud {
            settings,
            action,
            cancel: Arc::clone(&cancel),
        }) {
            if action == Some(AgyAction::Reauth)
                && matches!(self.cloud_prompt, Some(CloudPrompt::Error(_)))
            {
                self.cloud_prompt = Some(CloudPrompt::Required);
            }
            self.check_task = Some((cancel, action));
        } else {
            self.check = Some(Err("Không gửi được yêu cầu kiểm tra Antigravity.".into()));
        }
    }

    pub fn finish_check(&mut self, cancel: &Arc<AtomicBool>, result: Result<CloudCheck, String>) {
        if !self
            .check_task
            .as_ref()
            .is_some_and(|(task, _)| Arc::ptr_eq(task, cancel))
        {
            return;
        }
        let action = self.check_task.take().and_then(|(_, action)| action);
        if cancel.load(Ordering::Acquire) {
            self.checked_mode = None;
            self.check = Some(Err(
                "Đã hủy thao tác. Bấm Kiểm tra lại khi bạn sẵn sàng.".into()
            ));
        } else if action.is_some()
            && let Err(error) = result
        {
            self.checked_mode = None;
            self.error = Some(error);
        } else {
            self.check = Some(result);
        }
    }

    fn connection_card(&mut self, ui: &mut egui::Ui, worker: &Worker) {
        let mut clicked = None;
        let mut recheck = false;
        Frame::new()
            .fill(BACKDROP)
            .stroke(Stroke::new(1.0_f32, BORDER))
            .corner_radius(8.0)
            .inner_margin(Margin::symmetric(12, 10))
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                if let Some((cancel, action)) = &self.check_task {
                    let stopping = cancel.load(Ordering::Acquire);
                    let title = match (stopping, action) {
                        (true, _) => "Đang hủy…",
                        (false, Some(AgyAction::Install)) => "Đang cài đặt và kiểm tra…",
                        (false, Some(_)) => "Đang chờ đăng nhập và kiểm tra…",
                        (false, None) => "Đang kiểm tra Antigravity…",
                    };
                    ui.horizontal(|ui| {
                        ui.spinner();
                        ui.label(heading(title, 15.0));
                    });
                    if action.is_some_and(|action| action != AgyAction::Install) && !stopping {
                        ui.label(copy("Hoàn tất trong cửa sổ Antigravity và trình duyệt của Google.", 13.5));
                    }
                    if button(ui, Icon::Stop, "Hủy thao tác", false, !stopping) {
                        cancel.store(true, Ordering::Release);
                    }
                    return;
                }
                let state = match &self.check {
                    Some(Ok(check)) if check.state != AgyState::Ready || self.current_model_is_ready() => {
                        match (&self.cloud_prompt, check.state) {
                            (Some(CloudPrompt::Error(prior)), AgyState::LoginRequired)
                                if AgyState::from_failure(prior) == Some(AgyState::SessionExpired) =>
                            {
                                Some(AgyState::SessionExpired)
                            }
                            _ => Some(check.state),
                        }
                    }
                    Some(Err(_)) => Some(AgyState::CheckError),
                    _ => None,
                };
                let (title, help, action) = match state {
                    Some(AgyState::MissingCli) => ("Thiếu Antigravity CLI", "Cài CLI chính thức của Google để sử dụng bước dịch.", Some((AgyAction::Install, "Cài Antigravity CLI"))),
                    Some(AgyState::LoginRequired) => ("Chưa đăng nhập", "Đăng nhập Google trong trình duyệt để kết nối Antigravity.", Some((AgyAction::Login, "Đăng nhập"))),
                    Some(AgyState::SessionExpired) => ("Phiên đăng nhập đã hết hạn", "Đăng nhập lại sẽ đăng xuất phiên Antigravity hiện tại trên máy, sau đó mở Google để bạn đăng nhập.", Some((AgyAction::Reauth, "Đăng nhập lại"))),
                    Some(AgyState::QuotaExhausted) => ("Hết hạn mức", "Chọn model khác hoặc chờ đến khi hạn mức được đặt lại.", None),
                    Some(AgyState::ModelError) => ("Model gặp lỗi", "Chọn model khác hoặc kiểm tra lại model này.", None),
                    Some(AgyState::Ready) => ("Sẵn sàng", if self.cloud_prompt.is_some() { "Bấm Lưu & tiếp tục để chạy lại từ điểm lưu." } else if self.cloud.as_ref().is_some_and(|settings| settings.autonomous) { "Đã đăng nhập và tìm thấy model đã chọn trong Antigravity." } else { "Model đã trả lời yêu cầu kiểm tra Chat." }, None),
                    Some(AgyState::CheckError) => ("Chưa kiểm tra được Antigravity", match &self.check {
                        Some(Err(error)) => error,
                        _ => "Hãy kiểm tra lại kết nối Antigravity.",
                    }, None),
                    None => ("Cần kiểm tra lại", "Kiểm tra model và cách dịch đã chọn trước khi lưu.", None),
                };
                let color = if state == Some(AgyState::Ready) { GOOD } else { AMBER };
                ui.label(heading(title, 15.0).color(color));
                ui.label(copy(help, 13.5));
                ui.horizontal_wrapped(|ui| {
                    if let Some((action, label)) = action
                        && button(ui, Icon::Arrow, label, true, !self.saving)
                    {
                        clicked = Some(action);
                    }
                    recheck = button(ui, Icon::Wave, "Kiểm tra lại", false, !self.saving);
                    ui.hyperlink_to("Hướng dẫn của Google", "https://antigravity.google/docs/install/?tab=cli");
                });
            });
        if clicked.is_some() || recheck {
            self.start_check(worker, clicked);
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
    fn changing_mode_requires_a_new_check_even_for_the_same_model() {
        let (worker, _rx, _tx) = Worker::mock();
        let mut dialog = VoiceDialog::cloud();
        let settings = CloudSettings::default();
        dialog.cloud = Some(settings.clone());
        dialog.start_check(&worker, None);
        let cancel = dialog.check_task.as_ref().unwrap().0.clone();
        dialog.finish_check(
            &cancel,
            Ok(CloudCheck {
                ok: true,
                state: AgyState::Ready,
                selected_model: settings.model,
                ..CloudCheck::default()
            }),
        );
        assert!(dialog.current_model_is_ready());
        dialog.cloud.as_mut().unwrap().autonomous = false;
        assert!(!dialog.current_model_is_ready());
    }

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
