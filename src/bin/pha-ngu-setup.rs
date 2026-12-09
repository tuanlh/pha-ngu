//! First-run setup of an installed copy, in a console window so the download progress is visible.
use std::{io::BufRead, process::ExitCode, time::Duration};
use thuyet_minh::{Layout, setup};

fn main() -> ExitCode {
    unsafe {
        windows_sys::Win32::System::Console::SetConsoleOutputCP(65001);
    }
    println!("Phá Ngữ: chuẩn bị lần đầu");
    let outcome = (|| -> anyhow::Result<bool> {
        let root = thuyet_minh::discover_root()?;
        let layout = Layout::from_environment(&root);
        if setup::is_ready(&root, &layout) {
            println!("Mọi thứ đã sẵn sàng.");
            return Ok(false);
        }
        setup::run(&root, &layout, &mut std::io::stdout())?;
        Ok(true)
    })();
    match outcome {
        Ok(_) => {
            std::thread::sleep(Duration::from_secs(3));
            ExitCode::SUCCESS
        }
        Err(error) => {
            println!(
                "\nLỗi: {error:#}\n\nNhấn Enter để đóng. Mở lại Phá Ngữ để thử lại; phần đã tải được giữ."
            );
            let _ = std::io::stdin().lock().lines().next();
            ExitCode::FAILURE
        }
    }
}
