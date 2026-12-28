"""Immutable record store. Repeated F != repeated structure, repeated Native != new F."""
import json, sqlite3, hashlib, collections
from .common import canonical, digest, sha, tri, conjunction, write, getpath
from .schema import project

class EvidenceSpace:
    def __init__(self, path, topology):
        self.path = path; self.topology = topology
        self.db = sqlite3.connect(str(path)); self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS records(
          id TEXT PRIMARY KEY, F_key TEXT NOT NULL, V_key TEXT, native_uid TEXT,
          event_id TEXT, action TEXT, anchor TEXT NOT NULL, raw TEXT NOT NULL,
          projection TEXT NOT NULL, source TEXT NOT NULL, batch TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS action_idx ON records(action);
        CREATE INDEX IF NOT EXISTS F_idx ON records(F_key);
        CREATE INDEX IF NOT EXISTS native_idx ON records(native_uid);
        CREATE TABLE IF NOT EXISTS revisions(sequence INTEGER PRIMARY KEY, snapshot TEXT UNIQUE, added TEXT);
        CREATE TABLE IF NOT EXISTS enrichments(record_id TEXT, field TEXT, payload TEXT, source TEXT,
          PRIMARY KEY(record_id,field));
        ''')
        self.revision = self.db.execute('SELECT max(sequence) FROM revisions').fetchone()[0] or 0
    @property
    def snapshot(self):
        return digest(dict(records=[r[0] for r in self.db.execute('SELECT id FROM records ORDER BY id')],
                           enrichments=[list(r) for r in self.db.execute('SELECT record_id,field,payload,source FROM enrichments ORDER BY record_id,field')]))
    def enrich(self, entries):
        added=[]
        for rid,field,payload,source in entries:
            if field not in ['V','measurement_window']: raise ValueError('ENRICHMENT_FIELD_NOT_WHITELISTED')
            row=self.get(rid)
            if row['raw'].get(field) is not None: raise ValueError('CANNOT_REPLACE_ORIGINAL_FIELD')
            if field=='V' and digest(payload)!=row['V_key']: raise ValueError('RESOLVED_V_NOT_EXACT_CONTENT_KEY')
            if not source.get('sha256'): raise ValueError('UNPINNED_ENRICHMENT_SOURCE')
            existing=self.db.execute('SELECT payload,source FROM enrichments WHERE record_id=? AND field=?',(rid,field)).fetchone()
            if existing and list(existing)!=[canonical(payload),canonical(source)]: raise ValueError('ENRICHMENT_CONFLICT_REQUIRES_REVIEW')
            self.db.execute('INSERT OR IGNORE INTO enrichments VALUES(?,?,?,?)',(rid,field,canonical(payload),canonical(source)))
            if self.db.execute('SELECT changes()').fetchone()[0]: added.append(rid+':'+field)
        self.db.commit()
        if added:
            self.revision+=1;self.db.execute('INSERT INTO revisions VALUES(?,?,?)',(self.revision,self.snapshot,canonical(added)));self.db.commit()
        return dict(added=len(added),snapshot=self.snapshot,revision=self.revision)
    def _resolved(self,rid):
        return {r[0]:dict(payload=json.loads(r[1]),source=json.loads(r[2])) for r in self.db.execute('SELECT field,payload,source FROM enrichments WHERE record_id=?',(rid,))}
    def add(self, rows, batch):
        added = []
        for raw, source in rows:
            f = raw.get('F'); v = raw.get('V')
            if not isinstance(f, dict):
                # Non-payload index-only inputs are retained with their entire raw record.
                fkey = raw.get('F_id') or 'UNRESOLVED:' + digest(raw)
                proj = dict(action=None, unresolved_reason='F_PAYLOAD_MISSING')
            else: fkey = digest(f); proj = project(f, self.topology)
            vkey = digest(v) if v is not None else raw.get('V_id')
            rid = digest(dict(source=source, raw=raw))
            anchor = digest(dict(F=fkey, V=vkey, native=raw.get('native_uid'), event=raw.get('event_id'),
                                 epoch=raw.get('original_epoch'), unit=raw.get('unit'), window=raw.get('measurement_window')))
            self.db.execute('INSERT OR IGNORE INTO records VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                (rid, fkey, vkey, raw.get('native_uid'), raw.get('event_id'), proj.get('action'), anchor,
                 canonical(raw), canonical(proj), canonical(source), batch))
            if self.db.execute('SELECT changes()').fetchone()[0]: added.append(rid)
        self.db.commit()
        if added:
            self.revision += 1
            self.db.execute('INSERT INTO revisions VALUES(?,?,?)', (self.revision, self.snapshot, canonical(added))); self.db.commit()
        return dict(added=len(added), record_ids=added, snapshot=self.snapshot, revision=self.revision)
    def ingest_jsonl(self, path, batch='base'):
        h = sha(path)
        def rows():
            with open(path, 'rb') as f:
                for line, b in enumerate(f, 1):
                    if b.strip(): yield json.loads(b), dict(path=str(path), sha256=h, line=line, raw_line_sha256=hashlib.sha256(b).hexdigest())
        return self.add(rows(), batch)
    def add_certificates(self, certificates, source, payloads=None, batch='source_facts'):
        """Lossless fact ingress; payloads are optional content-addressed originals.

        No fact is upgraded to a payload or a physical effect by this operation.
        """
        import copy
        groups=collections.defaultdict(list)
        names=['F_key','V_key','native_uid','event_id','epoch','unit','measurement_window']
        for f in certificates:
            meta=[f.get(k,{} if k=='epoch' else 'ALL_DECLARED_TARGETS' if k=='unit' else None) for k in names]
            groups[canonical(meta)].append(copy.deepcopy(f))
        rows=[];payloads=payloads or {}
        for encoded,facts in groups.items():
            m=dict(zip(names,json.loads(encoded)))
            raw=dict(F_id=m['F_key'],V_id=m['V_key'],native_uid=m['native_uid'],event_id=m['event_id'],original_epoch=m['epoch'],unit=m['unit'],measurement_window=m['measurement_window'],evidence_facts=facts,source_refs=[r for f in facts for r in f.get('source_refs',[])])
            for field,key in [('F',m['F_key']),('V',m['V_key'])]:
                value=payloads.get(field,{}).get(key)
                if isinstance(value,dict):
                    if digest(value)!=key:raise ValueError('PAYLOAD_CONTENT_KEY_MISMATCH:'+field)
                    raw[field]=value
            rows.append((raw,dict(source,certificate_bundle_sha256=digest(facts))))
        return self.add(rows,batch)
    def records(self, action=None):
        sql = 'SELECT * FROM records' + (' WHERE action=?' if action else '') + ' ORDER BY id'
        for row in self.db.execute(sql, (action,) if action else ()):
            d = dict(row)
            for k in ['raw', 'projection', 'source']: d[k] = json.loads(d[k])
            d['resolved_payloads']=self._resolved(d['id'])
            from .evidence import cohort_digest
            d['cohort_anchor']=cohort_digest(d)
            d['projection'].setdefault('F_content_key',d['F_key'])
            yield d
    def get(self, rid):
        r = self.db.execute('SELECT * FROM records WHERE id=?', (rid,)).fetchone()
        if not r: raise KeyError('UNKNOWN_EVIDENCE_HANDLE')
        d = dict(r)
        for k in ['raw', 'projection', 'source']: d[k] = json.loads(d[k])
        d['resolved_payloads']=self._resolved(d['id'])
        from .evidence import cohort_digest
        d['cohort_anchor']=cohort_digest(d)
        d['projection'].setdefault('F_content_key',d['F_key'])
        return d
    def audit(self):
        rows = list(self.records()); raw = [x['raw'] for x in rows]; fs = {x['F_key'] for x in rows}
        return dict(records=len(rows), distinct_F=len(fs), distinct_V=len({x['V_key'] for x in rows if x['V_key']}),
                    native_records=sum(bool(x['native_uid']) for x in rows), distinct_Native=len({x['native_uid'] for x in rows if x['native_uid']}),
                    missing_V=sum(x.get('V') is None for x in raw), missing_window=sum(not x.get('measurement_window') for x in raw),
                    action_counts=dict(collections.Counter(x['action'] or 'UNMAPPED' for x in rows)),
                    missing_F=sum(not isinstance(x.get('F'), dict) for x in raw),
                    F_identity_mismatches=[x['id'] for x in rows if x['raw'].get('F_id') and x['raw'].get('F') and x['raw']['F_id'] != x['F_key']],
                    V_identity_mismatches=[x['id'] for x in rows if x['raw'].get('V_id') and x['raw'].get('V') and x['raw']['V_id'] != x['V_key']],
                    snapshot=self.snapshot, revision=self.revision, all_raw_roundtrip=True,
                    source_refs=sum(len(x.get('source_refs', [])) for x in raw),
                    current_binding_counts=dict(collections.Counter(x['projection'].get('cached_generation_match','UNKNOWN') for x in rows)),
                    cached_topology_is_fresh_admission=False)

PREDICATE_ALIASES = {'independent_local_effect': 'local_effect', 'current_custody_closed': 'current_liability_closed'}
def qualify(row, query):
    """Single-record view of 1.2 predicate qualification; batch solver joins cohorts."""
    from .evidence import qualify_records
    return qualify_records([row],query)[row['id']]
