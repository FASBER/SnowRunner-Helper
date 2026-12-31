"""Original-size galleries for personal fleet and local XML index.
Read-only game data. Unknown IDs are not matched by similarity.
"""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import tkinter as tk
from tkinter import ttk
from math import ceil
from vehicle_gallery_v326 import VehicleGallery, gallery_geometry, open_vehicle_detail, CARD_W, CARD_H, GAP, PAD, BG, PANEL, FG, MUTED, GOLD
from vehicle_catalog_v320 import load_catalog, normalized, LABELS
from vehicle_details_v321 import load_details, load_links, linked_record, propose_links, cache_path, map_path
from vehicle_artwork_v325 import reference


def exact_cards(cards, data, links, refs):
    """Use explicit local links, then unique reviewed matches; reject conflicts."""
    by_key={c['key']:c for c in cards}; local=data.get('records',[])
    ids=Counter(r['id'].casefold() for r in local)
    live={r['id'].casefold():r for r in local if ids[r['id'].casefold()]==1}
    found=defaultdict(set)
    for key in links:
        c=by_key.get(key);r=linked_record(data,links,key)
        if c and r and r.get('truck_type','').casefold()==c['class'] and ids[r['id'].casefold()]==1:
            found[r['id'].casefold()].add(key)
    for c,r in propose_links(cards,local,links):
        found[r['id'].casefold()].add(c['key'])
    used={k for keys in found.values() for k in keys}
    for key,r in refs.items():
        if key not in by_key or key in links or key in used:continue
        ident=r['id'].casefold()
        if ident in found or ids[ident]>1:continue
        actual=live.get(ident)
        if actual is not None and (actual.get('ui_name','').casefold()!=r.get('ui_name','').casefold() or actual.get('truck_type','').casefold()!=by_key[key]['class']):continue
        found[ident].add(key)
    reverse=Counter(k for keys in found.values() for k in keys)
    return {ident:by_key[next(iter(keys))] for ident,keys in found.items() if len(keys)==1 and reverse[next(iter(keys))]==1}


def source_rows(entries, cards_by_id, local, lang='ru', owned=False):
    groups={}; ru=lang=='ru'; counts=Counter(r['id'].casefold() for r in local)
    actual={r['id'].casefold():r for r in local if counts[r['id'].casefold()]==1}
    for item in entries:
        ident=item.get('id');kind=item.get('category','truck')
        if not isinstance(ident,str) or not ident or kind not in ('truck','trailer','semitrailer','addon'):continue
        k=(kind,ident.casefold());row=groups.get(k)
        if row is None:
            card=cards_by_id.get(k[1]) if kind=='truck' else None
            xml=actual.get(k[1],{}) if kind=='truck' else {}
            cls=card['class'] if card else xml.get('truck_type','').casefold()
            if cls not in LABELS.get(lang,LABELS['ru']):cls='unknown'
            name=(xml.get('localized_names') or {}).get(lang) or (card['name'] if card else ident)
            row=groups[k]={'key':'entry_'+hashlib.sha256((kind+'\0'+k[1]).encode()).hexdigest()[:24], 'name':name,'id':ident,'class':cls,'category':kind,'card':card,'xml':xml,'count':0,'where':[],'owned':owned}
        row['count']+=1
        where=item.get('where')
        if isinstance(where,str) and where:row['where'].append(where)
    return list(groups.values())


def fingerprint(path):
    try:
        s=Path(path).stat();return (s.st_size,s.st_mtime_ns)
    except OSError:return None


class SourceGallery(VehicleGallery):
    def __init__(self,parent,asset_root,user_dir,lang,mode):
        self.mode=mode;self.source=[];self._input_key=None;self._known_details={}
        super().__init__(parent,asset_root,user_dir,lang)
        self.cards=load_catalog(asset_root)
        if mode=='catalog':
            self.categories += [('trailer',self.tr('Прицепы','Trailers')),('semitrailer',self.tr('Полуприцепы','Semitrailers')),('addon',self.tr('Модули','Addons'))]
            for child in self.winfo_children():
                for widget in child.winfo_children():
                    if isinstance(widget,ttk.Combobox) and str(widget.cget('textvariable'))==str(self.cat):
                        widget.configure(values=[label for _,label in self.categories])
        self.refresh()

    def set_entries(self,entries):
        key=(tuple((r.get('category','truck'),r.get('id'),r.get('where')) for r in entries),fingerprint(cache_path(self.user_dir)),fingerprint(map_path(self.user_dir)))
        if key==self._input_key:return
        self._input_key=key;data=load_details(self.user_dir);links=load_links(self.user_dir)
        by_id=exact_cards(self.cards,data,links,reference(self.asset_root))
        self.source=source_rows(entries,by_id,data.get('records',[]),self.lang,self.mode=='mine')
        self.images.clear();self.refresh()

    def refresh(self):
        category={v:k for k,v in self.categories}.get(self.cat.get(),'all')
        terms=[normalized(t) for t in self.search.get().split() if normalized(t)]
        self.rows=sorted([r for r in self.source if (category=='all' or (category=='trucks' and r['category']=='truck' and r['class']!='scout') or r['class']==category or r['category']==category) and all(t in normalized(r['name']+' '+r['id']) for t in terms)],key=lambda r:r['name'].casefold(),reverse=self.sort.get()=='Z–A')
        self.count.config(text=f'{len(self.rows)} / {len(self.source)}')
        self._stop_scroll();self._layout_key=None;self._layout();self.canvas.yview_moveto(0)

    def _photo(self,row):
        return super()._photo(row['card']) if row['card'] else None

    def _layout(self):
        width=self.canvas.winfo_width()
        if width<100:return
        cols,left,_=gallery_geometry(width,len(self.rows));footer=52;step=CARD_H+GAP+footer
        height=2*PAD+max(0,ceil(len(self.rows)/cols)*step-GAP)
        key=(width,self.canvas.winfo_height(),tuple(r['key'] for r in self.rows))
        if self._layout_key==key:return
        self._layout_key=key;prior=self.canvas.canvasy(0);self._stop_scroll();self.canvas.delete('all');self.rects={}
        total=max(height,self.canvas.winfo_height(),1);self.canvas.configure(scrollregion=(0,0,width,total))
        if not self.rows:self.canvas.create_text(width//2,40,text=self.tr('Нет подходящей техники','No matching vehicles'),fill=MUTED)
        for i,r in enumerate(self.rows):
            x=left+(i%cols)*(CARD_W+GAP);y=PAD+(i//cols)*step;tag=r['key']
            self.rects[tag]=self.canvas.create_rectangle(x-2,y-2,x+CARD_W+2,y+CARD_H+footer-2,outline='#365664',fill=PANEL,tags=(tag,))
            photo=self._photo(r)
            if photo:self.canvas.create_image(x,y,image=photo,anchor='nw',tags=(tag,))
            else:self.canvas.create_text(x+CARD_W/2,y+CARD_H/2,text=r['id']+'\n'+self.tr('Нет подтверждённого изображения','No verified artwork'),width=CARD_W-14,fill=MUTED,justify='center',tags=(tag,))
            self.canvas.create_text(x+CARD_W/2,y+CARD_H+8,text=r['name'],width=CARD_W-8,anchor='n',fill=FG,justify='center',font=('Segoe UI',9,'bold'),tags=(tag,))
            label=(self.tr('Во владении: ','Owned: ')+str(r['count'])) if r['owned'] else self.tr('Локальный каталог','Local catalog')
            self.canvas.create_text(x+CARD_W/2,y+CARD_H+44,text=label,fill=GOLD,font=('Segoe UI',9),tags=(tag,))
            for event,cb in [('<Enter>',lambda e,k=tag:self._hover(k,True)),('<Leave>',lambda e,k=tag:self._hover(k,False)),('<Button-1>',lambda e,rec=r:self._open(rec))]:self.canvas.tag_bind(tag,event,cb)
        self.canvas.yview_moveto(max(0,prior)/total)

    def _open(self,r):
        old=self.open_windows.get(r['key'])
        if old is not None and old.winfo_exists():old.lift();old.focus_set();return old
        if r['card']:
            view=open_vehicle_detail(self.winfo_toplevel(),self.asset_root,self.user_dir,self.lang,r['card']);w=view.window
            if r['owned']:
                bar=tk.Frame(w,bg=BG);bar.pack(fill='x',padx=18,pady=(0,6),before=view.status)
                tk.Label(bar,bg=BG,fg=GOLD,text=self.tr('Во владении: ','Owned: ')+str(r['count'])).pack(side='left')
                tk.Button(bar,text=self.tr('Местоположение','Locations'),command=lambda:self._locations(w,r)).pack(side='right')
        else:
            w=tk.Toplevel(self.winfo_toplevel());w.title(r['name']);w.geometry('560x420');w.configure(bg=BG)
            tk.Label(w,text=r['name'],fg=GOLD,bg=BG,font=('Segoe UI',16,'bold'),wraplength=510).pack(pady=12)
            fields=[('ID',r['id']),(self.tr('Класс','Class'),LABELS[self.lang].get(r['class'],self.tr('Не подтверждён','Unconfirmed'))),(self.tr('Стоимость','Price'),str(r['xml']['price'])+' $' if r['xml'].get('price') is not None else None),(self.tr('Бак, л','Tank, L'),r['xml'].get('fuel_l'))]
            for label,value in fields:tk.Label(w,text=f'{label}: {value if value is not None else self.tr("Нет данных","Unknown")}',bg=BG,fg=FG,wraplength=510).pack(anchor='w',padx=20,pady=4)
            tk.Label(w,text=self.tr('Оригинальное изображение не найдено.','Original artwork unavailable.'),fg=MUTED,bg=BG).pack(pady=12)
            if r['owned']:tk.Button(w,text=self.tr('Местоположение','Locations'),command=lambda:self._locations(w,r)).pack()
        self.open_windows[r['key']]=w
        def closed(event):
            if event.widget is w:self.open_windows.pop(r['key'],None)
        w.bind('<Destroy>',closed,add='+');return w

    def _locations(self,parent,r):
        win=tk.Toplevel(parent);win.title(self.tr('Местоположение техники','Vehicle locations'));win.geometry('600x340')
        box=tk.Listbox(win);box.pack(fill='both',expand=True)
        for text,count in Counter(r['where']).items():box.insert('end',f'{text} × {count}')
        if not r['where']:box.insert('end',self.tr('Нет подтверждённых сведений','No verified locations'))


def mount_source_gallery(ui,root,user_dir,mode,entries):
    name='_sr331_'+mode;g=getattr(ui,name,None)
    if g is None or not g.winfo_exists() or g.lang!=ui.lang:
        if g is not None and g.winfo_exists():g.destroy()
        g=SourceGallery(ui.canvas,root,user_dir,ui.lang,mode);setattr(ui,name,g)
    g.set_entries(entries)
    x1,y1=ui.p(222,292);x2,y2=ui.p(1271,650 if mode=='catalog' else 700)
    ui.canvas.create_window(round(x1),round(y1),anchor='nw',width=max(1,round(x2-x1)),height=max(1,round(y2-y1)),window=g)
    return g


def local_gallery_entries(user_dir,index):
    """Prefer validated truck XML; retain raw index when no scan is available."""
    data=load_details(user_dir);records=data.get('records',[])
    if not records:return index
    return [{'id':r['id'],'category':'truck'} for r in records]+[r for r in index if r.get('category')!='truck']
