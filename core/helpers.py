import pathlib,json,hashlib,collections,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
def read(p):return json.loads(pathlib.Path(p).read_text())
def jl(p):return [json.loads(l)for l in pathlib.Path(p).open() if l.strip()]
def write(p,x):
    p=pathlib.Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def lines(p,rows):
    p=pathlib.Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w')as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
def key(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def digest(x):return hashlib.sha256(key(x).encode()).hexdigest()
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def tri(x):return 'TRUE'if x is True or x=='TRUE'else 'FALSE'if x is False or x=='FALSE'else 'UNKNOWN'
def agg(vals,quantifier='EXISTS',status='KNOWN'):
    if status!='KNOWN'or not vals:return 'UNKNOWN'
    if quantifier=='EXISTS':return 'TRUE'if'TRUE'in vals else'UNKNOWN'if'UNKNOWN'in vals else'FALSE'
    if quantifier=='FORALL':return 'FALSE'if'FALSE'in vals else'UNKNOWN'if'UNKNOWN'in vals else'TRUE'
    return 'UNKNOWN'
INDEPENDENT={'native_recorded','native_executed','rule_withdrawn','current_liability_closed','temporary_resources_reclaimed','runtime_resources_recovered'}
def bundle(facts):
    """Literal certificate columns -> vectors; no query/label/Solver calls."""
    groups={}
    for f in facts:
        meta=[f.get(k)for k in ['F_key','V_key','native_uid','event_id','epoch','unit','measurement_window']]
        k=key(meta)
        if k not in groups:groups[k]={'meta':dict(zip(['F_key','V_key','native_uid','event_id','epoch','unit','measurement_window'],meta)),'values':collections.defaultdict(list),'facts':[]}
        g=groups[k];g['facts'].append(f)
        value=tri(f.get('value'))
        if not f.get('source_refs')or(f.get('requires_native',True)and not f.get('native_uid')):value='UNKNOWN'
        g['values'][f['predicate']].append(value)
    return list(groups.values())
