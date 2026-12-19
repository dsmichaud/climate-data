import unittest
from unittest.mock import patch
from history import history
from collect import rows, dt

class TestTimes(unittest.TestCase):
    def test_hours(self):
        def period(start,end):
            return {'startTime':start,'endTime':end,'temperature':41,'temperatureUnit':'F','probabilityOfPrecipitation':{'value':0}}
        a,b,c='2026-11-01T01:00:00-04:00','2026-11-01T01:00:00-05:00','2026-11-01T02:00:00-05:00'
        def read(periods):
            return rows('KPSM',{'tz':'America/New_York'},'GYX/1,1','hourly',{'periods':periods},dt('2026-11-01T04:30:00Z'))
        data=read([period(a,b),period(b,c)])
        self.assertEqual([r['lead_hours'] for r in data],[.5,1.5])
        self.assertEqual([r['local_start'] for r in data],[a,b])
        self.assertIsNone(data[0]['rh_pct'])
        self.assertEqual(data[0]['pop_pct'],0)
        for periods in [[],[period(c,b)],[period(a,c),period(b,c)]]:
            with self.assertRaises(ValueError):read(periods)

    def test_change(self):
        def row(hour,temp,pop):
            return dict(grid='GYX/53,37',temperature_unit='F',temperature=temp,pop_pct=pop,
                        retrieved_utc=f'2026-12-19T{hour}:00:00Z',
                        start_utc='2026-12-19T14:00:00Z',end_utc='2026-12-19T15:00:00Z')
        with patch('history.read',side_effect=[[row('13','28','0')],[row('11','34','25')],[row('14','25','0')]]):
            r=list(history(['b','a','c'],'KDAW',None))
        self.assertEqual(len(r),2)
        self.assertEqual(r[1]['change_temperature'],-6)
        self.assertEqual(r[1]['change_pop_pct'],-25)

if __name__=='__main__':unittest.main()
