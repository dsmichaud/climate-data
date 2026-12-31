"""Run with: python3 synop/test_collect.py"""
import datetime as dt, unittest
import collect

NOW=dt.datetime(2026,12,31,7,tzinfo=dt.timezone.utc)
def rows(body):return [r for _,_,r in collect.decode('SMRS10 RUMS 310600\nAAXX 31061\n'+body+'=\n\x03',NOW)]

class Depth(unittest.TestCase):
    def one(self,section):return rows('24266 32998 00000 11501 21541 40250 '+section)[0]
    def test_depth_in_centimeters(self):
        self.assertEqual(self.one('333 11510 4/019 55300'),[-58.2,-65.4,1025.0,0.0,19])
        self.assertEqual(self.one('333 21520 41123')[4],123)
    def test_patches_and_traces_are_no_depth(self):
        for sss in ('997','998'):self.assertEqual(self.one('333 4/'+sss)[4],0)
    def test_not_measured_is_not_zero(self):
        for s in ('333 4/999','333 4/000','333 4////','333 21520','','555 4/019'):self.assertEqual(len(self.one(s)),4,s)
    def test_pressure_and_later_groups_are_not_depth(self):
        self.assertEqual(len(self.one('333 55300 41234')),4)
        self.assertEqual(len(self.one('222// 04012')),4)
if __name__=='__main__':unittest.main()
