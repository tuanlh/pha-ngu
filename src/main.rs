#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]

mod ui;

fn message(text: &str) {
    use std::os::windows::ffi::OsStrExt;
    let wide = |text: &str| -> Vec<u16> {
        std::ffi::OsStr::new(text)
            .encode_wide()
            .chain(Some(0))
            .collect()
    };
    unsafe {
        windows_sys::Win32::UI::WindowsAndMessaging::MessageBoxW(
            std::ptr::null_mut(),
            wide(text).as_ptr(),
            wide("Phá Ngữ").as_ptr(),
            windows_sys::Win32::UI::WindowsAndMessaging::MB_OK
                | windows_sys::Win32::UI::WindowsAndMessaging::MB_ICONINFORMATION,
        );
    }
}

fn main() -> eframe::Result {
    // An installed copy downloads its runtime and models once, in a console window with visible progress.
    if thuyet_minh::first_run_pending() {
        message(
            "Phá Ngữ cần chuẩn bị lần đầu: tải PyTorch và các model (khoảng 11 GB). Một cửa sổ dòng lệnh sẽ hiện tiến trình. Bấm OK để bắt đầu.",
        );
        if !thuyet_minh::setup::run_in_console_window().unwrap_or(false) {
            message("Chưa chuẩn bị xong. Mở lại Phá Ngữ để tiếp tục; phần đã tải được giữ.");
            return Ok(());
        }
    }
    let options = eframe::NativeOptions {
        viewport: eframe::egui::ViewportBuilder::default()
            .with_inner_size([1000.0, 730.0])
            .with_min_inner_size([700.0, 620.0])
            .with_icon(ui::window_icon()),
        ..Default::default()
    };
    eframe::run_native(
        "Phá Ngữ",
        options,
        Box::new(|context| Ok(Box::new(ui::DubbingApp::new(&context.egui_ctx)))),
    )
}
