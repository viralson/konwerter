//! Format NBT (Minecraft): odczyt i zapis.
use std::io::Read;

#[derive(Clone, Debug, PartialEq)]
pub enum Tag {
    Byte(i8),
    Short(i16),
    Int(i32),
    Long(i64),
    Float(f32),
    Double(f64),
    ByteArray(Vec<u8>),
    Str(String),
    List(Vec<Tag>),
    Compound(Compound),
    IntArray(Vec<i32>),
    LongArray(Vec<i64>),
}

/// Związek (compound) z zachowaną kolejnością kluczy.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Compound(pub Vec<(String, Tag)>);

impl Compound {
    pub fn new() -> Self { Compound(Vec::new()) }
    pub fn get(&self, k: &str) -> Option<&Tag> { self.0.iter().find(|(a, _)| a == k).map(|(_, v)| v) }
    pub fn has(&self, k: &str) -> bool { self.get(k).is_some() }
    pub fn set(&mut self, k: &str, v: Tag) {
        if let Some(e) = self.0.iter_mut().find(|(a, _)| a == k) { e.1 = v; } else { self.0.push((k.to_string(), v)); }
    }
    pub fn remove(&mut self, k: &str) -> Option<Tag> {
        let i = self.0.iter().position(|(a, _)| a == k)?;
        Some(self.0.remove(i).1)
    }
    pub fn comp(&self, k: &str) -> Option<&Compound> { self.get(k).and_then(|t| t.as_comp()) }
    pub fn list(&self, k: &str) -> Option<&Vec<Tag>> { self.get(k).and_then(|t| t.as_list()) }
    pub fn str(&self, k: &str) -> Option<&str> { self.get(k).and_then(|t| t.as_str()) }
    pub fn int(&self, k: &str) -> Option<i64> { self.get(k).and_then(|t| t.as_i64()) }
    pub fn int_or(&self, k: &str, d: i64) -> i64 { self.int(k).unwrap_or(d) }
    pub fn num(&self, k: &str) -> Option<f64> { self.get(k).and_then(|t| t.as_f64()) }
    /// Python-owe `if e.get(k)` (prawda dla niezerowych liczb, niepustych tekstów/list)
    pub fn truthy(&self, k: &str) -> bool { self.get(k).map(|t| t.truthy()).unwrap_or(false) }
}

impl Tag {
    pub fn id(&self) -> u8 {
        match self {
            Tag::Byte(_) => 1, Tag::Short(_) => 2, Tag::Int(_) => 3, Tag::Long(_) => 4, Tag::Float(_) => 5,
            Tag::Double(_) => 6, Tag::ByteArray(_) => 7, Tag::Str(_) => 8, Tag::List(_) => 9,
            Tag::Compound(_) => 10, Tag::IntArray(_) => 11, Tag::LongArray(_) => 12,
        }
    }
    pub fn as_comp(&self) -> Option<&Compound> { if let Tag::Compound(c) = self { Some(c) } else { None } }
    pub fn as_comp_mut(&mut self) -> Option<&mut Compound> { if let Tag::Compound(c) = self { Some(c) } else { None } }
    pub fn as_list(&self) -> Option<&Vec<Tag>> { if let Tag::List(l) = self { Some(l) } else { None } }
    pub fn as_str(&self) -> Option<&str> { if let Tag::Str(s) = self { Some(s) } else { None } }
    pub fn as_i64(&self) -> Option<i64> {
        match *self {
            Tag::Byte(v) => Some(v as i64), Tag::Short(v) => Some(v as i64), Tag::Int(v) => Some(v as i64),
            Tag::Long(v) => Some(v), Tag::Float(v) => Some(v as i64), Tag::Double(v) => Some(v as i64),
            _ => None,
        }
    }
    pub fn as_f64(&self) -> Option<f64> {
        match *self {
            Tag::Byte(v) => Some(v as f64), Tag::Short(v) => Some(v as f64), Tag::Int(v) => Some(v as f64),
            Tag::Long(v) => Some(v as f64), Tag::Float(v) => Some(v as f64), Tag::Double(v) => Some(v),
            _ => None,
        }
    }
    /// Liczby całkowite z list/tablic (np. Pos jako lista intów lub IntArray)
    pub fn ints(&self) -> Option<Vec<i64>> {
        match self {
            Tag::IntArray(a) => Some(a.iter().map(|&x| x as i64).collect()),
            Tag::LongArray(a) => Some(a.clone()),
            Tag::List(l) => l.iter().map(|t| t.as_i64()).collect(),
            _ => None,
        }
    }
    pub fn floats(&self) -> Option<Vec<f64>> {
        match self {
            Tag::List(l) => l.iter().map(|t| t.as_f64()).collect(),
            Tag::IntArray(a) => Some(a.iter().map(|&x| x as f64).collect()),
            _ => None,
        }
    }
    pub fn truthy(&self) -> bool {
        match self {
            Tag::Str(s) => !s.is_empty(),
            Tag::List(l) => !l.is_empty(),
            Tag::Compound(c) => !c.0.is_empty(),
            Tag::ByteArray(a) => !a.is_empty(),
            Tag::IntArray(a) => !a.is_empty(),
            Tag::LongArray(a) => !a.is_empty(),
            t => t.as_f64().map(|v| v != 0.0).unwrap_or(false),
        }
    }
    pub fn s(v: &str) -> Tag { Tag::Str(v.to_string()) }
}

/// Szybkie budowanie związków: c(vec![("id", Tag::s("Chest")), ...])
pub fn c(items: Vec<(&str, Tag)>) -> Compound { Compound(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect()) }

// ---------------------------------------------------------------- odczyt
pub struct Reader<'a> { d: &'a [u8], p: usize }

#[derive(Debug)]
pub struct NbtError;

impl<'a> Reader<'a> {
    fn need(&self, n: usize) -> Result<(), NbtError> { if self.p + n <= self.d.len() { Ok(()) } else { Err(NbtError) } }
    fn u8(&mut self) -> Result<u8, NbtError> { self.need(1)?; let v = self.d[self.p]; self.p += 1; Ok(v) }
    fn be<const N: usize>(&mut self) -> Result<[u8; N], NbtError> {
        self.need(N)?; let mut a = [0u8; N]; a.copy_from_slice(&self.d[self.p..self.p + N]); self.p += N; Ok(a)
    }
    fn len(&mut self) -> Result<usize, NbtError> {
        let n = i32::from_be_bytes(self.be::<4>()?); if n < 0 { Err(NbtError) } else { Ok(n as usize) }
    }
    fn string(&mut self) -> Result<String, NbtError> {
        let n = u16::from_be_bytes(self.be::<2>()?) as usize; self.need(n)?;
        let s = String::from_utf8_lossy(&self.d[self.p..self.p + n]).into_owned(); self.p += n; Ok(s)
    }
    fn value(&mut self, t: u8, depth: u32) -> Result<Tag, NbtError> {
        if depth > 512 { return Err(NbtError); }
        Ok(match t {
            1 => Tag::Byte(self.u8()? as i8),
            2 => Tag::Short(i16::from_be_bytes(self.be()?)),
            3 => Tag::Int(i32::from_be_bytes(self.be()?)),
            4 => Tag::Long(i64::from_be_bytes(self.be()?)),
            5 => Tag::Float(f32::from_be_bytes(self.be()?)),
            6 => Tag::Double(f64::from_be_bytes(self.be()?)),
            7 => { let n = self.len()?; self.need(n)?; let v = self.d[self.p..self.p + n].to_vec(); self.p += n; Tag::ByteArray(v) }
            8 => Tag::Str(self.string()?),
            9 => {
                let et = self.u8()?; let n = self.len()?;
                if n > self.d.len() { return Err(NbtError); }
                let mut v = Vec::with_capacity(n.min(65536));
                for _ in 0..n { v.push(self.value(et, depth + 1)?); }
                Tag::List(v)
            }
            10 => {
                let mut c = Vec::new();
                loop {
                    let t2 = self.u8()?;
                    if t2 == 0 { break; }
                    let k = self.string()?; let v = self.value(t2, depth + 1)?; c.push((k, v));
                }
                Tag::Compound(Compound(c))
            }
            11 => {
                let n = self.len()?; self.need(n * 4)?;
                let v = self.d[self.p..self.p + n * 4].chunks_exact(4).map(|b| i32::from_be_bytes([b[0], b[1], b[2], b[3]])).collect();
                self.p += n * 4; Tag::IntArray(v)
            }
            12 => {
                let n = self.len()?; self.need(n * 8)?;
                let v = self.d[self.p..self.p + n * 8].chunks_exact(8)
                    .map(|b| i64::from_be_bytes([b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7]])).collect();
                self.p += n * 8; Tag::LongArray(v)
            }
            _ => return Err(NbtError),
        })
    }
}

/// Czyta główny związek (rozpakowane dane).
pub fn read_root(d: &[u8]) -> Result<Compound, NbtError> {
    let mut r = Reader { d, p: 0 };
    let t = r.u8()?;
    if t != 10 { return Err(NbtError); }
    let _name = r.string()?;
    match r.value(10, 0)? { Tag::Compound(c) => Ok(c), _ => Err(NbtError) }
}

/// Rozpakowuje gzip/zlib, jeśli trzeba.
pub fn maybe_decompress(raw: Vec<u8>) -> Vec<u8> {
    if raw.len() > 2 && raw[0] == 0x1f && raw[1] == 0x8b {
        let mut out = Vec::new();
        if flate2::read::MultiGzDecoder::new(&raw[..]).read_to_end(&mut out).is_ok() { return out; }
    }
    raw
}

pub fn read_file(path: &std::path::Path) -> Result<Compound, NbtError> {
    let raw = std::fs::read(path).map_err(|_| NbtError)?;
    read_root(&maybe_decompress(raw))
}

// ---------------------------------------------------------------- zapis
fn wstr(o: &mut Vec<u8>, s: &str) {
    let b = s.as_bytes(); let n = b.len().min(65535);
    o.extend_from_slice(&(n as u16).to_be_bytes()); o.extend_from_slice(&b[..n]);
}
fn wval(o: &mut Vec<u8>, t: &Tag) {
    match t {
        Tag::Byte(v) => o.push(*v as u8),
        Tag::Short(v) => o.extend_from_slice(&v.to_be_bytes()),
        Tag::Int(v) => o.extend_from_slice(&v.to_be_bytes()),
        Tag::Long(v) => o.extend_from_slice(&v.to_be_bytes()),
        Tag::Float(v) => o.extend_from_slice(&v.to_be_bytes()),
        Tag::Double(v) => o.extend_from_slice(&v.to_be_bytes()),
        Tag::ByteArray(v) => { o.extend_from_slice(&(v.len() as i32).to_be_bytes()); o.extend_from_slice(v); }
        Tag::Str(s) => wstr(o, s),
        Tag::List(l) => {
            let et = l.first().map(|e| e.id()).unwrap_or(10);
            o.push(et); o.extend_from_slice(&(l.len() as i32).to_be_bytes());
            for e in l { wval(o, e); }
        }
        Tag::Compound(c) => {
            for (k, v) in &c.0 { o.push(v.id()); wstr(o, k); wval(o, v); }
            o.push(0);
        }
        Tag::IntArray(a) => { o.extend_from_slice(&(a.len() as i32).to_be_bytes()); for v in a { o.extend_from_slice(&v.to_be_bytes()); } }
        Tag::LongArray(a) => { o.extend_from_slice(&(a.len() as i32).to_be_bytes()); for v in a { o.extend_from_slice(&v.to_be_bytes()); } }
    }
}
pub fn write_root(name: &str, root: &Compound) -> Vec<u8> {
    let mut o = Vec::with_capacity(4096);
    o.push(10); wstr(&mut o, name); wval(&mut o, &Tag::Compound(root.clone()));
    o
}
/// Zapis bez kopiowania całego związku.
pub fn write_root_ref(name: &str, root: &Compound) -> Vec<u8> {
    let mut o = Vec::with_capacity(4096);
    o.push(10); wstr(&mut o, name);
    for (k, v) in &root.0 { o.push(v.id()); wstr(&mut o, k); wval(&mut o, v); }
    o.push(0);
    o
}
pub fn gzip(data: &[u8]) -> Vec<u8> {
    use std::io::Write;
    let mut e = flate2::write::GzEncoder::new(Vec::new(), flate2::Compression::new(6));
    let _ = e.write_all(data);
    e.finish().unwrap_or_default()
}
pub fn write_file(path: &std::path::Path, name: &str, root: &Compound, compress: bool) -> std::io::Result<()> {
    let raw = write_root_ref(name, root);
    std::fs::write(path, if compress { gzip(&raw) } else { raw })
}
