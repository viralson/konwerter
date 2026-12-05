//! Mapowanie bloków z nowych wersji (1.13+) na stare ID (1.7.10–1.12).
use crate::data::*;
use std::collections::HashMap;
use std::sync::atomic::{AtomicU8, Ordering};
use std::sync::{OnceLock, RwLock};

// ---------------------------------------------------------------- wersja docelowa
static TARGET: AtomicU8 = AtomicU8::new(8);
pub fn set_target(v: u8) { TARGET.store(v.clamp(7, 12), Ordering::Relaxed); }
pub fn target() -> u8 { TARGET.load(Ordering::Relaxed) }
pub fn target_label(l: u8) -> &'static str { TARGETS.iter().find(|t| t.0 == l).map(|t| t.1).unwrap_or("1.8.x") }
pub fn target_short(l: u8) -> &'static str { TARGETS.iter().find(|t| t.0 == l).map(|t| t.2).unwrap_or("1.8") }
pub fn dataver(l: u8) -> i32 { TARGETS.iter().find(|t| t.0 == l).map(|t| t.3).unwrap_or(0) }
pub fn vername(l: u8) -> &'static str { TARGETS.iter().find(|t| t.0 == l).map(|t| t.4).unwrap_or("1.8.9") }

#[derive(Clone, Copy, Debug)]
pub struct Opts { pub concrete_wool: bool, pub leaves_persist: bool, pub items: bool }
impl Default for Opts { fn default() -> Self { Opts { concrete_wool: true, leaves_persist: true, items: true } } }

pub type Props = Vec<(String, String)>;
pub fn pg<'a>(p: &'a Props, k: &str) -> Option<&'a str> { p.iter().find(|(a, _)| a == k).map(|(_, v)| v.as_str()) }
fn pgd<'a>(p: &'a Props, k: &str, d: &'a str) -> &'a str { pg(p, k).unwrap_or(d) }
fn t(p: &Props, k: &str) -> bool { pg(p, k) == Some("true") }
fn td(p: &Props, k: &str, d: &str) -> bool { pgd(p, k, d) == "true" }
fn i(p: &Props, k: &str) -> i32 { pg(p, k).and_then(|v| v.parse().ok()).unwrap_or(0) }
fn id(p: &Props, k: &str, d: i32) -> i32 { match pg(p, k) { Some(v) => v.parse().unwrap_or(d), None => d } }

// ---------------------------------------------------------------- tabele pomocnicze
fn lk<V: Copy>(t: &[(&str, V)], k: &str) -> Option<V> { t.iter().find(|(a, _)| *a == k).map(|(_, v)| *v) }
pub fn lks(t: &'static [(&str, &str)], k: &str) -> Option<&'static str> { t.iter().find(|(a, _)| *a == k).map(|(_, v)| *v) }

fn static_map() -> &'static HashMap<&'static str, (u8, u8)> {
    static M: OnceLock<HashMap<&'static str, (u8, u8)>> = OnceLock::new();
    M.get_or_init(|| STATIC.iter().map(|&(k, a, b)| (k, (a, b))).collect())
}

pub fn color_of(n: &str) -> Option<u8> {
    for c in ["light_blue", "light_gray"] {
        if n.starts_with(c) && n[c.len()..].starts_with('_') { return COLORS.iter().position(|x| *x == c).map(|v| v as u8); }
    }
    for (i, c) in COLORS.iter().enumerate() {
        if n.starts_with(c) && n[c.len()..].starts_with('_') { return Some(i as u8); }
    }
    None
}
pub fn wood_of(n: &str) -> Option<u8> {
    let n = n.strip_prefix("stripped_").unwrap_or(n);
    for &(w, i) in WOODS {
        if n.starts_with(w) && n[w.len()..].starts_with('_') { return Some(i); }
    }
    None
}

fn hh(f: Option<&str>) -> i32 { match f { Some("south") => 0, Some("west") => 1, Some("north") => 2, Some("east") => 3, _ => 0 } }
fn ww(f: Option<&str>) -> i32 { match f { Some("north") => 2, Some("south") => 3, Some("west") => 4, Some("east") => 5, _ => 2 } }
fn dd(f: Option<&str>) -> i32 { match f { Some("down") => 0, Some("up") => 1, Some("north") => 2, Some("south") => 3, Some("west") => 4, Some("east") => 5, _ => 0 } }
fn st(f: Option<&str>) -> i32 { match f { Some("east") => 0, Some("west") => 1, Some("south") => 2, Some("north") => 3, _ => 0 } }
fn tdr(f: Option<&str>) -> i32 { match f { Some("north") => 0, Some("south") => 1, Some("west") => 2, Some("east") => 3, _ => 0 } }
fn to(f: Option<&str>) -> i32 { match f { Some("east") => 1, Some("west") => 2, Some("south") => 3, Some("north") => 4, _ => 5 } }
fn df(f: Option<&str>) -> i32 { match f { Some("east") => 0, Some("south") => 1, Some("west") => 2, Some("north") => 3, _ => 0 } }
fn ax(a: Option<&str>) -> i32 { match a { Some("y") => 0, Some("x") => 4, Some("z") => 8, _ => 0 } }
fn qax(a: Option<&str>) -> i32 { match a { Some("y") => 2, Some("x") => 3, Some("z") => 4, _ => 2 } }

type R = Option<(i32, i32)>;

fn vine(p: &Props) -> i32 {
    (if t(p, "south") { 1 } else { 0 }) | (if t(p, "west") { 2 } else { 0 }) | (if t(p, "north") { 4 } else { 0 }) | (if t(p, "east") { 8 } else { 0 })
}
fn mush(p: &Props) -> i32 {
    let f: Vec<bool> = ["up", "down", "north", "south", "west", "east"].iter().map(|k| pgd(p, k, "true") == "true").collect();
    if f.iter().all(|&x| x) { return 14; }
    if !f.iter().any(|&x| x) { return 0; }
    let (u, d, n, s, w, e) = (f[0], f[1], f[2], f[3], f[4], f[5]);
    if u && !d {
        return match (n, s, w, e) {
            (true, false, true, false) => 1, (true, false, false, false) => 2, (true, false, false, true) => 3,
            (false, false, true, false) => 4, (false, false, false, false) => 5, (false, false, false, true) => 6,
            (false, true, true, false) => 7, (false, true, false, false) => 8, (false, true, false, true) => 9,
            _ => 14,
        };
    }
    14
}
fn torch(nid: i32, p: &Props, wall: bool) -> R { Some((nid, if wall { to(Some(pgd(p, "facing", "north"))) } else { 5 })) }
fn lever_btn(bid: i32, p: &Props, lever: bool) -> R {
    let face = pgd(p, "face", "wall"); let f = pgd(p, "facing", "north");
    let ns = f == "north" || f == "south";
    let m = match face {
        "floor" => if lever { if ns { 5 } else { 6 } } else { 5 },
        "ceiling" => if lever { if ns { 7 } else { 0 } } else { 0 },
        _ => to(Some(f)),
    };
    Some((bid, m + if t(p, "powered") { 8 } else { 0 }))
}
fn door(bid: i32, p: &Props) -> R {
    if pg(p, "half") == Some("upper") {
        return Some((bid, 8 + if pg(p, "hinge") == Some("right") { 1 } else { 0 } + if t(p, "powered") { 2 } else { 0 }));
    }
    Some((bid, df(Some(pgd(p, "facing", "east"))) + if t(p, "open") { 4 } else { 0 }))
}
fn trapdoor(bid: i32, p: &Props) -> R {
    Some((bid, tdr(Some(pgd(p, "facing", "north"))) + if t(p, "open") { 4 } else { 0 } + if pg(p, "half") == Some("top") { 8 } else { 0 }))
}
fn rail(bid: i32, p: &Props, simple: bool) -> R {
    let mut s = lk(RAILS, pgd(p, "shape", "north_south")).unwrap_or(0) as i32;
    if simple { if s > 5 { s = 0; } s += if t(p, "powered") { 8 } else { 0 }; }
    Some((bid, s))
}
fn liquid(src: i32, flow: i32, p: &Props) -> R { let lv = i(p, "level"); if lv == 0 { Some((src, 0)) } else { Some((flow, lv & 15)) } }
fn hor_wall(p: &Props) -> i32 { let f = pgd(p, "facing", "north"); if matches!(f, "north" | "south" | "west" | "east") { ww(Some(f)) } else { 2 } }
fn lit(p: &Props, on: i32, off: i32) -> i32 { if t(p, "lit") { on } else { off } }

fn special(n: &str, p: &Props) -> R {
    let f = || pg(p, "facing");
    Some(match n {
        "water" => return liquid(9, 8, p), "lava" => return liquid(11, 10, p),
        "torch" | "soul_torch" | "copper_torch" => (50, 5),
        "wall_torch" | "soul_wall_torch" | "copper_wall_torch" => return torch(50, p, true),
        "redstone_torch" => (if td(p, "lit", "true") { 76 } else { 75 }, 5),
        "redstone_wall_torch" => (if td(p, "lit", "true") { 76 } else { 75 }, to(Some(pgd(p, "facing", "north")))),
        "end_rod" => { let fc = pgd(p, "facing", "up"); if fc == "up" || fc == "down" { (50, 5) } else { (50, to(Some(fc))) } }
        "lever" => return lever_btn(69, p, true),
        "rail" => return rail(66, p, false), "powered_rail" => return rail(27, p, true),
        "detector_rail" => return rail(28, p, true), "activator_rail" => return rail(157, p, true),
        "chest" => (54, ww(f())), "trapped_chest" => (146, ww(f())), "ender_chest" => (130, ww(f())),
        "barrel" => (54, hor_wall(p)),
        "furnace" | "smoker" | "blast_furnace" => (lit(p, 62, 61), ww(f())),
        "dispenser" => (23, dd(f()) + if t(p, "triggered") { 8 } else { 0 }),
        "dropper" => (158, dd(f()) + if t(p, "triggered") { 8 } else { 0 }),
        "crafter" => (158, dd(Some(pgd(p, "orientation", "north_up").split('_').next().unwrap_or("north")))),
        "observer" => (158, dd(f())),
        "hopper" => (154, dd(Some(pgd(p, "facing", "down"))) + if pgd(p, "enabled", "true") == "false" { 8 } else { 0 }),
        "piston" => (33, dd(f()) + if t(p, "extended") { 8 } else { 0 }),
        "sticky_piston" => (29, dd(f()) + if t(p, "extended") { 8 } else { 0 }),
        "piston_head" => (34, dd(f()) + if pg(p, "type") == Some("sticky") { 8 } else { 0 }),
        "moving_piston" => (36, dd(f())),
        "ladder" => (65, ww(f())),
        "carved_pumpkin" => (86, hh(f())), "jack_o_lantern" => (91, hh(f())),
        "end_portal_frame" => (120, hh(f()) + if t(p, "eye") { 4 } else { 0 }),
        "anvil" | "grindstone" => (145, hh(f())), "chipped_anvil" => (145, hh(f()) + 4), "damaged_anvil" => (145, hh(f()) + 8),
        "cocoa" => (127, hh(f()) + (i(p, "age").min(2) << 2)),
        "tripwire_hook" => (131, hh(f()) + if t(p, "attached") { 4 } else { 0 } + if t(p, "powered") { 8 } else { 0 }),
        "tripwire" => (132, (if t(p, "powered") { 1 } else { 0 }) + if t(p, "attached") { 4 } else { 0 } + if t(p, "disarmed") { 8 } else { 0 }),
        "repeater" => (if t(p, "powered") { 94 } else { 93 }, hh(f()) + ((id(p, "delay", 1).clamp(1, 4) - 1) << 2)),
        "comparator" => (if t(p, "powered") { 150 } else { 149 },
                         hh(f()) + if pg(p, "mode") == Some("subtract") { 4 } else { 0 } + if t(p, "powered") { 8 } else { 0 }),
        "daylight_detector" => (if t(p, "inverted") { 178 } else { 151 }, i(p, "power") & 15),
        "redstone_wire" => (55, i(p, "power") & 15),
        "redstone_lamp" | "copper_bulb" => (lit(p, 124, 123), 0),
        "redstone_ore" | "deepslate_redstone_ore" => (lit(p, 74, 73), 0),
        "note_block" => (25, 0),
        "cake" => (92, i(p, "bites") & 7),
        "snow" => (78, (id(p, "layers", 1) - 1).clamp(0, 7)),
        "farmland" => (60, i(p, "moisture") & 7),
        "wheat" => (59, i(p, "age") & 7), "carrots" => (141, i(p, "age") & 7), "potatoes" => (142, i(p, "age") & 7),
        "beetroots" => (141, [0, 2, 4, 7][(i(p, "age") & 3) as usize]),
        "torchflower_crop" => (59, (i(p, "age") * 3) & 7), "pitcher_crop" => (59, (i(p, "age") * 2).min(7)),
        "nether_wart" => (115, i(p, "age") & 3),
        "pumpkin_stem" => (104, i(p, "age") & 7), "melon_stem" => (105, i(p, "age") & 7),
        "attached_pumpkin_stem" => (104, 7), "attached_melon_stem" => (105, 7),
        "cactus" => (81, i(p, "age") & 15), "sugar_cane" => (83, i(p, "age") & 15),
        "fire" => (51, i(p, "age") & 15), "soul_fire" => (51, 0),
        "vine" | "glow_lichen" | "sculk_vein" => (106, vine(p)),
        "brown_mushroom_block" => (99, mush(p)), "red_mushroom_block" => (100, mush(p)),
        "mushroom_stem" => (99, if pgd(p, "up", "true") == "true" && pgd(p, "down", "true") == "true" { 15 } else { 10 }),
        "hay_block" | "bamboo_block" | "stripped_bamboo_block" => (170, ax(pg(p, "axis"))),
        "bone_block" | "quartz_pillar" => (155, qax(pg(p, "axis"))),
        "nether_portal" => (90, if pgd(p, "axis", "x") == "x" { 1 } else { 2 }),
        "cauldron" => (118, 0),
        "water_cauldron" | "powder_snow_cauldron" => (118, id(p, "level", 3).min(3)),
        "lava_cauldron" => (118, 3),
        "brewing_stand" => (117, (if t(p, "has_bottle_0") { 1 } else { 0 }) + if t(p, "has_bottle_1") { 2 } else { 0 } + if t(p, "has_bottle_2") { 4 } else { 0 }),
        "sea_pickle" => if pgd(p, "waterlogged", "true") == "true" { (9, 0) } else { (40, 0) },
        "light_weighted_pressure_plate" => (147, i(p, "power") & 15),
        "heavy_weighted_pressure_plate" => (148, i(p, "power") & 15),
        _ => return None,
    })
}

fn stairs_id(n: &str) -> i32 {
    if let Some(w) = wood_of(n) { return [53, 134, 135, 136, 163, 164][w as usize]; }
    if n.contains("red_sandstone") { return 180; }
    if n.contains("sandstone") { return 128; }
    if n.contains("nether_brick") || n.contains("blackstone") { return 114; }
    if n.contains("quartz") || n.contains("purpur") { return 156; }
    if n.contains("copper") { return if n.contains("oxidized") || n.contains("weathered") { 109 } else { 108 }; }
    if n.contains("brick") && ["stone", "deepslate", "tuff", "prismarine"].iter().any(|k| n.contains(k)) { return 109; }
    if n.contains("tile") || n.contains("prismarine") { return 109; }
    if n.contains("brick") { return 108; }
    67
}
fn slab_info(n: &str) -> (i32, i32, i32, i32) {
    if n.starts_with("petrified") { return (44, 2, 43, 2); }
    if let Some(w) = wood_of(n) { let w = w as i32; return (126, w, 125, w); }
    if n.contains("red_sandstone") { return (182, 0, 181, 0); }
    if n.contains("sandstone") { return (44, 1, 43, 1); }
    if n.contains("smooth_stone") { return (44, 0, 43, 8); }
    if n.contains("cobble") { return (44, 3, 43, 3); }
    if n.contains("nether_brick") || n.contains("blackstone") { return (44, 6, 43, 6); }
    if n.contains("quartz") || n.contains("purpur") { return (44, 7, 43, 7); }
    if n.contains("copper") || n.contains("mud_brick") || n.contains("resin") || n == "brick_slab" { return (44, 4, 43, 4); }
    if n.contains("brick") || n.contains("tile") || n.contains("prismarine") { return (44, 5, 43, 5); }
    (44, 0, 43, 0)
}
fn slab(n: &str, p: &Props) -> R {
    let (s, m, d, dm) = slab_info(n); let ty = pgd(p, "type", "bottom");
    if ty == "double" { Some((d, dm)) } else { Some((s, m + if ty == "top" { 8 } else { 0 })) }
}
fn stairs(n: &str, p: &Props) -> R { Some((stairs_id(n), st(pg(p, "facing")) + if pg(p, "half") == Some("top") { 4 } else { 0 })) }

fn copper(n: &str, p: &Props) -> R {
    let ox = n.contains("weathered") || n.contains("oxidized");
    let base = if ox { (168, 0) } else { (159, 1) };
    if n.ends_with("_trapdoor") { return trapdoor(167, p); }
    if n.ends_with("_door") { return door(71, p); }
    if n.ends_with("_bulb") { return Some((lit(p, 124, 123), 0)); }
    if n.ends_with("_grate") || n.ends_with("_bars") || n.ends_with("_chain") { return Some((101, 0)); }
    if n.ends_with("_lantern") { return Some((89, 0)); }
    if n.ends_with("_wall_torch") { return torch(50, p, true); }
    if n.ends_with("_torch") { return Some((50, 5)); }
    if n.ends_with("_chest") { return Some((54, ww(pg(p, "facing")))); }
    if n.ends_with("_stairs") { return stairs(n, p); }
    if n.ends_with("_slab") { return slab(n, p); }
    Some(base)
}

/// Odpowiednik Python `_conv` (mapowanie bazowe 1.8).
pub fn conv(n0: &str, p: &Props, o: &Opts) -> R {
    if AIR.contains(&n0) { return Some((0, 0)); }
    let n = n0.strip_prefix("waxed_").unwrap_or(n0);
    if WATER_PLANTS.contains(&n) { return Some((9, 0)); }
    if n.contains("coral") {
        let dead = n.starts_with("dead_");
        let kind = if dead { n[5..].split('_').next().unwrap_or("") } else { n.split('_').next().unwrap_or("") };
        if n.ends_with("_block") {
            return Some(if dead { (35, 8) } else { (35, lk(CORAL_WOOL, kind).unwrap_or(0) as i32) });
        }
        if pgd(p, "waterlogged", "true") == "true" { return Some((9, 0)); }
        if dead { return Some((32, 0)); }
        return Some(CORAL_FLOWER.iter().find(|x| x.0 == kind).map(|x| (x.1 as i32, x.2 as i32)).unwrap_or((38, 0)));
    }
    if let Some(r) = special(n, p) { return Some(r); }
    if let Some(&(a, b)) = static_map().get(n) { return Some((a as i32, b as i32)); }
    if let Some(v) = lk(DOUBLE_PLANTS, n) { return Some((175, if pg(p, "half") == Some("upper") { 8 } else { v as i32 })); }
    if n.contains("copper") { return copper(n, p); }
    let f = || pg(p, "facing");
    if n.ends_with("_stairs") { return stairs(n, p); }
    if n.ends_with("_slab") { return slab(n, p); }
    if n.ends_with("_wall") {
        if n.contains("nether_brick") || n.contains("blackstone") { return Some((113, 0)); }
        return Some((139, if n.contains("mossy") { 1 } else { 0 }));
    }
    if n.ends_with("_fence_gate") {
        let w = wood_of(n).unwrap_or(0) as usize;
        return Some(([107, 183, 184, 185, 187, 186][w], hh(f()) + if t(p, "open") { 4 } else { 0 }));
    }
    if n.ends_with("_fence") {
        if n.contains("nether") { return Some((113, 0)); }
        return Some(([85, 188, 189, 190, 192, 191][wood_of(n).unwrap_or(0) as usize], 0));
    }
    if n.ends_with("_trapdoor") { return trapdoor(if n.contains("iron") { 167 } else { 96 }, p); }
    if n.ends_with("_door") {
        if n.contains("iron") { return door(71, p); }
        return door([64, 193, 194, 195, 196, 197][wood_of(n).unwrap_or(0) as usize], p);
    }
    if n.ends_with("_button") { return lever_btn(if wood_of(n).is_some() { 143 } else { 77 }, p, false); }
    if n.ends_with("_pressure_plate") {
        return Some((if wood_of(n).is_some() { 72 } else { 70 }, if t(p, "powered") { 1 } else { 0 }));
    }
    if n.ends_with("_wall_hanging_sign") || n.ends_with("_wall_sign") { return Some((68, ww(f()))); }
    if n.ends_with("_hanging_sign") || n.ends_with("_sign") { return Some((63, i(p, "rotation") & 15)); }
    if n.ends_with("_wall_banner") { return Some((177, ww(f()))); }
    if n.ends_with("_banner") { return Some((176, i(p, "rotation") & 15)); }
    if n.ends_with("_bed") {
        return Some((26, hh(f()) + if pg(p, "part") == Some("head") { 8 } else { 0 } + if t(p, "occupied") { 4 } else { 0 }));
    }
    if n.ends_with("_skull") || n.ends_with("_head") {
        return Some((144, if n.contains("_wall_") { ww(f()) } else { 1 }));
    }
    if n.contains("shulker_box") { return Some((54, hor_wall(p))); }
    if n == "candle" || n.ends_with("_candle") { return Some((50, 5)); }
    if n.ends_with("_candle_cake") { return Some((92, 0)); }
    if let Some(c) = color_of(n) {
        let c = c as i32;
        if n.ends_with("_wool") { return Some((35, c)); }
        if n.ends_with("_carpet") { return Some((171, c)); }
        if n.ends_with("_stained_glass_pane") { return Some((160, c)); }
        if n.ends_with("_stained_glass") { return Some((95, c)); }
        if n.ends_with("_terracotta") { return Some((159, c)); }
        if n.ends_with("_concrete") || n.ends_with("_concrete_powder") {
            return Some(if o.concrete_wool { (35, c) } else { (159, c) });
        }
    }
    if n.ends_with("_leaves") {
        if n.starts_with("cherry") { return Some((35, 6)); }
        let w = wood_of(n).unwrap_or(0) as i32;
        let nd = if o.leaves_persist || t(p, "persistent") { 4 } else { 0 };
        return Some(if w < 4 { (18, w + nd) } else { (161, w - 4 + nd) });
    }
    if n.ends_with("_log") || n.ends_with("_wood") || n.ends_with("_stem") || n.ends_with("_hyphae") {
        if let Some(w) = wood_of(n) {
            let w = w as i32;
            let m = if n.ends_with("_wood") || n.ends_with("_hyphae") { 12 } else { ax(pg(p, "axis")) };
            return Some(if w < 4 { (17, w + m) } else { (162, w - 4 + m) });
        }
    }
    if n.ends_with("_planks") { return Some((5, wood_of(n).unwrap_or(0) as i32)); }
    if n.ends_with("_sapling") || n == "mangrove_propagule" {
        return Some((6, wood_of(n).unwrap_or(0) as i32 + if i(p, "stage") != 0 { 8 } else { 0 }));
    }
    if n.starts_with("potted_") || n == "flower_pot" { return Some((140, 0)); }
    None
}

/// Bloki istniejące natywnie w 1.9–1.12.
pub fn rich(n: &str, p: &Props) -> R {
    let l = target();
    if n.starts_with("waxed_") { return None; }
    if l >= 9 {
        match n {
            "purpur_block" => return Some((201, 0)),
            "purpur_pillar" => return Some((202, ax(pg(p, "axis")))),
            "purpur_stairs" => return Some((203, st(pg(p, "facing")) + if pg(p, "half") == Some("top") { 4 } else { 0 })),
            "purpur_slab" => { let ty = pgd(p, "type", "bottom"); return Some(if ty == "double" { (204, 0) } else { (205, if ty == "top" { 8 } else { 0 }) }); }
            "end_stone_bricks" => return Some((206, 0)),
            "end_rod" => return Some((198, dd(Some(pgd(p, "facing", "up"))))),
            "chorus_plant" => return Some((199, 0)),
            "chorus_flower" => return Some((200, i(p, "age") & 7)),
            "beetroots" => return Some((207, i(p, "age") & 3)),
            "dirt_path" | "grass_path" => return Some((208, 0)),
            "end_gateway" => return Some((209, 0)),
            "command_block" | "repeating_command_block" | "chain_command_block" => {
                let bid = match n { "command_block" => 137, "repeating_command_block" => 210, _ => 211 };
                return Some((bid, dd(Some(pgd(p, "facing", "up"))) + if t(p, "conditional") { 8 } else { 0 }));
            }
            "frosted_ice" => return Some((212, i(p, "age") & 3)),
            "structure_block" => return Some((255, match pgd(p, "mode", "data") { "save" => 0, "load" => 1, "corner" => 2, _ => 3 })),
            _ => {}
        }
    }
    if l >= 10 {
        match n {
            "magma_block" => return Some((213, 0)),
            "nether_wart_block" => return Some((214, 0)),
            "red_nether_bricks" => return Some((215, 0)),
            "bone_block" => return Some((216, ax(pg(p, "axis")))),
            "structure_void" => return Some((217, 0)),
            _ => {}
        }
    }
    if l >= 11 {
        if n == "observer" { return Some((218, dd(Some(pgd(p, "facing", "north"))) + if t(p, "powered") { 8 } else { 0 })); }
        if n.contains("shulker_box") {
            let c = color_of(n).map(|c| c as i32).unwrap_or(10);
            return Some((219 + c, dd(Some(pgd(p, "facing", "up")))));
        }
    }
    if l >= 12 {
        if let Some(c) = color_of(n) {
            let c = c as i32;
            if n.ends_with("_glazed_terracotta") { return Some((235 + c, hh(pg(p, "facing")))); }
            if n.ends_with("_concrete") { return Some((251, c)); }
            if n.ends_with("_concrete_powder") { return Some((252, c)); }
        }
    }
    None
}

/// 1.7.10 nie ma bloków z 1.8 -> najbliższe odpowiedniki.
pub fn down7(bid: i32, m: i32, n: &str) -> (i32, i32) {
    match bid {
        1 if m != 0 => (1, 0),
        19 if m != 0 => (19, 0),
        165 => (35, 5),
        166 => (20, 0),
        167 => (96, m),
        168 => (159, if m == 2 { 11 } else { 9 }),
        169 => (89, 0),
        176 | 177 => (35, color_of(n).map(|c| c as i32).unwrap_or(0)),
        178 => (151, m),
        179 => (24, m),
        180 => (128, m),
        181 => (43, 1),
        182 => (44, 1 | (m & 8)),
        183..=187 => (107, m),
        188..=192 => (85, 0),
        193..=197 => (64, m),
        _ => (bid, m),
    }
}

// ---------------------------------------------------------------- stan bloku
pub fn parse_state(s: &str) -> (String, Props) {
    if let Some((name, rest)) = s.split_once('[') {
        let rest = rest.trim_end_matches(']');
        let props = rest.split(',').filter_map(|kv| kv.split_once('=').map(|(a, b)| (a.to_string(), b.to_string()))).collect();
        (name.trim().to_lowercase(), props)
    } else {
        (s.trim().to_lowercase(), Vec::new())
    }
}
pub fn short_name(name: &str) -> &str { name.split_once(':').map(|x| x.1).unwrap_or(name) }

// ---------------------------------------------------------------- własne mapowania
static CUSTOM: OnceLock<RwLock<HashMap<String, (u8, u8)>>> = OnceLock::new();
fn custom() -> &'static RwLock<HashMap<String, (u8, u8)>> { CUSTOM.get_or_init(|| RwLock::new(HashMap::new())) }
pub fn custom_count() -> usize { custom().read().map(|m| m.len()).unwrap_or(0) }
pub fn custom_snapshot() -> HashMap<String, (u8, u8)> { custom().read().map(|m| m.clone()).unwrap_or_default() }
pub fn load_custom(path: &std::path::Path) {
    let mut map = HashMap::new();
    if !path.exists() {
        let txt = "{\n  \"_info\": \"Wpisz wlasne zamiany: \\\"minecraft:nazwa_bloku\\\": \\\"id:data\\\" (np. \\\"minecraft:cherry_leaves\\\": \\\"18:4\\\")\",\n  \"minecraft:przyklad_bloku\": \"1:0\"\n}\n";
        let _ = std::fs::write(path, txt);
    } else if let Ok(txt) = std::fs::read_to_string(path) {
        if let Ok(serde_json::Value::Object(o)) = serde_json::from_str::<serde_json::Value>(&txt) {
            for (k, v) in o {
                if k.starts_with('_') || k.contains("przyklad") { continue; }
                let vs = match &v { serde_json::Value::String(s) => s.clone(), other => other.to_string() };
                let mut parts = vs.split(':');
                let a: i64 = match parts.next().and_then(|x| x.trim().parse().ok()) { Some(a) => a, None => continue };
                let b: i64 = parts.next().and_then(|x| x.trim().parse().ok()).unwrap_or(0);
                let key = if k.contains(':') { k.to_lowercase() } else { format!("minecraft:{}", k.to_lowercase()) };
                map.insert(key, ((a & 255) as u8, (b & 15) as u8));
            }
        }
    }
    if let Ok(mut m) = custom().write() { *m = map; }
}
pub fn set_custom(map: HashMap<String, (u8, u8)>) { if let Ok(mut m) = custom().write() { *m = map; } }

/// Flaga: ' ' dokładnie/zamiennik, 'C' własne, '?' nieznany (zgadnięty).
pub fn convert_block(state: &str, o: &Opts) -> (u8, u8, char) {
    let (name, props) = parse_state(state);
    if let Ok(m) = custom().read() {
        if let Some(&(a, b)) = m.get(&state.to_lowercase()).or_else(|| m.get(&name)) { return (a, b, 'C'); }
    }
    let n = short_name(&name).to_string();
    let r = if target() >= 9 { rich(&n, &props) } else { None }.or_else(|| conv(&n, &props, o));
    if let Some((bid, m)) = r {
        let (mut bid, mut m) = (bid & 255, m & 15);
        if target() <= 7 { let x = down7(bid, m, &n); bid = x.0; m = x.1; }
        return (bid as u8, m as u8, ' ');
    }
    for &(k, a, b) in FALLBACK {
        if n.contains(k) {
            let (a, b) = if target() <= 7 { down7(a as i32, b as i32, &n) } else { (a as i32, b as i32) };
            return (a as u8, b as u8, '?');
        }
    }
    (1, 0, '?')
}
pub fn is_air_name(name: &str) -> bool { matches!(name, "minecraft:air" | "minecraft:cave_air" | "minecraft:void_air" | "air" | "cave_air" | "void_air") }
