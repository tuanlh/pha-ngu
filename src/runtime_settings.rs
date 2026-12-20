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

    /// The saved cloud API settings, or blank defaults.
    pub fn cloud_settings(&self) -> Result<CloudSettings> {
        match self.store.setting(cloud::SETTING_NAME)? {
            Some(value) => {
                serde_json::from_str(&value).context("Cấu hình dịch cloud đã lưu không hợp lệ")
            }
            None => Ok(CloudSettings::default()),
        }
    }

    /// Check that the API answers (detecting its format), then save the settings with that format.
    pub fn save_cloud_settings(&self, settings: &CloudSettings) -> Result<CloudSettings> {
        let check = self.check_cloud(settings)?;
        ensure!(check.ok, "API chưa dùng được, chưa lưu: {}", check.message);
        let saved = CloudSettings {
            format: CloudFormat::from_detected(&check.format),
            ..settings.normalized()
        };
        self.store
            .set_setting(cloud::SETTING_NAME, &serde_json::to_string(&saved)?)?;
        Ok(saved)
    }

    /// Detect the API format, send one tiny request and list the models, with settings that may not be
    /// saved yet. The key reaches the worker through its environment, never its command line.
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
            .env("DUB_CLOUD_FORMAT", "auto")
            .env("DUB_CLOUD_BASE_URL", &settings.base_url)
            .env("DUB_CLOUD_API_KEY", &settings.api_key)
            .env("DUB_CLOUD_MODEL", &settings.model)
            .env(
                "DUB_CLOUD_MAX_CONCURRENT",
                settings.max_concurrent.to_string(),
            )
            .output();
        let result = match status {
            Ok(output) if output.status.success() && out.is_file() => {
                serde_json::from_reader(File::open(&out)?)
                    .context("Kết quả kiểm tra cloud không hợp lệ")
            }
            Ok(output) => {
                let stderr = String::from_utf8_lossy(&output.stderr);
                let detail = stderr
                    .trim()
                    .lines()
                    .last()
                    .unwrap_or("")
                    .replace(&settings.api_key, "***");
                Err(anyhow::anyhow!(
                    "Không chạy được bước kiểm tra kết nối cloud{}",
                    if detail.is_empty() {
                        String::new()
                    } else {
                        format!(": {detail}")
                    }
                ))
            }
            Err(error) => Err(error).context("Không chạy được Python"),
        };
        let _ = fs::remove_file(&out);
        result
    }

    /// Before a job uses the cloud: settings must exist and the API must answer now.
    pub fn ensure_cloud_ready(&self) -> Result<()> {
        let settings = self.cloud_settings()?;
        ensure!(
            settings.is_configured(),
            "Chưa cấu hình dịch cloud. Mở File → Cài đặt để nhập Base URL, API key và model."
        );
        let check = self.check_cloud(&settings)?;
        ensure!(check.ok, "API dịch cloud chưa dùng được: {}", check.message);
        let detected = CloudFormat::from_detected(&check.format);
        if detected != settings.format {
            let updated = CloudSettings {
                format: detected,
                ..settings
            };
            self.store
                .set_setting(cloud::SETTING_NAME, &serde_json::to_string(&updated)?)?;
        }
        Ok(())
    }
}
