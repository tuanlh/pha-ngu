use super::*;

mod cover;
pub use cover::CoverCandidate;

impl Runtime {
    pub fn create_in_project(
        &self,
        project_id: &str,
        source: &Path,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
    ) -> Result<Job> {
        self.create_in_project_with_export_options(
            project_id,
            source,
            use_subtitles,
            translation_profile,
            false,
        )
    }

    pub fn create_in_project_with_export_options(
        &self,
        project_id: &str,
        source: &Path,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
        burn_subtitles: bool,
    ) -> Result<Job> {
        ensure!(
            self.store.project_is_visible(project_id)?,
            "Chọn một Project trong thư viện trước khi thuyết minh"
        );
        let project = self
            .store
            .get_project(project_id)?
            .context("Không tìm thấy Project")?;
        let mut existing = self.store.jobs_for_project(project_id)?;
        existing.sort_by_key(|j| j.episode_order);
        for prior in existing.iter().filter(|j| j.status == Status::Complete) {
            if project::sync_pending(&self.workspace(&prior.id)?)? {
                self.retry_project_sync(&prior.id).with_context(|| {
                    format!(
                        "Chưa đồng bộ hồ sơ tập {}. Thử lại trước khi dịch tập mới",
                        prior.id
                    )
                })?;
            }
        }
        let order = u32::try_from(existing.len() + 1).unwrap_or(u32::MAX);
        self.create_job(
            source,
            true,
            use_subtitles,
            translation_profile,
            Some(project.id),
            Some(order),
            burn_subtitles,
        )
    }

    pub fn project_is_visible(&self, id: &str) -> Result<bool> {
        self.store.project_is_visible(id)
    }

    pub fn list_projects(&self) -> Result<Vec<project::Project>> {
        self.store.list_projects()
    }

    pub fn get_project(&self, id: &str) -> Result<Option<project::Project>> {
        self.store.get_project(id)
    }

    pub fn create_project(
        &self,
        name: &str,
        genre: TranslationProfile,
        default_voice: Option<&str>,
        use_subtitles: bool,
        use_vision_refs: bool,
        notes: &str,
    ) -> Result<project::Project> {
        let trimmed = name.trim();
        ensure!(!trimmed.is_empty(), "Tên Project không được để trống");
        let now = clock().as_secs();
        let id = format!("proj-{}-{}", clock().as_nanos(), std::process::id());
        let voice = default_voice.map(ToOwned::to_owned).unwrap_or_else(|| {
            self.voice_preference()
                .unwrap_or_else(|_| crate::default_voice())
        });
        let proj = project::Project {
            id: id.clone(),
            name: trimmed.to_string(),
            genre,
            default_voice: voice,
            update_policy: project::ProjectUpdatePolicy::AutoMergeSafe,
            use_subtitles,
            use_vision_refs,
            notes: notes.trim().to_string(),
            created_at: now,
            updated_at: now,
        };
        self.store.save_project(&proj)?;
        let mut bible = project::ProjectBible::empty(&id);
        if !proj.notes.is_empty() {
            bible.story_memory.rolling_summary = proj.notes.clone();
        }
        let expected = bible.advance_revision();
        project::save_bible(&self.work, &id, &bible, &expected)?;
        Ok(proj)
    }

    pub fn update_project(&self, mut proj: project::Project) -> Result<project::Project> {
        let name = proj.name.trim();
        ensure!(!name.is_empty(), "Tên Project không được để trống");
        proj.name = name.to_owned();
        proj.updated_at = clock().as_secs();
        self.store.save_project(&proj)?;
        Ok(proj)
    }

    pub fn rename_project(&self, id: &str, name: &str) -> Result<project::Project> {
        let name = name.trim();
        ensure!(!name.is_empty(), "Tên Project không được để trống");
        self.store.rename_project(id, name, clock().as_secs())?;
        self.get_project(id)?.context("Không tìm thấy Project")
    }

    pub fn archive_project(&self, id: &str) -> Result<()> {
        self.store.archive_project(id)
    }

    pub fn project_cover(&self, id: &str) -> Result<Option<Vec<u8>>> {
        self.store.project_cover(id)
    }

    pub fn project_jobs(&self, project_id: &str) -> Result<Vec<Job>> {
        self.store.jobs_for_project(project_id)
    }

    pub fn load_project_bible(&self, project_id: &str) -> Result<project::ProjectBible> {
        project::load_bible(&self.work, project_id)
    }

    pub fn project_dir(&self, project_id: &str) -> Result<PathBuf> {
        project::project_dir(&self.work, project_id)
    }

    pub fn save_project_bible(
        &self,
        project_id: &str,
        bible: &project::ProjectBible,
        expected: &str,
    ) -> Result<()> {
        project::save_bible(&self.work, project_id, bible, expected)?;
        if let Some(mut proj) = self.store.get_project(project_id)? {
            proj.updated_at = clock().as_secs();
            self.store.save_project(&proj)?;
        }
        Ok(())
    }

    pub(super) fn sync_episode(&self, job: &Job) -> Result<()> {
        let dir = self.workspace(&job.id)?;
        if !project::sync_pending(&dir)? {
            return Ok(());
        }
        let pid = job.project_id.as_deref().context("Thiếu mã Project")?;
        let project = project::project_dir(&self.work, pid)?;
        let current = self.store.get_project(pid)?.context("Thiếu Project khi đồng bộ")?;
        ensure!(current.id == pid, "Sai Project khi đồng bộ");
        let output = self
            .model("sync-project", &dir.join("project-sync.json"), &project)
            .env("DUB_PROJECT_ID", pid)
            .env("DUB_EPISODE_ID", &job.id)
            .env("DUB_PROJECT_POLICY", current.update_policy.as_str())
            .output()?;
        ensure!(
            output.status.success(),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        ensure!(!project::sync_pending(&dir)?, "Đồng bộ chưa hoàn tất");
        Ok(())
    }

    pub fn retry_project_sync(&self, id: &str) -> Result<()> {
        let mut job = self.load(id)?;
        ensure!(job.status == Status::Complete, "Hãy chờ xuất video xong");
        ensure!(
            self.workspace(id)?.join("project-sync.json").is_file(),
            "Không có yêu cầu đồng bộ"
        );
        self.sync_episode(&job)?;
        job.project_sync_pending = false;
        job.message = "Video thuyết minh đã sẵn sàng".into();
        self.save(&job)
    }
}

#[cfg(test)]
mod cover_tests {
    use super::*;

    #[test]
    fn imports_png_jpg_cover_rejects_corrupt_and_removes_cleanly() {
        let base = std::env::temp_dir().join(format!(
            "pha-ngu-cover-test-{}-{}",
            std::process::id(),
            clock().as_nanos()
        ));
        let _ = fs::remove_dir_all(&base);
        let work = base.join("work");
        fs::create_dir_all(&work).unwrap();
        let rt = Runtime {
            root: base.clone(),
            work: work.clone(),
            layout: Layout::resolve(&base, Some(work.into_os_string()), None),
            settings: Settings::default(),
            store: store::Store::initialize(&base.join("work")).unwrap(),
        };
        let proj = rt
            .create_project("Phim Bìa", TranslationProfile::Auto, None, true, true, "")
            .unwrap();

        let img = image::RgbImage::from_fn(320, 180, |x, y| {
            image::Rgb([(x % 255) as u8, (y % 255) as u8, 128])
        });
        let png_path = base.join("cover.png");
        let jpg_path = base.join("cover.jpg");
        let bad_path = base.join("corrupt.png");
        img.save(&png_path).unwrap();
        img.save(&jpg_path).unwrap();
        fs::write(&bad_path, b"not an image").unwrap();

        rt.import_project_cover(&proj.id, &png_path).unwrap();
        let saved_png = rt.project_cover(&proj.id).unwrap().unwrap();
        assert_eq!(&saved_png[..2], &[0xFF, 0xD8], "stored cover must be JPEG");

        rt.import_project_cover(&proj.id, &jpg_path).unwrap();
        let saved_jpg = rt.project_cover(&proj.id).unwrap().unwrap();
        assert_eq!(&saved_jpg[..2], &[0xFF, 0xD8], "stored cover must be JPEG");

        assert!(rt.import_project_cover(&proj.id, &bad_path).is_err());
        assert!(
            rt.project_cover(&proj.id).unwrap().is_some(),
            "corrupt import must preserve previous cover"
        );

        rt.save_project_cover(&proj.id, None).unwrap();
        assert!(rt.project_cover(&proj.id).unwrap().is_none());

        // Optional FFmpeg check for frame candidates if ffmpeg is installed on PATH.
        let mp4_path = base.join("tiny.mp4");
        let ffmpeg_ok = std::process::Command::new("ffmpeg")
            .args([
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc=duration=4:size=320x180:rate=10",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
            ])
            .arg(&mp4_path)
            .status()
            .is_ok_and(|s| s.success());
        if ffmpeg_ok {
            let candidates = rt.project_cover_candidates(&mp4_path).unwrap();
            assert!(!candidates.is_empty());
            for c in &candidates {
                assert_eq!(&c.jpeg[..2], &[0xFF, 0xD8]);
            }
        }
        let _ = fs::remove_dir_all(&base);
    }
}
