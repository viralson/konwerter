# -*- coding: utf-8 -*-
"""Konwerter świata Minecraft 1.13+ (Anvil z paletami) -> 1.8.8 (Anvil z ID bloków)."""
import os, re, zlib, gzip, struct, time, math, shutil, json, traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
import konwerter_schem as K
from konwerter_schem import Byte, Short, Long, Float, IntArr

_uf = struct.unpack_from

class WReader(K.NBTReader):
    """Czytnik NBT zwracający tablice long jako surowe bajty (szybko do numpy)."""
    __slots__ = ()
    def v(self, t):
        if t == 12:
            d = self.d; p = self.p; n = _uf(">i", d, p)[0]; self.p = p + 4 + 8 * n
            return d[p + 4:p + 4 + 8 * n]
        return K.NBTReader.v(self, t)

def read_nbt_file(path):
    with open(path, 'rb') as f: raw = f.read()
    if raw[:2] == b'\x1f\x8b': raw = gzip.decompress(raw)
    return WReader(raw).root()

def write_nbt_file(path, name, root, compress=True):
    raw = K.nbt_write(name, root)
    with open(path, 'wb') as f: f.write(gzip.compress(raw, 6) if compress else raw)

# ============================================================ REGIONY =======
def region_xz(path):
    m = re.match(r'r\.(-?\d+)\.(-?\d+)\.mca$', os.path.basename(path))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)

def read_region(path, errs=None):
    out = {}
    if not path or not os.path.isfile(path): return out
    with open(path, 'rb') as f: data = f.read()
    if len(data) < 8192: return out
    rx, rz = region_xz(path)
    for i in range(1024):
        off = int.from_bytes(data[i * 4:i * 4 + 3], 'big'); cnt = data[i * 4 + 3]
        if off < 2 or cnt == 0: continue
        p = off * 4096
        if p + 5 > len(data): continue
        ln = _uf('>I', data, p)[0]; ct = data[p + 4]
        raw = data[p + 5:p + 4 + ln]
        try:
            if ct & 128:
                ext = os.path.join(os.path.dirname(path), 'c.%d.%d.mcc' % (rx * 32 + i % 32, rz * 32 + i // 32))
                with open(ext, 'rb') as f: raw = f.read()
                ct &= 127
            if ct == 2: raw = zlib.decompress(raw)
            elif ct == 1: raw = gzip.decompress(raw)
            elif ct == 3: pass
            elif ct == 4:
                import lz4.block  # opcjonalne
                raw = lz4.block.decompress(raw)
            else: raise ValueError("kompresja %d" % ct)
            out[i] = raw
        except Exception as e:
            if errs is not None: errs.append("chunk %d w %s: %s" % (i, os.path.basename(path), e))
    return out

def write_region(path, chunks):
    header = bytearray(8192); body = bytearray(); sector = 2; now = int(time.time())
    skipped = 0
    for i in sorted(chunks):
        comp = zlib.compress(chunks[i], 6)
        payload = struct.pack('>IB', len(comp) + 1, 2) + comp
        n = (len(payload) + 4095) // 4096
        if n > 255: skipped += 1; continue
        header[i * 4:i * 4 + 4] = ((sector << 8) | n).to_bytes(4, 'big')
        header[4096 + i * 4:4100 + i * 4] = now.to_bytes(4, 'big')
        body += payload + bytes(n * 4096 - len(payload)); sector += n
    if not chunks: return 0
    with open(path, 'wb') as f: f.write(header); f.write(body)
    return skipped

# ============================================================ BIOMY =========
BIOME18 = {'ocean': 0, 'plains': 1, 'desert': 2, 'mountains': 3, 'windswept_hills': 3, 'extreme_hills': 3,
 'forest': 4, 'taiga': 5, 'swamp': 6, 'river': 7, 'nether_wastes': 8, 'nether': 8, 'the_end': 9,
 'frozen_ocean': 10, 'frozen_river': 11, 'snowy_tundra': 12, 'snowy_plains': 12, 'snowy_mountains': 13,
 'mushroom_fields': 14, 'mushroom_field_shore': 15, 'beach': 16, 'desert_hills': 17, 'wooded_hills': 18,
 'taiga_hills': 19, 'mountain_edge': 20, 'jungle': 21, 'jungle_hills': 22, 'jungle_edge': 23, 'sparse_jungle': 23,
 'deep_ocean': 24, 'stone_shore': 25, 'stony_shore': 25, 'snowy_beach': 26, 'birch_forest': 27,
 'birch_forest_hills': 28, 'dark_forest': 29, 'snowy_taiga': 30, 'snowy_taiga_hills': 31, 'giant_tree_taiga': 32,
 'old_growth_pine_taiga': 32, 'giant_tree_taiga_hills': 33, 'wooded_mountains': 34, 'windswept_forest': 34,
 'savanna': 35, 'savanna_plateau': 36, 'badlands': 37, 'wooded_badlands_plateau': 38, 'wooded_badlands': 38,
 'badlands_plateau': 39, 'small_end_islands': 9, 'end_midlands': 9, 'end_highlands': 9, 'end_barrens': 9,
 'warm_ocean': 0, 'lukewarm_ocean': 0, 'cold_ocean': 0, 'deep_warm_ocean': 24, 'deep_lukewarm_ocean': 24,
 'deep_cold_ocean': 24, 'deep_frozen_ocean': 10, 'the_void': 1, 'sunflower_plains': 129, 'desert_lakes': 130,
 'gravelly_mountains': 131, 'windswept_gravelly_hills': 131, 'flower_forest': 132, 'taiga_mountains': 133,
 'swamp_hills': 134, 'ice_spikes': 140, 'modified_jungle': 149, 'modified_jungle_edge': 151,
 'tall_birch_forest': 155, 'old_growth_birch_forest': 155, 'tall_birch_hills': 156, 'dark_forest_hills': 157,
 'snowy_taiga_mountains': 158, 'giant_spruce_taiga': 160, 'old_growth_spruce_taiga': 160,
 'giant_spruce_taiga_hills': 161, 'modified_gravelly_mountains': 162, 'shattered_savanna': 163,
 'windswept_savanna': 163, 'shattered_savanna_plateau': 164, 'eroded_badlands': 165,
 'modified_wooded_badlands_plateau': 166, 'modified_badlands_plateau': 167, 'bamboo_jungle': 21,
 'bamboo_jungle_hills': 22, 'soul_sand_valley': 8, 'crimson_forest': 8, 'warped_forest': 8, 'basalt_deltas': 8,
 'dripstone_caves': 1, 'lush_caves': 4, 'deep_dark': 1, 'meadow': 1, 'grove': 30, 'snowy_slopes': 12,
 'frozen_peaks': 13, 'jagged_peaks': 13, 'stony_peaks': 3, 'mangrove_swamp': 6, 'cherry_grove': 4,
 'pale_garden': 29}
VALID_B = set(range(40)) | {129, 130, 131, 132, 133, 134, 140, 149, 151, 155, 156, 157, 158, 160, 161, 162, 163,
                            164, 165, 166, 167}
NUM_LUT = np.ones(256, np.uint8)
for _i in range(256):
    if _i in VALID_B: NUM_LUT[_i] = _i
for _a, _b in ((range(40, 44), 9), (range(44, 47), 0), (range(47, 50), 24), ((50,), 10), ((127,), 1),
               ((168,), 21), ((169,), 22), (range(170, 174), 8), ((174,), 1), ((175,), 4)):
    for _i in _a: NUM_LUT[_i] = _b

# ======================================================== POMOCNICZE ========
TRANSP_IDS = [0, 6, 20, 27, 28, 31, 32, 37, 38, 39, 40, 50, 51, 55, 59, 63, 64, 65, 66, 68, 69, 70, 71, 72, 75, 76,
              77, 83, 85, 90, 92, 93, 94, 95, 96, 101, 102, 104, 105, 106, 107, 111, 113, 115, 119, 127, 131, 132,
              139, 140, 141, 142, 143, 144, 147, 148, 149, 150, 157, 160, 166, 167, 171, 175, 176, 177] + \
             list(range(183, 198))
OPAQUE = np.ones(256, bool); OPAQUE[TRANSP_IDS] = False
AIRN = {'minecraft:air', 'minecraft:cave_air', 'minecraft:void_air', 'air', 'cave_air', 'void_air'}
_CACHE = {}
_OPTS = {}

def _init(custom, opts):
    K.CUSTOM.clear(); K.CUSTOM.update(custom); _OPTS.clear(); _OPTS.update(opts); _CACHE.clear()
    K.set_target(opts.get('target', 8))

def pstate(e):
    if not isinstance(e, dict): return 'minecraft:air'
    nm = e.get('Name', 'minecraft:air'); pr = e.get('Properties')
    if isinstance(pr, dict) and pr:
        return nm + '[' + ','.join('%s=%s' % (k, pr[k]) for k in sorted(pr)) + ']'
    return nm

def conv_state(s):
    c = _CACHE.get(s)
    if c is None:
        bid, m, fl = K.convert_block(s, _OPTS)
        gen = K.TE_ID.get(bid) in K.GEN_ALWAYS
        c = (bid, m, fl, gen, s.split('[', 1)[0] in AIRN)
        _CACHE[s] = c
    return c

def unpack(raw, n_pal, count, spanning):
    a = np.frombuffer(raw, dtype='>u8').astype(np.uint64)
    nl = len(a)
    if nl == 0: return np.zeros(count, np.uint32)
    if spanning:
        bits = max(1, nl * 64 // count)
        b = np.unpackbits(a.astype('<u8').view(np.uint8), bitorder='little')
        need = count * bits
        if len(b) < need: b = np.concatenate([b, np.zeros(need - len(b), np.uint8)])
        vals = b[:need].reshape(count, bits).astype(np.uint32) @ (np.uint32(1) << np.arange(bits, dtype=np.uint32))
    else:
        vpl = -(-count // nl); bits = 64 // vpl
        sh = np.arange(vpl, dtype=np.uint64) * np.uint64(bits)
        vals = ((a[:, None] >> sh[None, :]) & np.uint64((1 << bits) - 1)).reshape(-1)[:count]
        if len(vals) < count: vals = np.concatenate([vals, np.zeros(count - len(vals), np.uint64)])
        vals = vals.astype(np.uint32)
    np.minimum(vals, n_pal - 1, out=vals)
    return vals

def nib(arr):
    a = arr.astype(np.uint8)
    return (a[0::2] | (a[1::2] << 4)).tobytes()

def _biomes(root, lvl, secs, sshift):
    out = np.ones(256, np.uint8)
    zz, xx = np.meshgrid(np.arange(16), np.arange(16), indexing='ij')
    cell = ((zz >> 2) * 4 + (xx >> 2)).reshape(-1)
    want = 4 - sshift
    best = None
    for s in secs:
        b = s.get('biomes')
        if isinstance(b, dict) and b.get('palette'):
            y = int(s.get('Y', 0))
            if best is None or abs(y - want) < abs(best[0] - want): best = (y, b)
    if best:
        pal = best[1]['palette']; data = best[1].get('data')
        lut = np.array([BIOME18.get(str(p).split(':')[-1], 1) for p in pal], np.uint8)
        if data is None or len(pal) == 1: v = np.zeros(64, np.uint32)
        else: v = unpack(data, len(pal), 64, False)
        return lut[v[cell]].tobytes()
    bl = lvl.get('Biomes')
    if isinstance(bl, list) and bl:
        arr = np.array(bl, np.int64) & 255
        if len(arr) == 256: return NUM_LUT[arr].tobytes()
        if len(arr) >= 1024: return NUM_LUT[arr[256 + cell]].tobytes()
    if isinstance(bl, (bytes, bytearray)) and len(bl) == 256: return NUM_LUT[np.frombuffer(bl, np.uint8)].tobytes()
    return out.tobytes()

FULL_STATUS = ('full', 'postprocessed', 'fullchunk', 'spawn', 'heightmaps', 'light', 'features', 'mobs_spawned',
               'initialize_light')

def convert_chunk(raw, shift, dim, st, ext_ents, bedrock):
    o = _OPTS
    _, root = WReader(raw).root()
    dv = int(root.get('DataVersion', 0) or 0)
    lvl = root['Level'] if isinstance(root.get('Level'), dict) else root
    cx, cz = lvl.get('xPos'), lvl.get('zPos')
    if cx is None:
        pos = root.get('Position')
        if isinstance(pos, list) and len(pos) == 2: cx, cz = pos
        else: return None
    status = str(lvl.get('Status', root.get('Status', 'full'))).split(':')[-1]
    full = any(s in status for s in FULL_STATUS)
    secs = root['sections'] if isinstance(root.get('sections'), list) else (lvl.get('Sections') or [])
    spanning = dv < 2527
    sshift = shift // 16
    ids_all = np.zeros((16, 4096), np.uint8); met_all = np.zeros((16, 4096), np.uint8)
    present = [False] * 16; bl = [None] * 16; sl = [None] * 16
    info = {}
    cut_here = 0
    for s in secs:
        if not isinstance(s, dict) or 'Y' not in s: continue
        y = int(s['Y']); ny = y + sshift
        bs = s.get('block_states')
        if isinstance(bs, dict): pal = bs.get('palette'); data = bs.get('data')
        else: pal = s.get('Palette'); data = s.get('BlockStates')
        if not pal: continue
        states = [pstate(p) for p in pal]
        conv = [conv_state(x) for x in states]
        if len(pal) == 1 or not data: vals = np.zeros(4096, np.uint32)
        else: vals = unpack(data, len(pal), 4096, spanning)
        lut_i = np.fromiter((c[0] for c in conv), np.uint8, len(conv))
        lut_air = np.fromiter((c[4] for c in conv), bool, len(conv))
        if not (0 <= ny < 16):
            if not lut_air.all():
                n = int((~lut_air[vals]).sum()); st['cut'] += n; cut_here += n
            continue
        if lut_air.all() and not isinstance(s.get('SkyLight'), (bytes, bytearray)): continue
        lut_m = np.fromiter((c[1] for c in conv), np.uint8, len(conv))
        ids = lut_i[vals]
        ids_all[ny] = ids; met_all[ny] = lut_m[vals]; present[ny] = True
        info[ny] = (vals, states, conv)
        for c, sn in zip(conv, states):
            if c[2] == '?': st['unknown'].add(sn.split('[')[0])
        b1 = s.get('BlockLight'); s1 = s.get('SkyLight')
        if isinstance(b1, (bytes, bytearray)) and len(b1) == 2048: bl[ny] = bytes(b1)
        if isinstance(s1, (bytes, bytearray)) and len(s1) == 2048: sl[ny] = bytes(s1)
    if not any(present) and not full: return None
    if bedrock and cut_here and present[0]:
        ids_all[0][:256] = 7; met_all[0][:256] = 0
    st['chunks'] += 1
    st['blocks'] += int(np.count_nonzero(ids_all))
    # heightmap
    col = OPAQUE[ids_all.reshape(256, 16, 16)]
    anyc = col.any(axis=0)
    top = 255 - np.argmax(col[::-1], axis=0)
    hmap = np.where(anyc, top + 1, 0).astype(np.int32).reshape(-1)
    if hmap.max() > 0:
        dd = int(cx) ** 2 + int(cz) ** 2; sp = st.get('spawn')
        if sp is None or dd < sp[0]:
            hi_ = int(hmap.argmax())
            st['spawn'] = (dd, int(cx) * 16 + (hi_ & 15), int(hmap[hi_]), int(cz) * 16 + (hi_ >> 4))
    sections = []; lightok = True
    for ny in range(16):
        if not present[ny] or not ids_all[ny].any(): continue
        b1 = bl[ny] or bytes(2048)
        if dim != 0: s1 = bytes(2048)
        elif sl[ny]: s1 = sl[ny]
        else:
            lightok = False
            yy = ny * 16 + np.arange(16)
            sky = np.where(yy[:, None, None] >= hmap.reshape(16, 16)[None, :, :], 15, 0).reshape(-1)
            s1 = nib(sky)
        if not bl[ny]: lightok = False
        sections.append({'Y': Byte(ny), 'Blocks': ids_all[ny].tobytes(), 'Data': nib(met_all[ny]),
                         'BlockLight': b1, 'SkyLight': s1})
    # tile entities
    tes = []; done = set()
    src_tes = root['block_entities'] if isinstance(root.get('block_entities'), list) else (lvl.get('TileEntities') or [])
    for te in src_tes:
        if not isinstance(te, dict): continue
        try: x, y, z = int(te['x']), int(te['y']) + shift, int(te['z'])
        except Exception: continue
        if not 0 <= y < 256: st['te_cut'] += 1; continue
        sy = y >> 4; inf = info.get(sy)
        if not inf: continue
        idx = ((y & 15) << 8) | ((z & 15) << 4) | (x & 15)
        v = int(inf[0][idx]); c = inf[2][v]
        nm, pr = K.parse_state(inf[1][v])
        t = K.make_te(int(ids_all[sy][idx]), nm.split(':')[-1], pr, te, x, y, z, o, st)
        if t: tes.append(t); done.add((sy, idx)); st['tes'] += 1
    for sy, (vals, states, conv) in info.items():
        gen = np.fromiter((c[3] for c in conv), bool, len(conv))
        if not gen.any(): continue
        for idx in np.nonzero(gen[vals])[0]:
            idx = int(idx)
            if (sy, idx) in done: continue
            nm, pr = K.parse_state(states[int(vals[idx])])
            x = cx * 16 + (idx & 15); z = cz * 16 + ((idx >> 4) & 15); y = sy * 16 + (idx >> 8)
            t = K.make_te(int(ids_all[sy][idx]), nm.split(':')[-1], pr, None, x, y, z, o, st)
            if t: tes.append(t); st['tes'] += 1
    # byty
    ents = []
    for e in list(lvl.get('Entities') or []) + list(ext_ents or []):
        try:
            if isinstance(e, dict) and isinstance(e.get('Pos'), list) and not 0 <= float(e['Pos'][1]) + shift < 256:
                st['ents_lost'] += 1; st['ent_names'].add('poza wysokością'); continue
            c = K.conv_entity(e, 0, shift, 0, st, dim)
            if c: ents.append(c)
        except Exception:
            st['ents_lost'] += 1
    level = {'xPos': int(cx), 'zPos': int(cz), 'LastUpdate': Long(0),
             'LightPopulated': Byte(1 if lightok else 0), 'TerrainPopulated': Byte(1 if full else 0), 'V': Byte(1),
             'InhabitedTime': Long(int(lvl.get('InhabitedTime', 0) or 0)),
             'Biomes': _biomes(root, lvl, secs, sshift), 'HeightMap': IntArr(int(h) for h in hmap),
             'Sections': sections, 'Entities': ents, 'TileEntities': tes}
    root_out = {'Level': level}
    if K.TARGET >= 9: root_out['DataVersion'] = K.DATAVER[K.TARGET]
    return K.nbt_write('', root_out)

def _new_st():
    st = K.new_stats()
    st.update(chunks=0, blocks=0, cut=0, te_cut=0, tes=0, unknown=set(), errors=0, err_msgs=[], big=0, spawn=None)
    return st

def make_level(path, name, spawn):
    """Nowy level.dat 1.8 gdy oryginalnego brak: pusty świat (void) dookoła, spawn przy budowlach."""
    sx, sy, sz = (spawn[1], spawn[2], spawn[3]) if spawn else (0, 64, 0)
    out = {'version': 19133, 'initialized': Byte(1), 'LevelName': '%s (%s)' % (name, K.TARGET_SHORT[K.TARGET]), 'generatorName': 'flat',
           'generatorVersion': 0, 'generatorOptions': '3;minecraft:air;1;', 'RandomSeed': Long(0),
           'MapFeatures': Byte(0), 'LastPlayed': Long(int(time.time() * 1000)), 'SizeOnDisk': Long(0),
           'allowCommands': Byte(1), 'hardcore': Byte(0), 'GameType': 1, 'Difficulty': Byte(1),
           'DifficultyLocked': Byte(0), 'Time': Long(0), 'DayTime': Long(6000), 'SpawnX': int(sx),
           'SpawnY': max(1, min(255, int(sy))), 'SpawnZ': int(sz), 'raining': Byte(0), 'rainTime': 0,
           'thundering': Byte(0), 'thunderTime': 0, 'clearWeatherTime': 0, 'GameRules': {}}
    if K.TARGET >= 9:
        out['DataVersion'] = K.DATAVER[K.TARGET]
        out['Version'] = {'Id': K.DATAVER[K.TARGET], 'Name': K.VERNAME[K.TARGET], 'Snapshot': Byte(0)}
    write_nbt_file(path, '', {'Data': out})

def convert_region(task):
    src, ents_src, dst, shift, dim, bedrock = task
    st = _new_st()
    errs = []
    chunks = read_region(src, errs)
    ents = read_region(ents_src, errs) if ents_src else {}
    st['errors'] += len(errs)
    out = {}
    for i, raw in chunks.items():
        try:
            ext = []
            if i in ents:
                try:
                    _, er = WReader(ents[i]).root()
                    ext = er.get('Entities') or []
                except Exception: pass
            r = convert_chunk(raw, shift, dim, st, ext, bedrock)
            if r: out[i] = r
        except Exception as e:
            st['errors'] += 1
            if len(errs) < 5: errs.append("%s chunk %d: %s: %s" % (os.path.basename(src), i, type(e).__name__, e))
    st['big'] = write_region(dst, out)
    st['err_msgs'] = errs[:5]
    return st

# ======================================================== WYSOKOŚĆ ==========
def scan_region(path):
    """Najniższa i najwyższa sekcja z blokami (pełny skan regionu)."""
    lo, hi, dv = None, None, 0
    for raw in read_region(path).values():
        try: _, root = WReader(raw).root()
        except Exception: continue
        dv = max(dv, int(root.get('DataVersion', 0) or 0))
        lvl = root['Level'] if isinstance(root.get('Level'), dict) else root
        secs = root['sections'] if isinstance(root.get('sections'), list) else (lvl.get('Sections') or [])
        for s in secs:
            if not isinstance(s, dict) or 'Y' not in s: continue
            bs = s.get('block_states')
            pal = bs.get('palette') if isinstance(bs, dict) else s.get('Palette')
            if not pal or all(pstate(p).split('[')[0] in AIRN for p in pal): continue
            y = int(s['Y'])
            lo = y if lo is None else min(lo, y); hi = y if hi is None else max(hi, y)
    return lo, hi, dv

def pick_shift(lo, hi, dv):
    if lo is None or dv < 2800 or lo >= 0: return 0
    if (hi - lo + 1) <= 16: return -lo * 16          # cały świat mieści się w 0-255 -> przesuń w górę
    return 0

# ======================================================== LEVEL / GRACZE ====
GAMERULES18 = ['commandBlockOutput', 'doDaylightCycle', 'doEntityDrops', 'doFireTick', 'doMobLoot', 'doMobSpawning',
               'doTileDrops', 'keepInventory', 'logAdminCommands', 'mobGriefing', 'naturalRegeneration',
               'randomTickSpeed', 'reducedDebugInfo', 'sendCommandFeedback', 'showDeathMessages']

def _dimnum(v):
    if isinstance(v, int): return v if v in (-1, 0, 1) else 0
    s = str(v)
    return -1 if 'nether' in s else (1 if 'end' in s else 0)

def _flat_options(gen_settings):
    layers = gen_settings.get('layers') if isinstance(gen_settings, dict) else None
    if not isinstance(layers, list) or not layers: return '3;minecraft:bedrock,2*minecraft:dirt,minecraft:grass;1;'
    parts = []
    for l in layers:
        if not isinstance(l, dict): continue
        bid, m, _ = K.convert_block(str(l.get('block', 'minecraft:stone')), {})
        h = int(l.get('height', 1))
        s = '%d' % bid + (':%d' % m if m else '')
        parts.append(('%d*' % h if h > 1 else '') + s)
    biome = BIOME18.get(str(gen_settings.get('biome', 'plains')).split(':')[-1], 1)
    return '3;%s;%d;' % (','.join(parts) or '7', biome)

def convert_items_inv(lst, st, ok_slot):
    out = []; used = set()
    extra = []
    for it in lst if isinstance(lst, list) else []:
        c = K.convert_item(it, st)
        if not c: continue
        if ok_slot(int(c['Slot'])) and int(c['Slot']) not in used:
            out.append(c); used.add(int(c['Slot']))
        else: extra.append(c)
    return out, used, extra

def convert_player(p, shifts, st):
    dim = _dimnum(p.get('Dimension', 0))
    sh = shifts.get(dim, 0)
    pos = p.get('Pos', [0.0, 64.0, 0.0])
    y = max(1.0, min(255.0, float(pos[1]) + sh))
    out = {'Pos': [float(pos[0]), y, float(pos[2])], 'Motion': [0.0, 0.0, 0.0],
           'Rotation': K._floats(p.get('Rotation', []), 2), 'FallDistance': Float(0), 'Fire': Short(-20),
           'Air': Short(300), 'OnGround': Byte(1), 'Dimension': dim, 'Invulnerable': Byte(0), 'PortalCooldown': 0}
    m, l = K.uuid_longs(p.get('UUID'))
    if m is not None: out['UUIDMost'] = Long(m); out['UUIDLeast'] = Long(l)
    off_ok = K.TARGET >= 9
    inv, used, extra = convert_items_inv(p.get('Inventory'), st,
                                         lambda s: 0 <= s <= 35 or 100 <= s <= 103 or (off_ok and s == -106))
    eq = p.get('equipment')
    if isinstance(eq, dict):
        for key, slot in (('feet', 100), ('legs', 101), ('chest', 102), ('head', 103), ('offhand', -106 if off_ok else -1)):
            if isinstance(eq.get(key), dict):
                c = K.convert_item(eq[key], st, with_slot=False)
                if c:
                    if slot in used or slot == -1: extra.append(c)
                    else: c['Slot'] = Byte(slot); inv.append(c); used.add(slot)
    for c in extra:   # np. offhand -> wolny slot, nic nie znika
        free = next((s for s in range(36) if s not in used), None)
        if free is None: st['items_lost'] += 1; continue
        c['Slot'] = Byte(free); inv.append(c); used.add(free)
    out['Inventory'] = inv
    out['EnderItems'] = K.convert_items(p.get('EnderItems', []), 27, st)
    def num(k, d, cls=int):
        try: return cls(p.get(k, d))
        except Exception: return cls(d)
    out.update(SelectedItemSlot=num('SelectedItemSlot', 0), playerGameType=num('playerGameType', 0),
               foodLevel=num('foodLevel', 20), foodSaturationLevel=Float(num('foodSaturationLevel', 5.0, float)),
               foodExhaustionLevel=Float(num('foodExhaustionLevel', 0.0, float)), foodTickTimer=num('foodTickTimer', 0),
               XpLevel=num('XpLevel', 0), XpP=Float(num('XpP', 0.0, float)), XpTotal=num('XpTotal', 0),
               XpSeed=num('XpSeed', 0), Score=num('Score', 0), Sleeping=Byte(0), SleepTimer=Short(0))
    hp = num('Health', 20.0, float)
    out['HealF'] = Float(hp); out['Health'] = Short(int(math.ceil(hp)))
    ab = p.get('abilities') if isinstance(p.get('abilities'), dict) else {}
    out['abilities'] = {'flying': Byte(1 if ab.get('flying') else 0), 'instabuild': Byte(1 if ab.get('instabuild') else 0),
                        'invulnerable': Byte(1 if ab.get('invulnerable') else 0),
                        'mayBuild': Byte(1 if ab.get('mayBuild', 1) else 0), 'mayfly': Byte(1 if ab.get('mayfly') else 0),
                        'flySpeed': Float(float(ab.get('flySpeed', 0.05))), 'walkSpeed': Float(float(ab.get('walkSpeed', 0.1)))}
    if 'SpawnX' in p and _dimnum(p.get('SpawnDimension', 0)) == 0:
        out.update(SpawnX=int(p['SpawnX']), SpawnY=max(1, min(255, int(p['SpawnY']) + shifts.get(0, 0))),
                   SpawnZ=int(p['SpawnZ']), SpawnForced=Byte(1 if p.get('SpawnForced') else 0))
    return out

def convert_level(src, dst, shifts, st):
    _, root = read_nbt_file(src)
    d = root.get('Data', root)
    wgs = d.get('WorldGenSettings') if isinstance(d.get('WorldGenSettings'), dict) else {}
    seed = d.get('RandomSeed', wgs.get('seed', 0))
    gen, gopt = 'default', ''
    ov = {}
    try: ov = wgs['dimensions']['minecraft:overworld']['generator']
    except Exception: pass
    gtype = str(ov.get('type', '')) if isinstance(ov, dict) else ''
    gname = str(d.get('generatorName', '')).lower()
    if 'flat' in gtype or gname == 'flat':
        gen = 'flat'; gopt = _flat_options(ov.get('settings', {}) if isinstance(ov, dict) else {})
        if gname == 'flat' and isinstance(d.get('generatorOptions'), str) and d['generatorOptions'].startswith(('2;', '3;')):
            gopt = d['generatorOptions']
    elif 'amplified' in str(ov.get('settings', '')) or gname == 'amplified': gen = 'amplified'
    elif 'large_biomes' in str(ov.get('settings', '')) or gname in ('largebiomes', 'large_biomes'): gen = 'largeBiomes'
    elif gname == 'debug_all_block_states' or 'debug' in gtype: gen = 'flat'; gopt = '3;7;1;'
    sp = d.get('spawn') if isinstance(d.get('spawn'), dict) else None
    if sp and isinstance(sp.get('pos'), list): sx, sy, sz = sp['pos'][:3]
    else: sx, sy, sz = d.get('SpawnX', 0), d.get('SpawnY', 64), d.get('SpawnZ', 0)
    gr_src = d.get('GameRules') if isinstance(d.get('GameRules'), dict) else {}
    gr = {}
    for k in GAMERULES18:
        if k in gr_src: gr[k] = str(gr_src[k]).lower() if not isinstance(gr_src[k], str) else gr_src[k]
    def g(k, dflt=0):
        v = d.get(k, dflt)
        return v if isinstance(v, (int, float)) else dflt
    diff = d.get('Difficulty')
    if not isinstance(diff, int):
        ds = d.get('difficulty_settings', {})
        diff = {'peaceful': 0, 'easy': 1, 'normal': 2, 'hard': 3}.get(str(ds.get('difficulty', 'normal')) if isinstance(ds, dict) else 'normal', 2)
    out = {'version': 19133, 'initialized': Byte(1), 'LevelName': '%s (%s)' % (d.get('LevelName', 'World'), K.TARGET_SHORT[K.TARGET]),
           'generatorName': gen, 'generatorVersion': 1 if gen == 'default' else 0, 'generatorOptions': gopt,
           'RandomSeed': Long(int(seed)), 'MapFeatures': Byte(1 if wgs.get('generate_features', d.get('MapFeatures', 1)) else 0),
           'LastPlayed': Long(int(time.time() * 1000)), 'SizeOnDisk': Long(0),
           'allowCommands': Byte(1 if d.get('allowCommands') else 0), 'hardcore': Byte(1 if d.get('hardcore') else 0),
           'GameType': int(g('GameType', 0)), 'Difficulty': Byte(diff), 'DifficultyLocked': Byte(1 if d.get('DifficultyLocked') else 0),
           'Time': Long(int(g('Time', 0))), 'DayTime': Long(int(g('DayTime', 6000))),
           'SpawnX': int(sx), 'SpawnY': max(1, min(255, int(sy) + shifts.get(0, 0))), 'SpawnZ': int(sz),
           'raining': Byte(1 if d.get('raining') else 0), 'rainTime': int(g('rainTime', 0)),
           'thundering': Byte(1 if d.get('thundering') else 0), 'thunderTime': int(g('thunderTime', 0)),
           'clearWeatherTime': int(g('clearWeatherTime', 0)), 'GameRules': gr}
    if K.TARGET >= 9:
        out['DataVersion'] = K.DATAVER[K.TARGET]
        out['Version'] = {'Id': K.DATAVER[K.TARGET], 'Name': K.VERNAME[K.TARGET], 'Snapshot': Byte(0)}
    if isinstance(d.get('Player'), dict): out['Player'] = convert_player(d['Player'], shifts, st)
    write_nbt_file(dst, '', {'Data': out})
    return out

MAP_COL = {36: 9, 37: 15, 38: 16, 39: 17, 40: 18, 41: 19, 42: 20, 43: 21, 44: 22, 45: 23, 46: 24, 47: 25, 48: 26,
           49: 27, 50: 28, 51: 29, 52: 28, 53: 24, 54: 28, 55: 23, 56: 23, 57: 24, 58: 23, 59: 21, 60: 10, 61: 27}
MAP_LUT = np.arange(256, dtype=np.uint16)
for _c in range(256):
    b, s = _c // 4, _c % 4
    if b > 35: MAP_LUT[_c] = MAP_COL.get(b, 11) * 4 + s
MAP_LUT = MAP_LUT.astype(np.uint8)

def convert_maps(src_data, dst_data, st):
    n = 0
    if not os.path.isdir(src_data): return 0
    os.makedirs(dst_data, exist_ok=True)
    for f in os.listdir(src_data):
        p = os.path.join(src_data, f)
        try:
            if re.match(r'map_\d+\.dat$', f):
                _, r = read_nbt_file(p); d = r.get('data', r)
                cols = d.get('colors', bytes(16384))
                cols = MAP_LUT[np.frombuffer(bytes(cols), np.uint8)].tobytes()
                out = {'scale': Byte(int(d.get('scale', 0))), 'dimension': Byte(_dimnum(d.get('dimension', 0))),
                       'width': Short(128), 'height': Short(128), 'xCenter': int(d.get('xCenter', 0)),
                       'zCenter': int(d.get('zCenter', 0)), 'colors': cols}
                write_nbt_file(os.path.join(dst_data, f), '', {'data': out}); n += 1
            elif f == 'idcounts.dat':
                _, r = read_nbt_file(p); d = r.get('data', r)
                write_nbt_file(os.path.join(dst_data, f), '', {'map': Short(int(d.get('map', 0)))}, compress=False)
        except Exception as e:
            st['err_msgs'].append("mapa %s: %s" % (f, e))
    return n

# ======================================================== CAŁY ŚWIAT ========
def _has_mca(d):
    try: return os.path.isdir(d) and any(f.endswith('.mca') for f in os.listdir(d))
    except Exception: return False

def find_dims(world):
    """-> [(dim, base_dir, region_dir)]"""
    if _has_mca(world) and not os.path.isdir(os.path.join(world, 'region')):   # wybrano sam folder region
        return [(0, os.path.dirname(world), world)]
    res = []
    for dim, rel, alt in ((0, '', 'overworld'), (-1, 'DIM-1', 'the_nether'), (1, 'DIM1', 'the_end')):
        for base in (os.path.join(world, rel) if rel else world, os.path.join(world, 'dimensions', 'minecraft', alt)):
            reg = os.path.join(base, 'region')
            if _has_mca(reg):
                res.append((dim, base, reg)); break
    return res

ZIP_DIR = os.path.join(os.environ.get('TEMP', os.path.expanduser('~')), 'konwerter_1.8.8_zip')

def resolve_world(path):
    """Folder świata z dowolnego wskazania: folder, level.dat, folder region, plik .zip, folder nadrzędny."""
    path = os.path.abspath(path)
    if os.path.isfile(path) and path.lower().endswith('.zip'):
        import zipfile
        out = os.path.join(ZIP_DIR, re.sub(r'[^\w\-. ]', '_', os.path.splitext(os.path.basename(path))[0]))
        shutil.rmtree(out, ignore_errors=True); os.makedirs(out, exist_ok=True)
        with zipfile.ZipFile(path) as z: z.extractall(out)
        path = out
    if os.path.isfile(path): path = os.path.dirname(path)
    def ok(p): return os.path.isfile(os.path.join(p, 'level.dat')) or find_dims(p)
    if ok(path): return path
    base_depth = path.rstrip(os.sep).count(os.sep)
    for r, ds, fs in os.walk(path):
        if r.count(os.sep) - base_depth > 3: ds[:] = []; continue
        if 'level.dat' in fs or 'region' in ds:
            if ok(r): return r
    if os.path.isdir(os.path.join(path, 'region')):
        raise K.ConvertError(K.tr('e_empty_region'))
    raise K.ConvertError(K.tr('e_no_world'))

def chunk_format(regdirs, sample=40):
    """Prawdziwa wersja na podstawie chunków: (max DataVersion, czy stary format 1.8 z 'Blocks')."""
    dv, legacy, n = 0, False, 0
    files = sorted((os.path.join(d, f) for d in regdirs for f in os.listdir(d) if f.endswith('.mca')),
                   key=os.path.getsize, reverse=True)[:3]
    for f in files:
        for raw in list(read_region(f).values())[:sample]:
            try: _, r = WReader(raw).root()
            except Exception: continue
            dv = max(dv, int(r.get('DataVersion', 0) or 0))
            lvl = r['Level'] if isinstance(r.get('Level'), dict) else r
            for s in (r.get('sections') if isinstance(r.get('sections'), list) else lvl.get('Sections')) or []:
                if isinstance(s, dict) and 'Blocks' in s and 'Palette' not in s and 'block_states' not in s: legacy = True
            n += 1
    return dv, legacy and dv < 1451

def world_info(world):
    ld = os.path.join(world, 'level.dat')
    d = {}
    if os.path.isfile(ld):
        try:
            _, root = read_nbt_file(ld); d = root.get('Data', root)
        except Exception: d = {}
    dims = find_dims(world)
    if not dims and not d: raise K.ConvertError(K.tr('e_no_world'))
    ver = d.get('Version', {}).get('Name', '') if isinstance(d.get('Version'), dict) else ''
    cdv, legacy = chunk_format([r for _, _, r in dims]) if dims else (0, False)
    dv = max(int(d.get('DataVersion', 0) or 0), cdv)
    if not ver: ver = '1.8 lub starsza' if legacy or not dv else 'DataVersion %d' % dv
    regs = sum(len([f for f in os.listdir(r) if f.endswith('.mca')]) for _, _, r in dims)
    size = sum(os.path.getsize(os.path.join(r, f)) for _, _, r in dims for f in os.listdir(r) if f.endswith('.mca'))
    return dict(name=str(d.get('LevelName', os.path.basename(world))), version=ver, dv=dv, legacy=legacy or (dv == 0),
                dims=dims, regions=regs, size=size, has_level=bool(d))

DIM_NAMES = {0: 'Overworld', -1: 'Nether', 1: 'End'}
DIM_REL = {0: '', -1: 'DIM-1', 1: 'DIM1'}

def convert_world(src, dst, opts, custom, shift_mode='auto', shift_value=0, dims_on=(0, -1, 1), players=True,
                  maps=True, bedrock=True, workers=None, cb=None, cancel=None):
    """cb(kind, payload): 'log'(str,color) / 'prog'(0..1) / 'stat'(str)."""
    t0 = time.time()
    cb = cb or (lambda *a: None)
    src = resolve_world(src)
    info = world_info(src)
    if info['legacy']:
        raise K.ConvertError(K.tr('w_legacy'))
    if info['dv'] < 1451:
        raise K.ConvertError(K.tr('w_old'))
    if os.path.exists(dst) and os.listdir(dst): raise K.ConvertError(K.tr('dst_exists'))
    os.makedirs(dst, exist_ok=True)
    total = _new_st()
    shifts = {}
    tasks = []
    workers = workers or max(1, min(os.cpu_count() or 2, 12) - 1)
    ex = ProcessPoolExecutor(max_workers=workers, initializer=_init, initargs=(custom, opts))
    regs = {}
    for dim, base, reg in info['dims']:
        if dim not in dims_on: continue
        regs[dim] = (base, [os.path.join(reg, f) for f in os.listdir(reg) if f.endswith('.mca')])
    for dim, (base, files) in regs.items():
        if shift_mode == 'auto' or dim != 0:
            cb('stat', "↕ Y … (%s)" % DIM_NAMES[dim])
            lo = hi = None; dv = 0
            for r in ex.map(scan_region, files):
                if r[0] is not None:
                    lo = r[0] if lo is None else min(lo, r[0]); hi = r[1] if hi is None else max(hi, r[1])
                dv = max(dv, r[2])
            sh = pick_shift(lo, hi, dv)
            if lo is not None and dv >= 2800:
                cb('log', "%s: Y %d … %d  →  %+d" % (DIM_NAMES[dim], lo * 16, hi * 16 + 15, sh), None)
                if sh == 0 and lo < 0:
                    cb('log', "   " + K.tr('l_tall'), 'warn')
        elif shift_mode == 'none': sh = 0
        else: sh = int(shift_value) // 16 * 16
        shifts[dim] = sh
        out_base = os.path.join(dst, DIM_REL[dim]); os.makedirs(os.path.join(out_base, 'region'), exist_ok=True)
        ents_dir = os.path.join(base, 'entities')
        for fp in files:
            ep = os.path.join(ents_dir, os.path.basename(fp))
            tasks.append((fp, ep if os.path.isfile(ep) else None,
                          os.path.join(out_base, 'region', os.path.basename(fp)), sh, dim, bedrock and dim == 0))
    if not tasks: ex.shutdown(); raise K.ConvertError(K.tr('e_no_world'))
    weights = {t[0]: max(1, os.path.getsize(t[0])) for t in tasks}
    wsum = sum(weights.values()); wdone = 0
    tasks.sort(key=lambda t: -weights[t[0]])
    cb('log', "⚙ %d × .mca  ·  %d CPU" % (len(tasks), workers), None)
    done_n = 0
    with ex:
        futs = {ex.submit(convert_region, t): t for t in tasks}
        for fu in as_completed(futs):
            t = futs[fu]
            if cancel and cancel.is_set():
                for f2 in futs: f2.cancel()
                ex.shutdown(wait=False, cancel_futures=True)
                raise K.ConvertError(K.tr('e_cancel'))
            try:
                r = fu.result()
            except Exception as e:
                total['errors'] += 1; cb('log', "Błąd regionu %s: %s" % (os.path.basename(t[0]), e), 'err'); r = None
            if r:
                for k in ('chunks', 'blocks', 'cut', 'te_cut', 'tes', 'errors', 'items_lost', 'ents', 'ents_lost', 'big'):
                    total[k] += r[k]
                total['unknown'] |= r['unknown']; total['lost_names'] |= r['lost_names']; total['ent_names'] |= r['ent_names']
                if r.get('spawn') and (total['spawn'] is None or r['spawn'][0] < total['spawn'][0]): total['spawn'] = r['spawn']
                for m in r['err_msgs']:
                    if len(total['err_msgs']) < 20: total['err_msgs'].append(m)
            done_n += 1; wdone += weights[t[0]]
            el = time.time() - t0; fr = wdone / wsum
            eta = el / fr - el if fr > 0.02 else 0
            cb('prog', fr)
            cb('stat', "%d/%d  ·  %s: %d  ·  %s: %s  ·  ~%d s" % (
                done_n, len(tasks), K.tr('stat_chunks'), total['chunks'], K.tr('stat_blocks'),
                format(total['blocks'], ',').replace(',', ' '), int(eta)))
    # level.dat, gracze, mapy
    K.CUSTOM.clear(); K.CUSTOM.update(custom); K.set_target(opts.get('target', 8))
    lvl_ok = False
    if info['has_level']:
        try:
            convert_level(os.path.join(src, 'level.dat'), os.path.join(dst, 'level.dat'), shifts, total); lvl_ok = True
        except Exception as e:
            total['err_msgs'].append("level.dat: %s" % e); cb('log', "level.dat: %s" % e, 'warn')
    if not lvl_ok:
        make_level(os.path.join(dst, 'level.dat'), info['name'], total.get('spawn'))
        cb('log', K.tr('l_nolevel'), 'warn')
    np_ = 0
    if players:
        pd = os.path.join(src, 'playerdata')
        if os.path.isdir(pd):
            os.makedirs(os.path.join(dst, 'playerdata'), exist_ok=True)
            for f in os.listdir(pd):
                if not f.endswith('.dat'): continue
                try:
                    _, r = read_nbt_file(os.path.join(pd, f))
                    write_nbt_file(os.path.join(dst, 'playerdata', f), '', convert_player(r, shifts, total)); np_ += 1
                except Exception as e:
                    total['err_msgs'].append("gracz %s: %s" % (f, e))
    nm = convert_maps(os.path.join(src, 'data'), os.path.join(dst, 'data'), total) if maps else 0
    for f in ('icon.png',):
        if os.path.isfile(os.path.join(src, f)): shutil.copy2(os.path.join(src, f), os.path.join(dst, f))
    total.update(time=time.time() - t0, players=np_, maps=nm, shifts=shifts, regions=len(tasks))
    write_report(dst, src, total)
    return total

def write_report(dst, src, t):
    L = ["World → Minecraft %s" % K.TARGET_LABEL.get(K.TARGET, ''), "Źródło / Source: %s" % src, "Cel / Target: %s" % dst, "",
         "Czas: %.1f s, regionów: %d, chunków: %d" % (t['time'], t['regions'], t['chunks']),
         "Bloków (bez powietrza): %d" % t['blocks'], "Tile entities (skrzynie, tabliczki…): %d" % t['tes'],
         "Byty: %d przeniesionych, %d pominiętych" % (t['ents'], t['ents_lost']),
         "Gracze: %d, mapy: %d" % (t['players'], t['maps']),
         "Przesunięcie Y: %s" % ', '.join('%s %+d' % (DIM_NAMES[k], v) for k, v in t['shifts'].items()), ""]
    if t['cut']: L.append("UWAGA: %d bloków było poza zakresem wysokości 1.8 (0-255) i nie zmieściło się." % t['cut'])
    if t['unknown']: L += ["Nieznane bloki (zamienione na najbardziej podobne):"] + ["  " + n for n in sorted(t['unknown'])]
    if t['lost_names']: L += ["Przedmioty, których nie ma w 1.8:"] + ["  " + n for n in sorted(t['lost_names'])]
    if t['ent_names']: L += ["Byty, których nie ma w 1.8:"] + ["  " + n for n in sorted(t['ent_names'])]
    if t['err_msgs']: L += ["Błędy:"] + ["  " + n for n in t['err_msgs']]
    with open(os.path.join(dst, 'raport_konwersji.txt'), 'w', encoding='utf-8') as f: f.write("\n".join(L))
