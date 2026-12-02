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
                            } else if let (Some(seconds), Some(time)) =
                                (time_scale, line.strip_prefix("out_time_us="))
                                && let Ok(microseconds) = time.parse::<f64>()
                            {
                                self.check(
                                    Some((microseconds / (seconds * 1_000_000.0)) as f32),
                                    "",
                                )?;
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
                        std::thread::sleep(Duration::from_millis(100));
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
}

fn drain(stream: impl std::io::Read, is_stdout: bool, send: mpsc::Sender<(bool, String)>) {
    for line in BufReader::new(stream).split(b'\n').map_while(Result::ok) {
        let line = String::from_utf8_lossy(&line).trim().to_owned();
        if send.send((is_stdout, line)).is_err() {
            return;
        }
    }
}
