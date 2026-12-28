use super::*;
use std::{
    io::{BufRead, BufReader},
    process::{Child, ChildStdout, Command, Stdio},
    sync::Mutex,
};

#[derive(Debug)]
pub(super) struct Monitor {
    child: Child,
    reader: BufReader<ChildStdout>,
}

impl Monitor {
    fn exchange(&mut self, event: serde_json::Value) -> Result<()> {
        writeln!(self.child.stdin.as_mut().context("QA stdin")?, "{event}")?;
        let mut reply = String::new();
        self.reader.read_line(&mut reply)?;
        ensure!(reply.trim() == "ok", "QA telemetry stopped: {reply}");
        Ok(())
    }
}

impl Runtime {
    pub fn enable_locked_inputs(&mut self) -> Result<()> {
        ensure!(
            self.settings.monitor.is_some()
                && self.settings.qa_through == Some(Stage::Translate)
                && self.work.ends_with("qa-locked-work")
                && self.work.join(".qa-copy").is_file(),
            "Expected isolated Translate QA"
        );
        self.settings.qa_locked = true;
        Ok(())
    }

    pub fn set_qa_stage_limit(&mut self, stage: Stage) {
        self.settings.qa_through = Some(stage);
    }

    pub fn set_qa_translation(&mut self, path: PathBuf) -> Result<()> {
        ensure!(
            self.settings.monitor.is_some(),
            "Translation import requires QA telemetry"
        );
        self.settings.qa_translation = Some(path.canonicalize()?);
        Ok(())
    }

    pub fn start_qa_monitor(&mut self, mode: &str) -> Result<()> {
        let mut child = Command::new(self.python())
            .args(["-X", "utf8", "-u"])
            .arg(self.root.join("qa/telemetry.py"))
            .arg(self.work.join("profiles"))
            .arg(mode)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()?;
        let reader = BufReader::new(child.stdout.take().context("QA stdout")?);
        let mut monitor = Monitor { child, reader };
        monitor.exchange(serde_json::json!({"event":"ready"}))?;
        self.settings.monitor = Some(Arc::new(Mutex::new(monitor)));
        Ok(())
    }

    pub fn qa_event(&self, event: serde_json::Value) -> Result<()> {
        if let Some(lock) = &self.settings.monitor {
            let mut monitor = lock
                .lock()
                .map_err(|_| anyhow::anyhow!("QA monitor poisoned"))?;
            let result = monitor.exchange(event.clone());
            if event["event"] == "finish" {
                ensure!(monitor.child.wait()?.success(), "QA profiler failed");
            }
            result?;
        }
        Ok(())
    }

    pub(crate) fn run_stage(
        &self,
        job: &Job,
        stage: Stage,
        base: &Path,
        dir: &Path,
        report: &mut Reporter<'_>,
    ) -> Result<()> {
        if self.settings.monitor.is_none() {
            return self.process_stage(job, stage, base, dir, report);
        }
        self.qa_event(serde_json::json!({"event":"start", "stage":stage.slug(), "job":job.id,
            "source":job.source,"base":base,"dir":dir,"full":job.full_source,"subs":job.use_subtitles,
            "burn":job.writes_captions(),"voice":job.voice,"project":job.project_id,
            "voice_folder":job.voice_folder, "stems":crate::cleanup::stem_cache_dir(&job.id),
            "profile":job.translation_profile,"cloud":self.cloud_settings()?}))?;
        let start = Instant::now();
        let result = self.process_stage(job, stage, base, dir, report);
        let measured = self.qa_event(serde_json::json!({"event":"end","seconds":start.elapsed().as_secs_f64(),"ok":result.is_ok()}));
        result.and(measured)
    }
}
