"""Bundled, original card artwork and report-derived identity, no guessed substitutes."""
from pathlib import Path
from functools import lru_cache
import hashlib, json

@lru_cache(maxsize=256)
def _verified(path, size, mtime_ns, sha):
    p=Path(path)
    return p if size<=2*1024*1024 and hashlib.sha256(p.read_bytes()).hexdigest()==sha else None

def bundled_card(root, record):
    key=record['key']
    if len(key)!=8 or not key.startswith('card_') or not key[5:].isascii() or not key[5:].isdigit():return None
    path=Path(root)/'assets'/'vehicle_catalog_v320'/'cards'/(key+'.png')
    try:
        s=path.stat();return _verified(str(path),s.st_size,s.st_mtime_ns,record['image_sha256'])
    except OSError:return None

@lru_cache(maxsize=4)
def reference(root):
    from vehicle_catalog_v320 import load_catalog
    from vehicle_details_v321 import propose_links
    path=Path(root)/'assets'/'vehicle_catalog_v320'/'xml_reference.json'
    try:
        if path.stat().st_size>1024*1024:return {}
        report=json.loads(path.read_text(encoding='utf-8'))
        if report.get('schema')!=1:return {}
        rows=report['records']
        return {card['key']:row for card,row in propose_links(load_catalog(root),rows,{})}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return {}

def display_card(root,user_dir,record):
    from vehicle_catalog_v320 import card_path
    return card_path(user_dir,record) or bundled_card(root,record)

def lookup_details(root,card,local,links):
    from vehicle_details_v321 import linked_record,propose_links,stale
    if local.get('records'):
        row=linked_record(local,links,card['key'])
        if row is None:
            pairs=propose_links([card],local['records'],links)
            row=pairs[0][1] if pairs else None
        if row is not None and row.get('truck_type','').casefold()==card['class']:
            return row,'stale' if stale(local) else 'local'
    row=reference(Path(root)).get(card['key'])
    return (row,'reference') if row else (None,'unknown')

def fleet_artwork(vehicle_id,root,user_dir=None):
    """Use ID verified by the supplied XML report; never fuzzy-match a vehicle."""
    from vehicle_catalog_v320 import load_catalog
    from vehicle_details_v321 import load_details,propose_links,icon_path
    root=Path(root)
    try:cards=load_catalog(root)
    except (OSError,ValueError,TypeError,KeyError):return None
    key=next((k for k,r in reference(root).items() if r['id'].casefold()==vehicle_id.casefold()),None)
    if key is None and user_dir is not None:
        matches=[c['key'] for c,r in propose_links(cards,load_details(user_dir).get('records',[]),{}) if r['id'].casefold()==vehicle_id.casefold()]
        if len(matches)==1:key=matches[0]
    if key is None:return None
    card=next((c for c in cards if c['key']==key),None)
    if card is None:return None
    if user_dir is not None:
        custom=icon_path(user_dir,key)
        if custom.is_file():return custom
        return display_card(root,user_dir,card)
    return bundled_card(root,card)
