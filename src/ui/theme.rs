use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::mpsc;
use std::time::Duration;

use eframe::egui::{
    self, Align, Color32, ColorImage, Frame, Layout, Margin, Pos2, Rect, RichText, Shape, Stroke,
    StrokeKind, TextureHandle, TextureOptions, Ui, Vec2,
};

pub const BACKDROP: Color32 = Color32::from_rgb(13, 19, 32);
pub const SURFACE: Color32 = Color32::from_rgb(26, 36, 56);
pub const SURFACE_ALT: Color32 = Color32::from_rgb(36, 50, 76);
pub const BORDER: Color32 = Color32::from_rgb(66, 83, 111);
pub const TEXT: Color32 = Color32::from_rgb(240, 244, 254);
pub const AMBER: Color32 = Color32::from_rgb(246, 188, 119);
pub const AMBER_HOVER: Color32 = Color32::from_rgb(255, 215, 159);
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

pub fn muted(label: &str, size: f32) -> RichText {
    RichText::new(label).size(size).color(MUTED)
}

pub fn faction_color(faction: &str) -> Color32 {
    let f = faction.to_lowercase();
    if f.contains("chính") || f.contains("thanh vân") || f.contains("đại lý") || f.contains("tông")
    {
        CYAN
    } else if f.contains("ma") || f.contains("huyết") || f.contains("địch") || f.contains("ác")
    {
        ALERT
    } else if f.contains("hoàng") || f.contains("triều") {
        AMBER
    } else if f.contains("tán") || f.contains("ẩn") || f.contains("trung") {
        GOOD
    } else {
        VIOLET
    }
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
        resp.widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, enabled, tooltip));
        draw_icon(ui, icon, resp.rect.center(), 16.0, icon_color);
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

enum DecodeRequest {
    Square {
        key: (String, String),
        path: PathBuf,
        ctx: egui::Context,
    },
    Full {
        key: String,
        path: PathBuf,
        ctx: egui::Context,
    },
}

enum DecodedPortrait {
    Square {
        key: (String, String),
        image: Option<ColorImage>,
    },
    Full {
        key: String,
        image: Option<(ColorImage, [usize; 2])>,
    },
}

pub struct PortraitCache {
    textures: HashMap<(String, String), TextureHandle>,
    fallbacks: HashMap<String, TextureHandle>,
    full_textures: HashMap<String, (TextureHandle, [usize; 2])>,
    pending_square: HashSet<(String, String)>,
    failed_square: HashSet<(String, String)>,
    pending_full: HashSet<String>,
    failed_full: HashSet<String>,
    decode_tx: mpsc::Sender<DecodeRequest>,
    decoded_rx: mpsc::Receiver<DecodedPortrait>,
}

impl PortraitCache {
    pub fn new() -> Self {
        let (decode_tx, decode_rx) = mpsc::channel::<DecodeRequest>();
        let (decoded_tx, decoded_rx) = mpsc::channel::<DecodedPortrait>();
        std::thread::spawn(move || {
            while let Ok(req) = decode_rx.recv() {
                match req {
                    DecodeRequest::Square { key, path, ctx } => {
                        let image = decode_portrait_square(&path);
                        let _ = decoded_tx.send(DecodedPortrait::Square { key, image });
                        ctx.request_repaint();
                    }
                    DecodeRequest::Full { key, path, ctx } => {
                        let image = decode_portrait_full(&path);
                        let _ = decoded_tx.send(DecodedPortrait::Full { key, image });
                        ctx.request_repaint();
                    }
                }
            }
        });
        Self {
            textures: HashMap::new(),
            fallbacks: HashMap::new(),
            full_textures: HashMap::new(),
            pending_square: HashSet::new(),
            failed_square: HashSet::new(),
            pending_full: HashSet::new(),
            failed_full: HashSet::new(),
            decode_tx,
            decoded_rx,
        }
    }

    pub fn poll_decoded(&mut self, ctx: &egui::Context) {
        let mut count = 0;
        while count < 8 {
            let Ok(item) = self.decoded_rx.try_recv() else {
                break;
            };
            count += 1;
            match item {
                DecodedPortrait::Square { key, image } => {
                    self.pending_square.remove(&key);
                    if let Some(img) = image {
                        let handle = ctx.load_texture(
                            format!("portrait_{}_{}", key.0, key.1),
                            img,
                            TextureOptions::LINEAR,
                        );
                        self.textures.insert(key, handle);
                    } else {
                        self.failed_square.insert(key);
                    }
                }
                DecodedPortrait::Full { key, image } => {
                    self.pending_full.remove(&key);
                    if let Some((img, dims)) = image {
                        let handle = ctx.load_texture(
                            format!("portrait_full_{key}"),
                            img,
                            TextureOptions::LINEAR,
                        );
                        self.full_textures.insert(key, (handle, dims));
                    } else {
                        self.failed_full.insert(key);
                    }
                }
            }
        }
        if count == 8 {
            ctx.request_repaint();
        }
    }

    pub fn is_full_pending(&self, image_path: &Path) -> bool {
        let key = image_path.to_string_lossy();
        self.pending_full.contains(key.as_ref())
    }

    pub fn get_or_create_full(
        &mut self,
        ctx: &egui::Context,
        image_path: &Path,
    ) -> Option<(&TextureHandle, [usize; 2])> {
        let key = image_path.to_string_lossy().into_owned();
        if let Some((handle, dims)) = self.full_textures.get(&key) {
            return Some((handle, *dims));
        }
        if !self.pending_full.contains(&key) && !self.failed_full.contains(&key) {
            self.pending_full.insert(key.clone());
            let _ = self.decode_tx.send(DecodeRequest::Full {
                key,
                path: image_path.to_path_buf(),
                ctx: ctx.clone(),
            });
        }
        None
    }

    pub fn get_or_create(
        &mut self,
        ctx: &egui::Context,
        char_id: &str,
        image_path: Option<&Path>,
        faction: &str,
        is_female: bool,
    ) -> &TextureHandle {
        if let Some(p) = image_path {
            let path_key = p.to_string_lossy().into_owned();
            let key = (char_id.to_string(), path_key);
            if self.textures.contains_key(&key) {
                return &self.textures[&key];
            }
            if !self.pending_square.contains(&key) && !self.failed_square.contains(&key) {
                self.pending_square.insert(key.clone());
                let _ = self.decode_tx.send(DecodeRequest::Square {
                    key,
                    path: p.to_path_buf(),
                    ctx: ctx.clone(),
                });
            }
        }
        self.fallbacks
            .entry(char_id.to_string())
            .or_insert_with(|| {
                let image = build_portrait_image(char_id, 0, faction_color(faction), is_female);
                ctx.load_texture(
                    format!("portrait_fb_{char_id}"),
                    image,
                    TextureOptions::LINEAR,
                )
            })
    }
}

pub(crate) fn decode_portrait_square(path: &Path) -> Option<ColorImage> {
    if !path.is_file() {
        return None;
    }
    let img = image::open(path).ok()?;
    let (w, h) = (img.width(), img.height());
    if w == 0 || h == 0 {
        return None;
    }
    let side = w.min(h);
    let x0 = (w - side) / 2;
    let y0 = (h - side) / 2;
    let cropped = img.crop_imm(x0, y0, side, side);
    let resized = cropped.resize_exact(160, 160, image::imageops::FilterType::Triangle);
    let rgba = resized.to_rgba8();
    Some(ColorImage::from_rgba_unmultiplied(
        [160, 160],
        rgba.as_raw(),
    ))
}

pub(crate) fn decode_portrait_full(path: &Path) -> Option<(ColorImage, [usize; 2])> {
    if !path.is_file() {
        return None;
    }
    let img = image::open(path).ok()?;
    let (w, h) = (img.width(), img.height());
    if w == 0 || h == 0 {
        return None;
    }
    let scaled = if w > 1280 || h > 720 {
        img.resize(1280, 720, image::imageops::FilterType::Triangle)
    } else {
        img
    };
    let dims = [scaled.width() as usize, scaled.height() as usize];
    let rgba = scaled.to_rgba8();
    Some((
        ColorImage::from_rgba_unmultiplied(dims, rgba.as_raw()),
        dims,
    ))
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
        Color32::from_rgb(208, 214, 224)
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
            let bg_r = (18.0 + accent.r() as f32 * 0.22 * (1.0 - t) + (variant as f32) * 8.0)
                .min(255.0) as u8;
            let bg_g = (28.0 + accent.g() as f32 * 0.24 * (1.0 - t)).min(255.0) as u8;
            let bg_b = (38.0 + accent.b() as f32 * 0.28 * (1.0 - t)).min(255.0) as u8;
            let mut c = Color32::from_rgb(bg_r, bg_g, bg_b);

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

            let sh_dx = (fx - cx) / 42.0;
            let sh_dy = (fy - 118.0) / 36.0;
            if sh_dx * sh_dx + sh_dy * sh_dy <= 1.0 {
                c = robe;
                if (fx - cx).abs() < (124.0 - fy) * 0.35 && fy > 88.0 {
                    c = accent;
                }
            }
            if (fx - cx).abs() < 9.0 && (66.0..92.0).contains(&fy) {
                c = skin;
            }
            let hair_w = if is_female { 27.0 } else { 23.0 };
            let hair_h = if is_female { 38.0 } else { 24.0 };
            let h_dx = (fx - cx) / hair_w;
            let h_dy = (fy - 52.0) / hair_h;
            if h_dx * h_dx + h_dy * h_dy <= 1.0 {
                c = hair_tone;
            }
            let f_dx = (fx - cx) / 19.0;
            let f_dy = (fy - 50.0) / 23.0;
            if f_dx * f_dx + f_dy * f_dy <= 1.0 {
                c = skin;
            }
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
            if x < 2 || x >= size - 2 || y < 2 || y >= size - 2 {
                c = BORDER;
            }
            pixels[y * size + x] = c;
        }
    }
    ColorImage::new([size, size], pixels)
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

pub fn draw_loading_spinner(ui: &Ui, center: Pos2, size: f32, color: Color32) {
    let t = ui.input(|i| i.time);
    let radius = size * 0.40;
    let stroke_w = (size * 0.105).clamp(2.4, 4.2);

    let track_color = Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), 45);
    ui.painter()
        .circle_stroke(center, radius, Stroke::new(stroke_w, track_color));

    let head = (t * 5.6) as f32;
    let sweep = 1.2 + 0.95 * ((t * 3.8).sin() as f32 * 0.5 + 0.5);
    const SEGMENTS: usize = 28;
    let points: Vec<Pos2> = (0..=SEGMENTS)
        .map(|i| {
            let angle = head + sweep * (i as f32 / SEGMENTS as f32);
            center + Vec2::new(angle.cos(), angle.sin()) * radius
        })
        .collect();
    if let (Some(&first), Some(&last)) = (points.first(), points.last()) {
        ui.painter()
            .add(Shape::line(points, Stroke::new(stroke_w, color)));
        ui.painter().circle_filled(first, stroke_w * 0.5, color);
        ui.painter().circle_filled(last, stroke_w * 0.5, color);
    }

    let pulse = ((t * 6.4).sin() as f32 * 0.5 + 0.5) * 100.0 + 90.0;
    let dot_color = Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), pulse as u8);
    ui.painter().circle_filled(center, radius * 0.20, dot_color);

    ui.ctx().request_repaint_after(Duration::from_millis(16));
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

pub fn placeholder_cover(ui: &Ui, rect: Rect, key: &str) {
    let seed = key.bytes().fold(0u8, |sum, byte| sum.wrapping_add(byte));
    let base = Color32::from_rgb(28 + seed % 21, 40 + seed % 18, 74 + seed % 30);
    ui.painter().rect_filled(
        rect,
        egui::CornerRadius {
            nw: 17,
            ne: 17,
            sw: 0,
            se: 0,
        },
        base,
    );
    let boundary = ui.painter().with_clip_rect(rect.shrink(14.0));
    for layer in 0..4 {
        let w = rect.width() * (0.23 + layer as f32 * 0.075);
        let h = rect.height() * (0.19 + layer as f32 * 0.10);
        boundary.rect_stroke(
            Rect::from_center_size(rect.center(), Vec2::new(w, h)),
            20,
            Stroke::new(1.0_f32, Color32::from_white_alpha(48 - layer * 8)),
            StrokeKind::Inside,
        );
    }
    draw_icon(ui, Icon::Film, rect.center(), 21.0, TEXT);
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
    use super::{decode_portrait_full, decode_portrait_square};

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
                super::icon_button(
                    ui,
                    super::Icon::Play,
                    "Phát video đã xuất",
                    false,
                    true,
                    true,
                );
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

    #[test]
    fn decode_portrait_square_crops_and_resizes_image() {
        let dir =
            std::env::temp_dir().join(format!("pha-ngu-portrait-test-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let path = dir.join("sample.jpg");
        let img = image::RgbImage::from_fn(320, 180, |x, y| {
            image::Rgb([(x % 255) as u8, (y % 255) as u8, 128])
        });
        img.save(&path).unwrap();
        let decoded = decode_portrait_square(&path).unwrap();
        assert_eq!(decoded.size, [160, 160]);
        assert!(decode_portrait_square(&dir.join("missing.jpg")).is_none());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn decode_portrait_full_preserves_aspect_ratio() {
        let dir =
            std::env::temp_dir().join(format!("pha-ngu-portrait-full-test-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let path = dir.join("sample.jpg");
        let img = image::RgbImage::from_fn(320, 180, |x, y| {
            image::Rgb([(x % 255) as u8, (y % 255) as u8, 128])
        });
        img.save(&path).unwrap();
        let (decoded, dims) = decode_portrait_full(&path).unwrap();
        assert_eq!(dims, [320, 180]);
        assert_eq!(decoded.size, [320, 180]);
        assert!(decode_portrait_full(&dir.join("missing.jpg")).is_none());
        let _ = std::fs::remove_dir_all(&dir);
    }
}
