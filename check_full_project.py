"""Optional local full-source test runner; does not install or publish anything."""
from __future__ import annotations
import argparse, os, shutil, subprocess, sys, tempfile, urllib.request, zipfile
from pathlib import Path, PurePosixPath
import prepare_update as p
LIMIT=100*1024*1024

def obtain(dest):
    url=f'https://codeload.github.com/FASBER/SnowRunner-Helper/zip/{p.BASE}'
    req=urllib.request.Request(url,headers={'User-Agent':'SnowRunnerHelper-LocalChecks'})
    total=0
    with urllib.request.urlopen(req,timeout=60) as r,dest.open('wb') as f:
        while True:
            block=r.read(1024*1024)
            if not block:break
            total+=len(block)
            if total>LIMIT:raise ValueError('Archive too large')
            f.write(block)

def extract_checked(src,target):
    with zipfile.ZipFile(src) as z:
        infos=z.infolist()
        if len(infos)>5000 or sum(i.file_size for i in infos)>300*1024*1024:raise ValueError('Unexpected archive size')
        names=[i.filename for i in infos if not i.is_dir()]
        if len(names)!=len(set(names)):raise ValueError('Duplicate archive entry')
        prefix=names[0].split('/')[0] if names and not any(n=='app.py' for n in names) else None
        for i in infos:
            if i.is_dir():continue
            raw=i.filename
            if '\\' in raw or ':' in raw or raw.startswith('/') or (i.external_attr>>16)&0o170000==0o120000:raise ValueError('Invalid archive path')
            parts=PurePosixPath(raw).parts
            if prefix:
                if parts[0]!=prefix:raise ValueError('Mixed archive roots')
                parts=parts[1:]
            if not parts or any(x in ('.','..') for x in parts):raise ValueError('Invalid relative path')
            out=target.joinpath(*parts);out.parent.mkdir(parents=True,exist_ok=True)
            with z.open(i) as r,out.open('xb') as w:shutil.copyfileobj(r,w)

def main():
    a=argparse.ArgumentParser();a.add_argument('--base-zip');args=a.parse_args()
    with tempfile.TemporaryDirectory(prefix='sr321-full-check-') as tmp:
        root=Path(tmp);base=Path(args.base_zip).resolve() if args.base_zip else root/'base.zip'
        if not args.base_zip:obtain(base)
        changed=p.build_patch(p.fetch_sources(base));project=root/'project';project.mkdir();extract_checked(base,project)
        if not (project/'app.py').is_file():raise ValueError('Full source project missing')
        for name in p.NEWFILES:changed[name]=(p.ROOT/name).read_bytes()
        for name,data in changed.items():
            target=project/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
        isolated=root/'isolated_user';isolated.mkdir()
        env=dict(os.environ,HOME=str(isolated),USERPROFILE=str(isolated),LOCALAPPDATA=str(isolated/'local'),APPDATA=str(isolated/'roaming'),PYTHONUTF8='1')
        cmd=[sys.executable,'-m','unittest','discover','-s','tests','-p','test_*.py','-v']
        run=subprocess.run(cmd,cwd=project,env=env)
        print('Full source test exit code:',run.returncode)
        return run.returncode
if __name__=='__main__':raise SystemExit(main())
