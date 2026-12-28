"""Projection-scoped region coverage; never transfers F/V/Native qualifications."""
from domains import *
from ingest import normalize_region
MAX_CELLS=8192
AXES={'F_CONFIGURATION','DECLARED_APPLICATION_SCOPE','OBSERVED_EFFECT'}
def region(constraints,quantifier='FORALL',axis='F_CONFIGURATION',**meta):
 return {'constraints':constraints,'quantifier':quantifier,'axis':axis,'joint_semantics':'EXPLICIT_PRODUCT_DECLARATION',**meta}
def source(constraints,axis='F_CONFIGURATION',**meta):return region(constraints,'INSTANCE',axis,**meta)
def union_region(clauses,quantifier='FORALL',axis='F_CONFIGURATION',**meta):
 return {'clauses':clauses,'quantifier':quantifier,'axis':axis,'joint_semantics':'EXPLICIT_FINITE_UNION',**meta}
def singleton_or_missing(c):
 if c.get('kind')=='unknown':return True
 if c.get('kind')=='enum':return len(c.get('values',[]))==1
 if c.get('kind')=='interval':
  try:
   lo,hi=numeric(c);return lo==hi and c.get('left_closed',True) and c.get('right_closed',True)
  except (ValueError,TypeError,ZeroDivisionError):return False
 return False
def _eligible(q,s):
 if q.get('axis') not in AXES or s.get('axis')!=q.get('axis'):return False,'AXIS_MISMATCH'
 if s.get('joint_semantics')!='EXPLICIT_PRODUCT_DECLARATION' or s.get('unresolved_joint_predicate'):return False,'SOURCE_COUPLING_NOT_MODELED'
 if q['axis']=='F_CONFIGURATION' and any(c.get('kind')=='path' for r in [q,s] for c in r['constraints'].values()):
  return False,'PATTERN_DOMAIN_REQUIRES_APPLICATION_AXIS_ENCODE_SELECTOR_STRING_AS_ENUM_FOR_CONFIGURATION'
 if q['axis']=='F_CONFIGURATION' and s.get('evidence_kind')=='GENERATED_COMPLETE_F' and any(not singleton_or_missing(c) for c in s['constraints'].values()):
  return False,'COMPLETE_F_IS_A_CONFIGURATION_POINT_NOT_SYMBOLIC_FAMILY'
 if q['axis']=='DECLARED_APPLICATION_SCOPE':
  for k in ['snapshot','dialect_source']:
   if not q.get(k) or q.get(k)!=s.get(k):return False,'SCOPE_OR_DIALECT_PROVENANCE_UNKNOWN'
 if q['axis']=='OBSERVED_EFFECT':
  for k in ['F_content_key','V_content_key','Native_UID','observation_ref']:
   if not q.get(k) or q.get(k)!=s.get(k):return False,'EXACT_EVENT_SCOPE_NOT_PROVEN'
 return True,None
def _project(s,keys):return {k:s['constraints'].get(k,unknown('SOURCE_FIELD_MISSING')) for k in keys}
def point_membership(values,constraints):
 vals={k:'UNKNOWN' if values.get(k) is None else member(values[k],c) for k,c in constraints.items()}
 return ('FALSE' if 'FALSE' in vals.values() else 'UNKNOWN' if 'UNKNOWN' in vals.values() else 'TRUE'),vals
def infer(q,sources,method='typed'):
 if 'clauses' in q:return infer_union(q,sources,method)
 q=normalize_region(q);sources=[normalize_region(s) for s in sources]
 keys=sorted(q['constraints']); eligible=[];blocked=[]
 for s in sources:
  ok,reason=_eligible(q,s)
  if ok:eligible.append(s)
  else:blocked.append(reason)
 result={'relation':'UNKNOWN','axis':q.get('axis'),'quantifier':q.get('quantifier','UNKNOWN'),
  'projection':keys,'source_count':len(sources),'eligible_count':len(eligible),'blocked':sorted(set(blocked)),
  'identity_policy':'No F identity or F/V/Native qualification is changed',
  'geometry':{},'proof_method':method,'physical_effect_inherited':False,
  'witness_evidence_kinds':sorted({s.get('evidence_kind','SYMBOLIC_DECLARATION_OR_EXPLICIT_TEST_REGION') for s in eligible}),
  'physical_effect_success':'NOT_INFERRED_FROM_SET_RELATION',
  'legality':'INPUT_TYPED_DOMAIN_ASSUMPTION_NOT_DECIDED_BY_THIS_RELATION_ENGINE'}
 if q.get('joint_semantics')!='EXPLICIT_PRODUCT_DECLARATION' or q.get('unresolved_joint_predicate'):
  result['reason']='QUERY_COUPLING_NOT_MODELED_NO_CARTESIAN_COMPLETION_ALLOWED';return result
 for c in q['constraints'].values():
  if c.get('kind')=='enum' and not c.get('values'):
   result['reason']='EMPTY_QUERY_DOMAIN_NOT_A_DISCOVERY_OBLIGATION';return result
  if c.get('kind')=='interval':
   try:
    lo,hi=numeric(c)
    if hi<lo or hi==lo and not(c.get('left_closed',True) and c.get('right_closed',True)):
     result['reason']='EMPTY_QUERY_DOMAIN_NOT_A_DISCOVERY_OBLIGATION';return result
   except (ValueError,TypeError,ZeroDivisionError):
    result['reason']='NUMERIC_DOMAIN_NOT_SUPPORTED';return result
  if c.get('kind')=='path':
   atoms,err=partition(c,[])
   if err or not atoms:
    result['reason']=err or 'EMPTY_ROOTED_PATH_QUERY_DOMAIN';return result
 if not keys or not eligible:
  result['reason']='NO_ELIGIBLE_EVIDENCE_OR_EMPTY_PROJECTION';return result
 qc=q['constraints'];ps=[_project(s,keys) for s in eligible]
 complete_witnesses=[s for s,p in zip(eligible,ps) if s.get('evidence_kind') in ['GENERATED_COMPLETE_F','COMPLETE_F_DECLARATION'] and all(relation(qc[k],p[k])['overlap']=='TRUE' for k in keys)]
 result['full_F_witness_source_keys']=[s['F_content_key'] for s in complete_witnesses if s.get('F_content_key')]
 result['witness_basis']='COMPLETE_F_SOURCE_DECLARATION_ONLY_NO_PHYSICAL_QUALIFICATION' if complete_witnesses and q['axis']=='F_CONFIGURATION' else 'SYMBOLIC_REGION_INTERSECTION_ONLY_NOT_A_FULL_F_PAYLOAD_WITNESS'
 # Equality is semantic domain equality only; the raw F hashes remain different if their payloads differ.
 exact=any(all(relation(qc[k],p[k])['subset']=='TRUE' and relation(p[k],qc[k])['subset']=='TRUE' for k in keys) for p in ps)
 if method=='exact':
  exact=any(all(digest(canonical(qc[k]))==digest(canonical(p[k])) and qc[k]['kind']!='unknown' for k in keys) for p in ps)
  geom={'full':'TRUE' if exact else 'UNKNOWN','overlap':'TRUE' if exact else 'UNKNOWN'}
 elif method=='structural':
  # Reasonable point/set/range comparator. It keeps ALL supplied D1/D2 fields,
  # but treats unequal patterns as opaque and cannot prove joint union containment.
  exact=any(all(digest(canonical(qc[k]))==digest(canonical(p[k])) and qc[k]['kind']!='unknown' for k in keys) for p in ps)
  full=False;overlap=False;all_disjoint=True;undecided=False;single_not_full=False
  for p in ps:
   rs=[]
   for k in keys:
    a,b=qc[k],p[k]
    if (a['kind']=='path' or b['kind']=='path') and digest(canonical(a))!=digest(canonical(b)):r={'subset':'UNKNOWN','overlap':'UNKNOWN'}
    else:r=relation(a,b)
    rs.append(r)
   dis=any(r['overlap']=='FALSE' for r in rs)
   all_disjoint &= dis
   overlap |= all(r['overlap']=='TRUE' for r in rs)
   full |= all(r['subset']=='TRUE' for r in rs)
   single_not_full |= len(ps)==1 and any(r['subset']=='FALSE' for r in rs)
   undecided |= not dis and any(r['overlap']=='UNKNOWN' for r in rs)
  geom={'full':'TRUE' if full else 'FALSE' if single_not_full or all_disjoint else 'UNKNOWN','overlap':'TRUE' if overlap else 'FALSE' if all_disjoint else 'UNKNOWN'}
 else:
  # Remove provably disjoint sources before partitioning. Missing fields stay unknown.
  ps=[p for p in ps if not any(relation(qc[k],p[k])['overlap']=='FALSE' for k in keys)]
  if not ps:geom={'full':'FALSE','overlap':'FALSE','cells':0}
  else:
   dims=[];error=None
   for k in keys:
    atoms,err=partition(qc[k],[p[k] for p in ps])
    if err:error=f'{k}:{err}';break
    dims.append(atoms)
   total=1
   for d in dims:total*=len(d)
   if error or total>MAX_CELLS:
    # A containing single source still proves coverage for a query with unbounded predicates.
    inside=any(all(relation(qc[k],p[k])['subset']=='TRUE' for k in keys) for p in ps)
    hit=any(all(relation(qc[k],p[k])['overlap']=='TRUE' for k in keys) for p in ps)
    geom={'full':'TRUE' if inside else 'UNKNOWN','overlap':'TRUE' if inside or hit else 'UNKNOWN','reason':error or 'PRODUCT_CELL_LIMIT'}
   else:
    counts=collections.Counter();residual=None;witness=None
    for cell in itertools.product(*dims):
     # A SINGLE source must contain all coordinates. Marginal union is unsound.
     membership=[]
     for i in range(len(ps)):
      v=[a['membership'][i] for a in cell]
      membership.append('FALSE' if 'FALSE' in v else 'UNKNOWN' if 'UNKNOWN' in v else 'TRUE')
     status='COVERED' if 'TRUE' in membership else 'UNDECIDED' if 'UNKNOWN' in membership else 'UNCOVERED'
     counts[status]+=1
     val={k:a['value'] for k,a in zip(keys,cell)}
     if status=='COVERED' and witness is None:witness=val
     if status=='UNCOVERED' and residual is None:residual=val
    geom={'full':'FALSE' if counts['UNCOVERED'] else 'UNKNOWN' if counts['UNDECIDED'] else 'TRUE',
     'overlap':'TRUE' if counts['COVERED'] else 'UNKNOWN' if counts['UNDECIDED'] else 'FALSE',
     'cells':total,'cell_counts':dict(counts),'witness':witness,'uncovered_counterexample':residual}
 result['geometry']=geom
 quant=q.get('quantifier','UNKNOWN')
 if quant not in ['EXISTS','FORALL','INSTANCE']:
  result['reason']='QUANTIFIER_NOT_DECLARED';return result
 if geom['overlap']=='FALSE' and not blocked:result['relation']='DISJOINT'
 elif exact:result['relation']='EXACT_MATCH'
 elif quant=='EXISTS' and geom['overlap']=='TRUE':result['relation']='WITNESS'
 elif geom['full']=='TRUE':result['relation']='FULL_COVERAGE'
 elif geom['overlap']=='TRUE' and geom['full']=='FALSE' and not blocked:result['relation']='PARTIAL_COVERAGE'
 result['is_existential_witness']=geom['overlap']=='TRUE'
 result['is_full_region_coverage']=geom['full']=='TRUE'
 if blocked and result['relation']=='UNKNOWN':result['reason']='SOME_EVIDENCE_OUTSIDE_PROVEN_SCOPE'
 return result

def infer_union(q,sources,method):
 # A finite union expresses real coupling without inventing all cross-products.
 if not q.get('clauses') or q.get('joint_semantics')!='EXPLICIT_FINITE_UNION':
  return {'relation':'UNKNOWN','geometry':{},'reason':'UNDECLARED_OR_EMPTY_JOINT_REGION','physical_effect_inherited':False}
 for clause in q['clauses']:
  if clause.get('axis',q.get('axis'))!=q.get('axis') or any(clause.get(k,q.get(k))!=q.get(k) for k in ['snapshot','dialect_source']):
   return {'relation':'UNKNOWN','geometry':{},'reason':'MIXED_AXES_OR_SNAPSHOTS_IN_JOINT_QUERY','physical_effect_inherited':False}
 rs=[]
 for clause in q['clauses']:
  child={**{k:v for k,v in q.items() if k not in ['clauses','joint_semantics']},**clause,'quantifier':'FORALL'}
  rs.append(infer(child,sources,method))
 full='TRUE' if all(r['geometry'].get('full')=='TRUE' for r in rs) else 'FALSE' if any(r['geometry'].get('full')=='FALSE' for r in rs) else 'UNKNOWN'
 overlap='TRUE' if any(r['geometry'].get('overlap')=='TRUE' for r in rs) else 'FALSE' if all(r['geometry'].get('overlap')=='FALSE' for r in rs) else 'UNKNOWN'
 rel='UNKNOWN';quant=q.get('quantifier','UNKNOWN')
 if quant in ['EXISTS','FORALL','INSTANCE']:
  if overlap=='FALSE':rel='DISJOINT'
  elif quant=='EXISTS' and overlap=='TRUE':rel='WITNESS'
  elif full=='TRUE':rel='FULL_COVERAGE'
  elif full=='FALSE' and overlap=='TRUE':rel='PARTIAL_COVERAGE'
 return {'relation':rel,'axis':q.get('axis'),'quantifier':quant,'joint_semantics':'EXPLICIT_FINITE_UNION',
  'geometry':{'full':full,'overlap':overlap,'clause_count':len(rs),
   'uncovered_counterexample':next((r['geometry'].get('uncovered_counterexample') for r in rs if r['geometry'].get('full')=='FALSE'),None)},
  'clause_proofs':rs,'physical_effect_inherited':False,'identity_policy':'F identities preserved; finite DNF is a query region only.'}

def frontier(result):
 r=result['relation']
 if r in ['EXACT_MATCH','FULL_COVERAGE']:return {'next':'AVOID_DUPLICATE_IN_THIS_PROJECTION','may_delete_original_F':False}
 if r=='WITNESS':return {'next':'EXISTENTIAL_GOAL_HAS_WITNESS_NOT_ALL_F_COVERED','may_delete_original_F':False}
 if r=='PARTIAL_COVERAGE':return {'next':'REFINE_PROVEN_RESIDUAL','counterexample':result['geometry'].get('uncovered_counterexample'),'may_delete_original_F':False}
 if r=='DISJOINT':return {'next':'RETAIN_SEPARATE_CONSTRUCTION_OBLIGATION','may_delete_original_F':False}
 return {'next':'RETAIN_UNKNOWN_AND_REQUEST_MISSING_CONSTRAINT_OR_EVIDENCE','may_delete_original_F':False}
