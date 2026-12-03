"""Offline comparison and single-kind freight trip planning. No compatibility guesses."""
from __future__ import annotations
from math import ceil

def trip_plan(quantity, slots_per_unit, capacity):
    if any(type(x) is not int or x<=0 for x in (quantity,slots_per_unit,capacity)):
        raise ValueError('Positive integers required')
    if quantity>100000 or slots_per_unit>100 or capacity>100:
        raise ValueError('Value exceeds limits')
    units=capacity//slots_per_unit
    if not units:raise ValueError('Cargo does not fit')
    trips=(quantity+units-1)//units
    last=quantity-(trips-1)*units
    return {'trips':trips,'units_per_trip':units,'last_units':last,'last_free_slots':capacity-last*slots_per_unit,'total_slots':quantity*slots_per_unit}

def comparison(cards,root,local,links):
    from vehicle_artwork_v325 import lookup_details
    if not 2<=len(cards)<=4 or len({c['key'] for c in cards})!=len(cards):raise ValueError('Choose 2–4 distinct vehicles')
    result=[]
    for c in cards:
        r,source=lookup_details(root,c,local,links);r=r or {}
        result.append({'name':c['name'],'class':c['class'],'price':r.get('price'),'fuel_l':r.get('fuel_l'),'diff_lock':r.get('diff_lock'),'source':source})
    return result

def open_tools(view):
    import tkinter as tk
    from tkinter import ttk
    ru=view.ru
    tr=lambda a,b:a if ru else b
    win=tk.Toplevel(view.window);win.title(tr('SnowRunner Helper — логистика','SnowRunner Helper — logistics'));win.geometry('940x520');win.minsize(720,460)
    tabs=ttk.Notebook(win);tabs.pack(fill='both',expand=True,padx=10,pady=10)
    comp=ttk.Frame(tabs,padding=10);calc=ttk.Frame(tabs,padding=16)
    tabs.add(comp,text=tr('Сравнение техники','Compare vehicles'));tabs.add(calc,text=tr('Калькулятор рейсов','Trip calculator'))
    ttk.Label(comp,text=tr('Выбери 2–4 модели (Ctrl + щелчок).','Select 2–4 models (Ctrl + click).')).pack(anchor='w')
    body=ttk.Frame(comp);body.pack(fill='both',expand=True,pady=8)
    left=ttk.Frame(body);left.pack(side='left',fill='y')
    cards=sorted(view.records,key=lambda r:r['name'].casefold());lb=tk.Listbox(left,selectmode='extended',exportselection=False,width=32)
    sb=ttk.Scrollbar(left,command=lb.yview);lb.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');lb.pack(fill='y',expand=True)
    for r in cards:lb.insert('end',r['name'])
    result=tk.Text(body,width=62,wrap='word',state='disabled');result.pack(side='left',fill='both',expand=True,padx=(12,0))
    def compare():
        def fmt(v):return str(v) if v is not None else tr('нет данных','unknown')
        def money(v):return format(v,',').replace(',',' ')+' $' if v is not None else fmt(None)
        def lock(v):return {'Always':tr('Постоянная','Always'),'Installed':tr('Установлена','Installed'),'Uninstalled':tr('Не установлена','Uninstalled'),'None':tr('Нет','None')}.get(v,fmt(None))
        try:
            from vehicle_catalog_v320 import LABELS
            rows=comparison([cards[i] for i in lb.curselection()],view.asset_root,view.game_details,view.links)
            sources={'local':tr('локальный XML','local XML'),'stale':tr('устаревший кэш','stale cache'),'reference':tr('отчёт 25.11.2026','report 25 Nov 2026'),'unknown':tr('нет данных','unknown')}
            text='\n\n'.join(f"{r['name']}\n{tr('Класс','Class')}: {LABELS[view.lang][r['class']]}\n{tr('Цена','Price')}: {money(r['price'])} | {tr('Бак, л','Tank, L')}: {fmt(r['fuel_l'])}\n{tr('Блокировка','Diff lock')}: {lock(r['diff_lock'])}\n{tr('Источник','Source')}: {sources[r['source']]}" for r in rows)
        except ValueError:text=tr('Выбери от двух до четырёх разных машин.','Select two to four different vehicles.')
        result.configure(state='normal');result.delete('1.0','end');result.insert('1.0',text);result.configure(state='disabled')
    ttk.Button(comp,text=tr('Сравнить','Compare'),command=compare).pack(anchor='w')
    values=[]
    for label,default in [(tr('Количество единиц груза','Cargo units'),12),(tr('Слотов на единицу','Slots per unit'),2),(tr('Вместимость транспорта, слотов','Vehicle capacity, slots'),5)]:
        line=ttk.Frame(calc);line.pack(fill='x',pady=8);ttk.Label(line,text=label,width=37).pack(side='left');var=tk.StringVar(value=str(default));values.append(var);ttk.Entry(line,textvariable=var,width=12).pack(side='left')
    output=ttk.Label(calc,wraplength=650,justify='left');output.pack(anchor='w',pady=14)
    def recalc():
        try:
            r=trip_plan(*(int(v.get()) for v in values));text=tr('Рейсов','Trips')+f": {r['trips']}\n"+tr('Грузов за полный рейс','Units per full trip')+f": {r['units_per_trip']}\n"+tr('Свободных слотов в последнем рейсе','Free slots on last trip')+f": {r['last_free_slots']}"
        except ValueError:text=tr('Некорректные данные или груз не помещается.','Invalid input or cargo does not fit.')
        output.configure(text=text)
    ttk.Button(calc,text=tr('Рассчитать','Calculate'),command=recalc).pack(anchor='w')
    ttk.Label(calc,text=tr('Только одинаковые неделимые грузы. Совместимость оборудования не проверяется.','Identical indivisible cargo only. Equipment compatibility is not checked.'),wraplength=650).pack(anchor='w',pady=14);recalc()
    return win
