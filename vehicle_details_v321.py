"""Read-only explicit truck XML fields; no guesses about inheritance or total mass."""
from __future__ import annotations
import json, os, re, tempfile, zipfile, unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter

MAX_XML=2*1024*1024
MAX_TOTAL=1024*1024*1024  # aggregate uncompressed XML budget, not candidate count
MAX_CACHE=6*1024*1024
MAX_ENTRIES=250000
MAX_TRUCKS=5000  # confirmed model records only, NOT archive candidates
TYPES={'SCOUT','HEAVY','HEAVY_DUTY','HIGHWAY','OFFROAD','SPECIAL'}
ID=re.compile(r'[\w.\-]{2,120}')
KEY=re.compile(r'card_[0-9]{3}')


def atomic_json(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(data,ensure_ascii=False,indent=2).encode('utf-8')
    if len(raw)>MAX_CACHE:raise ValueError('Cache exceeds safety limit')
    fd,tmp=tempfile.mkstemp(prefix='.sr321-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def truck_path(name):
    p=name.replace('\\','/').split('/')
    low=[x.casefold() for x in p]
    if 'classes' not in low:return None
    i=low.index('classes')
    if len(p)<i+3 or low[i+1] not in ('trucks','truck') or not low[-1].endswith('.xml'):return None
    if any(x in ('addons','truck_addons','trailers','templates') for x in low[i+2:-1]):return None
    stem=p[-1][:-4]
    return stem if ID.fullmatch(stem) and not stem.startswith('_') else None


def uint(s):
    return int(s) if isinstance(s,str) and re.fullmatch(r'[0-9]{1,9}',s) else None


def single(node,tag):
    items=node.findall(tag)
    return items[0] if len(items)==1 else None


def explicit_record(raw,identifier,path):
    # SnowRunner may have sibling _templates/_parent tags before Truck.
    # Accept only explicitly present values in the Truck node; never resolve template inheritance heuristically.
    if len(raw)>MAX_XML:raise ValueError('XML too large')
    if raw.startswith((b'\xff\xfe',b'\xfe\xff')):s=raw.decode('utf-16')
    else:s=raw.decode('utf-8-sig')
    if re.search(r'<!\s*(?:DOCTYPE|ENTITY)',s,re.I):raise ValueError('Unsupported XML declaration')
    s=re.sub(r'^\s*<\?xml\s+[^?]*\?>','',s,count=1,flags=re.I)
    root=ET.fromstring('<SRWrapper>'+s+'</SRWrapper>')
    truck=single(root,'Truck')
    if truck is None:return None
    td=single(truck,'TruckData');gd=single(truck,'GameData')
    ui=single(gd,'UiDesc') if gd is not None else None
    typ=td.get('TruckType') if td is not None else None
    name=ui.get('UiName','') if ui is not None else ''
    if len(name)>240:name=''
    # A Truck without explicit name/type may be a parent/template; do not treat as a confirmed model.
    if not name or typ not in TYPES:return None
    from vehicle_specs_v330 import read_truck_fields
    return {**read_truck_fields(truck,td),'id':identifier,'path':path,'ui_name':name,'truck_type':typ,
            'fuel_l':uint(td.get('FuelCapacity')),'price':uint(gd.get('Price')) if gd is not None else None,
            'diff_lock':td.get('DiffLockType') if td.get('DiffLockType') in ('Always','Installed','Uninstalled','None') else None}


def signature(path):
    p=Path(path).resolve();s=p.stat();return {'path':str(p),'size':s.st_size,'mtime_ns':s.st_mtime_ns}


def scan_trucks(path):
    before=signature(path);records=[];skipped=0;bad=0;total=0;seen=0
    errors=[];ford_candidates=[]
    def diagnostic(info,ident,status,reason):
        entry={'id':ident,'path':info.filename[:500],'status':status,'reason':reason[:240]}
        if status=='error' and len(errors)<200:errors.append(entry)
        if ident.casefold().startswith('ford') and len(ford_candidates)<200:ford_candidates.append(entry)
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)>MAX_ENTRIES:raise ValueError('Too many archive entries')
        names=Counter(i.filename for i in infos)
        for info in infos:
            ident=truck_path(info.filename)
            if info.is_dir() or ident is None:continue
            seen+=1
            if names[info.filename]!=1 or info.file_size>MAX_XML:
                bad+=1;diagnostic(info,ident,'error','duplicate archive path' if names[info.filename]!=1 else 'XML exceeds size limit');continue
            # Many legitimate game archives contain thousands of subsidiary XMLs.
            # Bound actual decompression work, not the number of candidate paths.
            total+=info.file_size
            if total>MAX_TOTAL:raise ValueError('Truck XML data exceeds safety limit (1 GiB); previous cache unchanged')
            try:
                with z.open(info) as stream:
                    raw=stream.read(MAX_XML+1)
                if len(raw)!=info.file_size or len(raw)>MAX_XML:
                    bad+=1;diagnostic(info,ident,'error','XML length mismatch');continue
                r=explicit_record(raw,ident,info.filename)
            except (ValueError,UnicodeError,ET.ParseError,RuntimeError,zipfile.BadZipFile,NotImplementedError) as exc:
                bad+=1
                reason=type(exc).__name__
                if isinstance(exc,ET.ParseError):reason+=f' at {exc.position}'
                diagnostic(info,ident,'error',reason);continue
            if r is None:
                skipped+=1;diagnostic(info,ident,'skipped','No explicit Truck/TruckData/UiName/known class')
            else:
                diagnostic(info,ident,'recognized','Explicit model fields')
                records.append(r)
                if len(records)>MAX_TRUCKS:
                    raise ValueError('Too many confirmed truck XML records; previous cache unchanged')
    if signature(path)!=before:raise ValueError('Game archive changed while reading')
    duplicates=Counter(r['id'].casefold() for r in records)
    conflicts=[r['id'] for r in records if duplicates[r['id'].casefold()]>1]
    records=[r for r in records if duplicates[r['id'].casefold()]==1]
    from vehicle_specs_v330 import enrich_archive
    components=enrich_archive(path,records)
    if signature(path)!=before:raise ValueError('Game archive changed while reading components')
    return {**({'components':components} if components else {}),'schema':1,'archive':before,'records':sorted(records,key=lambda r:r['id'].casefold()),'skipped':skipped,'bad':bad,'conflicts':sorted(set(conflicts)),'candidates':seen,'errors':errors,'ford_candidates':ford_candidates}


def cache_path(user_dir):return Path(user_dir)/'vehicle_catalog_v320'/'game_details_v321.json'
def map_path(user_dir):return Path(user_dir)/'vehicle_catalog_v320'/'game_links_v321.json'


def read_json(path):
    try:
        if path.stat().st_size>MAX_CACHE:return {}
        data=json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError,UnicodeError):return {}


def load_details(user_dir):
    d=read_json(cache_path(user_dir));rows=d.get('records')
    if d.get('schema')!=1 or not isinstance(rows,list) or len(rows)>MAX_TRUCKS:return {}
    out={}
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not ID.fullmatch(r['id']) or r.get('truck_type') not in TYPES or not isinstance(r.get('path'),str) or not isinstance(r.get('ui_name'),str):continue
        if r['id'] in out:return {}
        for k in ('fuel_l','price'):
            if type(r.get(k)) is not int or not 0<=r[k]<=999999999:r[k]=None
        out[r['id']]=r
    d['records']=list(out.values());return d


def stale(details):
    a=details.get('archive')
    if not isinstance(a,dict):return True
    try:return signature(a['path'])!=a
    except (OSError,TypeError,KeyError,ValueError):return True


def load_links(user_dir):
    d=read_json(map_path(user_dir));rows=d.get('links')
    if d.get('schema')!=1 or not isinstance(rows,dict):return {}
    return {k:v for k,v in rows.items() if isinstance(k,str) and KEY.fullmatch(k) and isinstance(v,dict) and isinstance(v.get('id'),str) and ID.fullmatch(v['id']) and isinstance(v.get('ui_name'),str) and isinstance(v.get('path'),str)}


def save_link(user_dir,key,record):
    if not KEY.fullmatch(key):raise ValueError('Invalid card key')
    links=load_links(user_dir)
    if record is None:links.pop(key,None)
    else:
        if any(k!=key and v['id'].casefold()==record['id'].casefold() for k,v in links.items()):raise ValueError('Этот игровой ID уже связан с другой карточкой / ID already linked')
        links[key]={k:record[k] for k in ('id','ui_name','path')}
    atomic_json(map_path(user_dir),{'schema':1,'links':links})


def normalize_model(s):
    return ''.join(ch for ch in unicodedata.normalize('NFKC',s).casefold().replace('ё','е') if ch.isalnum())

# Reviewed name variants from the 120 original cards and the supplied game XML report.
# Require all three identity fields and the expected original card label; no fuzzy matching.
REVIEWED_ALIASES = {'card_001': ('Кировец К-700', 'heavy', 'kirovets_k700', 'UI_VEHICLE_KIROVETS_K700_NAME'), 'card_002': ('Кировец К-7М', 'heavy', 'kirovets_k7m', 'UI_VEHICLE_KIROVETS_K7M_NAME'), 'card_013': ('Azov 67096 Atom', 'heavy', 'azov_670963n', 'UI_VEHICLE_AZOV_67096_NAME'), 'card_017': ('Caterpillar 745C', 'heavy', 'cat_745c', 'UI_VEHICLE_CAT_745C_NAME'), 'card_018': ('Caterpillar 770G', 'heavy', 'cat_770g', 'UI_VEHICLE_CAT_770G_NAME'), 'card_019': ('Caterpillar CT680', 'heavy_duty', 'cat_ct680', 'UI_VEHICLE_CAT_CT680_NAME'), 'card_020': ('Caterpillar CT681', 'heavy_duty', 'cat_ct681', 'UI_VEHICLE_CAT_CT681_NAME'), 'card_021': ('Caterpillar TH357', 'scout', 'cat_th357', 'UI_VEHICLE_CAT_TH357_NAME'), 'card_022': ('Chevrolet Apache', 'scout', 'chevy_apache', 'UI_VEHICLE_CHEVY_APACHE_NAME'), 'card_041': ('GMC Brigadier 8000', 'heavy_duty', 'gmc_8000', 'UI_VEHICLE_GMC_8000_NAME'), 'card_042': ('GMC MH9500', 'highway', 'gmc_9500', 'UI_VEHICLE_GMC_9500_NAME'), 'card_064': ('KRS 58 Бандит', 'offroad', 'krs_58_bandit', 'UI_VEHICLE_KRS_58_BANDIT_NAME'), 'card_071': ('Mercedes Mamute', 'offroad', 'mercedes_mamute_1519', 'UI_VEHICLE_MERCEDES_MAMUTE_1519_NAME'), 'card_072': ('Mercedes-Benz Actros 3332', 'offroad', 'mercedes_benz_actros_6x6', 'UI_VEHICLE_MERCEDES_ACTROS_NAME'), 'card_075': ('Mercer R230', 'offroad', 'mercer_6x6r_230', 'UI_VEHICLE_MERCER_6X6_R230_NAME'), 'card_076': ('MTB 8106 (Rock Grinder)', 'scout', 'mtb_8106', 'UI_VEHICLE_MTB_8106_NAME'), 'card_079': ('Pacific P12', 'heavy', 'pacific_p12w', 'UI_VEHICLE_PACIFIC_P12W_NAME'), 'card_081': ('Pacific P512 PF', 'heavy', 'pacific_p512', 'UI_VEHICLE_PACIFIC_P512_NAME'), 'card_083': ('PLAD 440 BUDDY', 'offroad', 'plad_440', 'UI_VEHICLE_PLAD_440_NAME'), 'card_088': ('Scout 800', 'scout', 'international_scout_800', 'UI_VEHICLE_INTERNATIONAL_SCOUT_800_NAME'), 'card_089': ('Sleiter ST 816 Elephant', 'heavy', 'sleiter_mfk816', 'UI_VEHICLE_SLEITER_MFK816_NAME'), 'card_108': ('Western Star 47X NF 1424', 'heavy', 'western_star_nf1424', 'UI_VEHICLE_WESTERN_STAR_NF1424_NAME'), 'card_109': ('Western Star 47X NF 1430', 'heavy', 'western_star_nf1430', 'UI_VEHICLE_WESTERN_STAR_NF1430_NAME'), 'card_112': ('Western Star 6900 TwinSteer', 'heavy', 'ws_6900xd_twin', 'UI_VEHICLE_WS_6900XD_TWIN_NAME'), 'card_114': ('White Western Star 4964', 'heavy_duty', 'ws_4964_white', 'UI_VEHICLE_WS_4964_WHITE_NAME'), 'card_120': ('ZiKZ 612H', 'heavy', 'zikz_612h_mastodont', 'UI_VEHICLE_ZIKZ_612H_MASTODONT_NAME')}


def propose_links(cards, game_records, existing):
    """Only one-to-one exact names or reviewed aliases, in the same class, for review."""
    used={r['id'].casefold() for r in existing.values()}
    game_index={}
    by_id={}
    for r in game_records:
        if r['id'].casefold() in used:continue
        by_id.setdefault(r['id'].casefold(),[]).append(r)
        names={normalize_model(r['id']),normalize_model(re.sub(r'^UI_VEHICLE_|_NAME$','',r['ui_name'],flags=re.I))}
        for name in names:
            if name:game_index.setdefault((r['truck_type'].casefold(),name),[]).append(r)
    proposals=[]
    for card in cards:
        if card['key'] in existing:continue
        candidates=game_index.get((card['class'],normalize_model(card['name'])),[])
        candidates=list(candidates)
        alias=REVIEWED_ALIASES.get(card['key'])
        if alias and (card['name'],card['class'])==alias[:2]:
            matches=by_id.get(alias[2].casefold(),[])
            if len(matches)==1:
                match=matches[0]
                if match['ui_name'].casefold()==alias[3].casefold() and match['truck_type'].casefold()==card['class'] and match not in candidates:
                    candidates.append(match)
        if len(candidates)==1 and len(by_id.get(candidates[0]['id'].casefold(),[]))==1:
            proposals.append((card,candidates[0]))
    counts=Counter(r['id'].casefold() for _,r in proposals)
    return [(card,r) for card,r in proposals if counts[r['id'].casefold()]==1]

def save_proposals(user_dir,proposals):
    links=load_links(user_dir);used={r['id'].casefold() for r in links.values()}
    for card,r in proposals:
        if not KEY.fullmatch(card['key']) or card['key'] in links or r['id'].casefold() in used:raise ValueError('Links changed; review again')
        if r['truck_type'].casefold()!=card['class']:raise ValueError('Class mismatch')
        links[card['key']]={k:r[k] for k in ('id','ui_name','path')};used.add(r['id'].casefold())
    atomic_json(map_path(user_dir),{'schema':1,'links':links})


def linked_record(details,links,key):
    link=links.get(key)
    if link is None:return None
    return next((r for r in details.get('records',[]) if all(r.get(k)==link.get(k) for k in ('id','ui_name','path'))),None)


def icon_path(user_dir,key):
    if not KEY.fullmatch(key):raise ValueError('Invalid card key')
    return Path(user_dir)/'vehicle_catalog_v320'/'custom_icons'/(key+'.png')


def import_icon(user_dir,key,source):
    from PIL import Image
    from io import BytesIO
    p=Path(source)
    if p.stat().st_size>20*1024*1024:raise ValueError('Image too large (20 MB max)')
    dest=icon_path(user_dir,key);dest.parent.mkdir(parents=True,exist_ok=True)
    with Image.open(p) as im:
        if im.format not in ('PNG','JPEG','WEBP') or im.width>4096 or im.height>4096:raise ValueError('PNG/JPEG/WebP up to 4096 px required')
        im=im.convert('RGBA');im.thumbnail((1024,1024),Image.Resampling.LANCZOS);b=BytesIO();im.save(b,format='PNG');raw=b.getvalue()
    fd,tmp=tempfile.mkstemp(prefix='.icon-',dir=dest.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw)
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return dest
