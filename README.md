<div align="center">

<img src="docs/banner.png" alt="Konwerter: Minecraft 1.21 builds to 1.8.8, block for block" width="100%">

<br>

[![Download](https://img.shields.io/github/v/release/viralson/konwerter?label=download&style=for-the-badge&color=3dd68c&labelColor=161b22)](https://github.com/viralson/konwerter/releases/latest)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-60a5fa?style=for-the-badge&labelColor=161b22&logo=windows&logoColor=white)
![Rust](https://img.shields.io/badge/made%20with-Rust-fbbf24?style=for-the-badge&labelColor=161b22&logo=rust&logoColor=white)
![Minecraft](https://img.shields.io/badge/Minecraft-1.13%E2%80%9326.x%20%E2%86%92%201.7.10%E2%80%931.12-f472b6?style=for-the-badge&labelColor=161b22)

**Drop in a modern `.schem` or a whole world. Get back something you can paste on a 1.8.8 server, with nothing missing.**

[Download](#-download) · [Features](#-features) · [How blocks are replaced](#-how-blocks-are-replaced) · [Build from source](#-build-from-source)

</div>

---

## Why

Builders work in 1.20/1.21. Many servers (PvP, minigames, BedWars, lobbies) still run 1.8.8. WorldEdit 6 can't read new `.schem` files, and most converters drop every block that didn't exist in 1.8. You end up with holes, missing water, broken heads and blank signs.

**Konwerter never deletes a block.** If a block doesn't exist in the target version, it's swapped for the closest-looking one that does. Rotation, facing, slab halves, door hinges, sign text, chest contents and player-head skins come along too.

<div align="center">
<img src="docs/schem_done.png" alt="Four schematics converted in under two seconds" width="88%">
<br><sub>Four schematics (about 3.8 million blocks) converted in under two seconds.</sub>
</div>

## ⬇ Download

1. Grab **`Konwerter.exe`** from the [latest release](https://github.com/viralson/konwerter/releases/latest).
2. Run it. There's no installer and no Java or Python to install.
3. Drop your `.schem` files (or a world folder / `.zip`) into the window and click **Convert**.

Your originals are never touched. The converted copy is saved next to the original, or in a folder you choose.

On the server:

```
//schematic load <name>
//paste
```

## ✨ Features

|  |  |
|---|---|
| 🧱 **No block is ever lost** | Every 1.13+ block maps to a real target-version block. Unknown modded or future blocks fall back to stone and are listed in the report. |
| 🧭 **States are kept** | Stairs, slabs (top/bottom/double), doors, trapdoors, logs (axis), rails, levers, buttons, repeaters, comparators, pistons, beds, vines and more keep their orientation. |
| 💧 **Water stays water** | Kelp, seagrass and bubble columns become water. Waterlogged blocks keep the block itself, since 1.8 can't store both. |
| 💀 **Heads keep their skins** | Player heads keep owner and texture, both from the old `SkullOwner` and the 1.20.5+ `profile` format. Skeleton, wither, zombie and creeper heads keep their type. |
| 🪧 **Signs keep their text** | Old `Text1–4`, 1.20 `front_text`, and 1.21.5+ NBT text components are all converted. Hanging signs become regular signs. |
| 📦 **Containers keep their items** | Chests, furnaces, hoppers, dispensers, brewing stands. Barrels and shulker boxes become chests with their contents. Items, counts, names and enchantments are converted. |
| 🚩 **Banners, pots, spawners** | Banner patterns and colors, flower pot contents, spawner mob types and note block pitch are rebuilt in the old tile-entity format. |
| 🖼 **Entities** | Item frames, paintings and armor stands (with equipment) come along. |
| 🍃 **Leaves don't decay** | Leaves are pasted as player-placed, so trees don't fall apart without logs nearby. |
| 🌍 **Whole worlds** | Converts a full world (Overworld, Nether, End) to old Anvil format, including biomes, players, inventories and maps. Worlds that go below Y=0 are shifted up automatically. |
| 🎯 **Pick your target** | 1.7.10, **1.8.x**, 1.9, 1.10, 1.11 or 1.12. Blocks that exist natively in the target version are used as-is. |
| ⚡ **Fast** | Native Rust, parallel on every CPU core. A 5-million-block schematic converts in about 5 seconds. |
| 🌐 **50 languages** | The system language is detected automatically, and you can switch from a list with flags. |
| 📝 **Per-file report** | Shows exactly which blocks were replaced and by what, so nothing changes without you knowing. |
| 🛠 **Custom mappings** | Don't like a replacement? Override it in `wlasne_mapowania.json`: `"minecraft:cherry_leaves": "18:4"`. |

## 📸 Screenshots

<table>
<tr>
<td width="50%"><img src="docs/schem_files.png" alt="Schematic queue"><br><sub><b>Schematics:</b> drop files or whole folders</sub></td>
<td width="50%"><img src="docs/world.png" alt="World conversion"><br><sub><b>World:</b> full world conversion with height shift</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/ver.png" alt="Target version picker"><br><sub><b>Target version:</b> 1.7.10 to 1.12</sub></td>
<td width="50%"><img src="docs/lang.png" alt="Language picker"><br><sub><b>50 languages</b>, auto-detected</sub></td>
</tr>
</table>

## 🔁 How blocks are replaced

Blocks that already existed in 1.8 convert exactly. Newer blocks get the closest match by look and shape. A few real examples from the converter (1.21 → 1.8.8):

| 1.21 block | becomes in 1.8.8 |
|---|---|
| `red_concrete` | red wool `35:14` (or red hardened clay, if you turn off *Concrete → wool*) |
| `blue_glazed_terracotta` | blue hardened clay `159:11` |
| `crimson_stairs[facing=east,half=top]` | dark oak stairs, upside-down, facing east `164:4` |
| `mangrove_log[axis=x]` | log lying on the X axis `17:7` |
| `deepslate_bricks` | stone bricks `98:0` |
| `blackstone` | coal block `173:0` |
| `smooth_basalt` | polished andesite `1:6` |
| `purpur_block` | purple hardened clay `159:10` |
| `observer[facing=up]` | dispenser facing up `158:1` |
| `barrel`, `red_shulker_box` | chest, items kept `54` |
| `bone_block[axis=y]` | quartz pillar `155:2` |
| `lantern` | glowstone `89` |
| `chain` | iron bars `101` |
| `amethyst_block` | purple stained glass `95:10` |
| `kelp`, `seagrass`, `bubble_column` | water `9` |
| `oak_stairs[waterlogged=true]` | oak stairs (the block wins) `53:3` |
| `player_head[rotation=4]` | skull on the floor, rotation and skin kept `144:1` |
| `oak_leaves[persistent=false]` | non-decaying oak leaves `18:4` |
| `light` (invisible light block) | air: it's invisible and 1.8 has no equivalent |

## 🧩 Supported formats

| Input | Output |
|---|---|
| `.schem`: Sponge v1, v2, v3 (WorldEdit 7, FAWE), 1.13 → 26.x | `.schematic`: MCEdit / WorldEdit 6 format with legacy IDs |
| World folder or `.zip` from 1.13 → 26.x | Anvil world for 1.7.10–1.12 (`level.dat`, regions, players, maps) |

<details>
<summary><b>Command line</b> (for scripts and batch jobs)</summary>

```bash
Konwerter.exe --schem  input.schem  output.schematic  8   # 8 = 1.8.x  (7 = 1.7.10 … 12 = 1.12)
Konwerter.exe --world  "path/to/world"  "path/to/output"  8
Konwerter.exe --map-test states.txt 8 result.txt          # map one block state per line
```

</details>

## 🔨 Build from source

You need [Rust](https://rustup.rs) (stable) and, if you want to regenerate the block and translation tables, Python 3.

```bash
git clone https://github.com/viralson/konwerter
cd konwerter/rust
cargo build --release
# -> target/release/konwerter.exe
```

Or just double-click **`Zbuduj exe (Rust).bat`**.

<details>
<summary><b>Project layout</b></summary>

```
rust/                    the app (Rust + egui)
  src/app.rs             window, pages, settings
  src/mapping.rs         block-state → legacy id:data mapping
  src/legacy.rs          tile entities, items, entities in the old format
  src/schem.rs           .schem → .schematic
  src/world.rs           world conversion (parallel, Anvil)
  src/nbt.rs             NBT read/write
  src/data.rs            generated tables (do not edit by hand)
  assets/                generated translations, flags, icon
  tools/gen_data.py      regenerates data.rs + assets from the Python sources
konwerter_schem.py       mapping rules & tables (source of truth for data.rs)
jezyki*.py               the 50 translations
konwerter.py             the original Python version of the app
docs/                    README images
```

The block tables live in `konwerter_schem.py`. After changing them, run `python rust/tools/gen_data.py` and rebuild.

</details>

## ❓ FAQ

**Does it change my original file?**
No. It always writes a new file or a new world folder.

**Why did some water disappear?**
It didn't disappear. It was inside waterlogged blocks (stairs, slabs, fences in water). 1.8 can't have a block and water in the same spot, so the block is kept.

**Will it work with FAWE / WorldEdit 6 on 1.8?**
Yes. The output is the classic MCEdit `.schematic` that WorldEdit 6 and FAWE for 1.8 load with `//schematic load`.

**A block was replaced with something I don't like.**
Open the report to see the mapping, then add your own rule in `wlasne_mapowania.json` next to the exe.

<div align="center">
<br>
<sub>Made for builders who still play 1.8. ⛏</sub>
</div>
