"""Read-only SnowRunner trailer catalogue. Explicit XML fields, no inferred mass or inherited data."""
from pathlib import Path
from collections import defaultdict
import json, re, zipfile, xml.etree.ElementTree as ET, tempfile, os

MAX_XML=2*1024*1024
MAX_TOTAL=128*1024*1024
MAX_ENTRIES=250000
VALID_ID=re.compile(r'[\w.-]{2,120}\Z')
FIELDS={'price':'Price','fuel_l':'FuelCapacity','water_l':'WaterCapacity','repair':'RepairsCapacity','wheels':'WheelRepairsCapacity'}
CACHE='trailer_catalog_v332.json'


def xml_nodes(raw):
    # Saber files can contain sibling _templates, _parent and Truck elements.
    if len(raw)>MAX_XML: raise ValueError('XML too large')
    if raw.startswith((b'\xff\xfe',b'\xfe\xff')): s=raw.decode('utf-16')
    elif b'\x00' in raw[:100]: s=raw.decode('utf-16-le' if raw[1:2]==b'\x00' else 'utf-16-be')
    else: s=raw.decode('utf-8-sig')
    if re.search(r'<!\s*(DOCTYPE|ENTITY)',s,re.I): raise ValueError('DTD prohibited')
    s=re.sub(r'^\s*<\?xml\s+[^?]*\?>','',s,count=1,flags=re.I)
    return ET.fromstring('<root>'+s+'</root>')


def single(node,tag):
    if node is None:return None
    items=node.findall(tag)
    return items[0] if len(items)==1 else None


def uint(node,attr):
    value=node.get(attr,'') if node is not None else ''
    return int(value) if re.fullmatch(r'[0-9]{1,9}',value) else None


def candidate(name):
    p=name.replace('\\','/').split('/');q=[x.casefold() for x in p]
    if 'classes' not in q or not q[-1].endswith('.xml'):return None
    tail=q[q.index('classes')+1:-1]
    if tail not in (['trailers'],['trailer'],['trucks','trailers'],['trucks','trailer'],['truck','trailers']):return None
    ident=p[-1][:-4]
    return ident if VALID_ID.fullmatch(ident) and not ident.startswith('_') else None


def read_record(raw,ident,path):
    root=xml_nodes(raw);truck=single(root,'Truck')
    if truck is None or truck.get('Type','').casefold()!='trailer':return None
    gd=single(truck,'GameData');td=single(truck,'TruckData');ui=single(gd,'UiDesc')
    name=ui.get('UiName','').strip() if ui is not None else ''
    if not name:return None
    sockets=[n.get('Type','').strip() for n in gd.findall('InstallSocket') if n.get('Type','').strip()]
    semi=ident.casefold().startswith(('semitrailer','semi_trailer')) or any(x.casefold().startswith(('saddlelow','saddlehigh')) for x in sockets)
    r={'id':ident,'path':path,'name_key':name,'category':'semitrailer' if semi else 'trailer',
       'sockets':sockets,'required_addons':[x.get('Types','') for x in gd.findall('RequiredAddon') if x.get('Types')],
       'slots':uint(single(gd,'AddonSlots'),'Quantity'),'mass_kg':None,
       'inheritance':any(x.tag=='_parent' or '_template' in x.attrib for x in root.iter())}
    for key,attr in FIELDS.items():r[key]=uint(gd if key=='price' else td,attr)
    return r


def scan_archive(path):
    groups=defaultdict(list);strings=defaultdict(list);translations={};errors=[];total=0;skipped=0
    with zipfile.ZipFile(path,'r') as z:
        infos=z.infolist()
        if len(infos)>MAX_ENTRIES:raise ValueError('Too many archive entries')
        for info in infos:
            parts=info.filename.replace('\\','/').casefold().split('/')
            if '[strings]' in parts and parts[-1] in ('strings_russian.str','strings_english.str'):
                strings['ru' if parts[-1]=='strings_russian.str' else 'en'].append(info)
            ident=candidate(info.filename)
            if info.is_dir() or ident is None:continue
            total+=info.file_size
            if total>MAX_TOTAL:raise ValueError('Trailer XML byte budget exceeded')
            try:
                if info.file_size>MAX_XML:raise ValueError('XML too large')
                row=read_record(z.read(info),ident,info.filename)
                if row is not None:groups[ident.casefold()].append(row)
                else:skipped+=1
            except (OSError,ValueError,RuntimeError,ET.ParseError,zipfile.BadZipFile,NotImplementedError) as exc:
                errors.append({'path':info.filename,'reason':str(exc)[:240]})
        for lang,items in strings.items():
            if len(items)!=1:continue
            info=items[0]
            try:
                if info.file_size>16*1024*1024:raise ValueError('String table too large')
                raw=z.read(info);decoded=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-16-le')
                names={};conflicting=set()
                for line in decoded.splitlines():
                    m=re.fullmatch(r'\s*(\w{1,240})\s+"([^"\r\n]{1,240})"\s*',line)
                    if m:
                        k,v=m.groups()
                        if k in names and names[k]!=v:conflicting.add(k)
                        names[k]=v
                translations[lang]={k:v for k,v in names.items() if k not in conflicting}
            except (OSError,ValueError,RuntimeError,zipfile.BadZipFile,NotImplementedError) as exc:errors.append({'path':info.filename,'reason':str(exc)[:240]})
    records=[];conflicts=[]
    for ident,rows in groups.items():
        if len(rows)==1:
            row=rows[0];row['localized_names']={lang:names[row['name_key']] for lang,names in translations.items() if row['name_key'] in names};records.append(row)
        else:conflicts.append({'id':ident,'paths':[r['path'] for r in rows]})
    return {'schema':1,'records':sorted(records,key=lambda r:r['id'].casefold()),'errors':errors,'conflicts':conflicts,'skipped':skipped}


def save_cache(folder,data):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.trailer-',dir=folder)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
        os.replace(tmp,folder/CACHE)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def load_cache(folder):
    try:
        p=Path(folder)/CACHE
        if p.stat().st_size>MAX_TOTAL:return {}
        d=json.loads(p.read_text(encoding='utf-8'))
        if d.get('schema')==1 and isinstance(d.get('records'),list):return d
    except (OSError,ValueError,AttributeError):pass
    return {}


def filtered(records,query='',kind='all'):
    q=query.casefold().strip()
    return [r for r in records if (kind=='all' or kind==r['category']) and q in (r['id']+' '+r['name_key']+' '+' '.join(r.get('localized_names',{}).values())).casefold()]


def open_trailers(parent,user_dir,lang='ru'):
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    import threading,queue
    ru=lang=='ru';tr=lambda a,b:a if ru else b
    bg='#0A202B';fg='#E6EDF3';gold='#FFC21B';panel='#153440'
    win=tk.Toplevel(parent);win.title(tr('Прицепы и полуприцепы','Trailers and semitrailers'));win.geometry('1040x660');win.minsize(720,440);win.configure(bg=bg)
    data=load_cache(user_dir);byid={};q=queue.Queue();active=False
    tk.Label(win,text=tr('КАТАЛОГ ПРИЦЕПОВ','TRAILER CATALOG'),bg=bg,fg=gold,font=('Segoe UI',18,'bold')).pack(anchor='w',padx=14,pady=10)
    toolbar=tk.Frame(win,bg=bg);toolbar.pack(fill='x',padx=14)
    search=tk.StringVar(win);kind=tk.StringVar(win,value=tr('Все','All'));choices={tr('Все','All'):'all',tr('Прицепы','Trailers'):'trailer',tr('Полуприцепы','Semitrailers'):'semitrailer'}
    tk.Entry(toolbar,textvariable=search,bg=panel,fg=fg,insertbackground=fg).pack(side='left',fill='x',expand=True,ipady=4)
    ttk.Combobox(toolbar,textvariable=kind,values=list(choices),state='readonly',width=17).pack(side='left',padx=8)
    status=tk.Label(win,bg=bg,fg=fg,anchor='w');status.pack(fill='x',padx=14,pady=8)
    body=tk.Frame(win,bg=bg);body.pack(fill='both',expand=True,padx=14)
    tree=ttk.Treeview(body,columns=('kind','price','slots','fuel'),show='tree headings',selectmode='browse');tree.heading('#0',text=tr('Название / ID','Name / ID'));tree.column('#0',width=300)
    for k,label in [('kind',tr('Тип','Type')),('price',tr('Цена, $','Price, $')),('slots',tr('Слоты XML','XML slots')),('fuel',tr('Топливо, л','Fuel, L'))]:tree.heading(k,text=label);tree.column(k,width=100)
    scroll=ttk.Scrollbar(body,command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
    unknown=tr('Нет данных','Unknown');fmt=lambda v:unknown if v is None else str(v)
    def refresh(*_):
        tree.delete(*tree.get_children());byid.clear()
        for r in filtered(data.get('records',[]),search.get(),choices[kind.get()]):
            byid[r['id']]=r;tree.insert('', 'end',iid=r['id'],text=r.get('localized_names',{}).get(lang,r['id']),values=(tr('Полуприцеп','Semi') if r['category']=='semitrailer' else tr('Прицеп','Trailer'),fmt(r['price']),fmt(r['slots']),fmt(r['fuel_l'])))
        status.config(text=tr('Найдено: ','Found: ')+str(len(byid))+' / '+str(len(data.get('records',[])))+tr('   |   Ошибок XML: ','   |   XML errors: ')+str(len(data.get('errors',[])))+tr('   |   Конфликтов: ','   |   Conflicts: ')+str(len(data.get('conflicts',[]))))
    def detail(event=None):
        sel=tree.selection()
        if not sel:return
        r=byid[sel[0]];w=tk.Toplevel(win);w.title(r['id']);w.geometry('720x560');w.configure(bg=bg)
        tk.Label(w,text=r.get('localized_names',{}).get(lang,r['id']),bg=bg,fg=gold,font=('Segoe UI',16,'bold'),wraplength=680).pack(pady=12)
        fields=[('ID',r['id']),('UI key',r['name_key']),(tr('Цена, $','Price, $'),r['price']),(tr('Грузовые слоты XML','XML slots'),r['slots']),(tr('Топливо, л','Fuel, L'),r['fuel_l']),(tr('Вода, л','Water, L'),r['water_l']),(tr('Ремонтные очки','Repair points'),r['repair']),(tr('Запасные колёса','Spare wheels'),r['wheels']),(tr('Полная масса, кг','Total mass, kg'),r['mass_kg']),(tr('Тип сцепки XML','XML socket type'),', '.join(r['sockets']) or None),(tr('Требуемые модули XML','Required XML addons'),'; '.join(r['required_addons']) or None)]
        for label,value in fields:tk.Label(w,text=label+': '+fmt(value),bg=bg,fg=fg,anchor='w',justify='left',wraplength=680).pack(fill='x',padx=16,pady=3)
        tk.Label(w,text=tr('Наследование не раскрыто. Совместимость и масса не вычисляются.','Inheritance unresolved. Compatibility and mass are not inferred.'),bg=bg,fg=gold,wraplength=680).pack(pady=12)
    def import_pak():
        nonlocal active
        if active:return
        p=filedialog.askopenfilename(parent=win,filetypes=[('initial.pak','*.pak')])
        if not p:return
        active=True;status.config(text=tr('Чтение XML…','Reading XML…'))
        def work():
            try:
                d=scan_archive(p)
                if not d['records']:raise ValueError(tr('Нет подтверждённых XML прицепов. Старый кэш сохранён.','No verified trailers; previous cache retained.'))
                save_cache(user_dir,d);q.put((d,None))
            except Exception as e:q.put((None,str(e)))
        def poll():
            nonlocal data,active
            try:d,error=q.get_nowait()
            except queue.Empty:win.after(80,poll);return
            active=False
            if error:messagebox.showerror('SnowRunner Helper',error,parent=win)
            else:data=d
            refresh()
        threading.Thread(target=work,daemon=True).start();win.after(80,poll)
    def export():
        if not data:return
        p=filedialog.asksaveasfilename(parent=win,defaultextension='.json',initialfile='SnowRunner_trailer_XML_report.json',filetypes=[('JSON','*.json')])
        if p:
            try:Path(p).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
            except OSError as e:messagebox.showerror('SnowRunner Helper',str(e),parent=win)
    foot=tk.Frame(win,bg=bg);foot.pack(fill='x',padx=14,pady=12)
    for label,cmd in [(tr('Импорт initial.pak','Import initial.pak'),import_pak),(tr('Характеристики','Details'),detail),(tr('Экспорт XML-отчёта','Export XML report'),export)]:tk.Button(foot,text=label,command=cmd,bg=panel,fg=fg,relief='flat').pack(side='left',padx=(0,8),ipady=4)
    tree.bind('<Double-1>',detail);tree.bind('<Return>',detail);search.trace_add('write',refresh);kind.trace_add('write',refresh);refresh();return win
