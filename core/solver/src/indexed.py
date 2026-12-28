"""Conservative indexed execution of the Solver 1.2 predicate/cohort semantics.

Only definitely-FALSE coordinate matches may be skipped. Missing coordinates,
same-anchor siblings and index-only rows are retained. Full rebuild is mandatory
on enrichment, topology change or any mutation of an existing record.
"""
import copy
import time
from collections import defaultdict
from history.common import digest, canonical
from history.solver import ScanSolver, domain, condition, backend


class RecordView:
    def __init__(self, original, records):
        self.original, self.rows = original, records

    def records(self):
        return iter(self.rows)

    def __getattr__(self, name):
        return getattr(self.original, name)


class IndexedSolver(ScanSolver):
    def __init__(self, space):
        super().__init__(space)
        self.full_space = space
        self.materialized = {}
        self.memo = {}
        self.indexes = {}
        self.stats = defaultdict(float)
        self.topology_key = None

    def _sync(self):
        start = time.perf_counter()
        source = self.full_space
        topology = digest(source.topology)
        if self._rev == source.revision and topology == self.topology_key:
            return
        updates = [json_row for json_row in source.db.execute(
            'SELECT added FROM revisions WHERE sequence>? ORDER BY sequence', (self._rev,))]
        import json
        changed_ids = [rid for row in updates for rid in json.loads(row[0])]
        delta_ok = (bool(self.materialized) and self.topology_key == topology
                    and bool(changed_ids) and all(rid not in self.materialized
                        and ':' not in rid for rid in changed_ids))
        if delta_ok:
            new = dict(self.materialized)
            new.update({rid: source.get(rid) for rid in changed_ids})
            rows = sorted(new.values(), key=lambda r: r['id'])
            new = {r['id']: r for r in rows}
            self.stats['delta_records_loaded'] += len(changed_ids)
        else:
            rows = list(source.records())
            new = {r['id']: r for r in rows}
            self.stats['full_records_loaded'] += len(rows)
        changed = [r for k, r in new.items() if k not in self.materialized or r != self.materialized[k]]
        append_only = (self.topology_key == topology and self.materialized.keys() <= new.keys()
                       and all(new[k] == v for k, v in self.materialized.items()))
        self.stats['full_rebuilds' if not append_only else 'append_updates'] += 1
        if not append_only:
            self.memo.clear()
        else:
            # Proof reuse is permitted only if every changed row is excluded by
            # the query and no sibling can change same-anchor conflict status.
            for key, entry in list(self.memo.items()):
                prior_anchors = entry['anchors']
                if any(r.get('cohort_anchor',r['anchor']) in prior_anchors or not self.excluded(r, entry['query'])
                       or not isinstance(r['raw'].get('F'), dict) for r in changed):
                    del self.memo[key]
                    self.stats['affected_queries'] += 1
                else:
                    self.stats['unaffected_queries_reused'] += 1
        self.materialized = new
        self.topology_key = topology
        self._snapshot = source.snapshot
        self._rev = source.revision
        self.indexes = {}
        for field in ['action', 'source_service', 'peer_service', 'source_container',
                      'peer_container', 'direction', 'source_pod_uid', 'source_cid']:
            bins = defaultdict(set)
            for row in rows:
                bins[canonical(backend()[1].literal_key(row['projection'].get(field)))].add(row['id'])
            self.indexes[field] = bins
        self.stats['sync_seconds'] += time.perf_counter() - start

    @staticmethod
    def clauses(query):
        cs = {k: domain(v) for k, v in query.get('constraints', {}).items()}
        return [{**cs, **{k: domain(v) for k, v in c.get('constraints', {}).items()}}
                for c in query.get('clauses', [{}]) or [{}]]

    @classmethod
    def excluded(cls, row, query):
        return all(any(condition(row, k, v) == 'FALSE' for k, v in clause.items())
                   for clause in cls.clauses(query))

    def candidates(self, query):
        if any(not isinstance(r['raw'].get('F'), dict) for r in self.materialized.values()):
            return list(self.materialized.values())
        found = set()
        for clause in self.clauses(query):
            ids = set(self.materialized)
            for field, spec in clause.items():
                if field not in self.indexes or spec.get('kind') != 'enum':
                    continue
                values = spec.get('values', [])
                allowed = set(self.indexes[field].get(canonical(['null']), set()))
                for value in values:
                    allowed |= self.indexes[field].get(canonical(backend()[1].literal_key(value)), set())
                ids &= allowed
            found |= ids
        kept = [r for k, r in self.materialized.items() if k in found and not self.excluded(r, query)]
        anchors = {r.get('cohort_anchor',r['anchor']) for r in kept}
        return [r for r in self.materialized.values() if r.get('cohort_anchor',r['anchor']) in anchors]

    def query(self, query):
        if 'requirements' in query or 'instances' in query:
            return self.query_facts(query)
        start = time.perf_counter()
        self._sync()
        # Closed and stale queries are distinct even when constraints coincide.
        valid_closure = query.get('corpus_closed') is True and query.get('closure_snapshot') == self._snapshot
        key_query = copy.deepcopy(query)
        key_query.pop('closure_snapshot', None)
        key = digest([key_query, valid_closure, self.topology_key])
        prior = self.memo.get(key)
        if prior:
            result = copy.deepcopy(prior['result'])
            result['query'] = copy.deepcopy(query)
            self.stats['proof_cache_hits'] += 1
        else:
            candidates = self.candidates(query)
            self.space = RecordView(self.full_space, candidates)
            try:
                result = self._query(copy.deepcopy(query))
            finally:
                self.space = self.full_space
            self.stats['candidate_rows'] += len(candidates)
            self.stats['full_rows_alternative'] += len(self.materialized)
            self.memo[key] = dict(query=copy.deepcopy(query), result=copy.deepcopy(result),
                                  anchors={r.get('cohort_anchor',r['anchor']) for r in candidates})
        result.update(query_key=digest(dict(query=query, snapshot=self._snapshot,
                      version=__import__('history').VERSION)),
                      snapshot=self._snapshot, revision=self._rev,
                      seconds=time.perf_counter() - start, cache_hit=prior is not None,
                      legality='NOT_INFERRED', physical_authority=False,
                      point_evidence_extrapolated=False,
                      current_runtime_admission='UNKNOWN_REQUIRES_FRESH_CHECK')
        return result
