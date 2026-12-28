"""Run with: python3 synop/test_save.py. Saves to a throwaway repository, never to GitHub."""
import gzip, json, os, subprocess, tempfile, time, unittest
from pathlib import Path
import save

AT=1798372800 # 2026-12-27 12:00 UTC
def feed(stations):Path('reports.json.gz').write_bytes(gzip.compress(json.dumps({'stations':stations}).encode()))
def run(*a,cwd=None):return subprocess.run(a,check=True,stdout=subprocess.PIPE,cwd=cwd).stdout

class Parts(unittest.TestCase):
    def test_split_keeps_main_hours_by_month_and_block(self):
        end=1798761600 # 2027-01-01 00:00 UTC
        got=save.split({'24266':[[],[[end-21600,1],[end-3600,4],[end,2]]],'10384':[[],[[end,3]]]},{'24266'})
        self.assertEqual(got,{'2026-12/24.json.gz':{'24266':[[end-21600,1]]},'2027-01/24.json.gz':{'24266':[[end,2]]}})
    def test_merge_keeps_and_corrects(self):
        self.assertEqual(save.merge({'1':[[1,5],[2,6]],'2':[[1,7]]},{'1':[[2,8],[3,9]]}),{'1':[[1,5],[2,8],[3,9]],'2':[[1,7]]})

class Branch(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.home=os.getcwd();root=Path(self.dir.name)
        run('git','init','-q','--bare',str(root/'remote'))
        run('git','config','gc.auto','0',cwd=root/'remote')
        run('git','config','uploadpack.allowFilter','true',cwd=root/'remote')
        run('git','config','uploadpack.allowAnySHA1InWant','true',cwd=root/'remote')
        os.environ['GIT_ALLOW_PROTOCOL']='file';self.root=root;self.every=save.EVERY;self.n=0;self.fresh()
    def tearDown(self):save.EVERY=self.every;os.chdir(self.home);self.dir.cleanup()
    def fresh(self): # each run on GitHub starts from a new clone
        self.n+=1;d=self.root/f'run{self.n}';run('git','init','-q',str(d));os.chdir(d)
        run('git','remote','add','origin',f'file://{self.root}/remote')
    def saved(self,name):return json.loads(gzip.decompress(run('git','show',f'{save.REF}:{name}',cwd=self.root/'remote')))
    def test_saves_add_up_across_runs(self):
        feed({'24266':[[],[[AT,-50.1,None,1030.0,2.2]]],'10384':[[],[[AT,40,30,1000,1]]]});save.main()
        self.assertEqual(self.saved('2026-12/24.json.gz'),{'24266':[[AT,-50.1,None,1030.0,2.2]]})
        self.assertNotIn(b'10.json',run('git','ls-tree','-r','--name-only',save.REF,cwd=self.root/'remote'))
        self.fresh();feed({'24266':[[],[[AT+21600,-51,None,1030,2]]]});save.main() # not due
        self.assertEqual(len(self.saved('2026-12/24.json.gz')['24266']),1)
        save.EVERY=-1
        self.fresh();feed({'24266':[[],[[AT+21600,-51,None,1030,2]]]});save.main()
        self.fresh();feed({'24266':[[],[[AT+6*86400,-40,None,1030,2]]]});save.main() # next month, December untouched
        self.assertEqual([r[0] for r in self.saved('2026-12/24.json.gz')['24266']],[AT,AT+21600])
        self.assertEqual([r[0] for r in self.saved('2027-01/24.json.gz')['24266']],[AT+6*86400])
        self.assertEqual(run('git','rev-list','--count',save.REF,cwd=self.root/'remote').strip(),b'1')
        run('git','fsck','--connectivity-only',cwd=self.root/'remote')
    def test_refuses_a_branch_it_did_not_write(self):
        Path('x').write_text('x');run('git','add','x');run('git','-c','user.name=a','-c','user.email=a@b','commit','-qm','Mine');run('git','push','-q','origin',f'HEAD:{save.REF}')
        feed({'24266':[[],[[AT,1,None,1030,2]]]})
        with self.assertRaises(ValueError):save.main()
if __name__=='__main__':unittest.main()
