import sys,unittest, tempfile, zipfile, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import trailer_catalog_v332 as t
XML='''<_parent File="base"/><Truck Type="Trailer"><TruckData FuelCapacity="0" WaterCapacity="1800" RepairsCapacity="150" WheelRepairsCapacity="3"/><GameData Price="2500"><UiDesc UiName="UI_TRAILER_TEST"/><InstallSocket Type="SaddleLow"/><AddonSlots Quantity="5"/><RequiredAddon Types="saddle_low"/></GameData></Truck>'''
class TrailerTests(unittest.TestCase):
 def test_explicit_fields(self):
    r=t.read_record(XML.encode(),'semitrailer_test','path');self.assertEqual((r['category'],r['price'],r['slots'],r['fuel_l'],r['water_l'],r['repair'],r['wheels']),('semitrailer',2500,5,0,1800,150,3));self.assertIsNone(r['mass_kg']);self.assertTrue(r['inheritance']);self.assertEqual(r['required_addons'],['saddle_low'])
 def test_unknown_not_zero(self):
    r=t.read_record(b'<Truck Type="Trailer"><GameData><UiDesc UiName="A"/></GameData></Truck>','trailer_test','path');self.assertIsNone(r['price']);self.assertIsNone(r['slots']);self.assertIsNone(r['fuel_l'])
 def test_non_trailer_and_template(self):
    self.assertIsNone(t.read_record(b'<Truck><GameData><UiDesc UiName="A"/></GameData></Truck>','truck_a','path'));self.assertIsNone(t.read_record(b'<_templates><Truck Type="Trailer"/></_templates>','template','path'))
 def test_paths(self):
    self.assertEqual(t.candidate('[media]/_dlc/dlc_3/classes/trucks/trailers/trailer_log.xml'),'trailer_log');self.assertEqual(t.candidate(r'[media]\classes\trailers\test.xml'),'test');self.assertIsNone(t.candidate('classes/trucks/truck.xml'));self.assertIsNone(t.candidate('classes/trucks/trailers/_base.xml'))
 def test_unsafe(self):
    with self.assertRaises(ValueError):t.xml_nodes(b'<!DOCTYPE x><Truck/>')
 def test_archive_cache_conflicts_and_translation(self):
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'initial.pak'
        with zipfile.ZipFile(p,'w') as z:
            z.writestr('classes/trucks/trailers/semitrailer_test.xml',XML)
            z.writestr('classes/trailers/dupe.xml',XML);z.writestr('dlc/classes/trailers/dupe.xml',XML)
            z.writestr('classes/trailers/bad.xml','<Truck');z.writestr('classes/trailers/not_trailer.xml','<Truck/>')
            z.writestr('[strings]/strings_russian.str','UI_TRAILER_TEST "Тестовый полуприцеп"'.encode('utf-16-le'))
        digest=hashlib.sha256(p.read_bytes()).digest();d=t.scan_archive(p);self.assertEqual(hashlib.sha256(p.read_bytes()).digest(),digest)
        self.assertEqual(len(d['records']),1);self.assertEqual(len(d['conflicts']),1);self.assertEqual(len(d['errors']),1);self.assertEqual(d['skipped'],1)
        self.assertEqual(d['records'][0]['localized_names']['ru'],'Тестовый полуприцеп');self.assertEqual(len(t.filtered(d['records'],'полуприцеп','semitrailer')),1);self.assertEqual(t.filtered(d['records'],'','trailer'),[])
        t.save_cache(tmp,d);self.assertEqual(t.load_cache(tmp),d)
 def test_gui(self):
    import tkinter as tk
    from tkinter import ttk
    try:root=tk.Tk()
    except tk.TclError:self.skipTest('No display')
    try:
        with tempfile.TemporaryDirectory() as tmp:
            r=t.read_record(XML.encode(),'semitrailer_test','path');t.save_cache(tmp,{'schema':1,'records':[r]});w=t.open_trailers(root,tmp);root.update()
            tree=next(c for f in w.winfo_children() for c in f.winfo_children() if isinstance(c,ttk.Treeview));self.assertEqual(tree.get_children(),('semitrailer_test',));tree.selection_set('semitrailer_test')
            btn=next(c for f in w.winfo_children() for c in f.winfo_children() if isinstance(c,tk.Button) and c.cget('text')=='Характеристики');btn.invoke();root.update();self.assertTrue(any(isinstance(c,tk.Toplevel) for c in w.winfo_children()))
    finally:root.destroy()
if __name__=='__main__':unittest.main()
