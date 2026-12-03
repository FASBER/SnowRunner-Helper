import sys,unittest,tempfile,zipfile,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import vehicle_details_v321 as d
import vehicle_specs_v330 as s
from vehicle_catalog_v320 import load_catalog
class SpecsTests(unittest.TestCase):
    def test_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'initial.pak'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('[media]/classes/trucks/ford_clt9000.xml','<Truck><TruckData TruckType="HIGHWAY" FuelCapacity="100"><EngineSocket Type="e_test" Default="motor_a"/><GearboxSocket Type="g_test" Default="gear_a"/><SuspensionSocket Type="s_test" Default="susp_a"/><WinchUpgradeSocket Type="w_test" Default="winch_a"/><Wheels DefaultWheelType="t_test" DefaultTire="tire_a"><Wheel Torque="default"/><Wheel Torque="connectable"/></Wheels><CompatibleWheels Type="t_test" Scale="0.5"/></TruckData><GameData Price="1000"><UiDesc UiName="UI_VEHICLE_FORD_CLT9000_NAME"/></GameData></Truck>')
                for directory,stem,parent,tag,ident in [('engines','e_test','EngineVariants','Engine','motor_a'),('gearboxes','g_test','GearboxVariants','Gearbox','gear_a'),('suspensions','s_test','SuspensionSetVariants','SuspensionSet','susp_a'),('winches','w_test','WinchVariants','Winch','winch_a'),('wheels','t_test','TruckWheels','TruckTire','tire_a')]:
                    node=f'<{tag} Name="{ident}" Torque="1000"><GameData Price="33"><UiDesc UiName="UI_TEST_NAME"/></GameData></{tag}>'
                    if directory=='wheels':node='<TruckTires>'+node+'</TruckTires>'
                    z.writestr(f'[media]/classes/{directory}/{stem}.xml',f'<{parent}>{node}</{parent}>')
                z.writestr('[strings]/strings_russian.str','UI_TEST_NAME\t"Тест"\nUI_VEHICLE_FORD_CLT9000_NAME\t"Форд"'.encode('utf-16-le'))
            before=hashlib.sha256(p.read_bytes()).digest();result=d.scan_trucks(p);r=result['records'][0]
            self.assertEqual(before,hashlib.sha256(p.read_bytes()).digest());self.assertEqual(r['localized_names']['ru'],'Форд');self.assertIn('AWD',s.drive_label(r,'ru'))
            self.assertEqual(result['components']['unresolved'],0)
            for kind in s.KINDS:
                ref,v,path=s.component_rows(result,r,kind)[0];self.assertEqual(v['price'],33);self.assertEqual(s.localized(v,'ru','x'),'Тест');self.assertEqual(ref['default'],v['id'])
            self.assertEqual(d.propose_links(load_catalog(ROOT),[r],{})[0][0]['key'],'card_035')
            d.atomic_json(d.cache_path(tmp),result);self.assertEqual(d.load_details(tmp),result)
    def test_no_guess_and_duplicate(self):
        self.assertEqual(s.variant_rows(b'<EngineVariants><Engine Name="x1"/><Engine Name="x1"/></EngineVariants>','engines'),[])
        self.assertEqual(s.parse_strings('UI_A "A"\nUI_A "B"'.encode('utf-16-le')),{})
        self.assertEqual(s.component_rows({}, {},'engines'),[])
        self.assertEqual(s.drive_label({},'ru'),'Нет данных')
    def test_missing_component(self):
        row={'component_refs':{'engines':[{'type':'missing','default':'none'}]}}
        self.assertIsNone(s.component_rows({},row,'engines')[0][1])
    def test_ford_f750_exact(self):
        row={'id':'ford_f750','truck_type':'SCOUT','ui_name':'UI_VEHICLE_FORD_F750_NAME','path':'path'}
        self.assertEqual(d.propose_links(load_catalog(ROOT),[row],{})[0][0]['key'],'card_036')
    def test_unsafe_xml(self):
        with self.assertRaises(ValueError):s.xml_root(b'<!DOCTYPE X><EngineVariants/>')
if __name__=='__main__':unittest.main()

class SpecsGuiTests(unittest.TestCase):
    def test_upgrades_window(self):
        import tkinter as tk
        from tkinter import ttk
        from vehicle_gallery_v326 import open_vehicle_detail
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('Tk display unavailable')
        try:
            with tempfile.TemporaryDirectory() as tmp:
                card=next(x for x in load_catalog(ROOT) if x['key']=='card_035')
                detail=open_vehicle_detail(root,ROOT,tmp,'ru',card)
                w=s.open_specs(detail);root.update()
                tab=next(x for x in w.winfo_children() if isinstance(x,ttk.Notebook));self.assertEqual(len(tab.tabs()),5)
                self.assertIn('Ford CLT9000',w.title());w.destroy();detail.window.destroy()
        finally:root.destroy()
