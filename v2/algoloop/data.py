from pathlib import Path
from datetime import timedelta
import os,json,hashlib,duckdb,numpy as np
from functools import lru_cache
ROOT=Path(os.environ.get('ALGOLOOP_DATA','D:/AlgoLoopData')).resolve()
TICKS=Path(os.environ.get('ALGOLOOP_TICKS','D:/TICK_DATA')).resolve()

class Gap(ValueError):
    """A required observation or specification is missing."""

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

@lru_cache(8192)
def checked(path,mtime,size,expected):
    if sha(path)!=expected:raise Gap('Bad digest '+path.name)
    return str(path)

class Dataset:
    def __init__(self,name):
        self.root=(ROOT/name).resolve()
        if self.root.parent!=ROOT or self.root.name.startswith('.'):raise Gap('Invalid dataset')
        file=self.root/'manifest.json'
        if not file.is_file():raise Gap('Dataset not published')
        self.digest=sha(file)
        self.info=json.loads(file.read_text())
        self.db=duckdb.connect(config={'threads':2})
        self.sessions={(v,d):(a,b,o) for v,d,a,b,o,_ in self.read('sessions.parquet').fetchall()}
        cur=self.read('fee_rules.parquet')
        self.fees=[dict(zip([c[0] for c in cur.description],row)) for row in cur.fetchall()]
        self.parts={(p['venue'],p['symbol'],p['day']):p for p in self.info['partitions']}
    def read(self,key):
        p=self.root/key
        if not p.is_file() or key not in self.info['files']:raise Gap('No partition '+key)
        s=p.stat()
        name=checked(p,s.st_mtime_ns,s.st_size,self.info['files'][key])
        return self.db.execute('SELECT * FROM read_parquet(?,hive_partitioning=false)',[name])
    def fee(self,c,d):
        rows=[r for r in self.fees if r['venue']==c.venue and r['schedule']==c.fee_schedule and r['valid_from']<=d<=r['valid_until']]
        if len(rows)!=1 or any(v<0 for v in rows[0].values() if isinstance(v,int)):raise Gap('Missing, overlapping or negative tariff')
        return rows[0]
    def session(self,c,d):
        part=self.parts.get((c.venue,c.symbol,str(d)))
        if not part:raise Gap('Missing symbol or date')
        path=f'venue={c.venue}/symbol={c.symbol}/session_date={d}/part.parquet'
        master=self.read('contracts/'+path).fetchall()
        b=self.read('bars/'+path).fetchnumpy()
        return Chain(master,b,d,part['weekly'])
    def close(self):
        self.db.close()

class Chain:
    def __init__(self,master,b,day,weekly):
        self.day=day
        self.weekly=weekly
        self.rows={r[0]:r for r in master}
        self.quotes={}
        ids=b['contract_id']
        if not len(ids):raise Gap('No prices')
        bounds=np.r_[0,1+np.flatnonzero(ids[1:]!=ids[:-1]),len(ids)]
        for a,z in zip(bounds,bounds[1:]):
            k=ids[a]
            if k in self.quotes:raise Gap('Bars must be grouped by contract')
            arr=np.zeros((2,1440),dtype=np.int64)
            times=b['minute_ist'][a:z]
            if np.any(np.diff(times)<=0):raise Gap('Duplicate or unordered bars')
            arr[0,times]=b['open_paise'][a:z]
            arr[1,times]=b['close_paise'][a:z]
            self.quotes[k]=arr
    def price(self,k,m):
        q=self.quotes.get(k)
        if q is None or not 0<=m<1440 or not self.rows[k][7]<=m<=self.rows[k][8]:return 0
        return int(q[1,m])
