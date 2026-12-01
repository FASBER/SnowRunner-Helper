import hashlib, json, tempfile, unittest, zipfile, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from vehicle_catalog_v320 import load_catalog,filter_catalog,counts,import_cards,card_path,scan_game_ids
class CatalogTests(unittest.TestCase):
    def setUp(self):self.rows=load_catalog(ROOT)
    def test_unique_records_and_classes(self):
        self.assertEqual(len(self.rows),120);self.assertEqual(len({x['name'].casefold() for x in self.rows}),120)
        self.assertEqual(dict(counts(self.rows)),{'heavy':38,'offroad':33,'scout':28,'heavy_duty':13,'highway':8})
        self.assertTrue(all(r['game_id'] is None for r in self.rows))
    def test_filters(self):
        self.assertEqual(len(filter_catalog(self.rows,category='scout')),28)
        self.assertEqual(len(filter_catalog(self.rows,category='trucks')),92)
        self.assertTrue(all(r['class']=='heavy' for r in filter_catalog(self.rows,category='heavy')))
        self.assertEqual(filter_catalog(self.rows,'azov 5319')[0]['name'],'Azov 5319')
        self.assertEqual(filter_catalog(self.rows,'кИРОВЕЦ к-700')[0]['name'],'Кировец К-700')
        self.assertEqual(filter_catalog(self.rows,'not-a-truck'),[])
    def test_sort(self):
        self.assertEqual(filter_catalog(self.rows,reverse=True),list(reversed(filter_catalog(self.rows))))
    def test_cards_no_substitution_or_traversal(self):
        from PIL import Image
        from io import BytesIO
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);b=BytesIO();Image.new('RGB',(10,20),'red').save(b,format='PNG');raw=b.getvalue()
            r=dict(self.rows[0]);r['image_sha256']=hashlib.sha256(raw).hexdigest()
            with zipfile.ZipFile(p/'test.zip','w') as z:
                z.writestr('001.png',raw);z.writestr('002.png',raw);z.writestr('../outside.png',raw)
            result=import_cards(p/'test.zip',p,[r,self.rows[1],self.rows[2]])
            self.assertEqual(result['imported'],1);self.assertEqual(len(result['invalid']),1);self.assertEqual(len(result['missing']),1)
            self.assertEqual(card_path(p,r).read_bytes(),raw);self.assertIsNone(card_path(p,self.rows[1]));self.assertFalse((p.parent/'outside.png').exists())
    def test_pak_index_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'initial.pak'
            with zipfile.ZipFile(p,'w') as z:
                for name in ['[media]/classes/trucks/azov_5319.xml','[media]/classes/trucks/DLC/TEST.xml','[media]/classes/trucks/test.xml','[media]/classes/trucks/_template.xml','[media]/classes/trailers/trailer.xml','[media]/classes/truck_addons/extra.xml']:
                    z.writestr(name,'<root/>')
            old=hashlib.sha256(p.read_bytes()).digest();self.assertEqual(scan_game_ids(p),['azov_5319','TEST']);self.assertEqual(old,hashlib.sha256(p.read_bytes()).digest())
if __name__=='__main__':unittest.main()
