"""C3 3.7.5: mechanism-neutral decisions, persistent state, historical deterministic execution."""
import collections,copy,json,time
INTERFACE_BUILD='3.7.5.1'
from obligation_semantics import eligible,joint_constraints,task_key,execution_gate,decision_key
import business_contract
LOGICAL=('action','source_service','source_container','peer_service','direction','address_kind')
ACTIONS={'netem':'Network.Netem','bandwidth':'Network.Bandwidth','delay':'Network.Delay','loss':'Network.Loss','duplicate':'Network.Duplicate','corrupt':'Network.Corrupt','partition':'Network.Partition',**{x:x for x in ['DNS.Error','TimeOffset','HTTP.Delay','Resource.CPUStress','Resource.MemoryStress','Resource.ContainerKill','Resource.PodKill','Resource.PodFailure','IO.Delay','IO.Fault','IO.AttrOverride','IO.Mistake']}}
SPECS={
 'netem':dict(delay_ms=[30,80],loss_percent=[10,30],datagrams_per_direction=[256,512],interval_ms=[3,8]),
 'delay':dict(delay_ms=[30,80],datagrams_per_direction=[256,512],interval_ms=[3,8]),
 'loss':dict(loss_percent=[10,30],datagrams_per_direction=[256,512],interval_ms=[3,8]),
 'duplicate':dict(duplicate_percent=[10,30],datagrams_per_direction=[256,512],interval_ms=[3,8]),
 'corrupt':dict(corrupt_percent=[10,30],datagrams_per_direction=[256,512],interval_ms=[3,8]),
 'partition':dict(datagrams_per_direction=[256,512],interval_ms=[3,8]),
 'bandwidth':dict(rate_mbit=[1,8],bytes_per_transfer=[65536,2097152]),
 'Resource.CPUStress':dict(load_percent=[30,60],minimum_active_seconds=[8,12],duration_seconds=[35,60]),
 'Resource.MemoryStress':dict(memory_MiB=[8,32],minimum_active_seconds=[8,12],duration_seconds=[35,60]),
 'Resource.ContainerKill':{},'Resource.PodKill':{},'Resource.PodFailure':{},
 'DNS.Error':dict(qname='exact FQDN of existing service',control_qname='distinct existing service FQDN'),
 'TimeOffset':dict(offset_seconds='integer +/-10..30',observer_type='HTTP_DATE | VALKEY_TIME',port=[1,65535],path='HTTP_DATE: exact absolute HTTP path; VALKEY_TIME: / or TIME (unused HTTP placeholder)'),
 'HTTP.Delay':dict(port=[1,65535],method='HTTP method',path='target-local plaintext path; match owned public request',delay_ms=[200,200],qualifying_step=[0,1]),
 'IO.Delay':dict(file_path='exact path',mount_path='exact mounted directory',delay_ms=[20,200]),
 'IO.Fault':dict(file_path='exact path',mount_path='exact mounted directory',errno=[1,133]),
 'IO.AttrOverride':dict(file_path='exact path',mount_path='exact mounted directory',permission=[384,420]),
 'IO.Mistake':dict(file_path='exact path',mount_path='exact mounted directory')}
def logical_constraints(f):
 return {k:f[k]for k in LOGICAL if f.get(k)not in [None,'NOT_APPLICABLE']}
def projection_compatibility(expected,actual):
 """A declared component may be one of multiple real Service selectors.

 This check validates the composed target; it never changes C2's scalar
 UNKNOWN, removes an alias or supplies an independently unique mapping.
 """
 ambiguous={}
 for k,v in expected.items():
  if actual.get(k)==v:continue
  if k in ['source_service','peer_service']and actual.get(k)is None and v in actual.get(k+'s',[]):
   ambiguous[k]=dict(declared_component=v,all_matching_services=actual[k+'s'],scalar_state='UNKNOWN')
  else:return False,ambiguous
 return True,ambiguous
def validate_decision(a,candidates,principal=None):
 if not isinstance(a,dict):raise ValueError('DECISION_OBJECT_REQUIRED')
 if a.get('decision')=='finish':
  if set(a)!={'decision','rationale'} or not isinstance(a['rationale'],str):raise ValueError('FINISH_SCHEMA')
  return copy.deepcopy(a)
 required={'decision','candidate_id','purpose','parameters','business_requests','hypothesis','rationale'}
 if set(a)!=required or a['decision']!='explore':raise ValueError('EXPLORE_EXACT_SCHEMA')
 if a['candidate_id']not in candidates:raise ValueError('UNKNOWN_CANDIDATE_ID')
 c=candidates[a['candidate_id']];act=c['fields']['action']
 if a['purpose']not in ['residual','outside','joint','uncertainty']:raise ValueError('PURPOSE_ENUM')
 if a['purpose']=='residual'and c['domain']!='fixed' or a['purpose']=='outside'and c['domain']!='outside':raise ValueError('DOMAIN_MISMATCH')
 if a['purpose']not in c.get('eligible_purposes',[a['purpose']]):raise ValueError('PURPOSE_NOT_ELIGIBLE_FOR_C2_STATE')
 for k in ['hypothesis','rationale']:
  if not isinstance(a[k],str)or not 20<=len(a[k])<=1200:raise ValueError('REASONING_BOUND')
 p=a['parameters'];spec=SPECS[act]
 if not isinstance(p,dict)or set(p)!=set(spec):raise ValueError('EXACT_PARAMETER_FIELDS:'+str(spec))
 for k,b in spec.items():
  if isinstance(b,list):
   if type(p[k])is not int or not b[0]<=p[k]<=b[1]:raise ValueError('INTEGER_BOUND:'+k)
  elif not isinstance(p[k],str)and k!='offset_seconds':raise ValueError('STRING_FIELD:'+k)
 if act=='TimeOffset'and(type(p['offset_seconds'])is not int or not 10<=abs(p['offset_seconds'])<=30 or p['observer_type']not in ['HTTP_DATE','VALKEY_TIME']):raise ValueError('CLOCK_PARAMETERS')
 if act=='TimeOffset':
  from clock_observer_parameters import adapt
  adapt(p)
 if act=='DNS.Error':
  import re
  if p['qname']==p['control_qname']or not all(re.fullmatch(r'[a-z0-9-]+\.otel-demo\.svc\.cluster\.local',p[k])for k in spec):raise ValueError('DISTINCT_SERVICE_FQDNS')
 req=a['business_requests']
 if not isinstance(req,list)or not 1<=len(req)<=2:raise ValueError('BUSINESS_BATCH_1_TO_2')
 for r in req:
  if not isinstance(r,dict)or set(r)-{'method','path','body','headers'}or not {'method','path'}<=set(r)or r['method']not in ['GET','HEAD','POST','PUT','PATCH','DELETE']or not isinstance(r['path'],str)or not r['path'].startswith('/'):raise ValueError('BUSINESS_REQUEST_SCHEMA')
 if act=='HTTP.Delay'and p['qualifying_step']>=len(req):raise ValueError('QUALIFYING_STEP_OUTSIDE_W')
 if principal is not None:business_contract.validate(req,principal)
 if principal is not None:
  import business_http
  for r in req:
   try:business_http.validate(r['method'],r['path'],r.get('body'),r.get('headers',{}),principal)
   except AssertionError as e:raise ValueError('BUSINESS_W_PUBLIC_CONTRACT:'+str(e))from e
 return copy.deepcopy(a)

def install(online,base,study):
 from core_util import append,digest,read,write,utc
 from historical_c2.schema import project
 from incremental_c2 import IncrementalC2
 from fault_agent_v3.protocol import task
 from semantic_workload import SemanticView
 import extended_tools
 extended_tools.install()
 class DecisionManager:
  def __init__(self,d):
   self.d=d;self.semantic_space=SemanticView(d.history.space);self.solver=IncrementalC2(self.semantic_space);self.query_cache={};self.memory=[];self.attempted=set();self.offered={};self.candidates=[];self.passive=[];self.c1=None;self.revision=None;self.io_inventory=[];self.observed_products=[]
  def call(self,name,args,optional=False):
   before_receipts=len(self.d.tools.receipts)
   if name=='execute_fault':
    import public_tools
    dispatch=public_tools.ADAPTER/'dynamic_real/dispatches'
    before_dispatches=set(dispatch.glob('*.result.json'))
   try:row=self.d.tools.invoke(name,args)
   except BaseException as ex:
    returned=[r for r in self.d.tools.receipts[before_receipts:]if r.get('tool')==name and r.get('arguments')==args]
    if name=='execute_fault'and len(returned)==1 and returned[0].get('ok')and returned[0]['result'].get('native_created'):
     row=returned[0];result=row['result'];op=result['operation_id']
     if not self.d.history.space.db.execute('SELECT count(*) FROM records WHERE event_id=? AND batch=?',(op,'own_new_native')).fetchone()[0]:self.d.after_tool(row)
     append(self.d.out/'C3_RETURNED_NATIVE_THEN_BUSINESS_GATE_FAILED.jsonl',dict(at=utc(),operation_id=op,raw_tool_receipt=row['evidence_id'],physical_recovery_closed=result.get('recovery_closed'),business_recovery_closed=False,error=type(ex).__name__+':'+str(ex),original_failure_preserved=True))
     a,c,meta=self.pending_native
     self.remember(a,c,result,**meta,business_recovery_closed=False,post_native_exception=str(ex),logical_after=self.query(c['fields'])['value'])
    raise
   self.d.after_tool(row)
   append(self.d.out/'C3_DELEGATED_ACTIONS.jsonl',dict(at=utc(),macro_turn=self.d.turn,decision_id=self.d.decision_id,tool=name,arguments=args,evidence_id=row['evidence_id'],ok=row['ok'],authority='DETERMINISTIC_C3_DELEGATION'))
   if not row['ok']:
    if optional:return dict(status='UNKNOWN',read_error=row['result'],qualified_pod_uids=[])
    if name=='execute_fault':
     # Preserve a returned physical result even when later certificate/history
     # adaptation fails. This is memory, never a replacement successful receipt.
     pending_a,pending_c,pending_meta=self.pending_native
     physical=[]
     for path in set(dispatch.glob('*.result.json'))-before_dispatches:
      raw_result=read(path)
      if raw_result.get('F_id')==pending_meta['F_id']and raw_result.get('V_id')==pending_meta['V_id']and raw_result.get('native_created')is True:physical.append((path,raw_result))
     if len(physical)==1:
      path,raw_result=physical[0]
      self.remember(pending_a,pending_c,raw_result,**pending_meta,post_native_exception=row['result'],history_feedback='UNCONFIRMED_AFTER_TOOL_FAILURE',physical_result_source=str(path))
      append(self.d.out/'C3_POST_NATIVE_INTERFACE_FAILURES.jsonl',dict(at=utc(),operation_id=raw_result['operation_id'],physical_result_source=str(path),original_failed_receipt=row['evidence_id'],history_not_inferred=True))
    raise RuntimeError('DELEGATED_TOOL_FAILED:'+name+':'+str(row['result'])[:700])
   return row['result']
  def topology(self):return read(self.d.out/'LATEST_PUBLIC_TOPOLOGY.json')
  def boot(self):
   if self.c1:return
   self.call('topology',{});self.c1=self.call('construct_fault_space',{'limit':1})
   for a in ACTIONS.values():self.call('mechanism',{'action':a})
   self.io_inventory=self.call('io_inventory',{})['mounts']
   products=self.call('entry_http_call',dict(method='GET',path='/api/products'),optional=True)
   try:
    body=products.get('body');body=json.loads(body)if isinstance(body,str)else body
    rows=body if isinstance(body,list)else body.get('products',[])if isinstance(body,dict)else[]
    self.observed_products=[dict(id=x['id'],name=x.get('name'),source_trace_id=products.get('trace_id'))for x in rows if isinstance(x,dict)and isinstance(x.get('id'),str)][:12]
   except (ValueError,TypeError):self.observed_products=[]
   for service in ['frontend','frontend-proxy','recommendation','checkout']:self.passive.append(self.call('recent_trace_ops',{'service':service}))
   self.io_generation=digest([(p['pod_uid'],p['containers'])for p in self.topology()['pods']]);self.runtime_native_count=self.d.tools.native_count
   write(self.d.out/'C3_CAPABILITY_DECLARATION.json',dict(version='3.7.5',interface_build=INTERFACE_BUILD,C1='R2 unchanged',C2='1.2.1 unchanged',declared_high_level_mechanisms=list(ACTIONS),retained_unimplemented_historical_mechanisms=['DNS.Random','HTTP.Abort','HTTP.Patch','HTTP.Replace','HTTP.StatusAbort','Resource.CPUThrottling'],declared_but_observer_blocked=['HTTP.Delay'],IO_execution='HISTORICAL_ORIGINAL_MOUNT_FRESH_OPEN_OR_GETATTR_CONDITIONAL',original_runners_reused=True))
  def refresh_runtime(self):
   if getattr(self,'runtime_native_count',0)==self.d.tools.native_count:return
   self.call('topology',{});self.c1=self.call('construct_fault_space',{'limit':1})
   signature=digest([(p['pod_uid'],p['containers'])for p in self.topology()['pods']])
   if signature!=getattr(self,'io_generation',None):self.io_inventory=self.call('io_inventory',{})['mounts'];self.io_generation=signature
   self.runtime_native_count=self.d.tools.native_count;self.revision=None
  def query(self,f):
   cs=logical_constraints(f)if set(f)<=set(LOGICAL)|{'trigger_family'}else dict(f);key=digest([cs,self.d.history.space.snapshot]);hit=key in self.query_cache
   if not hit:self.query_cache[key]=self.solver.query(self.semantic_space.query_args(self.d.history.query_args({'constraints':cs})))
   z=self.query_cache[key];append(self.d.out/'C3_QUERY_AUDIT.jsonl',dict(at=utc(),constraints=cs,snapshot=self.d.history.space.snapshot,cache_hit=hit,value=z['value'],proof_source=self.d.history.adapter.packer.index.put(z)));return z
  def pods(self,service):return[p for p in self.topology()['pods']if p.get('labels',{}).get('app.kubernetes.io/component')==service and p.get('node')!='<CONTROL_NODE>'and p.get('phase')=='Running'and p['containers']and all(c.get('ready')for c in p['containers'])]
  def refresh(self):
   if self.revision==self.d.history.space.revision:return self.candidates
   self.revision=self.d.history.space.revision;scope=read(study/'public/LOGICAL_SCOPE.json');all_fields=[(copy.deepcopy(f),'fixed')for f in scope];fixed={digest(logical_constraints(f))for f in scope};edges=set()
   for s in self.passive:
    for e in s.get('summary',{}).get('service_edges',[]):edges.add((e['source'],e['target']))
   for p in self.topology()['pods']:
    service=p.get('labels',{}).get('app.kubernetes.io/component')
    if not service:continue
    for action in ACTIONS:
     if action in ['netem','delay','loss','bandwidth','duplicate','corrupt','partition']:
      for peer in sorted({t for s,t in edges if s==service}):
       for direction in ['to','from','both']:
        f=dict(action=action,source_service=service,source_container=service,peer_service=peer,direction=direction,address_kind='POD_IP')
        if digest(logical_constraints(f))not in fixed:all_fields.append((f,'outside'))
     else:
      for c in p['containers']:
       f=dict(action=action,source_service=service)
       if action not in ['Resource.PodKill','Resource.PodFailure']:f['source_container']=c['name']
       if digest(logical_constraints(f))not in fixed:all_fields.append((f,'outside'))
   items=[];seen=set()
   for f,domain in all_fields:
    key=digest(logical_constraints(f))
    if key in seen:continue
    seen.add(key);action=f['action'];ps=self.pods(f['source_service']);pp=self.pods(f.get('peer_service'));known=action in ACTIONS
    c1_compatible=known and ACTIONS[action]in self.c1['allowed_target_types'];blocks=[]
    if not c1_compatible:blocks.append('C1_ACTION_NOT_IN_PUBLIC_CONSTRUCTION')
    if not ps:blocks.append('READY_WORKER_TARGET_UNAVAILABLE')
    if action in ['netem','delay','loss','bandwidth','duplicate','corrupt','partition']and not pp:blocks.append('READY_PEER_UNAVAILABLE')
    if action in ['DNS.Error','HTTP.Delay']and ps and len(ps[0]['containers'])!=1:blocks.append('SINGLE_CONTAINER_EFFECT_CONTRACT_NOT_MET')
    io_rows=[r for r in self.io_inventory if any(r['binding']['pod_uid']==p['pod_uid']for p in ps)and r['binding']['container']==f.get('source_container')]
    if action=='HTTP.Delay':blocks.append('HISTORICAL_FIRST_POST_REVOKE_HTTP_OBSERVER_UNQUALIFIED_RETAINED')
    if action.startswith('IO.')and not any(not r['missing_conditions']for r in io_rows):blocks.append('AUDITED_ORIGINAL_MOUNT_PATH_FD_CUSTODY_NOT_BOUND')
    if f['source_service']not in {s['name']for s in self.topology()['services']}or(f.get('peer_service')not in [None,'NOT_APPLICABLE']and f['peer_service']not in {s['name']for s in self.topology()['services']}):blocks.append('C2_LOGICAL_DECLARATION_SERVICE_MAPPING_UNAVAILABLE')
    z=self.query(f);facts=[]
    for p in ps[:1]:
     facts=[dict(name=c['name'],ports=c.get('ports',[]),readiness_http=c.get('readiness_http'),configured_dependencies=c.get('configured_dependencies',[]),configured_resources=c.get('configured_resources',{}))for c in p['containers']]
    items.append(dict(candidate_id='c'+key[:10],fields=f,domain=domain,C2=z['value'],runtime_available=not blocks,attempted=False,eligible_purposes=eligible(z['value'],domain),C1_compatible=c1_compatible,missing_conditions=blocks,public_runtime=facts,original_IO_metadata=[dict(mount=r['mount'],files=r['files'],missing_conditions=r['missing_conditions'])for r in io_rows]if action.startswith('IO.')else[],trace_edge_observed=(f['source_service'],f.get('peer_service'))in edges,proof_source=self.d.history.adapter.packer.index.put(z)))
   self.candidates=items;append(self.d.out/'C3_CANDIDATE_STATE.jsonl',dict(at=utc(),snapshot=self.d.history.space.snapshot,rows=items,oracle_loaded=False,conditions_not_legality_filter=True));return items
  def context(self):
   self.boot();self.refresh_runtime();rows=self.refresh()
   from frontier_view import choose
   chosen=choose(rows,self.memory);counts=collections.Counter(m['fields']['action']for m in self.memory)
   for cc in chosen:
    proof=self.query(cc['fields']);cc['C2_evidence_summary']=dict(value=proof['value'],witnesses=len(proof.get('witnesses',[])),uncertain=len(proof.get('uncertain',[])),blockers=sorted({b for pp in proof.get('uncertain',[])for b in pp.get('blockers',[])})[:8])
    samples=[]
    for pp in (proof.get('witnesses',[])or proof.get('uncertain',[]))[:1]:
     rr=self.d.history.space.get(pp['record_id']);rf=rr['raw'].get('F',{});samples.append(dict(record_id=pp['record_id'],parameters={k:v for k,v in rf.get('P',{}).items()if k not in ['selector','containerNames']},timing=rf.get('D'),workload={k:v for k,v in rf.get('W',{}).items()if k not in ['business_requests','requests']},V_payload_available=isinstance(rr['raw'].get('V'),dict)or'V'in rr.get('resolved_payloads',{}),historical_qualification=pp['value']))
    cc['historical_condition_samples']=samples
   self.offered={x['candidate_id']:x for x in chosen};ops=[dict(service=s['service'],operations=s.get('summary',{}).get('operations',[])[:18],edges=s.get('summary',{}).get('service_edges',[])[:12])for s in self.passive]
   view=dict(protocol='C3_TYPED_GENERAL_EXPLORATION_3.7.5',interface_build=INTERFACE_BUILD,frontier_rule='Show up to three distinct mechanisms per explicit purpose and at least one candidate for every currently executable mechanism, ordered by least attempted purpose and mechanism. Completed structures remain available for other semantic P/D/W conditions. Exact identity-normalized decision repeats are blocked; the catalog remains complete.',business_W_contract=business_contract.public_contract(),goal=self.d.episode['public_goal'],decision_schema=dict(explore=dict(decision='explore',candidate_id='exact offered ID',purpose='residual | outside | joint | uncertainty (must be eligible for candidate)' ,parameters='exact mechanism schema below',business_requests='1..2 explicit public frontend-proxy {method,path,body?,headers?}',hypothesis='20..1200 chars',rationale='20..1200 chars'),finish=dict(decision='finish',rationale='reason')),parameter_schemas={k:SPECS[k]for k in sorted({x['fields']['action']for x in chosen})},candidates=chosen,retained_C2_counts=dict(collections.Counter(x['C2']for x in rows)),retained_condition_counts=dict(collections.Counter(v for x in rows for v in x['missing_conditions'])),mechanism_attempts=dict(counts),persistent_memory_summary=dict(total_decisions=len(self.memory),exact_semantic_attempts=len(self.attempted),purpose_counts=dict(collections.Counter(m['purpose']for m in self.memory)),failed_or_unqualified=[{k:m.get(k)for k in ['fields','purpose','parameters','business_requests','native_created','full_V','reason','error']}for m in self.memory if not m.get('full_V')][-6:]),public_execution_contract_caveats=dict(bandwidth=dict(source='Public composed F.D and V; thresholds remain unchanged',effect_windows=2,serial_transfers=4,maximum_effect_window_seconds=75,minimum_rate_increment_seconds=0.6,maximum_observed_MiB_per_second=0.6,ideal_transfer_seconds='bytes_per_transfer*8/(rate_mbit*1000000); four transfers plus measured transport/observer overhead must fit D; a small payload may not establish the required increment')),C1=dict(component=self.c1['component'],snapshot=self.c1['snapshot'],allowed_target_types=self.c1['allowed_target_types'],required_conditions=self.c1['required_conditions'],actual_scopes=self.c1['actual_scopes']),observed_operations=ops,observed_products=self.observed_products,decision_memory=[{k:m.get(k)for k in ['candidate_id','fields','purpose','parameters','native_created','full_V','reason','error','business_requests','logical_before','logical_after','joint_before','joint_after','investigation_summary','business_recovery_original','environment_repair']}for m in self.memory[-12:]],principal=self.d.tools.principal,budget=dict(native_remaining=self.d.episode['max_native']-self.d.tools.native_count,decisions_remaining=self.d.episode['max_actions']-self.d.turn),strategy='Prioritize complex obligations: joint means a covered logical structure with a proven untested P/D/W combination; uncertainty means inspect the original uncertain evidence, then acquire fresh independent evidence without rewriting history. Also explore fixed residual and valuable outside knowledge. Prefer purposes with fewer attempts. Select reasoning-based workload association. A new UID/principal/F hash never proves a joint gap. Program validates semantics, inspects source records and rechecks C2. No independent evaluation labels or success plans are supplied.',timing='Resource minimum/duration selected explicitly in parameters; other mechanisms retain published historical effect-window or one-shot contracts. Arbitrary trigger changes unsupported and retained, not invented.',service_dns_names=[s['name']+'.otel-demo.svc.cluster.local'for s in self.topology()['services']])
   append(self.d.out/'C3_CONTEXT_AUDIT.jsonl',dict(at=utc(),turn=self.d.turn,bytes=len(json.dumps(view)),source=self.d.history.adapter.packer.index.put(view),memory_records=len(self.memory)));return view
  def remember(self,a,c,result,**extra):
   self.attempted.add(decision_key(logical_constraints(c['fields']),a['purpose'],a['parameters'],a['business_requests'],digest));self.revision=None
   m=dict(decision_id=self.d.decision_id,candidate_id=a['candidate_id'],fields=c['fields'],domain=c['domain'],purpose=a['purpose'],parameters=a['parameters'],business_requests=a['business_requests'],hypothesis=a['hypothesis'],native_created=result.get('native_created'),full_V=result.get('full_V'),local_effect=result.get('local_effect'),recovery_closed=result.get('recovery_closed'),reason=result.get('reason')or result.get('conditions'),error=(result.get('error')or(result.get('raw_result')or{}).get('error')),operation_id=result.get('operation_id'),**extra);self.memory.append(m);write(self.d.out/'C3_DURABLE_DECISION_MEMORY.json',self.memory)
  def execute(self,a,selected):
   if a['decision']=='finish':return self.call('finish',{'conclusion':a['rationale']})
   c=self.offered[a['candidate_id']];f=c['fields'];key=decision_key(logical_constraints(f),a['purpose'],a['parameters'],a['business_requests'],digest);before_proof=self.query(f);before=before_proof['value'];block=execution_gate(before,'UNCOMPOSED',a['purpose'],key in self.attempted)
   if block:return dict(admission_blocked=True,native_created=False,recovery_closed=True,reason=block,legal_F_retained=True)
   investigation=None
   if a['purpose']=='uncertainty':
    ids=sorted({r['record_id']for r in before_proof.get('uncertain',[])})
    details=[]
    for rid in ids[:4]:
     raw_record=self.d.history.call('historical_evidence_get',{'record_id':rid})
     handle=self.d.history.adapter.packer.index.put(raw_record)
     details.append(dict(record_id=rid,source=handle,V_present=isinstance(raw_record.get('payload',{}).get('raw',{}).get('V'),dict)))
    investigation=dict(uncertain_record_ids=ids,source_records_read=details,source_read_limit=4,original_evidence_unchanged=True,conclusion='Historical qualification remains UNKNOWN; fresh cohort evidence may resolve an existential obligation, never retroactively certify the old event.')
    append(self.d.out/'C3_UNCERTAINTY_INVESTIGATIONS.jsonl',dict(at=utc(),candidate_id=c['candidate_id'],**investigation))
   import business_http
   business_contract.validate(a['business_requests'],self.d.tools.principal)
   for req in a['business_requests']:business_http.validate(req['method'],req['path'],req.get('body'),req.get('headers',{}),self.d.tools.principal)
   self.call('topology',{});self.c1=self.call('construct_fault_space',{'limit':1});self.revision=None
   probe=self.call('entry_http_call',a['business_requests'][0]);trace=self.call('attest_trace_instances',{'trace_id':probe['trace_id']},optional=True)
   semantic_probe=business_contract.verify_response(probe,self.d.tools.principal)
   if semantic_probe['value']!='TRUE':
    result=dict(admission_blocked=True,native_created=False,recovery_closed=True,reason='BUSINESS_W_BASELINE_OR_SEMANTICS_NOT_SUCCESSFUL',legal_F_retained=True);self.remember(a,c,result,HTTP_status=probe.get('status'));return result
   ps=self.pods(f['source_service']);ps.sort(key=lambda p:(p['pod_uid']not in trace.get('qualified_pod_uids',[]),p['name']));source=ps[0];sc=f.get('source_container')or source['containers'][0]['name'];b=self.call('bind_target',{'pod_uid':source['pod_uid'],'container':sc});p=copy.deepcopy(a['parameters']);action=f['action'];w=dict(business_requests=a['business_requests'])
   try:
    if action in ['netem','delay','loss','bandwidth','duplicate','corrupt','partition']:
     peers=self.pods(f['peer_service']);peers.sort(key=lambda p:(p['pod_uid']not in trace.get('qualified_pod_uids',[]),p['name']));peer=peers[0];pc=next((z['name']for z in peer['containers']if z['name']==f['peer_service']),peer['containers'][0]['name']);pb=self.call('bind_target',{'pod_uid':peer['pod_uid'],'container':pc});obs=self.call('prepare_network_observer',{'source_binding_id':b['binding_id'],'peer_binding_id':pb['binding_id']});params=dict(observer_id=obs['observer_id'],direction=f['direction'])
     if action=='bandwidth':params['rate']=str(p['rate_mbit'])+'mbit';w['bytes_per_transfer']=p['bytes_per_transfer']
     else:
      for k in ['delay_ms','loss_percent','duplicate_percent','corrupt_percent']:
       if k in p:params[k]=p[k]
      w.update(datagrams_per_direction=p['datagrams_per_direction'],interval_ms=p['interval_ms'])
     proposal=self.call('compose_fault',dict(binding_id=b['binding_id'],action=ACTIONS[action],parameters=params,workload=w))
    elif action=='DNS.Error':proposal=self.call('compose_fault',dict(binding_id=b['binding_id'],action=action,parameters=dict(patterns=[p['qname']]),workload=dict(qname=p['qname'],control_qname=p['control_qname'],business_requests=a['business_requests'])))
    elif action=='TimeOffset':
     from clock_observer_parameters import adapt
     clock_args=adapt(p)
     append(self.d.out/'C3_CLOCK_PARAMETER_ADAPTATIONS.jsonl',dict(at=utc(),submitted=p,effective_tool_arguments=clock_args,HTTP_path_applicability='NOT_APPLICABLE'if p['observer_type']=='VALKEY_TIME'else'APPLICABLE',original_decision_preserved=True,interface_build='3.7.5.1'))
     obs=self.call('observe_clock',dict(binding_id=b['binding_id'],**clock_args));proposal=self.call('compose_fault',dict(binding_id=b['binding_id'],action=action,parameters=dict(offset_seconds=p['offset_seconds']),workload=dict(observer_id=obs['observer_id'],business_requests=a['business_requests'])))
    elif action=='HTTP.Delay':
     q=p.pop('qualifying_step');proposal=self.call('compose_fault',dict(binding_id=b['binding_id'],action=action,parameters=p,workload=dict(requests=a['business_requests'],qualifying_step=q)))
    else:proposal=self.call('compose_extended',dict(binding_id=b['binding_id'],action=action,parameters=p,business_requests=a['business_requests']))
   except RuntimeError as e:
    # Only pre-Native preparation rejection can be retained as a closed conditional gap.
    if not self.d.tools.closed:raise
    result=dict(admission_blocked=True,native_created=False,recovery_closed=True,reason='CONDITIONAL_PREPARATION_BLOCK',error=str(e),legal_F_retained=True);self.remember(a,c,result);return result
   raw=self.d.tools.proposals[proposal['proposal_id']]
   if action in ['DNS.Error','TimeOffset']:assert raw['F']['W']['business_requests']==raw['agent_business_requests']==a['business_requests']
   projection=project(raw['F'],self.topology());logical=logical_constraints(f)
   compatible,mapping_ambiguity=projection_compatibility(logical,projection)
   if not compatible:raise RuntimeError('CANDIDATE_COMPOSE_PROJECTION_MISMATCH:'+str(dict(expected=logical,actual=logical_constraints(projection))))
   if mapping_ambiguity:append(self.d.out/'C3_SERVICE_MAPPING_AMBIGUITIES.jsonl',dict(at=utc(),F_id=raw['F_id'],mapping=mapping_ambiguity,C2_state_not_overridden=True,raw_topology_unchanged=True))
   coarse=self.query(logical);fine=joint_constraints(logical,raw['F']);joint=self.query(fine);block=execution_gate(coarse['value'],joint['value'],a['purpose'],key in self.attempted)
   append(self.d.out/'C3_EXECUTION_PREFLIGHT.jsonl',dict(at=utc(),proposal_id=proposal['proposal_id'],logical_constraints=logical,joint_constraints=fine,logical_value=coarse['value'],joint_value=joint['value'],rejected_redundant=bool(block),block_reason=block,identity_fields_not_novelty=True,agent_selected_business_W=True,agent_selected_timing_parameters=action in ['Resource.CPUStress','Resource.MemoryStress']))
   if block:result=dict(admission_blocked=True,native_created=False,recovery_closed=True,reason=block,legal_F_retained=True)
   else:
    selected['inputs'].update(logical_F_id=raw['F_id'],F=raw['F'],V_id=raw['V_id'])
    # Normal input adaptation: only new records are projected with the exact
    # pre-injection topology. Existing stored historical projections are immutable.
    original_topology=copy.deepcopy(self.topology());write(self.d.out/'C3_PRE_EXECUTION_TOPOLOGY'/(raw['F_id']+'.json'),original_topology)
    old_topology_key=digest(self.d.history.space.topology);self.d.history.space.topology=original_topology;self.query_cache.clear()
    append(self.d.out/'C3_TOPOLOGY_INPUT_UPDATES.jsonl',dict(at=utc(),F_id=raw['F_id'],old_topology_key=old_topology_key,new_topology_key=digest(original_topology),historical_records_reprojected=False,C2_core_modified=False,source='LATEST_PUBLIC_TOPOLOGY_FROM_THIS_DECISION_BEFORE_NATIVE'))
    self.pending_native=(a,c,dict(F_id=raw['F_id'],V_id=raw['V_id'],logical_before=coarse['value'],joint_before=joint['value'],investigation_summary=investigation))
    result=self.call('execute_fault',{'proposal_id':proposal['proposal_id']})
    business_event=getattr(self.d.tools,'last_business_event',None)
    if business_event:append(self.d.out/'C3_BUSINESS_REPAIR_FEEDBACK.jsonl',dict(at=utc(),operation_id=result.get('operation_id'),**business_event))
   self.remember(a,c,result,business_recovery_original=(getattr(self.d.tools,'last_business_event',{}) or {}).get('original_business_restored') if result.get('native_created') else None,environment_repair=(getattr(self.d.tools,'last_business_event',{}) or {}).get('repair_source') if result.get('native_created') else None,F_id=raw['F_id'],V_id=raw['V_id'],logical_before=coarse['value'],logical_after=self.query(logical)['value'],joint_before=joint['value'],joint_after=self.query(fine)['value'],investigation_summary=investigation,evidence_source=self.d.history.adapter.packer.index.put(result));return result
 class Model(online.OnlineModel):
  def ask(self,role,payload):
   if role=='executor':return super().ask(role,payload)
   d=self.d;view=d.c3.context();ids={t['task_id']:t for t in d.study.tasks if t['status']=='PENDING'};assert len(ids)==1
   for attempt in range(2):
    answer=online.query('supervisor',view,d.label,'full_online')
    try:a=validate_decision(answer,d.c3.offered,principal=d.tools.principal);valid=True;error=None
    except (ValueError,TypeError,KeyError)as e:a=None;valid=False;error=str(e)
    append(d.out/'MODEL_DECISIONS_RAW.jsonl',dict(at=utc(),turn=d.turn,attempt=attempt,answer=answer,valid=valid,error=error,context_source=d.history.adapter.packer.index.put(view)))
    if valid:break
    view['repair']=dict(error=error,previous=answer,required='Exact typed decision schema; one metered repair only. No task_id/handles.')
   if not valid:raise RuntimeError('C3_TYPED_DECISION_INVALID_AFTER_ONE_REPAIR')
   tid=next(iter(ids));ids[tid]['inputs']['arguments']=a;self.validated=tid;d.last_decision=a;d.decision_id=digest([d.label,d.turn,a])
   append(d.out/'C3_MODEL_TO_TASK_MAPPING.jsonl',dict(at=utc(),decision_id=d.decision_id,registered_task_id=tid,decision=a,mapping='Program maps the validated typed model decision to its single registered macro task; model never fabricates opaque IDs.'))
   return dict(task_id=tid,arguments=a,rationale=a['rationale'])
 class Episode(base):
  def __init__(self,*args,**kwargs):
   super().__init__(*args,**kwargs);self.c3=DecisionManager(self);self.model=Model(self);self.study.model=self.model;self.study.supervisor.model=self.model;self.decision_id=None
  def register_turn(self):
   for t in self.study.tasks:
    if t['status']=='PENDING':t['status']='UNUSED_MACRO_SLOT'
   t=task('RUN_APPROVED_BATCH',digest([self.label,self.turn,'C3_EXPLORE']),inputs=dict(public_tool='c3_explore',arguments={},logical_F_id='UNRESOLVED_UNTIL_MODEL_SELECTED_F_COMPOSED',integrated_public_backend=True),scope=dict(atom='C3_TYPED_EXPLORATION',service=self.episode.get('target','')),estimate_seconds=240,physical=True)
   self.study.register([dict(t,status='PENDING',result=None)])
  def backend(self,selected):
   assert self.model.validated==selected['task_id'];self.model.validated=None
   a=selected['inputs']['arguments'];answer=self.c3.execute(a,selected)
   if self.tools.native_count>=self.episode['max_native']:self.call_finish_budget()
   return dict(answer,physical_dispatched=answer.get('native_created')is True,recovery_closed=self.tools.closed)
  def call_finish_budget(self):self.c3.call('finish',dict(conclusion='Pre-frozen Native validation budget reached; no further model call.'))
 return Episode
