"""Explicit vehicle component references and localized data, read-only.
No template expansion, ambiguous class resolution or inferred total mass.
"""
import re, zipfile
from collections import Counter, defaultdict
import xml.etree.ElementTree as ET

KINDS={'engines':('EngineSocket','EngineVariants','Engine'), 'gearboxes':('GearboxSocket','GearboxVariants','Gearbox'), 'suspensions':('SuspensionSocket','SuspensionSetVariants','SuspensionSet'), 'winches':('WinchUpgradeSocket','WinchVariants','Winch'), 'wheels':(None,'TruckWheels','TruckTire')}
ID=re.compile(r'[\w.\-]{2,120}')
MAX_FILE=2*1024*1024
MAX_STR=16*1024*1024
MAX_TOTAL=128*1024*1024
FIELDS={'Torque':('Крутящий момент (XML)','Torque (XML)'), 'FuelConsumption':('Расход (коэффициент XML)','Consumption (XML coefficient)'), 'DamageCapacity':('Прочность','Durability'), 'AWDConsumptionModifier':('Множитель расхода AWD','AWD consumption modifier'), 'Length':('Длина','Length'), 'StrengthMult':('Множитель тяги','Strength multiplier'), 'IsEngineIgnitionRequired':('Требуется работающий двигатель','Engine required'), 'SuspensionHeight':('Высота подвески','Suspension height'), 'BodyFriction':('Сцепление с грунтом','Ground friction'), 'BodyFrictionAsphalt':('Сцепление с асфальтом','Asphalt friction'), 'SubstanceFriction':('Сцепление в грязи','Mud friction'), 'Scale':('Масштаб колеса','Wheel scale'), 'UnlockByRank':('Уровень открытия','Unlock rank'), 'UnlockByExploration':('Нужно найти улучшение','Exploration unlock'), 'AddonUnlockByObjective':('Открывается заданием','Objective unlock'), 'AngVel':('Угловая скорость (XML)','Angular velocity (XML)')}
LABELS={'engines':('Двигатели','Engines'),'gearboxes':('Коробки передач','Gearboxes'),'suspensions':('Подвески','Suspensions'),'wheels':('Шины','Tires'),'winches':('Лебёдки','Winches')}

def clean_id(s):return s if isinstance(s,str) and ID.fullmatch(s) else None

def xml_root(raw):
    s=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
    if re.search(r'<!\s*(?:DOCTYPE|ENTITY)',s,re.I):raise ValueError('Unsafe XML declaration')
    s=re.sub(r'^\s*<\?xml\s+[^?]*\?>','',s,count=1,flags=re.I)
    return ET.fromstring('<SRWrapper>'+s+'</SRWrapper>')

def read_truck_fields(truck,td):
    out={};refs={}
    for kind,(tag,_,_) in KINDS.items():
        if tag:
            nodes=td.findall(tag)
            if len(nodes)==1 and clean_id(nodes[0].get('Type')):
                refs[kind]=[{'type':nodes[0].get('Type'),'default':clean_id(nodes[0].get('Default'))}]
    wheels=td.findall('Wheels'); wheel_refs=[]
    if len(wheels)==1:
        w=wheels[0];t=clean_id(w.get('DefaultWheelType'))
        if t:wheel_refs.append({'type':t,'default':clean_id(w.get('DefaultTire')),'stock':True})
        modes=[x.get('Torque','unknown').lower() for x in w.findall('Wheel')]
        if modes:out['wheel_drive']=[m if m in ('default','full','connectable','none') else 'unknown' for m in modes[:64]]
    for w in td.findall('CompatibleWheels')[:128]:
        if clean_id(w.get('Type')):wheel_refs.append({'type':w.get('Type'),'scale':w.get('Scale','')[:40]})
    if wheel_refs:refs['wheels']=wheel_refs
    if refs:out['component_refs']=refs
    gd=truck.find('GameData')
    if gd is not None:
        for k in ('UnlockByRank','UnlockByExploration'):
            if k in gd.attrib:out[k]=gd.get(k)[:40]
    return out

def variant_rows(raw,kind):
    _,parent,tag=KINDS[kind];root=xml_root(raw);groups=root.findall(parent)
    if len(groups)!=1:return []
    group=groups[0];nodes=group.findall(tag) if kind!='wheels' else group.findall('TruckTires/TruckTire')+group.findall('TruckTire')
    names=Counter(n.get('Name') for n in nodes);out=[]
    for n in nodes[:512]:
        name=clean_id(n.get('Name'))
        if not name or names[name]!=1:continue
        gd=n.find('GameData');ui=gd.find('UiDesc') if gd is not None else None
        attrs={k:v[:80] for k,v in n.attrib.items() if k in FIELDS}
        if gd is not None:attrs.update({k:v[:80] for k,v in gd.attrib.items() if k in FIELDS})
        # friction may be nested below TruckTire; only uniquely specified values
        for k in ('BodyFriction','BodyFrictionAsphalt','SubstanceFriction'):
            vals=[x.get(k) for x in n.iter() if k in x.attrib]
            if len(vals)==1:attrs[k]=vals[0][:80]
        price=gd.get('Price') if gd is not None else None
        out.append({'id':name,'ui_name':ui.get('UiName','')[:240] if ui is not None else '', 'price':int(price) if price and re.fullmatch(r'[0-9]{1,9}',price) else None,'fields':attrs})
    return out

def parse_strings(raw):
    s=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-16-le');out={};conflicts=set()
    for line in s.splitlines():
        m=re.fullmatch(r'\s*(\w{1,240})\s+"([^"\r\n]{1,240})"\s*',line)
        if m:
            key,val=m.groups()
            if key in out and out[key]!=val:conflicts.add(key)
            out[key]=val
    return {k:v for k,v in out.items() if k not in conflicts}

def enrich_archive(path,records):
    wanted={(kind,ref['type'].casefold()) for r in records for kind,refs in r.get('component_refs',{}).items() for ref in refs}
    found=defaultdict(list);strings=defaultdict(list);total=0;bad=0;groups={};translations={}
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            parts=info.filename.replace('\\','/').casefold().split('/')
            if parts[-1] in ('strings_russian.str','strings_english.str') and '[strings]' in parts:
                strings['ru' if parts[-1]=='strings_russian.str' else 'en'].append(info)
            if 'classes' in parts and parts[-1].endswith('.xml'):
                i=parts.index('classes')
                if len(parts)>i+2:
                    key=(parts[i+1],parts[-1][:-4])
                    if key in wanted:found[key].append(info)
        def read(info,limit):
            nonlocal total
            if info.file_size>limit:raise ValueError('Component file exceeds limit')
            total+=info.file_size
            if total>MAX_TOTAL:raise ValueError('Component import exceeds budget')
            with z.open(info) as f:raw=f.read(limit+1)
            if len(raw)!=info.file_size:raise ValueError('Size mismatch')
            return raw
        for key,infos in found.items():
            if len(infos)!=1:bad+=1;continue
            try:
                info=infos[0];groups[key]={'path':info.filename,'variants':variant_rows(read(info,MAX_FILE),key[0])}
            except (ValueError,UnicodeError,ET.ParseError,RuntimeError,zipfile.BadZipFile,NotImplementedError):bad+=1
        for lang,infos in strings.items():
            if len(infos)!=1:continue
            try:translations[lang]=parse_strings(read(infos[0],MAX_STR))
            except (ValueError,UnicodeError,RuntimeError,zipfile.BadZipFile,NotImplementedError):bad+=1
    def names(ui):return {lang:d[ui] for lang,d in translations.items() if ui in d}
    # Store class data once, not once per vehicle. Attach compact localized names to rows.
    for r in records:
        n=names(r['ui_name'])
        if n:r['localized_names']=n
    index={}
    for (kind,key),group in groups.items():
        for v in group['variants']:
            n=names(v['ui_name'])
            if n:v['localized_names']=n
        index.setdefault(kind,{})[key]=group
    return {'groups':index,'unresolved':len(wanted-groups.keys()),'bad':bad} if wanted or translations else None

def component_rows(details,row,kind):
    if not isinstance(row,dict):return []
    refs=row.get('component_refs',{}).get(kind,[]);groups=details.get('components',{}).get('groups',{}).get(kind,{})
    result=[]
    for ref in refs:
        g=groups.get(ref['type'].casefold(),{});variants=g.get('variants',[])
        if not variants:result.append((ref,None,g.get('path','')))
        else:result.extend((ref,v,g.get('path','')) for v in variants)
    return result

def localized(row,lang,fallback):return row.get('localized_names',{}).get(lang) or fallback

def drive_label(row,lang):
    modes=row.get('wheel_drive',[]);ru=lang=='ru'
    if not modes:return 'Нет данных' if ru else 'Unknown'
    terms={'default':('ведущее','driven'), 'full':('ведущее при AWD','driven when AWD on'), 'connectable':('через модуль AWD','via AWD addon'), 'none':('неведущее','not driven'), 'unknown':('не указано','unspecified')}
    return '; '.join(f'{terms.get(m,terms["unknown"])[0 if ru else 1]} ×{n}' for m,n in Counter(modes).items())

def open_specs(view):
    import tkinter as tk
    from tkinter import ttk
    from vehicle_artwork_v325 import lookup_details
    card=view.current_card();row,source=lookup_details(view.asset_root,card,view.game_details,view.links);row=row or {};ru=view.lang=='ru';tr=view.tr
    w=tk.Toplevel(view.window);w.title(tr('Улучшения • ','Upgrades • ')+localized(row,view.lang,card['name']));w.geometry('940x590');w.minsize(630,430);w.configure(bg=view.bg)
    tk.Label(w,text=localized(row,view.lang,card['name']),bg=view.bg,fg=view.gold,font=('Segoe UI',18,'bold')).pack(anchor='w',padx=14,pady=8)
    tk.Label(w,text=tr('Привод (явные параметры колёс): ','Drive (explicit wheel settings): ')+drive_label(row,view.lang),bg=view.bg,fg=view.fg,wraplength=850,justify='left').pack(anchor='w',padx=14)
    msg=tr('Источник: локальный XML. Унаследованные значения не раскрыты.','Source: local XML. Inherited values are not resolved.') if source=='local' else tr('Обнови initial.pak для актуальных характеристик.','Refresh initial.pak for current specifications.')
    tk.Label(w,text=msg,bg=view.bg,fg=view.muted,wraplength=850).pack(anchor='w',padx=14,pady=5)
    tabs=ttk.Notebook(w);tabs.pack(fill='both',expand=True,padx=12,pady=8)
    for kind,labels in LABELS.items():
        f=ttk.Frame(tabs);tabs.add(f,text=labels[0 if ru else 1]);body=tk.Text(f,wrap='word',bg=view.panel,fg=view.fg,font=('Segoe UI',11),padx=12,pady=10);sc=ttk.Scrollbar(f,command=body.yview);body.configure(yscrollcommand=sc.set);sc.pack(side='right',fill='y');body.pack(fill='both',expand=True)
        entries=component_rows(view.game_details,row,kind) if source in ('local','stale') else []
        if source=='stale':body.insert('end',tr('Устаревший кэш — обнови PAK.','Stale cache — refresh PAK.')+'\n\n')
        if not entries:body.insert('end',tr('Нет подтверждённых данных. Обнови initial.pak.','No confirmed data. Refresh initial.pak.'))
        for ref,v,path in entries:
            if v is None:
                body.insert('end',ref['type']+' — '+tr('XML класса не найден или неоднозначен','Class XML missing or ambiguous')+'\n');continue
            name=localized(v,view.lang,v['ui_name'] or v['id']);default=v['id']==ref.get('default');body.insert('end',name+(' • '+tr('штатное','default') if default else '')+'\n')
            body.insert('end',v['id']+' | '+ref['type']+'\n')
            if ref.get('scale'):body.insert('end',tr('Масштаб колеса: ','Wheel scale: ')+ref['scale']+'\n')
            if v['price'] is not None:body.insert('end',tr('Стоимость: ','Price: ')+format(v['price'],',').replace(',',' ')+' $\n')
            for k,val in v['fields'].items():body.insert('end',FIELDS[k][0 if ru else 1]+': '+({'true':tr('Да','Yes'),'false':tr('Нет','No')}.get(val.lower(),val))+'\n')
            body.insert('end',tr('XML: ','XML: ')+path+'\n\n')
        body.configure(state='disabled')
    return w
