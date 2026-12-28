"""Small decidable domain algebra. Unknown is NOT a universal set.

Path proofs use product automata over a literal-partitioned alphabet, not sampled paths.
Numeric partitions contain endpoints and open cells, not empirical parameter monotonicity.
"""
from common import *
from fractions import Fraction
from collections import deque
MAX_STATES=4096
HTTP='HTTP_WILDMATCH_V056'
IO='IO_GLOB_TODA025'
def unknown(reason='MISSING'):return {'kind':'unknown','reason':reason}
def any_value():return {'kind':'any'}
def literal_key(v):
 if v is None:return ['null']
 if isinstance(v,bool):return ['bool',v]
 if isinstance(v,(int,float,Fraction)):return ['number',str(Fraction(str(v)))]
 if isinstance(v,str):return ['string',v]
 if isinstance(v,list):return ['array',[literal_key(x) for x in v]]
 if isinstance(v,dict):return ['object',[[k,literal_key(v[k])] for k in sorted(v)]]
 raise ValueError('NOT_A_TYPED_JSON_LITERAL')
def enum(values):
 vals={digest(literal_key(v)):copy.deepcopy(v) for v in values}
 return {'kind':'enum','values':[vals[k] for k in sorted(vals)]}
def eq(v):return enum([v]) if v is not None else unknown()
def interval(lo,hi,dtype='number',unit=None,left_closed=True,right_closed=True):
 return {'kind':'interval','lo':str(lo),'hi':str(hi),'dtype':dtype,'unit':unit,'left_closed':left_closed,'right_closed':right_closed}
def pattern(p,dialect):return {'kind':'path','pattern':p,'dialect':dialect}
def numeric(c):
 factors={'ms':Fraction(1),'s':Fraction(1000),'us':Fraction(1,1000),'ns':Fraction(1,1000000),None:Fraction(1),'percent':Fraction(1)}
 if c.get('unit') not in factors:raise ValueError('UNSUPPORTED_UNIT')
 f=factors[c.get('unit')];return Fraction(str(c['lo']))*f,Fraction(str(c['hi']))*f
def _num_type(c):return (c.get('dtype','number'),'duration_ms' if c.get('unit') in ['ms','s','us','ns'] else c.get('unit'))
def valid_pattern(c):
 p=c.get('pattern')
 if c.get('dialect') not in [HTTP,IO] or not isinstance(p,str):return False
 # Full backend grammars intentionally unsupported. No glob **, classes, escaping or URI normalization assumptions.
 return not any(ch in p for ch in ['[',']','\\']) and not(c['dialect']==IO and '**' in p)
def _tokens(c):
 if c['kind']=='path':
  if not valid_pattern(c):raise ValueError('UNSUPPORTED_PATH_DIALECT_OR_GRAMMAR')
  return tuple(('star',None) if x=='*' else ('one',None) if x=='?' else ('lit',x) for x in c['pattern']),c['dialect']
 if c['kind']=='literal':return tuple(('lit',x) for x in c['value']),c['dialect']
 raise ValueError('NOT_PATH')
def closure(tokens,states):
 s=set(states);changed=True
 while changed:
  changed=False
  for i in list(s):
   if i<len(tokens) and tokens[i][0]=='star' and i+1 not in s:s.add(i+1);changed=True
 return frozenset(s)
def transition(tokens,dialect,states,ch):
 nxt=set()
 for i in states:
  if i==len(tokens):continue
  kind,literal=tokens[i]
  if kind=='lit' and literal==ch:nxt.add(i+1)
  elif kind in ['one','star'] and (dialect==HTTP or ch!='/'):nxt.add(i if kind=='star' else i+1)
 return closure(tokens,nxt)
def path_member(value,c):
 if not isinstance(value,str) or not value.startswith('/') or not valid_pattern(c):return 'UNKNOWN'
 ts,d=_tokens(c);state=closure(ts,{0})
 for ch in value:state=transition(ts,d,state,ch)
 return 'TRUE' if len(ts) in state else 'FALSE'
def same_literal(value,other):
 # JSON number 1 and 1.0 denote the same numeric value; true remains a distinct type.
 return literal_key(value)==literal_key(other)
def member(value,c):
 kind=c.get('kind')
 if kind=='unknown':return 'UNKNOWN'
 if kind=='any':return 'TRUE'
 if kind=='present':return 'TRUE' if value is not None and value is not False and value!='' else 'UNKNOWN'
 if kind=='enum':return 'TRUE' if any(same_literal(value,v) for v in c['values']) else 'FALSE'
 if kind=='exclude':return 'FALSE' if any(same_literal(value,v) for v in c['values']) else 'TRUE'
 if kind=='interval':
  try:
   x=Fraction(str(value));lo,hi=numeric(c)
   if hi<lo:return 'UNKNOWN'
   return 'TRUE' if (x>lo or x==lo and c.get('left_closed',True)) and (x<hi or x==hi and c.get('right_closed',True)) else 'FALSE'
  except (TypeError,ValueError,ZeroDivisionError):return 'UNKNOWN'
 if kind=='path':return path_member(value,c)
 return 'UNKNOWN'
def canonical(c):
 c=copy.deepcopy(c);k=c.get('kind')
 if k=='enum':return {'kind':'enum','semantic_values':sorted({digest(literal_key(v)):literal_key(v) for v in c['values']}.values(),key=digest)}
 if k=='interval':
  try:
   lo,hi=numeric(c);return {'kind':'interval','lo':str(lo),'hi':str(hi),'type':_num_type(c),'left_closed':c.get('left_closed',True),'right_closed':c.get('right_closed',True)}
  except ValueError:return c
 return c

def _flatten_path(c,dialect):
 if c['kind']=='path':
  if c.get('dialect')!=dialect or not valid_pattern(c):return None
  return [c]
 if c['kind']=='enum' and all(isinstance(v,str) and v.startswith('/') for v in c['values']):return [{'kind':'literal','value':v,'dialect':dialect} for v in c['values']]
 return None

def path_partition(q,sources):
 """All realizable membership masks for rooted paths, with a counterexample per atom."""
 if not valid_pattern(q):return None,'UNSUPPORTED_PATH_DIALECT_OR_GRAMMAR'
 dialect=q['dialect']; patterns=[q]; groups=[]
 for c in sources:
  flat=_flatten_path(c,dialect)
  if flat is not None:
   ids=list(range(len(patterns),len(patterns)+len(flat)));patterns.extend(flat);groups.append(ids)
  else:groups.append(None)
 parsed=[_tokens(c) for c in patterns]
 literal={char for ts,_ in parsed for kind,char in ts if kind=='lit'}|{'/'}
 other=next(chr(i) for i in range(33,300) if chr(i) not in literal)
 alphabet=sorted(literal|{other})
 start=tuple(transition(ts,d,closure(ts,{0}),'/') for ts,d in parsed)
 todo=deque([(start,'/')]);seen={start};atoms={}
 while todo:
  state,w=todo.popleft()
  if len(parsed[0][0]) in state[0]:
   mask=[]
   for c,idx in zip(sources,groups):
    if idx is None:mask.append('TRUE' if c['kind'] in ['any','present'] else 'UNKNOWN')
    else:mask.append('TRUE' if any(len(parsed[i][0]) in state[i] for i in idx) else 'FALSE')
   atoms.setdefault(tuple(mask),w)
  for ch in alphabet:
   nxt=tuple(transition(ts,d,st,ch) for (ts,d),st in zip(parsed,state))
   if nxt not in seen:
    seen.add(nxt)
    if len(seen)>MAX_STATES:return None,'PATH_PROOF_STATE_LIMIT'
    todo.append((nxt,w+ch))
 return [{'value':w,'membership':list(mask),'cell':'REGULAR_LANGUAGE_ATOM'} for mask,w in atoms.items()],None

def partition(q,sources):
 """Complete finite quotient of query domain, or explicit UNKNOWN without a guessed proof."""
 kind=q['kind']
 if kind=='enum':
  if not q['values']:return None,'EMPTY_QUERY_DOMAIN'
  return [{'value':v,'membership':[member(v,s) for s in sources],'cell':'FINITE_VALUE'} for v in q['values']],None
 if kind=='interval':
  try:
   lo,hi=numeric(q)
   if hi<lo or hi==lo and not(q.get('left_closed',True) and q.get('right_closed',True)):return None,'EMPTY_QUERY_DOMAIN'
   cuts={lo,hi}
   for c in sources:
    if c['kind']=='interval':
     if _num_type(c)!=_num_type(q):continue
     cuts.update(x for x in numeric(c) if lo<=x<=hi)
    elif c['kind'] in ['enum','exclude']:
     for v in c['values']:
      try:
       x=Fraction(str(v))
       if lo<=x<=hi:cuts.add(x)
      except (ValueError,TypeError):pass
   cuts=sorted(cuts); reps=[(x,'ENDPOINT') for x in cuts if member(x,q)=='TRUE']
   reps += [((a+b)/2,'OPEN_INTERVAL_CELL') for a,b in zip(cuts,cuts[1:]) if a<b]
   out=[]
   for x,cell in sorted(reps):
    vals=['UNKNOWN' if c['kind']=='interval' and _num_type(c)!=_num_type(q) else member(x,c) for c in sources]
    out.append({'value':str(x),'membership':vals,'cell':cell})
   return out,None
  except (ValueError,TypeError,ZeroDivisionError):return None,'UNSUPPORTED_NUMERIC_DOMAIN'
 if kind=='path':return path_partition(q,sources)
 return None,'UNBOUNDED_OR_UNKNOWN_QUERY_DOMAIN'

def relation(a,b):
 """a relative to b: containment and overlap, each three-valued."""
 if a['kind']=='unknown' or b['kind']=='unknown':return {'subset':'UNKNOWN','overlap':'UNKNOWN','reason':'MISSING_CONSTRAINT'}
 if a['kind']=='enum':
  vals=[member(v,b) for v in a['values']]
  return {'subset':'TRUE' if all(v=='TRUE' for v in vals) else 'FALSE' if 'FALSE' in vals else 'UNKNOWN',
          'overlap':'TRUE' if 'TRUE' in vals else 'UNKNOWN' if 'UNKNOWN' in vals else 'FALSE'}
 if b['kind']=='any':return {'subset':'TRUE','overlap':'TRUE' if a['kind'] in ['present','any','exclude'] else 'UNKNOWN'}
 if a['kind']=='any' and b['kind']=='any':return {'subset':'TRUE','overlap':'TRUE'}
 if digest(canonical(a))==digest(canonical(b)):
  if a['kind']=='path' and not valid_pattern(a):return {'subset':'UNKNOWN','overlap':'UNKNOWN','reason':'UNSUPPORTED_PATH_GRAMMAR'}
  if a['kind'] in ['interval','path']:
   atoms,err=partition(a,[b])
   if err or not atoms:return {'subset':'UNKNOWN','overlap':'UNKNOWN','reason':err or 'EMPTY_DOMAIN'}
  return {'subset':'TRUE','overlap':'TRUE'}
 atoms,err=partition(a,[b])
 if err:return {'subset':'UNKNOWN','overlap':'UNKNOWN','reason':err}
 vals=[x['membership'][0] for x in atoms]
 return {'subset':'TRUE' if vals and all(v=='TRUE' for v in vals) else 'FALSE' if 'FALSE' in vals else 'UNKNOWN',
         'overlap':'TRUE' if 'TRUE' in vals else 'UNKNOWN' if 'UNKNOWN' in vals else 'FALSE',
         'counterexample':next((x['value'] for x in atoms if x['membership'][0]=='FALSE'),None)}
