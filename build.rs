#[path = "src/ui/logo.rs"]
mod logo;

use std::{env, io::Write, path::PathBuf};

fn main() -> std::io::Result<()> {
    println!("cargo:rerun-if-changed=src/ui/logo.rs");
    if env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("windows") {
        return Ok(());
    }
    let path =
        PathBuf::from(env::var_os("OUT_DIR").expect("Cargo output directory")).join("pha-ngu.ico");
    let widths = [16_u32, 32, 48, 64, 256];
    let mut ico = std::io::BufWriter::new(std::fs::File::create(&path)?);
    ico.write_all(&[0, 0, 1, 0, widths.len() as u8, 0])?;
    let mut offset = 6 + 16 * widths.len() as u32;
    for width in widths {
        let length = 40 + 4 * width * width + width.div_ceil(32) * 4 * width;
        ico.write_all(&[width as u8, width as u8, 0, 0, 1, 0, 32, 0])?;
        ico.write_all(&length.to_le_bytes())?;
        ico.write_all(&offset.to_le_bytes())?;
        offset += length;
    }
    for width in widths {
        let mask_length = width.div_ceil(32) * 4 * width;
        for value in [40, width, 2 * width] {
            ico.write_all(&value.to_le_bytes())?;
        }
        ico.write_all(&[1, 0, 32, 0])?;
        for value in [0, 4 * width * width, 0, 0, 0, 0] {
            ico.write_all(&value.to_le_bytes())?;
        }
        let pixels = logo::raster_rgba(width);
        for row in pixels.chunks_exact(width as usize * 4).rev() {
            for [red, green, blue, alpha] in row.as_chunks::<4>().0 {
                ico.write_all(&[*blue, *green, *red, *alpha])?;
            }
        }
        ico.write_all(&vec![0; mask_length as usize])?;
    }
    ico.flush()?;
    winresource::WindowsResource::new()
        .set_icon(path.to_str().expect("Windows icon path"))
        .set("OriginalFilename", "pha-ngu.exe")
        .set("FileDescription", "Phá Ngữ")
        .set("ProductName", "Phá Ngữ")
        .compile()
}
