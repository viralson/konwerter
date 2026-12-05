//! Konwersja całego świata 1.13+ -> 1.7.10–1.12 (Anvil ze starymi ID), równolegle na wszystkich rdzeniach.
use crate::data::*;
use crate::legacy::{self, conv_entity, convert_item, convert_items, make_te, te_id, gen_always, uuid_longs, Stats};
use crate::mapping::{self, convert_block, parse_state, short_name, target, Opts};
use crate::nbt::{self, c, Compound, Tag};
use crate::schem::ConvErr;
use rayon::prelude::*;
use std::collections::{BTreeSet, HashMap};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Instant;

pub const DIM_NAMES: [(i32, &str); 3] = [(0, "Overworld"), (-1, "Nether"), (1, "End")];
pub fn dim_name(d: i32) -> &'static str { DIM_NAMES.iter().find(|x| x.0 == d).map(|x| x.1).unwrap_or("?") }
fn dim_rel(d: i32) -> &'static str { match d { -1 => "DIM-1", 1 => "DIM1", _ => "" } }

// ---------------------------------------------------------------- statystyki
#[derive(Default, Clone, Debug)]
pub struct WStats {
    pub s: Stats, pub chunks: u64, pub blocks: u64, pub cut: u64, pub te_cut: u64, pub tes: u64,
    pub unknown: BTreeSet<String>, pub errors: u64, pub err_msgs: Vec<String>, pub big: u64,
    pub spawn: Option<(i64, i64, i64, i64)>,
    pub time: f64, pub players: u64, pub maps: u64, pub shifts: Vec<(i32, i64)>, pub regions: usize,
}
impl WStats {
    fn merge(&mut self, r: &WStats) {
        self.s.merge(&r.s);
        self.chunks += r.chunks; self.blocks += r.blocks; self.cut += r.cut; self.te_cut += r.te_cut; self.tes += r.tes;
        self.errors += r.errors; self.big += r.big;
        self.unknown.extend(r.unknown.iter().cloned());
        if let Some(sp) = r.spawn { if self.spawn.map(|x| sp.0 < x.0).unwrap_or(true) { self.spawn = Some(sp); } }
        for m in &r.err_msgs { if self.err_msgs.len() < 20 { self.err_msgs.push(m.clone()); } }
    }
}

// ---------------------------------------------------------------- regiony
fn region_xz(path: &Path) -> (i64, i64) {
    let n = path.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default();
    let parts: Vec<&str> = n.split('.').collect();
    if parts.len() == 4 && parts[0] == "r" && parts[3] == "mca" {
        if let (Ok(x), Ok(z)) = (parts[1].parse(), parts[2].parse()) { return (x, z); }
    }
    (0, 0)
}
pub fn read_region(path: &Path, errs: &mut Vec<String>) -> Vec<(usize, Vec<u8>)> {
    let mut out = Vec::new();
    let Ok(data) = std::fs::read(path) else { return out };
    if data.len() < 8192 { return out; }
    let (rx, rz) = region_xz(path);
    let fname = path.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default();
    for i in 0..1024 {
        let off = ((data[i * 4] as usize) << 16) | ((data[i * 4 + 1] as usize) << 8) | data[i * 4 + 2] as usize;
        let cnt = data[i * 4 + 3];
        if off < 2 || cnt == 0 { continue; }
        let p = off * 4096;
        if p + 5 > data.len() { continue; }
        let ln = u32::from_be_bytes([data[p], data[p + 1], data[p + 2], data[p + 3]]) as usize;
        let mut ct = data[p + 4];
        let end = (p + 4 + ln).min(data.len());
        let mut raw = data[(p + 5).min(end)..end].to_vec();
        let res: Result<Vec<u8>, String> = (|| {
            if ct & 128 != 0 {
                let ext = path.parent().unwrap_or(Path::new(".")).join(format!("c.{}.{}.mcc", rx * 32 + (i % 32) as i64, rz * 32 + (i / 32) as i64));
                raw = std::fs::read(&ext).map_err(|e| e.to_string())?; ct &= 127;
            }
            let mut o = Vec::new();
            match ct {
                2 => { flate2::read::ZlibDecoder::new(&raw[..]).read_to_end(&mut o).map_err(|e| e.to_string())?; Ok(o) }
                1 => { flate2::read::GzDecoder::new(&raw[..]).read_to_end(&mut o).map_err(|e| e.to_string())?; Ok(o) }
                3 => Ok(raw.clone()),
                x => Err(format!("kompresja {x}")),
            }
        })();
        match res { Ok(v) => out.push((i, v)), Err(e) => errs.push(format!("chunk {i} w {fname}: {e}")) }
    }
    out
}
fn write_region(path: &Path, chunks: &[(usize, Vec<u8>)]) -> u64 {
    use std::io::Write;
    if chunks.is_empty() { return 0; }
    let mut header = vec![0u8; 8192]; let mut body = Vec::new(); let mut sector = 2usize; let mut skipped = 0;
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs() as u32).unwrap_or(0);
    let mut sorted: Vec<&(usize, Vec<u8>)> = chunks.iter().collect(); sorted.sort_by_key(|x| x.0);
    for (i, raw) in sorted {
        let mut e = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::new(6));
        let _ = e.write_all(raw); let comp = e.finish().unwrap_or_default();
        let mut payload = Vec::with_capacity(comp.len() + 5);
        payload.extend_from_slice(&((comp.len() + 1) as u32).to_be_bytes()); payload.push(2); payload.extend_from_slice(&comp);
        let n = (payload.len() + 4095) / 4096;
        if n > 255 { skipped += 1; continue; }
        header[i * 4..i * 4 + 4].copy_from_slice(&(((sector << 8) | n) as u32).to_be_bytes());
        header[4096 + i * 4..4100 + i * 4].copy_from_slice(&now.to_be_bytes());
        body.extend_from_slice(&payload); body.resize(body.len() + n * 4096 - payload.len(), 0); sector += n;
    }
    let mut f = Vec::with_capacity(header.len() + body.len()); f.extend_from_slice(&header); f.extend_from_slice(&body);
    let _ = std::fs::write(path, f);
    skipped
}

// ---------------------------------------------------------------- pomocnicze
fn unpack(longs: &[i64], n_pal: usize, count: usize, spanning: bool) -> Vec<u32> {
    let nl = longs.len();
    let mut vals = vec![0u32; count];
    if nl == 0 || n_pal == 0 { return vals; }
    if spanning {
        let bits = (nl * 64 / count).max(1);
        let mask = if bits >= 64 { u64::MAX } else { (1u64 << bits) - 1 };
        for (i, v) in vals.iter_mut().enumerate() {
            let bit = i * bits; let li = bit / 64; let off = bit % 64;
            if li >= nl { break; }
            let mut x = (longs[li] as u64) >> off;
            if off + bits > 64 && li + 1 < nl { x |= (longs[li + 1] as u64) << (64 - off); }
            *v = (x & mask) as u32;
        }
    } else {
        let vpl = (count + nl - 1) / nl; let bits = 64 / vpl;
        let mask = if bits >= 64 { u64::MAX } else { (1u64 << bits) - 1 };
        let mut i = 0;
        'o: for &l in longs {
            let l = l as u64;
            for j in 0..vpl {
                if i >= count { break 'o; }
                vals[i] = ((l >> (j * bits)) & mask) as u32; i += 1;
            }
        }
    }
    let mx = (n_pal - 1) as u32;
    for v in vals.iter_mut() { if *v > mx { *v = mx; } }
    vals
}
fn nib(a: &[u8]) -> Vec<u8> { a.chunks(2).map(|p| (p[0] & 15) | ((p.get(1).copied().unwrap_or(0) & 15) << 4)).collect() }
fn pstate(e: &Tag) -> String {
    let Some(e) = e.as_comp() else { return "minecraft:air".into() };
    let nm = e.str("Name").unwrap_or("minecraft:air").to_string();
    if let Some(pr) = e.comp("Properties") {
        if !pr.0.is_empty() {
            let mut keys: Vec<&(String, Tag)> = pr.0.iter().collect(); keys.sort_by(|a, b| a.0.cmp(&b.0));
            let s: Vec<String> = keys.iter().map(|(k, v)| format!("{}={}", k, v.as_str().map(|s| s.to_string()).unwrap_or_else(|| format!("{:?}", v)))).collect();
            return format!("{}[{}]", nm, s.join(","));
        }
    }
    nm
}
fn opaque() -> &'static [bool; 256] {
    static O: std::sync::OnceLock<[bool; 256]> = std::sync::OnceLock::new();
    O.get_or_init(|| { let mut o = [true; 256]; for &t in TRANSP_IDS { o[t as usize] = false; } o })
}
fn biome18(name: &str) -> u8 { BIOME18.iter().find(|x| x.0 == name).map(|x| x.1).unwrap_or(1) }

fn biomes(lvl: &Compound, secs: &[Tag], sshift: i64) -> Vec<u8> {
    let cell = |i: usize| { let (z, x) = (i / 16, i % 16); (z >> 2) * 4 + (x >> 2) };
    let want = 4 - sshift;
    let mut best: Option<(i64, &Compound)> = None;
    for s in secs {
        let Some(s) = s.as_comp() else { continue };
        if let Some(b) = s.comp("biomes") {
            if b.list("palette").map(|p| !p.is_empty()).unwrap_or(false) {
                let y = s.int_or("Y", 0);
                if best.map(|bb| (y - want).abs() < (bb.0 - want).abs()).unwrap_or(true) { best = Some((y, b)); }
            }
        }
    }
    if let Some((_, b)) = best {
        let pal = b.list("palette").unwrap();
        let lut: Vec<u8> = pal.iter().map(|p| biome18(&p.as_str().map(|s| s.rsplit(':').next().unwrap_or(s).to_string()).unwrap_or_default())).collect();
        let v = match b.get("data") { Some(Tag::LongArray(d)) if pal.len() > 1 && !d.is_empty() => unpack(d, pal.len(), 64, false), _ => vec![0; 64] };
        return (0..256).map(|i| lut[v[cell(i)] as usize]).collect();
    }
    match lvl.get("Biomes") {
        Some(t @ (Tag::IntArray(_) | Tag::List(_))) => {
            let arr: Vec<i64> = t.ints().unwrap_or_default();
            if arr.len() == 256 { return arr.iter().map(|&x| NUM_LUT[(x & 255) as usize]).collect(); }
            if arr.len() >= 1024 { return (0..256).map(|i| NUM_LUT[(arr[256 + cell(i)] & 255) as usize]).collect(); }
        }
        Some(Tag::ByteArray(b)) if b.len() == 256 => return b.iter().map(|&x| NUM_LUT[x as usize]).collect(),
        _ => {}
    }
    vec![1u8; 256]
}

#[derive(Clone)]
struct CState { bid: u8, m: u8, flag: char, gen: bool, air: bool }
thread_local! { static CACHE: std::cell::RefCell<HashMap<String, CState>> = std::cell::RefCell::new(HashMap::new()); }
fn conv_state(s: &str, o: &Opts) -> CState {
    CACHE.with(|cc| {
        if let Some(x) = cc.borrow().get(s) { return x.clone(); }
        let (bid, m, flag) = convert_block(s, o);
        let gen = te_id(bid).map(gen_always).unwrap_or(false);
        let air = mapping::is_air_name(s.split('[').next().unwrap_or(""));
        let st = CState { bid, m, flag, gen, air };
        cc.borrow_mut().insert(s.to_string(), st.clone()); st
    })
}
pub fn clear_cache() { CACHE.with(|c| c.borrow_mut().clear()); }

const FULL_STATUS: [&str; 9] = ["full", "postprocessed", "fullchunk", "spawn", "heightmaps", "light", "features", "mobs_spawned", "initialize_light"];

fn convert_chunk(raw: &[u8], shift: i64, dim: i32, st: &mut WStats, ext: &[Tag], bedrock: bool, o: &Opts) -> Result<Option<Vec<u8>>, String> {
    let root = nbt::read_root(raw).map_err(|_| "NBT".to_string())?;
    let dv = root.int_or("DataVersion", 0);
    let lvl = root.comp("Level").unwrap_or(&root);
    let (cx, cz) = match (lvl.int("xPos"), lvl.int("zPos")) {
        (Some(x), Some(z)) => (x, z),
        _ => match root.get("Position").and_then(|p| p.ints()) { Some(p) if p.len() == 2 => (p[0], p[1]), _ => return Ok(None) },
    };
    let status_t = lvl.get("Status").or_else(|| root.get("Status"));
    let status = match status_t { Some(Tag::Str(s)) => s.rsplit(':').next().unwrap_or(s).to_string(), Some(_) => String::new(), None => "full".into() };
    let full = FULL_STATUS.iter().any(|s| status.contains(s));
    let secs: Vec<Tag> = root.list("sections").or_else(|| lvl.list("Sections")).cloned().unwrap_or_default();
    let spanning = dv < 2527;
    let sshift = shift.div_euclid(16);
    let mut ids_all = vec![[0u8; 4096]; 16]; let mut met_all = vec![[0u8; 4096]; 16];
    let mut present = [false; 16];
    let mut bl: Vec<Option<Vec<u8>>> = vec![None; 16]; let mut sl: Vec<Option<Vec<u8>>> = vec![None; 16];
    let mut info: Vec<(usize, Vec<u32>, Vec<String>, Vec<CState>)> = Vec::new();
    let mut cut_here = 0u64;
    for s in &secs {
        let Some(s) = s.as_comp() else { continue };
        let Some(y) = s.int("Y") else { continue };
        let ny = y + sshift;
        let (pal, data) = match s.comp("block_states") {
            Some(bs) => (bs.list("palette"), bs.get("data")),
            None => (s.list("Palette"), s.get("BlockStates")),
        };
        let Some(pal) = pal.filter(|p| !p.is_empty()) else { continue };
        let states: Vec<String> = pal.iter().map(pstate).collect();
        let conv: Vec<CState> = states.iter().map(|x| conv_state(x, o)).collect();
        let vals = match data { Some(Tag::LongArray(d)) if pal.len() > 1 && !d.is_empty() => unpack(d, pal.len(), 4096, spanning), _ => vec![0u32; 4096] };
        let all_air = conv.iter().all(|c| c.air);
        if !(0..16).contains(&ny) {
            if !all_air { let n = vals.iter().filter(|&&v| !conv[v as usize].air).count() as u64; st.cut += n; cut_here += n; }
            continue;
        }
        if all_air && !matches!(s.get("SkyLight"), Some(Tag::ByteArray(_))) { continue; }
        let ny = ny as usize;
        for (k, &v) in vals.iter().enumerate() { let cs = &conv[v as usize]; ids_all[ny][k] = cs.bid; met_all[ny][k] = cs.m; }
        present[ny] = true;
        for (cs, sn) in conv.iter().zip(states.iter()) { if cs.flag == '?' { st.unknown.insert(sn.split('[').next().unwrap_or("").to_string()); } }
        if let Some(Tag::ByteArray(b)) = s.get("BlockLight") { if b.len() == 2048 { bl[ny] = Some(b.clone()); } }
        if let Some(Tag::ByteArray(b)) = s.get("SkyLight") { if b.len() == 2048 { sl[ny] = Some(b.clone()); } }
        info.push((ny, vals, states, conv));
    }
    if !present.iter().any(|&x| x) && !full { return Ok(None); }
    if bedrock && cut_here > 0 && present[0] { for k in 0..256 { ids_all[0][k] = 7; met_all[0][k] = 0; } }
    st.chunks += 1;
    st.blocks += ids_all.iter().map(|s| s.iter().filter(|&&b| b != 0).count() as u64).sum::<u64>();
    // mapa wysokości
    let op = opaque();
    let mut hmap = [0i32; 256];
    for zx in 0..256 {
        for yy in (0..256).rev() {
            if op[ids_all[yy >> 4][((yy & 15) << 8) | zx] as usize] { hmap[zx] = yy as i32 + 1; break; }
        }
    }
    let mx = *hmap.iter().max().unwrap_or(&0);
    if mx > 0 {
        let dd = cx * cx + cz * cz;
        if st.spawn.map(|sp| dd < sp.0).unwrap_or(true) {
            let hi = hmap.iter().position(|&h| h == mx).unwrap_or(0);
            st.spawn = Some((dd, cx * 16 + (hi & 15) as i64, hmap[hi] as i64, cz * 16 + (hi >> 4) as i64));
        }
    }
    let mut sections = Vec::new(); let mut lightok = true;
    for ny in 0..16 {
        if !present[ny] || !ids_all[ny].iter().any(|&b| b != 0) { continue; }
        let b1 = bl[ny].clone().unwrap_or_else(|| vec![0; 2048]);
        let s1 = if dim != 0 { vec![0; 2048] } else if let Some(s) = &sl[ny] { s.clone() } else {
            lightok = false;
            let mut sky = vec![0u8; 4096];
            for ly in 0..16 { for zx in 0..256 { if (ny * 16 + ly) as i32 >= hmap[zx] { sky[(ly << 8) | zx] = 15; } } }
            nib(&sky)
        };
        if bl[ny].is_none() { lightok = false; }
        sections.push(Tag::Compound(c(vec![("Y", Tag::Byte(ny as i8)), ("Blocks", Tag::ByteArray(ids_all[ny].to_vec())),
            ("Data", Tag::ByteArray(nib(&met_all[ny]))), ("BlockLight", Tag::ByteArray(b1)), ("SkyLight", Tag::ByteArray(s1))])));
    }
    // tile entities
    let mut tes = Vec::new(); let mut done = std::collections::HashSet::new();
    let src_tes: Vec<Tag> = root.list("block_entities").or_else(|| lvl.list("TileEntities")).cloned().unwrap_or_default();
    for te in &src_tes {
        let Some(te) = te.as_comp() else { continue };
        let (Some(x), Some(y0), Some(z)) = (te.int("x"), te.int("y"), te.int("z")) else { continue };
        let y = y0 + shift;
        if !(0..256).contains(&y) { st.te_cut += 1; continue; }
        let sy = (y >> 4) as usize;
        let Some(inf) = info.iter().find(|i| i.0 == sy) else { continue };
        let idx = (((y & 15) << 8) | ((z & 15) << 4) | (x & 15)) as usize;
        let v = inf.1[idx] as usize;
        let (nm, pr) = parse_state(&inf.2[v]);
        if let Some(t) = make_te(ids_all[sy][idx], short_name(&nm), &pr, Some(te), x, y, z, o, &mut st.s) {
            tes.push(Tag::Compound(t)); done.insert((sy, idx)); st.tes += 1;
        }
    }
    for (sy, vals, states, conv) in &info {
        if !conv.iter().any(|c| c.gen) { continue; }
        for (idx, &v) in vals.iter().enumerate() {
            if !conv[v as usize].gen || done.contains(&(*sy, idx)) { continue; }
            let (nm, pr) = parse_state(&states[v as usize]);
            let x = cx * 16 + (idx & 15) as i64; let z = cz * 16 + ((idx >> 4) & 15) as i64; let y = (*sy * 16 + (idx >> 8)) as i64;
            if let Some(t) = make_te(ids_all[*sy][idx], short_name(&nm), &pr, None, x, y, z, o, &mut st.s) { tes.push(Tag::Compound(t)); st.tes += 1; }
        }
    }
    // byty
    let mut ents = Vec::new();
    let chunk_ents = lvl.list("Entities").cloned().unwrap_or_default();
    for e in chunk_ents.iter().chain(ext.iter()) {
        let Some(e) = e.as_comp() else { st.s.ents_lost += 1; continue };
        if let Some(Tag::List(p)) = e.get("Pos") {
            if let Some(py) = p.get(1).and_then(|t| t.as_f64()) {
                if !(0.0..256.0).contains(&(py + shift as f64)) { st.s.ents_lost += 1; st.s.ent_names.insert("poza wysokością".into()); continue; }
            }
        }
        if let Some(cv) = conv_entity(e, 0, shift, 0, &mut st.s, dim) { ents.push(Tag::Compound(cv)); }
    }
    let level = c(vec![
        ("xPos", Tag::Int(cx as i32)), ("zPos", Tag::Int(cz as i32)), ("LastUpdate", Tag::Long(0)),
        ("LightPopulated", Tag::Byte(lightok as i8)), ("TerrainPopulated", Tag::Byte(full as i8)), ("V", Tag::Byte(1)),
        ("InhabitedTime", Tag::Long(lvl.int_or("InhabitedTime", 0))),
        ("Biomes", Tag::ByteArray(biomes(lvl, &secs, sshift))), ("HeightMap", Tag::IntArray(hmap.to_vec())),
        ("Sections", Tag::List(sections)), ("Entities", Tag::List(ents)), ("TileEntities", Tag::List(tes)),
    ]);
    let mut root_out = c(vec![("Level", Tag::Compound(level))]);
    if target() >= 9 { root_out.set("DataVersion", Tag::Int(mapping::dataver(target()))); }
    Ok(Some(nbt::write_root_ref("", &root_out)))
}

#[derive(Clone)]
struct Task { src: PathBuf, ents: Option<PathBuf>, dst: PathBuf, shift: i64, dim: i32, bedrock: bool, weight: u64 }

fn convert_region(t: &Task, o: &Opts, cancel: &AtomicBool) -> WStats {
    let mut st = WStats::default();
    let mut errs = Vec::new();
    let chunks = read_region(&t.src, &mut errs);
    let ents: HashMap<usize, Vec<u8>> = match &t.ents { Some(p) => read_region(p, &mut errs).into_iter().collect(), None => HashMap::new() };
    st.errors += errs.len() as u64;
    let mut out = Vec::new();
    let fname = t.src.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default();
    for (i, raw) in chunks {
        if cancel.load(Ordering::Relaxed) { break; }
        let ext: Vec<Tag> = ents.get(&i).and_then(|r| nbt::read_root(r).ok()).and_then(|r| r.list("Entities").cloned()).unwrap_or_default();
        let res = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let mut local = WStats::default();
            let r = convert_chunk(&raw, t.shift, t.dim, &mut local, &ext, t.bedrock, o);
            (r, local)
        }));
        match res {
            Ok((Ok(r), local)) => { st.merge(&local); if let Some(r) = r { out.push((i, r)); } }
            Ok((Err(e), _)) => { st.errors += 1; if errs.len() < 5 { errs.push(format!("{fname} chunk {i}: {e}")); } }
            Err(_) => { st.errors += 1; if errs.len() < 5 { errs.push(format!("{fname} chunk {i}: panic")); } }
        }
    }
    st.big = write_region(&t.dst, &out);
    errs.truncate(5); st.err_msgs = errs;
    st
}

fn scan_region(path: &Path) -> (Option<i64>, Option<i64>, i64) {
    let (mut lo, mut hi, mut dv): (Option<i64>, Option<i64>, i64) = (None, None, 0);
    let mut errs = Vec::new();
    for (_, raw) in read_region(path, &mut errs) {
        let Ok(root) = nbt::read_root(&raw) else { continue };
        dv = dv.max(root.int_or("DataVersion", 0));
        let lvl = root.comp("Level").unwrap_or(&root);
        let secs = root.list("sections").or_else(|| lvl.list("Sections"));
        for s in secs.into_iter().flatten() {
            let Some(s) = s.as_comp() else { continue };
            let Some(y) = s.int("Y") else { continue };
            let pal = match s.comp("block_states") { Some(bs) => bs.list("palette"), None => s.list("Palette") };
            let Some(pal) = pal.filter(|p| !p.is_empty()) else { continue };
            if pal.iter().all(|p| mapping::is_air_name(pstate(p).split('[').next().unwrap_or(""))) { continue; }
            lo = Some(lo.map_or(y, |l| l.min(y))); hi = Some(hi.map_or(y, |h| h.max(y)));
        }
    }
    (lo, hi, dv)
}
fn pick_shift(lo: Option<i64>, hi: Option<i64>, dv: i64) -> i64 {
    match (lo, hi) {
        (Some(lo), Some(hi)) if dv >= 2800 && lo < 0 => if hi - lo + 1 <= 16 { -lo * 16 } else { 0 },
        _ => 0,
    }
}

// ---------------------------------------------------------------- level.dat, gracze, mapy
fn dimnum(v: Option<&Tag>) -> i32 {
    match v {
        Some(Tag::Str(s)) => if s.contains("nether") { -1 } else if s.contains("end") { 1 } else { 0 },
        Some(t) => match t.as_i64() { Some(x) if (-1..=1).contains(&x) => x as i32, _ => 0 },
        None => 0,
    }
}
fn flat_options(gs: Option<&Compound>) -> String {
    let layers = gs.and_then(|g| g.list("layers")).filter(|l| !l.is_empty());
    let Some(layers) = layers else { return "3;minecraft:bedrock,2*minecraft:dirt,minecraft:grass;1;".into() };
    let mut parts = Vec::new();
    for l in layers {
        let Some(l) = l.as_comp() else { continue };
        let (bid, m, _) = convert_block(l.str("block").unwrap_or("minecraft:stone"), &Opts::default());
        let h = l.int_or("height", 1);
        let s = format!("{}{}", bid, if m != 0 { format!(":{m}") } else { String::new() });
        parts.push(format!("{}{}", if h > 1 { format!("{h}*") } else { String::new() }, s));
    }
    let biome = gs.and_then(|g| g.str("biome")).unwrap_or("plains");
    let joined = if parts.is_empty() { "7".to_string() } else { parts.join(",") };
    format!("3;{};{};", joined, biome18(biome.rsplit(':').next().unwrap_or(biome)))
}
fn convert_player(p: &Compound, shifts: &[(i32, i64)], st: &mut WStats) -> Compound {
    let dim = dimnum(p.get("Dimension"));
    let sh = shifts.iter().find(|x| x.0 == dim).map(|x| x.1).unwrap_or(0);
    let pos = p.get("Pos").and_then(|t| t.floats()).filter(|v| v.len() >= 3).unwrap_or(vec![0.0, 64.0, 0.0]);
    let y = (pos[1] + sh as f64).clamp(1.0, 255.0);
    let rot = { let mut r = p.get("Rotation").and_then(|t| t.floats()).unwrap_or_default(); r.truncate(2); while r.len() < 2 { r.push(0.0); } r };
    let mut out = c(vec![
        ("Pos", Tag::List(vec![Tag::Double(pos[0]), Tag::Double(y), Tag::Double(pos[2])])), ("Motion", Tag::List(vec![Tag::Double(0.0); 3])),
        ("Rotation", Tag::List(rot.into_iter().map(|x| Tag::Float(x as f32)).collect())), ("FallDistance", Tag::Float(0.0)),
        ("Fire", Tag::Short(-20)), ("Air", Tag::Short(300)), ("OnGround", Tag::Byte(1)), ("Dimension", Tag::Int(dim)),
        ("Invulnerable", Tag::Byte(0)), ("PortalCooldown", Tag::Int(0)),
    ]);
    if let Some((m, l)) = uuid_longs(p.get("UUID")) { out.set("UUIDMost", Tag::Long(m)); out.set("UUIDLeast", Tag::Long(l)); }
    let off_ok = target() >= 9;
    let ok_slot = |s: i64| (0..=35).contains(&s) || (100..=103).contains(&s) || (off_ok && s == -106);
    let (mut inv, mut used, mut extra): (Vec<Compound>, std::collections::HashSet<i64>, Vec<Compound>) = (vec![], Default::default(), vec![]);
    if let Some(l) = p.list("Inventory") {
        for it in l {
            let Some(it) = it.as_comp() else { continue };
            let Some(cv) = convert_item(it, &mut st.s, true) else { continue };
            let s = cv.int_or("Slot", 0);
            if ok_slot(s) && !used.contains(&s) { used.insert(s); inv.push(cv); } else { extra.push(cv); }
        }
    }
    if let Some(eq) = p.comp("equipment") {
        for (key, slot) in [("feet", 100), ("legs", 101), ("chest", 102), ("head", 103), ("offhand", if off_ok { -106 } else { -1 })] {
            if let Some(Tag::Compound(it)) = eq.get(key) {
                if let Some(mut cv) = convert_item(it, &mut st.s, false) {
                    if used.contains(&slot) || slot == -1 { extra.push(cv); } else { cv.set("Slot", Tag::Byte(slot as i8)); inv.push(cv); used.insert(slot); }
                }
            }
        }
    }
    for mut cv in extra {
        match (0..36).find(|s| !used.contains(s)) {
            Some(free) => { cv.set("Slot", Tag::Byte(free as i8)); inv.push(cv); used.insert(free); }
            None => st.s.items_lost += 1,
        }
    }
    out.set("Inventory", Tag::List(inv.into_iter().map(Tag::Compound).collect()));
    out.set("EnderItems", Tag::List(convert_items(p.get("EnderItems"), 27, &mut st.s)));
    let ni = |k: &str, d: i64| p.int_or(k, d) as i32;
    let nf = |k: &str, d: f64| p.num(k).unwrap_or(d) as f32;
    for (k, v) in [("SelectedItemSlot", Tag::Int(ni("SelectedItemSlot", 0))), ("playerGameType", Tag::Int(ni("playerGameType", 0))),
                   ("foodLevel", Tag::Int(ni("foodLevel", 20))), ("foodSaturationLevel", Tag::Float(nf("foodSaturationLevel", 5.0))),
                   ("foodExhaustionLevel", Tag::Float(nf("foodExhaustionLevel", 0.0))), ("foodTickTimer", Tag::Int(ni("foodTickTimer", 0))),
                   ("XpLevel", Tag::Int(ni("XpLevel", 0))), ("XpP", Tag::Float(nf("XpP", 0.0))), ("XpTotal", Tag::Int(ni("XpTotal", 0))),
                   ("XpSeed", Tag::Int(ni("XpSeed", 0))), ("Score", Tag::Int(ni("Score", 0))), ("Sleeping", Tag::Byte(0)), ("SleepTimer", Tag::Short(0))] {
        out.set(k, v);
    }
    let hp = p.num("Health").unwrap_or(20.0);
    out.set("HealF", Tag::Float(hp as f32)); out.set("Health", Tag::Short(hp.ceil() as i16));
    let empty = Compound::new(); let ab = p.comp("abilities").unwrap_or(&empty);
    let b = |k: &str, d: bool| Tag::Byte(ab.get(k).map(|t| t.truthy()).unwrap_or(d) as i8);
    out.set("abilities", Tag::Compound(c(vec![("flying", b("flying", false)), ("instabuild", b("instabuild", false)),
        ("invulnerable", b("invulnerable", false)), ("mayBuild", b("mayBuild", true)), ("mayfly", b("mayfly", false)),
        ("flySpeed", Tag::Float(ab.num("flySpeed").unwrap_or(0.05) as f32)), ("walkSpeed", Tag::Float(ab.num("walkSpeed").unwrap_or(0.1) as f32))])));
    if p.has("SpawnX") && dimnum(p.get("SpawnDimension")) == 0 {
        let s0 = shifts.iter().find(|x| x.0 == 0).map(|x| x.1).unwrap_or(0);
        out.set("SpawnX", Tag::Int(p.int_or("SpawnX", 0) as i32));
        out.set("SpawnY", Tag::Int((p.int_or("SpawnY", 64) + s0).clamp(1, 255) as i32));
        out.set("SpawnZ", Tag::Int(p.int_or("SpawnZ", 0) as i32));
        out.set("SpawnForced", Tag::Byte(p.truthy("SpawnForced") as i8));
    }
    out
}
fn version_tags(out: &mut Compound) {
    if target() >= 9 {
        let dv = mapping::dataver(target());
        out.set("DataVersion", Tag::Int(dv));
        out.set("Version", Tag::Compound(c(vec![("Id", Tag::Int(dv)), ("Name", Tag::s(mapping::vername(target()))), ("Snapshot", Tag::Byte(0))])));
    }
}
fn now_ms() -> i64 { std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_millis() as i64).unwrap_or(0) }

fn convert_level(src: &Path, dst: &Path, shifts: &[(i32, i64)], st: &mut WStats) -> Result<(), String> {
    let root = nbt::read_file(src).map_err(|_| "NBT".to_string())?;
    let d = root.comp("Data").cloned().unwrap_or(root);
    let empty = Compound::new();
    let wgs = d.comp("WorldGenSettings").unwrap_or(&empty);
    let seed = d.int("RandomSeed").or_else(|| wgs.int("seed")).unwrap_or(0);
    let ov = wgs.comp("dimensions").and_then(|x| x.comp("minecraft:overworld")).and_then(|x| x.comp("generator"));
    let gtype = ov.and_then(|o| o.str("type")).unwrap_or("").to_string();
    let gname = d.str("generatorName").unwrap_or("").to_lowercase();
    let settings_s = ov.and_then(|o| o.get("settings")).map(|t| match t { Tag::Str(s) => s.clone(), o => format!("{o:?}") }).unwrap_or_default();
    let (mut gen, mut gopt) = ("default".to_string(), String::new());
    if gtype.contains("flat") || gname == "flat" {
        gen = "flat".into(); gopt = flat_options(ov.and_then(|o| o.comp("settings")));
        if gname == "flat" { if let Some(go) = d.str("generatorOptions") { if go.starts_with("2;") || go.starts_with("3;") { gopt = go.to_string(); } } }
    } else if settings_s.contains("amplified") || gname == "amplified" { gen = "amplified".into(); }
    else if settings_s.contains("large_biomes") || gname == "largebiomes" || gname == "large_biomes" { gen = "largeBiomes".into(); }
    else if gname == "debug_all_block_states" || gtype.contains("debug") { gen = "flat".into(); gopt = "3;7;1;".into(); }
    let (sx, sy, sz) = match d.comp("spawn").and_then(|s| s.get("pos")).and_then(|p| p.ints()).filter(|v| v.len() >= 3) {
        Some(v) => (v[0], v[1], v[2]),
        None => (d.int_or("SpawnX", 0), d.int_or("SpawnY", 64), d.int_or("SpawnZ", 0)),
    };
    let mut gr = Compound::new();
    if let Some(src_gr) = d.comp("GameRules") {
        for k in GAMERULES18 {
            if let Some(v) = src_gr.get(k) {
                let s = match v { Tag::Str(s) => s.clone(), Tag::Byte(b) => if *b != 0 { "true".into() } else { "false".into() }, o => o.as_i64().map(|x| x.to_string()).unwrap_or_default() };
                gr.set(k, Tag::Str(s));
            }
        }
    }
    let diff = match d.get("Difficulty").and_then(|t| t.as_i64()) {
        Some(x) => x,
        None => match d.comp("difficulty_settings").and_then(|x| x.str("difficulty")) { Some("peaceful") => 0, Some("easy") => 1, Some("hard") => 3, _ => 2 },
    };
    let s0 = shifts.iter().find(|x| x.0 == 0).map(|x| x.1).unwrap_or(0);
    let mapf = wgs.get("generate_features").or_else(|| d.get("MapFeatures")).map(|t| t.truthy()).unwrap_or(true);
    let lname = d.str("LevelName").unwrap_or("World").to_string();
    let mut out = c(vec![
        ("version", Tag::Int(19133)), ("initialized", Tag::Byte(1)),
        ("LevelName", Tag::Str(format!("{} ({})", lname, mapping::target_short(target())))),
        ("generatorName", Tag::Str(gen.clone())), ("generatorVersion", Tag::Int(if gen == "default" { 1 } else { 0 })),
        ("generatorOptions", Tag::Str(gopt)), ("RandomSeed", Tag::Long(seed)), ("MapFeatures", Tag::Byte(mapf as i8)),
        ("LastPlayed", Tag::Long(now_ms())), ("SizeOnDisk", Tag::Long(0)),
        ("allowCommands", Tag::Byte(d.truthy("allowCommands") as i8)), ("hardcore", Tag::Byte(d.truthy("hardcore") as i8)),
        ("GameType", Tag::Int(d.int_or("GameType", 0) as i32)), ("Difficulty", Tag::Byte(diff as i8)),
        ("DifficultyLocked", Tag::Byte(d.truthy("DifficultyLocked") as i8)),
        ("Time", Tag::Long(d.int_or("Time", 0))), ("DayTime", Tag::Long(d.int_or("DayTime", 6000))),
        ("SpawnX", Tag::Int(sx as i32)), ("SpawnY", Tag::Int((sy + s0).clamp(1, 255) as i32)), ("SpawnZ", Tag::Int(sz as i32)),
        ("raining", Tag::Byte(d.truthy("raining") as i8)), ("rainTime", Tag::Int(d.int_or("rainTime", 0) as i32)),
        ("thundering", Tag::Byte(d.truthy("thundering") as i8)), ("thunderTime", Tag::Int(d.int_or("thunderTime", 0) as i32)),
        ("clearWeatherTime", Tag::Int(d.int_or("clearWeatherTime", 0) as i32)), ("GameRules", Tag::Compound(gr)),
    ]);
    version_tags(&mut out);
    if let Some(pl) = d.comp("Player") { out.set("Player", Tag::Compound(convert_player(pl, shifts, st))); }
    nbt::write_file(dst, "", &c(vec![("Data", Tag::Compound(out))]), true).map_err(|e| e.to_string())
}
fn make_level(path: &Path, name: &str, spawn: Option<(i64, i64, i64, i64)>) {
    let (sx, sy, sz) = spawn.map(|s| (s.1, s.2, s.3)).unwrap_or((0, 64, 0));
    let mut out = c(vec![
        ("version", Tag::Int(19133)), ("initialized", Tag::Byte(1)),
        ("LevelName", Tag::Str(format!("{} ({})", name, mapping::target_short(target())))), ("generatorName", Tag::s("flat")),
        ("generatorVersion", Tag::Int(0)), ("generatorOptions", Tag::s("3;minecraft:air;1;")), ("RandomSeed", Tag::Long(0)),
        ("MapFeatures", Tag::Byte(0)), ("LastPlayed", Tag::Long(now_ms())), ("SizeOnDisk", Tag::Long(0)),
        ("allowCommands", Tag::Byte(1)), ("hardcore", Tag::Byte(0)), ("GameType", Tag::Int(1)), ("Difficulty", Tag::Byte(1)),
        ("DifficultyLocked", Tag::Byte(0)), ("Time", Tag::Long(0)), ("DayTime", Tag::Long(6000)), ("SpawnX", Tag::Int(sx as i32)),
        ("SpawnY", Tag::Int(sy.clamp(1, 255) as i32)), ("SpawnZ", Tag::Int(sz as i32)), ("raining", Tag::Byte(0)), ("rainTime", Tag::Int(0)),
        ("thundering", Tag::Byte(0)), ("thunderTime", Tag::Int(0)), ("clearWeatherTime", Tag::Int(0)), ("GameRules", Tag::Compound(Compound::new())),
    ]);
    version_tags(&mut out);
    let _ = nbt::write_file(path, "", &c(vec![("Data", Tag::Compound(out))]), true);
}
fn convert_maps(src: &Path, dst: &Path, st: &mut WStats) -> u64 {
    let Ok(rd) = std::fs::read_dir(src) else { return 0 };
    let _ = std::fs::create_dir_all(dst);
    let mut n = 0;
    for e in rd.flatten() {
        let f = e.file_name().to_string_lossy().to_string();
        let p = e.path();
        let is_map = f.starts_with("map_") && f.ends_with(".dat") && f[4..f.len() - 4].chars().all(|c| c.is_ascii_digit()) && f.len() > 8;
        let res: Result<(), String> = (|| {
            if is_map {
                let r = nbt::read_file(&p).map_err(|_| "NBT".to_string())?;
                let d = r.comp("data").cloned().unwrap_or(r);
                let cols: Vec<u8> = match d.get("colors") { Some(Tag::ByteArray(b)) => b.iter().map(|&x| MAP_LUT[x as usize]).collect(), _ => vec![0; 16384] };
                let out = c(vec![("scale", Tag::Byte(d.int_or("scale", 0) as i8)), ("dimension", Tag::Byte(dimnum(d.get("dimension")) as i8)),
                    ("width", Tag::Short(128)), ("height", Tag::Short(128)), ("xCenter", Tag::Int(d.int_or("xCenter", 0) as i32)),
                    ("zCenter", Tag::Int(d.int_or("zCenter", 0) as i32)), ("colors", Tag::ByteArray(cols))]);
                nbt::write_file(&dst.join(&f), "", &c(vec![("data", Tag::Compound(out))]), true).map_err(|e| e.to_string())?;
                n += 1;
            } else if f == "idcounts.dat" {
                let r = nbt::read_file(&p).map_err(|_| "NBT".to_string())?;
                let d = r.comp("data").cloned().unwrap_or(r);
                nbt::write_file(&dst.join(&f), "", &c(vec![("map", Tag::Short(d.int_or("map", 0) as i16))]), false).map_err(|e| e.to_string())?;
            }
            Ok(())
        })();
        if let Err(e) = res { st.err_msgs.push(format!("mapa {f}: {e}")); }
    }
    n
}

// ---------------------------------------------------------------- wykrywanie świata
fn has_mca(d: &Path) -> bool {
    std::fs::read_dir(d).map(|r| r.flatten().any(|e| e.file_name().to_string_lossy().ends_with(".mca"))).unwrap_or(false)
}
pub fn find_dims(world: &Path) -> Vec<(i32, PathBuf, PathBuf)> {
    if has_mca(world) && !world.join("region").is_dir() {
        return vec![(0, world.parent().map(|p| p.to_path_buf()).unwrap_or_default(), world.to_path_buf())];
    }
    let mut res = Vec::new();
    for (dim, rel, alt) in [(0, "", "overworld"), (-1, "DIM-1", "the_nether"), (1, "DIM1", "the_end")] {
        let a = if rel.is_empty() { world.to_path_buf() } else { world.join(rel) };
        let b = world.join("dimensions").join("minecraft").join(alt);
        for base in [a, b] {
            let reg = base.join("region");
            if has_mca(&reg) { res.push((dim, base, reg)); break; }
        }
    }
    res
}
fn extract_zip(path: &Path) -> Result<PathBuf, ConvErr> {
    let name: String = path.file_stem().map(|s| s.to_string_lossy().to_string()).unwrap_or_else(|| "world".into())
        .chars().map(|c| if c.is_alphanumeric() || "-. _".contains(c) { c } else { '_' }).collect();
    let out = std::env::temp_dir().join("konwerter_zip").join(name);
    let _ = std::fs::remove_dir_all(&out); std::fs::create_dir_all(&out)?;
    let f = std::fs::File::open(path)?;
    let mut z = zip::ZipArchive::new(f).map_err(|e| ConvErr::Other(e.to_string()))?;
    for i in 0..z.len() {
        let mut e = z.by_index(i).map_err(|e| ConvErr::Other(e.to_string()))?;
        let Some(rel) = e.enclosed_name() else { continue };
        let target = out.join(rel);
        if e.is_dir() { std::fs::create_dir_all(&target)?; continue; }
        if let Some(p) = target.parent() { std::fs::create_dir_all(p)?; }
        let mut w = std::fs::File::create(&target)?;
        std::io::copy(&mut e, &mut w)?;
    }
    Ok(out)
}
pub fn resolve_world(path: &Path) -> Result<PathBuf, ConvErr> {
    let mut path = std::fs::canonicalize(path).map(|p| PathBuf::from(p.to_string_lossy().trim_start_matches(r"\\?\").to_string())).unwrap_or(path.to_path_buf());
    if path.is_file() && path.extension().map(|e| e.eq_ignore_ascii_case("zip")).unwrap_or(false) { path = extract_zip(&path)?; }
    if path.is_file() { path = path.parent().map(|p| p.to_path_buf()).unwrap_or(path); }
    let ok = |p: &Path| p.join("level.dat").is_file() || !find_dims(p).is_empty();
    if ok(&path) { return Ok(path); }
    fn walk(d: &Path, depth: u32, ok: &dyn Fn(&Path) -> bool) -> Option<PathBuf> {
        if depth > 3 { return None; }
        let mut subs: Vec<PathBuf> = std::fs::read_dir(d).ok()?.flatten().filter(|e| e.path().is_dir()).map(|e| e.path()).collect();
        subs.sort();
        for s in &subs { if (s.join("level.dat").is_file() || s.join("region").is_dir()) && ok(s) { return Some(s.clone()); } }
        for s in &subs { if let Some(r) = walk(s, depth + 1, ok) { return Some(r); } }
        None
    }
    if let Some(r) = walk(&path, 1, &ok) { return Ok(r); }
    if path.join("region").is_dir() { return Err(ConvErr::Key("e_empty_region")); }
    Err(ConvErr::Key("e_no_world"))
}
fn chunk_format(regdirs: &[PathBuf]) -> (i64, bool) {
    let mut files: Vec<(u64, PathBuf)> = regdirs.iter().flat_map(|d| std::fs::read_dir(d).into_iter().flatten().flatten()
        .filter(|e| e.file_name().to_string_lossy().ends_with(".mca")).map(|e| (e.metadata().map(|m| m.len()).unwrap_or(0), e.path()))).collect();
    files.sort_by(|a, b| b.0.cmp(&a.0)); files.truncate(3);
    let (mut dv, mut legacy) = (0i64, false);
    for (_, f) in files {
        let mut errs = Vec::new();
        for (_, raw) in read_region(&f, &mut errs).into_iter().take(40) {
            let Ok(r) = nbt::read_root(&raw) else { continue };
            dv = dv.max(r.int_or("DataVersion", 0));
            let lvl = r.comp("Level").unwrap_or(&r);
            for s in r.list("sections").or_else(|| lvl.list("Sections")).into_iter().flatten() {
                if let Some(s) = s.as_comp() { if s.has("Blocks") && !s.has("Palette") && !s.has("block_states") { legacy = true; } }
            }
        }
    }
    (dv, legacy && dv < 1451)
}

#[derive(Clone, Debug)]
pub struct WorldInfo { pub name: String, pub version: String, pub dv: i64, pub legacy: bool, pub dims: Vec<(i32, PathBuf, PathBuf)>, pub regions: usize, pub size: u64, pub has_level: bool }
pub fn world_info(world: &Path) -> Result<WorldInfo, ConvErr> {
    let ld = world.join("level.dat");
    let d = if ld.is_file() { nbt::read_file(&ld).ok().map(|r| r.comp("Data").cloned().unwrap_or(r)) } else { None };
    let dims = find_dims(world);
    if dims.is_empty() && d.is_none() { return Err(ConvErr::Key("e_no_world")); }
    let d = d.unwrap_or_default();
    let mut ver = d.comp("Version").and_then(|v| v.str("Name")).unwrap_or("").to_string();
    let (cdv, legacy) = if dims.is_empty() { (0, false) } else { chunk_format(&dims.iter().map(|x| x.2.clone()).collect::<Vec<_>>()) };
    let dv = d.int_or("DataVersion", 0).max(cdv);
    if ver.is_empty() { ver = if legacy || dv == 0 { "≤ 1.12".into() } else { format!("DataVersion {dv}") }; }
    let mut regions = 0; let mut size = 0;
    for (_, _, r) in &dims {
        for e in std::fs::read_dir(r).into_iter().flatten().flatten() {
            if e.file_name().to_string_lossy().ends_with(".mca") { regions += 1; size += e.metadata().map(|m| m.len()).unwrap_or(0); }
        }
    }
    let name = d.str("LevelName").map(|s| s.to_string()).unwrap_or_else(|| world.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default());
    Ok(WorldInfo { name, version: ver, dv, legacy: legacy || dv == 0, dims, regions, size, has_level: !d.0.is_empty() })
}

// ---------------------------------------------------------------- całość
#[derive(Clone, Debug)]
pub enum Ev {
    Prog(f32),
    Scan(&'static str),
    Progress { done: usize, total: usize, chunks: u64, blocks: u64, eta: u64 },
    Height { dim: &'static str, lo: i64, hi: i64, sh: i64 },
    Tall, Workers { n: usize, cpu: usize }, NoLevel, Warn(String), Err(String),
}

#[derive(Clone)]
pub struct WorldParams {
    pub src: PathBuf, pub dst: PathBuf, pub opts: Opts, pub shift_mode: String, pub shift_value: i64,
    pub dims_on: Vec<i32>, pub players: bool, pub maps: bool, pub bedrock: bool, pub workers: usize,
}

pub fn convert_world(p: &WorldParams, cb: &(dyn Fn(Ev) + Sync), cancel: &AtomicBool) -> Result<WStats, ConvErr> {
    let t0 = Instant::now();
    let src = resolve_world(&p.src)?;
    let info = world_info(&src)?;
    if info.legacy { return Err(ConvErr::Key("w_legacy")); }
    if info.dv < 1451 { return Err(ConvErr::Key("w_old")); }
    if p.dst.exists() && std::fs::read_dir(&p.dst).map(|mut r| r.next().is_some()).unwrap_or(false) { return Err(ConvErr::Key("dst_exists")); }
    std::fs::create_dir_all(&p.dst)?;
    let workers = if p.workers > 0 { p.workers } else { std::thread::available_parallelism().map(|n| n.get()).unwrap_or(2).min(12).saturating_sub(1).max(1) };
    let pool = rayon::ThreadPoolBuilder::new().num_threads(workers).build().map_err(|e| ConvErr::Other(e.to_string()))?;
    let mut total = WStats::default();
    let mut shifts: Vec<(i32, i64)> = Vec::new();
    let mut tasks: Vec<Task> = Vec::new();
    for (dim, base, reg) in &info.dims {
        if !p.dims_on.contains(dim) { continue; }
        let mut files: Vec<PathBuf> = std::fs::read_dir(reg).into_iter().flatten().flatten().map(|e| e.path())
            .filter(|f| f.file_name().map(|n| n.to_string_lossy().ends_with(".mca")).unwrap_or(false)).collect();
        files.sort();
        let sh = if p.shift_mode == "auto" || *dim != 0 {
            cb(Ev::Scan(dim_name(*dim)));
            let res: Vec<(Option<i64>, Option<i64>, i64)> = pool.install(|| files.par_iter().map(|f| scan_region(f)).collect());
            let (mut lo, mut hi, mut dv): (Option<i64>, Option<i64>, i64) = (None, None, 0);
            for r in res {
                if let (Some(a), Some(b)) = (r.0, r.1) { lo = Some(lo.map_or(a, |l| l.min(a))); hi = Some(hi.map_or(b, |h| h.max(b))); }
                dv = dv.max(r.2);
            }
            let sh = pick_shift(lo, hi, dv);
            if let (Some(lo), Some(hi)) = (lo, hi) {
                if dv >= 2800 {
                    cb(Ev::Height { dim: dim_name(*dim), lo: lo * 16, hi: hi * 16 + 15, sh });
                    if sh == 0 && lo < 0 { cb(Ev::Tall); }
                }
            }
            sh
        } else if p.shift_mode == "none" { 0 } else { p.shift_value.div_euclid(16) * 16 };
        shifts.push((*dim, sh));
        let out_base = if dim_rel(*dim).is_empty() { p.dst.clone() } else { p.dst.join(dim_rel(*dim)) };
        std::fs::create_dir_all(out_base.join("region"))?;
        let ents_dir = base.join("entities");
        for f in files {
            let fname = f.file_name().unwrap().to_os_string();
            let ep = ents_dir.join(&fname);
            let weight = std::fs::metadata(&f).map(|m| m.len()).unwrap_or(1).max(1);
            tasks.push(Task { src: f, ents: if ep.is_file() { Some(ep) } else { None }, dst: out_base.join("region").join(&fname),
                              shift: sh, dim: *dim, bedrock: p.bedrock && *dim == 0, weight });
        }
    }
    if tasks.is_empty() { return Err(ConvErr::Key("e_no_world")); }
    let wsum: u64 = tasks.iter().map(|t| t.weight).sum();
    tasks.sort_by(|a, b| b.weight.cmp(&a.weight));
    cb(Ev::Workers { n: tasks.len(), cpu: workers });
    let (tx, rx) = std::sync::mpsc::channel::<(usize, WStats)>();
    let opts = p.opts;
    std::thread::scope(|scope| {
        let tasks_ref = &tasks; let pool_ref = &pool;
        scope.spawn(move || {
            pool_ref.install(|| {
                tasks_ref.par_iter().enumerate().for_each_with(tx, |tx, (i, t)| {
                    if cancel.load(Ordering::Relaxed) { return; }
                    let r = convert_region(t, &opts, cancel);
                    let _ = tx.send((i, r));
                });
            });
        });
        let (mut done_n, mut wdone) = (0usize, 0u64);
        for (i, r) in rx {
            total.merge(&r);
            done_n += 1; wdone += tasks[i].weight;
            let el = t0.elapsed().as_secs_f64(); let fr = wdone as f64 / wsum as f64;
            let eta = if fr > 0.02 { (el / fr - el).max(0.0) } else { 0.0 };
            cb(Ev::Prog(fr as f32));
            cb(Ev::Progress { done: done_n, total: tasks.len(), chunks: total.chunks, blocks: total.blocks, eta: eta as u64 });
        }
    });
    if cancel.load(Ordering::Relaxed) { return Err(ConvErr::Key("e_cancel")); }
    let mut lvl_ok = false;
    if info.has_level {
        match convert_level(&src.join("level.dat"), &p.dst.join("level.dat"), &shifts, &mut total) {
            Ok(()) => lvl_ok = true,
            Err(e) => { total.err_msgs.push(format!("level.dat: {e}")); cb(Ev::Warn(format!("level.dat: {e}"))); }
        }
    }
    if !lvl_ok { make_level(&p.dst.join("level.dat"), &info.name, total.spawn); cb(Ev::NoLevel); }
    let mut np = 0;
    if p.players {
        let pd = src.join("playerdata");
        if pd.is_dir() {
            let _ = std::fs::create_dir_all(p.dst.join("playerdata"));
            for e in std::fs::read_dir(&pd).into_iter().flatten().flatten() {
                let f = e.file_name().to_string_lossy().to_string();
                if !f.ends_with(".dat") { continue; }
                match nbt::read_file(&e.path()) {
                    Ok(r) => { let pl = convert_player(&r, &shifts, &mut total); let _ = nbt::write_file(&p.dst.join("playerdata").join(&f), "", &pl, true); np += 1; }
                    Err(_) => total.err_msgs.push(format!("gracz {f}")),
                }
            }
        }
    }
    let nm = if p.maps { convert_maps(&src.join("data"), &p.dst.join("data"), &mut total) } else { 0 };
    if src.join("icon.png").is_file() { let _ = std::fs::copy(src.join("icon.png"), p.dst.join("icon.png")); }
    total.time = t0.elapsed().as_secs_f64(); total.players = np; total.maps = nm; total.shifts = shifts; total.regions = tasks.len();
    write_report(&p.dst, &src, &total);
    let _ = legacy::text_plain; // (używane w innych modułach)
    Ok(total)
}

fn write_report(dst: &Path, src: &Path, t: &WStats) {
    let mut l = vec![
        format!("World → Minecraft {}", mapping::target_label(target())),
        format!("Źródło / Source: {}", src.display()), format!("Cel / Target: {}", dst.display()), String::new(),
        format!("Czas: {:.1} s, regionów: {}, chunków: {}", t.time, t.regions, t.chunks),
        format!("Bloków (bez powietrza): {}", t.blocks), format!("Tile entities (skrzynie, tabliczki…): {}", t.tes),
        format!("Byty: {} przeniesionych, {} pominiętych", t.s.ents, t.s.ents_lost),
        format!("Gracze: {}, mapy: {}", t.players, t.maps),
        format!("Przesunięcie Y: {}", t.shifts.iter().map(|(d, s)| format!("{} {:+}", dim_name(*d), s)).collect::<Vec<_>>().join(", ")),
        String::new(),
    ];
    if t.cut > 0 { l.push(format!("UWAGA: {} bloków było poza zakresem wysokości (0-255) i nie zmieściło się.", t.cut)); }
    if !t.unknown.is_empty() { l.push("Nieznane bloki (zamienione na najbardziej podobne):".into()); l.extend(t.unknown.iter().map(|n| format!("  {n}"))); }
    if !t.s.lost_names.is_empty() { l.push("Przedmioty, których nie ma w tej wersji:".into()); l.extend(t.s.lost_names.iter().map(|n| format!("  {n}"))); }
    if !t.s.ent_names.is_empty() { l.push("Byty, których nie ma w tej wersji:".into()); l.extend(t.s.ent_names.iter().map(|n| format!("  {n}"))); }
    if !t.err_msgs.is_empty() { l.push("Błędy:".into()); l.extend(t.err_msgs.iter().map(|n| format!("  {n}"))); }
    let _ = std::fs::write(dst.join("raport_konwersji.txt"), l.join("\n"));
}
