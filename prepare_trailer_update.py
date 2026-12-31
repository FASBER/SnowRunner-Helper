"""Build a small update ZIP from the existing 0.33.0 project, no writes to it."""
import argparse, hashlib, json, zipfile, ast
from pathlib import Path
BASE='0.33.0'; VERSION='0.33.2'
HERE=Path(__file__).resolve().parent
HASHES={'expedition_upgrade_v316.py':'e1aa1ac93d44e87437eb9bac09c90178d9c56aa0','version.json':None,'setup_snowrunner.iss':'0542486be1fb7f0888ed99b024408035cea01adc','build_installer_windows.bat':'50ebb3ce6b56802c069c2ade133a99bd65226ca5','update_config.py':'c3a76fe2431c211b11f18d12fb554fb50dd272c7','changelog_v316.json':'ad89527f3c4e1cb26302c4cd9a06f74050794b60','README.md':'2aa42f19f172c5902425535047b1a8c303589eb4','CHANGELOG.txt':'41219954ffe9d3f5236118966933fc2d5ee6ce01'}

def git_blob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

def patch_garage(s):
    start=s.index('        else:\n            offset=max(0,min(getattr(self,\'_v316_garage_offset\',0),max(0,len(fleet)-7)))',s.index('def _draw_extra('))
    end=s.index('\n    else:\n        catalog=read_cached_catalog(USER_DIR)',start)
    s=s[:start]+'''        else:
            from garage_gallery_v331 import mount_source_gallery
            mount_source_gallery(self,ROOT,USER_DIR,'mine',fleet)
'''.rstrip()+s[end:]
    anchor='        catalog=read_cached_catalog(USER_DIR)'
    assert s.count(anchor)==1
    s=s.replace(anchor,'''        from garage_gallery_v331 import mount_source_gallery, local_gallery_entries
        catalog=local_gallery_entries(USER_DIR,read_cached_catalog(USER_DIR))''')
    start=s.index('        else:\n            offset=max(0,min(getattr(self,\'_v316_garage_offset\',0),max(0,len(catalog)-7)))',s.index('def _draw_extra('))
    end=s.index('\n        self.button(914,659,1258,696,',start)
    s=s[:start]+'''        else:
            mount_source_gallery(self,ROOT,USER_DIR,'catalog',catalog)'''+s[end:]
    anchor="        self.button(914,659,1258,696,"
    if s.count(anchor)!=1:raise ValueError('Unexpected garage footer')
    s=s.replace(anchor,"        from trailer_catalog_v332 import open_trailers\n        self.button(230,659,560,696,'ПРИЦЕПЫ И ПОЛУПРИЦЕПЫ' if ru else 'TRAILERS',\n                    lambda:open_trailers(self.root,USER_DIR,self.lang),small=True)\n"+anchor,1)
    return s


def build(root,output):
    root=Path(root);changed={}
    if json.loads((root/'version.json').read_text(encoding='utf-8-sig'))['version']!=BASE:raise ValueError('Expected source version '+BASE)
    for name,digest in HASHES.items():
        raw=(root/name).read_bytes();norm=raw.replace(b'\r\n',b'\n')
        if digest and digest not in (git_blob(raw),git_blob(norm)):
            raise ValueError(f'Source differs from checked GitHub commit: {name}. Download clean v0.33.0 sources.')
        s=norm.decode('utf-8')
        if name=='expedition_upgrade_v316.py':s=patch_garage(s)
        elif name=='changelog_v316.json':
            notes=json.loads(s);assert notes[0]['version']==BASE
            notes.insert(0,{'version':'0.33.1','date':'2026-12-05','sections':{'Добавлено':['Единая галерея оригинальных карточек во вкладках Моя техника и Каталог техники','Группировка техники из сохранения с количеством и подтверждёнными местоположениями'],'Исправлено':['Сопоставление изображений только по однозначным игровым ID; неизвестные модели не подменяются'],'Ограничения':['Непроверенные XML-поля остаются неизвестными; проверка Windows обязательна']}})
            notes.insert(0,{'version':VERSION,'date':'2026-12-05','sections':{'Добавлено':['Отдельный каталог прицепов и полуприцепов: чтение явных XML-полей, поиск, фильтры, локализация, экспорт отчёта'],'Исправлено':['Включена доработка гаража 0.33.1'],'Ограничения':['Наследование, полная масса, изображения и полная совместимость пока не реализованы. Проверка на реальной игре и Windows обязательна']}})
            s=json.dumps(notes,ensure_ascii=False,indent=2)+'\n'
        elif name=='CHANGELOG.txt':s='0.33.2 — первичный каталог прицепов и полуприцепов из XML.\n0.33.1 — единая галерея техники, группировка экземпляров, точные ID. Проверка Windows необходима.\n'+s
        elif name=='README.md':s=s.replace('текущие исходники v'+BASE,'текущие исходники v'+VERSION,1)
        else:
            if BASE not in s:raise ValueError('Missing expected version: '+name)
            s=s.replace(BASE,VERSION)
        if name.endswith('.py'):ast.parse(s)
        changed[name]=s.encode('utf-8')
    if (root/'VERSION.txt').read_text().strip()!=BASE:raise ValueError('VERSION.txt mismatch')
    changed['VERSION.txt']=(VERSION+'\n').encode()
    for name in ('garage_gallery_v331.py','tests/test_garage_gallery_v331.py','trailer_catalog_v332.py','tests/test_trailer_catalog_v332.py'):
        raw=(HERE/name).read_bytes();ast.parse(raw.decode());changed[name]=raw
    output=Path(output);out=output;n=2
    while out.exists():out=output.with_name(output.stem+'_'+str(n)+output.suffix);n+=1
    with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED) as z:
        for name,raw in changed.items():z.writestr(name,raw)
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        assert json.loads(z.read('version.json'))['version']==json.loads(z.read('changelog_v316.json'))[0]['version']==VERSION
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('project',nargs='?');a=p.parse_args()
    project=a.project
    if not project:
        import tkinter as tk
        from tkinter import filedialog
        r=tk.Tk();r.withdraw();project=filedialog.askdirectory(title='Choose SnowRunner Helper v0.33.0 source directory');r.destroy()
    if not project:raise SystemExit('Cancelled')
    print('Created:',build(project,HERE/'SnowRunner_Helper_v0.33.2_Cumulative_Update.zip'))
