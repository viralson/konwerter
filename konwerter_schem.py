# -*- coding: utf-8 -*-
"""
Konwerter .schem (Sponge v1/v2/v3, MC 1.13+) -> .schematic (MCEdit, MC 1.8.8)
Nie usuwa bloków - nowe bloki zamienia na najbardziej podobne z 1.8.
"""
import os, sys, io, gzip, json, struct, time, math, uuid, hashlib
from array import array

FROZEN = getattr(sys, 'frozen', False)   # uruchomione jako .exe (PyInstaller)
def _app_dir():
    if not FROZEN: return os.path.dirname(os.path.abspath(__file__))
    d = os.path.dirname(sys.executable)            # ustawienia obok .exe (wersja przenośna)
    try:
        t = os.path.join(d, '.konwerter_test'); open(t, 'w').close(); os.remove(t); return d
    except Exception:                              # brak zapisu (np. Program Files) -> AppData
        d = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'Konwerter Minecraft')
        os.makedirs(d, exist_ok=True); return d
APP_DIR = _app_dir()
SETTINGS_FILE = os.path.join(APP_DIR, "konwerter_ustawienia.json")
CUSTOM_MAP_FILE = os.path.join(APP_DIR, "wlasne_mapowania.json")

# ============================================================ NBT ===========
class Byte(int): pass
class Short(int): pass
class Long(int): pass
class Float(float): pass
class IntArr(list): pass

_uf = struct.unpack_from

class NBTReader:
    __slots__ = ("d", "p")
    def __init__(self, d): self.d = d; self.p = 0
    def root(self):
        t = self.d[0]; self.p = 1
        name = self.s()
        return name, self.v(t)
    def s(self):
        n = _uf(">H", self.d, self.p)[0]; self.p += 2
        r = self.d[self.p:self.p + n].decode("utf-8", "replace"); self.p += n
        return r
    def v(self, t):
        d = self.d; p = self.p
        if t == 1: self.p = p + 1; return _uf(">b", d, p)[0]
        if t == 2: self.p = p + 2; return _uf(">h", d, p)[0]
        if t == 3: self.p = p + 4; return _uf(">i", d, p)[0]
        if t == 4: self.p = p + 8; return _uf(">q", d, p)[0]
        if t == 5: self.p = p + 4; return _uf(">f", d, p)[0]
        if t == 6: self.p = p + 8; return _uf(">d", d, p)[0]
        if t == 7:
            n = _uf(">i", d, p)[0]; self.p = p + 4 + n
            return d[p + 4:p + 4 + n]
        if t == 8: return self.s()
        if t == 9:
            et = d[p]; n = _uf(">i", d, p + 1)[0]; self.p = p + 5
            return [self.v(et) for _ in range(n)]
        if t == 10:
            out = {}
            while True:
                t2 = d[self.p]; self.p += 1
                if t2 == 0: return out
                k = self.s(); out[k] = self.v(t2)
        if t == 11:
            n = _uf(">i", d, p)[0]; self.p = p + 4 + 4 * n
            a = array("i", d[p + 4:p + 4 + 4 * n])
            if sys.byteorder == "little": a.byteswap()
            return list(a)
        if t == 12:
            n = _uf(">i", d, p)[0]; self.p = p + 4 + 8 * n
            return list(_uf(">%dq" % n, d, p + 4))
        raise ValueError("Nieznany tag NBT %r" % t)

def _ttype(v):
    if isinstance(v, (Byte, bool)): return 1
    if isinstance(v, Short): return 2
    if isinstance(v, Long): return 4
    if isinstance(v, Float): return 5
    if isinstance(v, float): return 6
    if isinstance(v, int): return 3
    if isinstance(v, str): return 8
    if isinstance(v, (bytes, bytearray)): return 7
    if isinstance(v, IntArr): return 11
    if isinstance(v, list): return 9
    if isinstance(v, dict): return 10
    raise TypeError(type(v))

def _wstr(o, s):
    b = s.encode("utf-8"); o.write(struct.pack(">H", len(b))); o.write(b)

def _wv(o, t, v):
    if t == 1: o.write(struct.pack(">b", int(v)))
    elif t == 2: o.write(struct.pack(">h", int(v)))
    elif t == 3: o.write(struct.pack(">i", int(v)))
    elif t == 4: o.write(struct.pack(">q", int(v)))
    elif t == 5: o.write(struct.pack(">f", v))
    elif t == 6: o.write(struct.pack(">d", v))
    elif t == 7: o.write(struct.pack(">i", len(v))); o.write(v)
    elif t == 8: _wstr(o, v)
    elif t == 9:
        et = _ttype(v[0]) if v else 10
        o.write(struct.pack(">bi", et, len(v)))
        for e in v: _wv(o, et, e)
    elif t == 11:
        o.write(struct.pack(">i%di" % len(v), len(v), *v))
    elif t == 10:
        for k, e in v.items():
            et = _ttype(e); o.write(bytes([et])); _wstr(o, k); _wv(o, et, e)
        o.write(b"\x00")

def nbt_write(name, root):
    o = io.BytesIO(); o.write(b"\x0a"); _wstr(o, name); _wv(o, 10, root)
    return o.getvalue()

# ====================================================== MAPOWANIE ==========
COLORS = ['white', 'orange', 'magenta', 'light_blue', 'yellow', 'lime', 'pink', 'gray',
          'light_gray', 'cyan', 'purple', 'blue', 'brown', 'green', 'red', 'black']

def color_of(n):
    for c in ('light_blue', 'light_gray'):
        if n.startswith(c + '_'): return COLORS.index(c)
    for i, c in enumerate(COLORS):
        if n.startswith(c + '_'): return i
    return None

WOODS = [('dark_oak', 5), ('pale_oak', 2), ('oak', 0), ('spruce', 1), ('birch', 2), ('jungle', 3),
         ('acacia', 4), ('mangrove', 3), ('cherry', 2), ('bamboo', 2), ('crimson', 5), ('warped', 1)]

def wood_of(n):
    if n.startswith('stripped_'): n = n[9:]
    for w, i in WOODS:
        if n.startswith(w + '_'): return i
    return None

def _H(f): return {'south': 0, 'west': 1, 'north': 2, 'east': 3}.get(f, 0)
def _W(f): return {'north': 2, 'south': 3, 'west': 4, 'east': 5}.get(f, 2)
def _D(f): return {'down': 0, 'up': 1, 'north': 2, 'south': 3, 'west': 4, 'east': 5}.get(f, 0)
def _ST(f): return {'east': 0, 'west': 1, 'south': 2, 'north': 3}.get(f, 0)
def _TD(f): return {'north': 0, 'south': 1, 'west': 2, 'east': 3}.get(f, 0)
def _TO(f): return {'east': 1, 'west': 2, 'south': 3, 'north': 4}.get(f, 5)
def _DF(f): return {'east': 0, 'south': 1, 'west': 2, 'north': 3}.get(f, 0)
def _AX(a): return {'y': 0, 'x': 4, 'z': 8}.get(a, 0)
def _QAX(a): return {'y': 2, 'x': 3, 'z': 4}.get(a, 2)
def _t(p, k, d='false'): return p.get(k, d) == 'true'
def _i(p, k, d=0):
    try: return int(p.get(k, d))
    except Exception: return d

STATIC = {
 'stone': (1, 0), 'granite': (1, 1), 'polished_granite': (1, 2), 'diorite': (1, 3), 'polished_diorite': (1, 4),
 'andesite': (1, 5), 'polished_andesite': (1, 6), 'grass_block': (2, 0), 'dirt': (3, 0), 'coarse_dirt': (3, 1),
 'podzol': (3, 2), 'rooted_dirt': (3, 1), 'dirt_path': (3, 1), 'grass_path': (3, 1), 'mud': (88, 0),
 'muddy_mangrove_roots': (3, 2), 'cobblestone': (4, 0), 'bedrock': (7, 0), 'sand': (12, 0), 'red_sand': (12, 1),
 'suspicious_sand': (12, 0), 'gravel': (13, 0), 'suspicious_gravel': (13, 0),
 'gold_ore': (14, 0), 'deepslate_gold_ore': (14, 0), 'nether_gold_ore': (153, 0), 'iron_ore': (15, 0),
 'deepslate_iron_ore': (15, 0), 'copper_ore': (15, 0), 'deepslate_copper_ore': (15, 0), 'coal_ore': (16, 0),
 'deepslate_coal_ore': (16, 0), 'sponge': (19, 0), 'wet_sponge': (19, 1), 'glass': (20, 0), 'tinted_glass': (95, 15),
 'lapis_ore': (21, 0), 'deepslate_lapis_ore': (21, 0), 'lapis_block': (22, 0), 'sandstone': (24, 0),
 'chiseled_sandstone': (24, 1), 'cut_sandstone': (24, 2), 'smooth_sandstone': (24, 2), 'cobweb': (30, 0),
 'short_grass': (31, 1), 'grass': (31, 1), 'fern': (31, 2), 'dead_bush': (32, 0), 'bush': (31, 1),
 'short_dry_grass': (32, 0), 'tall_dry_grass': (32, 0), 'firefly_bush': (31, 2), 'dandelion': (37, 0),
 'wildflowers': (37, 0), 'poppy': (38, 0), 'blue_orchid': (38, 1), 'allium': (38, 2), 'azure_bluet': (38, 3),
 'red_tulip': (38, 4), 'orange_tulip': (38, 5), 'white_tulip': (38, 6), 'pink_tulip': (38, 7), 'oxeye_daisy': (38, 8),
 'cornflower': (38, 1), 'lily_of_the_valley': (38, 6), 'wither_rose': (38, 0), 'torchflower': (38, 5),
 'pink_petals': (38, 7), 'cactus_flower': (38, 7), 'open_eyeblossom': (38, 8), 'closed_eyeblossom': (38, 6),
 'spore_blossom': (38, 7), 'leaf_litter': (171, 12), 'brown_mushroom': (39, 0), 'red_mushroom': (40, 0),
 'crimson_fungus': (40, 0), 'warped_fungus': (39, 0), 'crimson_roots': (31, 2), 'warped_roots': (31, 2),
 'nether_sprouts': (31, 1), 'gold_block': (41, 0), 'raw_gold_block': (41, 0), 'iron_block': (42, 0),
 'raw_iron_block': (42, 0), 'smooth_stone': (43, 8), 'bricks': (45, 0), 'tnt': (46, 0), 'bookshelf': (47, 0),
 'chiseled_bookshelf': (47, 0), 'lectern': (47, 0), 'mossy_cobblestone': (48, 0), 'obsidian': (49, 0),
 'crying_obsidian': (49, 0), 'respawn_anchor': (49, 0), 'spawner': (52, 0), 'trial_spawner': (52, 0), 'vault': (52, 0),
 'diamond_ore': (56, 0), 'deepslate_diamond_ore': (56, 0), 'diamond_block': (57, 0), 'crafting_table': (58, 0),
 'loom': (58, 0), 'cartography_table': (58, 0), 'fletching_table': (58, 0), 'smithing_table': (58, 0),
 'ice': (79, 0), 'frosted_ice': (79, 0), 'snow_block': (80, 0), 'powder_snow': (80, 0), 'clay': (82, 0),
 'jukebox': (84, 0), 'netherrack': (87, 0), 'magma_block': (87, 0), 'crimson_nylium': (87, 0),
 'warped_nylium': (110, 0), 'soul_sand': (88, 0), 'soul_soil': (88, 0), 'glowstone': (89, 0), 'shroomlight': (89, 0),
 'lantern': (89, 0), 'soul_lantern': (89, 0), 'ochre_froglight': (89, 0), 'verdant_froglight': (89, 0),
 'pearlescent_froglight': (169, 0), 'sea_lantern': (169, 0), 'stone_bricks': (98, 0), 'mossy_stone_bricks': (98, 1),
 'cracked_stone_bricks': (98, 2), 'chiseled_stone_bricks': (98, 3), 'infested_stone': (97, 0),
 'infested_cobblestone': (97, 1), 'infested_stone_bricks': (97, 2), 'infested_mossy_stone_bricks': (97, 3),
 'infested_cracked_stone_bricks': (97, 4), 'infested_chiseled_stone_bricks': (97, 5), 'infested_deepslate': (97, 0),
 'iron_bars': (101, 0), 'chain': (101, 0), 'iron_chain': (101, 0), 'lightning_rod': (101, 0), 'glass_pane': (102, 0),
 'melon': (103, 0), 'mycelium': (110, 0), 'lily_pad': (111, 0), 'frogspawn': (111, 0), 'big_dripleaf': (111, 0),
 'big_dripleaf_stem': (31, 1), 'small_dripleaf': (31, 2), 'nether_bricks': (112, 0), 'cracked_nether_bricks': (112, 0),
 'chiseled_nether_bricks': (112, 0), 'red_nether_bricks': (112, 0), 'enchanting_table': (116, 0),
 'end_portal': (119, 0), 'end_gateway': (119, 0), 'end_stone': (121, 0), 'end_stone_bricks': (121, 0),
 'dragon_egg': (122, 0), 'turtle_egg': (122, 0), 'sniffer_egg': (122, 0), 'emerald_ore': (129, 0),
 'deepslate_emerald_ore': (129, 0), 'emerald_block': (133, 0), 'command_block': (137, 0),
 'repeating_command_block': (137, 0), 'chain_command_block': (137, 0), 'structure_block': (137, 0),
 'jigsaw': (137, 0), 'test_block': (137, 0), 'test_instance_block': (137, 0), 'beacon': (138, 0), 'conduit': (138, 0),
 'redstone_block': (152, 0), 'nether_quartz_ore': (153, 0), 'quartz_ore': (153, 0), 'quartz_block': (155, 0),
 'chiseled_quartz_block': (155, 1), 'smooth_quartz': (155, 0), 'quartz_bricks': (155, 0), 'slime_block': (165, 0),
 'honey_block': (95, 1), 'barrier': (166, 0), 'prismarine': (168, 0), 'prismarine_bricks': (168, 1),
 'dark_prismarine': (168, 2), 'terracotta': (172, 0), 'coal_block': (173, 0), 'netherite_block': (173, 0),
 'packed_ice': (174, 0), 'blue_ice': (174, 0), 'red_sandstone': (179, 0), 'chiseled_red_sandstone': (179, 1),
 'cut_red_sandstone': (179, 2), 'smooth_red_sandstone': (179, 2), 'deepslate': (4, 0), 'cobbled_deepslate': (4, 0),
 'polished_deepslate': (1, 6), 'deepslate_bricks': (98, 0), 'cracked_deepslate_bricks': (98, 2),
 'deepslate_tiles': (98, 0), 'cracked_deepslate_tiles': (98, 2), 'chiseled_deepslate': (98, 3),
 'reinforced_deepslate': (7, 0), 'tuff': (1, 5), 'polished_tuff': (1, 6), 'tuff_bricks': (98, 0),
 'chiseled_tuff': (98, 3), 'chiseled_tuff_bricks': (98, 3), 'calcite': (1, 3), 'dripstone_block': (172, 0),
 'pointed_dripstone': (139, 0), 'amethyst_block': (95, 10), 'budding_amethyst': (95, 10),
 'amethyst_cluster': (95, 10), 'large_amethyst_bud': (95, 10), 'medium_amethyst_bud': (95, 10),
 'small_amethyst_bud': (95, 10), 'moss_block': (35, 13), 'moss_carpet': (171, 13), 'pale_moss_block': (35, 8),
 'pale_moss_carpet': (171, 8), 'pale_hanging_moss': (106, 0), 'azalea': (18, 4), 'flowering_azalea': (18, 4),
 'azalea_leaves': (18, 4), 'flowering_azalea_leaves': (18, 4), 'hanging_roots': (106, 0), 'cave_vines': (106, 0),
 'cave_vines_plant': (106, 0), 'weeping_vines': (106, 0), 'weeping_vines_plant': (106, 0),
 'twisting_vines': (106, 0), 'twisting_vines_plant': (106, 0), 'resin_clump': (106, 0), 'packed_mud': (172, 0),
 'mud_bricks': (45, 0), 'mangrove_roots': (190, 0), 'sculk': (159, 9), 'sculk_catalyst': (159, 15),
 'sculk_sensor': (151, 0), 'calibrated_sculk_sensor': (151, 0), 'sculk_shrieker': (151, 0), 'blackstone': (173, 0),
 'polished_blackstone': (173, 0), 'gilded_blackstone': (173, 0), 'polished_blackstone_bricks': (112, 0),
 'cracked_polished_blackstone_bricks': (112, 0), 'chiseled_polished_blackstone': (112, 0), 'smooth_basalt': (1, 6),
 'basalt': (1, 5), 'polished_basalt': (1, 6), 'nether_wart_block': (159, 14), 'warped_wart_block': (159, 9),
 'honeycomb_block': (35, 1), 'target': (35, 14), 'lodestone': (98, 3), 'ancient_debris': (172, 0),
 'purpur_block': (159, 10), 'purpur_pillar': (159, 10), 'chorus_plant': (159, 10), 'chorus_flower': (159, 10),
 'dried_kelp_block': (159, 13), 'bee_nest': (5, 2), 'beehive': (5, 2), 'bamboo_planks': (5, 2),
 'bamboo_mosaic': (5, 2), 'bamboo': (83, 0), 'bamboo_sapling': (83, 0), 'scaffolding': (85, 0), 'bell': (41, 0),
 'campfire': (17, 12), 'soul_campfire': (17, 12), 'composter': (118, 0), 'stonecutter': (44, 0),
 'heavy_core': (145, 0), 'decorated_pot': (140, 0), 'sweet_berry_bush': (31, 2), 'resin_block': (35, 1),
 'resin_bricks': (45, 0), 'chiseled_resin_bricks': (45, 0), 'creaking_heart': (17, 2), 'dried_ghast': (88, 0),
 'pumpkin': (86, 0), 'cake': (92, 0), 'candle_cake': (92, 0), 'raw_copper_block': (159, 1),
}

AIR = {'air', 'cave_air', 'void_air', 'light', 'structure_void'}
WATER_PLANTS = {'seagrass', 'tall_seagrass', 'kelp', 'kelp_plant', 'bubble_column'}
CORAL_WOOL = {'tube': 11, 'brain': 6, 'bubble': 2, 'fire': 14, 'horn': 4}
CORAL_FLOWER = {'tube': (38, 1), 'brain': (38, 7), 'bubble': (38, 2), 'fire': (38, 4), 'horn': (37, 0)}
RAILS = {'north_south': 0, 'east_west': 1, 'ascending_east': 2, 'ascending_west': 3, 'ascending_north': 4,
         'ascending_south': 5, 'south_east': 6, 'south_west': 7, 'north_west': 8, 'north_east': 9}
DOUBLE_PLANTS = {'sunflower': 0, 'lilac': 1, 'tall_grass': 2, 'large_fern': 3, 'rose_bush': 4, 'peony': 5,
                 'pitcher_plant': 4}
HEADS = {'skeleton': 0, 'wither_skeleton': 1, 'zombie': 2, 'player': 3, 'creeper': 4, 'dragon': 1, 'piglin': 2}

def _vine(p):
    return (1 if _t(p, 'south') else 0) | (2 if _t(p, 'west') else 0) | (4 if _t(p, 'north') else 0) | (8 if _t(p, 'east') else 0)

def _mush(p):
    f = [p.get(k, 'true') == 'true' for k in ('up', 'down', 'north', 'south', 'west', 'east')]
    if all(f): return 14
    if not any(f): return 0
    u, d, n, s, w, e = f
    if u and not d:
        return {(1, 0, 1, 0): 1, (1, 0, 0, 0): 2, (1, 0, 0, 1): 3, (0, 0, 1, 0): 4, (0, 0, 0, 0): 5,
                (0, 0, 0, 1): 6, (0, 1, 1, 0): 7, (0, 1, 0, 0): 8, (0, 1, 0, 1): 9}.get((n, s, w, e), 14)
    return 14

def _torch(n_id, p, wall):
    return (n_id, _TO(p.get('facing', 'north')) if wall else 5)

def _lever_btn(bid, p, lever):
    face = p.get('face', 'wall'); f = p.get('facing', 'north')
    if face == 'floor': m = (5 if f in ('north', 'south') else 6) if lever else 5
    elif face == 'ceiling': m = (7 if f in ('north', 'south') else 0) if lever else 0
    else: m = _TO(f)
    return (bid, m + (8 if _t(p, 'powered') else 0))

def _door(bid, p):
    if p.get('half') == 'upper':
        return (bid, 8 + (1 if p.get('hinge') == 'right' else 0) + (2 if _t(p, 'powered') else 0))
    return (bid, _DF(p.get('facing', 'east')) + (4 if _t(p, 'open') else 0))

def _trapdoor(bid, p):
    return (bid, _TD(p.get('facing', 'north')) + (4 if _t(p, 'open') else 0) + (8 if p.get('half') == 'top' else 0))

def _rail(bid, p, simple):
    s = RAILS.get(p.get('shape', 'north_south'), 0)
    if simple:
        if s > 5: s = 0
        s += 8 if _t(p, 'powered') else 0
    return (bid, s)

def _liquid(src, flow, p):
    lv = _i(p, 'level')
    return (src, 0) if lv == 0 else (flow, lv & 15)

def _hor_wall(p):
    f = p.get('facing', 'north')
    return _W(f) if f in ('north', 'south', 'west', 'east') else 2

SPECIAL = {
 'water': lambda p: _liquid(9, 8, p), 'lava': lambda p: _liquid(11, 10, p),
 'torch': lambda p: (50, 5), 'soul_torch': lambda p: (50, 5), 'copper_torch': lambda p: (50, 5),
 'wall_torch': lambda p: _torch(50, p, True), 'soul_wall_torch': lambda p: _torch(50, p, True),
 'copper_wall_torch': lambda p: _torch(50, p, True),
 'redstone_torch': lambda p: (76 if p.get('lit', 'true') == 'true' else 75, 5),
 'redstone_wall_torch': lambda p: (76 if p.get('lit', 'true') == 'true' else 75, _TO(p.get('facing', 'north'))),
 'end_rod': lambda p: (50, 5) if p.get('facing', 'up') in ('up', 'down') else (50, _TO(p.get('facing'))),
 'lever': lambda p: _lever_btn(69, p, True),
 'rail': lambda p: _rail(66, p, False), 'powered_rail': lambda p: _rail(27, p, True),
 'detector_rail': lambda p: _rail(28, p, True), 'activator_rail': lambda p: _rail(157, p, True),
 'chest': lambda p: (54, _W(p.get('facing'))), 'trapped_chest': lambda p: (146, _W(p.get('facing'))),
 'ender_chest': lambda p: (130, _W(p.get('facing'))), 'barrel': lambda p: (54, _hor_wall(p)),
 'furnace': lambda p: (62 if _t(p, 'lit') else 61, _W(p.get('facing'))),
 'smoker': lambda p: (62 if _t(p, 'lit') else 61, _W(p.get('facing'))),
 'blast_furnace': lambda p: (62 if _t(p, 'lit') else 61, _W(p.get('facing'))),
 'dispenser': lambda p: (23, _D(p.get('facing')) + (8 if _t(p, 'triggered') else 0)),
 'dropper': lambda p: (158, _D(p.get('facing')) + (8 if _t(p, 'triggered') else 0)),
 'crafter': lambda p: (158, _D(p.get('orientation', 'north_up').split('_')[0])),
 'observer': lambda p: (158, _D(p.get('facing'))),
 'hopper': lambda p: (154, _D(p.get('facing', 'down')) + (8 if p.get('enabled', 'true') == 'false' else 0)),
 'piston': lambda p: (33, _D(p.get('facing')) + (8 if _t(p, 'extended') else 0)),
 'sticky_piston': lambda p: (29, _D(p.get('facing')) + (8 if _t(p, 'extended') else 0)),
 'piston_head': lambda p: (34, _D(p.get('facing')) + (8 if p.get('type') == 'sticky' else 0)),
 'moving_piston': lambda p: (36, _D(p.get('facing'))),
 'ladder': lambda p: (65, _W(p.get('facing'))),
 'carved_pumpkin': lambda p: (86, _H(p.get('facing'))), 'jack_o_lantern': lambda p: (91, _H(p.get('facing'))),
 'end_portal_frame': lambda p: (120, _H(p.get('facing')) + (4 if _t(p, 'eye') else 0)),
 'anvil': lambda p: (145, _H(p.get('facing'))), 'chipped_anvil': lambda p: (145, _H(p.get('facing')) + 4),
 'damaged_anvil': lambda p: (145, _H(p.get('facing')) + 8), 'grindstone': lambda p: (145, _H(p.get('facing'))),
 'cocoa': lambda p: (127, _H(p.get('facing')) + (min(_i(p, 'age'), 2) << 2)),
 'tripwire_hook': lambda p: (131, _H(p.get('facing')) + (4 if _t(p, 'attached') else 0) + (8 if _t(p, 'powered') else 0)),
 'tripwire': lambda p: (132, (1 if _t(p, 'powered') else 0) + (4 if _t(p, 'attached') else 0) + (8 if _t(p, 'disarmed') else 0)),
 'repeater': lambda p: (94 if _t(p, 'powered') else 93, _H(p.get('facing')) + ((max(1, min(4, _i(p, 'delay', 1))) - 1) << 2)),
 'comparator': lambda p: (150 if _t(p, 'powered') else 149, _H(p.get('facing')) + (4 if p.get('mode') == 'subtract' else 0) + (8 if _t(p, 'powered') else 0)),
 'daylight_detector': lambda p: (178 if _t(p, 'inverted') else 151, _i(p, 'power') & 15),
 'redstone_wire': lambda p: (55, _i(p, 'power') & 15),
 'redstone_lamp': lambda p: (124 if _t(p, 'lit') else 123, 0), 'copper_bulb': lambda p: (124 if _t(p, 'lit') else 123, 0),
 'redstone_ore': lambda p: (74 if _t(p, 'lit') else 73, 0), 'deepslate_redstone_ore': lambda p: (74 if _t(p, 'lit') else 73, 0),
 'note_block': lambda p: (25, 0),
 'cake': lambda p: (92, _i(p, 'bites') & 7),
 'snow': lambda p: (78, max(0, min(7, _i(p, 'layers', 1) - 1))),
 'farmland': lambda p: (60, _i(p, 'moisture') & 7),
 'wheat': lambda p: (59, _i(p, 'age') & 7), 'carrots': lambda p: (141, _i(p, 'age') & 7),
 'potatoes': lambda p: (142, _i(p, 'age') & 7), 'beetroots': lambda p: (141, [0, 2, 4, 7][_i(p, 'age') & 3]),
 'torchflower_crop': lambda p: (59, _i(p, 'age') * 3 & 7), 'pitcher_crop': lambda p: (59, min(7, _i(p, 'age') * 2)),
 'nether_wart': lambda p: (115, _i(p, 'age') & 3),
 'pumpkin_stem': lambda p: (104, _i(p, 'age') & 7), 'melon_stem': lambda p: (105, _i(p, 'age') & 7),
 'attached_pumpkin_stem': lambda p: (104, 7), 'attached_melon_stem': lambda p: (105, 7),
 'cactus': lambda p: (81, _i(p, 'age') & 15), 'sugar_cane': lambda p: (83, _i(p, 'age') & 15),
 'fire': lambda p: (51, _i(p, 'age') & 15), 'soul_fire': lambda p: (51, 0),
 'vine': lambda p: (106, _vine(p)), 'glow_lichen': lambda p: (106, _vine(p)), 'sculk_vein': lambda p: (106, _vine(p)),
 'brown_mushroom_block': lambda p: (99, _mush(p)), 'red_mushroom_block': lambda p: (100, _mush(p)),
 'mushroom_stem': lambda p: (99, 15 if all(p.get(k, 'true') == 'true' for k in ('up', 'down')) else 10),
 'hay_block': lambda p: (170, _AX(p.get('axis'))), 'bamboo_block': lambda p: (170, _AX(p.get('axis'))),
 'stripped_bamboo_block': lambda p: (170, _AX(p.get('axis'))),
 'bone_block': lambda p: (155, _QAX(p.get('axis'))), 'quartz_pillar': lambda p: (155, _QAX(p.get('axis'))),
 'nether_portal': lambda p: (90, 1 if p.get('axis', 'x') == 'x' else 2),
 'cauldron': lambda p: (118, 0), 'water_cauldron': lambda p: (118, min(3, _i(p, 'level', 3))),
 'powder_snow_cauldron': lambda p: (118, min(3, _i(p, 'level', 3))), 'lava_cauldron': lambda p: (118, 3),
 'brewing_stand': lambda p: (117, (1 if _t(p, 'has_bottle_0') else 0) + (2 if _t(p, 'has_bottle_1') else 0) + (4 if _t(p, 'has_bottle_2') else 0)),
 'sea_pickle': lambda p: (9, 0) if p.get('waterlogged', 'true') == 'true' else (40, 0),
 'light_weighted_pressure_plate': lambda p: (147, _i(p, 'power') & 15),
 'heavy_weighted_pressure_plate': lambda p: (148, _i(p, 'power') & 15),
}

def _stairs_id(n):
    w = wood_of(n)
    if w is not None: return [53, 134, 135, 136, 163, 164][w]
    if 'red_sandstone' in n: return 180
    if 'sandstone' in n: return 128
    if 'nether_brick' in n or 'blackstone' in n: return 114
    if 'quartz' in n or 'purpur' in n: return 156
    if 'copper' in n: return 109 if ('oxidized' in n or 'weathered' in n) else 108
    if 'brick' in n and any(k in n for k in ('stone', 'deepslate', 'tuff', 'prismarine')): return 109
    if 'tile' in n or 'prismarine' in n: return 109
    if 'brick' in n: return 108
    return 67

def _slab_info(n):
    if n.startswith('petrified'): return (44, 2, 43, 2)
    w = wood_of(n)
    if w is not None: return (126, w, 125, w)
    if 'red_sandstone' in n: return (182, 0, 181, 0)
    if 'sandstone' in n: return (44, 1, 43, 1)
    if 'smooth_stone' in n: return (44, 0, 43, 8)
    if 'cobble' in n: return (44, 3, 43, 3)
    if 'nether_brick' in n or 'blackstone' in n: return (44, 6, 43, 6)
    if 'quartz' in n or 'purpur' in n: return (44, 7, 43, 7)
    if 'copper' in n or 'mud_brick' in n or 'resin' in n or n == 'brick_slab': return (44, 4, 43, 4)
    if 'brick' in n or 'tile' in n or 'prismarine' in n: return (44, 5, 43, 5)
    return (44, 0, 43, 0)

def _copper(n, p):
    ox = 'weathered' in n or 'oxidized' in n
    base = (168, 0) if ox else (159, 1)
    if n.endswith('_trapdoor'): return _trapdoor(167, p)
    if n.endswith('_door'): return _door(71, p)
    if n.endswith('_bulb'): return (124 if _t(p, 'lit') else 123, 0)
    if n.endswith(('_grate', '_bars', '_chain')): return (101, 0)
    if n.endswith('_lantern'): return (89, 0)
    if n.endswith('_wall_torch'): return _torch(50, p, True)
    if n.endswith('_torch'): return (50, 5)
    if n.endswith('_chest'): return (54, _W(p.get('facing')))
    if n.endswith('_stairs'): return (_stairs_id(n), _ST(p.get('facing')) + (4 if p.get('half') == 'top' else 0))
    if n.endswith('_slab'):
        s, m, d, dm = _slab_info(n)
        t = p.get('type', 'bottom')
        return (d, dm) if t == 'double' else (s, m + (8 if t == 'top' else 0))
    return base

def _conv(n, p, o):
    if n in AIR: return (0, 0)
    if n.startswith('waxed_'): n = n[6:]
    if n in WATER_PLANTS: return (9, 0)
    if 'coral' in n:
        dead = n.startswith('dead_')
        kind = n[5:].split('_')[0] if dead else n.split('_')[0]
        if n.endswith('_block'): return (35, 8) if dead else (35, CORAL_WOOL.get(kind, 0))
        if p.get('waterlogged', 'true') == 'true': return (9, 0)
        return (32, 0) if dead else CORAL_FLOWER.get(kind, (38, 0))
    f = SPECIAL.get(n)
    if f: return f(p)
    if n in STATIC: return STATIC[n]
    if n in DOUBLE_PLANTS: return (175, 8 if p.get('half') == 'upper' else DOUBLE_PLANTS[n])
    if 'copper' in n: return _copper(n, p)
    g = p.get
    if n.endswith('_stairs'):
        return (_stairs_id(n), _ST(g('facing')) + (4 if g('half') == 'top' else 0))
    if n.endswith('_slab'):
        s, m, d, dm = _slab_info(n); t = g('type', 'bottom')
        return (d, dm) if t == 'double' else (s, m + (8 if t == 'top' else 0))
    if n.endswith('_wall') and not n.endswith(('_hanging_sign_wall',)):
        if 'nether_brick' in n or 'blackstone' in n: return (113, 0)
        return (139, 1 if 'mossy' in n else 0)
    if n.endswith('_fence_gate'):
        w = wood_of(n) or 0
        return ([107, 183, 184, 185, 187, 186][w], _H(g('facing')) + (4 if _t(p, 'open') else 0))
    if n.endswith('_fence'):
        if 'nether' in n: return (113, 0)
        return ([85, 188, 189, 190, 192, 191][wood_of(n) or 0], 0)
    if n.endswith('_trapdoor'):
        return _trapdoor(167 if 'iron' in n else 96, p)
    if n.endswith('_door'):
        if 'iron' in n: return _door(71, p)
        return _door([64, 193, 194, 195, 196, 197][wood_of(n) or 0], p)
    if n.endswith('_button'):
        return _lever_btn(143 if wood_of(n) is not None else 77, p, False)
    if n.endswith('_pressure_plate'):
        return (72 if wood_of(n) is not None else 70, 1 if _t(p, 'powered') else 0)
    if n.endswith('_wall_hanging_sign') or n.endswith('_wall_sign'): return (68, _W(g('facing')))
    if n.endswith('_hanging_sign') or n.endswith('_sign'): return (63, _i(p, 'rotation') & 15)
    if n.endswith('_wall_banner'): return (177, _W(g('facing')))
    if n.endswith('_banner'): return (176, _i(p, 'rotation') & 15)
    if n.endswith('_bed'):
        return (26, _H(g('facing')) + (8 if g('part') == 'head' else 0) + (4 if _t(p, 'occupied') else 0))
    if n.endswith(('_skull', '_head')):
        return (144, _W(g('facing')) if '_wall_' in n else 1)
    if 'shulker_box' in n: return (54, _hor_wall(p))
    if n == 'candle' or n.endswith('_candle'): return (50, 5)
    if n.endswith('_candle_cake'): return (92, 0)
    c = color_of(n)
    if c is not None:
        if n.endswith('_wool'): return (35, c)
        if n.endswith('_carpet'): return (171, c)
        if n.endswith('_stained_glass_pane'): return (160, c)
        if n.endswith('_stained_glass'): return (95, c)
        if n.endswith('_terracotta'): return (159, c)
        if n.endswith('_concrete') or n.endswith('_concrete_powder'):
            return (35, c) if o.get('concrete_wool', True) else (159, c)
    if n.endswith('_leaves'):
        if n.startswith('cherry'): return (35, 6)
        w = wood_of(n) or 0
        nd = 4 if (o.get('leaves_persist', True) or _t(p, 'persistent')) else 0
        return (18, w + nd) if w < 4 else (161, w - 4 + nd)
    if n.endswith(('_log', '_wood', '_stem', '_hyphae')):
        w = wood_of(n)
        if w is not None:
            m = 12 if n.endswith(('_wood', '_hyphae')) else _AX(g('axis'))
            return (17, w + m) if w < 4 else (162, w - 4 + m)
    if n.endswith('_planks'): return (5, wood_of(n) or 0)
    if n.endswith('_sapling') or n == 'mangrove_propagule':
        return (6, (wood_of(n) or 0) + (8 if _i(p, 'stage') else 0))
    if n.startswith('potted_') or n == 'flower_pot': return (140, 0)
    return None

FALLBACK = [('stairs', (67, 0)), ('slab', (44, 0)), ('fence', (85, 0)), ('trapdoor', (96, 0)), ('door', (64, 0)),
            ('pane', (102, 0)), ('glass', (20, 0)), ('leaves', (18, 4)), ('log', (17, 0)), ('wood', (17, 12)),
            ('plank', (5, 0)), ('wool', (35, 0)), ('carpet', (171, 0)), ('terracotta', (172, 0)), ('concrete', (35, 0)),
            ('brick', (98, 0)), ('tile', (98, 0)), ('ore', (16, 0)), ('sandstone', (24, 0)), ('sand', (12, 0)),
            ('gravel', (13, 0)), ('dirt', (3, 0)), ('grass', (31, 1)), ('flower', (38, 0)), ('tulip', (38, 4)),
            ('mushroom', (39, 0)), ('torch', (50, 5)), ('lantern', (89, 0)), ('lamp', (123, 0)), ('light', (89, 0)),
            ('rail', (66, 0)), ('button', (77, 5)), ('sign', (63, 0)), ('banner', (176, 0)), ('bed', (26, 0)),
            ('chest', (54, 2)), ('box', (54, 2)), ('ice', (79, 0)), ('snow', (80, 0)), ('deepslate', (4, 0)),
            ('cobble', (4, 0)), ('obsidian', (49, 0)), ('quartz', (155, 0)), ('prismarine', (168, 0)),
            ('nether', (87, 0)), ('end_', (121, 0)), ('vine', (106, 0)), ('root', (106, 0)), ('wall', (139, 0)),
            ('bars', (101, 0)), ('chain', (101, 0)), ('stone', (1, 0))]

def parse_state(s):
    if '[' in s:
        name, rest = s.split('[', 1)
        props = dict(kv.split('=', 1) for kv in rest.rstrip(']').split(',') if '=' in kv)
    else:
        name, props = s, {}
    name = name.strip().lower()
    return name, props

CUSTOM = {}

def load_custom():
    CUSTOM.clear()
    if not os.path.exists(CUSTOM_MAP_FILE):
        try:
            with open(CUSTOM_MAP_FILE, 'w', encoding='utf-8') as f:
                json.dump({"_info": "Wpisz wlasne zamiany: \"minecraft:nazwa_bloku\": \"id:data\" (np. \"minecraft:cherry_leaves\": \"18:4\")",
                           "minecraft:przyklad_bloku": "1:0"}, f, indent=2, ensure_ascii=False)
        except Exception: pass
        return
    try:
        with open(CUSTOM_MAP_FILE, encoding='utf-8') as f:
            for k, v in json.load(f).items():
                if k.startswith('_') or 'przyklad' in k: continue
                a = str(v).split(':')
                CUSTOM[k.lower() if ':' in k else 'minecraft:' + k.lower()] = (int(a[0]) & 255, int(a[1]) & 15 if len(a) > 1 else 0)
    except Exception as e:
        print("Blad wlasnych mapowan:", e)

def convert_block(state, o):
    """-> (id, data, flag) flag: '' dokladnie/zamiennik, 'C' wlasne, '?' nieznany (zgadniety)"""
    name, props = parse_state(state)
    if state.lower() in CUSTOM: return CUSTOM[state.lower()] + ('C',)
    if name in CUSTOM: return CUSTOM[name] + ('C',)
    n = name.split(':', 1)[1] if ':' in name else name
    try:
        r = _rich(n, props) if TARGET >= 9 else None
        if r is None: r = _conv(n, props, o)
    except Exception:
        r = None
    if r is not None:
        bid, m = r[0] & 255, r[1] & 15
        if TARGET <= 7: bid, m = down7(bid, m, n)
        return (bid, m, '')
    for k, v in FALLBACK:
        if k in n:
            return (down7(v[0], v[1], n) if TARGET <= 7 else v) + ('?',)
    return (1, 0, '?')

# ===================================================== WERSJA DOCELOWA =====
# poziom = druga liczba wersji: 7 -> 1.7.10, 8 -> 1.8.x, 9 -> 1.9.x ... 12 -> 1.12.x (wszystkie: stare ID bloków)
TARGETS = [(7, '1.7.10'), (8, '1.8.x'), (9, '1.9.x'), (10, '1.10.x'), (11, '1.11.x'), (12, '1.12.x')]
TARGET_LABEL = dict(TARGETS)
TARGET_SHORT = {7: '1.7.10', 8: '1.8', 9: '1.9', 10: '1.10', 11: '1.11', 12: '1.12'}
DATAVER = {9: 184, 10: 512, 11: 922, 12: 1343}
VERNAME = {7: '1.7.10', 8: '1.8.9', 9: '1.9.4', 10: '1.10.2', 11: '1.11.2', 12: '1.12.2'}
TARGET = 8
def set_target(v):
    global TARGET
    TARGET = max(7, min(12, int(v)))

def _rich(n, p):
    """Bloki, które istnieją natywnie w 1.9–1.12 (zamiast zamienników z 1.8)."""
    L = TARGET
    if n.startswith('waxed_'): return None
    if L >= 9:
        if n == 'purpur_block': return (201, 0)
        if n == 'purpur_pillar': return (202, _AX(p.get('axis')))
        if n == 'purpur_stairs': return (203, _ST(p.get('facing')) + (4 if p.get('half') == 'top' else 0))
        if n == 'purpur_slab':
            t = p.get('type', 'bottom'); return (204, 0) if t == 'double' else (205, 8 if t == 'top' else 0)
        if n == 'end_stone_bricks': return (206, 0)
        if n == 'end_rod': return (198, _D(p.get('facing', 'up')))
        if n == 'chorus_plant': return (199, 0)
        if n == 'chorus_flower': return (200, _i(p, 'age') & 7)
        if n == 'beetroots': return (207, _i(p, 'age') & 3)
        if n in ('dirt_path', 'grass_path'): return (208, 0)
        if n == 'end_gateway': return (209, 0)
        if n in ('command_block', 'repeating_command_block', 'chain_command_block'):
            bid = {'command_block': 137, 'repeating_command_block': 210, 'chain_command_block': 211}[n]
            return (bid, _D(p.get('facing', 'up')) + (8 if _t(p, 'conditional') else 0))
        if n == 'frosted_ice': return (212, _i(p, 'age') & 3)
        if n == 'structure_block': return (255, {'save': 0, 'load': 1, 'corner': 2, 'data': 3}.get(p.get('mode', 'data'), 3))
    if L >= 10:
        if n == 'magma_block': return (213, 0)
        if n == 'nether_wart_block': return (214, 0)
        if n == 'red_nether_bricks': return (215, 0)
        if n == 'bone_block': return (216, _AX(p.get('axis')))
        if n == 'structure_void': return (217, 0)
    if L >= 11:
        if n == 'observer': return (218, _D(p.get('facing', 'north')) + (8 if _t(p, 'powered') else 0))
        if 'shulker_box' in n:
            c = color_of(n); return (219 + (10 if c is None else c), _D(p.get('facing', 'up')))
    if L >= 12:
        c = color_of(n)
        if c is not None:
            if n.endswith('_glazed_terracotta'): return (235 + c, _H(p.get('facing')))
            if n.endswith('_concrete'): return (251, c)
            if n.endswith('_concrete_powder'): return (252, c)
    return None

def down7(bid, m, n=''):
    """1.7.10 nie ma bloków dodanych w 1.8 -> najbliższe odpowiedniki."""
    if bid == 1 and m: return (1, 0)
    if bid == 19 and m: return (19, 0)
    if bid == 165: return (35, 5)
    if bid == 166: return (20, 0)
    if bid == 167: return (96, m)
    if bid == 168: return (159, 11 if m == 2 else 9)
    if bid == 169: return (89, 0)
    if bid in (176, 177):
        c = color_of(n); return (35, c if c is not None else 0)
    if bid == 178: return (151, m)
    if bid == 179: return (24, m)
    if bid == 180: return (128, m)
    if bid == 181: return (43, 1)
    if bid == 182: return (44, 1 | (m & 8))
    if 183 <= bid <= 187: return (107, m)
    if 188 <= bid <= 192: return (85, 0)
    if 193 <= bid <= 197: return (64, m)
    return (bid, m)

LEGACY_COLORS = ['white', 'orange', 'magenta', 'light_blue', 'yellow', 'lime', 'pink', 'gray', 'silver', 'cyan',
                 'purple', 'blue', 'brown', 'green', 'red', 'black']

B18 = ("air stone grass dirt cobblestone planks sapling bedrock flowing_water water flowing_lava lava sand gravel "
       "gold_ore iron_ore coal_ore log leaves sponge glass lapis_ore lapis_block dispenser sandstone noteblock bed "
       "golden_rail detector_rail sticky_piston web tallgrass deadbush piston piston_head wool piston_extension "
       "yellow_flower red_flower brown_mushroom red_mushroom gold_block iron_block double_stone_slab stone_slab "
       "brick_block tnt bookshelf mossy_cobblestone obsidian torch fire mob_spawner oak_stairs chest redstone_wire "
       "diamond_ore diamond_block crafting_table wheat farmland furnace lit_furnace standing_sign wooden_door ladder "
       "rail stone_stairs wall_sign lever stone_pressure_plate iron_door wooden_pressure_plate redstone_ore "
       "lit_redstone_ore unlit_redstone_torch redstone_torch stone_button snow_layer ice snow cactus clay reeds "
       "jukebox fence pumpkin netherrack soul_sand glowstone portal lit_pumpkin cake unpowered_repeater "
       "powered_repeater stained_glass trapdoor monster_egg stonebrick brown_mushroom_block red_mushroom_block "
       "iron_bars glass_pane melon_block pumpkin_stem melon_stem vine fence_gate brick_stairs stone_brick_stairs "
       "mycelium waterlily nether_brick nether_brick_fence nether_brick_stairs nether_wart enchanting_table "
       "brewing_stand cauldron end_portal end_portal_frame end_stone dragon_egg redstone_lamp lit_redstone_lamp "
       "double_wooden_slab wooden_slab cocoa sandstone_stairs emerald_ore ender_chest tripwire_hook tripwire "
       "emerald_block spruce_stairs birch_stairs jungle_stairs command_block beacon cobblestone_wall flower_pot "
       "carrots potatoes wooden_button skull anvil trapped_chest light_weighted_pressure_plate "
       "heavy_weighted_pressure_plate unpowered_comparator powered_comparator daylight_detector redstone_block "
       "quartz_ore hopper quartz_block quartz_stairs activator_rail dropper stained_hardened_clay stained_glass_pane "
       "leaves2 log2 acacia_stairs dark_oak_stairs slime barrier iron_trapdoor prismarine sea_lantern hay_block "
       "carpet hardened_clay coal_block packed_ice double_plant standing_banner wall_banner "
       "daylight_detector_inverted red_sandstone red_sandstone_stairs double_stone_slab2 stone_slab2 "
       "spruce_fence_gate birch_fence_gate jungle_fence_gate dark_oak_fence_gate acacia_fence_gate spruce_fence "
       "birch_fence jungle_fence dark_oak_fence acacia_fence spruce_door birch_door jungle_door acacia_door "
       "dark_oak_door").split()
B18 += (['end_rod', 'chorus_plant', 'chorus_flower', 'purpur_block', 'purpur_pillar', 'purpur_stairs',
         'purpur_double_slab', 'purpur_slab', 'end_bricks', 'beetroots', 'grass_path', 'end_gateway',
         'repeating_command_block', 'chain_command_block', 'frosted_ice', 'magma', 'nether_wart_block',
         'red_nether_brick', 'bone_block', 'structure_void', 'observer'] +
        [c + '_shulker_box' for c in LEGACY_COLORS] + [c + '_glazed_terracotta' for c in LEGACY_COLORS] +
        ['concrete', 'concrete_powder', 'air', 'air', 'structure_block'])

# ======================================================== PRZEDMIOTY =======
ITEMS18 = set("""iron_shovel iron_pickaxe iron_axe flint_and_steel apple bow arrow coal diamond iron_ingot gold_ingot
iron_sword wooden_sword wooden_shovel wooden_pickaxe wooden_axe stone_sword stone_shovel stone_pickaxe stone_axe
diamond_sword diamond_shovel diamond_pickaxe diamond_axe stick bowl mushroom_stew golden_sword golden_shovel
golden_pickaxe golden_axe string feather gunpowder wooden_hoe stone_hoe iron_hoe diamond_hoe golden_hoe wheat_seeds
wheat bread leather_helmet leather_chestplate leather_leggings leather_boots chainmail_helmet chainmail_chestplate
chainmail_leggings chainmail_boots iron_helmet iron_chestplate iron_leggings iron_boots diamond_helmet
diamond_chestplate diamond_leggings diamond_boots golden_helmet golden_chestplate golden_leggings golden_boots flint
porkchop cooked_porkchop painting golden_apple bucket water_bucket lava_bucket minecart saddle redstone snowball
leather milk_bucket brick clay_ball paper book slime_ball chest_minecart furnace_minecart egg compass fishing_rod
clock glowstone_dust cake cookie filled_map shears pumpkin_seeds melon_seeds beef cooked_beef chicken
cooked_chicken rotten_flesh ender_pearl blaze_rod ghast_tear gold_nugget nether_wart potion glass_bottle spider_eye
fermented_spider_eye blaze_powder magma_cream brewing_stand cauldron ender_eye experience_bottle fire_charge
writable_book written_book emerald item_frame flower_pot carrot potato baked_potato poisonous_potato map
golden_carrot carrot_on_a_stick nether_star pumpkin_pie enchanted_book comparator quartz tnt_minecart
hopper_minecart prismarine_shard prismarine_crystals rabbit cooked_rabbit rabbit_stew rabbit_foot rabbit_hide
armor_stand iron_horse_armor golden_horse_armor diamond_horse_armor lead name_tag command_block_minecart mutton
cooked_mutton spruce_door birch_door jungle_door acacia_door dark_oak_door repeater iron_door bone sugar""".split())

DYE = {'ink_sac': 0, 'black_dye': 0, 'red_dye': 1, 'green_dye': 2, 'cocoa_beans': 3, 'brown_dye': 3,
       'lapis_lazuli': 4, 'blue_dye': 4, 'purple_dye': 5, 'cyan_dye': 6, 'light_gray_dye': 7, 'gray_dye': 8,
       'pink_dye': 9, 'lime_dye': 10, 'yellow_dye': 11, 'light_blue_dye': 12, 'magenta_dye': 13, 'orange_dye': 14,
       'bone_meal': 15, 'white_dye': 15}
ITEM_MAP = {'sugar_cane': ('reeds', 0), 'cod': ('fish', 0), 'salmon': ('fish', 1), 'tropical_fish': ('fish', 2),
            'pufferfish': ('fish', 3), 'cooked_cod': ('cooked_fish', 0), 'cooked_salmon': ('cooked_fish', 1),
            'melon_slice': ('melon', 0), 'glistering_melon_slice': ('speckled_melon', 0),
            'enchanted_golden_apple': ('golden_apple', 1), 'firework_rocket': ('fireworks', 0),
            'firework_star': ('firework_charge', 0), 'nether_brick': ('netherbrick', 0), 'crossbow': ('bow', 0),
            'recovery_compass': ('compass', 0), 'suspicious_stew': ('mushroom_stew', 0),
            'beetroot_soup': ('mushroom_stew', 0), 'turtle_helmet': ('leather_helmet', 0), 'charcoal': ('coal', 1),
            'oak_door': ('wooden_door', 0), 'glow_item_frame': ('item_frame', 0), 'splash_potion': ('potion', 16384),
            'lingering_potion': ('potion', 16384), 'tipped_arrow': ('arrow', 0), 'spectral_arrow': ('arrow', 0),
            'netherite_ingot': ('diamond', 0), 'beetroot_seeds': ('wheat_seeds', 0), 'raw_iron': (15, 0),
            'raw_gold': (14, 0), 'redstone': ('redstone', 0)}
RECORDS = {'13', 'cat', 'blocks', 'chirp', 'far', 'mall', 'mellohi', 'stal', 'strad', 'ward', '11', 'wait'}
EGGS = {'creeper': 50, 'skeleton': 51, 'spider': 52, 'zombie': 54, 'slime': 55, 'ghast': 56, 'zombified_piglin': 57,
        'enderman': 58, 'cave_spider': 59, 'silverfish': 60, 'blaze': 61, 'magma_cube': 62, 'bat': 65, 'witch': 66,
        'endermite': 67, 'guardian': 68, 'pig': 90, 'sheep': 91, 'cow': 92, 'chicken': 93, 'squid': 94, 'wolf': 95,
        'mooshroom': 96, 'ocelot': 98, 'cat': 98, 'horse': 100, 'rabbit': 101, 'villager': 120}
ENCH = {'protection': 0, 'fire_protection': 1, 'feather_falling': 2, 'blast_protection': 3,
        'projectile_protection': 4, 'respiration': 5, 'aqua_affinity': 6, 'thorns': 7, 'depth_strider': 8,
        'sharpness': 16, 'smite': 17, 'bane_of_arthropods': 18, 'knockback': 19, 'fire_aspect': 20, 'looting': 21,
        'efficiency': 32, 'silk_touch': 33, 'unbreaking': 34, 'fortune': 35, 'power': 48, 'punch': 49, 'flame': 50,
        'infinity': 51, 'luck_of_the_sea': 61, 'lure': 62}
NO_BLOCK_ITEM = {0, 8, 9, 10, 11, 26, 34, 36, 51, 55, 59, 62, 63, 64, 68, 71, 74, 75, 83, 90, 92, 93, 94, 104,
                 105, 115, 117, 118, 119, 124, 127, 132, 140, 141, 142, 144, 149, 150, 176, 177, 178, 193, 194,
                 195, 196, 197}

NO_BLOCK_ITEM |= {204, 207, 209, 212, 253, 254}
ITEMS_NEW = {9: {'shield', 'elytra', 'spectral_arrow', 'tipped_arrow', 'beetroot', 'beetroot_seeds', 'beetroot_soup',
                 'dragon_breath', 'splash_potion', 'lingering_potion', 'end_crystal', 'chorus_fruit',
                 'popped_chorus_fruit', 'spruce_boat', 'birch_boat', 'jungle_boat', 'acacia_boat', 'dark_oak_boat'},
             11: {'totem_of_undying', 'shulker_shell', 'iron_nugget'}, 12: {'knowledge_book'}}
def _native_item(n):
    return any(n in s for L, s in ITEMS_NEW.items() if TARGET >= L)

# numeryczne ID przedmiotów dla 1.7.10 (1.7.10 nie czyta tekstowych ID)
_IN = ("iron_shovel iron_pickaxe iron_axe flint_and_steel apple bow arrow coal diamond iron_ingot gold_ingot "
       "iron_sword wooden_sword wooden_shovel wooden_pickaxe wooden_axe stone_sword stone_shovel stone_pickaxe "
       "stone_axe diamond_sword diamond_shovel diamond_pickaxe diamond_axe stick bowl mushroom_stew golden_sword "
       "golden_shovel golden_pickaxe golden_axe string feather gunpowder wooden_hoe stone_hoe iron_hoe diamond_hoe "
       "golden_hoe wheat_seeds wheat bread leather_helmet leather_chestplate leather_leggings leather_boots "
       "chainmail_helmet chainmail_chestplate chainmail_leggings chainmail_boots iron_helmet iron_chestplate "
       "iron_leggings iron_boots diamond_helmet diamond_chestplate diamond_leggings diamond_boots golden_helmet "
       "golden_chestplate golden_leggings golden_boots flint porkchop cooked_porkchop painting golden_apple sign "
       "wooden_door bucket water_bucket lava_bucket minecart saddle iron_door redstone snowball boat leather "
       "milk_bucket brick clay_ball reeds paper book slime_ball chest_minecart furnace_minecart egg compass "
       "fishing_rod clock glowstone_dust fish cooked_fish dye bone sugar cake bed repeater cookie filled_map shears "
       "melon pumpkin_seeds melon_seeds beef cooked_beef chicken cooked_chicken rotten_flesh ender_pearl blaze_rod "
       "ghast_tear gold_nugget nether_wart potion glass_bottle spider_eye fermented_spider_eye blaze_powder "
       "magma_cream brewing_stand cauldron ender_eye speckled_melon spawn_egg experience_bottle fire_charge "
       "writable_book written_book emerald item_frame flower_pot carrot potato baked_potato poisonous_potato map "
       "golden_carrot skull carrot_on_a_stick nether_star pumpkin_pie fireworks firework_charge enchanted_book "
       "comparator netherbrick quartz tnt_minecart hopper_minecart").split()
ITEM_NUM = {nm: 256 + i for i, nm in enumerate(_IN)}
ITEM_NUM.update({'iron_horse_armor': 417, 'golden_horse_armor': 418, 'diamond_horse_armor': 419, 'lead': 420,
                 'name_tag': 421, 'command_block_minecart': 422, 'spruce_door': 324, 'birch_door': 324,
                 'jungle_door': 324, 'acacia_door': 324, 'dark_oak_door': 324, 'mutton': 319, 'cooked_mutton': 320,
                 'rabbit': 365, 'cooked_rabbit': 366, 'rabbit_stew': 282, 'prismarine_shard': 406,
                 'prismarine_crystals': 348})
for _k, _r in enumerate(['13', 'cat', 'blocks', 'chirp', 'far', 'mall', 'mellohi', 'stal', 'strad', 'ward', '11', 'wait']):
    ITEM_NUM['record_' + _r] = 2256 + _k

def _item_lookup(n, dmg):
    if TARGET >= 9 and _native_item(n): return (n, dmg)
    if n in ITEM_MAP: return ITEM_MAP[n]
    if n in DYE: return ('dye', DYE[n])
    if n.endswith('_door') and n not in ITEMS18:
        w = wood_of(n)
        return ('iron_door', 0) if w is None else (['wooden_door', 'spruce_door', 'birch_door', 'jungle_door', 'acacia_door', 'dark_oak_door'][w], 0)
    if n.endswith('_bed'): return ('bed', 0)
    if n.endswith('_banner'):
        c = color_of(n); return ('banner', 15 - (c or 0))
    if n.endswith(('_sign', '_hanging_sign')): return ('sign', 0)
    if n.endswith(('_boat', '_raft')): return ('boat', 0)
    if n.startswith('music_disc_'):
        r = n[11:]; return ('record_' + (r if r in RECORDS else '13'), 0)
    if n.endswith('_spawn_egg'): return ('spawn_egg', EGGS.get(n[:-10], 90))
    if n.endswith(('_skull', '_head')):
        return ('skull', HEADS.get(n.rsplit('_', 1)[0], 3))
    if n.startswith('netherite_'):
        k = 'diamond_' + n[10:]
        if k in ITEMS18: return (k, dmg)
    if n in ITEMS18: return (n, dmg)
    r = (_rich(n, {}) if TARGET >= 9 else None) or _conv(n, {}, {})
    if r is not None and r[0] not in NO_BLOCK_ITEM:
        bid, m = r
        if bid in (198, 202, 203, 210, 211, 216, 218) or 219 <= bid <= 250: m = 0
        if bid == 62: bid = 61
        if bid == 124: bid = 123
        if bid in (18, 161): m &= 3
        if bid in (17, 162): m &= 3
        if bid in (53, 67, 108, 109, 114, 128, 134, 135, 136, 156, 163, 164, 180, 23, 158, 154, 54, 146, 130, 61,
                   65, 33, 29, 69, 77, 143, 86, 91, 120, 145, 131, 96, 167, 107, 183, 184, 185, 186, 187, 66, 27,
                   28, 157, 106, 170, 76, 50, 81):
            m = 8 if bid == 145 and r[1] >= 8 else (4 if bid == 145 and r[1] >= 4 else 0)
        if bid in (44, 126, 182): m &= 7
        return (Short(bid), m)
    return None

def text_plain(v):
    if isinstance(v, dict):
        t = str(v.get('text', v.get('translate', '')))
        ex = v.get('extra', [])
        return t + ''.join(text_plain(e) for e in (ex if isinstance(ex, list) else [ex]))
    if isinstance(v, list): return ''.join(text_plain(e) for e in v)
    if isinstance(v, str):
        s = v.strip()
        if s[:1] in ('{', '[', '"'):
            try: return text_plain(json.loads(s)) if s[:1] != '"' else str(json.loads(s))
            except Exception: return v
        return v
    return '' if v is None else str(v)

VALID_COLORS = {'black', 'dark_blue', 'dark_green', 'dark_aqua', 'dark_red', 'dark_purple', 'gold', 'gray',
                'dark_gray', 'blue', 'green', 'aqua', 'red', 'light_purple', 'yellow', 'white'}

def text_color(v):
    if isinstance(v, str) and v.strip()[:1] == '{':
        try: v = json.loads(v)
        except Exception: return None
    if isinstance(v, dict):
        c = v.get('color')
        if c in VALID_COLORS: return c
        ex = v.get('extra')
        if isinstance(ex, list) and ex: return text_color(ex[0])
    return None

def convert_item(it, stats, with_slot=True):
    if not isinstance(it, dict): return None
    mid = it.get('id') or it.get('Name')
    if not isinstance(mid, str):
        stats['items_lost'] += 1; return None
    n = mid.split(':')[-1].lower()
    if n == 'air': return None
    tag = it.get('tag') if isinstance(it.get('tag'), dict) else {}
    comps = it.get('components') if isinstance(it.get('components'), dict) else {}
    dmg = tag.get('Damage', comps.get('minecraft:damage', 0))
    if n == 'filled_map': dmg = tag.get('map', comps.get('minecraft:map_id', 0))
    try: dmg = int(dmg)
    except Exception: dmg = 0
    r = _item_lookup(n, dmg)
    if r is None:
        stats['items_lost'] += 1; stats['lost_names'].add(n); return None
    iid, d = r
    if isinstance(iid, Short):          # przedmiot-blok
        bid, d = (down7(int(iid), d, n) if TARGET <= 7 else (int(iid), d))
        idv = Short(bid) if TARGET <= 7 else 'minecraft:' + B18[bid]
    elif TARGET <= 7:
        num = ITEM_NUM.get(iid)
        if num is None:
            stats['items_lost'] += 1; stats['lost_names'].add(n); return None
        idv = Short(num)
    else:
        idv = 'minecraft:' + iid
    out = {'id': idv,
           'Count': Byte(max(1, min(64, int(it.get('Count', it.get('count', 1)))))),
           'Damage': Short(d)}
    if iid == 'spawn_egg' and TARGET >= 9:
        ename = n[:-10] if n.endswith('_spawn_egg') else 'pig'
        out['Damage'] = Short(0)
        out['tag'] = {'EntityTag': {'id': ent_id_for(ename, MOBS.get(ename, 'Pig'))}}
    if with_slot: out['Slot'] = Byte(int(it.get('Slot', 0)))
    t18 = {}
    ench = []
    def add_ench(src):
        if isinstance(src, dict):
            src = src.get('levels', src)
            for k, lv in src.items():
                e = ENCH.get(k.split(':')[-1])
                if e is not None: ench.append({'id': Short(e), 'lvl': Short(int(lv))})
        elif isinstance(src, list):
            for x in src:
                if isinstance(x, dict):
                    e = ENCH.get(str(x.get('id', '')).split(':')[-1])
                    if e is not None: ench.append({'id': Short(e), 'lvl': Short(int(x.get('lvl', 1)))})
    add_ench(tag.get('Enchantments')); add_ench(comps.get('minecraft:enchantments'))
    if ench: t18['ench'] = ench
    st = []
    ench, tmp = [], ench
    add_ench(tag.get('StoredEnchantments')); add_ench(comps.get('minecraft:stored_enchantments'))
    if ench: t18['StoredEnchantments'] = ench
    name = None
    disp = tag.get('display') if isinstance(tag.get('display'), dict) else {}
    if 'Name' in disp: name = text_plain(disp['Name'])
    if 'minecraft:custom_name' in comps: name = text_plain(comps['minecraft:custom_name'])
    if name: t18['display'] = {'Name': name}
    if t18: out.setdefault('tag', {}).update(t18)
    return out

def convert_items(lst, maxslot, stats):
    out = []
    for it in lst if isinstance(lst, list) else []:
        c = convert_item(it, stats)
        if c is None: continue
        if c['Slot'] < 0 or c['Slot'] >= maxslot:
            stats['items_lost'] += 1; continue
        out.append(c)
    return out

# ===================================================== TILE ENTITIES ========
TE_ID = {54: 'Chest', 146: 'Chest', 61: 'Furnace', 62: 'Furnace', 23: 'Trap', 158: 'Dropper', 154: 'Hopper',
         117: 'Cauldron', 138: 'Beacon', 116: 'EnchantTable', 25: 'Music', 84: 'RecordPlayer', 130: 'EnderChest',
         149: 'Comparator', 150: 'Comparator', 151: 'DLDetector', 178: 'DLDetector', 137: 'Control',
         52: 'MobSpawner', 63: 'Sign', 68: 'Sign', 144: 'Skull', 176: 'Banner', 177: 'Banner', 140: 'FlowerPot'}
TE_ID.update({210: 'Control', 211: 'Control', 26: 'Bed'})
TE_ID.update({i: 'ShulkerBox' for i in range(219, 235)})
SLOTS = {'Chest': 27, 'Furnace': 3, 'Trap': 9, 'Dropper': 9, 'Hopper': 5, 'Cauldron': 4, 'ShulkerBox': 27}
GEN_ALWAYS = {'Skull', 'Banner', 'FlowerPot', 'Music', 'Bed'}
TE111 = {'Chest': 'chest', 'Furnace': 'furnace', 'Trap': 'dispenser', 'Dropper': 'dropper', 'Hopper': 'hopper',
         'Cauldron': 'brewing_stand', 'Beacon': 'beacon', 'EnchantTable': 'enchanting_table', 'Music': 'noteblock',
         'RecordPlayer': 'jukebox', 'EnderChest': 'ender_chest', 'Comparator': 'comparator',
         'DLDetector': 'daylight_detector', 'Control': 'command_block', 'MobSpawner': 'mob_spawner', 'Sign': 'sign',
         'Skull': 'skull', 'Banner': 'banner', 'FlowerPot': 'flower_pot', 'ShulkerBox': 'shulker_box', 'Bed': 'bed'}

# nazwy bytów: 1.11+ mają ID "minecraft:nazwa"; to te, które istnieją natywnie w 1.11/1.12
NATIVE_111 = {'zombie', 'skeleton', 'creeper', 'spider', 'cave_spider', 'blaze', 'magma_cube', 'slime', 'enderman',
              'pig', 'cow', 'sheep', 'chicken', 'silverfish', 'witch', 'ghast', 'wolf', 'villager', 'squid',
              'guardian', 'elder_guardian', 'endermite', 'rabbit', 'horse', 'donkey', 'mule', 'skeleton_horse',
              'zombie_horse', 'ocelot', 'bat', 'mooshroom', 'ender_dragon', 'wither', 'giant', 'shulker',
              'polar_bear', 'husk', 'stray', 'wither_skeleton', 'zombie_villager', 'llama', 'vex', 'evoker',
              'vindicator', 'item_frame', 'painting', 'armor_stand', 'minecart', 'chest_minecart', 'furnace_minecart',
              'tnt_minecart', 'hopper_minecart', 'spawner_minecart', 'boat', 'item', 'leash_knot'}
RENAME_111 = {'evoker': 'evocation_illager', 'vindicator': 'vindication_illager', 'zombified_piglin': 'zombie_pigman',
              'iron_golem': 'villager_golem', 'snow_golem': 'snowman', 'cat': 'ocelot', 'trader_llama': 'llama',
              'wandering_trader': 'villager', 'end_crystal': 'ender_crystal', 'experience_orb': 'xp_orb',
              'glow_item_frame': 'item_frame', 'command_block_minecart': 'commandblock_minecart',
              'illusioner': 'illusion_illager'}
OLD_TO_111 = {'ItemFrame': 'item_frame', 'Painting': 'painting', 'ArmorStand': 'armor_stand',
              'MinecartRideable': 'minecart', 'MinecartChest': 'chest_minecart', 'MinecartFurnace': 'furnace_minecart',
              'MinecartTNT': 'tnt_minecart', 'MinecartHopper': 'hopper_minecart', 'MinecartSpawner': 'spawner_minecart',
              'MinecartCommandBlock': 'commandblock_minecart', 'Boat': 'boat', 'Item': 'item', 'XPOrb': 'xp_orb',
              'EnderCrystal': 'ender_crystal', 'LeashKnot': 'leash_knot', 'CaveSpider': 'cave_spider',
              'LavaSlime': 'magma_cube', 'PigZombie': 'zombie_pigman', 'VillagerGolem': 'villager_golem',
              'EntityHorse': 'horse', 'Ozelot': 'ocelot', 'MushroomCow': 'mooshroom', 'EnderDragon': 'ender_dragon',
              'WitherBoss': 'wither', 'SnowMan': 'snowman', 'PolarBear': 'polar_bear'}

def ent_id_for(eid, old):
    """ID bytu dla wersji docelowej. eid - nazwa nowoczesna, old - nazwa w stylu 1.8."""
    if TARGET >= 11:
        if eid in RENAME_111 and (eid != 'illusioner' or TARGET >= 12): return 'minecraft:' + RENAME_111[eid]
        if eid in NATIVE_111 or (TARGET >= 12 and eid == 'parrot'): return 'minecraft:' + eid
        return 'minecraft:' + OLD_TO_111.get(old, old.lower())
    if TARGET >= 9 and eid == 'shulker': return 'Shulker'
    if TARGET >= 10 and eid == 'polar_bear': return 'PolarBear'
    return old
MOBS = {'zombie': 'Zombie', 'skeleton': 'Skeleton', 'spider': 'Spider', 'cave_spider': 'CaveSpider',
        'creeper': 'Creeper', 'blaze': 'Blaze', 'magma_cube': 'LavaSlime', 'slime': 'Slime', 'enderman': 'Enderman',
        'pig': 'Pig', 'cow': 'Cow', 'sheep': 'Sheep', 'chicken': 'Chicken', 'silverfish': 'Silverfish',
        'witch': 'Witch', 'zombified_piglin': 'PigZombie', 'zombie_pigman': 'PigZombie', 'ghast': 'Ghast',
        'wolf': 'Wolf', 'villager': 'Villager', 'iron_golem': 'VillagerGolem', 'squid': 'Squid',
        'guardian': 'Guardian', 'endermite': 'Endermite', 'rabbit': 'Rabbit', 'horse': 'EntityHorse',
        'ocelot': 'Ozelot', 'cat': 'Ozelot', 'bat': 'Bat', 'mooshroom': 'MushroomCow', 'wither_skeleton': 'Skeleton',
        'husk': 'Zombie', 'stray': 'Skeleton', 'drowned': 'Zombie', 'ender_dragon': 'EnderDragon',
        'wither': 'WitherBoss', 'snow_golem': 'SnowMan', 'elder_guardian': 'Guardian', 'zombie_villager': 'Zombie',
        'giant': 'Giant', 'glow_squid': 'Squid'}
PATTERNS = {'stripe_bottom': 'bs', 'stripe_top': 'ts', 'stripe_left': 'ls', 'stripe_right': 'rs',
            'stripe_center': 'cs', 'stripe_middle': 'ms', 'stripe_downright': 'drs', 'stripe_downleft': 'dls',
            'small_stripes': 'ss', 'cross': 'cr', 'straight_cross': 'sc', 'triangle_bottom': 'bt',
            'triangle_top': 'tt', 'triangles_bottom': 'bts', 'triangles_top': 'tts', 'diagonal_left': 'ld',
            'diagonal_up_right': 'rd', 'diagonal_up_left': 'lud', 'diagonal_right': 'rud', 'circle': 'mc',
            'rhombus': 'mr', 'half_vertical': 'vh', 'half_horizontal': 'hh', 'half_vertical_right': 'vhr',
            'half_horizontal_bottom': 'hhb', 'border': 'bo', 'curly_border': 'cbo', 'gradient': 'gra',
            'gradient_up': 'gru', 'bricks': 'bri', 'creeper': 'cre', 'skull': 'sku', 'flower': 'flo', 'mojang': 'moj'}
VALID_PAT = set(PATTERNS.values())

def _uuid_str(v):
    if isinstance(v, list) and len(v) == 4:
        h = ''.join('%08x' % (x & 0xffffffff) for x in v)
        return '%s-%s-%s-%s-%s' % (h[:8], h[8:12], h[12:16], h[16:20], h[20:])
    if isinstance(v, str) and v: return v
    return None

def _skull_owner(src):
    so = src.get('SkullOwner'); prof = src.get('profile')
    name, uid, tex = None, None, None
    if isinstance(so, str): name = so
    elif isinstance(so, dict):
        name = so.get('Name'); uid = _uuid_str(so.get('Id'))
        try: tex = so['Properties']['textures'][0].get('Value')
        except Exception: pass
    if isinstance(prof, str): name = prof
    elif isinstance(prof, dict):
        name = prof.get('name') or name; uid = _uuid_str(prof.get('id')) or uid
        for pr in prof.get('properties', []) if isinstance(prof.get('properties'), list) else []:
            if isinstance(pr, dict) and pr.get('name') == 'textures': tex = pr.get('value')
    if not (name or tex): return None
    if not uid:
        uid = str(uuid.UUID(hashlib.md5((tex or name).encode()).hexdigest()))
    o = {'Id': uid}
    if name: o['Name'] = name
    if tex: o['Properties'] = {'textures': [{'Value': tex}]}
    return o

def make_te(nid, n, p, src, x, y, z, o, stats):
    tid = TE_ID.get(nid)
    if not tid: return None
    if tid == 'Bed' and TARGET < 12: return None
    if tid == 'ShulkerBox' and TARGET < 11: return None
    if src is None and tid not in GEN_ALWAYS: return None
    te = _make_te(tid, n, p, src or {}, x, y, z, o, stats)
    if te is not None and TARGET >= 11: te['id'] = 'minecraft:' + TE111.get(tid, tid.lower())
    return te

def _make_te(tid, n, p, src, x, y, z, o, stats):
    te = {'id': tid, 'x': x, 'y': y, 'z': z}
    if tid == 'Bed':
        c = color_of(n); te['color'] = 14 if c is None else c
        return te
    if tid in SLOTS:
        slots = 5 if (tid == 'Cauldron' and TARGET >= 9) else SLOTS[tid]
        te['Items'] = convert_items(src.get('Items', []), slots, stats) if o.get('items', True) else []
        if src.get('CustomName'): te['CustomName'] = text_plain(src['CustomName'])
        if tid == 'Furnace': te.update(BurnTime=Short(0), CookTime=Short(0), CookTimeTotal=Short(200))
        if tid == 'Cauldron': te['BrewTime'] = 0
        if tid == 'Hopper': te['TransferCooldown'] = 0
    elif tid == 'Sign':
        if isinstance(src.get('front_text'), dict):
            side = src['front_text']
            msgs = side.get('messages', [])
            if not any(text_plain(x).strip() for x in msgs) and isinstance(src.get('back_text'), dict):
                side = src['back_text']; msgs = side.get('messages', [])   # pusta przod -> bierz tyl
            scol = side.get('color')
        else:
            msgs = [src.get('Text%d' % i, '') for i in range(1, 5)]; scol = src.get('Color')
        for i in range(4):
            m = msgs[i] if i < len(msgs) else ''
            if TARGET <= 7:      # 1.7.10: zwykły tekst (bez JSON), max 15 znaków na linię
                te['Text%d' % (i + 1)] = text_plain(m)[:15]; continue
            d = {'text': text_plain(m)}
            c = text_color(m) or (scol if scol in VALID_COLORS and scol != 'black' else None)
            if c: d['color'] = c
            te['Text%d' % (i + 1)] = json.dumps(d)
    elif tid == 'Skull':
        base = n.rsplit('_', 1)[0].replace('_wall', '')
        te['SkullType'] = Byte(HEADS.get(base, 3))
        te['Rot'] = Byte(_i(p, 'rotation') & 15 if '_wall_' not in n else 0)
        own = _skull_owner(src)
        if own and te['SkullType'] == 3: te['Owner'] = own
    elif tid == 'Banner':
        c = color_of(n) or 0
        te['Base'] = 15 - c
        pats = []
        for pt in src.get('Patterns', src.get('patterns', [])) or []:
            if not isinstance(pt, dict): continue
            if 'Pattern' in pt:
                code = pt['Pattern']; col = 15 - (int(pt.get('Color', 0)) & 15)
            else:
                pn = pt.get('pattern'); pn = pn if isinstance(pn, str) else ''
                code = PATTERNS.get(pn.split(':')[-1]); cn = pt.get('color', 'white')
                col = 15 - (COLORS.index(cn) if cn in COLORS else 0)
            if code in VALID_PAT: pats.append({'Pattern': code, 'Color': col})
        te['Patterns'] = pats
    elif tid == 'FlowerPot':
        item, data = 0, 0
        if n.startswith('potted_'):
            r = _conv(n[7:], {}, {}) or (38, 0)
            if r[0] in (37, 38, 6, 81, 39, 40, 32) or r == (31, 2): item, data = r
            elif r[0] in (18, 83, 31): item, data = 31, 2
            else: item, data = 38, 0
            if item == 6: data &= 7
        te['Item'] = item; te['Data'] = data
    elif tid == 'Music':
        te['note'] = Byte(_i(p, 'note') % 25)
    elif tid == 'MobSpawner':
        sd = src.get('SpawnData', {}) if isinstance(src.get('SpawnData'), dict) else {}
        ent = sd.get('entity', sd) if isinstance(sd.get('entity', sd), dict) else {}
        eid = str(ent.get('id', src.get('EntityId', 'pig'))).split(':')[-1].lower()
        old = MOBS.get(eid, eid if eid[:1].isupper() else 'Pig')
        te['EntityId'] = ent_id_for(eid, old)
        if TARGET >= 9: te['SpawnData'] = {'id': ent_id_for(eid, old)}
        for k in ('Delay', 'MinSpawnDelay', 'MaxSpawnDelay', 'SpawnCount', 'MaxNearbyEntities',
                  'RequiredPlayerRange', 'SpawnRange'):
            dv = {'Delay': 20, 'MinSpawnDelay': 200, 'MaxSpawnDelay': 800, 'SpawnCount': 4, 'MaxNearbyEntities': 6,
                  'RequiredPlayerRange': 16, 'SpawnRange': 4}[k]
            te[k] = Short(int(src.get(k, dv)))
    elif tid == 'Control':
        te['Command'] = str(src.get('Command', '')); te['CustomName'] = '@'
        te['SuccessCount'] = 0; te['TrackOutput'] = Byte(1)
    elif tid == 'Beacon':
        te.update(Levels=0, Primary=0, Secondary=0)
    elif tid == 'Comparator':
        te['OutputSignal'] = int(src.get('OutputSignal', 0))
    elif tid == 'RecordPlayer':
        ri = src.get('RecordItem')
        if isinstance(ri, dict) and o.get('items', True):
            c = convert_item(ri, stats, with_slot=False)
            if c: te['RecordItem'] = c
    elif tid == 'EnchantTable':
        if src.get('CustomName'): te['CustomName'] = text_plain(src['CustomName'])
    return te

# ============================================================ BYTY ==========
ENTITY_MAP = {
 'item_frame': 'ItemFrame', 'glow_item_frame': 'ItemFrame', 'painting': 'Painting', 'armor_stand': 'ArmorStand',
 'minecart': 'MinecartRideable', 'chest_minecart': 'MinecartChest', 'furnace_minecart': 'MinecartFurnace',
 'tnt_minecart': 'MinecartTNT', 'hopper_minecart': 'MinecartHopper', 'spawner_minecart': 'MinecartSpawner',
 'command_block_minecart': 'MinecartCommandBlock', 'boat': 'Boat', 'item': 'Item', 'experience_orb': 'XPOrb',
 'end_crystal': 'EnderCrystal', 'leash_knot': 'LeashKnot',
 'donkey': 'EntityHorse', 'mule': 'EntityHorse', 'skeleton_horse': 'EntityHorse', 'zombie_horse': 'EntityHorse',
 'llama': 'EntityHorse', 'trader_llama': 'EntityHorse', 'camel': 'EntityHorse', 'piglin': 'PigZombie',
 'piglin_brute': 'PigZombie', 'zoglin': 'PigZombie', 'hoglin': 'Pig', 'strider': 'Pig', 'sniffer': 'Pig',
 'pillager': 'Witch', 'vindicator': 'Witch', 'evoker': 'Witch', 'illusioner': 'Witch', 'ravager': 'VillagerGolem',
 'warden': 'VillagerGolem', 'copper_golem': 'VillagerGolem', 'wandering_trader': 'Villager', 'vex': 'Bat',
 'phantom': 'Bat', 'allay': 'Bat', 'bee': 'Bat', 'parrot': 'Chicken', 'fox': 'Wolf', 'panda': 'Sheep',
 'polar_bear': 'Wolf', 'goat': 'Sheep', 'frog': 'Rabbit', 'axolotl': 'Rabbit', 'armadillo': 'Rabbit',
 'turtle': 'Squid', 'dolphin': 'Squid', 'cod': 'Squid', 'salmon': 'Squid', 'pufferfish': 'Squid',
 'tropical_fish': 'Squid', 'tadpole': 'Squid', 'shulker': 'Endermite', 'breeze': 'Blaze', 'bogged': 'Skeleton',
 'creaking': 'Zombie', 'happy_ghast': 'Ghast', 'ghastling': 'Ghast'}
HORSE_TYPE = {'donkey': 1, 'mule': 2, 'zombie_horse': 3, 'skeleton_horse': 4}
PAINT = {'kebab': 'Kebab', 'aztec': 'Aztec', 'alban': 'Alban', 'aztec2': 'Aztec2', 'bomb': 'Bomb', 'plant': 'Plant',
         'wasteland': 'Wasteland', 'pool': 'Pool', 'courbet': 'Courbet', 'sea': 'Sea', 'sunset': 'Sunset',
         'creebet': 'Creebet', 'wanderer': 'Wanderer', 'graham': 'Graham', 'match': 'Match', 'bust': 'Bust',
         'stage': 'Stage', 'void': 'Void', 'skull_and_roses': 'SkullAndRoses', 'wither': 'Wither',
         'fighters': 'Fighters', 'pointer': 'Pointer', 'pigscene': 'Pigscene', 'burning_skull': 'BurningSkull',
         'skeleton': 'Skeleton', 'donkey_kong': 'DonkeyKong', 'earth': 'Bust', 'wind': 'Bust', 'water': 'Bust',
         'fire': 'Bust', 'meditative': 'Kebab', 'prairie_ride': 'Wanderer', 'baroque': 'Bust', 'humble': 'Bust',
         'unpacked': 'Pointer', 'orb': 'Pointer', 'changing': 'Fighters', 'finding': 'Fighters',
         'lowmist': 'Fighters', 'passage': 'Fighters', 'backyard': 'Skeleton', 'pond': 'Skeleton'}
PROF = {'farmer': 0, 'fisherman': 0, 'shepherd': 0, 'fletcher': 0, 'librarian': 1, 'cartographer': 1, 'cleric': 2,
        'armorer': 3, 'weaponsmith': 3, 'toolsmith': 3, 'butcher': 4, 'leatherworker': 4}

def _floats(v, n, d=0.0):
    try: r = [Float(float(x)) for x in v][:n]
    except Exception: r = []
    return r + [Float(d)] * (n - len(r))

def uuid_longs(u):
    if isinstance(u, list) and len(u) == 4:
        m = ((u[0] & 0xffffffff) << 32) | (u[1] & 0xffffffff)
        l = ((u[2] & 0xffffffff) << 32) | (u[3] & 0xffffffff)
        if m >= 1 << 63: m -= 1 << 64
        if l >= 1 << 63: l -= 1 << 64
        return m, l
    return None, None

def _equip(e, stats):
    slots = [None] * 5
    hi, ai, eq = e.get('HandItems'), e.get('ArmorItems'), e.get('equipment')
    if isinstance(hi, list) and hi: slots[0] = hi[0]
    if isinstance(ai, list):
        for k in range(min(4, len(ai))): slots[1 + k] = ai[k]
    if isinstance(eq, dict):
        slots = [eq.get('mainhand'), eq.get('feet'), eq.get('legs'), eq.get('chest'), eq.get('head')]
    return [(convert_item(s, stats, with_slot=False) if isinstance(s, dict) and s else None) or {} for s in slots]

def new_stats():
    return {'items_lost': 0, 'lost_names': set(), 'ents': 0, 'ents_lost': 0, 'ent_names': set()}

def conv_entity(e, dx, dy, dz, stats, dim=0):
    """Byt z nowej wersji -> 1.8. dx,dy,dz: przesuniecie (int)."""
    if not isinstance(e, dict): return None
    eid = str(e.get('id', e.get('Id', ''))).split(':')[-1].lower()
    if eid.endswith(('_boat', '_raft')): t = 'Boat'
    else: t = ENTITY_MAP.get(eid) or MOBS.get(eid)
    if not t:
        if eid not in ('marker', 'falling_block', 'area_effect_cloud', 'lightning_bolt', 'fishing_bobber'):
            stats['ents_lost'] += 1; stats['ent_names'].add(eid)
        return None
    pos = e.get('Pos')
    if not (isinstance(pos, list) and len(pos) >= 3): return None
    out = {'id': t, 'Pos': [float(pos[0]) + dx, float(pos[1]) + dy, float(pos[2]) + dz], 'Motion': [0.0, 0.0, 0.0],
           'Rotation': _floats(e.get('Rotation', []), 2), 'FallDistance': Float(0), 'Fire': Short(-1),
           'Air': Short(300), 'OnGround': Byte(1 if e.get('OnGround') else 0), 'Dimension': dim,
           'Invulnerable': Byte(1 if e.get('Invulnerable') else 0), 'PortalCooldown': 0}
    m, l = uuid_longs(e.get('UUID'))
    if m is None and 'UUIDMost' in e: m, l = e['UUIDMost'], e.get('UUIDLeast', 0)
    if m is not None: out['UUIDMost'] = Long(m); out['UUIDLeast'] = Long(l)
    cn = e.get('CustomName')
    if cn:
        out['CustomName'] = text_plain(cn); out['CustomNameVisible'] = Byte(1 if e.get('CustomNameVisible') else 0)
    if e.get('Silent'): out['Silent'] = Byte(1)
    if t in ('ItemFrame', 'Painting', 'LeashKnot'):
        bp = e.get('block_pos')
        if isinstance(bp, list) and len(bp) == 3: tx, ty, tz = bp
        else: tx, ty, tz = e.get('TileX'), e.get('TileY'), e.get('TileZ')
        if tx is None: tx, ty, tz = (int(math.floor(float(c))) for c in pos[:3])
        out['TileX'] = int(tx) + dx; out['TileY'] = int(ty) + dy; out['TileZ'] = int(tz) + dz
        f = int(e.get('Facing', e.get('facing', 0)))
        if t == 'ItemFrame':
            f2 = {2: 2, 3: 0, 4: 1, 5: 3}.get(f)
            if f2 is None:   # ramka na podlodze/suficie - nie istnieje w 1.8
                stats['ents_lost'] += 1; stats['ent_names'].add('item_frame (podłoga/sufit)'); return None
            out['Facing'] = Byte(f2)
            it = e.get('Item')
            if isinstance(it, dict) and it:
                c = convert_item(it, stats, with_slot=False)
                if c: out['Item'] = c
            out['ItemDropChance'] = Float(float(e.get('ItemDropChance', 1.0)))
            out['ItemRotation'] = Byte(int(e.get('ItemRotation', 0)) & 7)
        elif t == 'Painting':
            out['Facing'] = Byte(f & 3)
            mot = e.get('variant', e.get('Motive', 'kebab'))
            if isinstance(mot, dict): mot = mot.get('asset_id', 'kebab')
            out['Motive'] = PAINT.get(str(mot).split(':')[-1].lower(), 'Kebab')
    elif t == 'ArmorStand':
        out['Equipment'] = _equip(e, stats)
        for k in ('Invisible', 'NoBasePlate', 'NoGravity', 'ShowArms', 'Small', 'Marker'):
            if k in e: out[k] = Byte(1 if e[k] else 0)
        if 'DisabledSlots' in e: out['DisabledSlots'] = int(e['DisabledSlots'])
        pose = e.get('Pose')
        if isinstance(pose, dict): out['Pose'] = {k: _floats(v, 3) for k, v in pose.items() if isinstance(v, list)}
    elif t == 'Item':
        it = e.get('Item')
        c = convert_item(it, stats, with_slot=False) if isinstance(it, dict) else None
        if not c: return None
        out.update(Item=c, Age=Short(0), Health=Short(5), PickupDelay=Short(10))
    elif t == 'XPOrb':
        out.update(Value=Short(int(e.get('Value', 1))), Age=Short(0), Health=Short(5))
    elif t.startswith('Minecart'):
        if t in ('MinecartChest', 'MinecartHopper'):
            out['Items'] = convert_items(e.get('Items', []), 27 if t == 'MinecartChest' else 5, stats)
        if t == 'MinecartCommandBlock': out['Command'] = str(e.get('Command', ''))
    elif t not in ('Boat', 'EnderCrystal'):
        out['Equipment'] = _equip(e, stats); out['DropChances'] = [Float(0.085)] * 5
        try: hp = float(e.get('Health', 20))
        except Exception: hp = 20.0
        out['HealF'] = Float(hp); out['Health'] = Short(int(math.ceil(hp)))
        out['PersistenceRequired'] = Byte(1 if (e.get('PersistenceRequired') or cn) else 0)
        if e.get('NoAI'): out['NoAI'] = Byte(1)
        if isinstance(e.get('Age'), int): out['Age'] = int(e['Age'])
        if t == 'Sheep':
            out['Color'] = Byte(int(e.get('Color', 0)) & 15); out['Sheared'] = Byte(1 if e.get('Sheared') else 0)
        elif t == 'EntityHorse':
            out['Type'] = HORSE_TYPE.get(eid, 0); out['Tame'] = Byte(1 if e.get('Tame') else 0)
            out['Variant'] = int(e.get('Variant', 0)) & 0xFF07 if isinstance(e.get('Variant'), int) else 0
            if e.get('SaddleItem'): out['Saddle'] = Byte(1)
        elif t == 'Villager':
            vd = e.get('VillagerData', {}) if isinstance(e.get('VillagerData'), dict) else {}
            out['Profession'] = PROF.get(str(vd.get('profession', 'farmer')).split(':')[-1], 0)
        elif t == 'Skeleton' and eid == 'wither_skeleton': out['SkeletonType'] = Byte(1)
        elif t == 'Zombie':
            if eid == 'zombie_villager': out['IsVillager'] = Byte(1)
            if e.get('IsBaby'): out['IsBaby'] = Byte(1)
        elif t == 'Ozelot' and (eid == 'cat' or e.get('Owner')): out['CatType'] = 1
        elif t in ('Slime', 'LavaSlime'): out['Size'] = int(e.get('Size', 0))
        elif t == 'Creeper' and e.get('powered'): out['powered'] = Byte(1)
        elif t == 'Wolf' and e.get('Sitting'): out['Sitting'] = Byte(1)
    # ---- dopasowanie do wersji docelowej
    L = TARGET
    if L <= 7:
        if t == 'ArmorStand':
            stats['ents_lost'] += 1; stats['ent_names'].add('armor_stand (1.7.10)'); return None
        t = {'Guardian': 'Squid', 'Endermite': 'Silverfish', 'Rabbit': 'Chicken'}.get(t, t); out['id'] = t
    if L >= 9:
        eq = out.pop('Equipment', None)
        if eq is not None:
            out['HandItems'] = [eq[0], {}]; out['ArmorItems'] = list(eq[1:5])
            if 'DropChances' in out:
                out.pop('DropChances'); out['HandDropChances'] = [Float(0.085)] * 2
                out['ArmorDropChances'] = [Float(0.085)] * 4
        if 'HealF' in out: out['Health'] = out.pop('HealF')
        if t == 'Boat':
            out['Type'] = ['oak', 'spruce', 'birch', 'jungle', 'acacia', 'dark_oak'][wood_of(eid) or 0]
    name_eid = eid
    if L >= 11:
        if out.get('SkeletonType') == 1: name_eid = 'wither_skeleton'
        if out.get('IsVillager'): name_eid = 'zombie_villager'
        if t == 'EntityHorse' and eid not in NATIVE_111: name_eid = 'horse'
    out['id'] = ent_id_for(name_eid, t)
    stats['ents'] += 1
    return out

# ======================================================== KONWERSJA ========
class ConvertError(Exception): pass

TR = {}   # tłumaczenia ustawiane przez okno programu (jezyki.table)
def tr(key, **kw):
    s = TR.get(key, key)
    try: return s.format(**kw)
    except Exception: return s

def read_varints(data, n):
    out = array('I', bytes(4 * n)); i = 0; p = 0; L = len(data)
    while i < n and p < L:
        v = 0; sh = 0
        while True:
            b = data[p]; p += 1
            v |= (b & 0x7F) << sh
            if b < 128: break
            sh += 7
        out[i] = v; i += 1
    return out

def load_schem(path):
    with open(path, 'rb') as f: raw = f.read()
    if raw[:2] == b'\x1f\x8b': raw = gzip.decompress(raw)
    try:
        _, root = NBTReader(raw).root()
    except Exception as e:
        raise ConvertError(tr('e_schem'))
    s = root.get('Schematic', root) if isinstance(root.get('Schematic'), dict) else root
    if 'Materials' in s and isinstance(s.get('Blocks'), (bytes, bytearray)):
        raise ConvertError(tr('e_old_schematic'))
    if 'Width' not in s: raise ConvertError(tr('e_schem'))
    W, H, L = s['Width'] & 0xFFFF, s['Height'] & 0xFFFF, s['Length'] & 0xFFFF
    ver = s.get('Version', 1)
    if isinstance(s.get('Blocks'), dict):
        b = s['Blocks']; pal = b.get('Palette', {}); data = b.get('Data', b''); bes = b.get('BlockEntities', [])
        off = s.get('Offset', [0, 0, 0])
        md = s.get('Metadata', {}) if isinstance(s.get('Metadata'), dict) else {}
        o3 = md.get('WorldEdit', {}).get('Origin', [0, 0, 0]) if isinstance(md.get('WorldEdit'), dict) else [0, 0, 0]
        org = [int(a) + int(b) for a, b in zip(list(o3) + [0, 0, 0], list(off) + [0, 0, 0])][:3]
    else:
        pal = s.get('Palette', {}); data = s.get('BlockData', b'')
        bes = s.get('BlockEntities', s.get('TileEntities', []))
        md = s.get('Metadata', {}) if isinstance(s.get('Metadata'), dict) else {}
        off = [md.get('WEOffsetX', 0), md.get('WEOffsetY', 0), md.get('WEOffsetZ', 0)]
        org = s.get('Offset', [0, 0, 0])
    if not pal: raise ConvertError(tr('e_schem'))
    ents = s.get('Entities', [])
    return dict(W=W, H=H, L=L, ver=ver, pal=pal, data=data, bes=bes or [], off=list(off) + [0, 0, 0],
                org=list(org) + [0, 0, 0], ents=ents or [])

def convert_file(path, out_path, o, progress=None):
    t0 = time.time()
    sc = load_schem(path)
    W, H, L = sc['W'], sc['H'], sc['L']
    n = W * H * L
    if W > 32767 or H > 32767 or L > 32767: raise ConvertError(tr('e_big'))
    pal = sc['pal']
    maxid = max(pal.values()) if pal else 0
    states = [None] * (maxid + 1)
    for k, v in pal.items():
        if 0 <= v <= maxid: states[v] = k
    lut_id = bytearray(256 if maxid < 256 else maxid + 1)
    lut_m = bytearray(len(lut_id))
    flags = [''] * len(lut_id)
    for i, st in enumerate(states):
        if st is None: continue
        bid, m, fl = convert_block(st, o)
        lut_id[i] = bid; lut_m[i] = m; flags[i] = fl
    if progress: progress(0.15)
    data = sc['data']
    fast = maxid < 128
    if fast:
        vals = bytes(data[:n])
        if len(vals) < n: vals += bytes(n - len(vals))
        blocks = vals.translate(bytes(lut_id)); metas = vals.translate(bytes(lut_m))
        counts = {i: vals.count(bytes([i])) for i in range(maxid + 1) if states[i] is not None}
    else:
        vals = read_varints(data, n)
        if progress: progress(0.5)
        li, lm = lut_id, lut_m
        blocks = bytes([li[v] for v in vals]); metas = bytes([lm[v] for v in vals])
        counts = {}
        cnt = [0] * (maxid + 1)
        for v in vals: cnt[v] += 1
        counts = {i: c for i, c in enumerate(cnt) if c and states[i] is not None}
    if progress: progress(0.75)

    stats = new_stats()
    tes = []; done = set()
    WL = W * L
    for be in sc['bes']:
        if not isinstance(be, dict): continue
        pos = be.get('Pos')
        if not isinstance(pos, list) or len(pos) < 3: continue
        x, y, z = pos[0], pos[1], pos[2]
        if not (0 <= x < W and 0 <= y < H and 0 <= z < L): continue
        idx = x + z * W + y * WL
        v = vals[idx]
        st = states[v] if v < len(states) else None
        if st is None: continue
        nm, pr = parse_state(st); nm = nm.split(':')[-1]
        src = be.get('Data') if isinstance(be.get('Data'), dict) else be
        te = make_te(lut_id[v], nm, pr, src, x, y, z, o, stats)
        if te: tes.append(te); done.add(idx)
    # wygeneruj brakujace (doniczki, glowy, bannery, noteblocki)
    need = [i for i, st in enumerate(states) if st is not None and TE_ID.get(lut_id[i]) in GEN_ALWAYS and counts.get(i)]
    if need:
        if fast:
            for v in need:
                bv = bytes([v]); p = vals.find(bv)
                while p != -1:
                    if p not in done:
                        nm, pr = parse_state(states[v])
                        te = make_te(lut_id[v], nm.split(':')[-1], pr, None, p % W, p // WL, (p // W) % L, o, stats)
                        if te: tes.append(te)
                    p = vals.find(bv, p + 1)
        else:
            ns = set(need)
            for p, v in enumerate(vals):
                if v in ns and p not in done:
                    nm, pr = parse_state(states[v])
                    te = make_te(lut_id[v], nm.split(':')[-1], pr, None, p % W, p // WL, (p // W) % L, o, stats)
                    if te: tes.append(te)
    if progress: progress(0.85)
    off, org = sc['off'], sc['org']
    ents = []
    for en in sc['ents']:
        if not isinstance(en, dict): continue
        d = dict(en['Data']) if isinstance(en.get('Data'), dict) else dict(en)
        d['id'] = en.get('Id', d.get('id', '')); d['Pos'] = en.get('Pos', d.get('Pos'))
        c = conv_entity(d, int(org[0]), int(org[1]), int(org[2]), stats)
        if c: ents.append(c)
    root = {'Width': Short(W), 'Height': Short(H), 'Length': Short(L), 'Materials': 'Alpha',
            'Blocks': blocks, 'Data': metas, 'Entities': ents, 'TileEntities': tes,
            'WEOriginX': int(org[0]), 'WEOriginY': int(org[1]), 'WEOriginZ': int(org[2]),
            'WEOffsetX': int(off[0]), 'WEOffsetY': int(off[1]), 'WEOffsetZ': int(off[2])}
    raw = nbt_write('Schematic', root)
    with open(out_path, 'wb') as f:
        f.write(gzip.compress(raw, compresslevel=6))
    if progress: progress(1.0)
    report = []
    for i, c in counts.items():
        if not c: continue
        report.append((states[i], lut_id[i], lut_m[i], c, flags[i]))
    report.sort(key=lambda r: -r[3])
    nonair = sum(r[3] for r in report if r[1] != 0)
    srcnonair = sum(r[3] for r in report if parse_state(r[0])[0].split(':')[-1] not in AIR)
    return dict(path=path, out=out_path, W=W, H=H, L=L, ver=sc['ver'], report=report, tes=len(tes),
                ents=len(ents), ents_lost=stats['ents_lost'], ent_names=sorted(stats['ent_names']),
                items_lost=stats['items_lost'], lost_names=sorted(stats['lost_names']),
                unknown=sum(1 for r in report if r[4] == '?'), nonair=nonair, srcnonair=srcnonair,
                time=time.time() - t0, palette=len(pal))

def out_path_for(path, outdir):
    base = os.path.splitext(os.path.basename(path))[0]
    return os.path.join(outdir or os.path.dirname(path), base + '.schematic')

def main():
    load_custom()
    args = sys.argv[1:]
    if args and args[0] == '--cli':
        o = {'concrete_wool': True, 'leaves_persist': True, 'items': True}
        for p in args[1:]:
            r = convert_file(p, out_path_for(p, ''), o)
            print("OK %s -> %s %dx%dx%d bloki=%d/%d te=%d nieznane=%d czas=%.2fs" % (
                p, r['out'], r['W'], r['H'], r['L'], r['nonair'], r['srcnonair'], r['tes'], r['unknown'], r['time']))
        return
    from konwerter import run_app
    run_app(args)

if __name__ == '__main__':
    main()
