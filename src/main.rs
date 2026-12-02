#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]

mod ui;

fn main() -> eframe::Result {
    let options = eframe::NativeOptions {
        viewport: eframe::egui::ViewportBuilder::default()
            .with_inner_size([1000.0, 730.0])
            .with_min_inner_size([700.0, 620.0])
            .with_icon(ui::window_icon()),
        ..Default::default()
    };
    eframe::run_native(
        "Phòng Thuyết Minh",
        options,
        Box::new(|context| Ok(Box::new(ui::DubbingApp::new(&context.egui_ctx)))),
    )
}
