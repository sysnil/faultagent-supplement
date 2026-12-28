"""Offline, Python 3.9+. Exits on a discrepancy."""
from pathlib import Path
from collections import Counter
import json,statistics,math
d=Path(__file__).resolve().parent
def load(n):return json.loads((d/(n+'.json')).read_text())
runs=load('runs')
assert len(runs)==40 and sum(v['N'] for v in runs.values())==257
assert len([v for v in runs.values() if 'TW' not in v['groups']])==37
assert sum(len(v['groups'])==2 for v in runs.values())==6
assert sum(v['T'] for v in runs.values())==15752873
assert sum(v['Q'] for v in runs.values())==256
for k,i in runs.items():
 if 'TW' in i['groups']:continue
 assert len(i['keys'])==len(set(i['keys']))==i['J'],k
for group in ['OB','TB','TS','OJ','TF']:
 for m in ['full','ablation','generic']:
  arr=[i for i in runs.values() if group in i['groups'] and i['method']==m]
  if arr:
   print(group,m,'within-run gains',sum(x['J']for x in arr),'union',len(set(k for x in arr for k in x['keys'])))
par=load('parity')
assert all(i['matched']==i['n']==sum(i['states'].values()) and i['archive_match'] and not i['diff'] for i in par)
assert sum(i['n']for i in par)==6310
print('Archived scan/index comparisons',sum(i['matched']for i in par))
dec=load('decisions')
counts=Counter()
for k,i in runs.items():
 if i['method']!='full' or 'TW' in i['groups']:continue
 c=dec[k]['counters']
 assert c['native_link']==i['N']
 assert c['calls']==c['with_solver_state']==c['decision_link']==c['raw_answer_match']
 counts.update(c)
assert counts['calls']==129 and counts['native_link']==114 and counts['gate_JOINT_GAP_NOT_PROVEN']==15
assert counts['outer_hits']==counts['hit_refs_seen_earlier']==16578
pairs=load('pairs')
diffs=[]
for f in ['1','2']:
 for lev in ['LOW','MEDIUM','HIGH']:
  z={i['method']:runs[i['run']] for i in pairs if i['family']==f and i['level']==lev}
  diffs.append(z['full']['S']-z['ablation']['S'])
print('Frontier time differences (seconds)',diffs,'median',statistics.median(diffs))
for m,h in [('full',6),('ablation',16)]:
 ids=[x['run'] for x in pairs if x['method']==m]
 assert sum(dec[i]['counters'].get('outside_details',0) for i in ids)==h
 assert sum(dec[i]['counters']['cached_field'] for i in ids)==0
assert len(load('curves'))==78
assert [i['observations'][0]['sql'] for i in load('ack')]==[['4'],['1'],['1']]
assert [float(i['observed_refund'])for i in load('refund')]==[76.,76.,76.,0.,0.,0.]
import hashlib,random
audit=load('blind_audit')
jbytes=(d/'joint.jsonl').read_bytes()
assert hashlib.sha256(jbytes).hexdigest()==audit['source_sha256']
jrows=[json.loads(l) for l in jbytes.decode('utf-8').splitlines()]
strata={}
for r in jrows:strata.setdefault((bool(r['historical']),str(r['expected'])),[]).append(r)
for k in strata:strata[k].sort(key=lambda x:x['id'])
raw={k:len(v)*audit['sample_size']/len(jrows) for k,v in strata.items()}
quotas={k:int(raw[k]) for k in strata}
for k in sorted(strata,key=lambda x:(-(raw[x]-quotas[x]),str(x)))[:audit['sample_size']-sum(quotas.values())]:quotas[k]+=1
rng=random.Random(audit['seed'])
picked=[]
for k in sorted(strata):picked.extend(rng.sample(strata[k],quotas[k]))
rng.shuffle(picked)
anns=audit['annotations']
assert len(anns)==100 and [a['case_id'] for a in anns]==[r['id'] for r in picked]
assert [a['expected'] for a in anns]==[r['expected'] for r in picked]
assert [a['historical'] for a in anns]==[r['historical'] for r in picked]
y_ref=[a['expected'] for a in anns];y_ann=[a['annotator'] for a in anns]
agree=sum(x==y for x,y in zip(y_ref,y_ann))
po=agree/len(anns)
c1,c2=Counter(y_ref),Counter(y_ann)
pe=sum((c1[l]/len(anns))*(c2[l]/len(anns)) for l in ['TRUE','FALSE','UNKNOWN'])
kappa=(po-pe)/(1.0-pe)
assert agree==100 and abs(kappa-1.0)<1e-12
print(f'Blind audit verified: {agree}/{len(anns)} (Cohen kappa={kappa:.4f})')
print('All checks passed.')
