# -*- coding: utf-8 -*-
"""Generuje src/data.rs i assets/* dla wersji Rust z danych wersji Python (jedno źródło prawdy)."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
import konwerter_schem as K, konwerter_swiat as W, jezyki as J, ikona as I

def s(x): return json.dumps(x, ensure_ascii=False)
out = ["// AUTOMATYCZNIE WYGENEROWANE przez tools/gen_data.py - nie edytuj ręcznie", "#![allow(dead_code)]"]
def arr_str(name, xs): out.append("pub static %s: &[&str] = &[%s];" % (name, ", ".join(s(x) for x in xs)))
def arr_pair(name, d, vt):
    if vt == 'str': out.append("pub static %s: &[(&str, &str)] = &[%s];" % (name, ", ".join("(%s, %s)" % (s(k), s(v)) for k, v in d)))
    else: out.append("pub static %s: &[(&str, %s)] = &[%s];" % (name, vt, ", ".join("(%s, %d)" % (s(k), v) for k, v in d)))

out.append("pub static STATIC: &[(&str, u8, u8)] = &[%s];" % ", ".join("(%s, %d, %d)" % (s(k), a, b) for k, (a, b) in K.STATIC.items()))
assert len(K.B18) == 256
arr_str("B18", K.B18)
arr_str("AIR", sorted(K.AIR)); arr_str("WATER_PLANTS", sorted(K.WATER_PLANTS))
arr_pair("CORAL_WOOL", K.CORAL_WOOL.items(), 'u8')
out.append("pub static CORAL_FLOWER: &[(&str, u8, u8)] = &[%s];" % ", ".join("(%s, %d, %d)" % (s(k), a, b) for k, (a, b) in K.CORAL_FLOWER.items()))
arr_pair("RAILS", K.RAILS.items(), 'u8'); arr_pair("DOUBLE_PLANTS", K.DOUBLE_PLANTS.items(), 'u8')
arr_pair("HEADS", K.HEADS.items(), 'u8'); arr_pair("WOODS", K.WOODS, 'u8'); arr_str("COLORS", K.COLORS)
arr_str("LEGACY_COLORS", K.LEGACY_COLORS)
out.append("pub static FALLBACK: &[(&str, u8, u8)] = &[%s];" % ", ".join("(%s, %d, %d)" % (s(k), a, b) for k, (a, b) in K.FALLBACK))
arr_str("ITEMS18", sorted(K.ITEMS18)); arr_pair("DYE", K.DYE.items(), 'u8')
out.append("pub static ITEM_MAP_NAME: &[(&str, &str, i32)] = &[%s];" % ", ".join("(%s, %s, %d)" % (s(k), s(a), b) for k, (a, b) in K.ITEM_MAP.items() if isinstance(a, str)))
out.append("pub static ITEM_MAP_BLOCK: &[(&str, u8, i32)] = &[%s];" % ", ".join("(%s, %d, %d)" % (s(k), a, b) for k, (a, b) in K.ITEM_MAP.items() if not isinstance(a, str)))
arr_str("RECORDS", sorted(K.RECORDS)); arr_pair("EGGS", K.EGGS.items(), 'i32'); arr_pair("ENCH", K.ENCH.items(), 'i16')
out.append("pub static NO_BLOCK_ITEM: &[u8] = &[%s];" % ", ".join(str(x) for x in sorted(K.NO_BLOCK_ITEM)))
out.append("pub static ITEMS_NEW: &[(u8, &str)] = &[%s];" % ", ".join("(%d, %s)" % (L, s(n)) for L, st in K.ITEMS_NEW.items() for n in sorted(st)))
arr_pair("ITEM_NUM", K.ITEM_NUM.items(), 'i16')
arr_pair("MOBS", K.MOBS.items(), 'str'); arr_pair("PATTERNS", K.PATTERNS.items(), 'str')
arr_pair("ENTITY_MAP", K.ENTITY_MAP.items(), 'str'); arr_pair("HORSE_TYPE", K.HORSE_TYPE.items(), 'i32')
arr_pair("PAINT", K.PAINT.items(), 'str'); arr_pair("PROF", K.PROF.items(), 'i32')
arr_str("NATIVE_111", sorted(K.NATIVE_111)); arr_pair("RENAME_111", K.RENAME_111.items(), 'str')
arr_pair("OLD_TO_111", K.OLD_TO_111.items(), 'str')
out.append("pub static TE_ID: &[(u8, &str)] = &[%s];" % ", ".join("(%d, %s)" % (k, s(v)) for k, v in sorted(K.TE_ID.items())))
arr_pair("SLOTS", K.SLOTS.items(), 'usize'); arr_str("GEN_ALWAYS", sorted(K.GEN_ALWAYS)); arr_pair("TE111", K.TE111.items(), 'str')
arr_str("VALID_COLORS", sorted(K.VALID_COLORS))
arr_pair("BIOME18", W.BIOME18.items(), 'u8')
out.append("pub static NUM_LUT: [u8; 256] = [%s];" % ", ".join(str(int(x)) for x in W.NUM_LUT))
out.append("pub static MAP_LUT: [u8; 256] = [%s];" % ", ".join(str(int(x)) for x in W.MAP_LUT))
out.append("pub static TRANSP_IDS: &[u8] = &[%s];" % ", ".join(str(x) for x in W.TRANSP_IDS))
arr_str("GAMERULES18", W.GAMERULES18)
out.append("pub static LANGS: &[(&str, &str)] = &[%s];" % ", ".join("(%s, %s)" % (s(c), s(n)) for c, n in J.LANGS))
arr_pair("FONTS", J.FONTS.items(), 'str')
out.append("pub static TARGETS: &[(u8, &str, &str, i32, &str)] = &[%s];" % ", ".join(
    "(%d, %s, %s, %d, %s)" % (L, s(lab), s(K.TARGET_SHORT[L]), K.DATAVER.get(L, 0), s(K.VERNAME[L])) for L, lab in K.TARGETS))
open(os.path.join(ROOT, 'rust', 'src', 'data.rs'), 'w', encoding='utf-8').write("\n".join(out) + "\n")

# ---- tłumaczenia (wszystkie 50 + teksty dodatkowe)
lines = []
for code, _ in J.LANGS:
    t = J.table(code)
    lines.append("@@" + code)
    for k, v in t.items(): lines.append("%s=%s" % (k, v.replace(chr(10), chr(92) + "n")))
open(os.path.join(ROOT, 'rust', 'assets', 'lang.txt'), 'w', encoding='utf-8').write("\n".join(lines) + "\n")

# ---- flagi (72x48 RGBA, kolejność jak LANGS, na końcu glob 'auto'), ikona
FW, FH = 72, 48
buf = bytearray()
for code, _ in J.LANGS: buf += J.flag_image(code, FW, FH).convert('RGBA').tobytes()
buf += J.globe_image(FW, FH).convert('RGBA').tobytes()
open(os.path.join(ROOT, 'rust', 'assets', 'flags.rgba'), 'wb').write(bytes(buf))
open(os.path.join(ROOT, 'rust', 'assets', 'icon256.rgba'), 'wb').write(I.render(256).convert('RGBA').tobytes())
open(os.path.join(ROOT, 'rust', 'assets', 'block128.rgba'), 'wb').write(I.render(128, bg=False).convert('RGBA').tobytes())
import shutil; shutil.copy(os.path.join(ROOT, 'konwerter.ico'), os.path.join(ROOT, 'rust', 'assets', 'konwerter.ico'))
print("ok: data.rs, lang.txt (%d jezykow), flags.rgba, icon256.rgba, block128.rgba" % len(J.LANGS))
