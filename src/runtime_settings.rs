use super::*;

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

    /// The saved Antigravity CLI (`agy`) settings, or defaults (`gemini-helium-medium`, 2).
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
        ensure!(
            check.ok,
            "Antigravity CLI (agy) chưa dùng được, chưa lưu: {}",
            check.message
        );
        let saved = CloudSettings {
            format: CloudFormat::Agy,
            ..normalized
        };
        self.store
            .set_setting(cloud::SETTING_NAME, &serde_json::to_string(&saved)?)?;
        Ok(saved)
    }

    /// List available `agy` models, read quota, and send one tiny probe.
    pub fn check_cloud(&self, settings: &CloudSettings) -> Result<CloudCheck> {
        let settings = settings.normalized();
        settings.validate()?;
        let out = self.work.join(format!(
            "cloud-check-{}-{}.json",
            clock().as_nanos(),
            std::process::id()
        ));
        let python = self.python();
        let status = hidden(python)
            .current_dir(&self.root)
            .args(["-u", "backend/worker.py", "cloud-check", "--output"])
            .arg(&out)
            .env("PYTHONUTF8", "1")
            .env("DUB_SETTINGS_DB", self.store.path())
            .env("DUB_AGY_MODEL", &settings.model)
            .env("DUB_AGY_MAX_CONCURRENT", settings.max_concurrent.to_string())
            .output();
        let result = match status {
            Ok(output) if output.status.success() && out.is_file() => {
                serde_json::from_reader(File::open(&out)?)
                    .context("Kết quả kiểm tra Antigravity CLI không hợp lệ")
            }
            Ok(output) => {
                let stderr = String::from_utf8_lossy(&output.stderr);
                let detail = stderr.trim().lines().last().unwrap_or("");
                Err(anyhow::anyhow!(
                    "Không chạy được bước kiểm tra Antigravity CLI (agy){}",
                    if detail.is_empty() { String::new() } else { format!(": {detail}") }
                ))
            }
            Err(error) => Err(error).context("Không chạy được Python"),
        };
        let _ = fs::remove_file(&out);
        result
    }

    /// Before a job translates: verify `agy` CLI is available, signed in, and the selected model works.
    pub fn ensure_cloud_ready(&self) -> Result<()> {
        let settings = self.cloud_settings()?;
        ensure!(
            settings.is_configured(),
            "Chưa chọn model Antigravity CLI (agy). Mở File → Cài đặt → Antigravity (agy)."
        );
        let check = self.check_cloud(&settings)?;
        ensure!(
            check.ok,
            "Antigravity CLI (agy) chưa sẵn sàng: {}",
            check.message
        );
        Ok(())
    }
}
