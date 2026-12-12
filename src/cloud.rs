//! Cloud translation settings, saved in the app's SQLite database (outside Git) after the API answered.
//!
//! The Python worker reads the same `settings` row (`cloud_api`) itself, so a job never needs the key on
//! its command line. The API format (OpenAI Chat Completions or Anthropic Messages) is detected, not chosen.

use anyhow::{Result, ensure};
use serde::{Deserialize, Serialize};

pub const SETTING_NAME: &str = "cloud_api";
pub const DEFAULT_MODEL: &str = "deepseek-v4.1-flash";
pub const DEFAULT_MAX_CONCURRENT: u16 = 8;
pub const MAX_CONCURRENT_LIMIT: u16 = 500;

#[derive(Debug, Copy, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub enum CloudFormat {
    /// Not detected yet: the worker tries OpenAI, then Anthropic.
    #[default]
    #[serde(rename = "auto")]
    Auto,
    #[serde(rename = "openai")]
    OpenAi,
    #[serde(rename = "anthropic")]
    Anthropic,
}

impl CloudFormat {
    pub fn label(self) -> &'static str {
        match self {
            Self::Auto => "chưa nhận diện",
            Self::OpenAi => "OpenAI-compatible",
            Self::Anthropic => "Anthropic Messages",
        }
    }

    pub fn from_detected(value: &str) -> Self {
        match value {
            "openai" => Self::OpenAi,
            "anthropic" => Self::Anthropic,
            _ => Self::Auto,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct CloudSettings {
    pub format: CloudFormat,
    pub base_url: String,
    pub api_key: String,
    pub model: String,
    pub max_concurrent: u16,
}

impl Default for CloudSettings {
    fn default() -> Self {
        Self {
            format: CloudFormat::Auto,
            base_url: String::new(),
            api_key: String::new(),
            model: DEFAULT_MODEL.into(),
            max_concurrent: DEFAULT_MAX_CONCURRENT,
        }
    }
}

/// Result of `worker.py cloud-check`.
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(default)]
pub struct CloudCheck {
    pub ok: bool,
    pub format: String,
    pub models: Vec<String>,
    pub message: String,
}

impl CloudSettings {
    /// Trimmed copy with defaults for blank fields.
    pub fn normalized(&self) -> Self {
        let model = self.model.trim();
        Self {
            format: self.format,
            base_url: self.base_url.trim().trim_end_matches('/').to_owned(),
            api_key: self.api_key.trim().to_owned(),
            model: if model.is_empty() {
                DEFAULT_MODEL.into()
            } else {
                model.to_owned()
            },
            max_concurrent: self.max_concurrent.clamp(1, MAX_CONCURRENT_LIMIT),
        }
    }

    pub fn validate(&self) -> Result<()> {
        ensure!(
            self.base_url.starts_with("https://") || self.base_url.starts_with("http://"),
            "Base URL phải bắt đầu bằng https:// hoặc http://"
        );
        ensure!(!self.api_key.is_empty(), "Hãy nhập API key");
        ensure!(!self.model.is_empty(), "Hãy nhập tên model");
        ensure!(
            (1..=MAX_CONCURRENT_LIMIT).contains(&self.max_concurrent),
            "Số request đồng thời phải từ 1 đến {MAX_CONCURRENT_LIMIT}"
        );
        Ok(())
    }

    pub fn is_configured(&self) -> bool {
        self.normalized().validate().is_ok()
    }

    /// True when nothing was typed yet: saving other settings then leaves the cloud alone.
    pub fn is_blank(&self) -> bool {
        self.base_url.trim().is_empty() && self.api_key.trim().is_empty()
    }

    /// Same endpoint, key, model and limit (the detected format is not something the user edits).
    pub fn same_connection(&self, other: &Self) -> bool {
        let (a, b) = (self.normalized(), other.normalized());
        a.base_url == b.base_url
            && a.api_key == b.api_key
            && a.model == b.model
            && a.max_concurrent == b.max_concurrent
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn many_concurrent_requests_are_allowed_up_to_the_limit() {
        let mut settings = CloudSettings {
            base_url: "https://api.example.com".into(),
            api_key: "key".into(),
            max_concurrent: 500,
            ..CloudSettings::default()
        };
        assert_eq!(MAX_CONCURRENT_LIMIT, 500);
        assert!(settings.validate().is_ok());
        assert_eq!(settings.normalized().max_concurrent, 500);
        settings.max_concurrent = 9999;
        assert!(settings.validate().is_err());
        assert_eq!(settings.normalized().max_concurrent, 500);
    }

    #[test]
    fn normalizes_and_validates_settings() {
        let raw = CloudSettings {
            format: CloudFormat::Auto,
            base_url: " https://api.example.com/ ".into(),
            api_key: " key ".into(),
            model: " ".into(),
            max_concurrent: 0,
        };
        let settings = raw.normalized();
        assert_eq!(settings.base_url, "https://api.example.com");
        assert_eq!(settings.api_key, "key");
        assert_eq!(settings.model, DEFAULT_MODEL);
        assert_eq!(settings.max_concurrent, 1);
        assert!(settings.validate().is_ok());
        assert!(CloudSettings::default().validate().is_err());
        assert!(CloudSettings::default().is_blank());
        let bad = CloudSettings {
            base_url: "api.example.com".into(),
            ..settings.clone()
        };
        assert!(bad.validate().is_err());
        let detected = CloudSettings {
            format: CloudFormat::OpenAi,
            ..raw.clone()
        };
        assert!(detected.same_connection(&raw));
        let other_key = CloudSettings {
            api_key: "other".into(),
            ..raw
        };
        assert!(!other_key.same_connection(&settings));
    }

    #[test]
    fn stored_json_matches_the_python_reader() {
        let text = r#"{"format":"anthropic","base_url":"https://x","api_key":"k","model":"m","max_concurrent":2}"#;
        let settings: CloudSettings = serde_json::from_str(text).unwrap();
        assert_eq!(settings.format, CloudFormat::Anthropic);
        assert_eq!(settings.max_concurrent, 2);
        let json = serde_json::to_value(CloudSettings::default()).unwrap();
        assert_eq!(json["format"], "auto");
        let partial: CloudSettings = serde_json::from_str(r#"{"api_key":"k"}"#).unwrap();
        assert_eq!(partial.model, DEFAULT_MODEL);
        assert_eq!(CloudFormat::from_detected("openai"), CloudFormat::OpenAi);
        assert_eq!(CloudFormat::from_detected(""), CloudFormat::Auto);
    }
}
