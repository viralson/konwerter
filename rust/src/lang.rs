//! 50 języków: tłumaczenia (assets/lang.txt), wykrywanie języka systemu, podstawianie wersji.
use std::collections::HashMap;
use std::sync::OnceLock;

static LANG_TXT: &str = include_str!("../assets/lang.txt");

pub fn all() -> &'static HashMap<String, HashMap<String, String>> {
    static A: OnceLock<HashMap<String, HashMap<String, String>>> = OnceLock::new();
    A.get_or_init(|| {
        let mut out: HashMap<String, HashMap<String, String>> = HashMap::new();
        let mut cur = String::new();
        for line in LANG_TXT.lines() {
            if let Some(code) = line.strip_prefix("@@") { cur = code.trim().to_string(); out.entry(cur.clone()).or_default(); continue; }
            if let Some((k, v)) = line.split_once('=') {
                out.entry(cur.clone()).or_default().insert(k.trim().to_string(), v.replace("\\n", "\n"));
            }
        }
        out
    })
}

/// Zamienia "1.8" / "1.8.8" (samodzielne) na etykietę wersji docelowej.
pub fn subst_version(s: &str, ver: &str) -> String {
    let b: Vec<char> = s.chars().collect();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    let is_d = |c: Option<&char>| c.map(|c| c.is_ascii_digit()).unwrap_or(false);
    while i < b.len() {
        let starts = b.len() >= i + 3 && b[i] == '1' && b[i + 1] == '.' && b[i + 2] == '8';
        let prev_ok = i == 0 || !(b[i - 1].is_ascii_digit() || b[i - 1] == '.');
        if starts && prev_ok {
            if b.len() >= i + 5 && b[i + 3] == '.' && b[i + 4] == '8' && !is_d(b.get(i + 5)) { out += ver; i += 5; continue; }
            if !is_d(b.get(i + 3)) { out += ver; i += 3; continue; }
        }
        out.push(b[i]); i += 1;
    }
    out
}

pub struct Tr { pub map: HashMap<String, String>, en: &'static HashMap<String, String> }
impl Tr {
    pub fn new(code: &str, ver: &str) -> Tr {
        let a = all();
        let en = a.get("en").expect("lang en");
        let src = a.get(code).unwrap_or(en);
        let mut map = HashMap::new();
        for (k, v) in en.iter() { map.insert(k.clone(), subst_version(src.get(k).unwrap_or(v), ver)); }
        Tr { map, en }
    }
    pub fn t(&self, k: &str) -> String { self.map.get(k).cloned().or_else(|| self.en.get(k).cloned()).unwrap_or_else(|| k.to_string()) }
    /// t z podstawieniem {nazwa}
    pub fn f(&self, k: &str, args: &[(&str, String)]) -> String {
        let mut s = self.t(k);
        for (n, v) in args { s = s.replace(&format!("{{{n}}}"), v); }
        s
    }
}

#[cfg(windows)]
#[link(name = "kernel32")]
extern "system" {
    fn GetUserDefaultUILanguage() -> u16;
    fn LCIDToLocaleName(locale: u32, name: *mut u16, cch: i32, flags: u32) -> i32;
}

pub fn system_lang() -> String {
    let mut name = String::new();
    #[cfg(windows)]
    unsafe {
        let lid = GetUserDefaultUILanguage() as u32;
        let mut buf = [0u16; 85];
        let n = LCIDToLocaleName(lid, buf.as_mut_ptr(), buf.len() as i32, 0);
        if n > 1 { name = String::from_utf16_lossy(&buf[..(n - 1) as usize]); }
    }
    if name.is_empty() { name = std::env::var("LANG").unwrap_or_default(); }
    let name = name.to_lowercase().replace('-', "_");
    if name.starts_with("zh") {
        return if ["tw", "hk", "mo", "hant"].iter().any(|x| name.contains(x)) { "zh-tw".into() } else { "zh".into() };
    }
    let base = name.split('_').next().unwrap_or("").to_string();
    let base = match base.as_str() { "nb" | "nn" => "no".to_string(), "fil" => "tl".to_string(), b => b.to_string() };
    if crate::data::LANGS.iter().any(|(c, _)| *c == base) { base } else { "en".into() }
}
