use super::*;

impl Runtime {
    pub fn create(&self, source: &Path) -> Result<Job> {
        self.create_with_options(source, true)
    }

    pub fn create_with_options(&self, source: &Path, use_subtitles: bool) -> Result<Job> {
        self.create_with_profile(source, use_subtitles, TranslationProfile::Auto)
    }

    pub fn create_with_profile(
        &self,
        source: &Path,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
    ) -> Result<Job> {
        self.create_with_export_options(source, use_subtitles, translation_profile, false)
    }

    pub fn create_with_export_options(
        &self,
        source: &Path,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
        burn_subtitles: bool,
    ) -> Result<Job> {
        self.create_job(
            source,
            true,
            use_subtitles,
            translation_profile,
            None,
            None,
            burn_subtitles,
        )
    }

    pub fn create_preview(&self, source: &Path) -> Result<Job> {
        self.create_job(
            source,
            false,
            false,
            TranslationProfile::Auto,
            None,
            None,
            false,
        )
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn create_job(
        &self,
        source: &Path,
        full_source: bool,
        use_subtitles: bool,
        translation_profile: TranslationProfile,
        project_id: Option<String>,
        episode_order: Option<u32>,
        burn_subtitles: bool,
    ) -> Result<Job> {
        ensure!(
            source
                .extension()
                .is_some_and(|ext| ext.eq_ignore_ascii_case("mp4")),
            "Hãy chọn tệp MP4"
        );
        let filename = source.file_name().context("Thiếu tên video nguồn")?;
        let parent = source
            .parent()
            .filter(|path| !path.as_os_str().is_empty())
            .unwrap_or_else(|| Path::new("."))
            .canonicalize()
            .context("Không tìm thấy thư mục video nguồn")?;
        let source = parent.join(filename);
        let (source_length, source_modified) = fingerprint(&source)?;
        let id = format!("{:032}-{}", clock().as_nanos(), std::process::id());
        let dir = self.workspace(&id)?;
        let output = if full_source {
            let output = publish::output_path(&source)?;
            publish::ensure_available(&output)?;
            output
        } else {
            dir.join("Thuyet-minh-tieng-Viet-3-phut.mp4")
        };
        let voice = if full_source {
            self.voice_preference()?
        } else {
            default_voice()
        };
        fs::create_dir(&dir)?;
        let translation = self.cloud_settings()?;
        let job = Job {
            id,
            source,
            output,
            voice_folder: voice_folder(&voice),
            voice,
            earlier_outputs: Vec::new(),
            use_subtitles,
            burn_subtitles,
            recover_mixed_export: false,
            translation_profile,
            grid4_translation: translation.autonomous,
            translation_settings: Some(translation),
            description: None,
            project_id,
            episode_order,
            project_sync_pending: false,
            status: Status::Ready,
            stage: Stage::Preview,
            progress: 0.0,
            message: "Sẵn sàng xử lý video".into(),
            checkpoint_at: clock().as_secs(),
            elapsed_ms: Some(0),
            stage_elapsed_ms: BTreeMap::new(),
            elapsed_estimated: false,
            full_source,
            source_length,
            source_modified,
        };
        self.save(&job)?;
        Ok(job)
    }

    pub fn workspace(&self, id: &str) -> Result<PathBuf> {
        ensure!(
            !id.is_empty() && id.bytes().all(|byte| byte.is_ascii_digit() || byte == b'-'),
            "Mã công việc không hợp lệ"
        );
        Ok(self.work.join(id))
    }

    pub fn load(&self, id: &str) -> Result<Job> {
        match self.load_checkpoint(id) {
            Ok(job) => Ok(job),
            Err(error) => self.store.job(id)?.ok_or(error),
        }
    }

    pub(super) fn load_checkpoint(&self, id: &str) -> Result<Job> {
        let path = self.workspace(id)?.join("job.json");
        let mut job: Job = serde_json::from_reader(
            File::open(&path).with_context(|| path.display().to_string())?,
        )?;
        ensure!(job.id == id, "Mã checkpoint không khớp");
        if (job.elapsed_ms.is_none() || job.stage_elapsed_ms.is_empty())
            && job.status == Status::Complete
            && let Ok(log) = fs::read_to_string(path.with_file_name("health.log"))
        {
            if job.stage_elapsed_ms.is_empty() {
                job.stage_elapsed_ms = parse_stage_elapsed(&log);
            }
            if job.elapsed_ms.is_none() {
                job.elapsed_ms = estimate_elapsed(&log);
                job.elapsed_estimated = job.elapsed_ms.is_some();
            }
        }
        Ok(job)
    }

    pub fn latest(&self) -> Result<Option<Job>> {
        Ok(self
            .history()?
            .into_iter()
            .find(|job| job.full_source || job.status == Status::Complete))
    }

    pub(super) fn save(&self, job: &Job) -> Result<()> {
        let dir = self.workspace(&job.id)?;
        let tmp = dir.join("job.json.tmp");
        let mut file = File::create(&tmp)?;
        serde_json::to_writer_pretty(&mut file, job)?;
        file.write_all(b"\n")?;
        file.sync_all()?;
        drop(file);
        fs::rename(&tmp, dir.join("job.json")).context("Không thể lưu checkpoint")?;
        self.store.save(job).context("Không thể lưu lịch sử chạy")
    }

    pub(super) fn open_gpu_lock(&self) -> Result<File> {
        Ok(OpenOptions::new()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(self.work.join("gpu.lock"))?)
    }

    /// With `DUB_GPU_PIPELINE=1` a job holds `gpu.lock` only while a GPU stage runs, so several jobs may be
    /// started and one can translate on the cloud while another uses the GPU. Without it a job keeps the
    /// lock from start to finish (the default, and what the GUI relies on).
    pub(super) fn gpu_pipeline() -> bool {
        gpu_pipeline_enabled(std::env::var_os("DUB_GPU_PIPELINE").as_deref())
    }

    /// Waits for the GPU lock, polling so that a pause request is honoured while queued.
    pub(super) fn wait_for_gpu(&self, pause: &AtomicBool) -> Result<File> {
        let lock = self.open_gpu_lock()?;
        while fs2::FileExt::try_lock_exclusive(&lock).is_err() {
            ensure!(!pause.load(Ordering::Acquire), "Đã tạm dừng khi chờ GPU");
            thread::sleep(Duration::from_millis(500));
        }
        Ok(lock)
    }

    pub fn prepare_mixed_subtitle_recovery(&self, id: &str) -> Result<Job> {
        let lock = self.open_gpu_lock()?;
        fs2::FileExt::try_lock_exclusive(&lock).context("Đang có một công việc sử dụng GPU")?;
        let mut job = self.load(id)?;
        ensure!(
            job.full_source
                && job.stage == Stage::Export
                && matches!(job.status, Status::Failed | Status::Paused),
            "Chỉ có thể dùng bản trộn của job xuất MP4 bị lỗi hoặc đã tạm dừng"
        );
        ensure!(
            fingerprint(&job.source)? == (job.source_length, job.source_modified),
            "Video nguồn đã đổi. Hãy tạo công việc mới"
        );
        publish::ensure_available(&job.output)?;
        let dir = self.workspace(id)?;
        let publication = publish::Publication::new(&job.output, &dir, id);
        let mixed = publication.mixed_recovery();
        if !mixed.is_file() {
            ensure!(
                !job.burn_subtitles,
                "Chỉ dùng bản trộn tạm chưa có phụ đề Việt"
            );
            publish::ensure_available(&mixed)?;
            fs::rename(&publication.draft, &mixed)
                .context("Không bảo toàn được bản MP4 trộn âm tạm để phục hồi")?;
        }
        job.burn_subtitles = true;
        job.recover_mixed_export = true;
        self.save(&job)?;
        Ok(job)
    }

    pub fn start(&self, job: Job) -> Result<RunningJob> {
        self.start_inner(job, true)
    }

    pub fn start_prechecked(&self, job: Job) -> Result<RunningJob> {
        self.start_inner(job, false)
    }

    fn start_inner(&self, job: Job, check_cloud: bool) -> Result<RunningJob> {
        let lock = if Self::gpu_pipeline() {
            None
        } else {
            let lock = self.open_gpu_lock()?;
            fs2::FileExt::try_lock_exclusive(&lock).context("Đang có một công việc sử dụng GPU")?;
            Some(lock)
        };
        let job = self.load(&job.id)?;
        ensure!(job.status != Status::Complete, "Công việc đã hoàn tất");
        // Translation runs on the cloud model: check before hours of GPU work.
        if check_cloud && job.stage.index() <= Stage::Translate.index() {
            self.ensure_translation_ready(job.translation_settings.as_ref(), &AtomicBool::new(false))?;
        }
        if job.stage != Stage::Export {
            publish::ensure_available(&job.output)?;
        }
        ensure!(
            fingerprint(&job.source)? == (job.source_length, job.source_modified),
            "Video nguồn đã đổi. Hãy tạo công việc mới"
        );
        let runtime = self.clone();
        let pause = Arc::new(AtomicBool::new(false));
        let signal = pause.clone();
        let worker = thread::Builder::new()
            .name("dubbing-worker".into())
            .spawn(move || {
                let _lock = lock;
                runtime.execute(job, &signal);
            })?;
        Ok(RunningJob { pause, worker })
    }

    /// Makes a finished job read with another voice: the next run starts at the voice step and goes on through
    /// the mix to a new MP4. The translation, the stems and the old video stay as they are; the old video is
    /// listed in `earlier_outputs`. Returns the job ready to `start`.
    pub fn restart_with_voice(&self, id: &str, voice: &str) -> Result<Job> {
        ensure!(
            self.voices()?.iter().any(|item| item.id == voice),
            "Giọng tiếng Việt không hợp lệ"
        );
        let mut job = self.load(id)?;
        ensure!(
            job.status == Status::Complete,
            "Chỉ đổi giọng được khi video đã xuất xong"
        );
        ensure!(
            job.voice != voice,
            "Video này đã đọc bằng giọng đó. Hãy chọn giọng khác"
        );
        let dir = self.workspace(id)?;
        // `translation.json` is preserved in Group 1 debug files. Stems live in the user temp cache
        // (or legacy job dir) and are auto-regenerated from `job.source` if the temp folder was cleared.
        ensure!(
            dir.join("translation.json").is_file(),
            "Công việc không còn translation.json (đã bị dọn hoặc xóa), nên không đọc lại bằng giọng khác được. Hãy thuyết minh lại video"
        );
        let stem_dir = cleanup::stem_cache_dir(id);
        let has_stems = (dir.join("backing.wav").is_file() && dir.join("vocals.wav").is_file())
            || (stem_dir.join("backing.wav").is_file() && stem_dir.join("vocals.wav").is_file());
        if !has_stems {
            ensure!(
                job.source.is_file(),
                "Không còn tệp tách nhạc trong thư mục tạm và cũng không tìm thấy video nguồn {}, nên không đọc lại bằng giọng khác được.",
                job.source.display()
            );
        }
        let first_output = if job.full_source {
            publish::output_path(&job.source)?
        } else {
            dir.join("Thuyet-minh-tieng-Viet-3-phut.mp4")
        };
        let output = publish::variant_path(&first_output, voice)?;
        if job.output.is_file() && !job.earlier_outputs.contains(&job.output) {
            job.earlier_outputs.push(job.output.clone());
        }
        job.output = output;
        job.voice = voice.into();
        job.voice_folder = voice_folder(voice);
        job.recover_mixed_export = false;
        job.stage = Stage::Voice;
        job.status = Status::Ready;
        job.progress = Stage::Voice.index() as f32 / Stage::ALL.len() as f32;
        job.message = "Sẵn sàng đọc lại bằng giọng mới".into();
        job.checkpoint_at = clock().as_secs();
        self.save(&job)?;
        self.health(Some(id), &format!("restart from voice stage voice={voice}"))?;
        Ok(job)
    }

    /// `restart_with_voice` and `start` in one step. When the run cannot start (another job holds the GPU, the
    /// source video changed, the cloud is not set up) the finished job is put back as it was.
    pub fn start_with_voice(&self, id: &str, voice: &str) -> Result<(Job, RunningJob)> {
        let before = self.load(id)?;
        let job = self.restart_with_voice(id, voice)?;
        match self.start(job.clone()) {
            Ok(running) => Ok((job, running)),
            Err(error) => {
                self.save(&before)?;
                Err(error)
            }
        }
    }

    /// Run an isolated stage against artifacts in an existing job, without changing its checkpoint.
    pub fn verify_stage(&self, id: &str, stage: Stage) -> Result<PathBuf> {
        let lock = OpenOptions::new()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(self.work.join("gpu.lock"))?;
        fs2::FileExt::try_lock_exclusive(&lock).context("Đang có một công việc sử dụng GPU")?;
        let job = self.load(id)?;
        let base = self.workspace(id)?;
        let dir = base.join(format!("verify-{}-{}", stage.slug(), clock().as_nanos()));
        fs::create_dir(&dir)?;
        let pause = AtomicBool::new(false);
        let mut observer = |p: Option<f32>, text: &str| {
            if p.is_some() || !text.is_empty() {
                println!("{p:?} {text}");
            }
            Ok(())
        };
        let log = dir.join("verify.log");
        self.run_stage(
            &job,
            stage,
            &base,
            &dir,
            &mut Reporter {
                pause: &pause,
                log: &log,
                notify: &mut observer,
            },
        )?;
        Ok(dir)
    }

    fn execute(&self, mut job: Job, pause: &AtomicBool) {
        job.elapsed_estimated |= job.elapsed_ms.is_none() && job.status != Status::Ready;
        let timer = JobTimer {
            previous_ms: job.elapsed_ms.unwrap_or(0),
            started: Instant::now(),
        };
        let result = self.execute_inner(&mut job, pause, &timer);
        if let Err(error) = result {
            let paused = pause.load(Ordering::Acquire);
            job.status = if paused {
                Status::Paused
            } else {
                Status::Failed
            };
            job.message = if paused {
                "Đã tạm dừng. Có thể tiếp tục từ bước hiện tại.".into()
            } else {
                format!("{error:#}")
            };
            job.checkpoint_at = clock().as_secs();
            timer.record(&mut job);
            if let Err(save_error) = self.save(&job) {
                eprintln!("Checkpoint: {save_error:#}. Job: {error:#}");
            }
        } else {
            self.clean_completed(&job);
        }
    }

    fn clean_completed(&self, job: &Job) {
        if cleanup::LOCKED {
            return;
        }
        if job.full_source
            && job.output.is_file()
            && let Err(error) = self
                .workspace(&job.id)
                .and_then(|dir| cleanup::completed(&dir))
        {
            let _ = self.health(Some(&job.id), &format!("cleanup pending: {error:#}"));
        }
    }

    fn execute_inner(&self, job: &mut Job, pause: &AtomicBool, timer: &JobTimer) -> Result<()> {
        let dir = self.workspace(&job.id)?;
        for stage in Stage::ALL.into_iter().skip(job.stage.index()) {
            job.stage = stage;
            let _gpu = if Self::gpu_pipeline() && stage_uses_gpu(stage) {
                job.message = "Đang chờ GPU".into();
                self.save(job)?;
                Some(self.wait_for_gpu(pause)?)
            } else {
                None
            };
            job.status = Status::Running;
            job.progress = stage.index() as f32 / Stage::ALL.len() as f32;
            job.message = stage.label().into();
            job.checkpoint_at = clock().as_secs();
            timer.record(job);
            self.save(job)?;
            let started = Instant::now();
            let mut last_save = started;
            let mut checkpoint = started;
            let mut last_activity = started;
            let mut last_message = job.message.clone();
            let snapshot = job.clone();
            let log = dir.join(format!("{}.log", stage.slug()));
            let mut notify = |fraction: Option<f32>, message: &str| -> Result<()> {
                if let Some(progress) = fraction {
                    job.progress = job.progress.max(stage_progress(stage, progress));
                    last_activity = Instant::now();
                }
                if !message.is_empty() {
                    last_message = message.to_owned();
                    last_activity = Instant::now();
                }
                let stale = last_activity.elapsed() >= CHECKPOINT_INTERVAL;
                job.message = if stale {
                    format!(
                        "Chưa có tiến độ mới trong {} giây. Có thể tạm dừng rồi thử lại.",
                        last_activity.elapsed().as_secs()
                    )
                } else {
                    last_message.clone()
                };
                if checkpoint.elapsed() >= CHECKPOINT_INTERVAL {
                    job.checkpoint_at = clock().as_secs();
                    self.health(
                        Some(&job.id),
                        &format!(
                            "process stage={} elapsed={}s no_progress={}s stale={stale}",
                            stage.slug(),
                            started.elapsed().as_secs(),
                            last_activity.elapsed().as_secs()
                        ),
                    )?;
                    checkpoint = Instant::now();
                }
                if last_save.elapsed() >= Duration::from_secs(1) {
                    timer.record(job);
                    self.save(job)?;
                    last_save = Instant::now();
                }
                Ok(())
            };
            let mut reporter = Reporter {
                pause,
                log: &log,
                notify: &mut notify,
            };
            reporter.say("")?;
            self.run_stage(&snapshot, stage, &dir, &dir, &mut reporter)
                .with_context(|| stage.label())?;
            let stage_ms = u64::try_from(started.elapsed().as_millis()).unwrap_or(u64::MAX);
            job.stage_elapsed_ms.insert(stage.slug().into(), stage_ms);
            job.checkpoint_at = clock().as_secs();
            timer.record(job);
            self.save(job)?;
            self.health(
                Some(&job.id),
                &format!(
                    "finished {} {:.3}s",
                    stage.slug(),
                    started.elapsed().as_secs_f64()
                ),
            )?;
            if stage == Stage::Translate && job.project_id.is_some()
                && job.translation_settings.as_ref().is_some_and(|s| s.autonomous)
                && !self.settings.qa_locked && self.settings.qa_translation.is_none()
                && !pause.load(std::sync::atomic::Ordering::Relaxed)
                && let Err(error) = self.sync_episode(job)
            {
                self.health(Some(&job.id), &format!("Project Bible pending: {error:#}"))?;
            }
            if self.settings.qa_through == Some(stage)
                && let Some(next) = Stage::ALL.get(stage.index() + 1)
            {
                job.stage = *next;
                job.status = Status::Paused;
                job.message = "QA đã dừng sau bước vừa xác nhận".into();
                self.save(job)?;
                return Ok(());
            }
        }
        job.recover_mixed_export = false;
        job.status = Status::Complete;
        job.progress = 1.0;
        job.project_sync_pending = false;
        job.message = match self.sync_episode(job) {
            Ok(()) => "Video thuyết minh đã sẵn sàng".into(),
            Err(error) => {
                let _ = self.health(Some(&job.id), &format!("Project Bible pending: {error:#}"));
                job.project_sync_pending = true;
                PENDING_SYNC_MESSAGE.into()
            }
        };
        job.checkpoint_at = clock().as_secs();
        timer.record(job);
        self.save(job)
    }

    fn health(&self, id: Option<&str>, message: &str) -> Result<()> {
        let dir = id
            .map(|id| self.workspace(id))
            .transpose()?
            .unwrap_or_else(|| self.work.clone());
        let line = format!("{} {message}\n", clock().as_secs());
        let mut log = OpenOptions::new()
            .create(true)
            .append(true)
            .open(dir.join("health.log"))?;
        log.write_all(line.as_bytes())?;
        Ok(())
    }

    pub fn ui_heartbeat(&self, id: Option<&str>, frame_age: Duration) -> Result<()> {
        self.health(
            id,
            &format!(
                "ui frame_age_ms={} stale={}",
                frame_age.as_millis(),
                frame_age >= CHECKPOINT_INTERVAL
            ),
        )
    }
}
