"""Explicit HA-EQ schema generalization, NOT the literal PICT-2-HA module.

Only qualification and exact keys; returns positive witnesses or abstention.
No imports from Solver, oracle, typed domains, B2, or containment implementation.
"""
from helpers import key,tri,agg,INDEPENDENT

def usable(cs):return all(isinstance(v,dict)and v.get('kind')in['enum','interval','path','any','present','exclude']for v in cs.values())
def finite(prep):
    c=prep['case'];q=c['query'];ss=prep['sources'];values=[];witness=[]
    pairs=[]
    for s in c['sources']:
        if not all(tri(s.get('evidence',{}).get(k))=='TRUE'for k in q['evidence_requirement']):continue
        if any(k in q and(s.get(k)is None or s[k]!=q[k])for k in ['F_id','V_id','Native_UID','resource_generation']):continue
        if q['axis']=='DECLARED_APPLICATION_SCOPE'and any(not q.get(k)or s.get(k)!=q[k]for k in ['snapshot','dialect_source']):continue
        if s.get('source_kind')=='SYMBOLIC_REGION_PROOF'and(q['evidence_requirement']!=['action_expression']or s.get('proof_quantifier')!='FORALL'):continue
        pairs.extend(x for x in ss if x.get('source_id')==s['source_id']and usable(x['constraints']))
    # Public bridge only changes spelling/expands EXPLICIT joint tuples. HA does
    # not get Solver membership/normalization results. Literal exact equality only.
    def translated(cs):
        return{k:({'kind':'path','pattern':v['value'],'dialect':'HTTP_WILDMATCH_V056'}if v.get('kind')=='pattern'else{'kind':'enum','values':q['selector_members']}if v.get('kind')=='selector'and'selector_members'in q else v)for k,v in cs.items()}
    qc=translated(q['constraints']);region_hit=usable(qc)and any(key(qc)==key(s['constraints'])for s in pairs)
    index={key(s['constraints']):s['source_id']for s in pairs}
    for point in prep['points']:
        pc={k:{'kind':'enum','values':[v]}for k,v in point.items()}
        hit=region_hit or key(pc)in index
        values.append('TRUE'if hit else'UNKNOWN')
        if hit:witness.append(index.get(key(pc),'EXACT_REGION'))
    return dict(value=agg(values,q['quantifier'],q['quantifier_status']),points=values,point_ids=prep['point_ids'],status='SUPPORTED_POSITIVE_FILTER',reasons=[]if all(v=='TRUE'for v in values)else['NO_EXACT_QUALIFIED_KEY_IS_NOT_PROOF_OF_RESIDUAL'],witnesses=witness)

def point(q,groups):
    for g in groups:
        m=g['meta']
        if m['F_key']!=q['F_key']:continue
        if any(q.get(k)and q[k]!=m.get(k)for k in ['native_uid','event_id','unit']):continue
        if any(m.get('epoch',{}).get(k)in(None,'','UNKNOWN')or q.get('required_epoch',{}).get(k)in(None,'','UNKNOWN')or m['epoch'].get(k)!=q['required_epoch'][k]for k in q.get('identity_fields',[])):continue
        ok=True
        for pred in q['requirements']:
            if set(g['values'].get(pred,[]))!={'TRUE'}:ok=False;break
            if pred not in INDEPENDENT:
                if q.get('V_key')and m['V_key']!=q['V_key']:ok=False;break
                if q.get('measurement_window')and m['measurement_window']!=q['measurement_window']:ok=False;break
        if ok:return'TRUE'
    return'UNKNOWN'
def joint(c,groups):
    q=c['query'];vals=[point(p,groups)for p in q.get('instances',[q])]
    value=agg(vals,q.get('quantifier','EXISTS'),q.get('quantifier_status','KNOWN'))
    return dict(value=value,points=vals,status='SUPPORTED_POSITIVE_FILTER',reasons=[]if value=='TRUE'else['NO_EXACT_QUALIFIED_VECTOR_IS_NOT_PROOF_OF_RESIDUAL'])
