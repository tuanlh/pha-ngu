use std::time::Duration;

use eframe::egui::{self, Color32, Pos2, Rect, Shape, Stroke, StrokeKind, Ui, Vec2};

pub const BACKDROP: Color32 = Color32::from_rgb(13, 19, 32);
pub const SURFACE: Color32 = Color32::from_rgb(26, 36, 56);
pub const BORDER: Color32 = Color32::from_rgb(66, 83, 111);
pub const TEXT: Color32 = Color32::from_rgb(240, 244, 254);
pub const AMBER: Color32 = Color32::from_rgb(246, 188, 119);
pub const MUTED: Color32 = Color32::from_rgb(179, 193, 214);
pub const GOOD: Color32 = Color32::from_rgb(154, 214, 181);
pub const SUCCESS: Color32 = Color32::from_rgb(40, 199, 111);
pub const ALERT: Color32 = Color32::from_rgb(251, 151, 146);
pub const CYAN: Color32 = Color32::from_rgb(112, 196, 232);
pub const VIOLET: Color32 = Color32::from_rgb(182, 156, 245);

pub fn configure(ctx: &egui::Context) {
    let mut fonts = egui::FontDefinitions::default();
    let windows = std::env::var_os("WINDIR").unwrap_or_else(|| "C:\\Windows".into());
    let font_dir = std::path::PathBuf::from(windows).join("Fonts");
    for (name, filename, family) in [
        ("Segoe UI", "segoeui.ttf", egui::FontFamily::Proportional),
        (
            "Segoe UI Semibold",
            "seguisb.ttf",
            egui::FontFamily::Name("headings".into()),
        ),
    ] {
        if let Ok(bytes) = std::fs::read(font_dir.join(filename)) {
            fonts
                .font_data
                .insert(name.into(), egui::FontData::from_owned(bytes).into());
            fonts
                .families
                .entry(family)
                .or_default()
                .insert(0, name.into());
        }
    }
    if !fonts
        .families
        .contains_key(&egui::FontFamily::Name("headings".into()))
    {
        fonts.families.insert(
            egui::FontFamily::Name("headings".into()),
            fonts.families[&egui::FontFamily::Proportional].clone(),
        );
    }

    let load_first_font = |candidates: &[&str]| -> Option<Vec<u8>> {
        candidates
            .iter()
            .find_map(|file| std::fs::read(font_dir.join(file)).ok())
    };
    if let Some(bytes) = load_first_font(&["msyh.ttc", "simsun.ttc", "YuGothR.ttc"]) {
        fonts.font_data.insert(
            "CJK Regular".into(),
            egui::FontData::from_owned(bytes).into(),
        );
        for family in [egui::FontFamily::Proportional, egui::FontFamily::Monospace] {
            let list = fonts.families.entry(family).or_default();
            let idx = usize::from(!list.is_empty());
            list.insert(idx, "CJK Regular".into());
        }
    }
    if let Some(bytes) = load_first_font(&["msyhbd.ttc", "msyh.ttc", "simsun.ttc"]) {
        fonts
            .font_data
            .insert("CJK Bold".into(), egui::FontData::from_owned(bytes).into());
        let list = fonts
            .families
            .entry(egui::FontFamily::Name("headings".into()))
            .or_default();
        let idx = usize::from(!list.is_empty());
        list.insert(idx, "CJK Bold".into());
    }

    ctx.set_fonts(fonts);

    let mut style = egui::Style::default();
    style.spacing.item_spacing = Vec2::new(10.0, 8.0);
    style.spacing.button_padding = Vec2::new(12.0, 7.0);
    style.visuals = egui::Visuals::dark();
    style.visuals.panel_fill = BACKDROP;
    style.visuals.override_text_color = Some(TEXT);
    style.visuals.widgets.inactive.bg_fill = SURFACE;
    style.visuals.widgets.inactive.weak_bg_fill = SURFACE;
    style.visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, BORDER);
    style.visuals.widgets.hovered.bg_fill = BORDER;
    style.visuals.widgets.hovered.weak_bg_fill = BORDER;
    style.visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, AMBER);
    style.visuals.widgets.active.bg_stroke = Stroke::new(1.5_f32, AMBER);
    style.visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0_f32, BORDER);
    // The app's custom panels and text use one dark palette even if Windows
    // reports a different theme after the first frame.
    ctx.all_styles_mut(|active| *active = style.clone());
}

pub fn heading(label: &str, size: f32) -> egui::RichText {
    egui::RichText::new(label)
        .family(egui::FontFamily::Name("headings".into()))
        .size(size)
        .color(TEXT)
}

#[derive(Clone, Copy)]
#[allow(dead_code)]
pub enum Icon {
    Film,
    Wave,
    Browse,
    Play,
    Pause,
    Check,
    Arrow,
    Folder,
    Clock,
    Stop,
    Close,
    Plus,
    Users,
    Graph,
    Book,
    Settings,
    Search,
    Lock,
    Unlock,
    Warning,
    Back,
    Center,
    ZoomIn,
    ZoomOut,
    Image,
    Edit,
    Trash,
    Sparkles,
    Male,
    Female,
    LayoutGrid,
    LayoutCircle,
    Export,
    Refresh,
    Subtitles,
    Eye,
}

pub fn draw_icon(ui: &Ui, icon: Icon, center: Pos2, size: f32, color: Color32) {
    let at = |x, y| center + Vec2::new(x * size, y * size);
    let stroke = Stroke::new((size * 0.079).clamp(1.3, 2.8), color);
    let line = |points: &[(f32, f32)]| {
        ui.painter().add(Shape::line(
            points.iter().map(|&(x, y)| at(x, y)).collect(),
            stroke,
        ));
    };
    let rect = |left, top, right, bottom, rounding| {
        ui.painter().rect_stroke(
            Rect::from_two_pos(at(left, top), at(right, bottom)),
            rounding,
            stroke,
            StrokeKind::Middle,
        );
    };
    match icon {
        Icon::Film => {
            rect(-0.42, -0.35, 0.42, 0.35, 2.0);
            line(&[(-0.23, -0.35), (-0.23, 0.35)]);
            line(&[(0.23, -0.35), (0.23, 0.35)]);
            for y in [-0.11, 0.11] {
                line(&[(-0.41, y), (-0.23, y)]);
                line(&[(0.23, y), (0.41, y)]);
            }
        }
        Icon::Wave => {
            for (x, half_height) in [
                (-0.42, 0.07),
                (-0.25, 0.20),
                (-0.08, 0.34),
                (0.08, 0.24),
                (0.25, 0.15),
                (0.42, 0.07),
            ] {
                line(&[(x, -half_height), (x, half_height)]);
            }
        }
        Icon::Browse => {
            line(&[(0.0, 0.20), (0.0, -0.40)]);
            line(&[(-0.22, -0.18), (0.0, -0.40), (0.22, -0.18)]);
            line(&[(-0.39, 0.09), (-0.39, 0.35), (0.39, 0.35), (0.39, 0.09)]);
        }
        Icon::Play => {
            line(&[(-0.22, -0.34), (0.34, 0.0), (-0.22, 0.34), (-0.22, -0.34)]);
        }
        Icon::Pause => {
            for x in [-0.16, 0.16] {
                line(&[(x, -0.32), (x, 0.32)]);
            }
        }
        Icon::Check => line(&[(-0.34, 0.01), (-0.10, 0.25), (0.35, -0.22)]),
        Icon::Arrow => {
            line(&[(-0.37, 0.0), (0.37, 0.0)]);
            line(&[(0.07, -0.30), (0.37, 0.0), (0.07, 0.30)]);
        }
        Icon::Folder => {
            line(&[
                (-0.41, 0.32),
                (-0.41, -0.31),
                (-0.06, -0.31),
                (0.06, -0.17),
                (0.41, -0.17),
                (0.41, 0.32),
                (-0.41, 0.32),
            ]);
        }
        Icon::Clock => {
            ui.painter().circle_stroke(center, size * 0.38, stroke);
            line(&[(0.0, -0.22), (0.0, 0.0), (0.15, 0.0)]);
        }
        Icon::Stop => rect(-0.26, -0.26, 0.26, 0.26, 1.0),
        Icon::Close => {
            line(&[(-0.27, -0.27), (0.27, 0.27)]);
            line(&[(0.27, -0.27), (-0.27, 0.27)]);
        }
        Icon::Plus => {
            line(&[(-0.34, 0.0), (0.34, 0.0)]);
            line(&[(0.0, -0.34), (0.0, 0.34)]);
        }
        Icon::Users => {
            ui.painter()
                .circle_stroke(at(-0.12, -0.18), size * 0.16, stroke);
            line(&[(-0.38, 0.34), (-0.30, 0.10), (0.06, 0.10), (0.14, 0.34)]);
            ui.painter()
                .circle_stroke(at(0.22, -0.14), size * 0.12, stroke);
            line(&[(0.18, 0.12), (0.38, 0.12), (0.42, 0.32)]);
        }
        Icon::Graph => {
            ui.painter()
                .circle_stroke(at(-0.28, -0.22), size * 0.12, stroke);
            ui.painter()
                .circle_stroke(at(0.28, -0.22), size * 0.12, stroke);
            ui.painter()
                .circle_stroke(at(0.0, 0.28), size * 0.12, stroke);
            line(&[(-0.17, -0.22), (0.17, -0.22)]);
            line(&[(-0.22, -0.11), (-0.06, 0.17)]);
            line(&[(0.22, -0.11), (0.06, 0.17)]);
        }
        Icon::Book => {
            rect(-0.36, -0.36, 0.36, 0.36, 2.0);
            line(&[(-0.14, -0.36), (-0.14, 0.36)]);
            line(&[(-0.02, -0.14), (0.24, -0.14)]);
            line(&[(-0.02, 0.04), (0.24, 0.04)]);
        }
        Icon::Settings => {
            ui.painter()
                .circle_stroke(at(0.0, 0.0), size * 0.22, stroke);
            for (dx, dy) in [
                (0.0, -0.38),
                (0.0, 0.38),
                (-0.38, 0.0),
                (0.38, 0.0),
                (-0.26, -0.26),
                (0.26, 0.26),
                (0.26, -0.26),
                (-0.26, 0.26),
            ] {
                line(&[(dx * 0.72, dy * 0.72), (dx, dy)]);
            }
        }
        Icon::Search => {
            ui.painter()
                .circle_stroke(at(-0.08, -0.08), size * 0.25, stroke);
            line(&[(0.10, 0.10), (0.36, 0.36)]);
        }
        Icon::Lock => {
            rect(-0.28, -0.04, 0.28, 0.36, 2.0);
            line(&[
                (-0.16, -0.04),
                (-0.16, -0.24),
                (0.0, -0.34),
                (0.16, -0.24),
                (0.16, -0.04),
            ]);
        }
        Icon::Unlock => {
            rect(-0.28, -0.04, 0.28, 0.36, 2.0);
            line(&[(-0.16, -0.04), (-0.16, -0.26), (0.0, -0.36), (0.16, -0.26)]);
        }
        Icon::Warning => {
            line(&[(0.0, -0.36), (0.38, 0.32), (-0.38, 0.32), (0.0, -0.36)]);
            line(&[(0.0, -0.12), (0.0, 0.10)]);
            ui.painter()
                .circle_filled(at(0.0, 0.22), size * 0.05, color);
        }
        Icon::Back => {
            line(&[(0.34, 0.0), (-0.34, 0.0)]);
            line(&[(-0.04, -0.28), (-0.34, 0.0), (-0.04, 0.28)]);
        }
        Icon::Center => {
            rect(-0.22, -0.22, 0.22, 0.22, 1.0);
            line(&[(-0.38, 0.0), (-0.22, 0.0)]);
            line(&[(0.22, 0.0), (0.38, 0.0)]);
            line(&[(0.0, -0.38), (0.0, -0.22)]);
            line(&[(0.0, 0.22), (0.0, 0.38)]);
        }
        Icon::ZoomIn => {
            ui.painter()
                .circle_stroke(at(-0.06, -0.06), size * 0.24, stroke);
            line(&[(0.12, 0.12), (0.36, 0.36)]);
            line(&[(-0.16, -0.06), (0.04, -0.06)]);
            line(&[(-0.06, -0.16), (-0.06, 0.04)]);
        }
        Icon::ZoomOut => {
            ui.painter()
                .circle_stroke(at(-0.06, -0.06), size * 0.24, stroke);
            line(&[(0.12, 0.12), (0.36, 0.36)]);
            line(&[(-0.16, -0.06), (0.04, -0.06)]);
        }
        Icon::Image => {
            rect(-0.38, -0.30, 0.38, 0.30, 2.0);
            ui.painter()
                .circle_filled(at(-0.16, -0.10), size * 0.07, color);
            line(&[
                (-0.32, 0.24),
                (-0.06, 0.02),
                (0.10, 0.14),
                (0.24, -0.02),
                (0.34, 0.24),
            ]);
        }
        Icon::Edit => {
            line(&[
                (-0.32, 0.32),
                (-0.26, 0.10),
                (0.18, -0.34),
                (0.34, -0.18),
                (-0.10, 0.26),
                (-0.32, 0.32),
            ]);
        }
        Icon::Trash => {
            line(&[(-0.32, -0.22), (0.32, -0.22)]);
            line(&[(-0.12, -0.34), (0.12, -0.34)]);
            rect(-0.24, -0.22, 0.24, 0.34, 1.5);
        }
        Icon::Sparkles => {
            line(&[
                (0.0, -0.38),
                (0.08, -0.08),
                (0.38, 0.0),
                (0.08, 0.08),
                (0.0, 0.38),
                (-0.08, 0.08),
                (-0.38, 0.0),
                (-0.08, -0.08),
                (0.0, -0.38),
            ]);
        }
        Icon::Male => {
            ui.painter()
                .circle_stroke(at(-0.08, 0.10), size * 0.22, stroke);
            line(&[(0.08, -0.06), (0.32, -0.30)]);
            line(&[(0.12, -0.30), (0.32, -0.30), (0.32, -0.10)]);
        }
        Icon::Female => {
            ui.painter()
                .circle_stroke(at(0.0, -0.12), size * 0.22, stroke);
            line(&[(0.0, 0.10), (0.0, 0.38)]);
            line(&[(-0.14, 0.25), (0.14, 0.25)]);
        }
        Icon::LayoutGrid => {
            rect(-0.36, -0.36, -0.06, -0.06, 1.5);
            rect(0.06, -0.36, 0.36, -0.06, 1.5);
            rect(-0.36, 0.06, -0.06, 0.36, 1.5);
            rect(0.06, 0.06, 0.36, 0.36, 1.5);
        }
        Icon::LayoutCircle => {
            ui.painter().circle_stroke(center, size * 0.30, stroke);
            for (x, y) in [(0.0, -0.30), (0.28, 0.14), (-0.28, 0.14)] {
                ui.painter().circle_filled(at(x, y), size * 0.09, color);
            }
        }
        Icon::Export => {
            line(&[(0.0, 0.14), (0.0, -0.36)]);
            line(&[(-0.20, -0.16), (0.0, -0.36), (0.20, -0.16)]);
            line(&[(-0.36, 0.12), (-0.36, 0.34), (0.36, 0.34), (0.36, 0.12)]);
        }
        Icon::Refresh => {
            ui.painter().circle_stroke(center, size * 0.30, stroke);
            line(&[(0.14, -0.34), (0.32, -0.18), (0.10, -0.12)]);
        }
        Icon::Subtitles => {
            rect(-0.40, -0.28, 0.40, 0.28, 2.0);
            line(&[(-0.26, 0.02), (-0.04, 0.02)]);
            line(&[(0.06, 0.02), (0.26, 0.02)]);
            line(&[(-0.26, 0.15), (0.14, 0.15)]);
        }
        Icon::Eye => {
            line(&[
                (-0.40, 0.0),
                (-0.18, -0.22),
                (0.18, -0.22),
                (0.40, 0.0),
                (0.18, 0.22),
                (-0.18, 0.22),
                (-0.40, 0.0),
            ]);
            ui.painter().circle_filled(center, size * 0.11, color);
        }
    }
}

pub fn button(ui: &mut Ui, icon: Icon, title: &str, primary: bool, enabled: bool) -> bool {
    ui.scope(|ui| {
        if primary && enabled {
            let visuals = ui.visuals_mut();
            for (widgets, fill) in [
                (&mut visuals.widgets.inactive, AMBER),
                (
                    &mut visuals.widgets.hovered,
                    Color32::from_rgb(255, 215, 159),
                ),
                (&mut visuals.widgets.active, AMBER),
            ] {
                widgets.bg_fill = fill;
                widgets.weak_bg_fill = fill;
            }
            visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, AMBER);
            visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, TEXT);
        }
        let color = if primary && enabled { BACKDROP } else { TEXT };
        let label = egui::RichText::new(format!("     {title}"))
            .size(16.0)
            .color(color);
        let response = ui.add_enabled(
            enabled,
            egui::Button::new(label)
                .min_size(Vec2::new(0.0, 42.0))
                .corner_radius(8.0),
        );
        response
            .widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, enabled, title));
        draw_icon(
            ui,
            icon,
            response.rect.left_center() + Vec2::new(18.0, 0.0),
            16.0,
            if enabled { color } else { MUTED },
        );
        response.clicked()
    })
    .inner
}

pub fn draw_success_check(ui: &Ui, center: Pos2, size: f32) {
    let halo = Color32::from_rgba_unmultiplied(SUCCESS.r(), SUCCESS.g(), SUCCESS.b(), 38);
    ui.painter().circle_filled(center, size * 0.50, halo);
    ui.painter().circle_filled(center, size * 0.40, SUCCESS);

    let stroke_w = (size * 0.085).clamp(3.2, 5.8);
    let points = [
        center + Vec2::new(-0.17 * size, 0.01 * size),
        center + Vec2::new(-0.04 * size, 0.14 * size),
        center + Vec2::new(0.19 * size, -0.12 * size),
    ];
    ui.painter().add(Shape::line(
        points.to_vec(),
        Stroke::new(stroke_w, Color32::WHITE),
    ));
    for p in points {
        ui.painter()
            .circle_filled(p, stroke_w * 0.5, Color32::WHITE);
    }
}

pub fn window_icon() -> egui::IconData {
    const SIZE: u32 = 64;
    egui::IconData {
        rgba: super::logo::raster_rgba(SIZE),
        width: SIZE,
        height: SIZE,
    }
}

pub fn system_animations() -> bool {
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        SPI_GETCLIENTAREAANIMATION, SystemParametersInfoW,
    };
    let mut enabled = 0_i32;
    let ok = unsafe {
        SystemParametersInfoW(
            SPI_GETCLIENTAREAANIMATION,
            0,
            (&mut enabled as *mut i32).cast(),
            0,
        )
    };
    ok != 0 && enabled != 0
}

pub fn glass_background(ui: &Ui, moving: bool) {
    let rect = ui.max_rect().expand(32.0);
    let time = if moving {
        ui.ctx().request_repaint_after(Duration::from_millis(33));
        ui.input(|input| input.time) as f32
    } else {
        0.0
    };
    let mut mesh = egui::Mesh::default();
    const X: u32 = 24;
    const Y: u32 = 16;
    let phase = time * 0.37;
    for row in 0..=Y {
        let y = row as f32 / Y as f32;
        for col in 0..=X {
            let x = col as f32 / X as f32;
            let aqua = (-10.0
                * ((x - 0.78 - 0.13 * phase.sin()).powi(2)
                    + (y - 0.18 - 0.09 * phase.cos()).powi(2)))
            .exp();
            let lilac = (-8.0
                * ((x - 0.22 - 0.10 * phase.cos()).powi(2)
                    + (y - 0.51 - 0.13 * phase.sin()).powi(2)))
            .exp();
            let amount = if moving { 1.6 } else { 0.85 };
            mesh.colored_vertex(
                rect.lerp_inside(Vec2::new(x, y)),
                Color32::from_rgb(
                    (13.0 + amount * (lilac * 25.0 + aqua * 1.0)) as u8,
                    (19.0 + amount * (lilac * 8.0 + aqua * 32.0)) as u8,
                    (32.0 + amount * (lilac * 34.0 + aqua * 29.0)) as u8,
                ),
            );
            if row < Y && col < X {
                let i = row * (X + 1) + col;
                mesh.add_triangle(i, i + 1, i + X + 1);
                mesh.add_triangle(i + 1, i + X + 2, i + X + 1);
            }
        }
    }
    ui.painter().add(mesh);
}

pub fn process_wave(ui: &mut Ui, moving: bool) {
    let (rect, _) =
        ui.allocate_exact_size(Vec2::new(ui.available_width(), 102.0), egui::Sense::hover());
    let time = if moving {
        ui.input(|i| i.time) as f32
    } else {
        0.0
    };
    for (index, color) in [CYAN, VIOLET, AMBER].into_iter().enumerate() {
        let phase = index as f32 * 0.8;
        let points: Vec<_> = (0..=140)
            .map(|step| {
                let x = step as f32 / 140.0;
                let envelope = (x * std::f32::consts::PI).sin().powi(2);
                let value = (x * 14.0 + time * 0.8 + phase).sin() * 19.0
                    + (x * 28.0 - time * 0.65 + phase).sin() * 11.0;
                Pos2::new(
                    rect.left() + x * rect.width(),
                    rect.center().y + envelope * value,
                )
            })
            .collect();
        ui.painter().add(Shape::line(
            points.clone(),
            Stroke::new(6.0_f32, color.gamma_multiply(0.12)),
        ));
        ui.painter().add(Shape::line(
            points,
            Stroke::new(1.5_f32, color.gamma_multiply(0.82)),
        ));
    }
}

#[cfg(test)]
mod tests {

    #[test]
    fn custom_palette_survives_a_system_theme_change() {
        use eframe::egui;
        let ctx = egui::Context::default();
        ctx.set_theme(egui::Theme::Dark);
        super::configure(&ctx);
        ctx.set_theme(egui::Theme::Light);

        let style = ctx.style();
        assert_eq!(style.visuals.widgets.inactive.bg_fill, super::SURFACE);
        assert_eq!(style.visuals.override_text_color, Some(super::TEXT));
    }

    #[test]
    fn play_icon_has_an_accesskit_button_label() {
        use eframe::egui;
        let ctx = egui::Context::default();
        ctx.enable_accesskit();
        let output = ctx.run(egui::RawInput::default(), |ctx| {
            egui::CentralPanel::default().show(ctx, |ui| {
                super::button(ui, super::Icon::Play, "Phát video đã xuất", false, true);
            });
        });
        let tree = output
            .platform_output
            .accesskit_update
            .expect("AccessKit tree");
        assert!(
            tree.nodes
                .iter()
                .any(|(_, node)| node.label() == Some("Phát video đã xuất"))
        );
    }
}
