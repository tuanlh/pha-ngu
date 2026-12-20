use std::collections::HashMap;
use std::path::PathBuf;

use eframe::egui::{
    self, Align, Color32, ColorImage, Frame, Layout, Margin, Pos2, Rect, RichText, Shape, Stroke,
    StrokeKind, TextureHandle, TextureOptions, Ui, Vec2,
};

pub const BACKDROP: Color32 = Color32::from_rgb(18, 27, 35);
pub const SURFACE: Color32 = Color32::from_rgb(27, 41, 52);
pub const SURFACE_ALT: Color32 = Color32::from_rgb(34, 51, 65);
pub const BORDER: Color32 = Color32::from_rgb(51, 70, 82);
pub const TEXT: Color32 = Color32::from_rgb(255, 242, 213);
pub const AMBER: Color32 = Color32::from_rgb(246, 188, 119);
pub const AMBER_HOVER: Color32 = Color32::from_rgb(255, 215, 159);
pub const MUTED: Color32 = Color32::from_rgb(169, 184, 194);
pub const GOOD: Color32 = Color32::from_rgb(154, 214, 181);
pub const SUCCESS: Color32 = Color32::from_rgb(40, 199, 111);
pub const ALERT: Color32 = Color32::from_rgb(251, 151, 146);
pub const CYAN: Color32 = Color32::from_rgb(112, 196, 232);
pub const VIOLET: Color32 = Color32::from_rgb(182, 156, 245);

pub fn configure(ctx: &egui::Context) {
    let mut fonts = egui::FontDefinitions::default();
    let windows = std::env::var_os("WINDIR").unwrap_or_else(|| "C:\\Windows".into());
    let font_dir = PathBuf::from(windows).join("Fonts");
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
    style.visuals.window_fill = SURFACE;
    style.visuals.override_text_color = Some(TEXT);
    style.visuals.widgets.inactive.bg_fill = SURFACE;
    style.visuals.widgets.inactive.weak_bg_fill = SURFACE;
    style.visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, BORDER);
    style.visuals.widgets.hovered.bg_fill = SURFACE_ALT;
    style.visuals.widgets.hovered.weak_bg_fill = SURFACE_ALT;
    style.visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, AMBER);
    style.visuals.widgets.active.bg_stroke = Stroke::new(1.5_f32, AMBER);
    style.visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0_f32, BORDER);
    ctx.set_style(style);
}

pub fn heading(label: &str, size: f32) -> RichText {
    RichText::new(label)
        .family(egui::FontFamily::Name("headings".into()))
        .size(size)
        .color(TEXT)
}

pub fn muted(label: &str, size: f32) -> RichText {
    RichText::new(label).size(size).color(MUTED)
}

pub fn faction_color(faction: &str) -> Color32 {
    match faction {
        "Thanh Vân Tông" | "Đại Lý Tự" | "Gia đình họ Lâm" => CYAN,
        "Huyết Sát Giáo" | "Bắc Địch" | "Đối thủ thương trường" => ALERT,
        "Hoàng thất" | "Triều đình" => AMBER,
        "Tán tu / Ẩn sĩ" | "Trung lập" => GOOD,
        _ => VIOLET,
    }
}

#[derive(Clone, Copy)]
pub enum Icon {
    Folder,
    Plus,
    Film,
    Users,
    Graph,
    Book,
    Settings,
    Search,
    Lock,
    Unlock,
    Play,
    Check,
    Warning,
    Back,
    Center,
    ZoomIn,
    ZoomOut,
    Image,
    Edit,
    Trash,
    Sparkles,
    Clock,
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
    let at = |x: f32, y: f32| center + Vec2::new(x * size, y * size);
    let stroke = Stroke::new((size * 0.085).clamp(1.3, 2.5), color);
    let line = |points: &[(f32, f32)]| {
        ui.painter().add(Shape::line(
            points.iter().map(|&(x, y)| at(x, y)).collect(),
            stroke,
        ));
    };
    let rect = |l: f32, t: f32, r: f32, b: f32, rounding: f32| {
        ui.painter().rect_stroke(
            Rect::from_two_pos(at(l, t), at(r, b)),
            rounding,
            stroke,
            StrokeKind::Middle,
        );
    };
    match icon {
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
        Icon::Plus => {
            line(&[(-0.34, 0.0), (0.34, 0.0)]);
            line(&[(0.0, -0.34), (0.0, 0.34)]);
        }
        Icon::Film => {
            rect(-0.42, -0.34, 0.42, 0.34, 2.0);
            line(&[(-0.22, -0.34), (-0.22, 0.34)]);
            line(&[(0.22, -0.34), (0.22, 0.34)]);
            for y in [-0.11, 0.11] {
                line(&[(-0.41, y), (-0.22, y)]);
                line(&[(0.22, y), (0.41, y)]);
            }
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
        Icon::Play => {
            line(&[(-0.20, -0.32), (0.32, 0.0), (-0.20, 0.32), (-0.20, -0.32)]);
        }
        Icon::Check => {
            line(&[(-0.32, 0.02), (-0.08, 0.26), (0.34, -0.22)]);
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
        Icon::Clock => {
            ui.painter().circle_stroke(center, size * 0.36, stroke);
            line(&[(0.0, -0.20), (0.0, 0.0), (0.16, 0.06)]);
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

pub fn icon_button(
    ui: &mut Ui,
    icon: Icon,
    tooltip: &str,
    active: bool,
    primary: bool,
    enabled: bool,
) -> bool {
    ui.scope(|ui| {
        let visuals = ui.visuals_mut();
        if primary && enabled {
            for (w, fill) in [
                (&mut visuals.widgets.inactive, AMBER),
                (&mut visuals.widgets.hovered, AMBER_HOVER),
                (&mut visuals.widgets.active, AMBER),
            ] {
                w.bg_fill = fill;
                w.weak_bg_fill = fill;
            }
            visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, AMBER);
        } else if active {
            let fill = Color32::from_rgba_unmultiplied(AMBER.r(), AMBER.g(), AMBER.b(), 32);
            visuals.widgets.inactive.bg_fill = fill;
            visuals.widgets.inactive.weak_bg_fill = fill;
            visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, AMBER);
        }
        let icon_color = if primary && enabled {
            BACKDROP
        } else if active {
            AMBER
        } else if enabled {
            TEXT
        } else {
            MUTED
        };
        let resp = ui
            .add_enabled(
                enabled,
                egui::Button::new("")
                    .min_size(Vec2::splat(32.0))
                    .corner_radius(8.0),
            )
            .on_hover_text(tooltip);
        draw_icon(ui, icon, resp.rect.center(), 16.0, icon_color);
        resp.clicked()
    })
    .inner
}

pub fn stat_chip(ui: &mut Ui, icon: Icon, value: &str, tooltip: &str, color: Color32) {
    let fill = Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), 22);
    let stroke = Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), 90);
    Frame::new()
        .fill(fill)
        .stroke(Stroke::new(1.0_f32, stroke))
        .corner_radius(999.0)
        .inner_margin(Margin::symmetric(8, 3))
        .show(ui, |ui| {
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = 4.0;
                let (rect, _) = ui.allocate_exact_size(Vec2::splat(13.0), egui::Sense::hover());
                draw_icon(ui, icon, rect.center(), 12.5, color);
                ui.label(RichText::new(value).size(12.0).color(color));
            });
        })
        .response
        .on_hover_text(tooltip);
}

pub fn compact_kpi(ui: &mut Ui, icon: Icon, value: &str, label: &str, accent: Color32) {
    Frame::new()
        .fill(SURFACE)
        .stroke(Stroke::new(1.0_f32, BORDER))
        .corner_radius(10.0)
        .inner_margin(Margin::symmetric(14, 10))
        .show(ui, |ui| {
            ui.set_min_width(142.0);
            ui.horizontal(|ui| {
                let (rect, _) = ui.allocate_exact_size(Vec2::splat(24.0), egui::Sense::hover());
                draw_icon(ui, icon, rect.center(), 20.0, accent);
                ui.add_space(4.0);
                ui.vertical(|ui| {
                    ui.label(
                        RichText::new(value)
                            .family(egui::FontFamily::Name("headings".into()))
                            .size(20.0)
                            .color(accent),
                    );
                    ui.label(muted(label, 11.5));
                });
            });
        });
}

pub fn slim_banner(ui: &mut Ui, icon: Icon, accent: Color32, text: &str, tooltip: &str) {
    let fill = Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 18);
    let stroke = Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 85);
    Frame::new()
        .fill(fill)
        .stroke(Stroke::new(1.0_f32, stroke))
        .corner_radius(9.0)
        .inner_margin(Margin::symmetric(12, 8))
        .show(ui, |ui| {
            ui.set_min_width(ui.available_width());
            ui.horizontal(|ui| {
                let (rect, _) = ui.allocate_exact_size(Vec2::splat(18.0), egui::Sense::hover());
                draw_icon(ui, icon, rect.center(), 15.5, accent);
                ui.label(RichText::new(text).size(13.0).color(TEXT));
            });
        })
        .response
        .on_hover_text(tooltip);
}

pub fn truncate_chars(text: &str, max_chars: usize) -> String {
    let mut chars = text.chars();
    let head: String = chars.by_ref().take(max_chars).collect();
    if chars.next().is_some() {
        format!("{head}…")
    } else {
        head
    }
}

pub fn action_button(ui: &mut Ui, icon: Icon, title: &str, primary: bool, enabled: bool) -> bool {
    ui.scope(|ui| {
        if primary && enabled {
            let visuals = ui.visuals_mut();
            for (w, fill) in [
                (&mut visuals.widgets.inactive, AMBER),
                (&mut visuals.widgets.hovered, AMBER_HOVER),
                (&mut visuals.widgets.active, AMBER),
            ] {
                w.bg_fill = fill;
                w.weak_bg_fill = fill;
            }
            visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, AMBER);
            visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, TEXT);
        }
        let color = if primary && enabled { BACKDROP } else { TEXT };
        let label = RichText::new(format!("     {title}"))
            .size(14.5)
            .color(color);
        let resp = ui.add_enabled(
            enabled,
            egui::Button::new(label)
                .min_size(Vec2::new(0.0, 36.0))
                .corner_radius(8.0),
        );
        draw_icon(
            ui,
            icon,
            resp.rect.left_center() + Vec2::new(16.0, 0.0),
            14.5,
            if enabled { color } else { MUTED },
        );
        resp.clicked()
    })
    .inner
}

pub fn pill_badge(ui: &mut Ui, label: &str, color: Color32) {
    let fill = Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), 28);
    let stroke = Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), 110);
    Frame::new()
        .fill(fill)
        .stroke(Stroke::new(1.0_f32, stroke))
        .corner_radius(999.0)
        .inner_margin(Margin::symmetric(9, 3))
        .show(ui, |ui| {
            ui.label(RichText::new(label).size(12.0).color(color));
        });
}

pub fn callout_banner(ui: &mut Ui, icon: Icon, accent: Color32, title: &str, body: &str) {
    let fill = Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 20);
    let stroke = Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 95);
    Frame::new()
        .fill(fill)
        .stroke(Stroke::new(1.0_f32, stroke))
        .corner_radius(11.0)
        .inner_margin(Margin::symmetric(16, 12))
        .show(ui, |ui| {
            ui.set_min_width(ui.available_width());
            ui.horizontal(|ui| {
                let (rect, _) = ui.allocate_exact_size(Vec2::splat(26.0), egui::Sense::hover());
                draw_icon(ui, icon, rect.center(), 20.0, accent);
                ui.add_space(6.0);
                ui.vertical(|ui| {
                    ui.label(RichText::new(title).size(14.5).color(accent).strong());
                    ui.label(RichText::new(body).size(13.0).color(TEXT));
                });
            });
        });
}

pub fn right_aligned_row(
    ui: &mut Ui,
    add_left: impl FnOnce(&mut Ui),
    add_right: impl FnOnce(&mut Ui),
) {
    ui.horizontal(|ui| {
        add_left(ui);
        ui.with_layout(Layout::right_to_left(Align::Center), add_right);
    });
}

/// Generates stylized cinema portrait thumbnails for characters so the mock GUI
/// immediately displays distinct, realistic-looking portrait cards without external image files.
pub struct PortraitCache {
    textures: HashMap<(String, usize), TextureHandle>,
}

impl PortraitCache {
    pub fn new() -> Self {
        Self {
            textures: HashMap::new(),
        }
    }

    pub fn get_or_create(
        &mut self,
        ctx: &egui::Context,
        char_id: &str,
        variant: usize,
        faction: &str,
        is_female: bool,
    ) -> &TextureHandle {
        let key = (char_id.to_string(), variant);
        self.textures.entry(key).or_insert_with(|| {
            let image = build_portrait_image(char_id, variant, faction_color(faction), is_female);
            ctx.load_texture(
                format!("portrait_{char_id}_{variant}"),
                image,
                TextureOptions::LINEAR,
            )
        })
    }
}

fn build_portrait_image(
    seed: &str,
    variant: usize,
    accent: Color32,
    is_female: bool,
) -> ColorImage {
    let size = 128usize;
    let mut pixels = vec![Color32::TRANSPARENT; size * size];
    let hash = seed.bytes().fold(variant as u32 * 37 + 13, |acc, b| {
        acc.wrapping_mul(31).wrapping_add(b as u32)
    });
    let hair_tone = if (hash % 5) == 0 && !is_female {
        Color32::from_rgb(208, 214, 224) // elder / silver hair
    } else {
        Color32::from_rgb(20, 26, 36)
    };
    let skin = Color32::from_rgb(232, 198, 174);
    let robe = Color32::from_rgb(
        ((accent.r() as u16 + 40) / 2) as u8,
        ((accent.g() as u16 + 45) / 2) as u8,
        ((accent.b() as u16 + 60) / 2) as u8,
    );

    let shift_x = ((variant as f32) - 0.5) * 4.0;
    for y in 0..size {
        for x in 0..size {
            let fx = x as f32;
            let fy = y as f32;
            let t = fy / size as f32;
            // Atmospheric gradient background
            let bg_r = (18.0 + accent.r() as f32 * 0.22 * (1.0 - t) + (variant as f32) * 8.0)
                .min(255.0) as u8;
            let bg_g = (28.0 + accent.g() as f32 * 0.24 * (1.0 - t)).min(255.0) as u8;
            let bg_b = (38.0 + accent.b() as f32 * 0.28 * (1.0 - t)).min(255.0) as u8;
            let mut c = Color32::from_rgb(bg_r, bg_g, bg_b);

            // Subtle cinema spotlight glow behind head
            let cx = 64.0 + shift_x;
            let cy = 50.0;
            let dist_glow = ((fx - cx).powi(2) + (fy - cy).powi(2)).sqrt();
            if dist_glow < 48.0 {
                let f = (1.0 - dist_glow / 48.0) * 0.35;
                c = Color32::from_rgb(
                    (c.r() as f32 + accent.r() as f32 * f).min(255.0) as u8,
                    (c.g() as f32 + accent.g() as f32 * f).min(255.0) as u8,
                    (c.b() as f32 + accent.b() as f32 * f).min(255.0) as u8,
                );
            }

            // Shoulders / robe
            let sh_dx = (fx - cx) / 42.0;
            let sh_dy = (fy - 118.0) / 36.0;
            if sh_dx * sh_dx + sh_dy * sh_dy <= 1.0 {
                c = robe;
                // Collar V-line
                if (fx - cx).abs() < (124.0 - fy) * 0.35 && fy > 88.0 {
                    c = accent;
                }
            }

            // Neck
            if (fx - cx).abs() < 9.0 && (66.0..92.0).contains(&fy) {
                c = skin;
            }

            // Hair back (longer for female or ancient costume)
            let hair_w = if is_female { 27.0 } else { 23.0 };
            let hair_h = if is_female { 38.0 } else { 24.0 };
            let h_dx = (fx - cx) / hair_w;
            let h_dy = (fy - 52.0) / hair_h;
            if h_dx * h_dx + h_dy * h_dy <= 1.0 {
                c = hair_tone;
            }

            // Face oval
            let f_dx = (fx - cx) / 19.0;
            let f_dy = (fy - 50.0) / 23.0;
            if f_dx * f_dx + f_dy * f_dy <= 1.0 {
                c = skin;
            }

            // Hair top crown / bun
            let top_dx = (fx - cx) / 20.0;
            let top_dy = (fy - 30.0) / 11.0;
            if top_dx * top_dx + top_dy * top_dy <= 1.0 && fy < 37.0 {
                c = hair_tone;
            }
            let bun_dx = (fx - cx) / 8.0;
            let bun_dy = (fy - 19.0) / 8.0;
            if bun_dx * bun_dx + bun_dy * bun_dy <= 1.0 {
                c = hair_tone;
            }

            // Subtle film frame border
            if x < 2 || x >= size - 2 || y < 2 || y >= size - 2 {
                c = BORDER;
            }
            pixels[y * size + x] = c;
        }
    }
    ColorImage::new([size, size], pixels)
}
