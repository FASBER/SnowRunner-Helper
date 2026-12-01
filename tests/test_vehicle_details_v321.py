import unittest,tempfile,zipfile,hashlib,sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import vehicle_details_v321 as d
from vehicle_catalog_v320 import draw_garage_cards,load_catalog,card_path
SAMPLE=b'''<_templates Include="trucks"/><Truck><TruckData TruckType="OFFROAD" FuelCapacity="321" DiffLockType="Always"/><GameData Price="87654"><UiDesc UiName="UI_VEHICLE_EXAMPLE_NAME"/></GameData></Truck>'''
class DetailsTests(unittest.TestCase):
    def test_xml_fields_and_no_mass_guess(self):
        r=d.explicit_record(SAMPLE,'example','path')
        self.assertEqual((r['fuel_l'],r['price'],r['truck_type'],r['diff_lock']),(321,87654,'OFFROAD','Always'))
        self.assertNotIn('mass',r)
    def test_missing_and_template_fields_not_guessed(self):
        r=d.explicit_record(b'<Truck><TruckData TruckType="SCOUT" _template="x"/><GameData><UiDesc UiName="X"/></GameData></Truck>','a1','path')
        self.assertIsNone(r['fuel_l']);self.assertIsNone(r['price']);self.assertIsNone(r['diff_lock'])
        self.assertIsNone(d.explicit_record(b'<Truck><TruckData FuelCapacity="123"/></Truck>','a1','path'))
        self.assertIsNone(d.explicit_record(b'<TruckAddon><TruckData TruckType="SCOUT"/></TruckAddon>','a1','path'))
    def test_xml_dtd_blocked_and_utf16(self):
        with self.assertRaises(ValueError):d.explicit_record(b'<!DOCTYPE Truck [<!ENTITY x "a">]><Truck/>','a1','path')
        self.assertEqual(d.explicit_record(SAMPLE.decode().encode('utf-16'),'a1','path')['fuel_l'],321)
    def test_pak_conflicts_readonly_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'initial.pak'
            with zipfile.ZipFile(path,'w') as z:
                z.writestr('[media]/classes/trucks/example.xml',SAMPLE)
                z.writestr('[media]/_dlc/dlc_1/classes/trucks/duplicate.xml',SAMPLE)
                z.writestr('[media]/classes/trucks/DUPLICATE.xml',SAMPLE)
                z.writestr('[media]/classes/trucks/addons/nottruck.xml',SAMPLE)
                z.writestr('[media]/classes/trucks/invalid.xml','<Truck>')
                z.writestr('[media]/classes/trucks/template.xml','<Truck/>')
            old=hashlib.sha256(path.read_bytes()).digest();result=d.scan_trucks(path)
            self.assertEqual([x['id'] for x in result['records']],['example']);self.assertEqual(len(result['conflicts']),2);self.assertEqual((result['bad'],result['skipped']),(1,1))
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(),old)
            d.atomic_json(d.cache_path(tmp),result);self.assertEqual(d.load_details(tmp),result);self.assertFalse(d.stale(result))
            path.unlink();self.assertTrue(d.stale(result))
    def test_large_archive_candidate_count_is_not_model_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'initial.pak'
            with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
                for i in range(6500):
                    z.writestr(f'[media]/classes/trucks/variants/part_{i:05d}.xml','<TruckAddon/>')
                z.writestr('[media]/classes/trucks/example.xml',SAMPLE)
                z.writestr('[media]/_dlc/dlc_99/classes/trucks/subfolder/new_model.xml',SAMPLE)
            old=hashlib.sha256(path.read_bytes()).digest()
            result=d.scan_trucks(path)
            self.assertEqual(result['candidates'],6502)
            self.assertEqual(result['skipped'],6500)
            self.assertEqual([r['id'] for r in result['records']],['example','new_model'])
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(),old)
            d.atomic_json(d.cache_path(tmp),result)
            self.assertEqual(d.load_details(tmp),result)
    def test_real_model_limit_and_byte_budget_still_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'initial.pak'
            with zipfile.ZipFile(path,'w') as z:
                z.writestr('[media]/classes/trucks/first.xml',SAMPLE)
                z.writestr('[media]/classes/trucks/second.xml',SAMPLE)
            with patch.object(d,'MAX_TRUCKS',1):
                with self.assertRaisesRegex(ValueError,'confirmed truck XML records'):
                    d.scan_trucks(path)
            with patch.object(d,'MAX_TOTAL',len(SAMPLE)):
                with self.assertRaisesRegex(ValueError,'data exceeds safety limit'):
                    d.scan_trucks(path)
    def test_oversized_xml_skipped_without_losing_valid_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'initial.pak'
            with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
                z.writestr('[media]/classes/trucks/oversize.xml',b'x'*(d.MAX_XML+1))
                z.writestr('[media]/classes/trucks/valid.xml',SAMPLE)
            result=d.scan_trucks(path)
            self.assertEqual(result['bad'],1)
            self.assertEqual([r['id'] for r in result['records']],['valid'])
    def test_links_persist_and_identity_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=d.explicit_record(SAMPLE,'example','path');d.save_link(tmp,'card_001',r)
            links=d.load_links(tmp);self.assertEqual(d.linked_record({'records':[r]},links,'card_001'),r)
            self.assertIsNone(d.linked_record({'records':[dict(r,path='other')]},links,'card_001'))
            with self.assertRaises(ValueError):d.save_link(tmp,'card_002',r)
            d.save_link(tmp,'card_001',None);self.assertEqual(d.load_links(tmp),{})
    def test_bulk_matches_only_exact_and_unique(self):
        r=d.explicit_record(SAMPLE,'example','path')
        card={'key':'card_001','name':'Example','class':'offroad'}
        other={'key':'card_002','name':'Example X','class':'offroad'}
        self.assertEqual(d.propose_links([card,other],[r],{}),[(card,r)])
        self.assertEqual(d.propose_links([card],[r,dict(r,id='other')],{}),[])
        self.assertEqual(d.propose_links([card,dict(card,key='card_003')],[r],{}),[])
        self.assertEqual(d.propose_links([dict(card,**{'class':'scout'})],[r],{}),[])
        with tempfile.TemporaryDirectory() as tmp:
            d.save_proposals(tmp,[(card,r)]);self.assertEqual(d.load_links(tmp)['card_001']['id'],'example')
            with self.assertRaises(ValueError):d.save_proposals(tmp,[(card,r)])
    def test_reviewed_alias_identity_and_no_overwrite(self):
        card=next(x for x in load_catalog(ROOT) if x['key']=='card_017')
        row={'id':'cat_745c','ui_name':'UI_VEHICLE_CAT_745C_NAME','truck_type':'HEAVY','path':'[media]/classes/trucks/cat_745c.xml'}
        self.assertEqual(d.propose_links([card],[row],{}),[(card,row)])
        self.assertEqual(d.propose_links([card],[dict(row,ui_name='UI_OTHER_NAME')],{}),[])
        self.assertEqual(d.propose_links([card],[dict(row,truck_type='SCOUT')],{}),[])
        self.assertEqual(d.propose_links([card],[row,dict(row,path='other')],{}),[])
        self.assertEqual(d.propose_links([card],[row],{card['key']:row}),[])
        self.assertEqual(d.propose_links([card],[row],{'card_099':row}),[])
    def test_diagnostic_paths_and_reasons(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'initial.pak'
            with zipfile.ZipFile(path,'w') as z:
                z.writestr('[media]/classes/trucks/ford_clt9000.xml','<Truck>')
                z.writestr('[media]/classes/trucks/ford_f750.xml','<Truck/>')
                z.writestr('[media]/classes/trucks/example.xml',SAMPLE)
            result=d.scan_trucks(path)
            self.assertEqual(result['bad'],1)
            self.assertEqual(result['errors'][0]['id'],'ford_clt9000')
            self.assertIn('ParseError',result['errors'][0]['reason'])
            self.assertEqual([x['status'] for x in result['ford_candidates']],['error','skipped'])
            self.assertTrue(all(x['path'].startswith('[media]/') for x in result['ford_candidates']))
    def test_icon_is_separate_and_transparent(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'user.png';Image.new('RGBA',(120,80),(10,20,30,0)).save(p)
            r=load_catalog(ROOT)[0];out=d.import_icon(tmp,r['key'],p)
            self.assertNotEqual(out,p);self.assertTrue(out.is_file());self.assertIsNone(card_path(tmp,r))
            with Image.open(out) as im:self.assertEqual(im.getpixel((0,0))[3],0)
            self.assertTrue(p.is_file());out.unlink();self.assertTrue(p.is_file())
    def test_native_canvas_filters_and_hitboxes(self):
        with tempfile.TemporaryDirectory() as tmp:
            hits=[];texts=[];scroll=[]
            class Fake:
                lang='ru';sx=sy=1;root=None;refs=[]
                def round(self,*a):pass
                def txt(self,*a,**kw):texts.append(a)
                def hit(self,*a):hits.append(a)
                def redraw(self):pass
                def button(self,*a,**kw):hits.append(a)
            ui=Fake();draw_garage_cards(ui,ROOT,tmp,lambda self,n,o:scroll.append((n,o)))
            self.assertEqual(scroll[-1],(120,0));self.assertTrue(all(202<=h[0]<h[2]<=1290 and 179<=h[1]<h[3]<=713 for h in hits))
            hits[2][4]();hits.clear();draw_garage_cards(ui,ROOT,tmp,lambda self,n,o:scroll.append((n,o)))
            self.assertEqual(scroll[-1],(28,0));self.assertEqual(len([h for h in hits if len(h)>5 and isinstance(h[5],tuple) and h[5][1].startswith('card_') and 'filter' not in h[5][1]]),7)
if __name__=='__main__':unittest.main()
