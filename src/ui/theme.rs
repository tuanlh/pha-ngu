use eframe::egui::{self, Color32, Pos2, Rect, Shape, Stroke, StrokeKind, Ui, Vec2};

pub const BACKDROP: Color32 = Color32::from_rgb(18, 27, 35);
pub const SURFACE: Color32 = Color32::from_rgb(27, 41, 52);
pub const BORDER: Color32 = Color32::from_rgb(51, 70, 82);
pub const TEXT: Color32 = Color32::from_rgb(255, 242, 213);
pub const AMBER: Color32 = Color32::from_rgb(246, 188, 119);
pub const MUTED: Color32 = Color32::from_rgb(169, 184, 194);
pub const GOOD: Color32 = Color32::from_rgb(154, 214, 181);
pub const ALERT: Color32 = Color32::from_rgb(251, 151, 146);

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
    ctx.set_style(style);
}

pub fn heading(label: &str, size: f32) -> egui::RichText {
    egui::RichText::new(label)
        .family(egui::FontFamily::Name("headings".into()))
        .size(size)
        .color(TEXT)
}

#[derive(Clone, Copy)]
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

pub fn window_icon() -> egui::IconData {
    const SIZE: u32 = 64;
    let mut rgba = Vec::with_capacity((SIZE * SIZE * 4) as usize);
    for y in 0..SIZE {
        for x in 0..SIZE {
            let cx = x.clamp(13, 50);
            let cy = y.clamp(13, 50);
            let radius_squared = x.abs_diff(cx).pow(2) + y.abs_diff(cy).pow(2);
            let inside = radius_squared <= 11 * 11;
            let wave = (0..6).any(|index| {
                let bar_x = 14 + index * 7;
                let half_heights = [3, 9, 15, 11, 7, 3];
                x >= bar_x && x < bar_x + 3 && y.abs_diff(31) <= half_heights[index as usize]
            });
            let pixel = if wave { AMBER } else { SURFACE };
            rgba.extend([
                pixel.r(),
                pixel.g(),
                pixel.b(),
                if inside { 255 } else { 0 },
            ]);
        }
    }
    egui::IconData {
        rgba,
        width: SIZE,
        height: SIZE,
    }
}
