use super::*;
use std::{os::windows::process::CommandExt, process::Stdio};
use windows_sys::Win32::System::Threading::CREATE_NEW_CONSOLE;

impl Runtime {
    pub fn voices(&self) -> Result<Vec<Voice>> {
        let folder = self.root.join("assets/voices");
        let mut entries: Vec<Voice> = serde_json::from_reader(
            File::open(folder.join("catalog.json"))
                .context("Không tìm thấy danh mục giọng tiếng Việt")?,
        )?;
        for voice in &mut entries {
            ensure!(
                voice.sample.file_name() == Some(voice.sample.as_os_str())
                    && voice
                        .sample
                        .extension()
                        .is_some_and(|extension| extension.eq_ignore_ascii_case("wav")),
                "Đường dẫn mẫu giọng không hợp lệ"
            );
            voice.sample = folder.join(&voice.sample);
        }
        Ok(entries)
    }

    /// The narrator voice for the next video: the one chosen in the settings, or the default.
    pub fn voice_preference(&self) -> Result<String> {
        let voices = self.voices()?;
        Ok(self
            .store
            .narrator()?
            .filter(|id| voices.iter().any(|voice| voice.id == *id))
            .unwrap_or_else(default_voice))
    }

    pub fn set_voice_preference(&self, id: &str) -> Result<()> {
        ensure!(
            self.voices()?.iter().any(|voice| voice.id == id),
            "Giọng tiếng Việt không hợp lệ"
        );
        self.store.set_narrator(id)
    }

    /// The saved Antigravity CLI (`agy`) settings, or defaults (`gemini-helium-high`, 2).
    pub fn cloud_settings(&self) -> Result<CloudSettings> {
        match self.store.setting(cloud::SETTING_NAME)? {
            Some(value) => {
                let parsed: CloudSettings = serde_json::from_str(&value)
                    .context("Cấu hình Antigravity CLI đã lưu không hợp lệ")?;
                Ok(parsed.normalized())
            }
            None => Ok(CloudSettings::default()),
        }
    }

    /// Check that `agy` answers with the selected model, then save the settings.
    pub fn save_cloud_settings(&self, settings: &CloudSettings) -> Result<CloudSettings> {
        let normalized = settings.normalized();
        let check = self.check_cloud(&normalized)?;
        self.save_checked_cloud_settings(&normalized, &check)
    }

    /// Save the settings from a completed readiness check in the current dialog.
    pub fn save_checked_cloud_settings(
        &self,
        settings: &CloudSettings,
        check: &CloudCheck,
    ) -> Result<CloudSettings> {
        let normalized = settings.normalized();
        normalized.validate()?;
        ensure!(
            check.ok,
            "[agy:{}] Antigravity CLI chưa dùng được, chưa lưu: {}",
            check.state.code(),
            check.message
        );
        ensure!(
            check.state == AgyState::Ready && check.selected_model == normalized.model,
            "Hãy kiểm tra model Antigravity đã chọn trước khi lưu."
        );
        let saved = CloudSettings {
            format: CloudFormat::Agy,
            ..normalized
        };
        self.store
            .set_setting(cloud::SETTING_NAME, &serde_json::to_string(&saved)?)?;
        Ok(saved)
    }

    /// List available `agy` models, read quota, and probe chat only for the chat route.
    pub fn check_cloud(&self, settings: &CloudSettings) -> Result<CloudCheck> {
        self.check_cloud_cancellable(settings, &AtomicBool::new(false))
    }

    pub fn check_cloud_cancellable(
        &self,
        settings: &CloudSettings,
        cancel: &AtomicBool,
    ) -> Result<CloudCheck> {
        let settings = settings.normalized();
        settings.validate()?;
        let out = self.work.join(format!(
            "cloud-check-{}-{}.json",
            clock().as_nanos(),
            std::process::id()
        ));
        let mut command = hidden(self.python());
        command
            .current_dir(&self.root)
            .args(["-u", "backend/worker.py", "cloud-check", "--output"])
            .arg(&out)
            .env("PYTHONUTF8", "1")
            .env("DUB_SETTINGS_DB", self.store.path())
            .env("DUB_AGY_MODEL", &settings.model)
            .env(
                "DUB_TRANSLATION_MODE",
                if settings.autonomous {
                    "autonomous"
                } else {
                    "chat"
                },
            )
            .env(
                "DUB_AGY_MAX_CONCURRENT",
                settings.max_concurrent.to_string(),
            )
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        let status = process::agy_process(&mut command, cancel, Duration::from_secs(145));
        let result = match status {
            Ok(status) if status.success() && out.is_file() => File::open(&out)
                .map_err(anyhow::Error::from)
                .and_then(|file| Ok(serde_json::from_reader(file)?))
                .context("Kết quả kiểm tra Antigravity không hợp lệ"),
            Ok(_) => Err(anyhow::anyhow!(
                "Không chạy được bước kiểm tra Antigravity CLI (agy)"
            )),
            Err(error) => Err(error),
        };
        let _ = fs::remove_file(&out);
        result
    }

    pub fn setup_agy(&self, action: AgyAction, cancel: &AtomicBool) -> Result<()> {
        let mut command = std::process::Command::new(self.python());
        command
            .creation_flags(CREATE_NEW_CONSOLE)
            .current_dir(&self.root)
            .args(["-u", "backend/worker.py", "agy-setup", action.argument()]);
        let status = process::agy_process(&mut command, cancel, Duration::from_secs(300))?;
        ensure!(
            status.success(),
            "Antigravity không hoàn thành thao tác. Hãy thử lại."
        );
        Ok(())
    }

    /// Before a job translates: verify `agy` CLI is available, signed in, and the selected model works.
    pub fn ensure_cloud_ready(&self) -> Result<()> {
        self.ensure_cloud_ready_cancellable(&AtomicBool::new(false))
    }

    pub fn ensure_cloud_ready_cancellable(&self, cancel: &AtomicBool) -> Result<()> {
        self.ensure_translation_ready(None, cancel)
    }

    pub fn ensure_translation_ready(
        &self,
        saved: Option<&CloudSettings>,
        cancel: &AtomicBool,
    ) -> Result<()> {
        let settings = match saved {
            Some(settings) => settings.clone(),
            None => self.cloud_settings()?,
        };
        ensure!(
            settings.is_configured(),
            "Chưa chọn model Antigravity CLI (agy). Mở File → Cài đặt → Antigravity (agy)."
        );
        let check = self
            .check_cloud_cancellable(&settings, cancel)
            .context("[agy:check_error] Không kiểm tra được Antigravity")?;
        ensure!(
            check.ok,
            "[agy:{}] Antigravity CLI (agy) chưa sẵn sàng: {}",
            check.state.code(),
            check.message
        );
        Ok(())
    }
}
