//! Where the app keeps its code, its data and the Python runtime with the models.
//!
//! Two layouts exist. A source checkout (it has `Cargo.toml` beside `backend/`) keeps the old paths:
//! `work/`, `.venv`, and the default Hugging Face cache. An installed copy keeps the code where the
//! installer put it and everything that grows under `%LOCALAPPDATA%\PhaNgu`, so an update replaces only code.

use std::{
    ffi::OsString,
    path::{Path, PathBuf},
};

pub const DATA_DIR_NAME: &str = "PhaNgu";

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Layout {
    /// True for an installed copy, false for a source checkout.
    pub installed: bool,
    /// Jobs, checkpoints and `pha-ngu.sqlite3`.
    pub work: PathBuf,
    /// The Python virtual environment the workers run in.
    pub runtime: PathBuf,
    /// Hugging Face cache and separator weights; `None` keeps the user-wide defaults (checkout only).
    pub models: Option<PathBuf>,
    /// Python build, wheel cache and similar helpers of the first-run setup.
    pub tools: PathBuf,
}

impl Layout {
    pub fn resolve(
        root: &Path,
        work_override: Option<OsString>,
        local_app_data: Option<OsString>,
    ) -> Self {
        let installed = !root.join("Cargo.toml").is_file();
        let data = if installed {
            local_app_data
                .filter(|path| !path.is_empty())
                .map(|path| PathBuf::from(path).join(DATA_DIR_NAME))
                .unwrap_or_else(|| root.join("data"))
        } else {
            root.to_path_buf()
        };
        let work = work_override
            .filter(|path| !path.is_empty())
            .map(PathBuf::from)
            .unwrap_or_else(|| data.join("work"));
        if installed {
            Self {
                installed,
                work,
                runtime: data.join("runtime"),
                models: Some(data.join("models")),
                tools: data.join("tools"),
            }
        } else {
            Self {
                installed,
                work,
                runtime: data.join(".venv"),
                models: None,
                tools: data.join(".runtime"),
            }
        }
    }

    pub fn from_environment(root: &Path) -> Self {
        Self::resolve(
            root,
            std::env::var_os("DUB_WORK_DIR"),
            std::env::var_os("LOCALAPPDATA"),
        )
    }

    pub fn python(&self) -> PathBuf {
        self.runtime.join("Scripts").join("python.exe")
    }

    pub fn hf_home(&self) -> Option<PathBuf> {
        self.models.as_ref().map(|models| models.join("hf"))
    }

    pub fn separator_models(&self) -> Option<PathBuf> {
        self.models.as_ref().map(|models| models.join("separator"))
    }

    /// Written by the first-run setup once the runtime and models match this version's requirements.
    pub fn ready_file(&self) -> PathBuf {
        self.runtime.join("ready.json")
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    fn root(with_cargo: bool) -> tempdir::Dir {
        let dir = tempdir::Dir::new();
        fs::create_dir_all(dir.path().join("backend")).unwrap();
        if with_cargo {
            fs::write(dir.path().join("Cargo.toml"), "").unwrap();
        }
        dir
    }

    /// Minimal self-cleaning temporary directory (the crate has no tempfile dependency).
    mod tempdir {
        use std::path::{Path, PathBuf};
        pub struct Dir(PathBuf);
        impl Dir {
            pub fn new() -> Self {
                let path = std::env::temp_dir().join(format!(
                    "pha-ngu-layout-{}-{}",
                    std::process::id(),
                    std::time::SystemTime::now()
                        .duration_since(std::time::UNIX_EPOCH)
                        .unwrap()
                        .as_nanos()
                ));
                std::fs::create_dir_all(&path).unwrap();
                Self(path)
            }
            pub fn path(&self) -> &Path {
                &self.0
            }
        }
        impl Drop for Dir {
            fn drop(&mut self) {
                let _ = std::fs::remove_dir_all(&self.0);
            }
        }
    }

    #[test]
    fn a_source_checkout_keeps_the_developer_paths() {
        let dir = root(true);
        let layout = Layout::resolve(
            dir.path(),
            None,
            Some("C:\\Users\\x\\AppData\\Local".into()),
        );
        assert!(!layout.installed);
        assert_eq!(layout.work, dir.path().join("work"));
        assert_eq!(layout.runtime, dir.path().join(".venv"));
        assert_eq!(layout.models, None);
        assert_eq!(layout.hf_home(), None);
        assert_eq!(layout.python(), dir.path().join(".venv/Scripts/python.exe"));
    }

    #[test]
    fn an_installed_copy_keeps_its_data_under_local_app_data() {
        let dir = root(false);
        let layout = Layout::resolve(
            dir.path(),
            None,
            Some("C:\\Users\\x\\AppData\\Local".into()),
        );
        let data = PathBuf::from("C:\\Users\\x\\AppData\\Local").join("PhaNgu");
        assert!(layout.installed);
        assert_eq!(layout.work, data.join("work"));
        assert_eq!(layout.runtime, data.join("runtime"));
        assert_eq!(layout.hf_home(), Some(data.join("models").join("hf")));
        assert_eq!(
            layout.separator_models(),
            Some(data.join("models").join("separator"))
        );
        assert_eq!(layout.ready_file(), data.join("runtime").join("ready.json"));
    }

    #[test]
    fn the_work_directory_variable_wins_and_a_missing_profile_falls_back_to_the_app_folder() {
        let dir = root(false);
        let layout = Layout::resolve(
            dir.path(),
            Some("D:\\phim".into()),
            Some("C:\\Users\\x\\AppData\\Local".into()),
        );
        assert_eq!(layout.work, PathBuf::from("D:\\phim"));
        assert!(layout.runtime.ends_with("PhaNgu\\runtime"));
        let fallback = Layout::resolve(dir.path(), None, None);
        assert_eq!(fallback.work, dir.path().join("data").join("work"));
        let empty = Layout::resolve(dir.path(), Some("".into()), Some("".into()));
        assert_eq!(empty.work, dir.path().join("data").join("work"));
    }
}
