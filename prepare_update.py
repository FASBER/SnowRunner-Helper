"""Build a source overlay for the pinned 0.32.4 GitHub revision. No publication."""
from pathlib import Path
import argparse, ast, hashlib, json, zipfile, urllib.request
ROOT=Path(__file__).resolve().parent
BASE='ee161eb21b5736bf5d81b9dd57b623b49de23869'
OLD='0.32.4';NEW='0.32.5'
BLOBS={
'vehicle_catalog_v316.py':'bd44dd432230e092e66ca4f30ff4165d71218827',
'build_installer_windows.bat':'50c7219de5775a0d0fe80102a26989d5f4d99db3',
'setup_snowrunner.iss':'cd80a411140f8f782c11808ccc864a43d3720053',
'update_config.py':'edadf913457d24e3ae4670e7215b581521946c07',
'changelog_v316.json':'5d786e70dc374044e2c8cc7183d621ed3bd28b1d',
'VERSION.txt':'eb7713622c212eb3365e1b66b11d24d72fd84b09',
'README.md':'c6ab5a6026c5828097676c00257fca56f5a6857d',
'CHANGELOG.txt':'388592a40201cc16f0c6172fae75f4ed4c0c9015',
'version.json':'0d2ca9fa3caff738ad4a1361ffe0c1f46f48cf62'}
MAX_SOURCE=512000
NEWFILES=['logistics_tools_v325.py','tests/test_logistics_tools_v325.py','vehicle_catalog_v320.py','vehicle_artwork_v325.py','assets/vehicle_catalog_v320/catalog.json','assets/vehicle_catalog_v320/xml_reference.json','tests/test_vehicle_artwork_v325.py','README_v0325_RU.txt']+[f'assets/vehicle_catalog_v320/cards/card_{i:03}.png' for i in range(1,121)]
ANCHOR='    return None\n'

def git_blob_sha(data):return hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()

def fetch_sources(base_zip=None):
    result={}
    if base_zip:
        with zipfile.ZipFile(base_zip) as z:
            for name in BLOBS:
                matches=[i for i in z.infolist() if not i.is_dir() and (i.filename==name or (i.filename.count('/')==name.count('/')+1 and i.filename.endswith('/'+name)))]
                if len(matches)!=1 or matches[0].file_size>MAX_SOURCE:raise ValueError('Missing unique source '+name)
                result[name]=z.read(matches[0])
    else:
        for name in BLOBS:
            url=f'https://raw.githubusercontent.com/FASBER/SnowRunner-Helper/{BASE}/{name}'
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'SnowRunnerHelper-Update-Preparation'}),timeout=30) as r:result[name]=r.read(MAX_SOURCE+1)
    for name,raw in result.items():
        if len(raw)>MAX_SOURCE or git_blob_sha(raw)!=BLOBS[name]:raise ValueError('Base source hash mismatch: '+name)
    return result

def patch_fleet(text):
    anchor="    for path in candidates:\n        if path.is_file():\n            return path\n    return None\n"
    if text.count(anchor)!=1 or 'def evidence_image_path(vehicle_id,category,root, user_dir=None):' not in text:raise ValueError('Fleet source anchor mismatch')
    return text.replace(anchor,"    for path in candidates:\n        if path.is_file():\n            return path\n    if category in ('truck','scout'):\n        from vehicle_artwork_v325 import fleet_artwork\n        return fleet_artwork(vehicle_id,root,user_dir)\n    return None\n",1)

def build_patch(sources):
    changed={}
    if set(sources)!=set(BLOBS):raise ValueError('Incomplete base')
    for name,raw in sources.items():
        text=raw.decode('utf-8')
        if name=='vehicle_catalog_v316.py':text=patch_fleet(text)
        elif name=='version.json':
            d=json.loads(text)
            if d['version']!=OLD:raise ValueError('Unexpected base version')
            d['version']=NEW;text=json.dumps(d,ensure_ascii=False,indent=2)+'\n'
        elif name=='changelog_v316.json':
            d=json.loads(text);d.insert(0,{'version':NEW,'date':'2026-12-01','sections':{'Добавлено':['120 оригинальных карточек включены в ресурсы приложения; ручной импорт больше не обязателен','118 проверенных соответствий моделей игровым ID; иконки в личном гараже и локальном каталоге','Справочные данные из предоставленного XML-отчёта с обозначением даты источника','Предварительное сравнение 2–4 машин по цене, баку и блокировке; калькулятор рейсов для одинаковых грузов'],'Исправлено':['В каталоге отсутствовали встроенные изображения до локального импорта'],'Ограничения':['Две Ford не подтверждены XML-отчётом; полная масса и прочие отсутствующие значения не вычисляются']}});text=json.dumps(d,ensure_ascii=False,indent=2)+'\n'
        elif name=='CHANGELOG.txt':text=NEW+' — встроенные 120 карточек, 118 соответствий XML, изображения личной техники.\n\n'+text
        elif name=='README.md':text=text.replace(OLD,NEW,1).replace('\n\n','\n\nОбновление 0.32.5: встроенные карточки техники; см. `README_v0325_RU.txt`.\n\n',1)
        else:
            if OLD not in text:raise ValueError('Version marker missing: '+name)
            text=text.replace(OLD,NEW)
        if name.endswith('.py'):ast.parse(text)
        changed[name]=text.encode('utf-8')
    return changed

def write_unique_zip(out,changed):
    out=Path(out);out.parent.mkdir(parents=True,exist_ok=True)
    for i in range(1000):
        candidate=out if i==0 else out.with_name(out.stem+f'_{i:03d}'+out.suffix)
        try:stream=candidate.open('xb')
        except FileExistsError:continue
        try:
            with stream,zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as z:
                for name,data in changed.items():z.writestr(name,data)
            with zipfile.ZipFile(candidate) as z:
                if z.testzip() is not None or len(z.namelist())!=len(changed):raise ValueError('Archive verification failed')
        except BaseException:
            candidate.unlink(missing_ok=True);raise
        return candidate
    raise FileExistsError('Too many existing candidate ZIP files')

def main():
    a=argparse.ArgumentParser();a.add_argument('--base-zip');a.add_argument('--output',default=str(ROOT/'SnowRunner_Helper_v0.32.5_candidate_update.zip'));args=a.parse_args()
    changed=build_patch(fetch_sources(args.base_zip))
    from vehicle_catalog_v320 import load_catalog
    from vehicle_artwork_v325 import bundled_card,reference
    records=load_catalog(ROOT)
    if len(records)!=120 or not all(bundled_card(ROOT,r) for r in records) or len(reference(ROOT))!=118:raise ValueError('Bundled artwork or reference failed validation')
    for name in NEWFILES:changed[name]=(ROOT/name).read_bytes()
    print('Candidate:',write_unique_zip(args.output,changed))
if __name__=='__main__':main()
