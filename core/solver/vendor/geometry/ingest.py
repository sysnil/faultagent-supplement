"""Explicit, source-audited field aliases only. Never rehash or rewrite a source F."""
from domains import *
ALIASES={'http.match.path':'http_path','T.route':'http_path',
         'http.match.method':'http_method','http.match.phase':'http_phase',
         'http.replace.path':'http_replace_path'}
def normalize_region(r):
 out=copy.deepcopy(r);cs={};origins=collections.defaultdict(list)
 for name,c in r['constraints'].items():
  k=ALIASES.get(name,name);origins[k].append(name)
  if name=='T.route' and c.get('kind')=='enum' and not all(isinstance(v,str) for v in c.get('values',[])):
   c=unknown('T_ROUTE_IS_NOT_A_LITERAL_STRING_NO_OBJECT_ALIAS_ASSUMPTION')
  if k not in cs:cs[k]=copy.deepcopy(c)
  elif digest(canonical(cs[k]))!=digest(canonical(c)):cs[k]=unknown('CONFLICTING_EXPLICIT_FIELD_ALIASES')
 out['constraints']=cs
 out['ingest_provenance']={'original_region_sha256':digest(r),'field_origins':dict(origins),
  'alias_scope':'Source audited literal HTTP route/match fields only; replacement payload path stays separate.',
  'source_F_identity_unchanged':True}
 return out
