"""Execute the certificate-only query interface. Run with python3 -B replay.py."""
import json,sys,collections
from pathlib import Path
p=Path(__file__).resolve().parent
sys.path.insert(0,str(p/'solver/src'))
from history.store import EvidenceSpace
from history.solver import ScanSolver
from indexed import IndexedSolver
from helpers import bundle
import ha_eq
def semantic(z):
 if isinstance(z,list):return list(map(semantic,z))
 if isinstance(z,dict):return {k:semantic(v)for k,v in z.items() if k not in ('seconds','cache_hit','scanned_records')}
 return z
answers=[]
for line in (p/'joint.jsonl').open():
 case=json.loads(line)
 space=EvidenceSpace(':memory:',{})
 space.add_certificates(case['facts'],dict(source='opaque'))
 q=dict(case['query'],closure_snapshot=space.snapshot)
 x=ScanSolver(space).query(q)
 y=IndexedSolver(space).query(q)
 assert semantic(x)==semantic(y),case['id']
 h=ha_eq.joint(case,bundle(case['facts']))['value']
 answers.append((case['id'],case['historical'],x['value'],h,case['expected']))
 space.db.close()
for subset in [answers,[i for i in answers if i[1]]]:
 print(len(subset),'solver',sum(i[2]==i[4] for i in subset),'HA-EQ',sum(i[3]==i[4] for i in subset))
 print(collections.Counter(i[2:] for i in subset))
assert len(answers)==899 and all(i[2]==i[4] for i in answers)
assert sum(i[3]==i[4]for i in answers)==732
