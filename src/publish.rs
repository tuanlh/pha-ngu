use anyhow::{Context, Result, bail};
use serde::{Deserialize, Serialize};
use std::{
    fs::{self, File, OpenOptions},
    io::{ErrorKind, Write},
    os::windows::{ffi::OsStrExt, io::AsRawHandle},
    path::{Path, PathBuf},
};
use windows_sys::Win32::Storage::FileSystem::{
    BY_HANDLE_FILE_INFORMATION, GetFileInformationByHandle, MOVEFILE_WRITE_THROUGH, MoveFileExW,
};

pub(crate) fn output_path(source: &Path) -> Result<PathBuf> {
    let mut name = source
        .file_stem()
        .context("Thiếu tên video")?
        .to_os_string();
    name.push("_thuyetminh.");
    name.push(source.extension().context("Thiếu đuôi video")?);
    Ok(source.with_file_name(name))
}

fn present(path: &Path) -> Result<bool> {
    match fs::symlink_metadata(path) {
        Ok(_) => Ok(true),
        Err(error) if error.kind() == ErrorKind::NotFound => Ok(false),
        Err(error) => Err(error).with_context(|| format!("Không thể kiểm tra {}", path.display())),
    }
}

pub(crate) fn ensure_available(path: &Path) -> Result<()> {
    if present(path)? {
        bail!(
            "Tệp đầu ra đã tồn tại: {}. Hãy đổi tên hoặc chuyển tệp đó trước khi chạy.",
            path.display()
        );
    }
    Ok(())
}

#[derive(Debug, PartialEq, Eq, Serialize, Deserialize)]
struct FileIdentity {
    volume: u32,
    file_index: u64,
    size: u64,
    modified: u64,
}

fn identity(file: &File) -> Result<FileIdentity> {
    let mut info = BY_HANDLE_FILE_INFORMATION::default();
    // The handle is borrowed for this call and remains valid until it returns.
    if unsafe { GetFileInformationByHandle(file.as_raw_handle(), &mut info) } == 0 {
        return Err(std::io::Error::last_os_error().into());
    }
    let join = |high: u32, low| (u64::from(high) << 32) | u64::from(low);
    Ok(FileIdentity {
        volume: info.dwVolumeSerialNumber,
        file_index: join(info.nFileIndexHigh, info.nFileIndexLow),
        size: join(info.nFileSizeHigh, info.nFileSizeLow),
        modified: join(
            info.ftLastWriteTime.dwHighDateTime,
            info.ftLastWriteTime.dwLowDateTime,
        ),
    })
}

pub(crate) struct Publication<'a> {
    output: &'a Path,
    pub draft: PathBuf,
    marker: PathBuf,
}

impl<'a> Publication<'a> {
    pub fn new(output: &'a Path, work: &Path, job_id: &str) -> Self {
        Self {
            output,
            draft: output.with_file_name(format!(".pha-ngu-{job_id}.partial.mp4")),
            marker: work.join("publication.json"),
        }
    }

    /// Handles interruption either before or after the last atomic move.
    pub fn recover(&self) -> Result<bool> {
        let proof: Option<FileIdentity> = match File::open(&self.marker) {
            Ok(marker) => Some(serde_json::from_reader(marker)?),
            Err(error) if error.kind() == ErrorKind::NotFound => None,
            Err(error) => return Err(error.into()),
        };
        if present(self.output)? {
            if let Some(proof) = &proof
                && let Ok(file) = File::open(self.output)
                && identity(&file)? == *proof
            {
                return Ok(true);
            }
            ensure_available(self.output)?;
        }
        if let Some(proof) = &proof
            && let Ok(file) = File::open(&self.draft)
            && identity(&file)? == *proof
        {
            drop(file);
            self.move_into_place()?;
            return Ok(true);
        }
        Ok(false)
    }

    pub fn publish(&self) -> Result<()> {
        let file = OpenOptions::new().write(true).open(&self.draft)?;
        file.sync_all()?;
        let proof = identity(&file)?;
        drop(file);
        let pending = self.marker.with_extension("tmp");
        let mut marker = File::create(&pending)?;
        serde_json::to_writer(&mut marker, &proof)?;
        marker.flush()?;
        marker.sync_all()?;
        drop(marker);
        fs::rename(pending, &self.marker)?;
        self.move_into_place()
    }

    fn move_into_place(&self) -> Result<()> {
        let from: Vec<_> = self.draft.as_os_str().encode_wide().chain([0]).collect();
        let to: Vec<_> = self.output.as_os_str().encode_wide().chain([0]).collect();
        // The draft is on the destination volume. No overwrite flag is supplied.
        if unsafe { MoveFileExW(from.as_ptr(), to.as_ptr(), MOVEFILE_WRITE_THROUGH) } == 0 {
            let error = std::io::Error::last_os_error();
            ensure_available(self.output)?;
            return Err(error).with_context(|| format!("Không thể ghi {}", self.output.display()));
        }
        Ok(())
    }
}
