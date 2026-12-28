"""Keep the SYNOP feed's reports for stations NOAA's hourly files no longer cover.

The feed holds only the past day. This adds it to the synop-saved-v1 branch, one file per month and
WMO block (2026-12/24.json.gz holds December 2026 for stations 24000 to 24999). Rows match the feed's.
Nothing else has these reports, so a save may add or correct reports but never drop any.
"""
import datetime as dt, gzip, json, os, re, subprocess, time
from pathlib import Path

REF='refs/heads/synop-saved-v1'
TITLE='Saved SYNOP reports'
HOURS={0,6,12,18}  # UTC. The main reports, which WMO members exchange most freely. Others are not kept.
EVERY=8*3600      # the feed reaches back 24 hours, so two saves in a row can fail without loss
ME={k:v for who in ('AUTHOR','COMMITTER') for k,v in ((f'GIT_{who}_NAME','github-actions'),(f'GIT_{who}_EMAIL','41898282+github-actions[bot]@users.noreply.github.com'))}

def git(*args,data=None):
    return subprocess.run(['git',*args],input=data,stdout=subprocess.PIPE,check=True,env={**os.environ,**ME}).stdout

def split(stations,codes):
    """The feed's reports as {'2026-12/24.json.gz': {'24266': [[time, temp, dew point, pressure, wind], ...]}}"""
    out={}
    for code,(_,rows) in stations.items():
        if code not in codes:continue
        for row in rows:
            at=dt.datetime.fromtimestamp(row[0],dt.timezone.utc)
            if at.hour not in HOURS:continue
            month=at.strftime('%Y-%m')
            out.setdefault(f'{month}/{code[:2]}.json.gz',{}).setdefault(code,[]).append(row)
    return out

def merge(old,new):
    """Every report in either. Where both have one for the same time, the newer copy may be a correction."""
    out={}
    for code in sorted({*old,*new}):
        rows={r[0]:r for r in old.get(code,[])}
        rows.update((r[0],r) for r in new.get(code,[]))
        out[code]=[rows[at] for at in sorted(rows)]
    return out

def pack(data):
    return gzip.compress(json.dumps(data,separators=(',',':')).encode(),mtime=0)

def main():
    feed=json.loads(gzip.decompress(Path('reports.json.gz').read_bytes()))
    codes=set(Path(__file__).with_name('gap-stations.txt').read_text().split())
    listed=git('ls-remote','origin',REF).decode().split()
    old=listed[0] if listed else ''
    files={}
    if old:
        # File names only. The contents of the months being changed are fetched when read.
        git('fetch','--quiet','--depth=1','--filter=blob:none','origin',REF)
        saved,title=git('log','-1','--format=%ct %s',old).decode().strip().split(' ',1)
        if title!=TITLE:raise ValueError(f'{REF} holds something else')
        if time.time()-int(saved)<EVERY:return print('Saved',round((time.time()-int(saved))/3600,1),'hours ago; not due yet')
        for line in git('ls-tree','-r',old).decode().splitlines():
            info,name=line.split('\t');files[name]=info.split()[2]
        if not files or not all(re.fullmatch(r'\d{4}-\d\d/\d\d\.json\.gz',f) for f in files):raise ValueError(f'{REF} holds unexpected files')
    added=0
    for name,new in split(feed['stations'],codes).items():
        before=json.loads(gzip.decompress(git('cat-file','blob',files[name]))) if name in files else {}
        after=merge(before,new)
        added+=sum(map(len,after.values()))-sum(map(len,before.values()))
        files[name]=git('hash-object','-w','--stdin',data=pack(after)).decode().strip()
    if not added:return print('No new reports')
    months={}
    for name,blob in sorted(files.items()):
        month,file=name.split('/');months.setdefault(month,[]).append(f'100644 blob {blob}\t{file}\n')
    # The contents of earlier months are not here, only their names, hence --missing.
    trees=''.join(f"040000 tree {git('mktree','--missing',data=''.join(rows).encode()).decode().strip()}\t{month}\n" for month,rows in months.items())
    tree=git('mktree','--missing',data=trees.encode()).decode().strip()
    # A commit without a parent, so replaced copies do not pile up in the history.
    commit=git('commit-tree',tree,'-m',TITLE).decode().strip()
    git('push','--quiet',f'--force-with-lease={REF}:{old}','origin',f'{commit}:{REF}')
    print(added,'reports added;',len(files),'files')
if __name__=='__main__':main()
