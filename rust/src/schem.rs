//! .schem (Sponge v1/v2/v3) -> .schematic (MCEdit, stare ID).
use crate::legacy::{conv_entity, make_te, te_id, gen_always, Stats};
use crate::mapping::{convert_block, parse_state, short_name, Opts};
use crate::nbt::{self, c, Compound, Tag};
use std::path::{Path, PathBuf};
use std::time::Instant;

#[derive(Debug, Clone)]
pub enum ConvErr { Key(&'static str), Other(String) }
impl From<std::io::Error> for ConvErr { fn from(e: std::io::Error) -> Self { ConvErr::Other(e.to_string()) } }

#[derive(Clone, Debug)]
pub struct ReportRow { pub state: String, pub id: u8, pub meta: u8, pub count: u64, pub flag: char }

#[derive(Clone, Debug)]
pub struct SchemResult {
    pub path: PathBuf, pub out: PathBuf, pub w: usize, pub h: usize, pub l: usize, pub ver: i64,
    pub report: Vec<ReportRow>, pub tes: usize, pub ents: usize, pub stats: Stats,
    pub unknown: usize, pub nonair: u64, pub srcnonair: u64, pub time: f64, pub palette: usize,
}

struct Loaded {
    w: usize, h: usize, l: usize, ver: i64, pal: Vec<(String, i64)>, data: Vec<u8>, bes: Vec<Tag>,
    off: [i64; 3], org: [i64; 3], ents: Vec<Tag>,
}

fn arr3(t: Option<&Tag>) -> [i64; 3] {
    let v = t.and_then(|t| t.ints()).unwrap_or_default();
    [v.first().copied().unwrap_or(0), v.get(1).copied().unwrap_or(0), v.get(2).copied().unwrap_or(0)]
}

fn load(path: &Path) -> Result<Loaded, ConvErr> {
    let raw = nbt::maybe_decompress(std::fs::read(path)?);
    let root = nbt::read_root(&raw).map_err(|_| ConvErr::Key("e_schem"))?;
    let s = root.comp("Schematic").cloned().unwrap_or(root);
    if s.has("Materials") && matches!(s.get("Blocks"), Some(Tag::ByteArray(_))) { return Err(ConvErr::Key("e_old_schematic")); }
    if !s.has("Width") { return Err(ConvErr::Key("e_schem")); }
    let dim = |k: &str| (s.int_or(k, 0) & 0xFFFF) as usize;
    let (w, h, l) = (dim("Width"), dim("Height"), dim("Length"));
    let ver = s.int_or("Version", 1);
    let md = s.comp("Metadata").cloned().unwrap_or_default();
    let (pal_c, data, bes, off, org);
    if let Some(b) = s.comp("Blocks") {
        pal_c = b.comp("Palette").cloned().unwrap_or_default();
        data = match b.get("Data") { Some(Tag::ByteArray(d)) => d.clone(), _ => vec![] };
        bes = b.list("BlockEntities").cloned().unwrap_or_default();
        off = arr3(s.get("Offset"));
        let o3 = arr3(md.comp("WorldEdit").and_then(|we| we.get("Origin")));
        org = [o3[0] + off[0], o3[1] + off[1], o3[2] + off[2]];
    } else {
        pal_c = s.comp("Palette").cloned().unwrap_or_default();
        data = match s.get("BlockData") { Some(Tag::ByteArray(d)) => d.clone(), _ => vec![] };
        bes = s.list("BlockEntities").or_else(|| s.list("TileEntities")).cloned().unwrap_or_default();
        off = [md.int_or("WEOffsetX", 0), md.int_or("WEOffsetY", 0), md.int_or("WEOffsetZ", 0)];
        org = arr3(s.get("Offset"));
    }
    if pal_c.0.is_empty() { return Err(ConvErr::Key("e_schem")); }
    let pal = pal_c.0.iter().map(|(k, v)| (k.clone(), v.as_i64().unwrap_or(-1))).collect();
    let ents = s.list("Entities").cloned().unwrap_or_default();
    Ok(Loaded { w, h, l, ver, pal, data, bes, off, org, ents })
}

fn read_varints(data: &[u8], n: usize) -> Vec<u32> {
    let mut out = vec![0u32; n]; let (mut i, mut p) = (0, 0);
    while i < n && p < data.len() {
        let (mut v, mut sh) = (0u32, 0u32);
        loop {
            let b = data[p]; p += 1;
            if sh < 32 { v |= ((b & 0x7f) as u32) << sh; }
            if b < 128 || p >= data.len() { break; }
            sh += 7;
        }
        out[i] = v; i += 1;
    }
    out
}

pub fn out_path_for(path: &Path, outdir: Option<&Path>) -> PathBuf {
    let base = path.file_stem().map(|s| s.to_string_lossy().to_string()).unwrap_or_else(|| "schemat".into());
    let dir = outdir.map(|d| d.to_path_buf()).unwrap_or_else(|| path.parent().map(|p| p.to_path_buf()).unwrap_or_default());
    dir.join(format!("{base}.schematic"))
}

pub fn convert_file(path: &Path, out_path: &Path, o: &Opts, progress: &dyn Fn(f32)) -> Result<SchemResult, ConvErr> {
    let t0 = Instant::now();
    let sc = load(path)?;
    let (w, h, l) = (sc.w, sc.h, sc.l);
    if w > 32767 || h > 32767 || l > 32767 { return Err(ConvErr::Key("e_big")); }
    let n = w * h * l;
    let maxid = sc.pal.iter().map(|x| x.1).max().unwrap_or(0).max(0) as usize;
    let mut states: Vec<Option<String>> = vec![None; maxid + 1];
    for (k, v) in &sc.pal { if *v >= 0 && (*v as usize) <= maxid { states[*v as usize] = Some(k.clone()); } }
    let lsz = if maxid < 256 { 256 } else { maxid + 1 };
    let (mut lut_id, mut lut_m, mut flags) = (vec![0u8; lsz], vec![0u8; lsz], vec![' '; lsz]);
    for (i, st) in states.iter().enumerate() {
        if let Some(st) = st { let (b, m, f) = convert_block(st, o); lut_id[i] = b; lut_m[i] = m; flags[i] = f; }
    }
    progress(0.15);
    let vals = read_varints(&sc.data, n);
    progress(0.5);
    let mut blocks = vec![0u8; n]; let mut metas = vec![0u8; n];
    let mut cnt = vec![0u64; lsz.max(maxid + 1)];
    for (i, &v) in vals.iter().enumerate() {
        let v = v as usize;
        if v < lsz { blocks[i] = lut_id[v]; metas[i] = lut_m[v]; }
        if v < cnt.len() { cnt[v] += 1; }
    }
    progress(0.75);
    let mut stats = Stats::default();
    let mut tes: Vec<Tag> = Vec::new();
    let mut done = std::collections::HashSet::new();
    let wl = w * l;
    for be in &sc.bes {
        let Some(be) = be.as_comp() else { continue };
        let Some(pos) = be.get("Pos").and_then(|p| p.ints()) else { continue };
        if pos.len() < 3 { continue; }
        let (x, y, z) = (pos[0], pos[1], pos[2]);
        if !(0 <= x && (x as usize) < w && 0 <= y && (y as usize) < h && 0 <= z && (z as usize) < l) { continue; }
        let idx = x as usize + z as usize * w + y as usize * wl;
        let v = vals[idx] as usize;
        let Some(Some(st)) = states.get(v) else { continue };
        let (nm, pr) = parse_state(st);
        let src = be.comp("Data").unwrap_or(be);
        if let Some(te) = make_te(lut_id[v], short_name(&nm), &pr, Some(src), x, y, z, o, &mut stats) {
            tes.push(Tag::Compound(te)); done.insert(idx);
        }
    }
    let need: Vec<usize> = (0..states.len()).filter(|&i| states[i].is_some() && cnt.get(i).copied().unwrap_or(0) > 0
        && te_id(lut_id[i]).map(gen_always).unwrap_or(false)).collect();
    if !need.is_empty() {
        let mut parsed: std::collections::HashMap<usize, (String, Vec<(String, String)>)> = std::collections::HashMap::new();
        for &v in &need { let (nm, pr) = parse_state(states[v].as_ref().unwrap()); parsed.insert(v, (short_name(&nm).to_string(), pr)); }
        for (p, &v) in vals.iter().enumerate() {
            let v = v as usize;
            if let Some((nm, pr)) = parsed.get(&v) {
                if done.contains(&p) { continue; }
                let (x, y, z) = ((p % w) as i64, (p / wl) as i64, ((p / w) % l) as i64);
                if let Some(te) = make_te(lut_id[v], nm, pr, None, x, y, z, o, &mut stats) { tes.push(Tag::Compound(te)); }
            }
        }
    }
    progress(0.85);
    let (off, org) = (sc.off, sc.org);
    let mut ents = Vec::new();
    for en in &sc.ents {
        let Some(en) = en.as_comp() else { continue };
        let mut d = en.comp("Data").cloned().unwrap_or_else(|| en.clone());
        let idv = en.get("Id").cloned().or_else(|| d.get("id").cloned()).unwrap_or(Tag::s(""));
        d.set("id", idv);
        if let Some(p) = en.get("Pos").cloned().or_else(|| d.get("Pos").cloned()) { d.set("Pos", p); }
        if let Some(cv) = conv_entity(&d, org[0], org[1], org[2], &mut stats, 0) { ents.push(Tag::Compound(cv)); }
    }
    let tes_n = tes.len(); let ents_n = ents.len();
    let root = c(vec![
        ("Width", Tag::Short(w as i16)), ("Height", Tag::Short(h as i16)), ("Length", Tag::Short(l as i16)),
        ("Materials", Tag::s("Alpha")), ("Blocks", Tag::ByteArray(blocks)), ("Data", Tag::ByteArray(metas)),
        ("Entities", Tag::List(ents)), ("TileEntities", Tag::List(tes)),
        ("WEOriginX", Tag::Int(org[0] as i32)), ("WEOriginY", Tag::Int(org[1] as i32)), ("WEOriginZ", Tag::Int(org[2] as i32)),
        ("WEOffsetX", Tag::Int(off[0] as i32)), ("WEOffsetY", Tag::Int(off[1] as i32)), ("WEOffsetZ", Tag::Int(off[2] as i32)),
    ]);
    nbt::write_file(out_path, "Schematic", &root, true)?;
    progress(1.0);
    let mut report: Vec<ReportRow> = (0..states.len()).filter_map(|i| {
        let st = states[i].as_ref()?; let cn = cnt.get(i).copied().unwrap_or(0);
        if cn == 0 { return None; }
        Some(ReportRow { state: st.clone(), id: lut_id[i], meta: lut_m[i], count: cn, flag: flags[i] })
    }).collect();
    report.sort_by(|a, b| b.count.cmp(&a.count));
    let nonair = report.iter().filter(|r| r.id != 0).map(|r| r.count).sum();
    let srcnonair = report.iter().filter(|r| {
        let (nm, _) = parse_state(&r.state);
        !crate::data::AIR.contains(&short_name(&nm))
    }).map(|r| r.count).sum();
    let unknown = report.iter().filter(|r| r.flag == '?').count();
    Ok(SchemResult {
        path: path.to_path_buf(), out: out_path.to_path_buf(), w, h, l, ver: sc.ver, report, tes: tes_n, ents: ents_n,
        stats, unknown, nonair, srcnonair, time: t0.elapsed().as_secs_f64(), palette: sc.pal.len(),
    })
}
