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

/// `<name>_<voice>.<ext>` beside `output`, or the first free `<name>_<voice>_2`, `_3` … when that one exists.
/// A video made again with another voice never replaces the earlier one.
pub(crate) fn variant_path(output: &Path, voice: &str) -> Result<PathBuf> {
    let stem = output.file_stem().context("Thiếu tên video")?;
    let extension = output.extension().context("Thiếu đuôi video")?;
    for attempt in 1..100 {
        let mut name = stem.to_os_string();
        name.push(format!("_{voice}"));
        if attempt > 1 {
            name.push(format!("_{attempt}"));
        }
        name.push(".");
        name.push(extension);
        let path = output.with_file_name(name);
        if !present(&path)? {
            return Ok(path);
        }
    }
    bail!("Có quá nhiều bản xuất cũ cạnh {}", output.display())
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

    pub fn mixed_recovery(&self) -> PathBuf {
        self.draft.with_extension("recovery.mp4")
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

#[cfg(test)]
mod tests {
    use super::variant_path;
    use std::fs;

    #[test]
    fn a_new_voice_gets_its_own_file_next_to_the_first_video() {
        let dir = std::env::temp_dir().join(format!("pha-ngu-variant-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let first = dir.join("phim_thuyetminh.mp4");
        fs::write(&first, b"first").unwrap();

        let second = variant_path(&first, "quang-son").unwrap();
        assert_eq!(second, dir.join("phim_thuyetminh_quang-son.mp4"));
        fs::write(&second, b"second").unwrap();

        // The same voice again must not replace the video made with it earlier.
        assert_eq!(
            variant_path(&first, "quang-son").unwrap(),
            dir.join("phim_thuyetminh_quang-son_2.mp4")
        );
        assert_eq!(
            variant_path(&first, "mai-anh").unwrap(),
            dir.join("phim_thuyetminh_mai-anh.mp4")
        );
        assert!(fs::read(&first).unwrap() == b"first");
        fs::remove_dir_all(&dir).unwrap();
    }
}
