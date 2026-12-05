# -*- coding: utf-8 -*-
"""Języki programu: 50 tłumaczeń, flagi rysowane w PIL, wykrywanie języka systemu."""
import math, re

LANGS = [('pl', 'Polski'), ('en', 'English'), ('de', 'Deutsch'), ('fr', 'Français'), ('es', 'Español'),
         ('pt', 'Português'), ('it', 'Italiano'), ('nl', 'Nederlands'), ('cs', 'Čeština'), ('sk', 'Slovenčina'),
         ('uk', 'Українська'), ('ru', 'Русский'), ('be', 'Беларуская'), ('lt', 'Lietuvių'), ('lv', 'Latviešu'),
         ('et', 'Eesti'), ('fi', 'Suomi'), ('sv', 'Svenska'), ('no', 'Norsk'), ('da', 'Dansk'), ('is', 'Íslenska'),
         ('hu', 'Magyar'), ('ro', 'Română'), ('bg', 'Български'), ('sr', 'Српски'), ('hr', 'Hrvatski'),
         ('sl', 'Slovenščina'), ('bs', 'Bosanski'), ('mk', 'Македонски'), ('sq', 'Shqip'), ('el', 'Ελληνικά'),
         ('tr', 'Türkçe'), ('ka', 'ქართული'), ('hy', 'Հայերեն'), ('az', 'Azərbaycan'), ('kk', 'Қазақша'),
         ('uz', 'Oʻzbek'), ('zh', '简体中文'), ('zh-tw', '繁體中文'), ('ja', '日本語'), ('ko', '한국어'),
         ('vi', 'Tiếng Việt'), ('id', 'Indonesia'), ('ms', 'Melayu'), ('tl', 'Filipino'), ('af', 'Afrikaans'),
         ('sw', 'Kiswahili'), ('ca', 'Català'), ('eu', 'Euskara'), ('gl', 'Galego')]
NAMES = dict(LANGS)
FONTS = {'zh': 'Microsoft YaHei UI', 'zh-tw': 'Microsoft JhengHei UI', 'ja': 'Yu Gothic UI', 'ko': 'Malgun Gothic'}

PL = r"""
app_sub=do Minecraft 1.8.8
nav_schem=Schematy
nav_world=Świat
nav_set=Ustawienia
tip=Wskazówka
tip1=Schemat wczytasz na serwerze 1.8.8 komendą\n//schematic load <nazwa>
tip2=Oryginalne pliki i światy nigdy nie są zmieniane - zawsze powstaje kopia.
tip3=Możesz upuścić cały folder ze schematami albo świat spakowany w .zip.
s_sub=Zamień pliki .schem (1.13+) na .schematic dla WorldEdit 1.8.8 - bez utraty bloków
s_drop=Upuść pliki .schem tutaj
s_drop2=albo kliknij, aby wybrać · działa też z całymi folderami
b_files=+ Pliki
b_folder=+ Folder
b_clear=Wyczyść listę
n_files=Plików: {n}
empty=Brak plików na liście\nupuść .schem powyżej
st_wait=oczekuje
st_run=konwertuję…
st_done=gotowe
st_unk=nieznane: {n}
st_err=błąd
b_report=Raport
save_to=Zapisz do
out_same=Obok pliku
out_dir=Wybrany folder
b_change=Zmień…
b_conv_s=Konwertuj schematy
no_new=Nie znaleziono nowych plików .schem
done_s=Gotowe: {a} z {b}
w_sub=Przenieś cały świat z 1.13 – 26.x do 1.8.8. Oryginał zostaje nietknięty.
w_drop=Upuść folder świata albo plik .zip
w_drop2=albo kliknij, aby wybrać z .minecraft/saves
save_as=Zapisz jako
height=Wysokość
h_auto=Auto
h_none=Bez zmian
h_custom=Własna
h_unit=bloków w górę (co 16)
h_hint=1.8 ma wysokość 0–255. Auto przesuwa świat tak, żeby się zmieścił (np. superflat z Y=-64 → Y=0).
transfer=Przenieś
sw_players=Graczy i ekwipunek
sw_maps=Mapy
sw_bedrock=Bedrock na dnie (gdy ucięty)
b_conv_w=Konwertuj świat
b_cancel=Przerwij
w_pick=Wybierz świat, żeby zacząć
w_ready=Gotowe do konwersji
w_legacy=Ten świat jest już w formacie 1.8 - możesz go od razu otworzyć w 1.8.8.
w_old=Świat z 1.9–1.12 - otwórz go raz w 1.13+ i dopiero wtedy konwertuj.
w_nolevel=Brak level.dat - zostanie utworzony automatycznie.
regions=Regiony: {n}
unzip=Rozpakowuję {f}…
starting=Startuję…
w_done=Gotowe - świat zapisany jako {name}
stat_chunks=Chunki
stat_blocks=Bloki
stat_tes=Skrzynie, tabliczki…
stat_ents=Byty
stat_players=Gracze
stat_time=Czas
b_open_world=Otwórz świat
t_world=Świat przekonwertowany w {t} s
need_dst=Podaj, gdzie zapisać nowy świat
same_dst=Nowy świat musi być w innym folderze niż oryginał
dst_exists=Folder docelowy już istnieje - zmień nazwę
cancelling=Przerywam…
set_sub=Jak zamieniać bloki, których nie ma w 1.8
set_blocks=Zamiana bloków
o_conc=Beton → wełna
o_conc_d=Wyłączone: beton zamieniany na utwardzoną glinę
o_leaf=Liście nie znikają
o_leaf_d=Liście nie opadają po wklejeniu, nawet bez pni obok
o_items=Zawartość skrzyń i pieców
o_items_d=Przenoś przedmioty (z enchantami i nazwami)
o_open=Otwórz folder po konwersji
o_open_d=Pokaż wynik w Eksploratorze
cm_title=Własne mapowania
cm_desc=Zmień dowolną zamianę, np. "minecraft:cherry_leaves": "18:4" (id:data z 1.8).
cm_open=Otwórz plik mapowań
cm_reload=Przeładuj
cm_loaded=Wczytano własnych mapowań: {n}
how_title=Jak wczytać wynik na 1.8.8
how1=Schemat: wrzuć .schematic do plugins/WorldEdit/schematics i wpisz //schematic load <nazwa>
how2=Świat: folder z końcówką _1.8.8 włóż do .minecraft/saves albo na serwer 1.8.8
lang=Język
lang_auto=Automatycznie (język systemu)
log=Dziennik
hide=Ukryj
show=Pokaż
clear=Wyczyść
welcome=Witaj! Upuść pliki .schem albo przejdź do zakładki „Świat”. Oryginały nigdy nie są zmieniane.
l_unknown=nieznane bloki → podobne:
l_items=przedmioty spoza 1.8:
l_ents=pominięte byty:
l_cut=bloków poza wysokością 0–255: {n} - zmień przesunięcie, jeśli trzeba
l_errors=chunków z błędem: {n} (szczegóły w raporcie)
r_search=Szukaj bloku…
r_only=tylko nieznane
r_src=Blok (nowa wersja)
r_cnt=Ilość
e_schem=To nie jest poprawny plik .schem
e_old_schematic=To już jest stary format .schematic (MCEdit)
e_big=Za duży schemat dla formatu .schematic
e_no_world=Nie znalazłem tu świata (brak level.dat i folderu region)
e_empty_region=Folder region jest pusty - nie ma tu bloków (pewnie stara kopia „OUTDATED”)
e_cancel=Przerwano
l_tall=Świat jest wyższy niż 256 bloków (limit 1.8) - zostaje Y 0–255, możesz ustawić własne przesunięcie
l_nolevel=Brak level.dat - utworzono nowy (pusty świat dookoła, spawn przy budowlach)
"""

EN = r"""
app_sub=for Minecraft 1.8.8
nav_schem=Schematics
nav_world=World
nav_set=Settings
tip=Tip
tip1=Load a schematic on a 1.8.8 server with\n//schematic load <name>
tip2=Original files and worlds are never changed - a copy is always created.
tip3=You can drop a whole folder of schematics or a world packed as .zip.
s_sub=Convert .schem files (1.13+) to .schematic for WorldEdit 1.8.8 - without losing blocks
s_drop=Drop .schem files here
s_drop2=or click to browse · whole folders work too
b_files=+ Files
b_folder=+ Folder
b_clear=Clear list
n_files=Files: {n}
empty=No files yet\ndrop .schem files above
st_wait=waiting
st_run=converting…
st_done=done
st_unk=unknown: {n}
st_err=error
b_report=Report
save_to=Save to
out_same=Next to file
out_dir=Chosen folder
b_change=Change…
b_conv_s=Convert schematics
no_new=No new .schem files found
done_s=Done: {a} of {b}
w_sub=Move a whole world from 1.13 – 26.x to 1.8.8. The original stays untouched.
w_drop=Drop a world folder or .zip file
w_drop2=or click to choose from .minecraft/saves
save_as=Save as
height=Height
h_auto=Auto
h_none=No change
h_custom=Custom
h_unit=blocks up (steps of 16)
h_hint=1.8 has a height of 0–255. Auto shifts the world so it fits (e.g. a superflat from Y=-64 → Y=0).
transfer=Transfer
sw_players=Players & inventory
sw_maps=Maps
sw_bedrock=Bedrock floor (if cut off)
b_conv_w=Convert world
b_cancel=Cancel
w_pick=Choose a world to start
w_ready=Ready to convert
w_legacy=This world is already in 1.8 format - you can open it in 1.8.8 right away.
w_old=World from 1.9–1.12 - open it once in 1.13+ and then convert it.
w_nolevel=No level.dat - it will be created automatically.
regions=Regions: {n}
unzip=Unpacking {f}…
starting=Starting…
w_done=Done - world saved as {name}
stat_chunks=Chunks
stat_blocks=Blocks
stat_tes=Chests, signs…
stat_ents=Entities
stat_players=Players
stat_time=Time
b_open_world=Open world
t_world=World converted in {t} s
need_dst=Choose where to save the new world
same_dst=The new world must be in a different folder than the original
dst_exists=Target folder already exists - choose another name
cancelling=Cancelling…
set_sub=How to replace blocks that don't exist in 1.8
set_blocks=Block replacement
o_conc=Concrete → wool
o_conc_d=Off: concrete becomes hardened clay
o_leaf=Leaves don't decay
o_leaf_d=Leaves stay after pasting, even without logs nearby
o_items=Chest and furnace contents
o_items_d=Keep items (with enchantments and names)
o_open=Open folder after converting
o_open_d=Show the result in Explorer
cm_title=Custom mappings
cm_desc=Change any replacement, e.g. "minecraft:cherry_leaves": "18:4" (1.8 id:data).
cm_open=Open mappings file
cm_reload=Reload
cm_loaded=Custom mappings loaded: {n}
how_title=How to load the result in 1.8.8
how1=Schematic: put the .schematic into plugins/WorldEdit/schematics and type //schematic load <name>
how2=World: put the folder ending in _1.8.8 into .minecraft/saves or on a 1.8.8 server
lang=Language
lang_auto=Automatic (system language)
log=Log
hide=Hide
show=Show
clear=Clear
welcome=Hi! Drop .schem files or open the "World" tab. Originals are never changed.
l_unknown=unknown blocks → similar:
l_items=items not in 1.8:
l_ents=skipped entities:
l_cut=blocks outside height 0–255: {n} - change the shift if needed
l_errors=chunks with errors: {n} (details in the report)
r_search=Search block…
r_only=unknown only
r_src=Block (new version)
r_cnt=Count
e_schem=This is not a valid .schem file
e_old_schematic=This is already the old .schematic (MCEdit) format
e_big=Schematic too big for the .schematic format
e_no_world=No world found here (no level.dat or region folder)
e_empty_region=The region folder is empty - there are no blocks here (probably an old "OUTDATED" copy)
e_cancel=Cancelled
l_tall=The world is taller than 256 blocks (1.8 limit) - Y 0–255 is kept, you can set a custom shift
l_nolevel=No level.dat - a new one was created (empty world around, spawn near the builds)
"""

def _parse(block):
    out = {}
    for line in block.strip('\n').split('\n'):
        if '=' in line:
            k, v = line.split('=', 1)
            out[k.strip()] = v.replace('\\n', '\n')
    return out

KEYS = list(_parse(EN).keys())
_RAW = {'pl': PL, 'en': EN}
def _load_all():
    for mod in ('jezyki_a', 'jezyki_b', 'jezyki_c', 'jezyki_d'):
        try:
            m = __import__(mod); _RAW.update(m.DATA)
        except Exception:
            pass
_load_all()

_PH = re.compile(r'\{\w+\}')

# dodatkowe teksty: kod -> (utwórz skrót, skrót utworzony)
EXTRA = {
 'pl': ("Utwórz skrót na pulpicie", "Skrót utworzony na pulpicie"),
 'en': ("Create desktop shortcut", "Shortcut created on the desktop"),
 'de': ("Desktop-Verknüpfung erstellen", "Verknüpfung auf dem Desktop erstellt"),
 'fr': ("Créer un raccourci sur le bureau", "Raccourci créé sur le bureau"),
 'es': ("Crear acceso directo en el escritorio", "Acceso directo creado en el escritorio"),
 'pt': ("Criar atalho na área de trabalho", "Atalho criado na área de trabalho"),
 'it': ("Crea collegamento sul desktop", "Collegamento creato sul desktop"),
 'nl': ("Snelkoppeling op bureaublad maken", "Snelkoppeling op het bureaublad gemaakt"),
 'cs': ("Vytvořit zástupce na ploše", "Zástupce vytvořen na ploše"),
 'sk': ("Vytvoriť odkaz na pracovnej ploche", "Odkaz vytvorený na pracovnej ploche"),
 'uk': ("Створити ярлик на робочому столі", "Ярлик створено на робочому столі"),
 'ru': ("Создать ярлык на рабочем столе", "Ярлык создан на рабочем столе"),
 'be': ("Стварыць ярлык на працоўным стале", "Ярлык створаны на працоўным стале"),
 'lt': ("Sukurti nuorodą darbalaukyje", "Nuoroda sukurta darbalaukyje"),
 'lv': ("Izveidot saīsni darbvirsmā", "Saīsne izveidota darbvirsmā"),
 'et': ("Loo töölauale otsetee", "Otsetee loodi töölauale"),
 'fi': ("Luo pikakuvake työpöydälle", "Pikakuvake luotu työpöydälle"),
 'sv': ("Skapa genväg på skrivbordet", "Genväg skapad på skrivbordet"),
 'no': ("Lag snarvei på skrivebordet", "Snarvei laget på skrivebordet"),
 'da': ("Opret genvej på skrivebordet", "Genvej oprettet på skrivebordet"),
 'is': ("Búa til flýtileið á skjáborði", "Flýtileið búin til á skjáborði"),
 'hu': ("Asztali parancsikon létrehozása", "Parancsikon létrehozva az asztalon"),
 'ro': ("Creează comandă rapidă pe desktop", "Comandă rapidă creată pe desktop"),
 'bg': ("Създай пряк път на работния плот", "Прекият път е създаден на работния плот"),
 'sr': ("Направи пречицу на радној површини", "Пречица је направљена на радној површини"),
 'hr': ("Stvori prečac na radnoj površini", "Prečac je stvoren na radnoj površini"),
 'sl': ("Ustvari bližnjico na namizju", "Bližnjica ustvarjena na namizju"),
 'bs': ("Napravi prečicu na radnoj površini", "Prečica je napravljena na radnoj površini"),
 'mk': ("Создај кратенка на работната површина", "Кратенката е создадена на работната површина"),
 'sq': ("Krijo shkurtore në desktop", "Shkurtorja u krijua në desktop"),
 'el': ("Δημιουργία συντόμευσης στην επιφάνεια εργασίας", "Η συντόμευση δημιουργήθηκε στην επιφάνεια εργασίας"),
 'tr': ("Masaüstü kısayolu oluştur", "Masaüstünde kısayol oluşturuldu"),
 'ka': ("სამუშაო მაგიდაზე მალსახმობის შექმნა", "მალსახმობი შეიქმნა სამუშაო მაგიდაზე"),
 'hy': ("Ստեղծել դյուրանցում աշխատասեղանին", "Դյուրանցումը ստեղծվեց աշխատասեղանին"),
 'az': ("İş masasında qısayol yarat", "Qısayol iş masasında yaradıldı"),
 'kk': ("Жұмыс үстелінде таңбаша жасау", "Таңбаша жұмыс үстелінде жасалды"),
 'uz': ("Ish stolida yorliq yaratish", "Yorliq ish stolida yaratildi"),
 'zh': ("创建桌面快捷方式", "已在桌面创建快捷方式"),
 'zh-tw': ("建立桌面捷徑", "已在桌面建立捷徑"),
 'ja': ("デスクトップにショートカットを作成", "デスクトップにショートカットを作成しました"),
 'ko': ("바탕 화면 바로 가기 만들기", "바탕 화면에 바로 가기를 만들었어요"),
 'vi': ("Tạo lối tắt trên màn hình", "Đã tạo lối tắt trên màn hình"),
 'id': ("Buat pintasan di desktop", "Pintasan dibuat di desktop"),
 'ms': ("Cipta pintasan di desktop", "Pintasan dicipta di desktop"),
 'tl': ("Gumawa ng shortcut sa desktop", "Nagawa ang shortcut sa desktop"),
 'af': ("Skep kortpad op lessenaar", "Kortpad op lessenaar geskep"),
 'sw': ("Unda njia ya mkato kwenye eneo-kazi", "Njia ya mkato imeundwa kwenye eneo-kazi"),
 'ca': ("Crea una drecera a l'escriptori", "S'ha creat la drecera a l'escriptori"),
 'eu': ("Sortu lasterbidea mahaigainean", "Lasterbidea sortu da mahaigainean"),
 'gl': ("Crear atallo no escritorio", "Atallo creado no escritorio"),
}

def table(code):
    """Słownik tłumaczeń; brakujące / zepsute klucze -> angielski."""
    en = _parse(EN)
    t = _parse(_RAW.get(code, EN))
    out = {}
    for k in KEYS:
        v = t.get(k)
        if v is None or sorted(_PH.findall(v)) != sorted(_PH.findall(en[k])): v = en[k]
        out[k] = v
    ex = EXTRA.get(code, EXTRA['en'])
    out['shortcut'], out['shortcut_ok'] = ex
    return out

def check():
    """Raport kompletności tłumaczeń (do testów)."""
    en = _parse(EN); res = {}
    for code, _ in LANGS:
        t = _parse(_RAW.get(code, ''))
        miss = [k for k in KEYS if k not in t]
        bad = [k for k in KEYS if k in t and sorted(_PH.findall(t[k])) != sorted(_PH.findall(en[k]))]
        extra = [k for k in t if k not in en]
        res[code] = (len(t), miss, bad, extra)
    return res

def system_lang():
    name = ''
    try:
        import ctypes, locale
        name = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), '')
    except Exception:
        pass
    if not name:
        try:
            import locale; name = locale.getlocale()[0] or ''
        except Exception: name = ''
    name = name.lower().replace('-', '_')
    if name.startswith('zh'):
        return 'zh-tw' if any(x in name for x in ('tw', 'hk', 'mo', 'hant')) else 'zh'
    base = name.split('_')[0]
    base = {'nb': 'no', 'nn': 'no', 'fil': 'tl'}.get(base, base)
    return base if base in NAMES else 'en'

# ===================================================================== FLAGI
W0, H0 = 432, 288

def _star(d, cx, cy, r, fill, rot=-90.0):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.382
        a = math.radians(rot + i * 36)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=fill)

def _h(d, cols, weights=None):
    weights = weights or [1] * len(cols); tot = sum(weights); y = 0
    for c, w in zip(cols, weights):
        h = H0 * w / tot; d.rectangle([0, y, W0, y + h + 1], fill=c); y += h

def _v(d, cols):
    w = W0 / len(cols)
    for i, c in enumerate(cols): d.rectangle([i * w, 0, (i + 1) * w + 1, H0], fill=c)

def _nordic(d, bg, cross, inner=None):
    d.rectangle([0, 0, W0, H0], fill=bg)
    cx = W0 * 0.36; t = H0 * 0.22
    d.rectangle([cx - t / 2, 0, cx + t / 2, H0], fill=cross); d.rectangle([0, H0 / 2 - t / 2, W0, H0 / 2 + t / 2], fill=cross)
    if inner:
        t2 = t * 0.5
        d.rectangle([cx - t2 / 2, 0, cx + t2 / 2, H0], fill=inner); d.rectangle([0, H0 / 2 - t2 / 2, W0, H0 / 2 + t2 / 2], fill=inner)

def _crescent(d, cx, cy, r, fg, bg, off=0.22, star=True):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fg)
    r2 = r * 0.8; c2 = cx + r * off
    d.ellipse([c2 - r2, cy - r2, c2 + r2, cy + r2], fill=bg)
    if star: _star(d, cx + r * 0.95, cy, r * 0.42, fg, rot=0)

def _flag(code, d):
    W, H = W0, H0
    if code == 'pl': _h(d, ['#ffffff', '#dc143c'])
    elif code == 'en':
        d.rectangle([0, 0, W, H], fill='#012169')
        d.line([(0, 0), (W, H)], fill='#ffffff', width=int(H * 0.2)); d.line([(0, H), (W, 0)], fill='#ffffff', width=int(H * 0.2))
        d.line([(0, 0), (W, H)], fill='#c8102e', width=int(H * 0.07)); d.line([(0, H), (W, 0)], fill='#c8102e', width=int(H * 0.07))
        d.rectangle([W / 2 - H * 0.17, 0, W / 2 + H * 0.17, H], fill='#ffffff'); d.rectangle([0, H * 0.33, W, H * 0.67], fill='#ffffff')
        d.rectangle([W / 2 - H * 0.1, 0, W / 2 + H * 0.1, H], fill='#c8102e'); d.rectangle([0, H * 0.4, W, H * 0.6], fill='#c8102e')
    elif code == 'de': _h(d, ['#000000', '#dd0000', '#ffce00'])
    elif code == 'fr': _v(d, ['#0055a4', '#ffffff', '#ef4135'])
    elif code == 'es': _h(d, ['#aa151b', '#f1bf00', '#aa151b'], [1, 2, 1])
    elif code == 'pt':
        d.rectangle([0, 0, W, H], fill='#009c3b')
        d.polygon([(W * 0.08, H / 2), (W / 2, H * 0.1), (W * 0.92, H / 2), (W / 2, H * 0.9)], fill='#ffdf00')
        r = H * 0.25; d.ellipse([W / 2 - r, H / 2 - r, W / 2 + r, H / 2 + r], fill='#002776')
        d.arc([W / 2 - r * 1.6, H / 2 - r * 0.6, W / 2 + r * 1.2, H / 2 + r * 2.6], 230, 300, fill='#ffffff', width=int(H * 0.04))
    elif code == 'it': _v(d, ['#009246', '#ffffff', '#ce2b37'])
    elif code == 'nl': _h(d, ['#ae1c28', '#ffffff', '#21468b'])
    elif code == 'cs':
        _h(d, ['#ffffff', '#d7141a']); d.polygon([(0, 0), (W / 2, H / 2), (0, H)], fill='#11457e')
    elif code == 'sk':
        _h(d, ['#ffffff', '#0b4ea2', '#ee1c25'])
        x0, x1, y0, y1 = W * 0.18, W * 0.42, H * 0.22, H * 0.8
        d.rounded_rectangle([x0 - 6, y0 - 6, x1 + 6, y1 + 6], 40, fill='#ffffff')
        d.rounded_rectangle([x0, y0, x1, y1], 34, fill='#ee1c25')
        cx = (x0 + x1) / 2
        d.rectangle([cx - 8, y0 + 14, cx + 8, y1 - 40], fill='#ffffff')
        d.rectangle([cx - 38, y0 + 40, cx + 38, y0 + 54], fill='#ffffff'); d.rectangle([cx - 28, y0 + 74, cx + 28, y0 + 88], fill='#ffffff')
        d.ellipse([x0 + 4, y1 - 52, x1 - 4, y1 + 20], fill='#0b4ea2')
    elif code == 'uk': _h(d, ['#0057b7', '#ffd700'])
    elif code == 'ru': _h(d, ['#ffffff', '#0039a6', '#d52b1e'])
    elif code == 'be':
        _h(d, ['#c8313e', '#4aa657'], [2, 1]); d.rectangle([0, 0, W * 0.11, H], fill='#ffffff')
        for i in range(6):
            y = H * (i + 0.5) / 6; s = H * 0.05
            d.polygon([(W * 0.055, y - s), (W * 0.055 + s, y), (W * 0.055, y + s), (W * 0.055 - s, y)], fill='#c8313e')
    elif code == 'lt': _h(d, ['#fdb913', '#006a44', '#c1272d'])
    elif code == 'lv': _h(d, ['#9e3039', '#ffffff', '#9e3039'], [2, 1, 2])
    elif code == 'et': _h(d, ['#0072ce', '#000000', '#ffffff'])
    elif code == 'fi': _nordic(d, '#ffffff', '#002f6c')
    elif code == 'sv': _nordic(d, '#006aa7', '#fecc02')
    elif code == 'no': _nordic(d, '#ba0c2f', '#ffffff', '#00205b')
    elif code == 'da': _nordic(d, '#c8102e', '#ffffff')
    elif code == 'is': _nordic(d, '#02529c', '#ffffff', '#dc1e35')
    elif code == 'hu': _h(d, ['#ce2939', '#ffffff', '#477050'])
    elif code == 'ro': _v(d, ['#002b7f', '#fcd116', '#ce1126'])
    elif code == 'bg': _h(d, ['#ffffff', '#00966e', '#d62612'])
    elif code == 'sr':
        _h(d, ['#c6363c', '#0c4076', '#ffffff'])
        x0, x1, y0, y1 = W * 0.22, W * 0.38, H * 0.2, H * 0.72
        d.rounded_rectangle([x0, y0, x1, y1], 24, fill='#c6363c', outline='#f2c94c', width=8)
        cx = (x0 + x1) / 2; d.rectangle([cx - 6, y0 + 16, cx + 6, y1 - 16], fill='#ffffff'); d.rectangle([x0 + 12, H * 0.42, x1 - 12, H * 0.48], fill='#ffffff')
    elif code == 'hr':
        _h(d, ['#ff0000', '#ffffff', '#171796'])
        s = H * 0.075; x0 = W / 2 - 2.5 * s; y0 = H * 0.28
        d.rectangle([x0 - 5, y0 - 5, x0 + 5 * s + 5, y0 + 5 * s + 5], fill='#171796')
        for i in range(5):
            for j in range(5):
                d.rectangle([x0 + i * s, y0 + j * s, x0 + (i + 1) * s, y0 + (j + 1) * s], fill='#ff0000' if (i + j) % 2 == 0 else '#ffffff')
    elif code == 'sl':
        _h(d, ['#ffffff', '#005da4', '#ed1c24'])
        x0, x1, y0, y1 = W * 0.2, W * 0.36, H * 0.12, H * 0.56
        d.rounded_rectangle([x0, y0, x1, y1], 30, fill='#005da4', outline='#ed1c24', width=8)
        d.polygon([(x0 + 10, y1 - 30), ((x0 + x1) / 2, y0 + 40), (x1 - 10, y1 - 30)], fill='#ffffff')
        for k in range(3): _star(d, x0 + 30 + k * 30, y0 + 26 + (8 if k == 1 else 0), 9, '#ffd100')
    elif code == 'bs':
        d.rectangle([0, 0, W, H], fill='#002395'); d.polygon([(W * 0.26, 0), (W * 0.74, 0), (W * 0.74, H)], fill='#fecb00')
        for k in range(8): _star(d, W * 0.2 + k * W * 0.068, -H * 0.03 + k * H * 0.135, H * 0.05, '#ffffff')
    elif code == 'mk':
        d.rectangle([0, 0, W, H], fill='#d20000')
        cx, cy = W / 2, H / 2
        for a in range(8):
            ang = math.radians(a * 45 + 22.5 * 0); ln = 400; wd = 0.13
            d.polygon([(cx, cy), (cx + ln * math.cos(ang - wd), cy + ln * math.sin(ang - wd)),
                       (cx + ln * math.cos(ang + wd), cy + ln * math.sin(ang + wd))], fill='#ffe600')
        r = H * 0.15; d.ellipse([cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10], fill='#d20000')
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill='#ffe600')
    elif code == 'sq':
        d.rectangle([0, 0, W, H], fill='#e41e20'); cx, cy = W / 2, H / 2
        d.polygon([(cx, cy - 70), (cx + 30, cy - 20), (cx + 95, cy - 60), (cx + 70, cy + 10), (cx + 30, cy + 20),
                   (cx + 22, cy + 85), (cx, cy + 60), (cx - 22, cy + 85), (cx - 30, cy + 20), (cx - 70, cy + 10),
                   (cx - 95, cy - 60), (cx - 30, cy - 20)], fill='#000000')
    elif code == 'el':
        for i in range(9): d.rectangle([0, i * H / 9, W, (i + 1) * H / 9 + 1], fill='#0d5eaf' if i % 2 == 0 else '#ffffff')
        s = H * 5 / 9; d.rectangle([0, 0, s, s], fill='#0d5eaf')
        t = H / 9; d.rectangle([s / 2 - t / 2, 0, s / 2 + t / 2, s], fill='#ffffff'); d.rectangle([0, s / 2 - t / 2, s, s / 2 + t / 2], fill='#ffffff')
    elif code == 'tr':
        d.rectangle([0, 0, W, H], fill='#e30a17'); _crescent(d, W * 0.38, H / 2, H * 0.25, '#ffffff', '#e30a17')
    elif code == 'ka':
        d.rectangle([0, 0, W, H], fill='#ffffff'); t = H * 0.18
        d.rectangle([W / 2 - t / 2, 0, W / 2 + t / 2, H], fill='#ff0000'); d.rectangle([0, H / 2 - t / 2, W, H / 2 + t / 2], fill='#ff0000')
        for cx, cy in ((W * 0.22, H * 0.23), (W * 0.78, H * 0.23), (W * 0.22, H * 0.77), (W * 0.78, H * 0.77)):
            a, b = H * 0.11, H * 0.035
            d.rectangle([cx - b, cy - a, cx + b, cy + a], fill='#ff0000'); d.rectangle([cx - a, cy - b, cx + a, cy + b], fill='#ff0000')
    elif code == 'hy': _h(d, ['#d90012', '#0033a0', '#f2a800'])
    elif code == 'az':
        _h(d, ['#0092bc', '#e4002b', '#00af66']); _crescent(d, W * 0.47, H / 2, H * 0.12, '#ffffff', '#e4002b', 0.25)
    elif code == 'kk':
        d.rectangle([0, 0, W, H], fill='#00afca'); cx, cy, r = W / 2, H * 0.42, H * 0.16
        for a in range(32):
            ang = math.radians(a * 360 / 32)
            d.polygon([(cx + r * 1.1 * math.cos(ang - 0.08), cy + r * 1.1 * math.sin(ang - 0.08)),
                       (cx + r * 1.55 * math.cos(ang), cy + r * 1.55 * math.sin(ang)),
                       (cx + r * 1.1 * math.cos(ang + 0.08), cy + r * 1.1 * math.sin(ang + 0.08))], fill='#fec50c')
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill='#fec50c')
        d.polygon([(cx - 90, cy + 80), (cx, cy + 50), (cx + 90, cy + 80), (cx, cy + 66)], fill='#fec50c')
        d.rectangle([W * 0.04, 0, W * 0.09, H], fill='#fec50c')
    elif code == 'uz':
        _h(d, ['#0099b5', '#ffffff', '#1eb53a'])
        d.rectangle([0, H / 3 - 5, W, H / 3 + 5], fill='#ce1126'); d.rectangle([0, 2 * H / 3 - 5, W, 2 * H / 3 + 5], fill='#ce1126')
        _crescent(d, W * 0.13, H * 0.16, H * 0.1, '#ffffff', '#0099b5', 0.3, star=False)
        for k in range(3): _star(d, W * 0.27 + k * 26, H * 0.1, 8, '#ffffff')
        for k in range(3): _star(d, W * 0.27 + k * 26, H * 0.22, 8, '#ffffff')
    elif code == 'zh':
        d.rectangle([0, 0, W, H], fill='#ee1c25'); _star(d, W * 0.17, H * 0.27, H * 0.16, '#ffde00')
        for x, y in ((0.33, 0.1), (0.4, 0.2), (0.4, 0.34), (0.33, 0.44)): _star(d, W * x, H * y, H * 0.055, '#ffde00', rot=-60)
    elif code == 'zh-tw':
        d.rectangle([0, 0, W, H], fill='#fe0000'); d.rectangle([0, 0, W / 2, H / 2], fill='#000095')
        cx, cy, r = W / 4, H / 4, H * 0.07
        for a in range(12):
            ang = math.radians(a * 30)
            d.polygon([(cx + r * 1.2 * math.cos(ang - 0.25), cy + r * 1.2 * math.sin(ang - 0.25)),
                       (cx + r * 2.2 * math.cos(ang), cy + r * 2.2 * math.sin(ang)),
                       (cx + r * 1.2 * math.cos(ang + 0.25), cy + r * 1.2 * math.sin(ang + 0.25))], fill='#ffffff')
        d.ellipse([cx - r * 1.25, cy - r * 1.25, cx + r * 1.25, cy + r * 1.25], fill='#ffffff')
    elif code == 'ja':
        d.rectangle([0, 0, W, H], fill='#ffffff'); r = H * 0.3; d.ellipse([W / 2 - r, H / 2 - r, W / 2 + r, H / 2 + r], fill='#bc002d')
    elif code == 'ko':
        d.rectangle([0, 0, W, H], fill='#ffffff'); cx, cy, r = W / 2, H / 2, H * 0.25; rot = -33.7
        d.pieslice([cx - r, cy - r, cx + r, cy + r], 180 + rot, 360 + rot, fill='#cd2e3a')
        d.pieslice([cx - r, cy - r, cx + r, cy + r], rot, 180 + rot, fill='#0047a0')
        a = math.radians(rot); hr = r / 2
        for sgn, col in ((-1, '#cd2e3a'), (1, '#0047a0')):
            x, y = cx + sgn * hr * math.cos(a), cy + sgn * hr * math.sin(a)
            d.ellipse([x - hr, y - hr, x + hr, y + hr], fill=col)
        for k, ang in enumerate((-146.3, -33.7, 33.7, 146.3)):
            ar = math.radians(ang); dist = H * 0.4
            bx, by = cx + dist * math.cos(ar), cy + dist * math.sin(ar)
            px, py = -math.sin(ar), math.cos(ar)
            for j in (-1, 0, 1):
                ox, oy = bx + j * 16 * math.cos(ar), by + j * 16 * math.sin(ar)
                L, T = 34, 5
                d.polygon([(ox + px * L + math.cos(ar) * T, oy + py * L + math.sin(ar) * T),
                           (ox - px * L + math.cos(ar) * T, oy - py * L + math.sin(ar) * T),
                           (ox - px * L - math.cos(ar) * T, oy - py * L - math.sin(ar) * T),
                           (ox + px * L - math.cos(ar) * T, oy + py * L - math.sin(ar) * T)], fill='#000000')
    elif code == 'vi':
        d.rectangle([0, 0, W, H], fill='#da251d'); _star(d, W / 2, H / 2 + 6, H * 0.3, '#ffff00')
    elif code == 'id': _h(d, ['#ce1126', '#ffffff'])
    elif code == 'ms':
        for i in range(14): d.rectangle([0, i * H / 14, W, (i + 1) * H / 14 + 1], fill='#cc0001' if i % 2 == 0 else '#ffffff')
        d.rectangle([0, 0, W / 2, H * 8 / 14], fill='#010066')
        _crescent(d, W * 0.2, H * 0.29, H * 0.17, '#ffcc00', '#010066', 0.3, star=False)
        _star(d, W * 0.36, H * 0.29, H * 0.09, '#ffcc00')
    elif code == 'tl':
        _h(d, ['#0038a8', '#ce1126']); d.polygon([(0, 0), (W * 0.43, H / 2), (0, H)], fill='#ffffff')
        cx, cy, r = W * 0.15, H / 2, H * 0.08
        for a in range(8):
            ang = math.radians(a * 45)
            d.polygon([(cx + r * math.cos(ang - 0.3), cy + r * math.sin(ang - 0.3)), (cx + r * 2 * math.cos(ang), cy + r * 2 * math.sin(ang)),
                       (cx + r * math.cos(ang + 0.3), cy + r * math.sin(ang + 0.3))], fill='#fcd116')
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill='#fcd116')
        for x, y in ((0.05, 0.1), (0.05, 0.9), (0.37, 0.5)): _star(d, W * x, H * y, H * 0.045, '#fcd116')
    elif code == 'af':
        d.rectangle([0, 0, W, H / 2], fill='#e03c31'); d.rectangle([0, H / 2, W, H], fill='#001489')
        cx = W * 0.4
        d.line([(-20, -20), (cx, H / 2), (-20, H + 20)], fill='#ffffff', width=int(H * 0.34), joint='curve')
        d.rectangle([cx, H / 2 - H * 0.17, W, H / 2 + H * 0.17], fill='#ffffff')
        d.line([(-20, -20), (cx, H / 2), (-20, H + 20)], fill='#007749', width=int(H * 0.2), joint='curve')
        d.rectangle([cx, H / 2 - H * 0.1, W, H / 2 + H * 0.1], fill='#007749')
        d.polygon([(0, H * 0.15), (W * 0.3, H / 2), (0, H * 0.85)], fill='#ffb612')
        d.polygon([(0, H * 0.25), (W * 0.22, H / 2), (0, H * 0.75)], fill='#000000')
    elif code == 'sw':
        _h(d, ['#000000', '#ffffff', '#bb0000', '#ffffff', '#006600'], [6, 1, 6, 1, 6])
        cx, cy = W / 2, H / 2
        d.ellipse([cx - 44, cy - 92, cx + 44, cy + 92], fill='#000000'); d.ellipse([cx - 30, cy - 80, cx + 30, cy + 80], fill='#bb0000')
        d.ellipse([cx - 10, cy - 30, cx + 10, cy + 30], fill='#ffffff')
    elif code == 'ca':
        for i in range(9): d.rectangle([0, i * H / 9, W, (i + 1) * H / 9 + 1], fill='#fcdd09' if i % 2 == 0 else '#da121a')
    elif code == 'eu':
        d.rectangle([0, 0, W, H], fill='#d52b1e'); t = int(H * 0.14)
        d.line([(0, 0), (W, H)], fill='#009b48', width=t); d.line([(0, H), (W, 0)], fill='#009b48', width=t)
        d.rectangle([W / 2 - t / 2, 0, W / 2 + t / 2, H], fill='#ffffff'); d.rectangle([0, H / 2 - t / 2, W, H / 2 + t / 2], fill='#ffffff')
    elif code == 'gl':
        d.rectangle([0, 0, W, H], fill='#ffffff'); d.line([(-10, -10), (W + 10, H + 10)], fill='#0099cc', width=int(H * 0.26))
    else:
        d.rectangle([0, 0, W, H], fill='#5d6573')

_FLAG_CACHE = {}
def flag_image(code, w=108, h=72):
    """Obrazek flagi (PIL.Image RGBA) z zaokrąglonymi rogami."""
    key = (code, w, h)
    if key in _FLAG_CACHE: return _FLAG_CACHE[key]
    from PIL import Image, ImageDraw
    img = Image.new('RGB', (W0, H0), '#ffffff'); d = ImageDraw.Draw(img)
    try: _flag(code, d)
    except Exception: d.rectangle([0, 0, W0, H0], fill='#5d6573')
    mask = Image.new('L', (W0, H0), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, W0 - 1, H0 - 1], 34, fill=255)
    out = Image.new('RGBA', (W0, H0), (0, 0, 0, 0)); out.paste(img, (0, 0), mask)
    border = Image.new('RGBA', (W0, H0), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle([1, 1, W0 - 2, H0 - 2], 34, outline=(0, 0, 0, 70), width=6)
    out = Image.alpha_composite(out, border).resize((w, h), Image.LANCZOS)
    _FLAG_CACHE[key] = out
    return out

def globe_image(w=108, h=72):
    from PIL import Image, ImageDraw
    img = Image.new('RGBA', (W0, H0), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, W0 - 1, H0 - 1], 34, fill='#2a303b')
    cx, cy, r = W0 / 2, H0 / 2, H0 * 0.36
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline='#3ecf8e', width=14)
    d.ellipse([cx - r * 0.45, cy - r, cx + r * 0.45, cy + r], outline='#3ecf8e', width=10)
    d.line([(cx - r, cy), (cx + r, cy)], fill='#3ecf8e', width=10)
    d.line([(cx, cy - r), (cx, cy + r)], fill='#3ecf8e', width=10)
    return img.resize((w, h), Image.LANCZOS)
