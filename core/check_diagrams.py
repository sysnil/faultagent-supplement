from pathlib import Path
import json
p=Path(__file__).resolve().parent
tex=(p/'diagrams/business.tex').read_text()
arms=json.loads((p/'ack.json').read_text())
assert len(arms)==3
for arm in arms:
 first,retry=arm['observations']
 assert first['sql']==retry['sql']
 row=next(l for l in tex.splitlines() if '/'+arm['arm']+'/' in l)
 assert '/'+str(first['status'])+'/' in row and first['msg'] in row
 assert '/'+first['sql'][0]+'/' in row
 assert row.rstrip('{').endswith(('}',','))
 assert '/{'+str(retry['status'])+', ' in row
 assert (retry['msg'] in row or (retry['msg'].endswith('Not Permitted') and 'Not Permitted' in row))
 assert ('Pass' in row)==(first['sql']==['4'])
print('Three replay arms, six application responses and order states verified.')
