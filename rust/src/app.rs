//! Okno programu (egui): schematy, świat, ustawienia. Ten sam wygląd co wersja Python.
use crate::data::{LANGS, TARGETS};
use crate::lang::{self, Tr};
use crate::mapping::{self, Opts};
use crate::schem::{self, ConvErr, SchemResult};
use crate::world::{self, Ev, WStats, WorldInfo, WorldParams};
use egui::{vec2, Align, Align2, Color32, FontFamily, FontId, Frame, Layout, Margin, RichText, Rounding, Sense, Stroke, TextureHandle, Ui};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::Arc;
use std::time::{Duration, Instant};

// ---------------------------------------------------------------- kolory
const BG: Color32 = Color32::from_rgb(0x0e, 0x10, 0x14);
const SIDE: Color32 = Color32::from_rgb(0x12, 0x15, 0x1b);
const CARD: Color32 = Color32::from_rgb(0x17, 0x1b, 0x22);
const CARD2: Color32 = Color32::from_rgb(0x1e, 0x23, 0x2c);
const CARD3: Color32 = Color32::from_rgb(0x26, 0x2c, 0x37);
const BORDER: Color32 = Color32::from_rgb(0x2a, 0x30, 0x3b);
const TEXT: Color32 = Color32::from_rgb(0xe9, 0xed, 0xf3);
const MUTED: Color32 = Color32::from_rgb(0x8b, 0x93, 0xa3);
const DIM: Color32 = Color32::from_rgb(0x5d, 0x65, 0x73);
const ACC: Color32 = Color32::from_rgb(0x3e, 0xcf, 0x8e);
const ACC_D: Color32 = Color32::from_rgb(0x1d, 0x3a, 0x2e);
const ACC_TXT: Color32 = Color32::from_rgb(0x08, 0x14, 0x0e);
const WARN: Color32 = Color32::from_rgb(0xf5, 0xb9, 0x42);
const WARN_D: Color32 = Color32::from_rgb(0x3a, 0x30, 0x20);
const ERR: Color32 = Color32::from_rgb(0xff, 0x6b, 0x6b);
const ERR_D: Color32 = Color32::from_rgb(0x3d, 0x22, 0x26);
const INFO: Color32 = Color32::from_rgb(0x5a, 0xa9, 0xff);
const INFO_D: Color32 = Color32::from_rgb(0x1e, 0x2c, 0x40);
const APP_VER: &str = "3.0";

fn bold() -> FontFamily { FontFamily::Name("bold".into()) }
fn tb(s: impl Into<String>, size: f32, c: Color32) -> RichText { RichText::new(s).family(bold()).size(size).color(c) }
fn tn(s: impl Into<String>, size: f32, c: Color32) -> RichText { RichText::new(s).size(size).color(c) }

#[derive(Clone, Copy, PartialEq)]
enum Page { Schem, World, Settings }
#[derive(Clone, Copy, PartialEq)]
enum Kind { Ok, Warn, Err, Run, Muted }
fn kind_col(k: Kind) -> (Color32, Color32) {
    match k { Kind::Ok => (ACC_D, ACC), Kind::Warn => (WARN_D, WARN), Kind::Err => (ERR_D, ERR), Kind::Run => (INFO_D, INFO), Kind::Muted => (CARD3, MUTED) }
}

enum Msg {
    SStatus(usize), SProg(f32), SDone(usize, Box<SchemResult>), SFail(usize, ConvErr), SEnd(Vec<usize>),
    W(Ev), WDone(Box<WStats>, PathBuf), WFail(ConvErr),
}

struct FileRow { path: PathBuf, status: String, kind: Kind, sub: String, result: Option<Box<SchemResult>> }

// ---------------------------------------------------------------- ustawienia
fn app_dir() -> PathBuf {
    let exe_dir = std::env::current_exe().ok().and_then(|p| p.parent().map(|p| p.to_path_buf())).unwrap_or_else(|| PathBuf::from("."));
    let test = exe_dir.join(".konwerter_test");
    if std::fs::write(&test, b"").is_ok() { let _ = std::fs::remove_file(&test); return exe_dir; }
    let d = PathBuf::from(std::env::var("APPDATA").unwrap_or_else(|_| ".".into())).join("Konwerter Minecraft");
    let _ = std::fs::create_dir_all(&d); d
}

struct Cfg { v: serde_json::Map<String, serde_json::Value>, path: PathBuf }
impl Cfg {
    fn load(path: PathBuf) -> Cfg {
        let v = std::fs::read_to_string(&path).ok().and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok())
            .and_then(|v| v.as_object().cloned()).unwrap_or_default();
        Cfg { v, path }
    }
    fn b(&self, k: &str, d: bool) -> bool { self.v.get(k).and_then(|x| x.as_bool()).unwrap_or(d) }
    fn s(&self, k: &str, d: &str) -> String { self.v.get(k).and_then(|x| x.as_str()).unwrap_or(d).to_string() }
    fn i(&self, k: &str, d: i64) -> i64 { self.v.get(k).and_then(|x| x.as_i64()).unwrap_or(d) }
    fn set<V: Into<serde_json::Value>>(&mut self, k: &str, v: V) { self.v.insert(k.to_string(), v.into()); }
    fn save(&self) { let _ = std::fs::write(&self.path, serde_json::to_string_pretty(&serde_json::Value::Object(self.v.clone())).unwrap_or_default()); }
}

// ---------------------------------------------------------------- aplikacja
pub struct App {
    cfg: Cfg, dir: PathBuf, custom_path: PathBuf,
    lang_set: String, code: String, tgt: u8, tr: Tr,
    page: Page,
    flags: Vec<TextureHandle>, globe: TextureHandle, logo: TextureHandle, block: TextureHandle,
    files: Vec<FileRow>, out_dir_mode: bool, outdir: String,
    busy: bool, prog_s: f32,
    wsrc: Option<PathBuf>, winfo: Option<WorldInfo>, wwarn: String, wdst: String, hmode: String, hval: String,
    prog_w: f32, wstat: (String, Color32), wresult: Option<(Box<WStats>, PathBuf)>, wblocked: bool,
    o_conc: bool, o_leaf: bool, o_items: bool, o_open: bool,
    w_neth: bool, w_end: bool, w_play: bool, w_maps: bool, w_bed: bool,
    log: Vec<(String, Color32)>, log_open: bool,
    toast: Option<(String, Kind, Instant)>,
    report: Option<usize>, rep_filter: String, rep_only: bool,
    cancel: Arc<AtomicBool>, tx: Sender<Msg>, rx: Receiver<Msg>,
    tip_i: usize, tip_t: Instant,
    pending_lang: Option<String>, pending_target: Option<u8>,
    dbg_open: String,
}

fn load_rgba(ctx: &egui::Context, name: &str, bytes: &[u8], w: usize, h: usize) -> TextureHandle {
    ctx.load_texture(name, egui::ColorImage::from_rgba_unmultiplied([w, h], bytes), egui::TextureOptions::LINEAR)
}

pub fn setup_fonts(ctx: &egui::Context, code: &str) {
    let mut fonts = egui::FontDefinitions::default();
    let fdir = PathBuf::from(std::env::var("WINDIR").unwrap_or_else(|_| r"C:\Windows".into())).join("Fonts");
    let mut add = |name: &str, file: &str, index: u32| -> bool {
        match std::fs::read(fdir.join(file)) {
            Ok(b) => { let mut fd = egui::FontData::from_owned(b); fd.index = index; fonts.font_data.insert(name.to_string(), fd); true }
            Err(_) => false,
        }
    };
    let reg = add("segoe", "segoeui.ttf", 0);
    let bld = add("segoe_b", "segoeuib.ttf", 0);
    let mono = add("consolas", "consola.ttf", 0);
    let mut cjk: Vec<String> = Vec::new();
    let prefer: Option<(&str, &str, u32)> = match code {
        "zh" => Some(("yahei", "msyh.ttc", 0)), "zh-tw" => Some(("jhenghei", "msjh.ttc", 0)),
        "ja" => Some(("yugothic", "YuGothM.ttc", 0)), "ko" => Some(("malgun", "malgun.ttf", 0)), _ => None,
    };
    if let Some((n, f, i)) = prefer { if add(n, f, i) { cjk.push(n.into()); } }
    for (n, f) in [("yahei", "msyh.ttc"), ("malgun", "malgun.ttf")] { if !cjk.iter().any(|x| x == n) && add(n, f, 0) { cjk.push(n.into()); } }
    let sym = add("symbol", "seguisym.ttf", 0);
    let emoji = add("emoji", "seguiemj.ttf", 0);
    let defaults_p = fonts.families.get(&FontFamily::Proportional).cloned().unwrap_or_default();
    let defaults_m = fonts.families.get(&FontFamily::Monospace).cloned().unwrap_or_default();
    let mut prop: Vec<String> = Vec::new();
    if !cjk.is_empty() && matches!(code, "zh" | "zh-tw" | "ja" | "ko") { prop.push(cjk[0].clone()); }
    if reg { prop.push("segoe".into()); }
    prop.extend(defaults_p.iter().cloned());
    for x in &cjk { if !prop.contains(x) { prop.push(x.clone()); } }
    if sym { prop.push("symbol".into()); }
    if emoji { prop.push("emoji".into()); }
    let mut boldf = Vec::new();
    if !cjk.is_empty() && matches!(code, "zh" | "zh-tw" | "ja" | "ko") { boldf.push(cjk[0].clone()); }
    if bld { boldf.push("segoe_b".into()); }
    boldf.extend(prop.iter().filter(|x| *x != "segoe").cloned());
    let mut monof = Vec::new();
    if mono { monof.push("consolas".into()); }
    monof.extend(defaults_m.iter().cloned());
    monof.extend(prop.iter().cloned());
    fonts.families.insert(FontFamily::Proportional, prop);
    fonts.families.insert(bold(), boldf);
    fonts.families.insert(FontFamily::Monospace, monof);
    ctx.set_fonts(fonts);
}

fn setup_style(ctx: &egui::Context) {
    let mut v = egui::Visuals::dark();
    v.panel_fill = BG; v.window_fill = BG; v.extreme_bg_color = CARD2; v.faint_bg_color = CARD;
    v.window_stroke = Stroke::new(1.0, BORDER); v.window_rounding = Rounding::same(14.0);
    v.selection.bg_fill = Color32::from_rgb(0x24, 0x4a, 0x3a); v.selection.stroke = Stroke::new(1.0, ACC);
    v.hyperlink_color = ACC;
    for (w, bg) in [(&mut v.widgets.inactive, CARD2), (&mut v.widgets.hovered, CARD3), (&mut v.widgets.active, CARD3), (&mut v.widgets.open, CARD3)] {
        w.bg_fill = bg; w.weak_bg_fill = bg; w.rounding = Rounding::same(10.0);
        w.fg_stroke = Stroke::new(1.0, TEXT); w.bg_stroke = Stroke::new(1.0, BORDER);
    }
    v.widgets.noninteractive.fg_stroke = Stroke::new(1.0, TEXT);
    v.widgets.noninteractive.bg_stroke = Stroke::new(1.0, BORDER);
    ctx.set_visuals(v);
    ctx.style_mut(|s| {
        s.spacing.item_spacing = vec2(8.0, 8.0); s.spacing.button_padding = vec2(12.0, 7.0);
        s.text_styles.insert(egui::TextStyle::Body, FontId::proportional(14.0));
        s.text_styles.insert(egui::TextStyle::Button, FontId::proportional(14.0));
        s.text_styles.insert(egui::TextStyle::Monospace, FontId::monospace(13.0));
        s.spacing.scroll = egui::style::ScrollStyle::thin();
    });
}

impl App {
    pub fn new(cc: &eframe::CreationContext<'_>, initial: Vec<PathBuf>) -> App {
        let dir = app_dir();
        let cfg = Cfg::load(dir.join("konwerter_ustawienia.json"));
        let custom_path = dir.join("wlasne_mapowania.json");
        mapping::load_custom(&custom_path);
        let lang_set = std::env::var("KONWERTER_LANG").ok().filter(|s| !s.is_empty()).unwrap_or_else(|| cfg.s("lang", "auto"));
        let code = if lang_set == "auto" { lang::system_lang() } else if LANGS.iter().any(|x| x.0 == lang_set) { lang_set.clone() } else { "en".into() };
        let tgt = std::env::var("KONWERTER_TARGET").ok().and_then(|s| s.parse().ok()).unwrap_or(cfg.i("target", 8) as u8).clamp(7, 12);
        mapping::set_target(tgt);
        let tr = Tr::new(&code, mapping::target_label(tgt));
        setup_fonts(&cc.egui_ctx, &code); setup_style(&cc.egui_ctx);
        let ctx = &cc.egui_ctx;
        let fl: &[u8] = include_bytes!("../assets/flags.rgba");
        let (fw, fh) = (72usize, 48usize); let one = fw * fh * 4;
        let mut flags = Vec::new();
        for (i, (c, _)) in LANGS.iter().enumerate() { flags.push(load_rgba(ctx, &format!("flag_{c}"), &fl[i * one..(i + 1) * one], fw, fh)); }
        let globe = load_rgba(ctx, "globe", &fl[LANGS.len() * one..(LANGS.len() + 1) * one], fw, fh);
        let logo = load_rgba(ctx, "logo", include_bytes!("../assets/icon256.rgba"), 256, 256);
        let block = load_rgba(ctx, "block", include_bytes!("../assets/block128.rgba"), 128, 128);
        let (tx, rx) = channel();
        let mut app = App {
            out_dir_mode: !cfg.s("outdir", "").is_empty(), outdir: cfg.s("outdir", ""),
            o_conc: cfg.b("concrete_wool", true), o_leaf: cfg.b("leaves_persist", true), o_items: cfg.b("items", true), o_open: cfg.b("open_after", false),
            w_neth: cfg.b("w_nether", true), w_end: cfg.b("w_end", true), w_play: cfg.b("w_players", true), w_maps: cfg.b("w_maps", true), w_bed: cfg.b("w_bedrock", true),
            log_open: cfg.b("log_open", true),
            cfg, dir, custom_path, lang_set, code, tgt, tr, page: Page::Schem, flags, globe, logo, block,
            files: Vec::new(), busy: false, prog_s: 0.0,
            wsrc: None, winfo: None, wwarn: String::new(), wdst: String::new(), hmode: "auto".into(), hval: "64".into(),
            prog_w: 0.0, wstat: (String::new(), MUTED), wresult: None, wblocked: false,
            log: Vec::new(), toast: None, report: None, rep_filter: String::new(), rep_only: false,
            cancel: Arc::new(AtomicBool::new(false)), tx, rx, tip_i: 0, tip_t: Instant::now(),
            pending_lang: None, pending_target: None,
            dbg_open: std::env::var("KONWERTER_OPEN").unwrap_or_default(),
        };
        app.wstat = (app.tr.t("w_pick"), MUTED);
        let w = app.tr.t("welcome"); app.log(w, MUTED);
        if !initial.is_empty() { app.add_paths(initial); }
        match std::env::var("KONWERTER_PAGE").unwrap_or_default().as_str() {   // test: strona startowa
            "world" => app.page = Page::World, "settings" => app.page = Page::Settings, _ => {}
        }
        ctx.send_viewport_cmd(egui::ViewportCommand::Title(format!("Konwerter  →  Minecraft {}", mapping::target_label(app.tgt))));
        app
    }

    fn t(&self, k: &str) -> String { self.tr.t(k) }
    fn log(&mut self, s: String, c: Color32) { self.log.push((s, c)); if self.log.len() > 2000 { self.log.drain(0..500); } }
    fn toast(&mut self, s: String, k: Kind) { self.toast = Some((s, k, Instant::now())); }
    fn err_text(&self, e: &ConvErr) -> String { match e { ConvErr::Key(k) => self.t(k), ConvErr::Other(s) => s.clone() } }
    fn opts(&self) -> Opts { Opts { concrete_wool: self.o_conc, leaves_persist: self.o_leaf, items: self.o_items } }
    fn flag_tex(&self, code: &str) -> &TextureHandle {
        if code == "auto" { return &self.globe; }
        LANGS.iter().position(|x| x.0 == code).map(|i| &self.flags[i]).unwrap_or(&self.globe)
    }
    fn save_cfg(&mut self) {
        let v = [("concrete_wool", self.o_conc), ("leaves_persist", self.o_leaf), ("items", self.o_items), ("open_after", self.o_open),
                 ("w_nether", self.w_neth), ("w_end", self.w_end), ("w_players", self.w_play), ("w_maps", self.w_maps),
                 ("w_bedrock", self.w_bed), ("log_open", self.log_open)];
        for (k, b) in v { self.cfg.set(k, b); }
        self.cfg.set("outdir", if self.out_dir_mode { self.outdir.clone() } else { String::new() });
        self.cfg.set("lang", self.lang_set.clone()); self.cfg.set("target", self.tgt as i64);
        self.cfg.save();
    }
    fn apply_lang_target(&mut self, ctx: &egui::Context) {
        if let Some(l) = self.pending_lang.take() {
            self.lang_set = l;
            let code = if self.lang_set == "auto" { lang::system_lang() } else { self.lang_set.clone() };
            if code != self.code { setup_fonts(ctx, &code); }
            self.code = code;
        }
        if let Some(t) = self.pending_target.take() { self.tgt = t; mapping::set_target(t); world::clear_cache(); }
        self.tr = Tr::new(&self.code, mapping::target_label(self.tgt));
        ctx.send_viewport_cmd(egui::ViewportCommand::Title(format!("Konwerter  →  Minecraft {}", mapping::target_label(self.tgt))));
        if let Some(src) = self.wsrc.clone() { if !self.busy { self.set_world(&src); } }
        if !self.busy { self.wstat = (if self.winfo.is_some() { self.t("w_ready") } else { self.t("w_pick") }, MUTED); }
        self.save_cfg();
    }

    // ---------------------------------------------------------------- pliki
    fn add_paths(&mut self, paths: Vec<PathBuf>) {
        let mut added = 0; let mut worlds = Vec::new();
        for p in paths {
            if p.is_dir() {
                if p.join("level.dat").is_file() || p.join("region").is_dir() { worlds.push(p); continue; }
                let mut stack = vec![p];
                while let Some(d) = stack.pop() {
                    let mut ents: Vec<PathBuf> = std::fs::read_dir(&d).into_iter().flatten().flatten().map(|e| e.path()).collect();
                    ents.sort();
                    for e in ents {
                        if e.is_dir() { stack.push(e); }
                        else if e.extension().map(|x| x.eq_ignore_ascii_case("schem")).unwrap_or(false) { added += self.add_one(e); }
                    }
                }
            } else if p.is_file() {
                let low = p.to_string_lossy().to_lowercase();
                if p.file_name().map(|n| n.to_string_lossy().eq_ignore_ascii_case("level.dat")).unwrap_or(false) { worlds.push(p.parent().unwrap().to_path_buf()); }
                else if low.ends_with(".zip") { worlds.push(p); }
                else if low.ends_with(".mca") { worlds.push(p.parent().unwrap().to_path_buf()); }
                else { added += self.add_one(p); }
            }
        }
        if let Some(w) = worlds.into_iter().next() { self.page = Page::World; self.set_world(&w); }
        else if added == 0 { let s = self.t("no_new"); self.toast(s, Kind::Warn); }
    }
    fn add_one(&mut self, p: PathBuf) -> usize {
        if self.files.iter().any(|f| f.path == p) { return 0; }
        let st = self.t("st_wait");
        self.files.push(FileRow { path: p, status: st, kind: Kind::Muted, sub: String::new(), result: None }); 1
    }
    fn pick_files(&mut self) {
        if self.busy { return; }
        if let Some(fs) = rfd::FileDialog::new().add_filter("Sponge .schem", &["schem"]).add_filter("*", &["*"]).pick_files() { self.add_paths(fs); }
    }
    fn pick_dir(&mut self) { if self.busy { return; } if let Some(d) = rfd::FileDialog::new().pick_folder() { self.add_paths(vec![d]); } }

    fn start_schem(&mut self, ctx: &egui::Context) {
        if self.busy { return; }
        if self.files.is_empty() { self.pick_files(); if self.files.is_empty() { return; } }
        let outdir = if self.out_dir_mode {
            if self.outdir.is_empty() || !Path::new(&self.outdir).is_dir() {
                if let Some(d) = rfd::FileDialog::new().pick_folder() { self.outdir = d.to_string_lossy().to_string(); } else { return; }
            }
            Some(PathBuf::from(&self.outdir))
        } else { None };
        self.save_cfg(); mapping::load_custom(&self.custom_path);
        self.busy = true; self.prog_s = 0.0;
        let st = self.t("st_wait");
        for f in self.files.iter_mut() { f.status = st.clone(); f.kind = Kind::Muted; }
        let todo: Vec<(usize, PathBuf)> = self.files.iter().enumerate().map(|(i, f)| (i, f.path.clone())).collect();
        let (tx, o, ctx) = (self.tx.clone(), self.opts(), ctx.clone());
        std::thread::spawn(move || {
            let n = todo.len().max(1);
            for (k, (i, p)) in todo.iter().enumerate() {
                let _ = tx.send(Msg::SStatus(*i)); ctx.request_repaint();
                let out = schem::out_path_for(p, outdir.as_deref());
                let (tx2, ctx2) = (tx.clone(), ctx.clone());
                let prog = move |f: f32| { let _ = tx2.send(Msg::SProg((k as f32 + f) / n as f32)); ctx2.request_repaint(); };
                let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| schem::convert_file(p, &out, &o, &prog)));
                match r {
                    Ok(Ok(res)) => { let _ = tx.send(Msg::SDone(*i, Box::new(res))); }
                    Ok(Err(e)) => { let _ = tx.send(Msg::SFail(*i, e)); }
                    Err(_) => { let _ = tx.send(Msg::SFail(*i, ConvErr::Other("panic".into()))); }
                }
                ctx.request_repaint();
            }
            let _ = tx.send(Msg::SEnd(todo.iter().map(|x| x.0).collect())); ctx.request_repaint();
        });
    }

    // ---------------------------------------------------------------- świat
    fn pick_world(&mut self) {
        if self.busy { return; }
        let saves = PathBuf::from(std::env::var("APPDATA").unwrap_or_default()).join(".minecraft").join("saves");
        let mut d = rfd::FileDialog::new();
        if saves.is_dir() { d = d.set_directory(&saves); }
        if let Some(p) = d.pick_folder() { self.set_world(&p); }
    }
    fn set_world(&mut self, orig: &Path) {
        if self.busy { return; }
        let real = match world::resolve_world(orig).and_then(|r| world::world_info(&r).map(|i| (r, i))) {
            Ok(x) => x,
            Err(e) => {
                let m = self.err_text(&e); self.wstat = (self.t("w_pick"), MUTED);
                self.log(format!("✖ {}: {}", orig.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default(), m), ERR);
                self.toast(m, Kind::Err); return;
            }
        };
        let (real, info) = real;
        self.wwarn = if info.legacy { self.t("w_legacy") } else if info.dv < 1451 { self.t("w_old") } else if !info.has_level { self.t("w_nolevel") } else { String::new() };
        self.wblocked = info.legacy || (0 < info.dv && info.dv < 1451);
        if self.wsrc.as_deref() != Some(real.as_path()) {
            self.log(format!("🌍 {} ({})", info.name, info.version), INFO);
            let low = orig.to_string_lossy().to_lowercase();
            let (nm, parent) = if low.ends_with(".zip") {
                (orig.file_stem().unwrap_or_default().to_string_lossy().to_string(), orig.parent().map(|p| p.to_path_buf()).unwrap_or_default())
            } else if orig.is_file() {
                let d = orig.parent().unwrap_or(orig);
                (d.file_name().unwrap_or_default().to_string_lossy().to_string(), d.parent().map(|p| p.to_path_buf()).unwrap_or_default())
            } else if orig.file_name().map(|n| n.to_string_lossy().eq_ignore_ascii_case("region")).unwrap_or(false) {
                let d = orig.parent().unwrap_or(orig);
                (d.file_name().unwrap_or_default().to_string_lossy().to_string(), d.parent().map(|p| p.to_path_buf()).unwrap_or_default())
            } else {
                (orig.file_name().unwrap_or_default().to_string_lossy().to_string(), orig.parent().map(|p| p.to_path_buf()).unwrap_or_default())
            };
            let nm = nm.replace(" OUTDATED", "");
            let base = parent.join(format!("{}_{}", nm, mapping::target_short(self.tgt)));
            let mut dst = base.clone(); let mut n = 2;
            while dst.exists() { dst = PathBuf::from(format!("{} ({})", base.display(), n)); n += 1; }
            self.wdst = dst.to_string_lossy().to_string();
            self.wresult = None;
        }
        self.wsrc = Some(real); self.winfo = Some(info);
        self.wstat = (if self.wblocked { self.wwarn.clone() } else { self.t("w_ready") }, if self.wblocked { WARN } else { MUTED });
    }
    fn start_world(&mut self, ctx: &egui::Context) {
        if self.busy { return; }
        let Some(src) = self.wsrc.clone() else { self.pick_world(); return };
        let dst = PathBuf::from(self.wdst.trim());
        if self.wdst.trim().is_empty() { let s = self.t("need_dst"); self.toast(s, Kind::Warn); return; }
        if dst == src { let s = self.t("same_dst"); self.toast(s, Kind::Warn); return; }
        if dst.exists() && std::fs::read_dir(&dst).map(|mut r| r.next().is_some()).unwrap_or(false) { let s = self.t("dst_exists"); self.toast(s, Kind::Warn); return; }
        self.save_cfg(); mapping::load_custom(&self.custom_path); world::clear_cache();
        self.cancel.store(false, Ordering::Relaxed); self.busy = true; self.prog_w = 0.0; self.wresult = None;
        self.wstat = (self.t("starting"), INFO);
        self.log(format!("▶ {} → {}", src.file_name().unwrap_or_default().to_string_lossy(), dst.display()), INFO);
        let mut dims = vec![0]; if self.w_neth { dims.push(-1); } if self.w_end { dims.push(1); }
        let params = WorldParams { src, dst: dst.clone(), opts: self.opts(), shift_mode: self.hmode.clone(), shift_value: self.hval.trim().parse().unwrap_or(0),
                                   dims_on: dims, players: self.w_play, maps: self.w_maps, bedrock: self.w_bed, workers: 0 };
        let (tx, ctx, cancel) = (self.tx.clone(), ctx.clone(), self.cancel.clone());
        std::thread::spawn(move || {
            let tx2 = std::sync::Mutex::new(tx.clone()); let ctx2 = ctx.clone();
            let cb = move |e: Ev| { if let Ok(t) = tx2.lock() { let _ = t.send(Msg::W(e)); } ctx2.request_repaint(); };
            let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| world::convert_world(&params, &cb, &cancel)));
            match r {
                Ok(Ok(t)) => { let _ = tx.send(Msg::WDone(Box::new(t), dst)); }
                Ok(Err(e)) => { let _ = tx.send(Msg::WFail(e)); }
                Err(_) => { let _ = tx.send(Msg::WFail(ConvErr::Other("panic".into()))); }
            }
            ctx.request_repaint();
        });
    }

    // ---------------------------------------------------------------- wiadomości z wątków
    fn poll(&mut self) {
        while let Ok(m) = self.rx.try_recv() {
            match m {
                Msg::SStatus(i) => { let s = self.t("st_run"); if let Some(f) = self.files.get_mut(i) { f.status = s; f.kind = Kind::Run; } }
                Msg::SProg(p) => self.prog_s = p,
                Msg::SDone(i, r) => {
                    let warn = r.unknown > 0 || r.stats.items_lost > 0 || r.stats.ents_lost > 0;
                    let status = if r.unknown > 0 { format!("{} · {}", self.t("st_done"), self.tr.f("st_unk", &[("n", r.unknown.to_string())])) } else { self.t("st_done") };
                    let sub = format!("{}×{}×{}  ·  🧱 {}  ·  📦 {}  ·  🐷 {}  ·  ⏱ {:.2} s", r.w, r.h, r.l, fmt_n(r.nonair), r.tes, r.ents, r.time);
                    self.log(format!("✔ {} → {}", fname(&r.path), fname(&r.out)), ACC);
                    if r.unknown > 0 {
                        let mut nm: Vec<String> = r.report.iter().filter(|x| x.flag == '?').map(|x| x.state.split('[').next().unwrap_or("").to_string()).collect();
                        nm.sort(); nm.dedup(); nm.truncate(12);
                        let l = self.t("l_unknown"); self.log(format!("   ? {} {}", l, nm.join(", ")), WARN);
                    }
                    if r.stats.items_lost > 0 { let l = self.t("l_items"); self.log(format!("   ! {} {}", l, r.stats.lost_names.iter().take(10).cloned().collect::<Vec<_>>().join(", ")), WARN); }
                    if r.stats.ents_lost > 0 { let l = self.t("l_ents"); self.log(format!("   ! {} {}", l, r.stats.ent_names.iter().take(10).cloned().collect::<Vec<_>>().join(", ")), WARN); }
                    if let Some(f) = self.files.get_mut(i) { f.status = status; f.kind = if warn { Kind::Warn } else { Kind::Ok }; f.sub = sub; f.result = Some(r); }
                }
                Msg::SFail(i, e) => {
                    let m = self.err_text(&e); let s = self.t("st_err");
                    if let Some(f) = self.files.get_mut(i) { f.status = s; f.kind = Kind::Err; f.sub = m.clone(); }
                    let n = self.files.get(i).map(|f| fname(&f.path)).unwrap_or_default();
                    self.log(format!("✖ {}: {}", n, m), ERR);
                }
                Msg::SEnd(ids) => {
                    self.busy = false; self.prog_s = 1.0;
                    let ok: Vec<usize> = ids.iter().copied().filter(|&i| self.files.get(i).map(|f| f.result.is_some()).unwrap_or(false)).collect();
                    let s = self.tr.f("done_s", &[("a", ok.len().to_string()), ("b", ids.len().to_string())]);
                    self.toast(s, if ok.len() == ids.len() { Kind::Ok } else { Kind::Warn });
                    if self.o_open { if let Some(&i) = ok.last() { if let Some(r) = &self.files[i].result { open_path(r.out.parent().unwrap_or(Path::new("."))); } } }
                }
                Msg::W(ev) => match ev {
                    Ev::Prog(f) => self.prog_w = f,
                    Ev::Scan(d) => self.wstat = (format!("↕ Y … ({d})"), MUTED),
                    Ev::Progress { done, total, chunks, blocks, eta } => self.wstat = (format!("{done}/{total}  ·  {}: {}  ·  {}: {}  ·  ~{} s",
                        self.t("stat_chunks"), fmt_n(chunks), self.t("stat_blocks"), fmt_n(blocks), eta), MUTED),
                    Ev::Height { dim, lo, hi, sh } => self.log(format!("{dim}: Y {lo} … {hi}  →  {sh:+}"), MUTED),
                    Ev::Tall => { let s = self.t("l_tall"); self.log(format!("   {s}"), WARN); }
                    Ev::Workers { n, cpu } => self.log(format!("⚙ {n} × .mca  ·  {cpu} CPU"), MUTED),
                    Ev::NoLevel => { let s = self.t("l_nolevel"); self.log(s, WARN); }
                    Ev::Warn(s) => self.log(s, WARN),
                    Ev::Err(s) => self.log(s, ERR),
                },
                Msg::WDone(t, dst) => {
                    self.busy = false; self.prog_w = 1.0;
                    self.wstat = (format!("✔ {}", self.tr.f("w_done", &[("name", fname(&dst))])), ACC);
                    let msg = self.tr.f("t_world", &[("t", format!("{:.1}", t.time))]);
                    self.log(format!("✔ {msg}"), ACC);
                    if t.cut > 0 { let s = self.tr.f("l_cut", &[("n", t.cut.to_string())]); self.log(format!("   ! {s}"), WARN); }
                    if !t.unknown.is_empty() { let l = self.t("l_unknown"); self.log(format!("   ? {} {}", l, t.unknown.iter().take(15).cloned().collect::<Vec<_>>().join(", ")), WARN); }
                    if !t.s.lost_names.is_empty() { let l = self.t("l_items"); self.log(format!("   ! {} {}", l, t.s.lost_names.iter().take(12).cloned().collect::<Vec<_>>().join(", ")), WARN); }
                    if !t.s.ent_names.is_empty() { let l = self.t("l_ents"); self.log(format!("   ! {} {}", l, t.s.ent_names.iter().take(12).cloned().collect::<Vec<_>>().join(", ")), WARN); }
                    if t.errors > 0 { let s = self.tr.f("l_errors", &[("n", t.errors.to_string())]); self.log(format!("   ! {s}"), WARN); }
                    self.toast(msg, Kind::Ok);
                    if self.o_open { open_path(&dst); }
                    self.wresult = Some((t, dst));
                }
                Msg::WFail(e) => {
                    self.busy = false; let m = self.err_text(&e);
                    self.wstat = (format!("✖ {m}"), ERR); self.log(format!("✖ {m}"), ERR); self.toast(m, Kind::Err);
                }
            }
        }
    }
}

fn fname(p: &Path) -> String { p.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default() }
fn fmt_n(n: u64) -> String {
    let s = n.to_string(); let mut out = String::new();
    for (i, ch) in s.chars().enumerate() { if i > 0 && (s.len() - i) % 3 == 0 { out.push(' '); } out.push(ch); }
    out
}
#[cfg(windows)]
fn hidden(cmd: &mut std::process::Command) -> &mut std::process::Command { use std::os::windows::process::CommandExt; cmd.creation_flags(0x0800_0000) }
#[cfg(not(windows))]
fn hidden(cmd: &mut std::process::Command) -> &mut std::process::Command { cmd }
fn open_path(p: &Path) {
    if p.is_dir() { let _ = std::process::Command::new("explorer").arg(p).spawn(); }
    else { let _ = hidden(std::process::Command::new("cmd").args(["/C", "start", ""]).arg(p)).spawn(); }
}

// ---------------------------------------------------------------- widżety
fn card<R>(ui: &mut Ui, add: impl FnOnce(&mut Ui) -> R) -> R {
    Frame::none().fill(CARD).rounding(16.0).stroke(Stroke::new(1.0, BORDER)).inner_margin(Margin::same(18.0)).show(ui, |ui| {
        ui.set_width(ui.available_width()); add(ui)
    }).inner
}
fn btn1(ui: &mut Ui, text: &str, w: f32, enabled: bool) -> bool {
    let b = egui::Button::new(tb(text, 15.0, ACC_TXT)).fill(if enabled { ACC } else { CARD3 }).rounding(12.0).min_size(vec2(w, 46.0)).stroke(Stroke::NONE);
    ui.add_enabled(enabled, b).clicked()
}
fn btn2(ui: &mut Ui, text: &str, w: f32) -> egui::Response {
    ui.add(egui::Button::new(tn(text, 13.5, TEXT)).fill(CARD2).stroke(Stroke::new(1.0, BORDER)).rounding(10.0).min_size(vec2(w, 36.0)))
}
fn pill(ui: &mut Ui, text: &str, k: Kind) {
    let (bg, fg) = kind_col(k);
    Frame::none().fill(bg).rounding(10.0).inner_margin(Margin::symmetric(10.0, 4.0)).show(ui, |ui| { ui.label(tb(text, 12.0, fg)); });
}
fn toggle(ui: &mut Ui, on: &mut bool) -> egui::Response {
    let (rect, mut resp) = ui.allocate_exact_size(vec2(42.0, 22.0), Sense::click());
    if resp.clicked() { *on = !*on; resp.mark_changed(); }
    let t = ui.ctx().animate_bool(resp.id, *on);
    let mix = |a: Color32, b: Color32| Color32::from_rgb((a.r() as f32 + (b.r() as f32 - a.r() as f32) * t) as u8,
        (a.g() as f32 + (b.g() as f32 - a.g() as f32) * t) as u8, (a.b() as f32 + (b.b() as f32 - a.b() as f32) * t) as u8);
    let r = rect.height() / 2.0;
    ui.painter().rect_filled(rect, r, mix(CARD3, ACC));
    let cx = egui::lerp((rect.left() + r)..=(rect.right() - r), t);
    ui.painter().circle_filled(egui::pos2(cx, rect.center().y), r * 0.72, if resp.hovered() { Color32::WHITE } else { Color32::from_rgb(0xdf, 0xe5, 0xec) });
    resp
}
fn switch_row(ui: &mut Ui, text: &str, on: &mut bool) {
    ui.horizontal(|ui| { toggle(ui, on); if ui.add(egui::Label::new(tn(text, 13.5, TEXT)).sense(Sense::click())).clicked() { *on = !*on; } });
}
fn segmented(ui: &mut Ui, cur: &mut String, items: &[(&str, String)]) -> bool {
    let mut changed = false;
    Frame::none().fill(CARD2).rounding(10.0).inner_margin(Margin::same(3.0)).show(ui, |ui| {
        ui.spacing_mut().item_spacing.x = 2.0;
        ui.horizontal(|ui| {
            for (val, label) in items {
                let sel = cur == val;
                let b = egui::Button::new(tn(label.as_str(), 12.5, if sel { ACC_TXT } else { TEXT })).fill(if sel { ACC } else { CARD2 })
                    .stroke(Stroke::NONE).rounding(8.0).min_size(vec2(0.0, 28.0));
                if ui.add(b).clicked() && !sel { *cur = val.to_string(); changed = true; }
            }
        });
    });
    changed
}
fn img(tex: &TextureHandle, w: f32, h: f32) -> egui::Image<'static> { egui::Image::new(egui::load::SizedTexture::new(tex.id(), vec2(w, h))) }

/// Strefa upuszczania; zwraca true po kliknięciu
fn dropzone(ui: &mut Ui, title: &str, sub: &str, files_hovering: bool) -> bool {
    let h = 150.0;
    let (rect, resp) = ui.allocate_exact_size(vec2(ui.available_width(), h), Sense::click());
    let hot = resp.hovered() || files_hovering;
    let p = ui.painter();
    p.rect(rect, 18.0, if hot { Color32::from_rgb(0x1a, 0x20, 0x29) } else { CARD }, Stroke::new(2.0, if hot { ACC } else { BORDER }));
    let c = rect.center();
    p.circle_filled(egui::pos2(c.x, c.y - 30.0), 28.0, ACC_D);
    p.text(egui::pos2(c.x, c.y - 30.0), Align2::CENTER_CENTER, "⬇", FontId::new(24.0, bold()), ACC);
    p.text(egui::pos2(c.x, c.y + 14.0), Align2::CENTER_CENTER, title, FontId::new(16.0, bold()), TEXT);
    p.text(egui::pos2(c.x, c.y + 36.0), Align2::CENTER_CENTER, sub, FontId::proportional(12.5), MUTED);
    if resp.hovered() { ui.ctx().set_cursor_icon(egui::CursorIcon::PointingHand); }
    resp.clicked()
}

// ---------------------------------------------------------------- rysowanie
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.poll();
        if self.pending_lang.is_some() || self.pending_target.is_some() { self.apply_lang_target(ctx); }
        // upuszczone pliki
        let dropped: Vec<PathBuf> = ctx.input(|i| i.raw.dropped_files.iter().filter_map(|f| f.path.clone()).collect());
        let hovering = ctx.input(|i| !i.raw.hovered_files.is_empty());
        if !dropped.is_empty() && !self.busy {
            if self.page == Page::World { self.set_world(&dropped[0].clone()); } else { self.add_paths(dropped); }
        }
        if self.tip_t.elapsed() > Duration::from_secs(9) { self.tip_i += 1; self.tip_t = Instant::now(); }
        if self.busy || self.toast.is_some() { ctx.request_repaint_after(Duration::from_millis(100)); }
        ctx.request_repaint_after(Duration::from_secs(9));

        self.side_panel(ctx);
        self.log_panel(ctx);
        egui::CentralPanel::default().frame(Frame::none().fill(BG).inner_margin(Margin { left: 32.0, right: 32.0, top: 26.0, bottom: 10.0 })).show(ctx, |ui| {
            match self.page { Page::Schem => self.page_schem(ui, ctx, hovering), Page::World => self.page_world(ui, ctx, hovering), Page::Settings => self.page_settings(ui, ctx) }
        });
        self.report_window(ctx);
        self.toast_area(ctx);
    }
    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) { self.cancel.store(true, Ordering::Relaxed); self.save_cfg(); }
}

impl App {
    fn header(&self, ui: &mut Ui, title: &str, sub: &str) {
        ui.label(tb(title, 26.0, TEXT));
        ui.add_space(-4.0);
        ui.label(tn(sub, 13.0, MUTED));
        ui.add_space(10.0);
    }

    fn lang_popup(&mut self, ui: &mut Ui, resp: &egui::Response, above: bool) {
        let id = ui.make_persistent_id(if above { "lang_pop_side" } else { "lang_pop_set" });
        if resp.clicked() { ui.memory_mut(|m| m.toggle_popup(id)); }
        if above && self.dbg_open == "lang" { self.dbg_open.clear(); ui.memory_mut(|m| m.open_popup(id)); }
        let ab = if above { egui::AboveOrBelow::Above } else { egui::AboveOrBelow::Below };
        let mut choose: Option<String> = None;
        egui::popup::popup_above_or_below_widget(ui, id, resp, ab, egui::PopupCloseBehavior::CloseOnClickOutside, |ui| {
            ui.set_min_width(640.0);
            Frame::none().fill(CARD).inner_margin(Margin::same(6.0)).show(ui, |ui| {
                let sys = lang::system_lang();
                let auto_txt = format!("{}  →  {}", self.t("lang_auto"), LANGS.iter().find(|x| x.0 == sys).map(|x| x.1).unwrap_or("English"));
                let sel = self.lang_set == "auto";
                let b = egui::Button::image_and_text(img(&self.globe, 30.0, 20.0), tb(auto_txt + if sel { "   ✓" } else { "" }, 13.5, TEXT))
                    .fill(if sel { ACC_D } else { CARD2 }).stroke(Stroke::new(1.0, if sel { ACC } else { CARD2 })).rounding(10.0).min_size(vec2(620.0, 40.0));
                if ui.add(b).clicked() { choose = Some("auto".into()); }
                ui.add_space(4.0);
                egui::ScrollArea::vertical().max_height(420.0).show(ui, |ui| {
                    egui::Grid::new("langgrid").num_columns(3).spacing(vec2(6.0, 6.0)).show(ui, |ui| {
                        for (i, (code, name)) in LANGS.iter().enumerate() {
                            let sel = self.lang_set != "auto" && *code == self.code;
                            let b = egui::Button::image_and_text(img(&self.flags[i], 30.0, 20.0), tn(format!("{}{}", name, if sel { "  ✓" } else { "" }), 13.5, TEXT))
                                .fill(if sel { ACC_D } else { CARD2 }).stroke(Stroke::new(1.0, if sel { ACC } else { CARD2 })).rounding(10.0).min_size(vec2(200.0, 38.0));
                            if ui.add(b).clicked() { choose = Some(code.to_string()); }
                            if i % 3 == 2 { ui.end_row(); }
                        }
                    });
                });
            });
        });
        if let Some(c) = choose { if !self.busy { self.pending_lang = Some(c); } ui.memory_mut(|m| m.close_popup()); }
    }
    fn ver_popup(&mut self, ui: &mut Ui, resp: &egui::Response) {
        let id = ui.make_persistent_id("ver_pop");
        if resp.clicked() { ui.memory_mut(|m| m.toggle_popup(id)); }
        if self.dbg_open == "ver" { self.dbg_open.clear(); ui.memory_mut(|m| m.open_popup(id)); }
        let mut choose = None;
        egui::popup::popup_below_widget(ui, id, resp, egui::PopupCloseBehavior::CloseOnClickOutside, |ui| {
            ui.set_min_width(200.0);
            for (lv, lab, _, _, _) in TARGETS {
                let sel = *lv == self.tgt;
                let b = egui::Button::new(tb(format!("Minecraft {lab}{}", if sel { "   ✓" } else { "" }), 14.0, if sel { ACC } else { TEXT }))
                    .fill(if sel { ACC_D } else { CARD2 }).stroke(Stroke::NONE).rounding(8.0).min_size(vec2(196.0, 34.0));
                if ui.add(b).clicked() { choose = Some(*lv); }
            }
        });
        if let Some(v) = choose { if !self.busy && v != self.tgt { self.pending_target = Some(v); } ui.memory_mut(|m| m.close_popup()); }
    }

    fn side_panel(&mut self, ctx: &egui::Context) {
        egui::SidePanel::left("side").exact_width(232.0).resizable(false).frame(Frame::none().fill(SIDE).inner_margin(Margin::same(16.0))).show(ctx, |ui| {
            egui::TopBottomPanel::bottom("side_bottom").frame(Frame::none()).show_separator_line(false).show_inside(ui, |ui| {
                let tips = [self.t("tip1"), self.t("tip2"), self.t("tip3")];
                Frame::none().fill(CARD).rounding(12.0).inner_margin(Margin::same(12.0)).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.label(tb(format!("💡  {}", self.t("tip")), 12.0, TEXT));
                    ui.add(egui::Label::new(tn(tips[self.tip_i % 3].clone(), 11.0, MUTED)).wrap());
                });
                ui.add_space(8.0);
                let ln = LANGS.iter().find(|x| x.0 == self.code).map(|x| x.1).unwrap_or("English");
                let lb = egui::Button::image_and_text(img(self.flag_tex(&self.code.clone()), 27.0, 18.0),
                    tn(format!(" {}{}", ln, if self.lang_set == "auto" { "  ·  Auto" } else { "" }), 12.5, TEXT))
                    .fill(CARD).stroke(Stroke::new(1.0, BORDER)).rounding(10.0).min_size(vec2(ui.available_width(), 38.0));
                let r = ui.add(lb);
                self.lang_popup(ui, &r, true);
                ui.vertical_centered(|ui| ui.label(tn(format!("v{APP_VER}  ·  Rust"), 11.0, DIM)));
            });
            ui.add_space(10.0);
            ui.horizontal(|ui| {
                ui.add(img(&self.logo, 52.0, 52.0));
                ui.vertical(|ui| { ui.add_space(6.0); ui.label(tb("Konwerter", 19.0, TEXT)); ui.add_space(-6.0); ui.label(tn("Minecraft", 12.0, MUTED)); });
            });
            ui.add_space(12.0);
            let vb = egui::Button::new(tb(format!("→  Minecraft {}   ▾", mapping::target_label(self.tgt)), 14.0, ACC))
                .fill(ACC_D).stroke(Stroke::new(1.0, ACC)).rounding(10.0).min_size(vec2(200.0, 40.0));
            let r = ui.add_enabled(!self.busy, vb);
            self.ver_popup(ui, &r);
            ui.add_space(12.0);
            ui.separator();
            ui.add_space(6.0);
            for (pg, icon, key) in [(Page::Schem, "🧱", "nav_schem"), (Page::World, "🌍", "nav_world"), (Page::Settings, "⚙", "nav_set")] {
                let sel = self.page == pg;
                let label = format!("  {}    {}", icon, self.t(key));
                let b = egui::Button::new(tb(label, 14.0, if sel { TEXT } else { MUTED })).fill(if sel { CARD2 } else { SIDE })
                    .stroke(Stroke::NONE).rounding(10.0).min_size(vec2(200.0, 42.0));
                let resp = ui.add(b);
                if sel { let rr = resp.rect; ui.painter().rect_filled(egui::Rect::from_min_size(egui::pos2(rr.left() - 10.0, rr.top() + 4.0), vec2(4.0, rr.height() - 8.0)), 2.0, ACC); }
                if resp.clicked() { self.page = pg; }
            }
        });
    }

    fn log_panel(&mut self, ctx: &egui::Context) {
        egui::TopBottomPanel::bottom("log").frame(Frame::none().fill(BG).inner_margin(Margin { left: 32.0, right: 32.0, top: 6.0, bottom: 16.0 }))
            .show_separator_line(false).show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.label(tb(self.t("log"), 13.0, MUTED));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let t = if self.log_open { format!("{} ▾", self.t("hide")) } else { format!("{} ▴", self.t("show")) };
                    if ui.add(egui::Button::new(tn(t, 12.0, MUTED)).frame(false)).clicked() { self.log_open = !self.log_open; }
                    if ui.add(egui::Button::new(tn(self.t("clear"), 12.0, MUTED)).frame(false)).clicked() { self.log.clear(); }
                });
            });
            if self.log_open {
                Frame::none().fill(CARD).rounding(12.0).stroke(Stroke::new(1.0, BORDER)).inner_margin(Margin::same(10.0)).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    egui::ScrollArea::vertical().max_height(104.0).min_scrolled_height(104.0).stick_to_bottom(true).auto_shrink([false, false]).show(ui, |ui| {
                        for (s, c) in &self.log { ui.label(RichText::new(s).monospace().size(12.5).color(*c)); }
                    });
                });
            }
        });
    }

    fn page_schem(&mut self, ui: &mut Ui, ctx: &egui::Context, hovering: bool) {
        self.header(ui, &self.t("nav_schem"), &self.t("s_sub"));
        if dropzone(ui, &self.t("s_drop"), &self.t("s_drop2"), hovering) { self.pick_files(); }
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            if btn2(ui, &self.t("b_files"), 120.0).clicked() { self.pick_files(); }
            if btn2(ui, &self.t("b_folder"), 120.0).clicked() { self.pick_dir(); }
            if btn2(ui, &self.t("b_clear"), 130.0).clicked() && !self.busy { self.files.clear(); }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if !self.files.is_empty() { ui.label(tn(self.tr.f("n_files", &[("n", self.files.len().to_string())]), 12.0, MUTED)); }
            });
        });
        ui.add_space(4.0);
        let bottom_h = 150.0;
        let list_h = (ui.available_height() - bottom_h).max(120.0);
        Frame::none().fill(CARD).rounding(16.0).stroke(Stroke::new(1.0, BORDER)).inner_margin(Margin::same(10.0)).show(ui, |ui| {
            ui.set_width(ui.available_width());
            egui::ScrollArea::vertical().max_height(list_h - 20.0).min_scrolled_height(list_h - 20.0).auto_shrink([false, false]).show(ui, |ui| {
                if self.files.is_empty() {
                    ui.add_space(list_h / 2.0 - 40.0);
                    ui.vertical_centered(|ui| { for l in self.t("empty").lines() { ui.label(tn(l, 13.0, DIM)); } });
                    return;
                }
                let mut remove = None; let mut open_rep = None;
                for (i, f) in self.files.iter().enumerate() {
                    Frame::none().fill(CARD2).rounding(12.0).inner_margin(Margin::symmetric(12.0, 10.0)).show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        ui.horizontal(|ui| {
                            ui.label(tn("📄", 18.0, MUTED));
                            ui.vertical(|ui| {
                                ui.label(tb(fname(&f.path), 14.0, TEXT));
                                ui.add_space(-6.0);
                                let sub = if f.sub.is_empty() { f.path.parent().map(|p| p.display().to_string()).unwrap_or_default() } else { f.sub.clone() };
                                ui.label(tn(sub, 11.0, DIM));
                            });
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if ui.add(egui::Button::new(tn("✕", 13.0, MUTED)).fill(CARD2).stroke(Stroke::NONE).min_size(vec2(30.0, 28.0))).clicked() && !self.busy { remove = Some(i); }
                                if f.result.is_some() && ui.add(egui::Button::new(tn(self.t("b_report"), 12.0, TEXT)).fill(CARD3).stroke(Stroke::NONE).rounding(8.0).min_size(vec2(70.0, 28.0))).clicked() { open_rep = Some(i); }
                                pill(ui, &f.status, f.kind);
                            });
                        });
                    });
                    ui.add_space(2.0);
                }
                if let Some(i) = remove { self.files.remove(i); if self.report == Some(i) { self.report = None; } }
                if let Some(i) = open_rep { self.report = Some(i); }
            });
        });
        ui.add_space(8.0);
        card(ui, |ui| {
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.horizontal(|ui| {
                        ui.label(tb(self.t("save_to"), 13.0, TEXT));
                        let mut mode = if self.out_dir_mode { "dir".to_string() } else { "same".to_string() };
                        if segmented(ui, &mut mode, &[("same", self.t("out_same")), ("dir", self.t("out_dir"))]) { self.out_dir_mode = mode == "dir"; }
                    });
                    ui.horizontal(|ui| {
                        if btn2(ui, &self.t("b_change"), 100.0).clicked() {
                            if let Some(d) = rfd::FileDialog::new().pick_folder() { self.outdir = d.to_string_lossy().to_string(); self.out_dir_mode = true; }
                        }
                        ui.label(tn(self.outdir.clone(), 11.0, DIM));
                    });
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if btn1(ui, &self.t("b_conv_s"), 240.0, !self.busy) { self.start_schem(ctx); }
                });
            });
            ui.add_space(4.0);
            ui.add(egui::ProgressBar::new(self.prog_s).desired_height(6.0).fill(ACC).rounding(3.0));
        });
    }

    fn page_world(&mut self, ui: &mut Ui, ctx: &egui::Context, hovering: bool) {
        egui::ScrollArea::vertical().auto_shrink([false, false]).show(ui, |ui| {
            self.header(ui, &self.t("nav_world"), &self.t("w_sub"));
            if dropzone(ui, &self.t("w_drop"), &self.t("w_drop2"), hovering) { self.pick_world(); }
            if let Some(info) = self.winfo.clone() {
                ui.add_space(6.0);
                card(ui, |ui| {
                    ui.horizontal(|ui| {
                        ui.add(img(&self.block, 46.0, 46.0));
                        ui.vertical(|ui| {
                            ui.label(tb(&info.name, 18.0, TEXT));
                            ui.horizontal(|ui| {
                                pill(ui, &info.version, if self.wwarn.is_empty() { Kind::Ok } else { Kind::Warn });
                                for (d, _, _) in &info.dims { pill(ui, world::dim_name(*d), Kind::Muted); }
                                pill(ui, &self.tr.f("regions", &[("n", info.regions.to_string())]), Kind::Muted);
                                pill(ui, &format!("{:.1} MB", info.size as f64 / 1e6), Kind::Muted);
                            });
                            if !self.wwarn.is_empty() { ui.label(tn(format!("⚠  {}", self.wwarn), 12.0, WARN)); }
                        });
                    });
                });
            }
            ui.add_space(6.0);
            card(ui, |ui| {
                egui::Grid::new("wset").num_columns(2).spacing(vec2(14.0, 12.0)).show(ui, |ui| {
                    ui.label(tb(self.t("save_as"), 13.0, TEXT));
                    ui.horizontal(|ui| {
                        let w = ui.available_width() - 110.0;
                        ui.add_sized(vec2(w.max(200.0), 34.0), egui::TextEdit::singleline(&mut self.wdst));
                        if btn2(ui, &self.t("b_change"), 100.0).clicked() {
                            if let Some(d) = rfd::FileDialog::new().pick_folder() {
                                let nm = Path::new(&self.wdst).file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_else(|| format!("World_{}", mapping::target_short(self.tgt)));
                                self.wdst = d.join(nm).to_string_lossy().to_string();
                            }
                        }
                    });
                    ui.end_row();
                    ui.label(tb(self.t("height"), 13.0, TEXT));
                    ui.vertical(|ui| {
                        ui.horizontal(|ui| {
                            let items = [("auto", self.t("h_auto")), ("none", self.t("h_none")), ("custom", self.t("h_custom"))];
                            segmented(ui, &mut self.hmode, &items);
                            ui.add_enabled(self.hmode == "custom", egui::TextEdit::singleline(&mut self.hval).desired_width(56.0));
                            ui.label(tn(self.t("h_unit"), 12.0, MUTED));
                        });
                        ui.label(tn(self.t("h_hint"), 11.0, DIM));
                    });
                    ui.end_row();
                    ui.label(tb(self.t("transfer"), 13.0, TEXT));
                    ui.vertical(|ui| {
                        ui.horizontal(|ui| { switch_row(ui, "Nether", &mut self.w_neth); ui.add_space(16.0); switch_row(ui, "End", &mut self.w_end); ui.add_space(16.0); switch_row(ui, &self.t("sw_players"), &mut self.w_play); });
                        ui.horizontal(|ui| { switch_row(ui, &self.t("sw_maps"), &mut self.w_maps); ui.add_space(16.0); switch_row(ui, &self.t("sw_bedrock"), &mut self.w_bed); });
                    });
                    ui.end_row();
                });
            });
            ui.add_space(6.0);
            card(ui, |ui| {
                ui.horizontal(|ui| {
                    if btn1(ui, &self.t("b_conv_w"), 220.0, !self.busy && !self.wblocked) { self.start_world(ctx); }
                    let cb = egui::Button::new(tb(self.t("b_cancel"), 13.0, ERR)).fill(CARD).stroke(Stroke::new(1.0, ERR)).rounding(12.0).min_size(vec2(110.0, 46.0));
                    if ui.add_enabled(self.busy, cb).clicked() { self.cancel.store(true, Ordering::Relaxed); let s = self.t("cancelling"); self.log(s, WARN); }
                    ui.vertical(|ui| {
                        ui.label(tn(self.wstat.0.clone(), 12.5, self.wstat.1));
                        ui.add(egui::ProgressBar::new(self.prog_w).desired_height(8.0).fill(ACC).rounding(4.0));
                    });
                });
            });
            if let Some((t, dst)) = self.wresult.clone() {
                ui.add_space(6.0);
                let items = [(self.t("stat_chunks"), fmt_n(t.chunks)), (self.t("stat_blocks"), fmt_n(t.blocks)), (self.t("stat_tes"), fmt_n(t.tes)),
                             (self.t("stat_ents"), fmt_n(t.s.ents)), (self.t("stat_players"), fmt_n(t.players)), (self.t("stat_time"), format!("{:.1} s", t.time))];
                ui.columns(6, |cols| {
                    for (i, (lab, val)) in items.iter().enumerate() {
                        card(&mut cols[i], |ui| { ui.label(tb(val, 20.0, ACC)); ui.label(tn(lab, 11.0, MUTED)); });
                    }
                });
                ui.horizontal(|ui| {
                    if btn2(ui, &format!("📂  {}", self.t("b_open_world")), 170.0).clicked() { open_path(&dst); }
                    if btn2(ui, &format!("📝  {}", self.t("b_report")), 130.0).clicked() { open_path(&dst.join("raport_konwersji.txt")); }
                });
            }
        });
    }

    fn page_settings(&mut self, ui: &mut Ui, _ctx: &egui::Context) {
        egui::ScrollArea::vertical().auto_shrink([false, false]).show(ui, |ui| {
            self.header(ui, &self.t("nav_set"), &self.t("set_sub"));
            card(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(tb(format!("🌐  {}", self.t("lang")), 15.0, TEXT));
                    let ln = LANGS.iter().find(|x| x.0 == self.code).map(|x| x.1).unwrap_or("English");
                    ui.label(tn(if self.lang_set == "auto" { format!("{}  →  {}", self.t("lang_auto"), ln) } else { ln.to_string() }, 12.0, MUTED));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let b = egui::Button::image_and_text(img(self.flag_tex(&self.code.clone()), 27.0, 18.0), tn(format!(" {ln}  ▾"), 13.0, TEXT))
                            .fill(CARD2).stroke(Stroke::new(1.0, BORDER)).rounding(10.0).min_size(vec2(220.0, 38.0));
                        let r = ui.add(b);
                        self.lang_popup(ui, &r, false);
                    });
                });
            });
            ui.add_space(6.0);
            card(ui, |ui| {
                ui.label(tb(self.t("set_blocks"), 15.0, TEXT));
                ui.add_space(4.0);
                let rows = [("o_conc", "o_conc_d", 0), ("o_leaf", "o_leaf_d", 1), ("o_items", "o_items_d", 2), ("o_open", "o_open_d", 3)];
                for (t, d, k) in rows {
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| { ui.label(tb(self.t(t), 13.0, TEXT)); ui.add_space(-6.0); ui.label(tn(self.t(d), 11.0, MUTED)); });
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            let v = match k { 0 => &mut self.o_conc, 1 => &mut self.o_leaf, 2 => &mut self.o_items, _ => &mut self.o_open };
                            if toggle(ui, v).changed() {}
                        });
                    });
                    ui.add_space(4.0);
                }
            });
            ui.add_space(6.0);
            card(ui, |ui| {
                ui.label(tb(self.t("cm_title"), 15.0, TEXT));
                ui.label(tn(self.t("cm_desc"), 12.0, MUTED));
                ui.horizontal(|ui| {
                    if btn2(ui, &self.t("cm_open"), 200.0).clicked() { mapping::load_custom(&self.custom_path); open_path(&self.custom_path); }
                    if btn2(ui, &self.t("cm_reload"), 120.0).clicked() {
                        mapping::load_custom(&self.custom_path); world::clear_cache();
                        let s = self.tr.f("cm_loaded", &[("n", mapping::custom_count().to_string())]); self.toast(s, Kind::Ok);
                    }
                });
            });
            ui.add_space(6.0);
            card(ui, |ui| {
                ui.label(tb(self.t("how_title"), 15.0, TEXT));
                ui.label(tn(format!("🧱  {}", self.t("how1")), 12.0, MUTED));
                ui.label(tn(format!("🌍  {}", self.t("how2")), 12.0, MUTED));
                ui.add_space(6.0);
                if btn2(ui, &format!("🖥  {}", self.t("shortcut")), 280.0).clicked() {
                    match make_shortcut() { Ok(p) => { let s = self.t("shortcut_ok"); self.toast(s, Kind::Ok); self.log(format!("🖥 {}", p.display()), MUTED); } Err(e) => self.toast(e, Kind::Err) }
                }
            });
            ui.add_space(4.0);
            ui.label(tn(format!("⚙ {}", self.dir.display()), 10.5, DIM));
        });
    }

    fn report_window(&mut self, ctx: &egui::Context) {
        let Some(i) = self.report else { return };
        let Some(r) = self.files.get(i).and_then(|f| f.result.clone()) else { self.report = None; return };
        let mut open = true;
        egui::Window::new(format!("{} — {}", self.t("b_report"), fname(&r.path))).open(&mut open).default_size([880.0, 560.0])
            .collapsible(false).frame(Frame::window(&ctx.style()).fill(BG).inner_margin(Margin::same(18.0))).show(ctx, |ui| {
            ui.label(tb(fname(&r.path), 18.0, TEXT));
            ui.label(tn(format!("{}×{}×{}  ·  Sponge v{}  ·  🧱 {}  ·  📦 {}  ·  🐷 {}", r.w, r.h, r.l, r.ver, r.report.len(), r.tes, r.ents), 12.0, MUTED));
            ui.horizontal(|ui| {
                let hint = format!("🔎  {}", self.t("r_search"));
                ui.add(egui::TextEdit::singleline(&mut self.rep_filter).hint_text(hint).desired_width(300.0));
                toggle(ui, &mut self.rep_only); ui.label(tn(self.t("r_only"), 12.0, TEXT));
            });
            let f = self.rep_filter.to_lowercase();
            let rows: Vec<&schem::ReportRow> = r.report.iter().filter(|x| {
                (f.is_empty() || x.state.to_lowercase().contains(&f) || crate::data::B18[x.id as usize].contains(&f)) && (!self.rep_only || x.flag == '?')
            }).collect();
            Frame::none().fill(CARD).rounding(14.0).stroke(Stroke::new(1.0, BORDER)).inner_margin(Margin::same(10.0)).show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.add_sized(vec2(430.0, 20.0), egui::Label::new(tb(self.t("r_src"), 12.0, MUTED)));
                    ui.add_sized(vec2(250.0, 20.0), egui::Label::new(tb(format!("→ {}", mapping::target_label(self.tgt)), 12.0, MUTED)));
                    ui.add_sized(vec2(90.0, 20.0), egui::Label::new(tb(self.t("r_cnt"), 12.0, MUTED)));
                });
                egui::ScrollArea::vertical().auto_shrink([false, false]).show_rows(ui, 24.0, rows.len(), |ui, range| {
                    for row in &rows[range] {
                        let c = match row.flag { '?' => WARN, 'C' => INFO, _ => TEXT };
                        ui.horizontal(|ui| {
                            ui.add_sized(vec2(430.0, 20.0), egui::Label::new(tn(&row.state, 12.0, c)).truncate());
                            ui.add_sized(vec2(250.0, 20.0), egui::Label::new(tn(format!("{}:{}  {}", row.id, row.meta, crate::data::B18[row.id as usize]), 12.0, c)));
                            ui.add_sized(vec2(90.0, 20.0), egui::Label::new(tn(fmt_n(row.count), 12.0, c)));
                            ui.label(tn(if row.flag == ' ' { String::new() } else { row.flag.to_string() }, 12.0, c));
                        });
                    }
                });
            });
        });
        if !open { self.report = None; }
    }

    fn toast_area(&mut self, ctx: &egui::Context) {
        let Some((s, k, t)) = self.toast.clone() else { return };
        if t.elapsed() > Duration::from_millis(4500) { self.toast = None; return; }
        let col = match k { Kind::Ok => ACC, Kind::Warn => WARN, Kind::Err => ERR, _ => INFO };
        egui::Area::new(egui::Id::new("toast")).anchor(Align2::RIGHT_BOTTOM, vec2(-24.0, -24.0)).order(egui::Order::Foreground).show(ctx, |ui| {
            Frame::none().fill(CARD2).rounding(12.0).stroke(Stroke::new(1.0, col)).inner_margin(Margin::symmetric(14.0, 12.0)).show(ui, |ui| {
                ui.set_max_width(400.0);
                ui.horizontal(|ui| {
                    ui.label(tb(match k { Kind::Ok => "✔", Kind::Warn => "!", Kind::Err => "✖", _ => "i" }, 16.0, col));
                    ui.add(egui::Label::new(tn(s, 13.0, TEXT)).wrap());
                });
            });
        });
    }
}

fn make_shortcut() -> Result<PathBuf, String> {
    let r = hidden(std::process::Command::new("powershell").args(["-NoProfile", "-Command", "[Environment]::GetFolderPath(\"Desktop\")"])).output().map_err(|e| e.to_string())?;
    let mut desk = String::from_utf8_lossy(&r.stdout).trim().to_string();
    if desk.is_empty() { desk = format!("{}\\Desktop", std::env::var("USERPROFILE").unwrap_or_default()); }
    let lnk = PathBuf::from(desk).join("Konwerter Minecraft.lnk");
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let dir = exe.parent().map(|p| p.to_path_buf()).unwrap_or_default();
    let esc = |p: &Path| p.display().to_string().replace('\'', "''");
    let ps = format!("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{}');$s.TargetPath='{}';$s.WorkingDirectory='{}';$s.IconLocation='{},0';$s.Description='Konwerter Minecraft';$s.Save()",
                     esc(&lnk), esc(&exe), esc(&dir), esc(&exe));
    let st = hidden(std::process::Command::new("powershell").args(["-NoProfile", "-Command", &ps])).status().map_err(|e| e.to_string())?;
    if st.success() { Ok(lnk) } else { Err("PowerShell".into()) }
}
