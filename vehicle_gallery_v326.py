"""Native garage gallery: original-size PNG cards and exact-model details.

The gallery owns its scrolling canvas; the parent game's Canvas never scales
or clips the individual bitmap. Existing game XML and custom icon APIs are
reused. No changes to saves, game archives or OTA signing.
"""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from math import ceil
from PIL import Image, ImageTk

CARD_W, CARD_H, GAP, PAD = 176, 346, 14, 8
BG, PANEL, FG, MUTED, GOLD = '#0A202B', '#153440', '#E6EDF3', '#A9BBC9', '#FFC21B'


def gallery_geometry(width, count):
    """Fixed pixel dimensions, responsive number of columns and scroll height."""
    columns=max(1,(max(1,int(width))-2*PAD+GAP)//(CARD_W+GAP))
    columns=min(columns,max(1,count))
    used=columns*CARD_W+(columns-1)*GAP
    left=max(PAD,(int(width)-used)//2)
    height=2*PAD+max(0,ceil(count/columns)*(CARD_H+GAP)-GAP)
    return columns,left,height


class VehicleGallery(tk.Frame):
    def __init__(self,parent,asset_root,user_dir,lang='ru',on_open=None):
        super().__init__(parent,bg=BG)
        from vehicle_catalog_v320 import load_catalog, LABELS, CLASSES
        self.asset_root=Path(asset_root);self.user_dir=Path(user_dir)
        self.lang=lang if lang in LABELS else 'ru';self.ru=self.lang=='ru'
        self.records=load_catalog(self.asset_root);self.on_open=on_open
        self.images={};self.rows=[];self._layout_key=None;self._job=None;self._target=None
        self.open_windows={};self.rects={}
        controls=tk.Frame(self,bg=BG);controls.pack(fill='x',pady=(0,5))
        self.search=tk.StringVar(master=self);self.cat=tk.StringVar(master=self);self.sort=tk.StringVar(master=self,value='A–Z')
        self.categories=[('all',self.tr('Все классы','All classes')),('trucks',self.tr('Грузовики','Trucks'))]+[(c,LABELS[self.lang][c]) for c in CLASSES]
        self.cat.set(self.categories[0][1])
        tk.Label(controls,text=self.tr('Поиск','Search'),bg=BG,fg=MUTED).pack(side='left',padx=(4,6))
        entry=tk.Entry(controls,textvariable=self.search,bg=PANEL,fg=FG,insertbackground=FG,relief='flat',width=22,font=('Segoe UI',11));entry.pack(side='left',fill='x',expand=True,ipady=4,padx=(0,8))
        ttk.Combobox(controls,textvariable=self.cat,values=[v for _,v in self.categories],state='readonly',width=15).pack(side='left',padx=(0,5))
        ttk.Combobox(controls,textvariable=self.sort,values=['A–Z','Z–A'],state='readonly',width=5).pack(side='left',padx=(0,8))
        self.count=tk.Label(controls,bg=BG,fg=GOLD,font=('Segoe UI',10,'bold'));self.count.pack(side='right',padx=4)
        body=tk.Frame(self,bg=BG);body.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(body,bg=BG,highlightthickness=0,bd=0,yscrollincrement=1)
        scroll=ttk.Scrollbar(body,orient='vertical',command=self._scrollbar);scroll.pack(side='right',fill='y')
        self.canvas.configure(yscrollcommand=scroll.set);self.canvas.pack(side='left',fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda e:self._layout())
        for pattern in ('<MouseWheel>','<Button-4>','<Button-5>'):
            self.canvas.bind(pattern,self._wheel);scroll.bind(pattern,self._wheel)
        for var in (self.search,self.cat,self.sort):var.trace_add('write',lambda *_:self.refresh())
        self.refresh()

    def tr(self,ru,en):return ru if self.ru else en

    def refresh(self):
        from vehicle_catalog_v320 import filter_catalog
        category={v:k for k,v in self.categories}.get(self.cat.get(),'all')
        self.rows=filter_catalog(self.records,self.search.get(),category,self.sort.get()=='Z–A')
        self.count.config(text=f'{len(self.rows)} / {len(self.records)}')
        self._stop_scroll();self._layout_key=None;self._layout();self.canvas.yview_moveto(0)

    def _photo(self,record):
        from vehicle_artwork_v325 import display_card
        key=record['key']
        if key in self.images:return self.images[key]
        path=display_card(self.asset_root,self.user_dir,record)
        if path is not None:
            try:
                with Image.open(path) as source:
                    # Intentionally NO resize, thumbnail or crop.
                    if source.size not in ((176,345),(176,346)):return None
                    photo=ImageTk.PhotoImage(source.convert('RGBA'),master=self.canvas)
                self.images[key]=photo;return photo
            except (OSError,ValueError,tk.TclError):pass
        return None

    def _layout(self):
        width=self.canvas.winfo_width()
        if width<100:return
        cols,left,height=gallery_geometry(width,len(self.rows))
        layout=(width,self.canvas.winfo_height(),tuple(r['key'] for r in self.rows))
        if layout==self._layout_key:return
        self._layout_key=layout
        prior=self.canvas.canvasy(0);self._stop_scroll()
        self.canvas.delete('all');self.rects={}
        self.canvas.configure(scrollregion=(0,0,width,max(height,self.canvas.winfo_height())))
        if not self.rows:
            self.canvas.create_text(width//2,40,text=self.tr('Ничего не найдено','No results'),fill=MUTED,font=('Segoe UI',12))
        for i,r in enumerate(self.rows):
            x=left+(i%cols)*(CARD_W+GAP);y=PAD+(i//cols)*(CARD_H+GAP)
            tag=r['key'];photo=self._photo(r)
            rect=self.canvas.create_rectangle(x-2,y-2,x+CARD_W+2,y+CARD_H+2,outline='#365664',width=1,fill=PANEL,tags=(tag,))
            self.rects[tag]=rect
            if photo is not None:
                self.canvas.create_image(x,y,image=photo,anchor='nw',tags=(tag,))
            else:
                self.canvas.create_text(x+CARD_W/2,y+CARD_H/2,text=r['name']+'\n'+self.tr('Нет изображения','No image'),fill=MUTED,width=CARD_W-14,justify='center',tags=(tag,))
            self.canvas.tag_bind(tag,'<Enter>',lambda e,k=tag:self._hover(k,True))
            self.canvas.tag_bind(tag,'<Leave>',lambda e,k=tag:self._hover(k,False))
            self.canvas.tag_bind(tag,'<Button-1>',lambda e,record=r:self._open(record))
        total=max(height,self.canvas.winfo_height(),1)
        self.canvas.yview_moveto(max(0,prior)/total)

    def _hover(self,key,enter):
        rect=self.rects.get(key)
        if rect is not None:self.canvas.itemconfigure(rect,outline=GOLD if enter else '#365664',width=2 if enter else 1)
        self.canvas.configure(cursor='hand2' if enter else '')

    def _open(self,record):
        if self.on_open is not None:return self.on_open(record)
        key=record['key'];old=self.open_windows.get(key)
        if old is not None and old.window.winfo_exists():old.window.lift();old.window.focus_set();return old
        view=open_vehicle_detail(self.winfo_toplevel(),self.asset_root,self.user_dir,self.lang,record)
        self.open_windows[key]=view
        def closed(event):
            if event.widget is view.window:self.open_windows.pop(key,None)
        view.window.bind('<Destroy>',closed,add='+')
        return view

    def _stop_scroll(self):
        if self._job is not None:
            self.after_cancel(self._job);self._job=None
        self._target=None

    def _scrollbar(self,*args):
        self._stop_scroll();self.canvas.yview(*args)

    def _wheel(self,event):
        if getattr(event,'state',0)&4:return None  # preserve global Ctrl+wheel zoom
        num=getattr(event,'num',None);delta=getattr(event,'delta',0)
        step=-1 if num==4 else 1 if num==5 else -delta/120 if delta else 0
        if not step:return 'break'
        extent=float(self.canvas.cget('scrollregion').split()[-1] or 0) if self.canvas.cget('scrollregion') else 0
        top=self.canvas.canvasy(0);target=top if self._target is None else self._target
        self._target=max(0,min(max(0,extent-self.canvas.winfo_height()),target+step*96))
        if self._job is None:self._animate()
        return 'break'

    def _animate(self):
        self._job=None
        if self._target is None:return
        top=self.canvas.canvasy(0);diff=self._target-top
        if abs(diff)<2:
            self.canvas.yview_scroll(round(diff),'units');self._target=None;return
        amount=int(diff*0.35) or (1 if diff>0 else -1)
        self.canvas.yview_scroll(amount,'units')
        if self.canvas.canvasy(0)==top:self._target=None;return
        self._job=self.after(15,self._animate)

    def destroy(self):
        self._stop_scroll();super().destroy()


def open_vehicle_detail(parent,root,user_dir,lang,record):
    # Reuse the established XML / link / custom icon / logistics APIs. This
    # separate detail window never shows the old tiny-row catalogue.
    from vehicle_catalog_v320 import CatalogWindow, LABELS, load_catalog
    from vehicle_details_v321 import load_details,load_links,icon_path
    from vehicle_artwork_v325 import display_card,lookup_details
    class Detail(CatalogWindow):
        def __init__(self):
            self.tk=tk;self.ttk=ttk;self.lang=lang if lang in LABELS else 'ru';self.ru=self.lang=='ru'
            self.asset_root=Path(root);self.user_dir=Path(user_dir);self.record=record
            self.records=load_catalog(root);self.rows={r['key']:r for r in self.records}
            self.game_details=load_details(user_dir);self.links=load_links(user_dir)
            self.bg=BG;self.panel=PANEL;self.fg=FG;self.gold=GOLD;self.muted=MUTED
            w=self.window=tk.Toplevel(parent);w.title('SnowRunner Helper • '+record['name']);w.geometry('800x590');w.minsize(650,570);w.configure(bg=BG)
            tk.Label(w,text=record['name'],bg=BG,fg=GOLD,font=('Segoe UI',22,'bold')).pack(anchor='w',padx=18,pady=(15,2))
            tk.Label(w,text=LABELS[self.lang][record['class']],bg=BG,fg=MUTED,font=('Segoe UI',12)).pack(anchor='w',padx=18,pady=(0,10))
            main=tk.Frame(w,bg=BG);main.pack(fill='both',expand=True,padx=18)
            self.picture=tk.Label(main,bg=BG,fg=MUTED,wraplength=176);self.picture.pack(side='left',anchor='n',padx=(0,18))
            path=display_card(root,user_dir,record);self.photo=None
            if path is not None:
                try:
                    with Image.open(path) as im:self.photo=ImageTk.PhotoImage(im.convert('RGBA'),master=w)
                except (OSError,ValueError):pass
            self.picture.config(image=self.photo if self.photo else '',text='' if self.photo else self.tr('Нет изображения','No image'))
            panel=tk.Frame(main,bg=PANEL);panel.pack(side='left',fill='both',expand=True)
            tk.Label(panel,text=self.tr('ХАРАКТЕРИСТИКИ','SPECIFICATIONS'),bg=PANEL,fg=GOLD,font=('Segoe UI',13,'bold')).pack(anchor='w',padx=14,pady=(12,8))
            self.value_labels={}
            fields=[('class','Класс','Class'),('price','Стоимость','Price'),('fuel','Топливный бак','Fuel tank'),('diff','Блокировка дифференциала','Differential lock'),('mass','Масса','Mass'),('id','Игровой ID','Game ID')]
            for key,ru,en in fields:
                line=tk.Frame(panel,bg=PANEL);line.pack(fill='x',padx=14)
                tk.Label(line,text=self.tr(ru,en),bg=PANEL,fg=MUTED,font=('Segoe UI',10),anchor='w').pack(side='left',pady=6)
                label=tk.Label(line,bg=PANEL,fg=FG,font=('Segoe UI',10,'bold'),anchor='e');label.pack(side='right',pady=6)
                self.value_labels[key]=label
                tk.Frame(panel,bg='#365664',height=1).pack(fill='x',padx=14)
            self.metadata=tk.Label(panel,bg=PANEL,fg=MUTED,font=('Segoe UI',9),wraplength=390,justify='left',anchor='w');self.metadata.pack(fill='x',padx=14,pady=(8,0))
            self.custom_label=tk.Label(panel,bg=PANEL,fg=MUTED,justify='left',anchor='w');self.custom_label.pack(fill='x',padx=14,pady=8)
            actions=tk.Frame(panel,bg=PANEL);actions.pack(side='bottom',fill='x',padx=12,pady=12)
            for i,(label,cmd) in enumerate([(self.tr('Связать ID','Link ID'),self.show_game_records),(self.tr('Своя иконка','Custom icon'),self.choose_icon),(self.tr('Сброс','Reset'),self.reset_icon)]):
                actions.columnconfigure(i,weight=1);tk.Button(actions,text=label,command=cmd,bg='#203747',fg=FG,relief='flat').grid(row=0,column=i,padx=2,sticky='ew',ipady=5)
            foot=tk.Frame(w,bg=BG);foot.pack(fill='x',padx=18,pady=12)
            from logistics_tools_v325 import open_tools
            tk.Button(foot,text=self.tr('Обновить из initial.pak','Refresh from initial.pak'),command=self.choose_pak,bg=GOLD,fg=BG,relief='flat').pack(side='left',ipady=4)
            tk.Button(foot,text=self.tr('Логистика','Logistics'),command=lambda:open_tools(self),bg=PANEL,fg=FG,relief='flat').pack(side='left',padx=8,ipady=4)
            tk.Button(foot,text=self.tr('Закрыть','Close'),command=w.destroy,bg=PANEL,fg=FG,relief='flat').pack(side='right',ipady=4)
            self.status=tk.Label(w,bg=BG,fg=MUTED,anchor='w');self.status.pack(fill='x',padx=18,pady=(0,8))
            self.selected()
        def current_card(self):return self.record
        def update_metadata(self,r):
            row,source=lookup_details(self.asset_root,r,self.game_details,self.links);row=row or {}
            unknown=self.tr('Нет данных','Unknown');price=row.get('price');fuel=row.get('fuel_l');diff=row.get('diff_lock')
            locks={'Always':self.tr('Постоянная','Always'),'Installed':self.tr('Установлена (XML)','Installed (XML)'),'Uninstalled':self.tr('Не установлена (XML)','Uninstalled (XML)'),'None':self.tr('Нет (XML)','None (XML)')}
            values={'class':LABELS[self.lang][r['class']], 'price':format(price,',').replace(',',' ')+' $' if price is not None else unknown,
                    'fuel':str(fuel)+self.tr(' л',' L') if fuel is not None else unknown,'diff':locks.get(diff,diff or unknown),
                    'mass':unknown,'id':row.get('id',unknown)}
            for key,value in values.items():self.value_labels[key].configure(text=value)
            messages={'local':self.tr('Источник: локальный XML игры.','Source: local game XML.'),'stale':self.tr('Источник: устаревший XML-кэш. Обнови PAK.','Source: stale XML cache. Refresh PAK.'),'reference':self.tr('Источник: XML-отчёт от 25.11.2026 (не текущая игра).','Source: XML report 25 Nov 2026 (not live).'),'unknown':self.tr('Игровой ID не подтверждён. Обнови PAK и свяжи ID.','Game ID unconfirmed. Refresh PAK and link ID.')}
            self.metadata.configure(text=messages[source])
        def selected(self,event=None):
            self.update_metadata(self.record)
            p=icon_path(self.user_dir,self.record['key'])
            self.custom_photo=None
            if p.is_file():
                try:
                    with Image.open(p) as im:
                        im=im.convert('RGBA');im.thumbnail((36,36),Image.Resampling.LANCZOS);self.custom_photo=ImageTk.PhotoImage(im,master=self.window)
                except (OSError,ValueError):pass
            self.custom_label.config(image=self.custom_photo if self.custom_photo else '',compound='left',text=self.tr('  Своя иконка для списков','  Custom list icon') if self.custom_photo else '')
    return Detail()


def mount_gallery(ui,root,user_dir):
    """Retain the widget across parent Canvas redraws; use the actual pixel area.
    Deleting the parent window item unmaps the child when leaving the garage.
    """
    gallery=getattr(ui,'_sr326_gallery',None)
    if gallery is None or not gallery.winfo_exists() or gallery.lang!=ui.lang:
        if gallery is not None and gallery.winfo_exists():gallery.destroy()
        gallery=ui._sr326_gallery=VehicleGallery(ui.canvas,root,user_dir,ui.lang)
    x1,y1=ui.p(222,292);x2,y2=ui.p(1271,700)
    ui.canvas.create_window(round(x1),round(y1),anchor='nw',width=max(1,round(x2-x1)),height=max(1,round(y2-y1)),window=gallery)
    return gallery


def preview():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--user-dir',default=str(Path.home()/'SnowRunnerCraftAssistant'));args=p.parse_args()
    root=tk.Tk();root.title('SnowRunner Helper • Каталог техники');root.geometry('1180x760');root.minsize(620,520);root.configure(bg=BG)
    tk.Label(root,text='ГАРАЖ  /  КАТАЛОГ ТЕХНИКИ',bg=BG,fg=GOLD,font=('Segoe UI',20,'bold')).pack(anchor='w',padx=15,pady=12)
    g=VehicleGallery(root,Path(__file__).resolve().parent,args.user_dir);g.pack(fill='both',expand=True,padx=15,pady=(0,12));root.mainloop()

if __name__=='__main__':preview()
