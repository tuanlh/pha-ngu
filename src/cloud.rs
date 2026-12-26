//! Translation settings for Antigravity CLI (`agy`), persisted in SQLite (`settings.cloud_api`).
//!
//! Legacy OpenAI/Anthropic/DeepSeek JSON rows (`base_url`, `api_key`, `"openai"`, `"anthropic"`,
//! `"auto"`, `"deepseek-v4.1-flash"`) deserialize safely and migrate in-memory to `agy` defaults.

use anyhow::{Result, ensure};
use serde::{Deserialize, Serialize};

pub const SETTING_NAME: &str = "cloud_api";
pub const DEFAULT_MODEL: &str = "gemini-helium-medium";
pub const DEFAULT_MAX_CONCURRENT: u16 = 2;
pub const MAX_CONCURRENT_LIMIT: u16 = 4;

const LEGACY_MODELS: &[&str] = &["deepseek-v4.1-flash"];

#[derive(Debug, Copy, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub enum CloudFormat {
    /// Antigravity CLI (`agy`) backend.
    #[default]
    #[serde(rename = "agy")]
    Agy,
    /// Legacy persisted values (`auto`, `openai`, `anthropic`) migrated to `Agy`.
    #[serde(other)]
    Legacy,
}

impl CloudFormat {
    pub fn label(self) -> &'static str {
        match self {
            Self::Agy => "Antigravity CLI (agy)",
            Self::Legacy => "Antigravity CLI (đã chuyển đổi)",
        }
    }

    pub fn from_detected(_value: &str) -> Self {
        Self::Agy
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct CloudSettings {
    pub format: CloudFormat,
    pub model: String,
    pub max_concurrent: u16,
    pub autonomous: bool,
}

impl Default for CloudSettings {
    fn default() -> Self {
        Self {
            format: CloudFormat::Agy,
            model: DEFAULT_MODEL.into(),
            max_concurrent: DEFAULT_MAX_CONCURRENT,
            autonomous: true,
        }
    }
}

/// One quota line returned by `agy usage`.
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(default)]
pub struct AgyQuota {
    pub pool: String,
    pub label: String,
    pub remaining_pct: f64,
    pub reset_at: String,
}

/// Result of `worker.py cloud-check`.
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(default)]
pub struct CloudCheck {
    pub ok: bool,
    pub state: AgyState,
    pub selected_model: String,
    pub format: String,
    pub models: Vec<String>,
    pub model_labels: Vec<(String, String)>,
    pub usage: Vec<AgyQuota>,
    pub message: String,
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AgyState {
    MissingCli,
    LoginRequired,
    SessionExpired,
    QuotaExhausted,
    ModelError,
    #[default]
    CheckError,
    Ready,
}

impl AgyState {
    pub fn code(self) -> &'static str {
        match self {
            Self::MissingCli => "missing_cli",
            Self::LoginRequired => "login_required",
            Self::SessionExpired => "session_expired",
            Self::QuotaExhausted => "quota_exhausted",
            Self::ModelError => "model_error",
            Self::CheckError => "check_error",
            Self::Ready => "ready",
        }
    }

    pub fn from_failure(message: &str) -> Option<Self> {
        [
            Self::MissingCli,
            Self::LoginRequired,
            Self::SessionExpired,
            Self::QuotaExhausted,
            Self::ModelError,
            Self::CheckError,
        ]
        .into_iter()
        .find(|state| message.contains(&format!("[agy:{}]", state.code())))
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AgyAction {
    Install,
    Login,
    Reauth,
}

impl AgyAction {
    pub(crate) fn argument(self) -> &'static str {
        match self {
            Self::Install => "install",
            Self::Login => "login",
            Self::Reauth => "reauth",
        }
    }
}

fn is_legacy_model(model: &str) -> bool {
    let trimmed = model.trim();
    trimmed.is_empty()
        || LEGACY_MODELS
            .iter()
            .any(|legacy| trimmed.eq_ignore_ascii_case(legacy))
}

impl CloudSettings {
    /// Trimmed copy with defaults for blank or legacy DeepSeek fields.
    pub fn normalized(&self) -> Self {
        let model = self.model.trim();
        Self {
            format: CloudFormat::Agy,
            model: if is_legacy_model(model) {
                DEFAULT_MODEL.into()
            } else {
                model.to_owned()
            },
            autonomous: self.autonomous,
            max_concurrent: self.max_concurrent.clamp(1, MAX_CONCURRENT_LIMIT),
        }
    }

    pub fn validate(&self) -> Result<()> {
        ensure!(!self.model.trim().is_empty(), "Hãy chọn tên model agy");
        ensure!(
            (1..=MAX_CONCURRENT_LIMIT).contains(&self.max_concurrent),
            "Số luồng song song phải từ 1 đến {MAX_CONCURRENT_LIMIT}"
        );
        Ok(())
    }

    pub fn is_configured(&self) -> bool {
        self.normalized().validate().is_ok()
    }

    /// Always false once `agy` is the built-in backend with a default model.
    pub fn is_blank(&self) -> bool {
        false
    }

    /// Same model and concurrency limit.
    pub fn same_connection(&self, other: &Self) -> bool {
        let (a, b) = (self.normalized(), other.normalized());
        a.model == b.model && a.max_concurrent == b.max_concurrent && a.autonomous == b.autonomous
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn concurrency_is_clamped_to_safe_agy_limit() {
        let mut settings = CloudSettings {
            max_concurrent: 4,
            ..CloudSettings::default()
        };
        assert_eq!(MAX_CONCURRENT_LIMIT, 4);
        assert!(settings.validate().is_ok());
        assert_eq!(settings.normalized().max_concurrent, 4);
        settings.max_concurrent = 99;
        assert!(settings.validate().is_err());
        assert_eq!(settings.normalized().max_concurrent, 4);
    }

    #[test]
    fn normalizes_and_validates_agy_settings() {
        let raw = CloudSettings {
            format: CloudFormat::Agy,
            model: "  ".into(),
            max_concurrent: 0,
            autonomous: true,
        };
        let settings = raw.normalized();
        assert_eq!(settings.format, CloudFormat::Agy);
        assert_eq!(settings.model, DEFAULT_MODEL);
        assert_eq!(settings.max_concurrent, 1);
        assert!(settings.validate().is_ok());
        assert!(CloudSettings::default().is_configured());
        assert!(!CloudSettings::default().is_blank());

        let other = CloudSettings {
            model: "gemini-helium-low".into(),
            ..settings.clone()
        };
        assert!(!other.same_connection(&settings));
        assert!(settings.same_connection(&raw));
    }

    #[test]
    fn deserializes_legacy_deepseek_settings_safely() {
        let legacy = r#"{"format":"openai","base_url":"https://api.example.com","api_key":"sk-old","model":"deepseek-v4.1-flash","max_concurrent":8}"#;
        let parsed: CloudSettings = serde_json::from_str(legacy).unwrap();
        assert!(parsed.autonomous);
        assert_eq!(parsed.format, CloudFormat::Legacy);
        let norm = parsed.normalized();
        assert_eq!(norm.format, CloudFormat::Agy);
        assert_eq!(norm.model, "gemini-helium-medium");
        assert_eq!(norm.max_concurrent, 4);

        let json = serde_json::to_value(CloudSettings::default()).unwrap();
        assert_eq!(json["format"], "agy");
        assert_eq!(json["model"], "gemini-helium-medium");
        assert_eq!(json["max_concurrent"], 2);
        assert_eq!(CloudFormat::from_detected("openai"), CloudFormat::Agy);
    }
}
