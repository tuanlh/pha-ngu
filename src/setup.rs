//! First-run preparation of an installed copy: the Python runtime with PyTorch CUDA and the pinned models.
//!
//! The installer ships only the app, `backend/`, FFmpeg and `uv`. Everything large is downloaded here,
//! into `%LOCALAPPDATA%\PhaNgu`, with the same pins `backend/bootstrap.ps1` uses. Every step can be run
//! again: `uv` and Hugging Face skip what is already on disk, so an interrupted download resumes.

use crate::layout::Layout;
use anyhow::{Context, Result, bail, ensure};
use std::{
    fs,
    io::Write,
    os::windows::{ffi::OsStrExt, process::CommandExt},
    path::{Path, PathBuf},
    process::Command,
};
use windows_sys::Win32::{
    Storage::FileSystem::GetDiskFreeSpaceExW, System::Threading::CREATE_NEW_CONSOLE,
};

/// Runtime (about 5 GB) and models (about 7.6 GB) plus room for the wheel cache while installing.
pub const MIN_FREE_BYTES: u64 = 25 * 1024 * 1024 * 1024;
const PINNED_FILES: [&str; 4] = [
    "backend/requirements-cuda.txt",
    "backend/requirements.txt",
    "backend/common.py",
    "backend/prepare_models.py",
];
const TORCH_INDEX: &str = "https://download.pytorch.org/whl/cu128";

fn fnv1a(bytes: &[u8], mut hash: u64) -> u64 {
    for byte in bytes {
        hash ^= u64::from(*byte);
        hash = hash.wrapping_mul(0x0000_0100_0000_01b3);
    }
    hash
}

/// Identifies the packages and model revisions this version of the app was built for.
pub fn fingerprint(root: &Path) -> Result<String> {
    let mut hash = 0xcbf2_9ce4_8422_2325_u64;
    for name in PINNED_FILES {
        let bytes = fs::read(root.join(name)).with_context(|| format!("Không đọc được {name}"))?;
        hash = fnv1a(name.as_bytes(), hash);
        hash = fnv1a(&bytes, hash);
    }
    Ok(format!("{hash:016x}"))
}

/// True when the app can run jobs: a source checkout manages its own runtime, an installed copy needs the
/// setup of this version (a newer version with other pins asks for it again).
pub fn is_ready(root: &Path, layout: &Layout) -> bool {
    if !layout.installed {
        return true;
    }
    let Ok(text) = fs::read_to_string(layout.ready_file()) else {
        return false;
    };
    let Ok(value) = serde_json::from_str::<serde_json::Value>(&text) else {
        return false;
    };
    let models_present = layout.hf_home().is_some_and(|dir| dir.is_dir())
        && layout.separator_models().is_some_and(|dir| dir.is_dir());
    layout.python().is_file()
        && models_present
        && fingerprint(root).is_ok_and(|now| value["fingerprint"].as_str() == Some(now.as_str()))
}

pub fn uv_path(root: &Path) -> PathBuf {
    if let Some(path) = std::env::var_os("DUB_UV") {
        return PathBuf::from(path);
    }
    let bundled = root.join("bin").join("uv.exe");
    if bundled.is_file() {
        bundled
    } else {
        PathBuf::from("uv")
    }
}

fn free_bytes(path: &Path) -> Result<u64> {
    let wide: Vec<u16> = path.as_os_str().encode_wide().chain(Some(0)).collect();
    let mut available = 0_u64;
    let ok = unsafe {
        GetDiskFreeSpaceExW(
            wide.as_ptr(),
            &mut available,
            std::ptr::null_mut(),
            std::ptr::null_mut(),
        )
    };
    ensure!(
        ok != 0,
        "Không đọc được dung lượng trống của {}",
        path.display()
    );
    Ok(available)
}

fn gpu_line() -> Result<String> {
    let output = Command::new("nvidia-smi")
        .args([
            "--query-gpu=name,driver_version,memory.total",
            "--format=csv,noheader",
        ])
        .output()
        .context(
            "Không chạy được nvidia-smi. Cần card NVIDIA và trình điều khiển (driver) mới nhất.",
        )?;
    ensure!(
        output.status.success(),
        "nvidia-smi báo lỗi. Cập nhật trình điều khiển NVIDIA rồi thử lại."
    );
    let text = String::from_utf8_lossy(&output.stdout);
    text.lines()
        .next()
        .map(|line| line.trim().to_string())
        .filter(|line| !line.is_empty())
        .context("Không thấy card NVIDIA nào")
}

fn step(out: &mut dyn Write, index: u32, label: &str, command: &mut Command) -> Result<()> {
    writeln!(out, "\n[{index}/5] {label}")?;
    out.flush()?;
    let status = command
        .status()
        .with_context(|| format!("Không chạy được bước: {label}"))?;
    if !status.success() {
        bail!(
            "Bước \"{label}\" thất bại (mã {}). Kiểm tra mạng rồi chạy lại: các phần đã tải sẽ được giữ.",
            status.code().unwrap_or(-1)
        );
    }
    Ok(())
}

/// Prepares the runtime and models. Output (including `uv` and download progress) goes to the console.
pub fn run(root: &Path, layout: &Layout, out: &mut dyn Write) -> Result<()> {
    let models = layout
        .models
        .clone()
        .context("Bản chạy từ mã nguồn tự quản lý runtime (backend/bootstrap.ps1)")?;
    let hf_home = layout.hf_home().context("Thiếu thư mục model")?;
    let separator = layout.separator_models().context("Thiếu thư mục model")?;
    for dir in [&layout.tools, &models, &hf_home, &separator] {
        fs::create_dir_all(dir).with_context(|| format!("Không tạo được {}", dir.display()))?;
    }
    writeln!(
        out,
        "Chuẩn bị Phá Ngữ lần đầu. Thư mục dữ liệu: {}",
        layout.tools.parent().unwrap_or(&layout.tools).display()
    )?;
    writeln!(out, "GPU: {}", gpu_line()?)?;
    let free = free_bytes(&layout.tools)?;
    ensure!(
        free >= MIN_FREE_BYTES,
        "Ổ đĩa còn {:.1} GB trống, cần ít nhất {} GB.",
        free as f64 / 1_073_741_824.0,
        MIN_FREE_BYTES / 1_073_741_824
    );

    let uv = uv_path(root);
    let python = layout.python();
    let apply_uv_env = |command: &mut Command| {
        command
            .current_dir(root)
            .env("UV_PYTHON_INSTALL_DIR", layout.tools.join("python"))
            .env("UV_CACHE_DIR", layout.tools.join("uv-cache"))
            .env("PYTHONUTF8", "1");
    };
    if !python.is_file() {
        let mut command = Command::new(&uv);
        command
            .args(["venv", "--managed-python", "--python", "3.12"])
            .arg(&layout.runtime);
        apply_uv_env(&mut command);
        step(
            out,
            1,
            "Tạo môi trường Python 3.12 (khoảng 30 MB)",
            &mut command,
        )?;
    } else {
        writeln!(out, "\n[1/5] Môi trường Python đã có.")?;
    }
    let mut command = Command::new(&uv);
    command
        .args(["pip", "install", "--python"])
        .arg(&python)
        .args(["--index", TORCH_INDEX, "--requirements"])
        .arg(root.join("backend/requirements-cuda.txt"));
    apply_uv_env(&mut command);
    step(out, 2, "Cài PyTorch CUDA 12.8 (khoảng 3 GB)", &mut command)?;

    let mut command = Command::new(&uv);
    command
        .args(["pip", "install", "--python"])
        .arg(&python)
        .arg("--constraints")
        .arg(root.join("backend/requirements-cuda.txt"))
        .arg("--requirements")
        .arg(root.join("backend/requirements.txt"));
    apply_uv_env(&mut command);
    step(
        out,
        3,
        "Cài các gói xử lý âm thanh, nhận dạng và giọng đọc",
        &mut command,
    )?;

    let mut command = Command::new(&python);
    command
        .args([
            "-c",
            "import torch; assert torch.cuda.is_available(), 'CUDA không khả dụng. Cập nhật driver NVIDIA.'; print(torch.cuda.get_device_name())",
        ])
        .current_dir(root)
        .env("PYTHONUTF8", "1");
    step(out, 4, "Kiểm tra PyTorch thấy được GPU", &mut command)?;

    let mut command = Command::new(&python);
    command
        .arg(root.join("backend/prepare_models.py"))
        .current_dir(root)
        .env("PYTHONUTF8", "1")
        .env("HF_HOME", &hf_home)
        .env("DUB_SEPARATOR_MODELS", &separator);
    step(
        out,
        5,
        "Tải các model đã ghim phiên bản (khoảng 7,6 GB)",
        &mut command,
    )?;

    let ready = serde_json::json!({
        "fingerprint": fingerprint(root)?,
        "version": env!("CARGO_PKG_VERSION"),
    });
    let temporary = layout.runtime.join("ready.json.tmp");
    fs::write(&temporary, serde_json::to_vec_pretty(&ready)?)?;
    fs::rename(&temporary, layout.ready_file())?;
    writeln!(out, "\nHoàn tất. Mở lại Phá Ngữ để dùng.")?;
    Ok(())
}

/// Opens the setup in its own console window and waits for it. True when the runtime is ready afterwards.
pub fn run_in_console_window() -> Result<bool> {
    let exe = std::env::current_exe()?.with_file_name("pha-ngu-setup.exe");
    let status = Command::new(&exe)
        .creation_flags(CREATE_NEW_CONSOLE)
        .status()
        .with_context(|| format!("Không mở được {}", exe.display()))?;
    Ok(status.success())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn app_dir(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("pha-ngu-setup-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("backend")).unwrap();
        for file in PINNED_FILES {
            fs::write(dir.join(file), format!("content of {file}")).unwrap();
        }
        dir
    }

    fn installed_layout(root: &Path) -> Layout {
        Layout::resolve(root, None, Some(root.join("appdata").into_os_string()))
    }

    #[test]
    fn the_fingerprint_follows_every_pinned_file() {
        let root = app_dir("fingerprint");
        let first = fingerprint(&root).unwrap();
        assert_eq!(first, fingerprint(&root).unwrap());
        for file in PINNED_FILES {
            let path = root.join(file);
            let before = fs::read(&path).unwrap();
            fs::write(&path, b"changed").unwrap();
            assert_ne!(first, fingerprint(&root).unwrap(), "{file}");
            fs::write(&path, before).unwrap();
        }
        assert_eq!(first, fingerprint(&root).unwrap());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn an_installed_copy_is_ready_only_after_a_setup_matching_this_version() {
        let root = app_dir("ready");
        let layout = installed_layout(&root);
        assert!(layout.installed);
        assert!(!is_ready(&root, &layout));
        fs::create_dir_all(layout.python().parent().unwrap()).unwrap();
        fs::write(layout.python(), b"").unwrap();
        for dir in [
            layout.hf_home().unwrap(),
            layout.separator_models().unwrap(),
        ] {
            fs::create_dir_all(dir).unwrap();
        }
        assert!(!is_ready(&root, &layout), "no ready.json yet");
        let marker = |fingerprint: &str| {
            fs::write(
                layout.ready_file(),
                serde_json::json!({ "fingerprint": fingerprint }).to_string(),
            )
            .unwrap();
        };
        marker("0000");
        assert!(!is_ready(&root, &layout), "other pins");
        marker(&fingerprint(&root).unwrap());
        assert!(is_ready(&root, &layout));
        fs::remove_file(layout.python()).unwrap();
        assert!(!is_ready(&root, &layout), "runtime deleted");
        fs::write(layout.python(), b"").unwrap();
        assert!(is_ready(&root, &layout));
        fs::remove_dir_all(layout.hf_home().unwrap()).unwrap();
        assert!(!is_ready(&root, &layout), "models deleted");
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn a_source_checkout_never_asks_for_the_setup() {
        let root = app_dir("checkout");
        fs::write(root.join("Cargo.toml"), "").unwrap();
        let layout = installed_layout(&root);
        assert!(!layout.installed);
        assert!(is_ready(&root, &layout));
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn free_space_of_an_existing_folder_is_readable() {
        assert!(free_bytes(&std::env::temp_dir()).unwrap() > 0);
    }
}
