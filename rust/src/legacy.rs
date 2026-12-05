//! Przedmioty, tile entities (skrzynie, tabliczki…), byty – w formacie wybranej starej wersji.
use crate::data::*;
use crate::mapping::{self, color_of, conv, lks, rich, target, wood_of, Opts, Props};
use crate::nbt::{c, Compound, Tag};
use std::collections::BTreeSet;

#[derive(Default, Clone, Debug)]
pub struct Stats {
    pub items_lost: u64, pub lost_names: BTreeSet<String>,
    pub ents: u64, pub ents_lost: u64, pub ent_names: BTreeSet<String>,
}
impl Stats {
    pub fn merge(&mut self, o: &Stats) {
        self.items_lost += o.items_lost; self.ents += o.ents; self.ents_lost += o.ents_lost;
        self.lost_names.extend(o.lost_names.iter().cloned()); self.ent_names.extend(o.ent_names.iter().cloned());
    }
}

fn lk<V: Copy>(t: &[(&str, V)], k: &str) -> Option<V> { t.iter().find(|(a, _)| *a == k).map(|(_, v)| *v) }
fn tail_lower(s: &str) -> String { s.rsplit(':').next().unwrap_or(s).to_lowercase() }

// ---------------------------------------------------------------- teksty (JSON / NBT)
fn plain_json(v: &serde_json::Value) -> String {
    use serde_json::Value as V;
    match v {
        V::Object(o) => {
            let base = o.get("text").or_else(|| o.get("translate"));
            let mut t = match base { Some(V::String(s)) => s.clone(), Some(x) => py_str(x), None => String::new() };
            match o.get("extra") {
                Some(V::Array(a)) => for e in a { t += &plain_json(e); },
                Some(e) => t += &plain_json(e),
                None => {}
            }
            t
        }
        V::Array(a) => a.iter().map(plain_json).collect(),
        V::String(s) => plain_str(s),
        V::Null => String::new(),
        x => py_str(x),
    }
}
fn py_str(v: &serde_json::Value) -> String {
    match v { serde_json::Value::Bool(b) => if *b { "True".into() } else { "False".into() }, serde_json::Value::Null => "None".into(), x => x.to_string() }
}
fn plain_str(v: &str) -> String {
    let s = v.trim();
    match s.chars().next() {
        Some('{') | Some('[') => serde_json::from_str::<serde_json::Value>(s).map(|j| plain_json(&j)).unwrap_or_else(|_| v.to_string()),
        Some('"') => match serde_json::from_str::<serde_json::Value>(s) {
            Ok(serde_json::Value::String(x)) => x, Ok(j) => py_str(&j), Err(_) => v.to_string(),
        },
        _ => v.to_string(),
    }
}
pub fn text_plain(t: &Tag) -> String {
    match t {
        Tag::Compound(o) => {
            let mut s = match o.get("text").or_else(|| o.get("translate")) {
                Some(Tag::Str(x)) => x.clone(), Some(x) => tag_py_str(x), None => String::new(),
            };
            match o.get("extra") {
                Some(Tag::List(a)) => for e in a { s += &text_plain(e); },
                Some(e) => s += &text_plain(e),
                None => {}
            }
            s
        }
        Tag::List(a) => a.iter().map(text_plain).collect(),
        Tag::Str(s) => plain_str(s),
        x => tag_py_str(x),
    }
}
fn tag_py_str(t: &Tag) -> String {
    match t {
        Tag::Byte(v) => v.to_string(), Tag::Short(v) => v.to_string(), Tag::Int(v) => v.to_string(), Tag::Long(v) => v.to_string(),
        Tag::Float(v) => format!("{:?}", *v as f64), Tag::Double(v) => format!("{:?}", v), Tag::Str(s) => s.clone(),
        _ => String::new(),
    }
}
fn color_json(v: &serde_json::Value) -> Option<String> {
    if let serde_json::Value::Object(o) = v {
        if let Some(serde_json::Value::String(c)) = o.get("color") { if VALID_COLORS.contains(&c.as_str()) { return Some(c.clone()); } }
        if let Some(serde_json::Value::Array(a)) = o.get("extra") { if let Some(f) = a.first() { return color_json_any(f); } }
    }
    None
}
fn color_json_any(v: &serde_json::Value) -> Option<String> {
    match v {
        serde_json::Value::String(s) if s.trim().starts_with('{') => serde_json::from_str(s.trim()).ok().and_then(|j: serde_json::Value| color_json(&j)),
        x => color_json(x),
    }
}
pub fn text_color(t: &Tag) -> Option<String> {
    match t {
        Tag::Str(s) if s.trim().starts_with('{') => serde_json::from_str::<serde_json::Value>(s.trim()).ok().and_then(|j| color_json(&j)),
        Tag::Compound(o) => {
            if let Some(Tag::Str(c)) = o.get("color") { if VALID_COLORS.contains(&c.as_str()) { return Some(c.clone()); } }
            if let Some(Tag::List(a)) = o.get("extra") { if let Some(f) = a.first() { return text_color(f); } }
            None
        }
        _ => None,
    }
}

// ---------------------------------------------------------------- przedmioty
enum ItemRef { Name(String, i64), Block(i32, i64) }

fn native_item(n: &str) -> bool { ITEMS_NEW.iter().any(|&(l, s)| target() >= l && s == n) }
fn items18(n: &str) -> bool { ITEMS18.binary_search(&n).is_ok() }

fn item_lookup(n: &str, dmg: i64) -> Option<ItemRef> {
    if target() >= 9 && native_item(n) { return Some(ItemRef::Name(n.into(), dmg)); }
    if let Some(&(_, a, b)) = ITEM_MAP_NAME.iter().find(|x| x.0 == n) { return Some(ItemRef::Name(a.into(), b as i64)); }
    if let Some(&(_, a, b)) = ITEM_MAP_BLOCK.iter().find(|x| x.0 == n) { return Some(ItemRef::Block(a as i32, b as i64)); }
    if let Some(d) = lk(DYE, n) { return Some(ItemRef::Name("dye".into(), d as i64)); }
    if n.ends_with("_door") && !items18(n) {
        return Some(match wood_of(n) {
            None => ItemRef::Name("iron_door".into(), 0),
            Some(w) => ItemRef::Name(["wooden_door", "spruce_door", "birch_door", "jungle_door", "acacia_door", "dark_oak_door"][w as usize].into(), 0),
        });
    }
    if n.ends_with("_bed") { return Some(ItemRef::Name("bed".into(), 0)); }
    if n.ends_with("_banner") { return Some(ItemRef::Name("banner".into(), 15 - color_of(n).unwrap_or(0) as i64)); }
    if n.ends_with("_sign") || n.ends_with("_hanging_sign") { return Some(ItemRef::Name("sign".into(), 0)); }
    if n.ends_with("_boat") || n.ends_with("_raft") { return Some(ItemRef::Name("boat".into(), 0)); }
    if let Some(r) = n.strip_prefix("music_disc_") {
        let r = if RECORDS.contains(&r) { r } else { "13" };
        return Some(ItemRef::Name(format!("record_{r}"), 0));
    }
    if let Some(e) = n.strip_suffix("_spawn_egg") { return Some(ItemRef::Name("spawn_egg".into(), lk(EGGS, e).unwrap_or(90) as i64)); }
    if n.ends_with("_skull") || n.ends_with("_head") {
        let base = n.rsplit_once('_').map(|x| x.0).unwrap_or(n);
        return Some(ItemRef::Name("skull".into(), lk(HEADS, base).unwrap_or(3) as i64));
    }
    if let Some(rest) = n.strip_prefix("netherite_") {
        let k = format!("diamond_{rest}");
        if items18(&k) { return Some(ItemRef::Name(k, dmg)); }
    }
    if items18(n) { return Some(ItemRef::Name(n.into(), dmg)); }
    let empty: Props = Vec::new();
    let r = if target() >= 9 { rich(n, &empty) } else { None }.or_else(|| conv(n, &empty, &Opts::default()));
    if let Some((mut bid, r1)) = r {
        if NO_BLOCK_ITEM.contains(&(bid as u8)) && (0..=255).contains(&bid) { return None; }
        let mut m = r1;
        if matches!(bid, 198 | 202 | 203 | 210 | 211 | 216 | 218) || (219..=250).contains(&bid) { m = 0; }
        if bid == 62 { bid = 61; }
        if bid == 124 { bid = 123; }
        if bid == 18 || bid == 161 { m &= 3; }
        if bid == 17 || bid == 162 { m &= 3; }
        if [53, 67, 108, 109, 114, 128, 134, 135, 136, 156, 163, 164, 180, 23, 158, 154, 54, 146, 130, 61, 65, 33, 29, 69, 77,
            143, 86, 91, 120, 145, 131, 96, 167, 107, 183, 184, 185, 186, 187, 66, 27, 28, 157, 106, 170, 76, 50, 81].contains(&bid) {
            m = if bid == 145 && r1 >= 8 { 8 } else if bid == 145 && r1 >= 4 { 4 } else { 0 };
        }
        if bid == 44 || bid == 126 || bid == 182 { m &= 7; }
        return Some(ItemRef::Block(bid, m as i64));
    }
    None
}

fn add_ench(src: Option<&Tag>, out: &mut Vec<Tag>) {
    match src {
        Some(Tag::Compound(cm)) => {
            let src = cm.comp("levels").unwrap_or(cm);
            for (k, lv) in &src.0 {
                if let Some(e) = lk(ENCH, &tail_lower_keep(k)) {
                    out.push(Tag::Compound(c(vec![("id", Tag::Short(e)), ("lvl", Tag::Short(lv.as_i64().unwrap_or(1) as i16))])));
                }
            }
        }
        Some(Tag::List(l)) => {
            for x in l {
                if let Some(x) = x.as_comp() {
                    let idn = x.get("id").map(|t| match t { Tag::Str(s) => s.clone(), o => tag_py_str(o) }).unwrap_or_default();
                    if let Some(e) = lk(ENCH, &tail_lower_keep(&idn)) {
                        out.push(Tag::Compound(c(vec![("id", Tag::Short(e)), ("lvl", Tag::Short(x.int_or("lvl", 1) as i16))])));
                    }
                }
            }
        }
        _ => {}
    }
}
fn tail_lower_keep(s: &str) -> String { s.rsplit(':').next().unwrap_or(s).to_string() }

pub fn convert_item(it: &Compound, stats: &mut Stats, with_slot: bool) -> Option<Compound> {
    let mid = it.get("id").filter(|t| t.truthy()).or_else(|| it.get("Name"));
    let mid = match mid { Some(Tag::Str(s)) => s.clone(), _ => { stats.items_lost += 1; return None; } };
    let n = tail_lower(&mid);
    if n == "air" { return None; }
    let empty = Compound::new();
    let tag = it.comp("tag").unwrap_or(&empty);
    let comps = it.comp("components").unwrap_or(&empty);
    let mut dmg = tag.get("Damage").or_else(|| comps.get("minecraft:damage")).and_then(|t| t.as_i64()).unwrap_or(0);
    if n == "filled_map" { dmg = tag.get("map").or_else(|| comps.get("minecraft:map_id")).and_then(|t| t.as_i64()).unwrap_or(0); }
    let r = match item_lookup(&n, dmg) { Some(r) => r, None => { stats.items_lost += 1; stats.lost_names.insert(n); return None; } };
    let (idv, d, iid_name) = match r {
        ItemRef::Block(bid, d) => {
            let (b, d) = if target() <= 7 { let x = mapping::down7(bid, d as i32, &n); (x.0, x.1 as i64) } else { (bid, d) };
            (if target() <= 7 { Tag::Short(b as i16) } else { Tag::Str(format!("minecraft:{}", B18[(b & 255) as usize])) }, d, String::new())
        }
        ItemRef::Name(nm, d) => {
            if target() <= 7 {
                match lk(ITEM_NUM, &nm) { Some(num) => (Tag::Short(num), d, nm), None => { stats.items_lost += 1; stats.lost_names.insert(n); return None; } }
            } else { (Tag::Str(format!("minecraft:{nm}")), d, nm) }
        }
    };
    let count = it.get("Count").or_else(|| it.get("count")).and_then(|t| t.as_i64()).unwrap_or(1).clamp(1, 64);
    let mut out = c(vec![("id", idv), ("Count", Tag::Byte(count as i8)), ("Damage", Tag::Short(d as i16))]);
    let mut tagout = Compound::new();
    if iid_name == "spawn_egg" && target() >= 9 {
        let ename = n.strip_suffix("_spawn_egg").unwrap_or("pig");
        out.set("Damage", Tag::Short(0));
        let old = lks(MOBS, ename).unwrap_or("Pig");
        tagout.set("EntityTag", Tag::Compound(c(vec![("id", Tag::Str(ent_id_for(ename, old)))])));
    }
    if with_slot { out.set("Slot", Tag::Byte(it.int_or("Slot", 0) as i8)); }
    let mut ench = Vec::new();
    add_ench(tag.get("Enchantments"), &mut ench); add_ench(comps.get("minecraft:enchantments"), &mut ench);
    if !ench.is_empty() { tagout.set("ench", Tag::List(ench)); }
    let mut st = Vec::new();
    add_ench(tag.get("StoredEnchantments"), &mut st); add_ench(comps.get("minecraft:stored_enchantments"), &mut st);
    if !st.is_empty() { tagout.set("StoredEnchantments", Tag::List(st)); }
    let mut name = None;
    if let Some(dn) = tag.comp("display").and_then(|d| d.get("Name")) { name = Some(text_plain(dn)); }
    if let Some(cn) = comps.get("minecraft:custom_name") { name = Some(text_plain(cn)); }
    if let Some(nm) = name { if !nm.is_empty() { tagout.set("display", Tag::Compound(c(vec![("Name", Tag::Str(nm))]))); } }
    if !tagout.0.is_empty() { out.set("tag", Tag::Compound(tagout)); }
    Some(out)
}

pub fn convert_items(lst: Option<&Tag>, maxslot: i64, stats: &mut Stats) -> Vec<Tag> {
    let mut out = Vec::new();
    if let Some(Tag::List(l)) = lst {
        for it in l {
            let Some(it) = it.as_comp() else { continue };
            let Some(cv) = convert_item(it, stats, true) else { continue };
            let slot = cv.int_or("Slot", 0);
            if slot < 0 || slot >= maxslot { stats.items_lost += 1; continue; }
            out.push(Tag::Compound(cv));
        }
    }
    out
}

// ---------------------------------------------------------------- ID bytów
pub fn ent_id_for(eid: &str, old: &str) -> String {
    let l = target();
    if l >= 11 {
        if let Some(r) = lks(RENAME_111, eid) { if eid != "illusioner" || l >= 12 { return format!("minecraft:{r}"); } }
        if NATIVE_111.contains(&eid) || (l >= 12 && eid == "parrot") { return format!("minecraft:{eid}"); }
        return format!("minecraft:{}", lks(OLD_TO_111, old).map(|s| s.to_string()).unwrap_or_else(|| old.to_lowercase()));
    }
    if l >= 9 && eid == "shulker" { return "Shulker".into(); }
    if l >= 10 && eid == "polar_bear" { return "PolarBear".into(); }
    old.to_string()
}

// ---------------------------------------------------------------- MD5 (UUID głów jak w wersji Python)
fn md5(data: &[u8]) -> [u8; 16] {
    let s: [u32; 64] = [7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20,
        4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21];
    let k: Vec<u32> = (0..64).map(|i| ((i as f64 + 1.0).sin().abs() * 4294967296.0) as u32).collect();
    let (mut a0, mut b0, mut c0, mut d0) = (0x67452301u32, 0xefcdab89u32, 0x98badcfeu32, 0x10325476u32);
    let mut msg = data.to_vec(); let bl = (data.len() as u64).wrapping_mul(8);
    msg.push(0x80); while msg.len() % 64 != 56 { msg.push(0); } msg.extend_from_slice(&bl.to_le_bytes());
    for ch in msg.chunks(64) {
        let m: Vec<u32> = ch.chunks(4).map(|w| u32::from_le_bytes([w[0], w[1], w[2], w[3]])).collect();
        let (mut a, mut b, mut cc, mut d) = (a0, b0, c0, d0);
        for i in 0..64 {
            let (f, g) = match i / 16 {
                0 => ((b & cc) | (!b & d), i), 1 => ((d & b) | (!d & cc), (5 * i + 1) % 16),
                2 => (b ^ cc ^ d, (3 * i + 5) % 16), _ => (cc ^ (b | !d), (7 * i) % 16),
            };
            let f2 = f.wrapping_add(a).wrapping_add(k[i]).wrapping_add(m[g]);
            a = d; d = cc; cc = b; b = b.wrapping_add(f2.rotate_left(s[i]));
        }
        a0 = a0.wrapping_add(a); b0 = b0.wrapping_add(b); c0 = c0.wrapping_add(cc); d0 = d0.wrapping_add(d);
    }
    let mut o = [0u8; 16];
    o[..4].copy_from_slice(&a0.to_le_bytes()); o[4..8].copy_from_slice(&b0.to_le_bytes());
    o[8..12].copy_from_slice(&c0.to_le_bytes()); o[12..].copy_from_slice(&d0.to_le_bytes());
    o
}
fn uuid_fmt(h: &str) -> String { format!("{}-{}-{}-{}-{}", &h[..8], &h[8..12], &h[12..16], &h[16..20], &h[20..32]) }
fn uuid_str(v: Option<&Tag>) -> Option<String> {
    match v {
        Some(t) => {
            if let Some(a) = t.ints() { if a.len() == 4 { return Some(uuid_fmt(&a.iter().map(|x| format!("{:08x}", (*x as u64) & 0xffff_ffff)).collect::<String>())); } }
            if let Tag::Str(s) = t { if !s.is_empty() { return Some(s.clone()); } }
            None
        }
        None => None,
    }
}
pub fn uuid_longs(u: Option<&Tag>) -> Option<(i64, i64)> {
    let a = u?.ints()?; if a.len() != 4 { return None; }
    let m = (((a[0] as u64) & 0xffff_ffff) << 32) | ((a[1] as u64) & 0xffff_ffff);
    let l = (((a[2] as u64) & 0xffff_ffff) << 32) | ((a[3] as u64) & 0xffff_ffff);
    Some((m as i64, l as i64))
}
fn skull_owner(src: &Compound) -> Option<Compound> {
    let (mut name, mut uid, mut tex): (Option<String>, Option<String>, Option<String>) = (None, None, None);
    match src.get("SkullOwner") {
        Some(Tag::Str(s)) => name = Some(s.clone()),
        Some(Tag::Compound(so)) => {
            name = so.str("Name").map(|s| s.to_string()); uid = uuid_str(so.get("Id"));
            tex = so.comp("Properties").and_then(|p| p.list("textures")).and_then(|l| l.first()).and_then(|t| t.as_comp()).and_then(|t| t.str("Value")).map(|s| s.to_string());
        }
        _ => {}
    }
    match src.get("profile") {
        Some(Tag::Str(s)) => name = Some(s.clone()),
        Some(Tag::Compound(pr)) => {
            if let Some(nm) = pr.str("name").filter(|s| !s.is_empty()) { name = Some(nm.to_string()); }
            if let Some(u) = uuid_str(pr.get("id")) { uid = Some(u); }
            if let Some(props) = pr.list("properties") {
                for x in props {
                    if let Some(x) = x.as_comp() { if x.str("name") == Some("textures") { tex = x.str("value").map(|s| s.to_string()); } }
                }
            }
        }
        _ => {}
    }
    let name = name.filter(|s| !s.is_empty()); let tex = tex.filter(|s| !s.is_empty());
    if name.is_none() && tex.is_none() { return None; }
    let uid = uid.unwrap_or_else(|| {
        let h: String = md5(tex.as_deref().or(name.as_deref()).unwrap_or("").as_bytes()).iter().map(|b| format!("{b:02x}")).collect();
        uuid_fmt(&h)
    });
    let mut o = c(vec![("Id", Tag::Str(uid))]);
    if let Some(n) = name { o.set("Name", Tag::Str(n)); }
    if let Some(t) = tex { o.set("Properties", Tag::Compound(c(vec![("textures", Tag::List(vec![Tag::Compound(c(vec![("Value", Tag::Str(t))]))]))]))); }
    Some(o)
}

// ---------------------------------------------------------------- tile entities
pub fn te_id(bid: u8) -> Option<&'static str> { TE_ID.iter().find(|x| x.0 == bid).map(|x| x.1) }
pub fn gen_always(tid: &str) -> bool { GEN_ALWAYS.contains(&tid) }

pub fn make_te(nid: u8, n: &str, p: &Props, src: Option<&Compound>, x: i64, y: i64, z: i64, o: &Opts, stats: &mut Stats) -> Option<Compound> {
    let tid = te_id(nid)?;
    if tid == "Bed" && target() < 12 { return None; }
    if tid == "ShulkerBox" && target() < 11 { return None; }
    if src.is_none() && !gen_always(tid) { return None; }
    let empty = Compound::new();
    let mut te = make_te_inner(tid, n, p, src.unwrap_or(&empty), x, y, z, o, stats)?;
    if target() >= 11 { te.set("id", Tag::Str(format!("minecraft:{}", lks(TE111, tid).map(|s| s.to_string()).unwrap_or_else(|| tid.to_lowercase())))); }
    Some(te)
}

fn make_te_inner(tid: &str, n: &str, p: &Props, src: &Compound, x: i64, y: i64, z: i64, o: &Opts, stats: &mut Stats) -> Option<Compound> {
    let mut te = c(vec![("id", Tag::s(tid)), ("x", Tag::Int(x as i32)), ("y", Tag::Int(y as i32)), ("z", Tag::Int(z as i32))]);
    if tid == "Bed" { te.set("color", Tag::Int(color_of(n).map(|c| c as i32).unwrap_or(14))); return Some(te); }
    if let Some(slots) = lk(SLOTS, tid) {
        let slots = if tid == "Cauldron" && target() >= 9 { 5 } else { slots as i64 };
        te.set("Items", Tag::List(if o.items { convert_items(src.get("Items"), slots, stats) } else { vec![] }));
        if let Some(cn) = src.get("CustomName").filter(|t| t.truthy()) { te.set("CustomName", Tag::Str(text_plain(cn))); }
        if tid == "Furnace" { te.set("BurnTime", Tag::Short(0)); te.set("CookTime", Tag::Short(0)); te.set("CookTimeTotal", Tag::Short(200)); }
        if tid == "Cauldron" { te.set("BrewTime", Tag::Int(0)); }
        if tid == "Hopper" { te.set("TransferCooldown", Tag::Int(0)); }
        return Some(te);
    }
    match tid {
        "Sign" => {
            let (msgs, scol): (Vec<Tag>, Option<String>) = if let Some(side) = src.comp("front_text") {
                let mut side = side; let mut msgs = side.list("messages").cloned().unwrap_or_default();
                if !msgs.iter().any(|m| !text_plain(m).trim().is_empty()) {
                    if let Some(b) = src.comp("back_text") { side = b; msgs = side.list("messages").cloned().unwrap_or_default(); }
                }
                (msgs, side.str("color").map(|s| s.to_string()))
            } else {
                ((1..=4).map(|i| src.get(&format!("Text{i}")).cloned().unwrap_or(Tag::s(""))).collect(), src.str("Color").map(|s| s.to_string()))
            };
            for i in 0..4 {
                let m = msgs.get(i).cloned().unwrap_or(Tag::s(""));
                let key = format!("Text{}", i + 1);
                if target() <= 7 { te.set(&key, Tag::Str(text_plain(&m).chars().take(15).collect())); continue; }
                let mut d = serde_json::Map::new();
                d.insert("text".into(), serde_json::Value::String(text_plain(&m)));
                let col = text_color(&m).or_else(|| scol.clone().filter(|s| VALID_COLORS.contains(&s.as_str()) && s != "black"));
                if let Some(cc) = col { d.insert("color".into(), serde_json::Value::String(cc)); }
                te.set(&key, Tag::Str(py_json(&serde_json::Value::Object(d))));
            }
        }
        "Skull" => {
            let base = n.rsplit_once('_').map(|x| x.0).unwrap_or(n).replace("_wall", "");
            let ty = lk(HEADS, &base).unwrap_or(3);
            te.set("SkullType", Tag::Byte(ty as i8));
            te.set("Rot", Tag::Byte(if n.contains("_wall_") { 0 } else { (pi(p, "rotation") & 15) as i8 }));
            if ty == 3 { if let Some(own) = skull_owner(src) { te.set("Owner", Tag::Compound(own)); } }
        }
        "Banner" => {
            te.set("Base", Tag::Int(15 - color_of(n).unwrap_or(0) as i32));
            let mut pats = Vec::new();
            let lst = src.get("Patterns").or_else(|| src.get("patterns"));
            if let Some(Tag::List(l)) = lst {
                for pt in l {
                    let Some(pt) = pt.as_comp() else { continue };
                    let (code, col): (Option<String>, i32) = if let Some(pc) = pt.get("Pattern") {
                        (pc.as_str().map(|s| s.to_string()), 15 - (pt.int_or("Color", 0) as i32 & 15))
                    } else {
                        let pn = pt.str("pattern").unwrap_or("");
                        let code = lks(PATTERNS, pn.rsplit(':').next().unwrap_or(pn)).map(|s| s.to_string());
                        let cn = pt.str("color").unwrap_or("white");
                        (code, 15 - COLORS.iter().position(|x| *x == cn).unwrap_or(0) as i32)
                    };
                    if let Some(code) = code { if PATTERNS.iter().any(|x| x.1 == code) { pats.push(Tag::Compound(c(vec![("Pattern", Tag::Str(code)), ("Color", Tag::Int(col))]))); } }
                }
            }
            te.set("Patterns", Tag::List(pats));
        }
        "FlowerPot" => {
            let (mut item, mut data) = (0, 0);
            if let Some(pl) = n.strip_prefix("potted_") {
                let r = conv(pl, &Vec::new(), &Opts::default()).unwrap_or((38, 0));
                if [37, 38, 6, 81, 39, 40, 32].contains(&r.0) || r == (31, 2) { item = r.0; data = r.1; }
                else if [18, 83, 31].contains(&r.0) { item = 31; data = 2; }
                else { item = 38; data = 0; }
                if item == 6 { data &= 7; }
            }
            te.set("Item", Tag::Int(item)); te.set("Data", Tag::Int(data));
        }
        "Music" => te.set("note", Tag::Byte((pi(p, "note").rem_euclid(25)) as i8)),
        "MobSpawner" => {
            let empty = Compound::new();
            let sd = src.comp("SpawnData").unwrap_or(&empty);
            let ent = match sd.get("entity") { Some(Tag::Compound(e)) => e, Some(_) => &empty, None => sd };
            let eid_tag = ent.get("id").or_else(|| src.get("EntityId"));
            let eid = match eid_tag { Some(Tag::Str(s)) => tail_lower(s), Some(t) => tag_py_str(t).to_lowercase(), None => "pig".into() };
            let old = lks(MOBS, &eid).unwrap_or("Pig");
            te.set("EntityId", Tag::Str(ent_id_for(&eid, old)));
            if target() >= 9 { te.set("SpawnData", Tag::Compound(c(vec![("id", Tag::Str(ent_id_for(&eid, old)))]))); }
            for (k, dv) in [("Delay", 20), ("MinSpawnDelay", 200), ("MaxSpawnDelay", 800), ("SpawnCount", 4), ("MaxNearbyEntities", 6),
                            ("RequiredPlayerRange", 16), ("SpawnRange", 4)] {
                te.set(k, Tag::Short(src.int_or(k, dv) as i16));
            }
        }
        "Control" => {
            te.set("Command", Tag::Str(src.get("Command").map(|t| match t { Tag::Str(s) => s.clone(), o => tag_py_str(o) }).unwrap_or_default()));
            te.set("CustomName", Tag::s("@")); te.set("SuccessCount", Tag::Int(0)); te.set("TrackOutput", Tag::Byte(1));
        }
        "Beacon" => { te.set("Levels", Tag::Int(0)); te.set("Primary", Tag::Int(0)); te.set("Secondary", Tag::Int(0)); }
        "Comparator" => te.set("OutputSignal", Tag::Int(src.int_or("OutputSignal", 0) as i32)),
        "RecordPlayer" => {
            if let (Some(ri), true) = (src.comp("RecordItem"), o.items) {
                if let Some(cv) = convert_item(ri, stats, false) { te.set("RecordItem", Tag::Compound(cv)); }
            }
        }
        "EnchantTable" => { if let Some(cn) = src.get("CustomName").filter(|t| t.truthy()) { te.set("CustomName", Tag::Str(text_plain(cn))); } }
        _ => {}
    }
    Some(te)
}
fn pi(p: &Props, k: &str) -> i32 { mapping::pg(p, k).and_then(|v| v.parse().ok()).unwrap_or(0) }

/// json.dumps z Pythona (spacje po ':' i ',', znaki spoza ASCII jako \uXXXX)
pub fn py_json(v: &serde_json::Value) -> String {
    use serde_json::Value as V;
    match v {
        V::Object(o) => format!("{{{}}}", o.iter().map(|(k, v)| format!("{}: {}", py_json(&V::String(k.clone())), py_json(v))).collect::<Vec<_>>().join(", ")),
        V::Array(a) => format!("[{}]", a.iter().map(py_json).collect::<Vec<_>>().join(", ")),
        V::String(s) => {
            let mut o = String::from("\"");
            for ch in s.chars() {
                match ch {
                    '"' => o += "\\\"", '\\' => o += "\\\\", '\n' => o += "\\n", '\r' => o += "\\r", '\t' => o += "\\t",
                    '\u{8}' => o += "\\b", '\u{c}' => o += "\\f",
                    c if (c as u32) < 0x20 || (c as u32) > 0x7e => {
                        let mut buf = [0u16; 2];
                        for u in c.encode_utf16(&mut buf) { o += &format!("\\u{:04x}", u); }
                    }
                    c => o.push(c),
                }
            }
            o.push('"'); o
        }
        x => x.to_string(),
    }
}

// ---------------------------------------------------------------- byty
fn floats(v: Option<&Tag>, n: usize) -> Vec<Tag> {
    let mut r: Vec<f64> = v.and_then(|t| t.floats()).unwrap_or_default();
    r.truncate(n); while r.len() < n { r.push(0.0); }
    r.into_iter().map(|x| Tag::Float(x as f32)).collect()
}
fn equip(e: &Compound, stats: &mut Stats) -> Vec<Tag> {
    let mut slots: Vec<Option<&Tag>> = vec![None; 5];
    if let Some(hi) = e.list("HandItems") { if let Some(f) = hi.first() { slots[0] = Some(f); } }
    if let Some(ai) = e.list("ArmorItems") { for k in 0..ai.len().min(4) { slots[1 + k] = Some(&ai[k]); } }
    if let Some(eq) = e.comp("equipment") {
        slots = vec![eq.get("mainhand"), eq.get("feet"), eq.get("legs"), eq.get("chest"), eq.get("head")];
    }
    slots.into_iter().map(|s| {
        let cv = match s { Some(Tag::Compound(cm)) if !cm.0.is_empty() => convert_item(cm, stats, false), _ => None };
        Tag::Compound(cv.unwrap_or_default())
    }).collect()
}

pub fn conv_entity(e: &Compound, dx: i64, dy: i64, dz: i64, stats: &mut Stats, dim: i32) -> Option<Compound> {
    let raw_id = e.get("id").or_else(|| e.get("Id"));
    let eid = match raw_id { Some(Tag::Str(s)) => tail_lower(s), Some(t) => tag_py_str(t).to_lowercase(), None => String::new() };
    let mut t: String = if eid.ends_with("_boat") || eid.ends_with("_raft") { "Boat".into() } else {
        match lks(ENTITY_MAP, &eid).or_else(|| lks(MOBS, &eid)) {
            Some(x) => x.into(),
            None => {
                if !["marker", "falling_block", "area_effect_cloud", "lightning_bolt", "fishing_bobber"].contains(&eid.as_str()) {
                    stats.ents_lost += 1; stats.ent_names.insert(eid.clone());
                }
                return None;
            }
        }
    };
    let pos = e.get("Pos").and_then(|p| p.floats())?;
    if pos.len() < 3 { return None; }
    let mut out = c(vec![
        ("id", Tag::Str(t.clone())),
        ("Pos", Tag::List(vec![Tag::Double(pos[0] + dx as f64), Tag::Double(pos[1] + dy as f64), Tag::Double(pos[2] + dz as f64)])),
        ("Motion", Tag::List(vec![Tag::Double(0.0); 3])),
        ("Rotation", Tag::List(floats(e.get("Rotation"), 2))),
        ("FallDistance", Tag::Float(0.0)), ("Fire", Tag::Short(-1)), ("Air", Tag::Short(300)),
        ("OnGround", Tag::Byte(if e.truthy("OnGround") { 1 } else { 0 })), ("Dimension", Tag::Int(dim)),
        ("Invulnerable", Tag::Byte(if e.truthy("Invulnerable") { 1 } else { 0 })), ("PortalCooldown", Tag::Int(0)),
    ]);
    let ul = uuid_longs(e.get("UUID")).or_else(|| if e.has("UUIDMost") { Some((e.int_or("UUIDMost", 0), e.int_or("UUIDLeast", 0))) } else { None });
    if let Some((m, l)) = ul { out.set("UUIDMost", Tag::Long(m)); out.set("UUIDLeast", Tag::Long(l)); }
    let cn = e.get("CustomName").filter(|x| x.truthy());
    if let Some(cnv) = cn {
        out.set("CustomName", Tag::Str(text_plain(cnv)));
        out.set("CustomNameVisible", Tag::Byte(if e.truthy("CustomNameVisible") { 1 } else { 0 }));
    }
    if e.truthy("Silent") { out.set("Silent", Tag::Byte(1)); }
    match t.as_str() {
        "ItemFrame" | "Painting" | "LeashKnot" => {
            let bp = e.get("block_pos").and_then(|b| b.ints()).filter(|v| v.len() == 3);
            let (tx, ty, tz) = match bp {
                Some(v) => (Some(v[0]), Some(v[1]), Some(v[2])),
                None => (e.int("TileX"), e.int("TileY"), e.int("TileZ")),
            };
            let (tx, ty, tz) = match tx {
                Some(x) => (x, ty.unwrap_or(0), tz.unwrap_or(0)),
                None => (pos[0].floor() as i64, pos[1].floor() as i64, pos[2].floor() as i64),
            };
            out.set("TileX", Tag::Int((tx + dx) as i32)); out.set("TileY", Tag::Int((ty + dy) as i32)); out.set("TileZ", Tag::Int((tz + dz) as i32));
            let f = e.get("Facing").or_else(|| e.get("facing")).and_then(|x| x.as_i64()).unwrap_or(0);
            if t == "ItemFrame" {
                let f2 = match f { 2 => 2, 3 => 0, 4 => 1, 5 => 3, _ => -1 };
                if f2 < 0 { stats.ents_lost += 1; stats.ent_names.insert("item_frame (podłoga/sufit)".into()); return None; }
                out.set("Facing", Tag::Byte(f2 as i8));
                if let Some(Tag::Compound(it)) = e.get("Item") {
                    if !it.0.is_empty() { if let Some(cv) = convert_item(it, stats, false) { out.set("Item", Tag::Compound(cv)); } }
                }
                out.set("ItemDropChance", Tag::Float(e.num("ItemDropChance").unwrap_or(1.0) as f32));
                out.set("ItemRotation", Tag::Byte((e.int_or("ItemRotation", 0) & 7) as i8));
            } else if t == "Painting" {
                out.set("Facing", Tag::Byte((f & 3) as i8));
                let mot = e.get("variant").or_else(|| e.get("Motive"));
                let mot = match mot {
                    Some(Tag::Compound(m)) => m.str("asset_id").unwrap_or("kebab").to_string(),
                    Some(Tag::Str(s)) => s.clone(), Some(o) => tag_py_str(o), None => "kebab".into(),
                };
                out.set("Motive", Tag::s(lks(PAINT, &tail_lower(&mot)).unwrap_or("Kebab")));
            }
        }
        "ArmorStand" => {
            out.set("Equipment", Tag::List(equip(e, stats)));
            for k in ["Invisible", "NoBasePlate", "NoGravity", "ShowArms", "Small", "Marker"] {
                if e.has(k) { out.set(k, Tag::Byte(if e.truthy(k) { 1 } else { 0 })); }
            }
            if let Some(v) = e.int("DisabledSlots") { out.set("DisabledSlots", Tag::Int(v as i32)); }
            if let Some(pose) = e.comp("Pose") {
                let mut pc = Compound::new();
                for (k, v) in &pose.0 { if let Tag::List(_) = v { pc.set(k, Tag::List(floats(Some(v), 3))); } }
                out.set("Pose", Tag::Compound(pc));
            }
        }
        "Item" => {
            let cv = e.comp("Item").and_then(|it| convert_item(it, stats, false))?;
            out.set("Item", Tag::Compound(cv)); out.set("Age", Tag::Short(0)); out.set("Health", Tag::Short(5)); out.set("PickupDelay", Tag::Short(10));
        }
        "XPOrb" => { out.set("Value", Tag::Short(e.int_or("Value", 1) as i16)); out.set("Age", Tag::Short(0)); out.set("Health", Tag::Short(5)); }
        x if x.starts_with("Minecart") => {
            if x == "MinecartChest" || x == "MinecartHopper" {
                out.set("Items", Tag::List(convert_items(e.get("Items"), if x == "MinecartChest" { 27 } else { 5 }, stats)));
            }
            if x == "MinecartCommandBlock" { out.set("Command", Tag::Str(e.str("Command").unwrap_or("").to_string())); }
        }
        "Boat" | "EnderCrystal" => {}
        _ => {
            out.set("Equipment", Tag::List(equip(e, stats)));
            out.set("DropChances", Tag::List(vec![Tag::Float(0.085); 5]));
            let hp = e.num("Health").unwrap_or(20.0);
            out.set("HealF", Tag::Float(hp as f32)); out.set("Health", Tag::Short(hp.ceil() as i16));
            out.set("PersistenceRequired", Tag::Byte(if e.truthy("PersistenceRequired") || cn.is_some() { 1 } else { 0 }));
            if e.truthy("NoAI") { out.set("NoAI", Tag::Byte(1)); }
            if let Some(Tag::Byte(_) | Tag::Short(_) | Tag::Int(_) | Tag::Long(_)) = e.get("Age") { out.set("Age", Tag::Int(e.int_or("Age", 0) as i32)); }
            match t.as_str() {
                "Sheep" => { out.set("Color", Tag::Byte((e.int_or("Color", 0) & 15) as i8)); out.set("Sheared", Tag::Byte(if e.truthy("Sheared") { 1 } else { 0 })); }
                "EntityHorse" => {
                    out.set("Type", Tag::Int(lk(HORSE_TYPE, &eid).unwrap_or(0)));
                    out.set("Tame", Tag::Byte(if e.truthy("Tame") { 1 } else { 0 }));
                    let v = match e.get("Variant") { Some(Tag::Byte(_) | Tag::Short(_) | Tag::Int(_) | Tag::Long(_)) => e.int_or("Variant", 0) & 0xFF07, _ => 0 };
                    out.set("Variant", Tag::Int(v as i32));
                    if e.truthy("SaddleItem") { out.set("Saddle", Tag::Byte(1)); }
                }
                "Villager" => {
                    let prof = e.comp("VillagerData").and_then(|v| v.str("profession")).unwrap_or("farmer");
                    out.set("Profession", Tag::Int(lk(PROF, prof.rsplit(':').next().unwrap_or(prof)).unwrap_or(0)));
                }
                "Skeleton" if eid == "wither_skeleton" => out.set("SkeletonType", Tag::Byte(1)),
                "Zombie" => {
                    if eid == "zombie_villager" { out.set("IsVillager", Tag::Byte(1)); }
                    if e.truthy("IsBaby") { out.set("IsBaby", Tag::Byte(1)); }
                }
                "Ozelot" if eid == "cat" || e.truthy("Owner") => out.set("CatType", Tag::Int(1)),
                "Slime" | "LavaSlime" => out.set("Size", Tag::Int(e.int_or("Size", 0) as i32)),
                "Creeper" if e.truthy("powered") => out.set("powered", Tag::Byte(1)),
                "Wolf" if e.truthy("Sitting") => out.set("Sitting", Tag::Byte(1)),
                _ => {}
            }
        }
    }
    // ---- dopasowanie do wersji docelowej
    let l = target();
    if l <= 7 {
        if t == "ArmorStand" { stats.ents_lost += 1; stats.ent_names.insert("armor_stand (1.7.10)".into()); return None; }
        t = match t.as_str() { "Guardian" => "Squid", "Endermite" => "Silverfish", "Rabbit" => "Chicken", x => x }.to_string();
        out.set("id", Tag::Str(t.clone()));
    }
    if l >= 9 {
        if let Some(Tag::List(eq)) = out.remove("Equipment") {
            out.set("HandItems", Tag::List(vec![eq[0].clone(), Tag::Compound(Compound::new())]));
            out.set("ArmorItems", Tag::List(eq[1..5].to_vec()));
            if out.remove("DropChances").is_some() {
                out.set("HandDropChances", Tag::List(vec![Tag::Float(0.085); 2]));
                out.set("ArmorDropChances", Tag::List(vec![Tag::Float(0.085); 4]));
            }
        }
        if let Some(h) = out.remove("HealF") { out.set("Health", h); }
        if t == "Boat" { out.set("Type", Tag::s(["oak", "spruce", "birch", "jungle", "acacia", "dark_oak"][wood_of(&eid).unwrap_or(0) as usize])); }
    }
    let mut name_eid = eid.clone();
    if l >= 11 {
        if out.int("SkeletonType") == Some(1) { name_eid = "wither_skeleton".into(); }
        if out.truthy("IsVillager") { name_eid = "zombie_villager".into(); }
        if t == "EntityHorse" && !NATIVE_111.contains(&eid.as_str()) { name_eid = "horse".into(); }
    }
    out.set("id", Tag::Str(ent_id_for(&name_eid, &t)));
    stats.ents += 1;
    Some(out)
}
