# -*- coding: utf-8 -*-
"""Konwerter 1.8.8 - okno programu (CustomTkinter): schematy .schem -> .schematic i światy 1.13+ -> 1.8.8.
50 języków (automatycznie wg systemu), flagi rysowane w programie."""
import os, sys, json, threading, queue, traceback, multiprocessing, subprocess, random

APP_VER = "3.0"
FROZEN = getattr(sys, 'frozen', False)
HERE = os.path.dirname(os.path.abspath(__file__))          # przy .exe: rozpakowane zasoby (_MEIPASS)
EXE_DIR = os.path.dirname(sys.executable) if FROZEN else HERE
def self_cmd():
    """Polecenie uruchamiające program ponownie (skrypt albo .exe)."""
    if FROZEN: return [sys.executable]
    return [sys.executable, os.path.join(HERE, 'konwerter.py')]

# ------------------------------------------------------------------ kolory
BG = "#0e1014"; SIDE = "#12151b"; CARD = "#171b22"; CARD2 = "#1e232c"; CARD3 = "#262c37"
BORDER = "#2a303b"; TEXT = "#e9edf3"; MUTED = "#8b93a3"; DIM = "#5d6573"
ACC = "#3ecf8e"; ACC_H = "#33b47a"; ACC_D = "#1d3a2e"
WARN = "#f5b942"; WARN_D = "#3a3020"; ERR = "#ff6b6b"; ERR_D = "#3d2226"; INFO = "#5aa9ff"; INFO_D = "#1e2c40"

def _ensure(mods):
    missing = []
    for m, pkg in mods:
        try: __import__(m)
        except ImportError: missing.append(pkg)
    if not missing: return True
    py = sys.executable.replace('pythonw.exe', 'python.exe')
    try:
        subprocess.run([py, '-m', 'pip', 'install', '--quiet'] + missing, timeout=600,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        for m, _ in mods: __import__(m)
        return True
    except Exception:
        return False

def run_app(initial):
    if not _ensure([('customtkinter', 'customtkinter'), ('PIL', 'pillow')]):
        import tkinter.messagebox as mb
        mb.showerror("Konwerter", "pip install customtkinter pillow")
        return
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    import customtkinter as ctk
    import konwerter_schem as K
    import jezyki as J
    import ikona
    ICO = os.path.join(HERE, 'konwerter.ico')
    if FROZEN and not os.path.isfile(ICO): ICO = os.path.join(K.APP_DIR, 'konwerter.ico')
    try: ikona.ensure_ico(ICO)
    except Exception: ICO = None
    try:   # własna ikona na pasku zadań (zamiast ikony Pythona)
        import ctypes; ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Konwerter188.App')
    except Exception: pass
    try:
        import konwerter_swiat as W; WORLD_OK = True; WORLD_ERR = ''
    except Exception as e:
        W = None; WORLD_OK = False; WORLD_ERR = str(e)
    DND = False
    try:
        from tkinterdnd2 import TkinterDnD, DND_FILES
        ctk.set_ctk_parent_class(TkinterDnD.Tk); DND = True
    except Exception:
        pass
    try:
        import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception: pass
    K.load_custom()

    cfg = {'concrete_wool': True, 'leaves_persist': True, 'items': True, 'open_after': False, 'outdir': '',
           'w_nether': True, 'w_end': True, 'w_players': True, 'w_maps': True, 'w_bedrock': True, 'log_open': True,
           'lang': 'auto', 'target': 8}
    try:
        with open(K.SETTINGS_FILE, encoding='utf-8') as f: cfg.update(json.load(f))
    except Exception: pass

    # ------------------------------------------------------------ język
    LANG = os.environ.get('KONWERTER_LANG') or cfg.get('lang', 'auto')
    CODE = J.system_lang() if LANG == 'auto' else (LANG if LANG in J.NAMES else 'en')
    TRT = J.table(CODE)
    # ------------------------------------------------------------ wersja docelowa
    try: TGT = int(os.environ.get('KONWERTER_TARGET') or cfg.get('target', 8))
    except Exception: TGT = 8
    K.set_target(TGT); TGT = K.TARGET; VER = K.TARGET_LABEL[TGT]
    import re as _re
    _vre = _re.compile(r'(?<![\d.])1\.8(?:\.8)?(?![\d])')
    TRT = {k: _vre.sub(VER, v) for k, v in TRT.items()}
    K.TR.clear(); K.TR.update(TRT)
    def T(key, **kw):
        s = TRT.get(key, key)
        try: return s.format(**kw)
        except Exception: return s
    FAM = J.FONTS.get(CODE, 'Segoe UI')

    ctk.set_appearance_mode("dark")
    root = ctk.CTk(fg_color=BG)
    root.title("Konwerter  →  Minecraft " + VER)
    root.geometry("1180x800"); root.minsize(980, 680)
    if DND:
        try: root.TkdndVersion = TkinterDnD._require(root)
        except Exception: DND = False

    F = lambda s=13, w='normal': ctk.CTkFont(family=FAM, size=s, weight=w)
    FT = ctk.CTkFont(family=FAM, size=26, weight='bold')
    q = queue.Queue(); busy = [False]; cancel = threading.Event()

    def flag_ctk(code, w=27, h=18):
        img = J.globe_image() if code == 'auto' else J.flag_image(code)
        return ctk.CTkImage(light_image=img, dark_image=img, size=(w, h))

    # ------------------------------------------------------------ ikona okna i logo
    def set_icon(win):
        if ICO:
            try: win.iconbitmap(ICO)
            except Exception: pass
    set_icon(root)
    _logo = ikona.render(256); _blk = ikona.render(128, badge=False, bg=False)
    LOGO = ctk.CTkImage(light_image=_logo, dark_image=_logo, size=(52, 52))
    BLOCK = ctk.CTkImage(light_image=_blk, dark_image=_blk, size=(46, 46))

    # ------------------------------------------------------------ układ
    root.grid_columnconfigure(1, weight=1); root.grid_rowconfigure(0, weight=1)
    side = ctk.CTkFrame(root, fg_color=SIDE, corner_radius=0, width=232)
    side.grid(row=0, column=0, sticky='nsw'); side.grid_propagate(False)
    mainw = ctk.CTkFrame(root, fg_color=BG, corner_radius=0)
    mainw.grid(row=0, column=1, sticky='nsew')
    mainw.grid_columnconfigure(0, weight=1); mainw.grid_rowconfigure(0, weight=1)

    logo = ctk.CTkFrame(side, fg_color='transparent'); logo.pack(fill='x', padx=20, pady=(26, 18))
    ctk.CTkLabel(logo, text='', image=LOGO, width=52, height=52).pack(side='left')
    lt = ctk.CTkFrame(logo, fg_color='transparent'); lt.pack(side='left', padx=(12, 0))
    ctk.CTkLabel(lt, text="Konwerter", font=F(19, 'bold'), text_color=TEXT, height=24).pack(anchor='w')
    ctk.CTkLabel(lt, text="Minecraft", font=F(12), text_color=MUTED, height=18).pack(anchor='w')
    verbtn = ctk.CTkButton(side, text="→  Minecraft " + VER + "   ▾", height=40, corner_radius=10, fg_color=ACC_D,
                           hover_color='#24503d', text_color=ACC, font=F(14, 'bold'), border_width=1, border_color=ACC)
    verbtn.configure(command=lambda: ver_menu(verbtn))
    verbtn.pack(fill='x', padx=16, pady=(0, 16))
    ctk.CTkFrame(side, fg_color=BORDER, height=1).pack(fill='x', padx=20, pady=(0, 14))

    pages = {}; navbtns = {}; navbars = {}
    def show(name):
        for n, p in pages.items():
            if n == name: p.grid(row=0, column=0, sticky='nsew')
            else: p.grid_remove()
        for n, b in navbtns.items():
            sel = n == name
            b.configure(fg_color=CARD2 if sel else 'transparent', text_color=TEXT if sel else MUTED)
            navbars[n].configure(fg_color=ACC if sel else SIDE)
    def nav(name, label, icon):
        row = ctk.CTkFrame(side, fg_color='transparent'); row.pack(fill='x', padx=12, pady=2)
        bar = ctk.CTkFrame(row, fg_color=SIDE, width=4, height=36, corner_radius=2); bar.pack(side='left', padx=(0, 6))
        b = ctk.CTkButton(row, text="  %s    %s" % (icon, label), anchor='w', height=42, corner_radius=10,
                          fg_color='transparent', hover_color=CARD2, text_color=MUTED, font=F(14, 'bold'),
                          command=lambda: show(name))
        b.pack(side='left', fill='x', expand=True)
        navbtns[name] = b; navbars[name] = bar
    nav('schem', T('nav_schem'), '🧱'); nav('world', T('nav_world'), '🌍'); nav('settings', T('nav_set'), '⚙')

    ctk.CTkLabel(side, text="v" + APP_VER, font=F(11), text_color=DIM).pack(side='bottom', pady=(0, 10))
    langbtn = ctk.CTkButton(side, text="  " + J.NAMES[CODE] + ("  ·  Auto" if LANG == 'auto' else ""),
                            image=flag_ctk(CODE), compound='left', anchor='w', height=38, corner_radius=10,
                            fg_color=CARD, hover_color=CARD2, text_color=TEXT, font=F(12),
                            border_width=1, border_color=BORDER, command=lambda: lang_menu(langbtn, up=True))
    langbtn.pack(side='bottom', fill='x', padx=16, pady=(0, 8))
    tip = ctk.CTkFrame(side, fg_color=CARD, corner_radius=12)
    tip.pack(side='bottom', fill='x', padx=16, pady=(0, 10))
    ctk.CTkLabel(tip, text="💡  " + T('tip'), font=F(12, 'bold'), text_color=TEXT).pack(anchor='w', padx=14, pady=(10, 0))
    tip_lbl = ctk.CTkLabel(tip, text="", font=F(11), text_color=MUTED, justify='left', wraplength=180)
    tip_lbl.pack(anchor='w', padx=14, pady=(2, 12))
    TIPS = [T('tip1'), T('tip2'), T('tip3')]
    tip_i = [0]
    def rot_tip():
        tip_lbl.configure(text=TIPS[tip_i[0] % len(TIPS)]); tip_i[0] += 1; root.after(9000, rot_tip)
    rot_tip()

    # ------------------------------------------------------------ helpers UI
    def page(name, title, sub, scroll=False):
        if scroll:
            p = ctk.CTkScrollableFrame(mainw, fg_color=BG, corner_radius=0, scrollbar_button_color=CARD3,
                                       scrollbar_button_hover_color=BORDER)
        else:
            p = ctk.CTkFrame(mainw, fg_color=BG, corner_radius=0)
        p.grid_columnconfigure(0, weight=1)
        h = ctk.CTkFrame(p, fg_color='transparent'); h.grid(row=0, column=0, sticky='ew', padx=32, pady=(26, 14))
        ctk.CTkLabel(h, text=title, font=FT, text_color=TEXT, height=34).pack(anchor='w')
        ctk.CTkLabel(h, text=sub, font=F(13), text_color=MUTED, height=20, wraplength=820, justify='left').pack(anchor='w')
        pages[name] = p
        return p
    def card(parent, **kw):
        return ctk.CTkFrame(parent, fg_color=CARD, corner_radius=16, border_width=1, border_color=BORDER, **kw)
    def btn2(parent, text, cmd, w=110, **kw):
        return ctk.CTkButton(parent, text=text, command=cmd, width=w, height=36, corner_radius=10, fg_color=CARD2,
                             hover_color=CARD3, text_color=TEXT, font=F(13), border_width=1, border_color=BORDER, **kw)
    def btn1(parent, text, cmd, w=200):
        return ctk.CTkButton(parent, text=text, command=cmd, width=w, height=46, corner_radius=12, fg_color=ACC,
                             hover_color=ACC_H, text_color='#08140e', font=F(15, 'bold'))
    PILL = {'ok': (ACC_D, ACC), 'warn': (WARN_D, WARN), 'err': (ERR_D, ERR), 'run': (INFO_D, INFO), 'm': (CARD3, MUTED)}
    def pill(parent, text, kind='m'):
        col = PILL[kind]
        return ctk.CTkLabel(parent, text="  %s  " % text, fg_color=col[0], text_color=col[1], corner_radius=10,
                            font=F(12, 'bold'), height=26)
    def set_pill(p, text, kind):
        col = PILL[kind]; p.configure(text="  %s  " % text, fg_color=col[0], text_color=col[1])
    def segmented(parent, values, **kw):
        return ctk.CTkSegmentedButton(parent, values=values, font=F(12), height=32, selected_color=ACC,
                                      selected_hover_color=ACC_H, unselected_color=CARD2, unselected_hover_color=CARD3,
                                      fg_color=CARD2, text_color=TEXT, **kw)
    def dropzone(parent, title, sub, on_click, on_drop):
        z = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=18, border_width=2, border_color=BORDER, height=150)
        z.pack_propagate(False)
        inner = ctk.CTkFrame(z, fg_color='transparent'); inner.place(relx=0.5, rely=0.5, anchor='center')
        ic = ctk.CTkLabel(inner, text="⬇", font=F(24, 'bold'), width=56, height=56, corner_radius=28, fg_color=ACC_D,
                          text_color=ACC)
        ic.pack(pady=(0, 8))
        t1 = ctk.CTkLabel(inner, text=title, font=F(16, 'bold'), text_color=TEXT, height=22); t1.pack()
        t2 = ctk.CTkLabel(inner, text=sub, font=F(12), text_color=MUTED, height=18); t2.pack()
        def hover(on): z.configure(border_color=ACC if on else BORDER, fg_color='#1a2029' if on else CARD)
        for w in (z, inner, ic, t1, t2):
            w.bind('<Button-1>', lambda e: on_click()); w.bind('<Enter>', lambda e: hover(True))
            w.bind('<Leave>', lambda e: hover(False))
            try: w.configure(cursor='hand2')
            except Exception: pass
        if DND:
            try:
                z.drop_target_register(DND_FILES)
                z.dnd_bind('<<Drop>>', lambda e: (hover(False), on_drop(root.tk.splitlist(e.data))))
                z.dnd_bind('<<DropEnter>>', lambda e: (hover(True), e.action)[1])
                z.dnd_bind('<<DropLeave>>', lambda e: hover(False))
            except Exception: pass
        return z

    toast_box = [None]
    def toast(text, kind='ok'):
        if toast_box[0] is not None:
            try: toast_box[0].destroy()
            except Exception: pass
        col = {'ok': ACC, 'warn': WARN, 'err': ERR}.get(kind, INFO)
        t = ctk.CTkFrame(mainw, fg_color=CARD2, corner_radius=12, border_width=1, border_color=col)
        ctk.CTkLabel(t, text={'ok': '✔', 'warn': '!', 'err': '✖'}.get(kind, 'i'), text_color=col, font=F(16, 'bold'),
                     width=26).pack(side='left', padx=(14, 4), pady=12)
        ctk.CTkLabel(t, text=text, text_color=TEXT, font=F(13), wraplength=360, justify='left').pack(side='left', padx=(0, 16))
        t.place(relx=1.0, rely=1.0, x=-24, y=-24, anchor='se'); t.lift()
        toast_box[0] = t
        root.after(4500, lambda: (t.destroy() if t.winfo_exists() else None))

    # ------------------------------------------------------------ DZIENNIK
    logwrap = ctk.CTkFrame(mainw, fg_color='transparent'); logwrap.grid(row=1, column=0, sticky='ew', padx=32, pady=(0, 18))
    lh = ctk.CTkFrame(logwrap, fg_color='transparent'); lh.pack(fill='x')
    ctk.CTkLabel(lh, text=T('log'), font=F(13, 'bold'), text_color=MUTED).pack(side='left')
    logbox = ctk.CTkTextbox(logwrap, height=118, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER,
                            text_color=TEXT, font=ctk.CTkFont(family='Consolas' if CODE not in J.FONTS else FAM, size=12),
                            wrap='word')
    for nm, col in (('ok', ACC), ('err', ERR), ('warn', WARN), ('m', MUTED), ('info', INFO)):
        logbox.tag_config(nm, foreground=col)
    def toggle_log():
        if logbox.winfo_ismapped(): logbox.pack_forget(); tgl.configure(text=T('show') + " ▴"); cfg['log_open'] = False
        else: logbox.pack(fill='x', pady=(6, 0)); tgl.configure(text=T('hide') + " ▾"); cfg['log_open'] = True
    tgl = ctk.CTkButton(lh, text=T('hide') + " ▾", width=80, height=24, fg_color='transparent', hover_color=CARD2,
                        text_color=MUTED, font=F(12), command=toggle_log)
    tgl.pack(side='right')
    ctk.CTkButton(lh, text=T('clear'), width=80, height=24, fg_color='transparent', hover_color=CARD2, text_color=MUTED,
                  font=F(12), command=lambda: logbox.delete('1.0', 'end')).pack(side='right')
    if cfg.get('log_open', True): logbox.pack(fill='x', pady=(6, 0))
    else: tgl.configure(text=T('show') + " ▴")
    def log(msg, tag=None):
        logbox.insert('end', msg + "\n", tag); logbox.see('end')

    # ============================================================ STRONA: SCHEMATY
    ps = page('schem', T('nav_schem'), T('s_sub'))
    ps.grid_rowconfigure(3, weight=1)
    files = []; results = {}; rows = {}

    def add_one(p):
        if p in files: return 0
        files.append(p); return 1
    def add_paths(paths):
        added = 0; worlds = []
        for p in paths:
            p = os.path.abspath(p)
            if os.path.isdir(p):
                if os.path.isfile(os.path.join(p, 'level.dat')) or os.path.isdir(os.path.join(p, 'region')):
                    worlds.append(p); continue
                for r, _, fs in os.walk(p):
                    for fn in sorted(fs):
                        if fn.lower().endswith('.schem'): added += add_one(os.path.join(r, fn))
            elif os.path.isfile(p):
                if os.path.basename(p).lower() == 'level.dat': worlds.append(os.path.dirname(p))
                elif p.lower().endswith(('.zip', '.mca')): worlds.append(p if p.lower().endswith('.zip') else os.path.dirname(p))
                else: added += add_one(p)
        refresh_list()
        if worlds: show('world'); set_world(worlds[0])
        elif added == 0 and paths: toast(T('no_new'), 'warn')
    def pick_files():
        if busy[0]: return
        add_paths(list(filedialog.askopenfilenames(filetypes=[("Sponge .schem", "*.schem"), ("*", "*.*")])))
    def pick_dir():
        if busy[0]: return
        d = filedialog.askdirectory()
        if d: add_paths([d])

    dropzone(ps, T('s_drop'), T('s_drop2'), pick_files, add_paths).grid(row=1, column=0, sticky='ew', padx=32)
    tb = ctk.CTkFrame(ps, fg_color='transparent'); tb.grid(row=2, column=0, sticky='ew', padx=32, pady=(14, 8))
    btn2(tb, T('b_files'), pick_files, w=120).pack(side='left')
    btn2(tb, T('b_folder'), pick_dir, w=120).pack(side='left', padx=8)
    def clear():
        if busy[0]: return
        files.clear(); results.clear(); refresh_list()
    btn2(tb, T('b_clear'), clear, w=130).pack(side='left')
    cnt_lbl = ctk.CTkLabel(tb, text="", font=F(12), text_color=MUTED); cnt_lbl.pack(side='right')

    lst = ctk.CTkScrollableFrame(ps, fg_color=CARD, corner_radius=16, border_width=1, border_color=BORDER,
                                 scrollbar_button_color=CARD3, scrollbar_button_hover_color=BORDER)
    lst.grid(row=3, column=0, sticky='nsew', padx=32)
    lst.grid_columnconfigure(0, weight=1)
    empty = ctk.CTkLabel(lst, text=T('empty'), font=F(13), text_color=DIM, justify='center')

    def remove(p):
        if busy[0]: return
        if p in files: files.remove(p)
        results.pop(p, None); refresh_list()
    def make_row(p):
        r = ctk.CTkFrame(lst, fg_color=CARD2, corner_radius=12)
        r.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(r, text="📄", font=F(18), width=36).grid(row=0, column=0, rowspan=2, padx=(12, 6), pady=10)
        ctk.CTkLabel(r, text=os.path.basename(p), font=F(14, 'bold'), text_color=TEXT, anchor='w', height=20).grid(row=0, column=1, sticky='ew', pady=(10, 0))
        sub = ctk.CTkLabel(r, text=os.path.dirname(p), font=F(11), text_color=DIM, anchor='w', height=16)
        sub.grid(row=1, column=1, sticky='ew', pady=(0, 10))
        pl = pill(r, T('st_wait'), 'm'); pl.grid(row=0, column=2, rowspan=2, padx=8)
        rep = ctk.CTkButton(r, text=T('b_report'), width=80, height=28, corner_radius=8, fg_color=CARD3, hover_color=BORDER,
                            text_color=TEXT, font=F(12), command=lambda: show_report(p))
        ctk.CTkButton(r, text="✕", width=30, height=28, corner_radius=8, fg_color='transparent', hover_color=ERR_D,
                      text_color=MUTED, font=F(13), command=lambda: remove(p)).grid(row=0, column=4, rowspan=2, padx=(0, 10))
        return {'frame': r, 'pill': pl, 'sub': sub, 'rep': rep}
    def refresh_list():
        for p in list(rows):
            if p not in files: rows[p]['frame'].destroy(); del rows[p]
        for i, p in enumerate(files):
            if p not in rows: rows[p] = make_row(p)
            rows[p]['frame'].grid(row=i, column=0, sticky='ew', padx=10, pady=(10 if i == 0 else 0, 8))
        if files: empty.grid_forget()
        else: empty.grid(row=0, column=0, pady=60)
        cnt_lbl.configure(text=T('n_files', n=len(files)) if files else "")
    def row_status(p, text, kind, sub=None, report=False):
        r = rows.get(p)
        if not r: return
        set_pill(r['pill'], text, kind)
        if sub: r['sub'].configure(text=sub)
        if report: r['rep'].grid(row=0, column=3, rowspan=2, padx=(0, 4))

    bot = card(ps); bot.grid(row=4, column=0, sticky='ew', padx=32, pady=(14, 14))
    bot.grid_columnconfigure(1, weight=1)
    ctk.CTkLabel(bot, text=T('save_to'), font=F(13, 'bold'), text_color=TEXT).grid(row=0, column=0, padx=(18, 10), pady=(16, 4), sticky='w')
    v_outdir = tk.StringVar(value=cfg['outdir'])
    outmode = segmented(bot, [T('out_same'), T('out_dir')])
    outmode.set(T('out_dir') if cfg['outdir'] else T('out_same'))
    outmode.grid(row=0, column=1, sticky='w', pady=(16, 4))
    ctk.CTkLabel(bot, textvariable=v_outdir, font=F(11), text_color=DIM, anchor='w').grid(row=1, column=1, sticky='ew', pady=(0, 14))
    def choose_out():
        d = filedialog.askdirectory()
        if d: v_outdir.set(d); outmode.set(T('out_dir'))
    btn2(bot, T('b_change'), choose_out, w=100).grid(row=1, column=0, padx=(18, 10), pady=(0, 14), sticky='w')
    go_s = btn1(bot, T('b_conv_s'), lambda: start_s(), w=240)
    go_s.grid(row=0, column=2, rowspan=2, padx=18, pady=14)
    pb_s = ctk.CTkProgressBar(bot, height=6, corner_radius=3, progress_color=ACC, fg_color=CARD2)
    pb_s.set(0); pb_s.grid(row=2, column=0, columnspan=3, sticky='ew', padx=18, pady=(0, 14))

    # ============================================================ STRONA: ŚWIAT
    pw = page('world', T('nav_world'), T('w_sub'))
    v_wsrc = tk.StringVar(); v_wdst = tk.StringVar(); v_hval = tk.StringVar(value='64')
    def pick_world():
        if busy[0]: return
        saves = os.path.join(os.environ.get('APPDATA', ''), '.minecraft', 'saves')
        d = filedialog.askdirectory(initialdir=saves if os.path.isdir(saves) else None)
        if d: set_world(d)
    dropzone(pw, T('w_drop'), T('w_drop2'), pick_world,
             lambda ps_: ps_ and set_world(ps_[0])).grid(row=1, column=0, sticky='ew', padx=32)

    winfo = card(pw); winfo.grid_columnconfigure(1, weight=1)
    ctk.CTkLabel(winfo, text='', image=BLOCK, width=46, height=46).grid(row=0, column=0, rowspan=2, padx=(18, 14), pady=16)
    w_name = ctk.CTkLabel(winfo, text="", font=F(18, 'bold'), text_color=TEXT, anchor='w', height=24)
    w_name.grid(row=0, column=1, sticky='ew', pady=(16, 0))
    chips = ctk.CTkFrame(winfo, fg_color='transparent'); chips.grid(row=1, column=1, sticky='w', pady=(6, 16))
    w_warn = ctk.CTkLabel(winfo, text="", font=F(12), text_color=WARN, anchor='w')
    def set_chips(items):
        for w in chips.winfo_children(): w.destroy()
        for t, k in items: pill(chips, t, k).pack(side='left', padx=(0, 6))

    wset = card(pw); wset.grid(row=3, column=0, sticky='ew', padx=32, pady=(14, 0))
    wset.grid_columnconfigure(1, weight=1)
    ctk.CTkLabel(wset, text=T('save_as'), font=F(13, 'bold'), text_color=TEXT).grid(row=0, column=0, padx=(18, 14), pady=(18, 8), sticky='w')
    ctk.CTkEntry(wset, textvariable=v_wdst, height=36, corner_radius=10, fg_color=CARD2, border_color=BORDER,
                 text_color=TEXT, font=F(12)).grid(row=0, column=1, sticky='ew', pady=(18, 8))
    def choose_wdst():
        d = filedialog.askdirectory()
        if d: v_wdst.set(os.path.join(d, os.path.basename(v_wdst.get()) or 'World_' + K.TARGET_SHORT[TGT]))
    btn2(wset, T('b_change'), choose_wdst, w=100).grid(row=0, column=2, padx=18, pady=(18, 8))
    ctk.CTkLabel(wset, text=T('height'), font=F(13, 'bold'), text_color=TEXT).grid(row=1, column=0, padx=(18, 14), pady=8, sticky='w')
    hrow = ctk.CTkFrame(wset, fg_color='transparent'); hrow.grid(row=1, column=1, columnspan=2, sticky='w', pady=8)
    hval_e = ctk.CTkEntry(hrow, textvariable=v_hval, width=64, height=32, corner_radius=8, fg_color=CARD2,
                          border_color=BORDER, text_color=TEXT, font=F(12), justify='center')
    H_VALS = {T('h_auto'): 'auto', T('h_none'): 'none', T('h_custom'): 'custom'}
    def hmode_changed(v):
        on = H_VALS.get(v) == 'custom'
        hval_e.configure(state='normal' if on else 'disabled', text_color=TEXT if on else DIM)
    hmode = segmented(hrow, list(H_VALS), command=hmode_changed)
    hmode.set(T('h_auto')); hmode.pack(side='left')
    hval_e.pack(side='left', padx=(10, 6))
    ctk.CTkLabel(hrow, text=T('h_unit'), font=F(12), text_color=MUTED).pack(side='left')
    hmode_changed(T('h_auto'))
    ctk.CTkLabel(wset, text=T('h_hint'), font=F(11), text_color=DIM, anchor='w', wraplength=700,
                 justify='left').grid(row=2, column=1, columnspan=2, sticky='w', pady=(0, 6))
    ctk.CTkLabel(wset, text=T('transfer'), font=F(13, 'bold'), text_color=TEXT).grid(row=3, column=0, padx=(18, 14), pady=(8, 18), sticky='nw')
    sw = ctk.CTkFrame(wset, fg_color='transparent'); sw.grid(row=3, column=1, columnspan=2, sticky='w', pady=(8, 18))
    def switch(parent, text, val, r, c):
        v = tk.BooleanVar(value=val)
        ctk.CTkSwitch(parent, text=text, variable=v, font=F(13), text_color=TEXT, progress_color=ACC,
                      button_color='#dfe5ec', button_hover_color='#ffffff', fg_color=CARD3).grid(row=r, column=c, sticky='w', padx=(0, 26), pady=4)
        return v
    v_neth = switch(sw, "Nether", cfg['w_nether'], 0, 0); v_end = switch(sw, "End", cfg['w_end'], 0, 1)
    v_play = switch(sw, T('sw_players'), cfg['w_players'], 0, 2); v_maps = switch(sw, T('sw_maps'), cfg['w_maps'], 1, 0)
    v_bed = switch(sw, T('sw_bedrock'), cfg['w_bedrock'], 1, 1)

    wact = card(pw); wact.grid(row=4, column=0, sticky='ew', padx=32, pady=(14, 0))
    wact.grid_columnconfigure(2, weight=1)
    go_w = btn1(wact, T('b_conv_w'), lambda: start_w(), w=220); go_w.grid(row=0, column=0, padx=(18, 8), pady=16)
    cancel_btn = ctk.CTkButton(wact, text=T('b_cancel'), width=110, height=46, corner_radius=12, fg_color='transparent',
                               hover_color=ERR_D, border_width=1, border_color=ERR, text_color=ERR, font=F(13, 'bold'),
                               command=lambda: (cancel.set(), log(T('cancelling'), 'warn')))
    cancel_btn.grid(row=0, column=1, padx=(0, 16), pady=16); cancel_btn.configure(state='disabled')
    pcol = ctk.CTkFrame(wact, fg_color='transparent'); pcol.grid(row=0, column=2, sticky='ew', padx=(0, 18))
    wstat = ctk.CTkLabel(pcol, text=T('w_pick'), font=F(12), text_color=MUTED, anchor='w')
    wstat.pack(fill='x')
    pb_w = ctk.CTkProgressBar(pcol, height=8, corner_radius=4, progress_color=ACC, fg_color=CARD2)
    pb_w.set(0); pb_w.pack(fill='x', pady=(6, 0))

    stats_row = ctk.CTkFrame(pw, fg_color='transparent')
    def show_stats(t, dst):
        for w in stats_row.winfo_children(): w.destroy()
        items = [(T('stat_chunks'), t['chunks']), (T('stat_blocks'), t['blocks']), (T('stat_tes'), t['tes']),
                 (T('stat_ents'), t['ents']), (T('stat_players'), t['players']), (T('stat_time'), "%.1f s" % t['time'])]
        for i, (lab, val) in enumerate(items):
            c = card(stats_row); c.grid(row=0, column=i, sticky='ew', padx=(0 if i == 0 else 10, 0))
            stats_row.grid_columnconfigure(i, weight=1)
            v = format(val, ',').replace(',', ' ') if isinstance(val, int) else val
            ctk.CTkLabel(c, text=v, font=F(20, 'bold'), text_color=ACC).pack(anchor='w', padx=16, pady=(12, 0))
            ctk.CTkLabel(c, text=lab, font=F(11), text_color=MUTED).pack(anchor='w', padx=16, pady=(0, 12))
        b = ctk.CTkFrame(stats_row, fg_color='transparent'); b.grid(row=1, column=0, columnspan=6, sticky='w', pady=(10, 0))
        btn2(b, "📂  " + T('b_open_world'), lambda: openf(dst), w=170).pack(side='left')
        btn2(b, "📝  " + T('b_report'), lambda: openf(os.path.join(dst, 'raport_konwersji.txt')), w=130).pack(side='left', padx=8)
        stats_row.grid(row=5, column=0, sticky='ew', padx=32, pady=(14, 0))

    if not WORLD_OK:
        wstat.configure(text="pip install numpy  (%s)" % WORLD_ERR, text_color=ERR)
        go_w.configure(state='disabled')

    def set_world(path):
        if busy[0] or not WORLD_OK: return
        orig = os.path.abspath(path)
        try:
            if orig.lower().endswith('.zip'):
                wstat.configure(text=T('unzip', f=os.path.basename(orig))); root.update_idletasks()
            real = W.resolve_world(orig)
            i = W.world_info(real)
        except Exception as e:
            wstat.configure(text=T('w_pick'))
            log("✖ %s: %s" % (os.path.basename(orig), e), 'err'); toast(str(e), 'err'); return
        v_wsrc.set(real); stats_row.grid_forget()
        w_name.configure(text=i['name'])
        warn = ""
        if i['legacy']: warn = T('w_legacy')
        elif i['dv'] < 1451: warn = T('w_old')
        elif not i['has_level']: warn = T('w_nolevel')
        set_chips([(i['version'], 'warn' if warn else 'ok')] + [(W.DIM_NAMES[d], 'm') for d, *_ in i['dims']] +
                  [(T('regions', n=i['regions']), 'm'), ("%.1f MB" % (i['size'] / 1e6), 'm')])
        if warn: w_warn.configure(text="⚠  " + warn); w_warn.grid(row=2, column=1, sticky='w', pady=(0, 14))
        else: w_warn.grid_forget()
        winfo.grid(row=2, column=0, sticky='ew', padx=32, pady=(14, 0))
        log("🌍 %s (%s)" % (i['name'], i['version']), 'info')
        if orig.lower().endswith('.zip'): nm, parent = os.path.splitext(os.path.basename(orig))[0], os.path.dirname(orig)
        elif os.path.isfile(orig): nm, parent = os.path.basename(os.path.dirname(orig)), os.path.dirname(os.path.dirname(orig))
        elif os.path.basename(orig).lower() == 'region': nm, parent = os.path.basename(os.path.dirname(orig)), os.path.dirname(os.path.dirname(orig))
        else: nm, parent = os.path.basename(orig), os.path.dirname(orig)
        nm = nm.replace(' OUTDATED', '')
        base = os.path.join(parent, nm + "_" + K.TARGET_SHORT[TGT]); dst = base; n = 2
        while os.path.exists(dst): dst = "%s (%d)" % (base, n); n += 1
        v_wdst.set(dst)
        blocked = i['legacy'] or 0 < i['dv'] < 1451
        wstat.configure(text=warn if blocked else T('w_ready'), text_color=WARN if blocked else MUTED)
        go_w.configure(state='disabled' if blocked else 'normal')

    # ============================================================ STRONA: USTAWIENIA
    pst = page('settings', T('nav_set'), T('set_sub'), scroll=True)
    cl = card(pst); cl.grid(row=1, column=0, sticky='ew', padx=32)
    cl.grid_columnconfigure(1, weight=1)
    ctk.CTkLabel(cl, text="🌐  " + T('lang'), font=F(15, 'bold'), text_color=TEXT).grid(row=0, column=0, sticky='w', padx=20, pady=18)
    ctk.CTkLabel(cl, text=(T('lang_auto') + "  →  " + J.NAMES[CODE]) if LANG == 'auto' else J.NAMES[CODE],
                 font=F(12), text_color=MUTED).grid(row=0, column=1, sticky='w')
    lb2 = ctk.CTkButton(cl, text="  " + J.NAMES[CODE] + "  ▾", image=flag_ctk(CODE), compound='left', width=220, height=38,
                        corner_radius=10, fg_color=CARD2, hover_color=CARD3, text_color=TEXT, font=F(13),
                        border_width=1, border_color=BORDER)
    lb2.configure(command=lambda: lang_menu(lb2)); lb2.grid(row=0, column=2, padx=20)
    c1 = card(pst); c1.grid(row=2, column=0, sticky='ew', padx=32, pady=(14, 0))
    c1.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(c1, text=T('set_blocks'), font=F(15, 'bold'), text_color=TEXT).grid(row=0, column=0, sticky='w', padx=20, pady=(18, 6))
    def setting(r, title, desc, val):
        v = tk.BooleanVar(value=val)
        f = ctk.CTkFrame(c1, fg_color='transparent'); f.grid(row=r, column=0, sticky='ew', padx=20, pady=6)
        f.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(f, text=title, font=F(13, 'bold'), text_color=TEXT, anchor='w', height=18).grid(row=0, column=0, sticky='w')
        ctk.CTkLabel(f, text=desc, font=F(11), text_color=MUTED, anchor='w', height=16).grid(row=1, column=0, sticky='w')
        ctk.CTkSwitch(f, text="", variable=v, progress_color=ACC, button_color='#dfe5ec', button_hover_color='#fff',
                      fg_color=CARD3, width=50).grid(row=0, column=1, rowspan=2)
        return v
    v_conc = setting(1, T('o_conc'), T('o_conc_d'), cfg['concrete_wool'])
    v_leaf = setting(2, T('o_leaf'), T('o_leaf_d'), cfg['leaves_persist'])
    v_items = setting(3, T('o_items'), T('o_items_d'), cfg['items'])
    v_open = setting(4, T('o_open'), T('o_open_d'), cfg['open_after'])
    ctk.CTkFrame(c1, fg_color='transparent', height=10).grid(row=5, column=0)
    c2 = card(pst); c2.grid(row=3, column=0, sticky='ew', padx=32, pady=(14, 0))
    ctk.CTkLabel(c2, text=T('cm_title'), font=F(15, 'bold'), text_color=TEXT).pack(anchor='w', padx=20, pady=(18, 2))
    ctk.CTkLabel(c2, text=T('cm_desc'), font=F(12), text_color=MUTED, wraplength=820, justify='left').pack(anchor='w', padx=20)
    cb = ctk.CTkFrame(c2, fg_color='transparent'); cb.pack(anchor='w', padx=20, pady=(10, 18))
    def open_custom():
        K.load_custom()
        try: os.startfile(K.CUSTOM_MAP_FILE)
        except Exception as e: messagebox.showerror("Konwerter", str(e))
    btn2(cb, T('cm_open'), open_custom, w=200).pack(side='left')
    btn2(cb, T('cm_reload'), lambda: (K.load_custom(), toast(T('cm_loaded', n=len(K.CUSTOM)))), w=120).pack(side='left', padx=8)
    c3 = card(pst); c3.grid(row=4, column=0, sticky='ew', padx=32, pady=(14, 0))
    ctk.CTkLabel(c3, text=T('how_title'), font=F(15, 'bold'), text_color=TEXT).pack(anchor='w', padx=20, pady=(18, 6))
    for t in ("🧱  " + T('how1'), "🌍  " + T('how2')):
        ctk.CTkLabel(c3, text=t, font=F(12), text_color=MUTED, anchor='w', wraplength=820, justify='left').pack(anchor='w', padx=20, pady=2)
    def make_shortcut():
        try:
            r = subprocess.run(['powershell', '-NoProfile', '-Command', '[Environment]::GetFolderPath("Desktop")'],
                               capture_output=True, text=True, timeout=30,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            desk = r.stdout.strip() or os.path.join(os.path.expanduser('~'), 'Desktop')
            lnk = os.path.join(desk, 'Konwerter Minecraft.lnk')
            if FROZEN:
                target, args, icon = sys.executable, '', sys.executable
            else:
                target = sys.executable
                if target.lower().endswith('python.exe'):
                    cand = target[:-10] + 'pythonw.exe'
                    if os.path.isfile(cand): target = cand
                args, icon = '"%s"' % os.path.join(HERE, 'konwerter.py'), ICO or ''
            esc = lambda s: s.replace("'", "''")
            ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';"
                  "$s.Arguments='%s';$s.WorkingDirectory='%s';$s.IconLocation='%s,0';"
                  "$s.Description='Konwerter Minecraft';$s.Save()") % (
                esc(lnk), esc(target), esc(args), esc(EXE_DIR), esc(icon))
            subprocess.run(['powershell', '-NoProfile', '-Command', ps], check=True, timeout=30,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            toast(T('shortcut_ok'), 'ok'); log("🖥 " + lnk, 'm')
        except Exception as e:
            toast(str(e), 'err')
    btn2(c3, "🖥  " + T('shortcut'), make_shortcut, w=280).pack(anchor='w', padx=20, pady=(10, 0))
    ctk.CTkFrame(c3, fg_color='transparent', height=16).pack()
    ctk.CTkFrame(pst, fg_color='transparent', height=16).grid(row=5, column=0)

    # ------------------------------------------------------------ wybór języka
    def restart_with(lang=None, target=None):
        if busy[0]: toast(T('st_run'), 'warn'); return
        if lang is not None: cfg['lang'] = lang
        if target is not None: cfg['target'] = int(target)
        save_cfg()
        try:
            subprocess.Popen(self_cmd() + list(files), cwd=EXE_DIR)
        except Exception as e:
            toast(str(e), 'err'); return
        root.destroy()
    _menu_imgs = {}
    def _mimg(code):
        if code not in _menu_imgs:
            from PIL import ImageTk
            im = J.globe_image(30, 20) if code == 'auto' else J.flag_image(code, 30, 20)
            _menu_imgs[code] = ImageTk.PhotoImage(im)
        return _menu_imgs[code]
    def _popup(menu, widget, up):
        menu.update_idletasks()
        x = widget.winfo_rootx()
        y = widget.winfo_rooty() - menu.winfo_reqheight() if up else widget.winfo_rooty() + widget.winfo_height() + 4
        menu.tk_popup(x, max(0, y))
    def lang_menu(widget, up=False):
        """Rozwijana lista języków z flagami (w miejscu, bez osobnego okna)."""
        m = tk.Menu(root, tearoff=0, bg=CARD2, fg=TEXT, activebackground=ACC_D, activeforeground=TEXT,
                    bd=0, relief='flat', font=(FAM, 11))
        m.add_command(label="  " + T('lang_auto') + "  →  " + J.NAMES[J.system_lang()] + ("   ✓" if LANG == 'auto' else ""),
                      image=_mimg('auto'), compound='left', font=(FAM, 11, 'bold'),
                      command=lambda: restart_with(lang='auto'))
        m.add_separator()
        per = 17
        for i, (code, name) in enumerate(J.LANGS):
            sel = LANG != 'auto' and code == CODE
            m.add_command(label="  " + name + ("   ✓" if sel else "") + "   ", image=_mimg(code), compound='left',
                          font=(J.FONTS.get(code, 'Segoe UI'), 11, 'bold' if sel else 'normal'),
                          columnbreak=1 if (i and i % per == 0) else 0,
                          command=lambda c=code: restart_with(lang=c))
        if widget is not None: _popup(m, widget, up)
        return m
    def ver_menu(widget, up=False):
        """Rozwijana lista wersji Minecrafta."""
        m = tk.Menu(root, tearoff=0, bg=CARD2, fg=TEXT, activebackground=ACC_D, activeforeground=TEXT,
                    bd=0, relief='flat', font=(FAM, 12))
        for lv, lab in K.TARGETS:
            m.add_command(label="   Minecraft " + lab + ("   ✓" if lv == TGT else "") + "   ",
                          font=(FAM, 12, 'bold' if lv == TGT else 'normal'),
                          command=lambda v=lv: (restart_with(target=v) if v != TGT else None))
        if widget is not None: _popup(m, widget, up)
        return m

    # ============================================================ LOGIKA
    def block_opts():
        return {'concrete_wool': v_conc.get(), 'leaves_persist': v_leaf.get(), 'items': v_items.get(), 'target': TGT}
    def set_busy(b):
        busy[0] = b
        go_s.configure(state='disabled' if b else 'normal')
        go_w.configure(state='disabled' if b else 'normal')
        cancel_btn.configure(state='normal' if b else 'disabled')
    def save_cfg():
        cfg.update(concrete_wool=v_conc.get(), leaves_persist=v_leaf.get(), items=v_items.get(), open_after=v_open.get(),
                   outdir=v_outdir.get() if outmode.get() == T('out_dir') else '', w_nether=v_neth.get(),
                   w_end=v_end.get(), w_players=v_play.get(), w_maps=v_maps.get(), w_bedrock=v_bed.get())
        try:
            with open(K.SETTINGS_FILE, 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=2)
        except Exception: pass
    def openf(p):
        try: os.startfile(p)
        except Exception: pass

    def worker_s(todo, o, outdir):
        for k, p in enumerate(todo):
            q.put(('s_status', p))
            try:
                r = K.convert_file(p, K.out_path_for(p, outdir), o,
                                   progress=lambda f, k=k: q.put(('s_prog', (k + f) / len(todo))))
                q.put(('s_done', p, r))
            except K.ConvertError as e: q.put(('s_fail', p, str(e)))
            except Exception as e: q.put(('s_fail', p, "%s: %s" % (type(e).__name__, e)))
        q.put(('s_end', todo))
    def start_s():
        if busy[0]: return
        if not files:
            pick_files()
            if not files: return
        outdir = ''
        if outmode.get() == T('out_dir'):
            outdir = v_outdir.get()
            if not outdir or not os.path.isdir(outdir):
                choose_out(); outdir = v_outdir.get()
                if not outdir or not os.path.isdir(outdir): return
        save_cfg(); K.load_custom(); set_busy(True); pb_s.set(0)
        todo = list(files)
        for p in todo: row_status(p, T('st_wait'), 'm')
        threading.Thread(target=worker_s, args=(todo, block_opts(), outdir), daemon=True).start()

    def worker_w(src, dst, o, custom, hm, hv, dims, players, maps, bedrock):
        try:
            t = W.convert_world(src, dst, o, custom, hm, hv, dims, players, maps, bedrock,
                                cb=lambda k, p, *a: q.put(('w_' + k, p) + tuple(a)), cancel=cancel)
            q.put(('w_done', t, dst))
        except K.ConvertError as e: q.put(('w_fail', str(e)))
        except Exception as e:
            q.put(('w_fail', "%s: %s" % (type(e).__name__, e))); traceback.print_exc()
    def start_w():
        if busy[0]: return
        src = v_wsrc.get(); dst = v_wdst.get().strip()
        if not src: pick_world(); return
        if not dst: toast(T('need_dst'), 'warn'); return
        if os.path.abspath(dst) == os.path.abspath(src): toast(T('same_dst'), 'warn'); return
        if os.path.exists(dst) and os.listdir(dst): toast(T('dst_exists'), 'warn'); return
        try: hv = int(v_hval.get())
        except Exception: hv = 0
        hm = H_VALS.get(hmode.get(), 'auto')
        dims = [0] + ([-1] if v_neth.get() else []) + ([1] if v_end.get() else [])
        save_cfg(); K.load_custom(); cancel.clear(); set_busy(True); pb_w.set(0); stats_row.grid_forget()
        wstat.configure(text=T('starting'), text_color=INFO)
        log("▶ %s → %s" % (os.path.basename(src), dst), 'info')
        threading.Thread(target=worker_w, args=(src, dst, block_opts(), dict(K.CUSTOM), hm, hv, dims, v_play.get(),
                                                v_maps.get(), v_bed.get()), daemon=True).start()

    def show_report(p):
        r = results.get(p)
        if not r: return
        w = ctk.CTkToplevel(root, fg_color=BG); w.title(T('b_report') + " — " + os.path.basename(p)); w.geometry("900x600")
        w.after(200, w.lift); w.after(260, lambda: set_icon(w))
        hd = ctk.CTkFrame(w, fg_color='transparent'); hd.pack(fill='x', padx=22, pady=(18, 8))
        ctk.CTkLabel(hd, text=os.path.basename(p), font=F(18, 'bold'), text_color=TEXT).pack(anchor='w')
        ctk.CTkLabel(hd, text="%d×%d×%d  ·  Sponge v%s  ·  🧱 %d  ·  📦 %d  ·  🐷 %d" % (
            r['W'], r['H'], r['L'], r['ver'], len(r['report']), r['tes'], r['ents']), font=F(12), text_color=MUTED).pack(anchor='w')
        fl = ctk.CTkFrame(w, fg_color='transparent'); fl.pack(fill='x', padx=22, pady=(4, 8))
        flt = tk.StringVar(); only = tk.BooleanVar(value=False)
        ctk.CTkEntry(fl, textvariable=flt, placeholder_text="🔎  " + T('r_search'), width=300, height=34, corner_radius=10,
                     fg_color=CARD2, border_color=BORDER, text_color=TEXT).pack(side='left')
        ctk.CTkSwitch(fl, text=T('r_only'), variable=only, progress_color=WARN, fg_color=CARD3, text_color=TEXT,
                      font=F(12)).pack(side='left', padx=16)
        st = ttk.Style(w); st.theme_use('clam')
        st.configure('R.Treeview', background=CARD, fieldbackground=CARD, foreground=TEXT, rowheight=28, borderwidth=0,
                     font=(FAM, 10))
        st.configure('R.Treeview.Heading', background=CARD2, foreground=MUTED, borderwidth=0, font=(FAM, 10, 'bold'))
        st.map('R.Treeview', background=[('selected', '#244a3a')])
        box = ctk.CTkFrame(w, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)
        box.pack(fill='both', expand=True, padx=22, pady=(0, 18))
        tv = ttk.Treeview(box, columns=('a', 'b', 'c', 'd'), show='headings', style='R.Treeview')
        for c, t, wd in (('a', T('r_src'), 430), ('b', '→ ' + VER, 250), ('c', T('r_cnt'), 90), ('d', '', 40)):
            tv.heading(c, text=t); tv.column(c, width=wd, anchor='w' if c in 'ab' else 'center')
        tv.tag_configure('q', foreground=WARN); tv.tag_configure('c', foreground=INFO)
        sb2 = ctk.CTkScrollbar(box, command=tv.yview, button_color=CARD3); tv.configure(yscrollcommand=sb2.set)
        tv.pack(side='left', fill='both', expand=True, padx=(10, 0), pady=10); sb2.pack(side='right', fill='y', pady=10)
        def fill(*_):
            tv.delete(*tv.get_children()); f = flt.get().lower()
            for stt, bid, m, c, fl_ in r['report']:
                if f and f not in stt.lower() and f not in K.B18[bid]: continue
                if only.get() and fl_ != '?': continue
                tv.insert('', 'end', values=(stt, "%d:%d  %s" % (bid, m, K.B18[bid] if bid < len(K.B18) else ''),
                                             format(c, ',').replace(',', ' '), fl_),
                          tags=('q',) if fl_ == '?' else (('c',) if fl_ == 'C' else ()))
        flt.trace_add('write', fill); only.trace_add('write', fill); fill()

    def poll():
        try:
            while True:
                m = q.get_nowait(); k = m[0]
                if k == 's_status': row_status(m[1], T('st_run'), 'run')
                elif k == 's_prog': pb_s.set(m[1])
                elif k == 's_done':
                    _, p, r = m; results[p] = r
                    warn = r['unknown'] > 0 or r['items_lost'] > 0 or r['ents_lost'] > 0
                    row_status(p, (T('st_done') + " · " + T('st_unk', n=r['unknown'])) if r['unknown'] else T('st_done'),
                               'warn' if warn else 'ok',
                               sub="%d×%d×%d  ·  🧱 %s  ·  📦 %d  ·  🐷 %d  ·  ⏱ %.2f s" % (
                                   r['W'], r['H'], r['L'], format(r['nonair'], ',').replace(',', ' '), r['tes'],
                                   r['ents'], r['time']), report=True)
                    log("✔ %s → %s" % (os.path.basename(p), os.path.basename(r['out'])), 'ok')
                    if r['unknown']:
                        nm = sorted(set(x[0].split('[')[0] for x in r['report'] if x[4] == '?'))
                        log("   ? " + T('l_unknown') + " " + ", ".join(nm[:12]), 'warn')
                    if r['items_lost']: log("   ! " + T('l_items') + " " + ", ".join(r['lost_names'][:10]), 'warn')
                    if r['ents_lost']: log("   ! " + T('l_ents') + " " + ", ".join(r['ent_names'][:10]), 'warn')
                elif k == 's_fail':
                    row_status(m[1], T('st_err'), 'err', sub=m[2]); log("✖ %s: %s" % (os.path.basename(m[1]), m[2]), 'err')
                elif k == 's_end':
                    set_busy(False); pb_s.set(1)
                    okc = [p for p in m[1] if p in results]
                    toast(T('done_s', a=len(okc), b=len(m[1])), 'ok' if len(okc) == len(m[1]) else 'warn')
                    if v_open.get() and okc: openf(os.path.dirname(results[okc[-1]]['out']))
                elif k == 'w_log': log(m[1], m[2] if len(m) > 2 else None)
                elif k == 'w_prog': pb_w.set(m[1])
                elif k == 'w_stat': wstat.configure(text=m[1], text_color=MUTED)
                elif k == 'w_done':
                    _, t, dst = m; set_busy(False); pb_w.set(1)
                    wstat.configure(text="✔ " + T('w_done', name=os.path.basename(dst)), text_color=ACC)
                    show_stats(t, dst)
                    log("✔ " + T('t_world', t="%.1f" % t['time']), 'ok')
                    if t['cut']: log("   ! " + T('l_cut', n=t['cut']), 'warn')
                    if t['unknown']: log("   ? " + T('l_unknown') + " " + ", ".join(sorted(t['unknown'])[:15]), 'warn')
                    if t['lost_names']: log("   ! " + T('l_items') + " " + ", ".join(sorted(t['lost_names'])[:12]), 'warn')
                    if t['ent_names']: log("   ! " + T('l_ents') + " " + ", ".join(sorted(t['ent_names'])[:12]), 'warn')
                    if t['errors']: log("   ! " + T('l_errors', n=t['errors']), 'warn')
                    toast(T('t_world', t="%.1f" % t['time']), 'ok')
                    if v_open.get(): openf(dst)
                elif k == 'w_fail':
                    set_busy(False); wstat.configure(text="✖ " + m[1], text_color=ERR)
                    log("✖ " + m[1], 'err'); toast(m[1], 'err')
        except queue.Empty:
            pass
        root.after(40, poll)
    poll()

    log(T('welcome'), 'm')
    root.protocol("WM_DELETE_WINDOW", lambda: (save_cfg(), cancel.set(), root.destroy()))
    refresh_list(); show('schem')
    if initial: add_paths(initial)

    shot = os.environ.get('KONWERTER_SHOT')      # tryb testowy: zrzuty samego okna programu
    if shot:
        def grab(name, win=None):
            try:
                import ctypes
                from ctypes import wintypes
                from PIL import Image
                win = win or root; win.update()
                hwnd = int(win.wm_frame(), 16)
                u, g = ctypes.windll.user32, ctypes.windll.gdi32
                rc = wintypes.RECT(); u.GetClientRect(hwnd, ctypes.byref(rc))
                w_, h_ = rc.right, rc.bottom
                hdc = u.GetDC(hwnd); mdc = g.CreateCompatibleDC(hdc); bmp = g.CreateCompatibleBitmap(hdc, w_, h_)
                g.SelectObject(mdc, bmp); u.PrintWindow(hwnd, mdc, 3)
                class BIH(ctypes.Structure):
                    _fields_ = [('biSize', ctypes.c_uint32), ('biWidth', ctypes.c_int32), ('biHeight', ctypes.c_int32),
                                ('biPlanes', ctypes.c_uint16), ('biBitCount', ctypes.c_uint16), ('biCompression', ctypes.c_uint32),
                                ('biSizeImage', ctypes.c_uint32), ('a', ctypes.c_int32), ('b', ctypes.c_int32),
                                ('c', ctypes.c_uint32), ('d', ctypes.c_uint32)]
                bi = BIH(ctypes.sizeof(BIH), w_, -h_, 1, 32, 0, 0, 0, 0, 0, 0)
                buf = ctypes.create_string_buffer(w_ * h_ * 4)
                g.GetDIBits(mdc, bmp, 0, h_, buf, ctypes.byref(bi), 0)
                Image.frombuffer('RGBA', (w_, h_), buf, 'raw', 'BGRA', 0, 1).convert('RGB').save(os.path.join(shot, name))
                g.DeleteObject(bmp); g.DeleteDC(mdc); u.ReleaseDC(hwnd, hdc)
            except Exception as e: log("shot: %s" % e, 'err')
        pre = os.environ.get('KONWERTER_SHOT_PREFIX', '')
        seq = [(1500, lambda: grab(pre + '1_schem.png')),
               (300, lambda: (add_paths([os.environ.get('KONWERTER_SHOT_SCHEM', '')]), start_s())),
               (2500, lambda: grab(pre + '2_schem_done.png')),
               (300, lambda: (show('world'), set_world(os.environ.get('KONWERTER_SHOT_WORLD', '')),
                              v_wdst.set(os.path.join(shot, pre + 'world_out')))),
               (1200, lambda: grab(pre + '3_world.png')),
               (300, lambda: start_w()), (9000, lambda: grab(pre + '4_world_done.png')),
               (300, lambda: show('settings')), (800, lambda: grab(pre + '5_settings.png')),
               (300, lambda: (log('menu-lang %d' % lang_menu(None).index('end')), log('menu-ver %d' % ver_menu(None).index('end')))),
               (600, lambda: grab(pre + '6_menus.png')), (800, lambda: root.destroy())]
        t = 0
        for d, f in seq: t += d; root.after(t, f)
    root.mainloop()

if __name__ == '__main__':
    multiprocessing.freeze_support()
    sys.path.insert(0, HERE)
    run_app(sys.argv[1:])
