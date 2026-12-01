import json,tempfile,unittest,sys,hashlib,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import vehicle_catalog_v320 as c, vehicle_artwork_v325 as a
class ArtworkTests(unittest.TestCase):
 def test_all_original_images_without_import(self):
    cards=c.load_catalog(ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        for card in cards:
            path=a.display_card(ROOT,tmp,card)
            self.assertIsNotNone(path,card['name'])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),card['image_sha256'])
        self.assertEqual(len(list((ROOT/'assets/vehicle_catalog_v320/cards').glob('*.png'))),120)
 def test_report_and_fleet_id_exact(self):
    cards={c['key']:c for c in c.load_catalog(ROOT)};ref=a.reference(ROOT)
    self.assertEqual(len(ref),118);self.assertEqual(len({r['id'] for r in ref.values()}),118)
    self.assertEqual(set(cards)-set(ref),{'card_035','card_036'})
    for k,r in ref.items():self.assertEqual(a.fleet_artwork(r['id'],ROOT).stem,k)
    self.assertIsNone(a.fleet_artwork('azov_53190',ROOT))
 def test_reference_is_not_current(self):
    cards=c.load_catalog(ROOT);r,source=a.lookup_details(ROOT,cards[0],{},{});self.assertEqual(source,'reference');self.assertEqual(r['id'],'kirovets_k700')
    r,source=a.lookup_details(ROOT,next(c for c in cards if c['key']=='card_035'),{},{});self.assertEqual((r,source),(None,'unknown'))
 def test_wrong_local_card_does_not_replace_original(self):
    with tempfile.TemporaryDirectory() as tmp:
        card=c.load_catalog(ROOT)[0];p=Path(tmp)/'vehicle_catalog_v320/cards'/f"{card['key']}.png";p.parent.mkdir(parents=True);p.write_bytes(b'wrong image')
        self.assertEqual(a.display_card(ROOT,tmp,card),a.bundled_card(ROOT,card))
 def test_preview_packaging(self):
    try:import prepare_update as p
    except ImportError:self.skipTest('preview preparation only')
    self.assertEqual(len([x for x in p.NEWFILES if '/cards/' in x]),120)
    self.assertFalse(any(x.endswith('.log') or '__pycache__' in x for x in p.NEWFILES))
    self.assertTrue(all((ROOT/x).is_file() for x in p.NEWFILES))
    source="def evidence_image_path(vehicle_id,category,root, user_dir=None):\n    for path in candidates:\n        if path.is_file():\n            return path\n    return None\n"
    self.assertIn('return fleet_artwork(vehicle_id,root,user_dir)',p.patch_fleet(source))
if __name__=='__main__':unittest.main()

class CandidateTests(unittest.TestCase):
 def test_candidate_metadata_and_exclusions(self):
    try:import prepare_update as p
    except ImportError:self.skipTest('preview preparation only')
    sources={x:b'0.32.4\n' for x in p.BLOBS}
    sources['vehicle_catalog_v316.py']=b'def evidence_image_path(vehicle_id,category,root, user_dir=None):\n    for path in candidates:\n        if path.is_file():\n            return path\n    return None\n'
    sources['version.json']=b'{"version":"0.32.4"}'
    sources['changelog_v316.json']=b'[{"version":"0.32.4"}]'
    sources['update_config.py']=b'CURRENT_VERSION = "0.32.4"\n'
    changed=p.build_patch(sources)
    self.assertEqual(json.loads(changed['version.json'])['version'],'0.32.5')
    self.assertEqual(json.loads(changed['changelog_v316.json'])[0]['version'],'0.32.5')
    self.assertEqual(changed['VERSION.txt'],b'0.32.5\n')
    self.assertIn(b'0.32.5',changed['build_installer_windows.bat'])
    for name in p.NEWFILES:changed[name]=(ROOT/name).read_bytes()
    with tempfile.TemporaryDirectory() as d:
        out=p.write_unique_zip(Path(d)/'candidate.zip',changed)
        with zipfile.ZipFile(out) as z:
            self.assertIsNone(z.testzip());self.assertEqual(len([n for n in z.namelist() if '/cards/' in n]),120)
            self.assertFalse(any(n.endswith('.log') or '__pycache__' in n or n.endswith('.zip') for n in z.namelist()))
