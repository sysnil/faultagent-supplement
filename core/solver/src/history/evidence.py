"""Predicate-level qualification and execution cohorts for Solver 1.2.

Production code: no benchmark, Oracle, category, case-ID or legacy solver imports.
Source-linked certificates and payload-checked record vectors share one join.
"""
import copy, collections, json
from .common import digest, canonical, tri, conjunction

INDEPENDENT_FACTS = frozenset(['native_recorded','native_executed','rule_withdrawn',
    'current_liability_closed','temporary_resources_reclaimed','runtime_resources_recovered'])
ALIASES={'independent_local_effect':'local_effect','current_custody_closed':'current_liability_closed','F_exists':'declaration_exists'}

def cohort(row):
    raw=row['raw']
    return [row['F_key'], row.get('native_uid') or 'NO_NATIVE:'+str(row.get('event_id')or row['id']),
            digest(raw.get('original_epoch',{})),raw.get('unit','ALL_DECLARED_TARGETS'),digest(raw.get('measurement_window'))]

def cohort_digest(row):return digest(cohort(row))

def facts_for(row):
    raw=dict(row['raw'])
    for name,resolved in row.get('resolved_payloads',{}).items():
        if raw.get(name)is None:raw[name]=resolved['payload']
    integrity=[]
    if isinstance(raw.get('F'),dict) and raw.get('F_id') and digest(raw['F'])!=raw['F_id']:integrity.append('F_CONTENT_ID_MISMATCH')
    if isinstance(raw.get('V'),dict) and raw.get('V_id') and digest(raw['V'])!=raw['V_id']:integrity.append('V_CONTENT_ID_MISMATCH')
    if 'evidence_facts'in raw:
        # A source assertion remains a certificate, never a fabricated V payload.
        out=[]
        for original in raw['evidence_facts']:
            f=copy.deepcopy(original);f['record_id']=row['id'];f['_integrity']=list(integrity);f['_record_anchor']=row['anchor'];f['_cohort_anchor']=cohort_digest(row)
            expected={'F_key':row['F_key'],'V_key':row.get('V_key'),'native_uid':row.get('native_uid'),'event_id':row.get('event_id'),'epoch':raw.get('original_epoch',{}),'unit':raw.get('unit','ALL_DECLARED_TARGETS'),'measurement_window':raw.get('measurement_window')}
            for k,v in expected.items():
                if canonical(f.get(k,'ALL_DECLARED_TARGETS'if k=='unit'else{}if k=='epoch'else None))!=canonical(v):f['_integrity'].append('CERTIFICATE_RECORD_BINDING_MISMATCH:'+k)
            f.setdefault('certificate_id',digest(original));out.append(f)
        return out
    vector=raw.get('qualification_vector',{});out=[]
    values=collections.defaultdict(list)
    for name,value in vector.items():
        pred=ALIASES.get(name,name)
        for v in(value if isinstance(value,list)else[value]):values[pred].append(tri(v))
    if 'declaration_exists'not in values:
        values['declaration_exists']=['TRUE'if isinstance(raw.get('F'),dict)and set(raw['F'])=={'A','T','P','D','W'}else'UNKNOWN']
    for pred,states in values.items():
        for i,value in enumerate(states):
            needs_native=pred not in ['declaration_exists','semantic_legal'] and not(pred=='native_recorded'and value=='FALSE')
            known_failed_grade=pred=='full_V'and value=='FALSE'and bool(raw.get('V_id'))and bool(raw.get('native_uid'))and bool(raw.get('source_refs'))
            blockers=list(integrity)
            if pred in ['full_V','local_effect','original_window_recovery']and raw.get('V')is None and not known_failed_grade:blockers.append('V_PAYLOAD_MISSING:'+pred)
            f=dict(F_key=row['F_key'],V_key=row.get('V_key'),native_uid=row.get('native_uid'),event_id=row.get('event_id')or row['id'],epoch=raw.get('original_epoch',{}),unit=raw.get('unit','ALL_DECLARED_TARGETS'),measurement_window=raw.get('measurement_window'),predicate=pred,value=value,requires_native=needs_native,source_refs=raw.get('source_refs',[]),record_id=row['id'],_integrity=blockers)
            f['certificate_id']=digest([row['id'],pred,i,value]);f['_record_anchor']=row['anchor'];f['_cohort_anchor']=cohort_digest(row);out.append(f)
    return out

def admissible(f,q):
    if q.get('F_key')is not None and f.get('F_key')!=q['F_key']:return'FALSE',['DIFFERENT_F_CONTENT']
    for name in ['native_uid','event_id']:
        if q.get(name)and f.get(name)!=q[name]:return'FALSE',['DIFFERENT:'+name]
    if q.get('anchor') and q['anchor']not in[f.get('_record_anchor'),f.get('_cohort_anchor')]:return'FALSE',['DIFFERENT:anchor']
    if not f.get('source_refs'):return'UNKNOWN',['NO_ORIGINAL_SOURCE']
    if f.get('value')not in ['TRUE','FALSE','UNKNOWN']:return'UNKNOWN',['INVALID_TRIVALUED_FACT']
    reasons=list(f.get('_integrity',[]))
    if f.get('requires_native',True)and not f.get('native_uid'):reasons.append('NO_NATIVE_IDENTITY')
    pred=ALIASES.get(f.get('predicate'),f.get('predicate'))
    if pred not in INDEPENDENT_FACTS and q.get('V_key'):
        if not f.get('V_key'):reasons.append('CONTRACT_MISSING')
        elif f['V_key']!=q['V_key']:
            projected=any(p.get('from_V')==f['V_key']and p.get('to_V')==q['V_key']and pred in p.get('predicates',[])and p.get('proof_refs')for p in q.get('contract_projections',[]))
            if not projected:return'FALSE',['CONTRACT_NOT_PROJECTABLE']
    epoch=q.get('required_epoch',{})
    for name in q.get('identity_fields',list(epoch)):
        a=f.get('epoch',{}).get(name);b=epoch.get(name)
        if a in(None,'','UNKNOWN')or b in(None,'','UNKNOWN'):reasons.append('GENERATION_MISSING:'+name)
        elif canonical(a)!=canonical(b):return'FALSE',['GENERATION_MISMATCH:'+name]
    if q.get('unit')and f.get('unit')!=q['unit']:return'FALSE',['DIFFERENT_TARGET_UNIT']
    if q.get('measurement_window')and pred not in INDEPENDENT_FACTS:
        if not f.get('measurement_window'):reasons.append('WINDOW_MISSING')
        elif canonical(f['measurement_window'])!=canonical(q['measurement_window']):return'FALSE',['DIFFERENT_OBSERVATION_WINDOW']
    if f.get('_condition','TRUE')!='TRUE':reasons.append('QUERY_CONDITION_UNKNOWN')
    return('UNKNOWN',reasons)if reasons else('TRUE',[])

def qualify_records(rows,q,conditions=None):
    groups=collections.defaultdict(list);active=collections.defaultdict(set);rejected=collections.defaultdict(list)
    requirements=q.get('evidence_requirement',[])
    for row in rows:
        if conditions and conditions.get(row['id'])=='FALSE':continue
        for f in facts_for(row):
            f['_condition']=(conditions or{}).get(row['id'],'TRUE')
            e,why=admissible(f,q)
            if e=='FALSE':rejected[row['id']].extend(why);continue
            ck=canonical(cohort(row));groups[ck].append((f,e,why));active[ck].add(row['id'])
    output={};proofs=[]
    for ck,entries in groups.items():
        states={};used=[];blockers=[]
        for req in requirements:
            pred=ALIASES.get(req,req);records=[(f,e,why)for f,e,why in entries if ALIASES.get(f.get('predicate'),f.get('predicate'))==pred]
            yes=[f for f,e,why in records if e=='TRUE'and f['value']=='TRUE'];no=[f for f,e,why in records if e=='TRUE'and f['value']=='FALSE']
            if yes and no:states[req]='UNKNOWN';blockers.append('CONFLICT:'+pred)
            elif yes:states[req]='TRUE';used.extend(f['certificate_id']for f in yes)
            elif no:states[req]='FALSE';used.extend(f['certificate_id']for f in no)
            else:states[req]='UNKNOWN';blockers.append('MISSING_OR_INELIGIBLE:'+pred)
            blockers.extend(reason for f,e,why in records if e=='UNKNOWN'for reason in why)
        p=dict(anchor=digest(json.loads(ck)),cohort=json.loads(ck),value=conjunction(states.values()),eligible='TRUE',predicates=states,blockers=sorted(set(blockers)),used_certificate_ids=sorted(set(used)),contributing_record_ids=sorted(active[ck]),rejected=[])
        proofs.append(p)
        for rid in active[ck]:output[rid]=copy.deepcopy(p)
    for row in rows:
        rid=row['id']
        if rid not in output:output[rid]=dict(value='UNKNOWN',eligible='FALSE',predicates={},blockers=[],rejected=sorted(set(rejected[rid])),anchor=cohort_digest(row))
        output[rid].update(record_id=rid,F_key=row['F_key'],V_key=row.get('V_key'),native_uid=row.get('native_uid'),event_id=row.get('event_id'),source=row['source'],measurement_window=row['raw'].get('measurement_window'),epoch_key=digest(row['raw'].get('original_epoch',{})),unit=row['raw'].get('unit'))
    return output
