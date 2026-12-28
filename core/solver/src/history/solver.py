"""Qualified historical joint query, typed point-union geometry and symbolic residual.

The qualification and geometry axes are separate. No LLM or evaluator imports.
"""
import sys, copy, itertools, time, collections
from .common import ROOT, digest, canonical, getpath, conjunction, disjunction
from .evidence import qualify_records
from . import VERSION

ABSENT=object()
def condition(row,k,spec):
    _,d=backend();value=lookup(row,k)
    if value is ABSENT:return 'UNKNOWN' if spec.get('kind')=='unknown' else 'FALSE'
    return 'UNKNOWN' if value is None else d.member(value,spec)

def backend():
    p = str(ROOT / 'vendor/geometry')
    if p not in sys.path: sys.path.insert(0, p)
    import engine, domains
    return engine, domains

def domain(spec):
    _, d = backend()
    if not isinstance(spec, dict) or 'kind' not in spec: return d.eq(spec)
    return spec

def lookup(row, name):
    if name.startswith('F.') or name.startswith('V.') or name.startswith('original_epoch.'):
        return getpath(row['raw'], name)
    if name in row['projection'].get('known_absent_parameters',[]):return ABSENT
    return row['projection'].get(name)

def test_expr(expr, row, member=None):
    """Three-valued predicate AST. All member predicates share one container binding."""
    if not expr: return 'TRUE'
    _, d = backend()
    if 'all' in expr: return conjunction(test_expr(x, row, member) for x in expr['all'])
    if 'any' in expr: return disjunction(test_expr(x, row, member) for x in expr['any'])
    if 'not' in expr: return {'TRUE':'FALSE','FALSE':'TRUE','UNKNOWN':'UNKNOWN'}[test_expr(expr['not'], row, member)]
    if 'target_member' in expr:
        m = expr['target_member']; bs = row['projection'].get('target_members', [])
        selected = [b for b in bs if b.get('role') == m.get('role', 'source')]
        return disjunction(test_expr(m['where'], row, b) for b in selected) if selected else 'UNKNOWN'
    if 'field' not in expr: return 'UNKNOWN'
    v = getpath(member, expr['field']) if member is not None else lookup(row, expr['field'])
    if v is ABSENT:return 'UNKNOWN' if domain(expr.get('domain')).get('kind')=='unknown' else 'FALSE'
    if v is None: return 'UNKNOWN'
    if 'equals_field' in expr:
        other = lookup(row, expr['equals_field'])
        return 'UNKNOWN' if other is None else 'TRUE' if canonical(v)==canonical(other) else 'FALSE'
    if 'contains' in expr:
        return 'TRUE' if isinstance(v, list) and expr['contains'] in v else 'FALSE' if isinstance(v, list) else 'UNKNOWN'
    return d.member(v, domain(expr.get('domain')))

def point_domain(v, spec):
    _, d = backend()
    if v is None: return d.unknown('HISTORICAL_PROJECTION_FIELD_MISSING')
    if spec.get('kind') == 'interval':
        if not isinstance(v, (int, float)) or isinstance(v, bool): return d.unknown('NUMERIC_SCHEMA_NOT_MAPPED')
        # Projection coordinates use canonical ms; the query's seconds are converted by Solver.
        unit = 'ms' if spec.get('unit') in ['ms','s','us','ns'] else spec.get('unit')
        return d.interval(v, v, dtype=spec.get('dtype','number'), unit=unit)
    return d.eq(v)

class ScanSolver:
    def __init__(self, space):
        self.space = space; self.cache = {}; self.cache_hits = 0; self.cache_invalidations = 0; self._rev = -1; self._snapshot = None
    def _sync(self):
        if self._rev != self.space.revision:
            self.cache_invalidations += len(self.cache); self.cache.clear()
            self._snapshot = self.space.snapshot; self._rev = self.space.revision
    def query(self, query):
        if 'requirements' in query or 'instances' in query:
            return self.query_facts(query)
        self._sync(); key = digest(dict(query=query, snapshot=self._snapshot, version=VERSION))
        if key in self.cache:
            self.cache_hits += 1
            result = copy.deepcopy(self.cache[key]); result['cache_hit'] = True; return result
        start = time.perf_counter(); result = self._query(copy.deepcopy(query))
        result.update(query_key=key, snapshot=self._snapshot, revision=self._rev,
                      seconds=time.perf_counter()-start, cache_hit=False,
                      legality='NOT_INFERRED', physical_authority=False, point_evidence_extrapolated=False,
                      current_runtime_admission='UNKNOWN_REQUIRES_FRESH_CHECK')
        self.cache[key] = copy.deepcopy(result); return result
    def query_facts(self, query):
        """EvidenceJoint-compatible input through the actual record solver.

        Boolean closure alone is insufficient: callers must bind a snapshot.
        """
        q=copy.deepcopy(query)
        if 'instances' in q:
            self._sync();start=time.perf_counter()
            common=dict(query=q,query_key=digest(dict(query=q,snapshot=self._snapshot,version=VERSION)),snapshot=self._snapshot,revision=self._rev,cache_hit=False,legality='NOT_INFERRED',physical_authority=False,point_evidence_extrapolated=False,current_runtime_admission='UNKNOWN_REQUIRES_FRESH_CHECK',witnesses=[],refutations=[],uncertain=[],rejected=[],reasons=[],qualification_semantics='PREDICATE_COHORT_JOINT_1.2')
            if q.get('quantifier_status','KNOWN')!='KNOWN' or q.get('quantifier') not in ['EXISTS','FORALL']:
                return dict(common,value='UNKNOWN',instance_proofs=[],seconds=time.perf_counter()-start,**{'reasons':['QUANTIFIER_UNKNOWN']})
            proofs=[]
            for point in q['instances']:
                point=dict(point)
                if 'closure_snapshot' not in point and 'closure_snapshot' in q:point['closure_snapshot']=q['closure_snapshot']
                proofs.append(self.query_facts(point))
            values=[p['value'] for p in proofs]
            common.update(value=disjunction(values) if q['quantifier']=='EXISTS' else conjunction(values),instance_proofs=proofs,scope='EXPLICIT_FINITE_FACT_INSTANCES',seconds=time.perf_counter()-start,residual=dict(kind='EXPLICIT_FINITE_FACT_INSTANCES',proven_covered=[i for i,v in enumerate(values)if v=='TRUE'],proven_residual=[i for i,v in enumerate(values)if v=='FALSE'],unknown=[i for i,v in enumerate(values)if v=='UNKNOWN']))
            for name in ['witnesses','refutations','uncertain','rejected']:common[name]=[r for p in proofs for r in p.get(name,[])]
            return common
        requirements=q.pop('requirements',q.get('evidence_requirement',[]))
        q.update(evidence_requirement=requirements,quantifier='EXISTS',quantifier_status='KNOWN',query_scope='INSTANCE',evidence_scope='SOURCE_LINKED_FACTS')
        if q.get('F_key'):q['constraints']={**q.get('constraints',{}),'F_content_key':{'kind':'enum','values':[q['F_key']]}}
        return self.query(q)
    def _query(self, q):
        engine, d = backend()
        base = dict(query=q, value='UNKNOWN', witnesses=[], refutations=[], uncertain=[], rejected=[], reasons=[])
        if q.get('quantifier_status') != 'KNOWN' or q.get('quantifier') not in ['EXISTS','FORALL']:
            base['reasons'] = ['QUANTIFIER_UNKNOWN']; return base
        if q.get('query_scope') not in ['INSTANCE','REGION']:
            base['reasons'] = ['QUERY_SCOPE_UNSPECIFIED']; return base
        if not q.get('evidence_requirement'):
            base['reasons'] = ['EVIDENCE_REQUIREMENT_UNSPECIFIED']; return base
        projections=q.get('contract_projections',[])
        if not isinstance(projections,list) or any(not isinstance(p,dict) or not isinstance(p.get('predicates',[]),list) for p in projections):
            base['reasons']=['INVALID_CONTRACT_PROJECTIONS'];return base
        # A true closure declaration has to name the exact snapshot; stale closure cannot make FALSE.
        closed = q.get('corpus_closed') is True and q.get('closure_snapshot') == self._snapshot
        cs = {k:domain(v) for k,v in q.get('constraints', {}).items()}
        if q.get('F_key'): cs['F_content_key'] = d.eq(q['F_key'])
        clauses = q.get('clauses') or [dict(constraints=cs)]
        if not cs and not q.get('clauses'):
            base['reasons'] = ['EMPTY_UNSCOPED_QUERY']; return base
        norm = []
        for clause in clauses:
            x = dict(cs); x.update({k:domain(v) for k,v in clause.get('constraints',{}).items()})
            if not x: base['reasons']=['EMPTY_REGION_CLAUSE']; return base
            norm.append(dict(constraints=x))
        keys = sorted({k for c in norm for k in c['constraints']})
        # Every omitted coordinate of a clause is explicitly any, not an invented cross-product of observations.
        for c in norm:
            for k in keys: c['constraints'].setdefault(k,d.any_value())
        lower, possible, refs = [], [], []
        rows = list(self.space.records())
        row_conditions = {r['id']:conjunction([disjunction(conjunction(condition(r,k,spec) for k,spec in c['constraints'].items()) for c in norm),test_expr(q.get('where'),r)]) for r in rows}
        qualifications = qualify_records(rows,q,row_conditions)
        for row in rows:
            state = disjunction(conjunction(condition(row,k,spec) for k,spec in c['constraints'].items()) for c in norm)
            state = conjunction([state, test_expr(q.get('where'), row)])
            if state == 'FALSE': continue
            p = qualifications[row['id']]
            if p['eligible'] == 'FALSE': base['rejected'].append(p); continue
            p['condition_value'] = state
            value = conjunction([p['value'], p['eligible'], state])
            p['joined_value'] = value
            bucket = 'witnesses' if value == 'TRUE' else 'refutations' if p['value'] == 'FALSE' and state == 'TRUE' and p['eligible']=='TRUE' else 'uncertain'
            base[bucket].append(p)
            # Only a complete F can contribute a geometric point. Index-only records block absence.
            if not isinstance(row['raw'].get('F'), dict): continue
            allspec = {k:next(c['constraints'][k] for c in norm if c['constraints'][k]['kind'] != 'any') if any(c['constraints'][k]['kind']!='any' for c in norm) else d.any_value() for k in keys}
            pcs = {k:point_domain(lookup(row,k),allspec[k]) for k in keys}
            s = engine.source(pcs, evidence_kind='GENERATED_COMPLETE_F', F_content_key=row['F_key'])
            if value == 'TRUE': lower.append(s)
            if p['value'] != 'FALSE': possible.append(s)
            refs.append(dict(record_id=row['id'], F_key=row['F_key'], point=pcs, qualification=value))
        def geometry(ss):
            if not ss: return dict(full='FALSE',overlap='FALSE',reason='NO_SOURCE_POINTS')
            if len(norm)==1: query=engine.region(norm[0]['constraints'],q['quantifier'])
            else: query=engine.union_region([engine.region(c['constraints'],'FORALL') for c in norm],q['quantifier'])
            return engine.infer(query,ss,'typed').get('geometry',{})
        lo, hi = geometry(lower), geometry(possible)
        field = 'overlap' if q['quantifier']=='EXISTS' else 'full'
        if q['quantifier']=='EXISTS':
            value='TRUE' if base['witnesses'] else 'UNKNOWN' if base['uncertain'] else 'FALSE' if closed else 'UNKNOWN'
        else:
            value='TRUE' if lo.get(field)=='TRUE' else 'FALSE' if hi.get(field)=='FALSE' and closed else 'UNKNOWN'
            if q.get('where'):
                # Filtering historical points is decidable; universal inference with a new symbolic
                # joint predicate needs its own domain encoding. Never silently drop that predicate.
                value='UNKNOWN'; base['reasons'].append('UNIVERSAL_WHERE_REQUIRES_FINITE_INSTANCE_QUERY_OR_EXPLICIT_DNF')
            if q.get('projection_semantics') != 'EXPLICIT_COORDINATES_OMITTED_FIELDS_EXISTENTIAL':
                value='UNKNOWN'; base['reasons'].append('UNIVERSAL_PROJECTION_SCOPE_NOT_DECLARED')
        if any(c['constraints'][k].get('kind')=='unknown' for c in norm for k in keys):
            value='UNKNOWN'; base['reasons'].append('QUERY_DOMAIN_UNKNOWN')
        # Unsupported/empty numerical or path domains cannot imply a closed-world negative.
        for c in norm:
            for k,spec in c['constraints'].items():
                if spec.get('kind') not in ['enum','interval','any','path','exclude','present','unknown']:
                    value='UNKNOWN'; base['reasons'].append('UNSUPPORTED_DOMAIN:'+k)
                if spec.get('kind') in ['enum','interval','path']:
                    atoms,error=d.partition(spec,[])
                    if error or not atoms:
                        value='UNKNOWN';base['reasons'].append('QUERY_DOMAIN_NOT_DECIDABLE_OR_EMPTY:'+k)
        if q.get('evidence_scope')!='SOURCE_LINKED_FACTS' and any(not isinstance(r['raw'].get('F'),dict) and row_conditions[r['id']]!='FALSE' for r in rows) and value=='FALSE':
            value='UNKNOWN';base['reasons'].append('UNMAPPED_INDEX_ONLY_RECORDS_BLOCK_ABSENCE')
        base.update(value=value, lower_geometry=lo, possible_geometry=hi, projection=keys,
                    scanned_records=len(rows), corpus_closed_effective=closed, source_points=refs,
                    residual=dict(kind='SYMBOLIC_DIFFERENCE', universe=dict(clauses=norm),
                      subtract=dict(kind='FINITE_JOINT_POINT_UNION', points=[r for r in refs if r['qualification']=='TRUE']),
                      unresolved_record_ids=[p['record_id'] for p in base['uncertain']],
                      all_legal_F_retained=True, scope='NOT_A_CONTINUOUS_PHYSICAL_REGION_CERTIFICATE'),
                    interpretation='HISTORICAL_SUPPORT_IN_EXPLICIT_SNAPSHOT_NOT_F_LEGALITY',qualification_semantics='PREDICATE_COHORT_JOINT_1.2')
        if not closed: base['reasons'].append('OPEN_OR_STALE_CORPUS_CANNOT_PROVE_ABSENCE')
        return base
    def finite(self, query, assignments):
        """Explicit finite legal instances, not samples from an unbounded region."""
        proofs=[]
        for a in assignments:
            q=copy.deepcopy(query); q['quantifier']='EXISTS';q['query_scope']='INSTANCE'
            q['constraints']={**q.get('constraints',{}),**{k:domain(v) for k,v in a.items()}}
            proofs.append(self.query(q))
        vals=[p['value'] for p in proofs]
        value=disjunction(vals) if query.get('quantifier')=='EXISTS' else conjunction(vals)
        return dict(value=value, instance_proofs=proofs, points=len(vals), no_continuous_extrapolation=True)
