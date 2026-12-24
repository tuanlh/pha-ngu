use anyhow::{Context, Result, bail};
use serde::Deserialize;
use std::{
    fs::File,
    io::{BufRead, BufReader, Write},
    os::windows::{io::AsRawHandle, process::CommandExt},
    path::Path,
    process::{Command, Stdio},
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc,
    },
    time::{Duration, Instant},
};
use windows_sys::Win32::{
    Foundation::{CloseHandle, HANDLE},
    System::{JobObjects::*, Threading::CREATE_NO_WINDOW},
};

pub(crate) fn hidden(program: impl AsRef<std::ffi::OsStr>) -> Command {
    let mut command = Command::new(program);
    command.creation_flags(CREATE_NO_WINDOW);
    command
}

/// Run a setup or readiness process without capturing account output.
pub(crate) fn agy_process(
    command: &mut Command,
    cancel: &AtomicBool,
    timeout: Duration,
) -> Result<std::process::ExitStatus> {
    ensure_not_cancelled(cancel)?;
    let tree = ProcessTree::new()?;
    let mut child = command
        .spawn()
        .context("Không khởi động được Antigravity")?;
    if let Err(error) = tree.attach(&child)
        && child.try_wait()?.is_none()
    {
        let _ = child.kill();
        let _ = child.wait();
        return Err(error.context("Không thể quản lý tiến trình Antigravity"));
    }
    let started = Instant::now();
    loop {
        if let Some(status) = child.try_wait()? {
            ensure_not_cancelled(cancel)?;
            return Ok(status);
        }
        if cancel.load(Ordering::Acquire) || started.elapsed() >= timeout {
            tree.stop();
            let _ = child.wait();
            ensure_not_cancelled(cancel)?;
            bail!("Antigravity quá thời gian chờ. Hãy thử lại.");
        }
        std::thread::sleep(Duration::from_millis(40));
    }
}

fn ensure_not_cancelled(cancel: &AtomicBool) -> Result<()> {
    anyhow::ensure!(
        !cancel.load(Ordering::Acquire),
        "Đã hủy thao tác Antigravity."
    );
    Ok(())
}

struct ProcessTree(HANDLE);
impl ProcessTree {
    fn new() -> Result<Self> {
        let handle = unsafe { CreateJobObjectW(std::ptr::null(), std::ptr::null()) };
        if handle.is_null() {
            return Err(std::io::Error::last_os_error().into());
        }
        let tree = Self(handle);
        let mut info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if unsafe {
            SetInformationJobObject(
                handle,
                JobObjectExtendedLimitInformation,
                (&info as *const JOBOBJECT_EXTENDED_LIMIT_INFORMATION).cast(),
                std::mem::size_of_val(&info) as u32,
            )
        } == 0
        {
            return Err(std::io::Error::last_os_error().into());
        }
        Ok(tree)
    }

    fn attach(&self, child: &std::process::Child) -> Result<()> {
        if unsafe { AssignProcessToJobObject(self.0, child.as_raw_handle()) } == 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        Ok(())
    }

    fn stop(&self) {
        unsafe {
            TerminateJobObject(self.0, 1);
        }
    }
}
impl Drop for ProcessTree {
    fn drop(&mut self) {
        unsafe {
            CloseHandle(self.0);
        }
    }
}

#[derive(Deserialize)]
struct ModelProgress {
    progress: f32,
    message: String,
}

pub(crate) fn map_out_time(microseconds: f64, seconds: f64, start: f32, end: f32) -> Option<f32> {
    if !microseconds.is_finite() || !seconds.is_finite() || seconds <= 0.0 {
        return None;
    }
    let frac = (microseconds / (seconds * 1_000_000.0)).clamp(0.0, 1.0) as f32;
    Some(start + (end - start) * frac)
}

pub(crate) struct Reporter<'a> {
    pub pause: &'a AtomicBool,
    pub log: &'a Path,
    pub notify: &'a mut dyn FnMut(Option<f32>, &str) -> Result<()>,
}

impl Reporter<'_> {
    pub fn check(&mut self, progress: Option<f32>, message: &str) -> Result<()> {
        if self.pause.load(Ordering::Acquire) {
            bail!("Đã yêu cầu tạm dừng");
        }
        (self.notify)(progress, message)
    }

    pub fn say(&mut self, message: &str) -> Result<()> {
        self.check(None, message)
    }

    pub fn run(&mut self, command: &mut Command, time_scale: Option<f64>) -> Result<()> {
        self.run_ranged(command, time_scale.map(|seconds| (seconds, 0.0, 1.0)))
    }

    pub fn run_ranged(
        &mut self,
        command: &mut Command,
        time_scale: Option<(f64, f32, f32)>,
    ) -> Result<()> {
        self.say("")?;
        let mut log = File::options().append(true).create(true).open(self.log)?;
        writeln!(log, "spawn {command:?}")?;
        let tree = ProcessTree::new()?;
        let mut child = command
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .context("Không khởi động được tiến trình")?;
        if let Err(error) = tree.attach(&child)
            && child.try_wait()?.is_none()
        {
            let _ = child.kill();
            let _ = child.wait();
            return Err(error.context("Không thể bảo vệ cây tiến trình Windows"));
        }
        let out = child.stdout.take().context("Thiếu stdout")?;
        let err = child.stderr.take().context("Thiếu stderr")?;
        let (send, receive) = mpsc::channel();
        let err_send = send.clone();
        let stdout_reader = std::thread::spawn(move || drain(out, true, send));
        let stderr_reader = std::thread::spawn(move || drain(err, false, err_send));
        let mut ended = None;
        let mut terminal = String::new();
        let started = Instant::now();
        let mut last_tick = started;
        let run = (|| {
            loop {
                if self.pause.load(Ordering::Acquire) {
                    tree.stop();
                    bail!("Đã yêu cầu tạm dừng");
                }
                if last_tick.elapsed() >= Duration::from_millis(200) {
                    self.say("")?;
                    last_tick = Instant::now();
                }
                match receive.recv_timeout(Duration::from_millis(200)) {
                    Ok((from_stdout, line)) => {
                        writeln!(log, "{line}")?;
                        if !from_stdout && !line.trim().is_empty() {
                            terminal = line.clone();
                        }
                        if from_stdout {
                            if let Ok(event) = serde_json::from_str::<ModelProgress>(&line) {
                                let fraction = event
                                    .progress
                                    .is_finite()
                                    .then_some(event.progress.clamp(0.0, 1.0));
                                self.check(fraction, &event.message)?;
                            } else if let (Some((seconds, start, end)), Some(time)) =
                                (time_scale, line.strip_prefix("out_time_us="))
                                && let Ok(microseconds) = time.parse::<f64>()
                            {
                                self.check(map_out_time(microseconds, seconds, start, end), "")?;
                            }
                        }
                    }
                    Err(mpsc::RecvTimeoutError::Timeout) => self.say("")?,
                    Err(mpsc::RecvTimeoutError::Disconnected) => {
                        if let Some(status) = ended.or(child.try_wait()?) {
                            writeln!(
                                log,
                                "exit {status}; elapsed {:.3} s",
                                started.elapsed().as_secs_f64()
                            )?;
                            if !status.success() {
                                bail!("Tiến trình trả về {status}. {terminal}");
                            }
                            return Ok(());
                        }
                        self.say("")?;
                        std::thread::sleep(Duration::from_millis(5));
                    }
                }
                if ended.is_none() {
                    ended = child.try_wait()?;
                    if ended.is_some() {
                        tree.stop();
                    }
                }
            }
        })();
        if run.is_err() {
            tree.stop();
            let _ = child.kill();
        }
        let _ = child.wait();
        drop(tree);
        let _ = stdout_reader.join();
        let _ = stderr_reader.join();
        run
    }

    pub fn run_parallel(
        &mut self,
        tasks: Vec<(Command, f64)>,
        progress_range: (f32, f32),
    ) -> Result<()> {
        if tasks.is_empty() {
            return Ok(());
        }
        let (start_progress, end_progress) = progress_range;
        let task_dur_us: Vec<f64> = tasks
            .iter()
            .map(|(_, s)| s.max(0.001) * 1_000_000.0)
            .collect();
        let total_us = task_dur_us.iter().sum::<f64>().max(1.0);
        let task_count = tasks.len();
        self.say("")?;
        let mut log = File::options().append(true).create(true).open(self.log)?;
        for (idx, (command, _)) in tasks.iter().enumerate() {
            writeln!(log, "spawn[{idx}] {command:?}")?;
        }

        enum WorkerEvent {
            Progress(usize, f64),
            Done {
                idx: usize,
                elapsed: f64,
                result: Result<(), String>,
            },
        }

        let cancel = AtomicBool::new(false);
        let (tx, rx) = mpsc::channel::<WorkerEvent>();
        let pause = self.pause;
        let mut done_us = vec![0.0_f64; task_count];
        let mut finished = 0_usize;
        let mut first_error: Option<anyhow::Error> = None;

        let scope_result: Result<()> = std::thread::scope(|scope| {
            for (idx, (mut command, _)) in tasks.into_iter().enumerate() {
                let tx = tx.clone();
                let cancel = &cancel;
                scope.spawn(move || {
                    let started = Instant::now();
                    let worker_run = (|| -> Result<(), String> {
                        let tree = ProcessTree::new().map_err(|e| e.to_string())?;
                        let mut child = command
                            .stdin(Stdio::null())
                            .stdout(Stdio::piped())
                            .stderr(Stdio::piped())
                            .spawn()
                            .map_err(|e| format!("Không khởi động được tiến trình [{idx}]: {e}"))?;
                        if let Err(error) = tree.attach(&child)
                            && child.try_wait().map_err(|e| e.to_string())?.is_none()
                        {
                            let _ = child.kill();
                            let _ = child.wait();
                            return Err(format!(
                                "Không thể bảo vệ cây tiến trình Windows [{idx}]: {error}"
                            ));
                        }
                        let out = child
                            .stdout
                            .take()
                            .ok_or_else(|| format!("Thiếu stdout [{idx}]"))?;
                        let err = child
                            .stderr
                            .take()
                            .ok_or_else(|| format!("Thiếu stderr [{idx}]"))?;
                        let (line_tx, line_rx) = mpsc::channel();
                        let err_tx = line_tx.clone();
                        let stdout_reader = std::thread::spawn(move || drain(out, true, line_tx));
                        let stderr_reader = std::thread::spawn(move || drain(err, false, err_tx));
                        let mut ended = None;
                        let mut terminal = String::new();
                        let res = loop {
                            if pause.load(Ordering::Acquire) || cancel.load(Ordering::Acquire) {
                                tree.stop();
                                let _ = child.kill();
                                break Err("Đã hủy tiến trình song song".to_owned());
                            }
                            match line_rx.recv_timeout(Duration::from_millis(200)) {
                                Ok((from_stdout, line)) => {
                                    if !from_stdout && !line.trim().is_empty() {
                                        terminal = line;
                                    } else if from_stdout
                                        && let Some(time) = line.strip_prefix("out_time_us=")
                                        && let Ok(us) = time.parse::<f64>()
                                    {
                                        let _ = tx.send(WorkerEvent::Progress(idx, us));
                                    }
                                }
                                Err(mpsc::RecvTimeoutError::Timeout) => {}
                                Err(mpsc::RecvTimeoutError::Disconnected) => {
                                    if let Some(status) =
                                        ended.or(child.try_wait().map_err(|e| e.to_string())?)
                                    {
                                        if status.success() {
                                            break Ok(());
                                        }
                                        break Err(format!(
                                            "Tiến trình [{idx}] trả về {status}. {terminal}"
                                        ));
                                    }
                                    std::thread::sleep(Duration::from_millis(5));
                                }
                            }
                            if ended.is_none() {
                                ended = child.try_wait().map_err(|e| e.to_string())?;
                                if ended.is_some() {
                                    tree.stop();
                                }
                            }
                        };
                        let _ = child.wait();
                        drop(tree);
                        let _ = stdout_reader.join();
                        let _ = stderr_reader.join();
                        res
                    })();
                    let _ = tx.send(WorkerEvent::Done {
                        idx,
                        elapsed: started.elapsed().as_secs_f64(),
                        result: worker_run,
                    });
                });
            }
            drop(tx);

            while finished < task_count {
                if self.pause.load(Ordering::Acquire) {
                    cancel.store(true, Ordering::Release);
                    return Err(anyhow::anyhow!("Đã yêu cầu tạm dừng"));
                }
                match rx.recv_timeout(Duration::from_millis(200)) {
                    Ok(WorkerEvent::Progress(idx, us)) => {
                        done_us[idx] = us.clamp(0.0, task_dur_us[idx]);
                        let frac = (done_us.iter().sum::<f64>() / total_us).clamp(0.0, 1.0) as f32;
                        if let Err(err) = self.check(
                            Some(start_progress + (end_progress - start_progress) * frac),
                            "",
                        ) {
                            cancel.store(true, Ordering::Release);
                            return Err(err);
                        }
                    }
                    Ok(WorkerEvent::Done {
                        idx,
                        elapsed,
                        result,
                    }) => {
                        finished += 1;
                        match result {
                            Ok(()) => {
                                done_us[idx] = task_dur_us[idx];
                                writeln!(log, "exit[{idx}] ok; elapsed {elapsed:.3} s")?;
                            }
                            Err(msg) => {
                                writeln!(log, "exit[{idx}] err: {msg}; elapsed {elapsed:.3} s")?;
                                if first_error.is_none() {
                                    first_error = Some(anyhow::anyhow!("{msg}"));
                                }
                                cancel.store(true, Ordering::Release);
                            }
                        }
                    }
                    Err(mpsc::RecvTimeoutError::Timeout) => {
                        if let Err(err) = self.say("") {
                            cancel.store(true, Ordering::Release);
                            return Err(err);
                        }
                    }
                    Err(mpsc::RecvTimeoutError::Disconnected) => break,
                }
            }
            Ok(())
        });

        scope_result?;
        if let Some(err) = first_error {
            return Err(err);
        }
        self.check(Some(end_progress), "")?;
        Ok(())
    }
}

fn drain(stream: impl std::io::Read, is_stdout: bool, send: mpsc::Sender<(bool, String)>) {
    for line in BufReader::new(stream).split(b'\n').map_while(Result::ok) {
        let line = String::from_utf8_lossy(&line).trim().to_owned();
        if send.send((is_stdout, line)).is_err() {
            return;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::map_out_time;

    #[test]
    fn maps_out_time_within_subrange_and_clamps_bounds() {
        assert_eq!(map_out_time(0.0, 10.0, 0.2, 0.8), Some(0.2));
        let mid = map_out_time(5_000_000.0, 10.0, 0.2, 0.8).unwrap();
        assert!((mid - 0.5).abs() < 1e-6);
        assert_eq!(map_out_time(10_000_000.0, 10.0, 0.2, 0.8), Some(0.8));
        assert_eq!(map_out_time(-100.0, 10.0, 0.2, 0.8), Some(0.2));
        assert_eq!(map_out_time(20_000_000.0, 10.0, 0.2, 0.8), Some(0.8));
        assert_eq!(map_out_time(1_000.0, 0.0, 0.2, 0.8), None);
        assert_eq!(map_out_time(f64::NAN, 10.0, 0.2, 0.8), None);
    }
}
