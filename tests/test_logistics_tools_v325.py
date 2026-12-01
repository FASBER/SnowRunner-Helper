import unittest,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from logistics_tools_v325 import trip_plan,comparison
from vehicle_catalog_v320 import load_catalog
class LogisticsTests(unittest.TestCase):
 def test_indivisible(self):
    self.assertEqual(trip_plan(12,2,5)['trips'],6)
    self.assertEqual(trip_plan(5,2,5)['last_free_slots'],3)
 def test_invalid(self):
    for args in [(0,2,5),(2,6,5),(2,-1,5),(True,1,2)]:
        with self.assertRaises(ValueError):trip_plan(*args)
 def test_compare_missing(self):
    c=load_catalog(ROOT);rows=comparison([c[0],c[34]],ROOT,{},{});self.assertEqual(rows[0]['source'],'reference');self.assertIsNone(rows[1]['fuel_l']);self.assertEqual(rows[1]['source'],'unknown')
    with self.assertRaises(ValueError):comparison([c[0],c[0]],ROOT,{},{})
if __name__=='__main__':unittest.main()
