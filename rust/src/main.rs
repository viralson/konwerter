#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
//! Konwerter Minecraft (Rust): .schem i światy 1.13–26.x -> 1.7.10–1.12.
mod app;
mod data;
mod lang;
mod legacy;
mod mapping;
mod nbt;
mod schem;
mod world;

use std::path::PathBuf;

fn cli(args: &[String]) -> Option<i32> {
    // tryby testowe (porównanie z wersją Python)
    match args.first().map(|s| s.as_str()) {
        Some("--map-test") => {
            let (inp, tgt, out) = (&args[1], args[2].parse().unwrap_or(8), &args[3]);
            mapping::set_target(tgt);
            let o = mapping::Opts::default();
            let mut res = String::new();
            for line in std::fs::read_to_string(inp).unwrap_or_default().lines() {
                let (b, m, f) = mapping::convert_block(line, &o);
                res += &format!("{}\t{}\t{}\t{}\n", line, b, m, if f == ' ' { "" } else if f == '?' { "?" } else { "C" });
            }
            std::fs::write(out, res).ok();
            Some(0)
        }
        Some("--schem") => {
            mapping::set_target(args[3].parse().unwrap_or(8));
            let r = schem::convert_file(&PathBuf::from(&args[1]), &PathBuf::from(&args[2]), &mapping::Opts::default(), &|_| {});
            match r {
                Ok(r) => { println!("OK blocks={} tes={} ents={} unknown={} time={:.3}", r.nonair, r.tes, r.ents, r.unknown, r.time); Some(0) }
                Err(e) => { println!("ERR {e:?}"); Some(1) }
            }
        }
        Some("--world") => {
            mapping::set_target(args[3].parse().unwrap_or(8));
            let p = world::WorldParams { src: PathBuf::from(&args[1]), dst: PathBuf::from(&args[2]), opts: mapping::Opts::default(),
                shift_mode: "auto".into(), shift_value: 0, dims_on: vec![0, -1, 1], players: true, maps: true, bedrock: true, workers: 0 };
            let cancel = std::sync::atomic::AtomicBool::new(false);
            match world::convert_world(&p, &|_| {}, &cancel) {
                Ok(t) => { println!("OK chunks={} blocks={} tes={} ents={} cut={} errors={} time={:.2}", t.chunks, t.blocks, t.tes, t.s.ents, t.cut, t.errors, t.time); Some(0) }
                Err(e) => { println!("ERR {e:?}"); Some(1) }
            }
        }
        _ => None,
    }
}

fn main() -> eframe::Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if let Some(code) = cli(&args) { std::process::exit(code); }
    let initial: Vec<PathBuf> = args.iter().map(PathBuf::from).filter(|p| p.exists()).collect();
    let icon = egui::IconData { rgba: include_bytes!("../assets/icon256.rgba").to_vec(), width: 256, height: 256 };
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default().with_title("Konwerter Minecraft").with_inner_size([1180.0, 800.0])
            .with_min_inner_size([980.0, 680.0]).with_icon(std::sync::Arc::new(icon)).with_drag_and_drop(true),
        ..Default::default()
    };
    eframe::run_native("Konwerter Minecraft", options, Box::new(move |cc| Ok(Box::new(app::App::new(cc, initial)))))
}
