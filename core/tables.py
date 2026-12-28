from pathlib import Path
import json,sys
p=Path(__file__).resolve().parent
out=Path(sys.argv[1]) if len(sys.argv)>1 else p/'generated'
out.mkdir(exist_ok=True,parents=True)
read=lambda n:json.loads((p/(n+'.json')).read_text())
def tab(n,title,head,rows,cols=None):
 body=[r'\begin{table}[tb]\caption{'+title+r'}\label{tab:'+n+r'}\centering\small',
 r'\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}'+(cols or 'l'+'r'*(len(head)-1))+r'@{}}\toprule']
 for row in [head]+rows:
  assert len(row)==len(head)
  body.append(' & '.join(map(str,row))+r' \\')
  if row==head:body.append(r'\midrule')
 body.append(r'\bottomrule\end{tabular*}\end{table}')
 (out/(n+'.tex')).write_text('\n'.join(body)+'\n')
tab('design-table','Study design. F uses the solver, A removes it, G is the generic agent. Only TT frontier (finite registry) and TT stateful (stateful programs) enable extensions. TT secondary combines the last two TT primary blocks with the added block. Limits are per run.',
['Study','Arms','Runs','History','Native','Tokens','Steps','Sec.'],[
['OTel broad','F/A/G',9,712,12,'1.7M',160,3600],
['TT primary','F/A/G',9,47,12,'2.0M',160,3000],
['TT added block','F/A/G',3,47,12,'2.0M',160,3000],
['OTel joint','F/A',4,791,4,'2.5M',32,3600],
['TT frontier','F/A',12,12,4,'0.7M',32,2700],
['TT stateful','F',3,47,4,'1.2M',180,3600]])
sem=read('semantics')
data=[]
for label,method in [('Solver','Solver'),('HA-EQ','HA-EQ'),('Normalized equality','B2'),('Exact key','EXACT_KEY')]:
 rr=[i for i in sem if i['method']==method]
 data.append([label]+[str(int(i['correct'])-(5 if i['suite']=='EXT194' else 0))+' / '+i['known_abstention'] for i in rr])
tab('truth','Correct three-valued answers / abstentions on known labels. The suites contain 102, 143 and 632 known labels respectively. An unsupported query yields an abstention.', ['Method','FS (108)','Extended (189)','Joint (899)'],data)
runs=read('runs')
def agg(g,m):
 a=[i for i in runs.values() if g in i['groups'] and i['method']==m]
 return {k:sum(i[k] for i in a) for k in 'NQJCRFTS'}|dict(U=len({x for i in a for x in i['keys']}))
data=[]
for g,n in [('OB','OTel'),('TB','TT')]:
 for label,m in [('Full','full'),('Generic','generic'),('Ablation','ablation')]:
  a=agg(g,m);data.append([n,label,*[a[k] for k in 'NCJU'],f"{a['T']:,}",f"{a['S']/60:.1f}"])
tab('broad','Primary broad trials, three runs per row. All created injections qualified. Coarse and joint gains sum per-run counts. Union counts distinct new joint keys across runs.', ['System','Method','Native','Coarse','Joint','Union','Tokens','Min.'],data,'llrrrrrr')
data=[];cost=[]
for g,n in [('OB','OTel broad'),('TB','TT primary'),('TS','TT secondary'),('OJ','OTel joint'),('TF','TT frontier')]:
 a,b=[agg(g,m) for m in ['full','ablation']]
 data.append([n]+[f'{a[k]} / {b[k]}'for k in 'NQJURF'])
 cost.append([n]+[f"{x['T']/x['F']:,.0f}"for x in (a,b)]+[f"{a[k]/b[k]:.3f}"for k in 'TS'])
tab('physical','Full / ablation. Qual. counts qualified injections. Retired counts fixed-domain obligations removed, summed across runs. TT secondary shares six runs with TT primary.', ['Study','Native','Qual.','Joint','Union','Repeats','Retired'],data)
tab('cost','Tokens per retired obligation (rounded) and full/ablation ratios of total consumption. The fixed domain is coarse in broad studies and joint in targeted studies.', ['Study','Full','Ablation','Token ratio','Time ratio'],cost)
