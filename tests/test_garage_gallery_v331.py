import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from garage_gallery_v331 import exact_cards,source_rows,SourceGallery,mount_source_gallery,local_gallery_entries
from vehicle_catalog_v320 import load_catalog
from vehicle_artwork_v325 import reference

class GalleryTests(unittest.TestCase):
    def test_exact_reference(self):
        cards=load_catalog(ROOT);mapping=exact_cards(cards,{}, {},reference(ROOT))
        self.assertEqual(len(mapping),118)
        self.assertEqual(mapping['azov_5319']['name'],'Azov 5319')
        self.assertNotIn('azov_53190',mapping)
    def test_duplicate_and_unknown(self):
        m=exact_cards(load_catalog(ROOT),{}, {},reference(ROOT))
        rows=source_rows([{'id':'azov_5319','where':'A'},{'id':'azov_5319','where':'B'},{'id':'azov_53190'},{'id':'azov_5319','category':'trailer'}],m,[],'ru',True)
        self.assertEqual(len(rows),3);self.assertEqual(rows[0]['count'],2);self.assertEqual(rows[0]['where'],['A','B']);self.assertIsNone(rows[1]['card']);self.assertIsNone(rows[2]['card'])
    def test_conflicting_reference(self):
        cards=load_catalog(ROOT);refs=reference(ROOT);r=next(v for v in refs.values() if v['id']=='azov_5319');bad=dict(r,ui_name='UNRELATED',truck_type='SCOUT')
        self.assertNotIn('azov_5319',exact_cards(cards,{'records':[bad]}, {},refs))
    def test_local_index(self):
        with patch('garage_gallery_v331.load_details',return_value={'records':[{'id':'a'}]}):
            self.assertEqual(local_gallery_entries('.', [{'id':'extra','category':'truck'},{'id':'tr','category':'trailer'}]),[{'id':'a','category':'truck'},{'id':'tr','category':'trailer'}])
    def test_real_gallery(self):
        import tkinter as tk
        try:r=tk.Tk()
        except tk.TclError:self.skipTest('Tk display unavailable')
        try:
            with tempfile.TemporaryDirectory() as tmp:
                r.geometry('1150x750');g=SourceGallery(r,ROOT,tmp,'ru','mine');g.pack(fill='both',expand=True)
                g.set_entries([{'id':'azov_5319','where':'A'},{'id':'azov_5319','where':'B'},{'id':'unknown_test'}]);r.update()
                self.assertEqual(len(g.rows),2);row=g.rows[0];self.assertEqual(g.images[row['card']['key']].width(),176)
                rect=g.rects[row['key']];x1,y1,*_=g.canvas.coords(rect)
                with patch('garage_gallery_v331.open_vehicle_detail') as detail:
                    detail.side_effect=RuntimeError('clicked')
                    # Confirm dispatch using real Tk event and a safe callback.
                    with patch.object(g,'_open') as op:
                        g.canvas.event_generate('<Motion>',x=int(x1+15),y=int(y1+15));r.update()
                        g.canvas.event_generate('<Button-1>',x=int(x1+15),y=int(y1+15));r.update();op.assert_called_once_with(row)
                known=g._open(row);r.update();self.assertIn('Azov 5319',known.title());self.assertIs(g._open(row),known);known.destroy();r.update()
                unknown=next(x for x in g.rows if x['card'] is None);w=g._open(unknown);r.update();self.assertEqual(w.title(),'unknown_test');w.destroy()
                g.search.set('azov');r.update();self.assertEqual(len(g.rows),1)
        finally:r.destroy()
    def test_tab_mount_and_catalog_categories(self):
        import tkinter as tk
        try:r=tk.Tk()
        except tk.TclError:self.skipTest('Tk display unavailable')
        try:
            with tempfile.TemporaryDirectory() as tmp:
                r.geometry('1150x750');canvas=tk.Canvas(r);canvas.pack(fill='both',expand=True);r.update()
                ui=SimpleNamespace(canvas=canvas,lang='ru',p=lambda x,y:(x-200,y-280))
                entries=[{'id':'azov_5319'},{'id':'trailer_test','category':'trailer'}]
                g=mount_source_gallery(ui,ROOT,tmp,'catalog',entries);r.update()
                g.cat.set(dict(g.categories)['trailer']);r.update();self.assertEqual([x['id'] for x in g.rows],['trailer_test'])
                canvas.delete('all');r.update();self.assertFalse(g.winfo_ismapped())
                self.assertIs(mount_source_gallery(ui,ROOT,tmp,'catalog',entries),g);r.update();self.assertEqual(g.cat.get(),dict(g.categories)['trailer'])
        finally:r.destroy()
if __name__=='__main__':unittest.main()
