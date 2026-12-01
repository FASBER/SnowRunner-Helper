"""SnowRunner Helper 0.32.3 candidate: evidence-led vehicle catalog.
The bundled catalog is based on the user's 120 original cards, not a claim about
all vehicles in an arbitrary installed game version. Local game IDs are kept
separate until an exact mapping is verified. Game files are never written.
"""
from __future__ import annotations
import hashlib, json, os, re, tempfile, unicodedata, zipfile
from pathlib import Path
from collections import Counter
import vehicle_details_v321 as details
import vehicle_artwork_v325 as artwork

ROOT = Path(__file__).resolve().parent
CLASSES = ('heavy', 'offroad', 'heavy_duty', 'highway', 'scout')
LABELS = {'ru': {'heavy':'Тяжёлый','offroad':'Вездеход','heavy_duty':'Грузовой','highway':'Шоссейный','scout':'Скаут'},
          'en': {'heavy':'Heavy','offroad':'Off-road','heavy_duty':'Heavy duty','highway':'Highway','scout':'Scout'}}
MAX_IMAGE = 2 * 1024 * 1024


def load_catalog(root=ROOT):
    path = Path(root)/'assets'/'vehicle_catalog_v320'/'catalog.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    records = data['records']
    if data['schema'] != 1 or not isinstance(records, list):
        raise ValueError('Unsupported catalog schema')
    keys, names = set(), set()
    for r in records:
        if not re.fullmatch(r'card_[0-9]{3}',r['key']) or r['class'] not in CLASSES or r['key'] in keys or r['name'].casefold() in names:
            raise ValueError('Invalid or duplicate vehicle record')
        if not isinstance(r['name'],str) or not re.fullmatch(r'[0-9a-f]{64}',r['image_sha256']):
            raise ValueError('Invalid vehicle metadata')
        keys.add(r['key']); names.add(r['name'].casefold())
    return records


def normalized(text):
    s=unicodedata.normalize('NFKC',str(text)).casefold().replace('ё','е')
    return ''.join(ch for ch in s if ch.isalnum())


def filter_catalog(records, query='', category='all', reverse=False):
    if category not in ('all','trucks',*CLASSES): raise ValueError('Unknown category')
    terms=[normalized(t) for t in query.split() if normalized(t)]
    rows=[r for r in records if (category=='all' or (category=='trucks' and r['class']!='scout') or r['class']==category)
          and all(t in normalized(r['name']) for t in terms)]
    return sorted(rows,key=lambda r:r['name'].casefold(),reverse=reverse)


def counts(records):
    return Counter(r['class'] for r in records)


def _atomic_bytes(dest, raw):
    dest.parent.mkdir(parents=True,exist_ok=True)
    fd, temp=tempfile.mkstemp(prefix='.card-',dir=dest.parent)
    try:
        with os.fdopen(fd,'wb') as f: f.write(raw)
        os.replace(temp,dest)
    finally:
        if os.path.exists(temp): os.unlink(temp)


def import_cards(archive, user_dir, records):
    """Accept original numbered or named card archive. Check byte identity.
    No arbitrary ZIP extraction; bad/missing entries do not replace valid cards.
    """
    from PIL import Image
    from io import BytesIO
    dest=Path(user_dir)/'vehicle_catalog_v320'/'cards'
    result={'imported':0,'missing':[],'invalid':[]}
    with zipfile.ZipFile(archive) as z:
        if len(z.infolist())>5000: raise ValueError('Too many ZIP entries')
        names=Counter(z.namelist())
        for r in records:
            candidates=[r['image_name'],r['key'][5:]+'.png']
            present=[n for n in candidates if names[n]]
            if not present: result['missing'].append(r['name']);continue
            valid=None
            for name in present:
                if names[name]!=1: continue
                info=z.getinfo(name)
                if info.file_size>MAX_IMAGE: continue
                raw=z.read(info)
                if hashlib.sha256(raw).hexdigest()!=r['image_sha256']:continue
                try:
                    with Image.open(BytesIO(raw)) as im:
                        if im.format!='PNG' or not (0<im.width<=2048 and 0<im.height<=4096):continue
                        im.verify()
                except (OSError,ValueError):continue
                valid=raw;break
            if valid is None:result['invalid'].append(r['name']);continue
            _atomic_bytes(dest/(r['key']+'.png'),valid)
            result['imported']+=1
    return result


def card_path(user_dir, record):
    p=Path(user_dir)/'vehicle_catalog_v320'/'cards'/(record['key']+'.png')
    try:
        if p.stat().st_size>MAX_IMAGE:return None
        if hashlib.sha256(p.read_bytes()).hexdigest()==record['image_sha256']:return p
    except OSError: pass
    return None


def scan_game_ids(path):
    """Index candidate XML paths only, not vehicle characteristics or ownership."""
    found={}
    with zipfile.ZipFile(path,'r') as z:
        if len(z.infolist())>100000:raise ValueError('Too many archive entries')
        for info in z.infolist():
            parts=info.filename.replace('\\','/').split('/')
            lower=[p.casefold() for p in parts]
            if info.is_dir() or 'classes' not in lower:continue
            j=lower.index('classes')
            if j+2>=len(parts) or lower[j+1] not in ('trucks','truck') or not lower[-1].endswith('.xml'):continue
            stem=parts[-1][:-4]
            if not re.fullmatch(r'[\w.\-]{2,120}',stem) or stem.startswith('_'):continue
            found.setdefault(stem.casefold(),stem)
    return sorted(found.values(),key=str.casefold)


class CatalogWindow:
    def __init__(self,parent,user_dir,lang='ru',root=ROOT,selected_key=None,category='all'):
        import tkinter as tk
        from tkinter import ttk
        self.tk=tk;self.ttk=ttk;self.lang=lang if lang in LABELS else 'ru';self.ru=self.lang=='ru'
        self.asset_root=Path(root);self.user_dir=Path(user_dir);self.game_details=details.load_details(self.user_dir);self.links=details.load_links(self.user_dir);self.records=load_catalog(root);self.rows={r['key']:r for r in self.records};self.photo=None
        self.window=tk.Toplevel(parent);w=self.window
        w.title('SnowRunner Helper • '+self.tr('Каталог техники','Vehicle catalog'))
        w.geometry('1120x800');w.minsize(940,690);w.configure(bg='#101c29')
        bg='#101c29';panel='#172c3b';fg='#e6edf3';gold='#efb63c';muted='#a9bbc9'
        self.bg=bg;self.panel=panel;self.fg=fg;self.gold=gold;self.muted=muted
        header=tk.Frame(w,bg=panel);header.pack(fill='x',padx=14,pady=(14,8))
        tk.Label(header,text='SNOWRUNNER HELPER',font=('Segoe UI',19,'bold'),fg=gold,bg=panel).pack(anchor='w',padx=16,pady=(10,0))
        tk.Label(header,text=self.tr('ГАРАЖ  /  КАТАЛОГ ГРУЗОВИКОВ И СКАУТОВ','GARAGE  /  TRUCK & SCOUT CATALOG'),fg=fg,bg=panel,font=('Segoe UI',11,'bold')).pack(anchor='w',padx=16,pady=(3,11))
        bar=tk.Frame(w,bg=bg);bar.pack(fill='x',padx=14,pady=(0,10));self.search=tk.StringVar();self.cat=tk.StringVar();self.sort=tk.StringVar(value='A–Z')
        tk.Label(bar,text=self.tr('Поиск','Search'),fg=muted,bg=bg).pack(side='left')
        tk.Entry(bar,textvariable=self.search,bg='#203747',fg=fg,insertbackground=fg,relief='flat',font=('Segoe UI',12),width=22).pack(side='left',ipady=5,padx=(8,16))
        self.categories=[('all',self.tr('Все классы','All classes')),('trucks',self.tr('Все грузовики','All trucks'))]+[(c,LABELS[self.lang][c]) for c in CLASSES]
        self.cat.set(dict(self.categories).get(category,self.categories[0][1]));ttk.Combobox(bar,values=[label for _,label in self.categories],textvariable=self.cat,state='readonly',width=18).pack(side='left',padx=(0,10))
        ttk.Combobox(bar,values=['A–Z','Z–A'],textvariable=self.sort,state='readonly',width=6).pack(side='left')
        self.count_label=tk.Label(bar,bg=bg,fg=gold,font=('Segoe UI',11,'bold'));self.count_label.pack(side='right')
        main=tk.Frame(w,bg=bg);main.pack(fill='both',expand=True,padx=14)
        left=tk.Frame(main,bg=panel);left.pack(side='left',fill='both',expand=True)
        style=ttk.Style(w);style.configure('SR320.Treeview',background=panel,fieldbackground=panel,foreground=fg,rowheight=31,font=('Segoe UI',10));style.map('SR320.Treeview',background=[('selected','#6e5521')],foreground=[('selected','#ffffff')]);style.configure('SR320.Treeview.Heading',font=('Segoe UI',10,'bold'))
        self.tree=ttk.Treeview(left,columns=('name','class'),show='headings',style='SR320.Treeview',selectmode='browse');self.tree.heading('name',text=self.tr('Модель','Model'));self.tree.heading('class',text=self.tr('Класс','Class'));self.tree.column('name',width=330,minwidth=160);self.tree.column('class',width=125,minwidth=90,stretch=False)
        scroll=ttk.Scrollbar(left,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        self.detail=tk.Frame(main,bg=panel,width=330);self.detail.pack(side='right',fill='y',padx=(10,0));self.detail.pack_propagate(False)
        self.name=tk.Label(self.detail,bg=panel,fg=gold,font=('Segoe UI',15,'bold'),wraplength=270,justify='center');self.name.pack(fill='x',padx=10,pady=(13,4))
        self.class_label=tk.Label(self.detail,bg=panel,fg=fg,font=('Segoe UI',11));self.class_label.pack()
        self.picture=tk.Label(self.detail,bg='#101c29',fg=muted,wraplength=225,justify='center');self.picture.pack(fill='both',expand=True,padx=14,pady=10)
        self.picture.pack_forget()
        actions=tk.Frame(self.detail,bg=panel);actions.pack(side='bottom',fill='x',padx=10,pady=(0,8))
        for col,(text,cmd) in enumerate([(self.tr('Связать ID','Link ID'),self.show_game_records),(self.tr('Своя иконка','Custom icon'),self.choose_icon),(self.tr('Сброс','Reset'),self.reset_icon)]):
            actions.columnconfigure(col,weight=1)
            tk.Button(actions,text=text,command=cmd,bg='#203747',fg=fg,activebackground='#5C4618',activeforeground=fg,relief='flat',font=('Segoe UI',9),padx=4,pady=5).grid(row=0,column=col,sticky='ew',padx=2)
        self.metadata=tk.Label(self.detail,bg=panel,fg=muted,justify='left',anchor='w',wraplength=300,font=('Segoe UI',10))
        self.metadata.pack(side='bottom',fill='x',padx=12,pady=(0,8));self.picture.pack(fill='both',expand=True,padx=14,pady=8)
        foot=tk.Frame(w,bg=bg);foot.pack(fill='x',padx=14,pady=12)
        def btn(text,cmd):
            return tk.Button(foot,text=text,command=cmd,bg='#eab43d',fg='#13202c',activebackground='#ffd278',relief='flat',font=('Segoe UI',10,'bold'),padx=12,pady=7)
        btn(self.tr('Импорт карточек ZIP','Import card ZIP'),self.choose_cards).pack(side='left');btn(self.tr('Обновить из initial.pak','Refresh from initial.pak'),self.choose_pak).pack(side='left',padx=8)
        from logistics_tools_v325 import open_tools
        btn(self.tr('Логистика','Logistics'),lambda:open_tools(self)).pack(side='left',padx=4)
        self.status=tk.Label(foot,bg=bg,fg=muted,text=self.tr('120 карточек из исходных скриншотов','120 source screenshot cards'));self.status.pack(side='right')
        self.search.trace_add('write',lambda *_:self.refresh());self.cat.trace_add('write',lambda *_:self.refresh());self.sort.trace_add('write',lambda *_:self.refresh());self.tree.bind('<<TreeviewSelect>>',self.selected)
        self.refresh()
        if selected_key and self.tree.exists(selected_key):
            self.tree.selection_set(selected_key);self.tree.see(selected_key);self.selected()
    def tr(self,ru,en):return ru if self.ru else en
    def refresh(self):
        old=self.tree.selection();key=old[0] if old else None
        category=dict((label,c) for c,label in self.categories)[self.cat.get()]
        rows=filter_catalog(self.records,self.search.get(),category,self.sort.get()=='Z–A')
        self.tree.delete(*self.tree.get_children())
        for r in rows:self.tree.insert('', 'end',iid=r['key'],values=(r['name'],LABELS[self.lang][r['class']]))
        self.count_label.configure(text=f'{len(rows)} / {len(self.records)}')
        if rows:
            chosen=key if key in {r['key'] for r in rows} else rows[0]['key'];self.tree.selection_set(chosen);self.tree.see(chosen);self.selected()
        else:
            self.name.configure(text=self.tr('Ничего не найдено','No results'));self.class_label.configure(text='');self.picture.configure(image='',text='—');self.metadata.configure(text='');self.photo=None
    def selected(self,event=None):
        from PIL import Image,ImageTk
        select=self.tree.selection()
        if not select:return
        r=self.rows[select[0]];self.name.configure(text=r['name']);self.class_label.configure(text=LABELS[self.lang][r['class']]);self.photo=None
        self.update_metadata(r)
        custom=details.icon_path(self.user_dir,r['key'])
        for path in (custom,artwork.display_card(self.asset_root,self.user_dir,r)):
            if path is None or not path.is_file():continue
            try:
                with Image.open(path) as im:
                    im=im.convert('RGBA');im.thumbnail((250,300),Image.Resampling.LANCZOS);self.photo=ImageTk.PhotoImage(im,master=self.window)
                self.picture.configure(image=self.photo,text='');return
            except (OSError,ValueError):pass
        self.picture.configure(image='',text=self.tr('Карточка не подключена.\nИмпортируй All_by_model.zip','Card unavailable.\nImport All_by_model.zip'))
    def choose_cards(self):
        from tkinter import filedialog,messagebox
        p=filedialog.askopenfilename(parent=self.window,filetypes=[('ZIP','*.zip')]);
        if not p:return
        try:r=import_cards(p,self.user_dir,self.records)
        except (OSError,ValueError,RuntimeError,zipfile.BadZipFile) as e:messagebox.showerror('SnowRunner Helper',str(e),parent=self.window);return
        msg=self.tr('Импортировано / отсутствуют / не прошли проверку','Imported / missing / invalid')+f': {r["imported"]} / {len(r["missing"])} / {len(r["invalid"])}';self.status.configure(text=msg);self.selected();messagebox.showinfo('SnowRunner Helper',msg,parent=self.window)
    def current_card(self):
        sel=self.tree.selection();return self.rows.get(sel[0]) if sel else None
    def update_metadata(self,r):
        row,source=artwork.lookup_details(self.asset_root,r,self.game_details,self.links);unknown=self.tr('нет данных','unknown')
        if row:
            price=('$'+format(row['price'],',').replace(',',' ')) if row['price'] is not None else unknown
            fuel=str(row['fuel_l'])+self.tr(' л',' L') if row['fuel_l'] is not None else unknown
            age={'stale':self.tr('Кэш устарел — обнови PAK','Stale cache — refresh PAK'),'reference':self.tr('Снимок XML 25.11.2026 (не текущая игра)','XML snapshot 25 Nov 2026 (not live)'),'local':self.tr('Источник: локальный XML','Source: local XML')}[source]
            lines=[self.tr('ID: ','ID: ')+row['id'],self.tr('Цена: ','Price: ')+price+'  |  '+self.tr('Бак: ','Tank: ')+fuel,self.tr('Класс XML: ','XML class: ')+row['truck_type'],self.tr('Дифференциал (XML): ','Diff lock (XML): ')+(row.get('diff_lock') or unknown),self.tr('Полная масса: нет данных','Total mass: unknown'),age]
        else:
            lines=[self.tr('Игровой ID не подтверждён','Game ID not confirmed'),self.tr('Цена / бак / масса: нет данных','Price / tank / mass: unknown'),self.tr('Обнови PAK и нажми «Связать ID».','Refresh PAK, then Link ID.')]
        self.metadata.configure(text='\n'.join(lines))
    def choose_icon(self):
        from tkinter import filedialog,messagebox
        r=self.current_card()
        if not r:return
        p=filedialog.askopenfilename(parent=self.window,filetypes=[('Images','*.png *.jpg *.jpeg *.webp')]);
        if not p:return
        try:details.import_icon(self.user_dir,r['key'],p)
        except (OSError,ValueError,RuntimeError) as e:messagebox.showerror('SnowRunner Helper',str(e),parent=self.window);return
        self.selected()
    def reset_icon(self):
        from tkinter import messagebox
        r=self.current_card()
        if not r:return
        p=details.icon_path(self.user_dir,r['key'])
        if p.is_file() and messagebox.askyesno('SnowRunner Helper',self.tr('Удалить свою иконку и вернуть оригинальную карточку?','Remove custom icon and restore original card?'),parent=self.window):
            try:p.unlink()
            except OSError as e:messagebox.showerror('SnowRunner Helper',str(e),parent=self.window)
            self.selected()
    def choose_pak(self):
        from tkinter import filedialog,messagebox
        import threading,queue
        if getattr(self,'scan_active',False):return
        previous=self.game_details.get('archive',{}).get('path','')
        initial=str(Path(previous).parent) if previous and Path(previous).is_file() else None
        p=filedialog.askopenfilename(parent=self.window,initialdir=initial,filetypes=[('SnowRunner initial.pak','*.pak')])
        if not p:return
        self.scan_active=True;self.status.configure(text=self.tr('Чтение игровых XML…','Reading game XML…'));q=queue.Queue()
        def work():
            try:
                d=details.scan_trucks(p)
                if not d['records']:raise ValueError(self.tr('Не найдено XML с явными именем и классом. Старый кэш сохранён.','No explicit named truck records found. Previous cache preserved.'))
                details.atomic_json(details.cache_path(self.user_dir),d);q.put((d,None))
            except Exception as e:q.put((None,str(e)))
        def poll():
            try:d,error=q.get_nowait()
            except queue.Empty:self.window.after(80,poll);return
            self.scan_active=False
            if error:self.status.configure(text=self.tr('Импорт не выполнен','Import failed'));messagebox.showerror('SnowRunner Helper',error,parent=self.window);return
            self.game_details=d;self.selected()
            msg=self.tr('XML-модели: ','XML models: ')+str(len(d['records']))+self.tr(' | пропусков: ',' | skipped: ')+str(d['skipped']+d['bad']+len(d['conflicts']))
            self.status.configure(text=msg);messagebox.showinfo('SnowRunner Helper',msg+'\n'+self.tr('Данные читаются без изменения игры. Шаблоны и неоднозначные ID пропущены.','Read-only. Templates and ambiguous IDs skipped.'),parent=self.window)
            self.show_game_records()
        threading.Thread(target=work,daemon=True).start();self.window.after(80,poll)
    def show_game_records(self):
        from tkinter import messagebox
        card=self.current_card()
        if not card:return
        rows=self.game_details.get('records',[])
        if not rows:messagebox.showinfo('SnowRunner Helper',self.tr('Сначала обнови данные из initial.pak.','Refresh data from initial.pak first.'),parent=self.window);return
        win=self.tk.Toplevel(self.window);win.title(self.tr('Связь карточки с XML','Link card to XML'));win.geometry('840x540');win.minsize(620,430);win.configure(bg=self.bg)
        self.tk.Label(win,bg=self.bg,fg=self.gold,text=card['name'],font=('Segoe UI',14,'bold')).pack(pady=(10,4))
        self.tk.Label(win,bg=self.bg,fg=self.muted,text=self.tr('Выбери точную модель. Не подтверждай ID, если не уверен.','Choose the exact model. Do not confirm an uncertain ID.')).pack(pady=4)
        var=self.tk.StringVar();entry=self.tk.Entry(win,textvariable=var);entry.pack(fill='x',padx=12,pady=6)
        frame=self.tk.Frame(win);frame.pack(fill='both',expand=True,padx=12,pady=6)
        tree=self.ttk.Treeview(frame,columns=('id','name','type'),show='headings',selectmode='browse')
        for c,h,w in [('id','ID',225),('name','UiName',365),('type','TruckType',110)]:tree.heading(c,text=h);tree.column(c,width=w,minwidth=60)
        sc=self.ttk.Scrollbar(frame,command=tree.yview);tree.configure(yscrollcommand=sc.set);sc.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
        byid={r['id']:r for r in rows}
        def update(*_):
            tree.delete(*tree.get_children());q=normalized(var.get())
            for r in rows:
                if q and q not in normalized(r['id']+' '+r['ui_name']):continue
                tree.insert('','end',iid=r['id'],values=(r['id'],r['ui_name'],r['truck_type']))
            link=self.links.get(card['key'],{}).get('id')
            if link and tree.exists(link):tree.selection_set(link);tree.see(link)
        def apply():
            sel=tree.selection()
            if not sel:return
            if details.stale(self.game_details):messagebox.showwarning('SnowRunner Helper',self.tr('Кэш устарел. Обнови PAK.','Stale cache. Refresh PAK.'),parent=win);return
            row=byid[sel[0]]
            if row['truck_type'].casefold()!=card['class']:
                messagebox.showwarning('SnowRunner Helper',self.tr('Классы не совпадают. Связь не сохранена.','Class mismatch. Link not saved.'),parent=win);return
            if not messagebox.askyesno('SnowRunner Helper',card['name']+' → '+row['id']+'\n'+self.tr('Подтвердить соответствие?','Confirm match?'),parent=win):return
            try:details.save_link(self.user_dir,card['key'],row)
            except (OSError,ValueError) as e:messagebox.showerror('SnowRunner Helper',str(e),parent=win);return
            self.links=details.load_links(self.user_dir);self.selected();win.destroy()
        def unlink():
            try:details.save_link(self.user_dir,card['key'],None)
            except (OSError,ValueError) as e:messagebox.showerror('SnowRunner Helper',str(e),parent=win);return
            self.links=details.load_links(self.user_dir);self.selected();win.destroy()
        bar=self.tk.Frame(win,bg=self.bg);bar.pack(fill='x',padx=12,pady=10)
        self.tk.Button(bar,text=self.tr('Подтвердить связь','Confirm link'),command=apply).pack(side='left')
        self.tk.Button(bar,text=self.tr('Удалить связь','Remove link'),command=unlink).pack(side='left',padx=8)
        self.tk.Button(bar,text=self.tr('Закрыть','Close'),command=win.destroy).pack(side='right')
        def export():
            from tkinter import filedialog
            path=filedialog.asksaveasfilename(parent=win,defaultextension='.json',initialfile='SnowRunner_vehicle_XML_report.json',filetypes=[('JSON','*.json')])
            if not path:return
            try:
                d={k:v for k,v in self.game_details.items() if k!='archive'}
                d['archive_status']='stale' if details.stale(self.game_details) else 'current'
                details.atomic_json(Path(path),d)
            except (OSError,ValueError) as e:messagebox.showerror('SnowRunner Helper',str(e),parent=win);return
            messagebox.showinfo('SnowRunner Helper',self.tr('Отчёт сохранён. Локальный путь к игре не включён.','Report saved. Local game path excluded.'),parent=win)
        self.tk.Button(bar,text=self.tr('Экспорт XML-отчёта','Export XML report'),command=export).pack(side='left',padx=8)
        def bulk_review():
            if details.stale(self.game_details):messagebox.showwarning('SnowRunner Helper',self.tr('Кэш устарел. Обнови PAK.','Stale cache. Refresh PAK.'),parent=win);return
            proposals=details.propose_links(self.records,rows,details.load_links(self.user_dir))
            if not proposals:messagebox.showinfo('SnowRunner Helper',self.tr('Новых однозначных совпадений нет.','No new unambiguous exact matches.'),parent=win);return
            dlg=self.tk.Toplevel(win);dlg.title(self.tr('Проверка совпадений','Review matches'));dlg.geometry('720x460');dlg.configure(bg=self.bg)
            self.tk.Label(dlg,text=self.tr('Проверь каждую связь. Сохранение только после подтверждения.','Review each match; saved only after confirmation.'),bg=self.bg,fg=self.fg,wraplength=690).pack(pady=12)
            frame=self.tk.Frame(dlg);frame.pack(fill='both',expand=True,padx=12)
            lb=self.tk.Listbox(frame,selectmode='multiple',exportselection=False,bg=self.panel,fg=self.fg)
            sb=self.ttk.Scrollbar(frame,command=lb.yview);lb.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');lb.pack(fill='both',expand=True)
            for card,r in proposals:lb.insert('end',card['name']+'  →  '+r['id'])
            lb.selection_set(0,'end')
            def accept():
                chosen=[proposals[i] for i in lb.curselection()]
                if not chosen:return
                if details.stale(self.game_details):messagebox.showwarning('SnowRunner Helper',self.tr('Кэш изменился. Обнови PAK.','Cache changed. Refresh PAK.'),parent=dlg);return
                if not messagebox.askyesno('SnowRunner Helper',self.tr('Подтвердить выбранные связи: ','Confirm selected links: ')+str(len(chosen)),parent=dlg):return
                try:details.save_proposals(self.user_dir,chosen)
                except (OSError,ValueError) as e:messagebox.showerror('SnowRunner Helper',str(e),parent=dlg);return
                self.links=details.load_links(self.user_dir);self.selected();dlg.destroy();win.destroy()
            self.tk.Button(dlg,text=self.tr('Сохранить выбранные','Save selected'),command=accept).pack(pady=10)
        self.tk.Button(win,text=self.tr('Проверить совпадения всех карточек','Review all card matches'),command=bulk_review).pack(pady=(0,8))
        var.trace_add('write',update);update();entry.focus_set()
        if not self.links.get(card['key']):
            candidates=[r for _,r in details.propose_links([card],rows,self.links)]
            if len(candidates)==1 and tree.exists(candidates[0]['id']):tree.selection_set(candidates[0]['id']);tree.see(candidates[0]['id'])


def open_catalog(parent,user_dir,lang='ru',selected_key=None,category='all',on_close=None):
    view=CatalogWindow(parent,user_dir,lang,selected_key=selected_key,category=category)
    if on_close:
        view.window.protocol('WM_DELETE_WINDOW',lambda:(view.window.destroy(),on_close()))
    return view


def draw_garage_cards(ui,root,user_dir,scrollbar):
    """Draw the 120-card list in the approved native Canvas garage area.
    Uses the existing garage offset and hit-test/scroll logic; no profile writes.
    """
    from PIL import Image,ImageTk
    lang=ui.lang if ui.lang in LABELS else 'ru';ru=lang=='ru'
    gold='#EAB43D';fg='#E6EDF3';muted='#A9BBC9'
    records=load_catalog(root)
    category=getattr(ui,'_v321_card_category','all')
    rows=filter_catalog(records,category=category)
    def select_cat(c):
        ui._v321_card_category=c;ui._v316_garage_offset=0;ui.redraw()
    for i,(c,title) in enumerate([('all','Все' if ru else 'All'),('trucks','Грузовики' if ru else 'Trucks'),('scout','Скауты' if ru else 'Scouts')]):
        x=222+i*142
        ui.round(x,292,x+133,325,5,'#5C4618' if c==category else '#183744',gold if c==category else '#365461')
        ui.txt(x+66,309,title,11,fg,True,anchor='center');ui.hit(x,292,x+133,325,lambda c=c:select_cat(c),('btn','card_filter_'+c))
    ui.txt(1258,309,f'{len(rows)} / {len(records)}',13,gold,True,anchor='e')
    offset=max(0,min(getattr(ui,'_v316_garage_offset',0),max(0,len(rows)-7)));ui._v316_garage_offset=offset
    cache=getattr(ui,'_v321_cards_images',None)
    if cache is None:cache=ui._v321_cards_images={}
    def open_detail(key=None):
        return open_catalog(ui.root,user_dir,lang,selected_key=key,category=category,on_close=ui.redraw)
    for i,r in enumerate(rows[offset:offset+7]):
        y=333+i*47;ui.round(221,y,1268,y+44,5,'#102D38' if i%2 else '#153440','#355663')
        custom=details.icon_path(user_dir,r['key']);path=custom if custom.is_file() else artwork.display_card(root,user_dir,r)
        has=False
        if path is not None and getattr(ui,'root',None) is not None:
            try:
                stat=path.stat();key=(str(path),stat.st_mtime_ns,stat.st_size,max(1,round(75*ui.sx)),max(1,round(40*ui.sy)))
                if key not in cache:
                    with Image.open(path) as f:
                        im=f.convert('RGBA');im.thumbnail(key[-2:],Image.Resampling.LANCZOS);cache[key]=ImageTk.PhotoImage(im,master=ui.root)
                    if len(cache)>256:
                        for old in list(cache)[:64]:cache.pop(old,None)
                if key in cache:
                    ui.refs.append(cache[key]);ui.canvas.create_image(*ui.p(258,y+22),image=cache[key],anchor='center');has=True
            except (OSError,ValueError):pass
        if not has:ui.txt(258,y+22,'—',17,muted,anchor='center')
        ui.txt(300,y+22,r['name'],13,fg,True,limit=450);ui.txt(820,y+22,LABELS[lang][r['class']],11,muted,limit=300)
        ui.hit(221,y,1268,y+44,lambda key=r['key']:open_detail(key),('btn',r['key']))
    scrollbar(ui,len(rows),offset)
    ui.txt(230,681,'120 оригинальных карточек в комплекте' if ru else '120 original cards included',10,muted,limit=560)
    ui.button(914,667,1258,701,'ПОИСК / ДЕТАЛИ' if ru else 'SEARCH / DETAILS',open_detail,small=True)


if __name__=='__main__':
    import tkinter as tk
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--cards');parser.add_argument('--user-dir',default=str(Path.home()/'SnowRunnerCraftAssistant'));args=parser.parse_args()
    if args.cards:import_cards(args.cards,args.user_dir,load_catalog())
    parent=tk.Tk();parent.withdraw();view=open_catalog(parent,args.user_dir);view.window.protocol('WM_DELETE_WINDOW',parent.destroy);parent.mainloop()
