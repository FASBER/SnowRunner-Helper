"""Geometry, verified image assets, and optional real-Tk regression checks."""
import tempfile,unittest,sys,hashlib,time,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import tkinter as tk
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from vehicle_gallery_v326 import gallery_geometry,VehicleGallery,mount_gallery,open_vehicle_detail,CARD_W,CARD_H,PAD,GAP
from vehicle_catalog_v320 import load_catalog,filter_catalog
from vehicle_artwork_v325 import bundled_card

class GeometryTests(unittest.TestCase):
    def test_responsive_columns_without_scaling(self):
        for width in (500,720,1049,1150,1440,1920):
            cols,left,height=gallery_geometry(width,120)
            self.assertGreaterEqual(cols,1)
            self.assertGreaterEqual(left,PAD)
            self.assertLessEqual(left+cols*CARD_W+(cols-1)*GAP,width)
            self.assertGreater(height,CARD_H)
        self.assertEqual(gallery_geometry(1150,120)[0],6)
        self.assertEqual(gallery_geometry(1150,1)[0],1)
        self.assertEqual(gallery_geometry(1150,0)[2],2*PAD)
    def test_original_dimensions_and_hashes(self):
        rows=load_catalog(ROOT);self.assertEqual(len(rows),120)
        for r in rows:
            p=bundled_card(ROOT,r);self.assertIsNotNone(p,r['name'])
            with Image.open(p) as im:self.assertIn(im.size,[(176,345),(176,346)])
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),r['image_sha256'])
    def test_release_metadata(self):
        version=json.loads((ROOT/'version.json').read_text(encoding='utf-8'))['version']
        self.assertEqual((ROOT/'VERSION.txt').read_text(encoding='utf-8').strip(),version)
        notes=json.loads((ROOT/'changelog_v316.json').read_text(encoding='utf-8'))
        self.assertEqual(notes[0]['version'],version)
        self.assertIn('Исправлено',notes[0]['sections'])
        self.assertIn(f'MyAppVersion "{version}"',(ROOT/'setup_snowrunner.iss').read_text(encoding='utf-8'))
        self.assertIn(f'SnowRunnerHelper_Setup_v{version}.exe',(ROOT/'build_installer_windows.bat').read_text(encoding='utf-8'))
        self.assertIn(f"CURRENT_VERSION = '{version}'",(ROOT/'update_config.py').read_text(encoding='utf-8'))
        self.assertIn('--add-data "changelog_v316.json;."',(ROOT/'build_windows.bat').read_text(encoding='utf-8'))
    def test_all_classes_and_sort(self):
        rows=load_catalog(ROOT)
        self.assertEqual(len(filter_catalog(rows,category='scout')),28)
        self.assertEqual(len(filter_catalog(rows,category='trucks')),92)
        self.assertEqual(filter_catalog(rows,reverse=True),list(reversed(filter_catalog(rows))))

class RealTkTests(unittest.TestCase):
    def setUp(self):
        try:self.root=tk.Tk()
        except tk.TclError:self.skipTest('Tk display unavailable')
        self.tmp=tempfile.TemporaryDirectory();self.root.geometry('1180x730');self.root.update()
    def tearDown(self):
        if hasattr(self,'root'):self.root.destroy()
        if hasattr(self,'tmp'):self.tmp.cleanup()
    def test_card_image_hover_click_filter_scroll(self):
        picked=[];g=VehicleGallery(self.root,ROOT,self.tmp.name,on_open=picked.append);g.pack(fill='both',expand=True);self.root.update()
        self.assertEqual(len(g.rects),120);self.assertEqual(len(g.images),120)
        key=g.rows[0]['key'];im=g.images[key];self.assertEqual(im.width(),176);self.assertIn(im.height(),(345,346))
        rect=g.rects[key];x1,y1,x2,y2=g.canvas.coords(rect)
        x,y=int(x1+15),int(y1+15)
        g.canvas.event_generate('<Motion>',x=x,y=y);self.root.update()
        self.assertEqual(g.canvas.itemcget(rect,'outline'),'#FFC21B')
        g.canvas.event_generate('<Button-1>',x=x,y=y);self.root.update();self.assertEqual(picked,[g.rows[0]])
        g.canvas.event_generate('<MouseWheel>',delta=-120,x=x,y=y)
        until=time.monotonic()+.6
        while time.monotonic()<until:self.root.update();time.sleep(.01)
        self.assertGreater(g.canvas.canvasy(0),0)
        g.cat.set(dict(g.categories)['scout']);self.root.update();self.assertEqual(len(g.rects),28)
        g.search.set('AAC-58DW');self.root.update();self.assertEqual(len(g.rects),1)
        g.search.set('no-such-model');self.root.update();self.assertEqual(len(g.rects),0)
    def test_mount_retained_on_parent_redraw(self):
        canvas=tk.Canvas(self.root);canvas.pack(fill='both',expand=True);self.root.update()
        ui=SimpleNamespace(canvas=canvas,lang='ru',p=lambda x,y:(x-200,y-280))
        g=mount_gallery(ui,ROOT,self.tmp.name);self.root.update();g.canvas.yview_moveto(.4);self.root.update();prior=g.canvas.yview()[0]
        canvas.delete('all');self.root.update();self.assertFalse(g.winfo_ismapped())
        self.assertIs(mount_gallery(ui,ROOT,self.tmp.name),g);self.root.update()
        self.assertAlmostEqual(g.canvas.yview()[0],prior,places=2)
    def test_separate_detail_actual_report(self):
        r=next(r for r in load_catalog(ROOT) if r['name']=='Azov 5319')
        d=open_vehicle_detail(self.root,ROOT,self.tmp.name,'ru',r);self.root.update()
        self.assertEqual(d.current_card(),r);self.assertEqual(d.photo.width(),176)
        self.assertEqual(d.value_labels['id'].cget('text'),'azov_5319');self.assertEqual(d.value_labels['price'].cget('text'),'64 600 $');self.assertEqual(d.value_labels['fuel'].cget('text'),'200 л');self.assertIn('25.11.2026',d.metadata.cget('text'))
        d.window.destroy()
